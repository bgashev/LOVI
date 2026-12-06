"""Движок: llama-server из проекта llama.cpp, только на 127.0.0.1 и с разовым ключом."""
import atexit
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from ..toolwork import Cancelled, Failed

CONTEXT = 8192
LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # мимо прокси


def server_path():
    exe = "llama-server.exe" if os.name == "nt" else "llama-server"
    if getattr(sys, "frozen", False):
        here = Path(sys.executable).parent  # на Mac — LOVI.app/Contents/MacOS
        base = here.parent / "Resources" if sys.platform == "darwin" else here
        own = base / "llm" / exe
        return str(own) if own.is_file() else None
    return os.environ.get("LOVI_LLAMA") or shutil.which("llama-server")


def free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def trim(messages, limit=CONTEXT * 2):
    """Чтобы переписка помещалась в память модели: старые реплики отпадают первыми."""
    system = [m for m in messages if m["role"] == "system"]
    rest = [m for m in messages if m["role"] != "system"]
    size = sum(len(m["content"]) for m in system)
    kept = []
    for message in reversed(rest):
        size += len(message["content"])
        if kept and size > limit:
            break
        kept.append(message)
    kept.reverse()
    while len(kept) > 1 and kept[0]["role"] != "user":
        kept.pop(0)
    return system + kept


class Server:
    def __init__(self):
        self.process = None
        self.model = None
        self.port = 0
        self.key = ""
        self.eyes = ""
        self.log = None
        self.lock = threading.Lock()
        self.heat = None  # заранее идущая загрузка: (отмена, поток, модель)
        atexit.register(self.stop)

    @property
    def alive(self):
        return bool(self.process) and self.process.poll() is None

    def start(self, model, progress, cancelled, mmproj=""):
        """Загрузить модель в память (если ещё не загружена эта же).

        mmproj: файл «глаз» для моделей, которые читают картинки."""
        with self.lock:
            if self.alive and self.model == model and getattr(self, "eyes", "") == mmproj:
                return
            self.stop()
            binary = server_path()
            if not binary:
                raise Failed("в этой сборке нет движка нейросетей")
            for extra in ([], ["-ngl", "0"]):  # не вышло на видеокарте — на процессоре
                if self._try(binary, model, [*extra, *(["--mmproj", mmproj] if mmproj else [])],
                             progress, cancelled):
                    self.model, self.eyes = model, mmproj
                    return
                reason = self.tail()
                self.stop()
            raise Failed("модель не загрузилась" + (f": {reason}" if reason else
                         ". Возможно, не хватило памяти: возьми модель поменьше"))

    def warm(self, model):
        """Начать загрузку заранее, пока человек ещё печатает вопрос."""
        if self.alive and self.model == model or self.heat and self.heat[1].is_alive():
            return
        flag = threading.Event()

        def job():
            try:
                self.start(model, lambda *_: None, flag.is_set)
            except (Failed, Cancelled, OSError):
                pass  # тот же сбой покажет обычный запрос

        self.heat = (flag, threading.Thread(target=job, daemon=True), model)
        self.heat[1].start()

    def cool(self):
        """Отменить загрузку, начатую заранее: нужна память или другая модель."""
        heat, self.heat = self.heat, None
        if heat:
            heat[0].set()
            heat[1].join(8)

    def await_warm(self, model, progress, cancelled):
        """Дождаться загрузки этой модели, начатой заранее; чужую отменить."""
        heat = self.heat
        if not heat:
            return
        if heat[2] != model:
            return self.cool()
        while heat[1].is_alive():
            if cancelled():
                self.cool()
                raise Cancelled()
            progress(.5, "Загружаю модель в память")
            heat[1].join(.2)

    def _try(self, binary, model, extra, progress, cancelled):
        self.port, self.key = free_port(), secrets.token_hex(24)
        self.log = tempfile.TemporaryFile()
        command = [binary, "-m", model, "--host", "127.0.0.1", "--port", str(self.port),
                   "-c", str(CONTEXT), "-np", "1", "--jinja", *extra]
        flags = 0x08000000 if os.name == "nt" else 0  # без чёрного окна
        self.process = subprocess.Popen(
            command, stdout=self.log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
            env={**os.environ, "LLAMA_API_KEY": self.key}, cwd=os.path.dirname(binary),
            creationflags=flags)
        began = time.monotonic()
        while time.monotonic() - began < 600:
            if cancelled():
                self.stop()
                raise Cancelled()
            if self.process.poll() is not None:
                return False
            progress(min(.95, (time.monotonic() - began) / 40), "Загружаю модель в память")
            try:
                with LOCAL.open(f"http://127.0.0.1:{self.port}/health", timeout=3) as answer:
                    if answer.status == 200:
                        return True
            except (OSError, ValueError):
                pass
            time.sleep(.25)
        return False

    def tail(self):
        try:
            self.log.seek(0)
            lines = self.log.read().decode("utf-8", "replace").splitlines()
        except (OSError, AttributeError, ValueError):
            return ""
        bad = [x for x in lines if "error" in x.lower()]
        return " ".join(x.strip() for x in bad[-2:])[:300]

    def stop(self):
        process, self.process, self.model = self.process, None, None
        if process and process.poll() is None:
            process.terminate()
            try:
                process.wait(5)
            except subprocess.TimeoutExpired:
                process.kill()
        if self.log:
            self.log.close()
            self.log = None

    def chat(self, messages, think, on_piece, cancelled, temperature=.7, tools=None):
        """Ответ по кусочкам: on_piece(рассуждение, текст). Возвращает (текст, токенов/с).

        Вызовы инструментов, о которых попросила модель, остаются в self.calls."""
        self.calls, wanted = [], {}
        body = {"messages": trim(messages, CONTEXT if tools else CONTEXT * 2), "stream": True, "temperature": temperature,
                "max_tokens": 4096, "chat_template_kwargs": {"enable_thinking": bool(think)}}
        if tools:
            body["tools"] = tools
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/v1/chat/completions",
            json.dumps(body).encode("utf-8"),
            {"Content-Type": "application/json", "Authorization": f"Bearer {self.key}"})
        text, count, began = [], 0, None
        try:
            with LOCAL.open(request, timeout=600) as answer:
                for raw in answer:
                    if cancelled():
                        break  # закрытое соединение останавливает и сам движок
                    line = raw.decode("utf-8", "replace").strip()
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    packet = json.loads(data)
                    if packet.get("error"):
                        raise Failed(str(packet["error"].get("message", "ошибка движка")))
                    choices = packet.get("choices") or []
                    delta = choices[0].get("delta", {}) if choices else {}
                    for call in delta.get("tool_calls") or []:  # приходит по кусочкам
                        one = wanted.setdefault(call.get("index", 0), ["", ""])
                        part = call.get("function") or {}
                        one[0] += part.get("name") or ""
                        one[1] += part.get("arguments") or ""
                    thought = delta.get("reasoning_content") or ""
                    piece = delta.get("content") or ""
                    if thought or piece:
                        began = began or time.monotonic()
                        count += 1
                        text.append(piece)
                        on_piece(thought, piece)
        except urllib.error.HTTPError as error:
            try:
                message = json.load(error)["error"]["message"]
            except (ValueError, KeyError, OSError):
                message = f"код {error.code}"
            if "context" in str(message).lower():
                message = "текст не помещается в память модели: укороти или начни новый разговор"
            raise Failed(str(message)) from error
        except (OSError, ValueError) as error:
            raise Failed("движок остановился. Попробуй ещё раз или возьми модель поменьше") from error
        for _, (name, raw) in sorted(wanted.items()):
            try:
                args = json.loads(raw or "{}")
            except ValueError:
                args = {}
            self.calls.append((name, args if isinstance(args, dict) else {}))
        spent = time.monotonic() - began if began else 0
        return "".join(text), (count / spent if spent > .5 else 0)
