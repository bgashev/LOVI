"""Движок: llama-server из проекта llama.cpp, только на 127.0.0.1 и с разовым ключом."""
import atexit
import http.client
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

from . import template
from .. import cores
from ..toolwork import Cancelled, Failed

CONTEXT = 8192        # память модели, если не знаем размера модели и компьютера
ANSWER = 3072         # столько токенов держим свободными под ответ
IMAGE = 700           # картинка в запросе стоит примерно столько токенов
IDLE = 2 * 60         # секунд без дела — модель уходит из памяти (пока человек сам не попросил держать)
OVERFLOW = "текст не помещается в память модели: укороти или начни новый разговор"
# Движок опрашивает видеокарту через Vulkan даже с «-ngl 0», и сбой драйвера роняет его молча, до
# чтения модели (NVIDIA 621.40, nvoglv64.dll, 0xC0000005). Настройки Vulkan тут не помогают:
# спасает только запуск, где видеокарты для движка нет совсем. Чужие оверлеи ему не нужны никогда.
QUIET = {"VK_LOADER_LAYERS_DISABLE": "~implicit~"}
WAYS = {"card": ([], QUIET),
        "processor": (["--device", "none", "-ngl", "0", "-fit", "off"],
                      {**QUIET, "VK_LOADER_DRIVERS_DISABLE": "*"})}
LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # мимо прокси
# свой кэш прочитанных разговоров движок сам растит до 8 ГБ памяти — нам столько не нужно
LEAN = ["--cache-ram", "768"]
# память разговора в 8 битах вместо 16 — вдвое меньше; не всякая карта и модель так умеют
COMPACT = ["--flash-attn", "on", "--cache-type-k", "q8_0", "--cache-type-v", "q8_0"]


def server_path():
    exe = "llama-server.exe" if os.name == "nt" else "llama-server"
    if getattr(sys, "frozen", False):
        here = Path(sys.executable).parent  # на Mac — LOVI.app/Contents/MacOS
        base = here.parent / "Resources" if sys.platform == "darwin" else here
        own = base / "llm" / exe
        return str(own) if own.is_file() else None
    return os.environ.get("LOVI_LLAMA") or shutil.which("llama-server")


def _pid_file():
    from ..store import data_dir
    return data_dir() / "llm-server.pid"


def _is_llama(pid):
    """Жив ли процесс с этим номером и наш ли это движок (номера процессов переиспользуются)."""
    try:
        if os.name == "nt":
            out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
                                 capture_output=True, text=True, timeout=5,
                                 creationflags=0x08000000).stdout
        else:
            out = subprocess.run(["ps", "-p", str(pid), "-o", "comm="], capture_output=True,
                                 text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return "llama-server" in out.lower()


def clear_stray():
    """Движок, брошенный прошлым запуском (программа упала или её сняли), держит память,
    и новая модель уже не помещается: «не загрузилась» на каждый вопрос. Убираем его."""
    try:
        pid = int(_pid_file().read_text().strip() or 0)
    except (OSError, ValueError):
        return
    if pid and pid != os.getpid() and _is_llama(pid):
        try:
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True, timeout=8,
                               creationflags=0x08000000)
            else:
                os.kill(pid, 15)
            time.sleep(.5)
        except (OSError, subprocess.SubprocessError):
            pass
    try:
        _pid_file().unlink()
    except OSError:
        pass


def free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def tokens(text):
    """Оценка токенов без модели: кириллица дороже латиницы и знаков."""
    text = text or ""
    cyr = sum(1 for ch in text if "\u0400" <= ch <= "\u04ff")
    return int(cyr / 2.3 + (len(text) - cyr) / 3.4) + 4


def weight(content):
    """Сколько токенов займёт содержимое реплики: текст или список частей с картинками."""
    if isinstance(content, str):
        return tokens(content)
    total = 4
    for part in content or []:
        if isinstance(part, dict) and part.get("type") == "text":
            total += tokens(part.get("text", ""))
        else:
            total += IMAGE
    return total


def shorten(content, room):
    """Слишком длинную реплику режем посередине: начало и конец важнее."""
    if not isinstance(content, str):
        texts = [p for p in content if isinstance(p, dict) and p.get("type") == "text"]
        return shorten(" ".join(p.get("text", "") for p in texts), room)
    have = tokens(content)
    if have <= room:
        return content
    keep = max(200, int(len(content) * room / have) - 40)
    return content[:keep * 2 // 3] + "\n…(середина пропущена: не поместилась в память)…\n" + content[-keep // 3:]


def fit(messages, budget):
    """Переписка в бюджет токенов: старые реплики отпадают первыми, последний вопрос
    остаётся всегда (если он один огромный — сокращается посередине)."""
    system = [m for m in messages if m["role"] == "system"]
    rest = [m for m in messages if m["role"] != "system"]
    size = sum(weight(m["content"]) for m in system)
    kept = []
    for message in reversed(rest):
        cost = weight(message["content"])
        if kept and size + cost > budget:
            break
        kept.append(message)
        size += cost
    kept.reverse()
    while len(kept) > 1 and kept[0]["role"] != "user":
        kept.pop(0)
    if kept and size > budget:
        room = max(300, budget - (size - weight(kept[-1]["content"])))
        kept[-1] = {**kept[-1], "content": shorten(kept[-1]["content"], room)}
    return system + kept


def context_for(model):
    """Сколько памяти разговора дать модели: чем больше свободной памяти, тем больше.
    Подсказки и описания инструментов LOVI сами занимают тысяч десять токенов."""
    try:
        gb = os.path.getsize(model) / 1024 ** 3
    except (OSError, TypeError):
        return CONTEXT * 2
    from .store import memory_gb
    try:
        ram = memory_gb()
    except Exception:
        ram = 0
    spare = (ram or 16) - gb * 1.15 - 1.2
    return 32768 if spare >= 8 else 24576 if spare >= 5 else 16384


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


def eyes_beside(model):
    """«Глаз» (mmproj) в папке модели чата или пустая строка. Недокачанный (.part) не считается."""
    try:
        folder = os.path.dirname(model)
        names = sorted(n for n in os.listdir(folder)
                       if n.lower().startswith("mmproj") and n.lower().endswith(".gguf"))
    except (OSError, TypeError):
        return ""
    return os.path.join(folder, names[0]) if names else ""


def code_text(code):
    """Код завершения так, как его ищут: 0xC0000005, а не 3221225477."""
    if code is None:
        return "нет"
    return f"0x{code & 0xFFFFFFFF:08X}" if code < 0 or code > 0xFFFF else str(code)


def failure(reason, code):
    """Что сказать человеку. Память виним, только когда о ней сказал сам движок."""
    if reason:
        low = reason.lower()
        hint = ". Не хватило памяти: возьми модель поменьше" if "alloc" in low or "memory" in low else ""
        return f"модель не загрузилась: {reason}{hint}"
    return (f"движок упал при запуске, код {code_text(code)}. Модель ни при чём, качать заново не нужно. "
            "Подробности в журнале llm-server.log")


def _way_file():
    from ..store import data_dir
    return data_dir() / "llm-way.json"


def machine():
    """Версия LOVI и видеодрайвера: сменилось хоть что-то — видеокарту пробуем снова."""
    from .. import __version__
    drivers = []
    if os.name == "nt":
        import winreg
        root = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
        for n in range(8):
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, f"{root}\\{n:04d}") as key:
                    drivers.append(str(winreg.QueryValueEx(key, "DriverVersion")[0]))
            except OSError:
                continue
    return " ".join([__version__, *drivers])


def known_way():
    """Каким запуском движок встал раньше на этом же драйвере."""
    try:
        kept = json.loads(_way_file().read_text(encoding="utf-8"))
        return kept["way"] if kept["machine"] == machine() else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def remember_way(way):
    try:
        if way:
            _way_file().write_text(json.dumps({"way": way, "machine": machine()}), encoding="utf-8")
    except OSError:
        pass


class Server:
    def __init__(self):
        self.process = None
        self.model = None
        self.port = 0
        self.key = ""
        self.eyes = ""
        self.slow = False       # считает процессор: длинные указания он читает минутами
        self.reading = None     # reading(доля) — сколько вопроса уже прочитано
        self.way = None         # каким запуском движок встал в этот раз
        self.code = None        # с каким кодом он закончил неудачный
        self.bad_eyes = set()   # «глаз», с которым модель не встала: больше не пробуем
        self.log = None
        self.lock = threading.Lock()
        self.heat = None  # заранее идущая загрузка: (отмена, поток, модель)
        self.gentle = False   # идущая загрузка — тихий прогрев в фоне, человек её не ждёт
        self.ctx = CONTEXT * 2
        self.compact = True   # сжимать память разговора; движок с ней не встал — больше не пробуем
        self.wire = None  # соединение идущего ответа: его можно оборвать из другого потока
        self.wire_lock = threading.Lock()
        self.cleared = False  # брошенный прошлым запуском движок убираем один раз
        self.touched = None   # зовут после каждого обращения к модели: с него идёт отсчёт до выгрузки
        atexit.register(self.stop)

    def used(self):
        if self.touched:
            try:
                self.touched()
            except RuntimeError:     # окно уже закрыто
                pass

    def busy(self):
        """Модель отвечает или грузится прямо сейчас: выгружать нельзя."""
        return self.wire is not None or self.lock.locked()

    def tidy(self):
        """Движок, брошенный прошлым запуском, не ждёт первого вопроса: убираем сразу при старте."""
        with self.lock:
            if not self.cleared:
                self.cleared = True
                clear_stray()

    @property
    def alive(self):
        return bool(self.process) and self.process.poll() is None

    def start(self, model, progress, cancelled, mmproj=None, gentle=False):
        """Загрузить модель в память (если ещё не загружена эта же).

        mmproj: файл «глаз» для моделей, которые читают картинки. None — «глаз» рядом с
        моделью, если он скачан: чат, прогрев и «Текст с экрана» грузят одно и то же,
        и движок не перезапускается между ними.
        gentle: тихий прогрев — движок грузится с пониженным приоритетом, окно не тормозит."""
        if mmproj is None:
            mmproj = eyes_beside(model)
            if mmproj and mmproj not in self.bad_eyes:
                try:
                    return self._start(model, progress, cancelled, mmproj, gentle)
                except Failed:   # чужой или битый «глаз» не должен ломать чат
                    if cancelled():
                        raise
                    self.bad_eyes.add(mmproj)
            mmproj = ""
        return self._start(model, progress, cancelled, mmproj, gentle)

    def _start(self, model, progress, cancelled, mmproj, gentle=False):
        with self.lock:
            if self.alive and self.model == model and getattr(self, "eyes", "") == mmproj:
                self.used()
                return
            self.stop()
            binary = server_path()
            if not binary:
                raise Failed("в этой сборке нет движка нейросетей")
            if not self.cleared:
                self.cleared = True
                clear_stray()
            eyes = ["--mmproj", mmproj] if mmproj and os.path.isfile(mmproj) else []
            reason, code, first = "", None, True
            doubt = None   # запуск, который повторяем без сжатой памяти
            ways = list(WAYS)
            known = self.way or known_way()
            if known in ways:       # прошлый раз встал так: с падений не начинаем
                ways = ways[ways.index(known):]
            # память могла освободиться не сразу (камера, другой инструмент): в конце ещё раз
            ways.append("processor")
            while ways:
                if cancelled():
                    raise Cancelled()
                way = ways.pop(0)
                if not ways:
                    time.sleep(1.2)
                extra, env = WAYS[way]
                if self._try(binary, model, [*extra, *eyes, *(COMPACT if self.compact else [])],
                             progress, cancelled, gentle, env):
                    self.model, self.eyes = model, mmproj
                    if way != known:
                        remember_way(way if not reason else "")
                    self.way = way if not reason else None
                    self.slow = way == "processor"
                    self.used()
                    return
                said, code = self.tail(), self.code
                self.keep_log(way, first)
                first = False
                self.stop()
                if self.compact:   # может, дело в сжатой памяти: тот же запуск ещё раз без неё
                    self.compact, doubt = False, way
                    ways.insert(0, way)
                    continue
                if doubt == way:   # и без сжатия не встал: она ни при чём
                    self.compact, doubt = True, None
                reason = said or reason
            raise Failed(failure(reason, code))

    def uses(self, folder):
        """Держит ли движок (или грузит прямо сейчас) модель из этой папки."""
        heat = self.heat
        loading = heat[2] if heat and heat[1].is_alive() else ""
        return any(str(m).startswith(str(folder)) for m in (self.model, loading) if m)

    def warming(self):
        heat = self.heat
        return bool(heat and heat[1].is_alive())

    def warm(self, model, gentle=False):
        """Начать загрузку заранее: пока человек печатает вопрос (gentle=False)
        или тихо в фоне, чтобы к первому вопросу модель уже была в памяти (gentle=True)."""
        if self.alive and self.model == model:
            return
        if self.warming():
            if not gentle:
                self.hurry()   # человек уже пишет: это его загрузка, не фоновая
            return
        flag = threading.Event()
        self.gentle = gentle

        def job():
            try:
                self.start(model, lambda *_: None, flag.is_set, gentle=gentle)
            except (Failed, Cancelled, OSError):
                pass  # тот же сбой покажет обычный запрос
            finally:
                self.gentle = False
            if self.alive and self.model == model and not flag.is_set():
                threading.Thread(target=self.prime, args=(gentle,), daemon=True).start()

        self.heat = (flag, threading.Thread(target=job, daemon=True), model)
        self.heat[1].start()

    opening = None       # opening(slow) — начало, одинаковое у всех разговоров; ставит ready.py
    primed = None        # какому запуску движка мы его уже прочитали

    def prime(self, gentle=False):
        """Дать модели прочитать наставления заранее. Они одинаковы для всех вопросов, движок держит их в памяти,
        и первый ответ начинается сразу. Настоящий вопрос обрывает чтение и продолжает с того же места."""
        process = self.process
        if process is None or self.opening is None or self.primed == process.pid or gentle and self.slow:
            return False
        wire = http.client.HTTPConnection("127.0.0.1", self.port, timeout=600)
        with self.wire_lock:
            if self.wire is not None:           # человек уже спросил сам
                return False
            self.wire = wire
        self.primed = process.pid
        body = {"messages": [{"role": "system", "content": self.opening(self.slow, self.ctx)}, {"role": "user", "content": "Привет"}], "stream": False, "temperature": 0,
                "max_tokens": 1, "cache_prompt": True, "chat_template_kwargs": {"enable_thinking": False}}
        try:
            wire.request("POST", "/v1/chat/completions", json.dumps(body).encode("utf-8"), {"Content-Type": "application/json", "Authorization": f"Bearer {self.key}"})
            answer = wire.getresponse()
            answer.read()
            return answer.status == 200 and self.wire is wire       # Windows отпускает оборванное чтение не сразу
        except (OSError, ValueError, AttributeError, http.client.HTTPException):
            return False                        # оборвали настоящим вопросом или движок ушёл: не беда
        finally:
            self._done(wire)

    def hurry(self):
        """Человек ждёт фоновую загрузку: она больше не фоновая, приоритет обычный."""
        if self.gentle:
            self.gentle = False
            process = self.process
            if process is not None:
                lift(process)

    def cool(self):
        """Отменить загрузку, начатую заранее: нужна память или другая модель."""
        heat, self.heat = self.heat, None
        if heat:
            heat[0].set()
            heat[1].join(8)

    def let_go(self):
        """Отпустить модель прямо сейчас. Зовут из окна, поэтому зависший движок не ждём, а снимаем."""
        heat, self.heat = self.heat, None
        if heat:
            heat[0].set()
        process = self.process
        if process is not None and process.poll() is None:
            process.kill()
        if heat:
            heat[1].join(1)
        self.stop()

    def await_warm(self, model, progress, cancelled):
        """Дождаться загрузки этой модели, начатой заранее; чужую отменить."""
        heat = self.heat
        if not heat:
            return
        if heat[2] != model:
            return self.cool()
        if heat[1].is_alive():
            self.hurry()
        while heat[1].is_alive():
            if cancelled():
                self.cool()
                raise Cancelled()
            progress(.5, "Загружаю модель в память")
            heat[1].join(.2)

    def _try(self, binary, model, extra, progress, cancelled, gentle=False, env=None):
        self.code = None
        self.port, self.key = free_port(), secrets.token_hex(24)
        self.ctx = context_for(model)
        self.log = tempfile.TemporaryFile()
        command = [binary, "-m", model, "--host", "127.0.0.1", "--port", str(self.port),
                   "-c", str(self.ctx), "-np", "1", "--jinja", "-t", str(cores.calm()), *LEAN, *extra]
        calm = template.fixed(model, str(_pid_file().parent))       # модель, которая не умеет «не думать»
        if calm:
            command += ["--chat-template-file", calm]
        flags = 0x08000000 if os.name == "nt" else 0  # без чёрного окна
        if gentle and self.gentle and os.name == "nt":
            flags |= BELOW_NORMAL   # фоновый прогрев уступает процессор окну и другим программам
        self.process = subprocess.Popen(
            command, stdout=self.log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
            env={**os.environ, **(env or {}), "LLAMA_API_KEY": self.key}, cwd=os.path.dirname(binary),
            creationflags=flags)
        try:
            _pid_file().write_text(str(self.process.pid))
        except OSError:
            pass
        began = time.monotonic()
        process = self.process   # stop() из другого потока обнуляет self.process
        while time.monotonic() - began < 600:
            if cancelled():
                self.stop()
                raise Cancelled()
            if process.poll() is not None or self.process is not process:
                self.code = process.poll()
                return False
            progress(min(.95, (time.monotonic() - began) / 40), "Загружаю модель в память")
            try:
                with LOCAL.open(f"http://127.0.0.1:{self.port}/health", timeout=3) as answer:
                    if answer.status == 200:
                        if gentle:
                            lift(process)   # отвечать будет уже с обычной скоростью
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
        bad = [x for x in lines if "error" in x.lower() or "failed" in x.lower()]
        return " ".join(x.strip() for x in bad[-2:])[:300]

    def keep_log(self, way="", first=True):
        """Журнал неудачных запусков сохраняем все подряд: по ним видно, почему движок не встал."""
        try:
            from ..store import data_dir
            self.log.seek(0)
            head = f"=== {way}, код {code_text(self.code)}\n".encode("utf-8")
            with open(data_dir() / "llm-server.log", "wb" if first else "ab") as out:
                out.write(head + self.log.read()[-60_000:] + b"\n")
        except (OSError, AttributeError, ValueError):
            pass

    def stop(self):
        process, self.process, self.model = self.process, None, None
        if process and process.poll() is None:
            process.terminate()
            try:
                process.wait(5)
            except subprocess.TimeoutExpired:
                process.kill()
        if process:
            try:
                _pid_file().unlink()
            except OSError:
                pass
        if self.log:
            self.log.close()
            self.log = None

    def abort(self):
        """Оборвать идущий ответ. Движок с одним местом иначе дочитывает старый запрос,
        а новый стоит в очереди: сообщение ушло, а ответ не начинается."""
        with self.wire_lock:
            wire, self.wire = self.wire, None
        if wire is not None:
            try:
                if wire.sock is not None:
                    wire.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                wire.close()
            except OSError:
                pass

    def _post(self, body):
        """Запрос к движку: (код, строки ответа, текст ошибки). Соединение держим в self.wire."""
        self.abort()
        wire = http.client.HTTPConnection("127.0.0.1", self.port, timeout=600)
        with self.wire_lock:
            self.wire = wire
        wire.request("POST", "/v1/chat/completions", json.dumps(body).encode("utf-8"),
                     {"Content-Type": "application/json", "Authorization": f"Bearer {self.key}"})
        answer = wire.getresponse()
        if answer.status != 200:
            return answer.status, [], answer.read().decode("utf-8", "replace")
        return 200, answer, ""

    def _done(self, wire):
        with self.wire_lock:
            if self.wire is wire:
                self.wire = None
        try:
            wire.close()
        except (OSError, AttributeError):
            pass
        self.used()

    def chat(self, messages, think, on_piece, cancelled, temperature=.7, tools=None):
        """Ответ по кусочкам: on_piece(рассуждение, текст). Возвращает (текст, токенов/с).

        Переписка подгоняется под память модели по оценке токенов, вместе с подсказками и
        описаниями инструментов. Если движок всё же скажет «не помещается», режем строже и
        пробуем ещё раз, до двух раз. Вызовы инструментов остаются в self.calls."""
        self.calls = []
        extra = tokens(json.dumps(tools, ensure_ascii=False)) if tools else 0
        budget = max(1024, self.ctx - ANSWER - extra)
        for attempt in range(3):
            sent = fit(messages, budget)
            try:
                return self._chat(sent, think, on_piece, cancelled, temperature, tools)
            except Overflow as over:
                if attempt == 2 or cancelled():
                    raise Failed(OVERFLOW) from over
                share = (over.room - ANSWER // 2) / over.asked if over.asked and over.room else .7
                used = min(budget, sum(weight(m["content"]) for m in sent))
                budget = max(600, int(used * min(.85, max(.3, share))))
        raise Failed(OVERFLOW)

    def _chat(self, messages, think, on_piece, cancelled, temperature, tools):
        self.calls, wanted = [], {}
        body = {"messages": messages, "stream": True, "temperature": temperature,
                "max_tokens": 4096, "return_progress": True, "chat_template_kwargs": {"enable_thinking": bool(think)}}
        if tools:
            body["tools"] = tools
        text, count, began = [], 0, None
        done = threading.Event()

        def guard():   # «Стоп» обрывает соединение сразу, даже пока модель читает вопрос
            while not done.wait(.2):
                if cancelled():
                    self.abort()
                    return

        threading.Thread(target=guard, daemon=True).start()
        wire = None
        try:
            status, answer, problem = self._post(body)
            wire = self.wire
            if status != 200:
                raise_problem(status, problem)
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
                    raise_problem(400, json.dumps(packet))
                read = packet.get("prompt_progress")
                if read and self.reading and read.get("total"):
                    old = read.get("cache") or 0        # уже прочитанное в прошлый раз не считаем
                    self.reading(((read.get("processed") or 0) - old) / max(1, read["total"] - old))
                choices = packet.get("choices") or []
                delta = choices[0].get("delta", {}) if choices else {}
                for call in delta.get("tool_calls") or []:  # приходит по кусочкам
                    one = wanted.setdefault(call.get("index", 0), ["", ""])
                    part = call.get("function") or {}
                    one[0] += part.get("name") or ""
                    one[1] += part.get("arguments") or ""
                thought = delta.get("reasoning_content") or ""
                piece = delta.get("content") or ""
                if thought or piece or delta.get("tool_calls"):
                    if began is None and wire is not None and wire.sock is not None:
                        wire.sock.settimeout(120)   # пошли слова: дальше долгая тишина — сбой
                    began = began or time.monotonic()
                if thought or piece:
                    count += 1
                    text.append(piece)
                    on_piece(thought, piece)
        except (Overflow, Failed):
            raise
        except socket.timeout as error:
            if cancelled():
                raise Cancelled() from error
            raise Failed("модель надолго замолчала, я остановил ответ. Спроси ещё раз") from error
        except (OSError, ValueError, http.client.HTTPException) as error:
            if cancelled():
                raise Cancelled() from error
            if not self.alive:
                reason = self.tail()
                raise Failed("движок остановился" + (f": {reason}" if reason else
                             ". Возможно, не хватило памяти: возьми модель поменьше")) from error
            raise Failed("связь с моделью оборвалась. Спроси ещё раз") from error
        finally:
            done.set()
            if wire is not None:
                self._done(wire)
        for _, (name, raw) in sorted(wanted.items()):
            try:
                args = json.loads(raw or "{}")
            except ValueError:
                args = {}
            self.calls.append((name, args if isinstance(args, dict) else {}))
        spent = time.monotonic() - began if began else 0
        return "".join(text), (count / spent if spent > .5 else 0)


BELOW_NORMAL, NORMAL = 0x00004000, 0x00000020   # классы приоритета процессов Windows


def lift(process):
    """Вернуть движку обычный приоритет после тихой загрузки (только Windows)."""
    if os.name != "nt":
        return
    try:
        import ctypes
        ctypes.windll.kernel32.SetPriorityClass(int(process._handle), NORMAL)
    except (OSError, AttributeError, ValueError):
        pass


def prefetch(path, cancelled, chunk=8 << 20, pause=.012):
    """Прочитать файл модели целиком и выбросить прочитанное: система положит его в кэш,
    и загрузка при первом вопросе пойдёт с памяти, а не с диска. Читаем кусками с паузами,
    чтобы диск не захлёбывался. Возвращает, сколько байт прочитано."""
    done = 0
    if os.name == "nt":
        try:   # поток чтения — самый скромный
            import ctypes
            kernel = ctypes.windll.kernel32
            kernel.SetThreadPriority(kernel.GetCurrentThread(), -2)
        except (OSError, AttributeError):
            pass
    try:
        with open(path, "rb", buffering=0) as source:
            while not cancelled():
                piece = source.read(chunk)
                if not piece:
                    break
                done += len(piece)
                time.sleep(pause)
    except OSError:
        pass
    return done


_SHARED = None


def shared():
    """Один движок на всю программу: его заранее греет фоновая подготовка, им же отвечает чат."""
    global _SHARED
    if _SHARED is None:
        _SHARED = Server()
    return _SHARED


class Overflow(Exception):
    """Движок сказал, что запрос не влез в память: сколько просили и сколько есть."""

    def __init__(self, asked=0, room=0):
        super().__init__("overflow")
        self.asked, self.room = asked, room


def raise_problem(status, problem):
    """Разобрать ошибку движка: переполнение памяти — отдельно, чтобы ужать и повторить."""
    try:
        error = json.loads(problem).get("error") or {}
    except (ValueError, AttributeError):
        error = {}
    message = str(error.get("message") or problem or f"код {status}")
    kind = str(error.get("type", ""))
    if "exceed" in kind or "context" in message.lower():
        raise Overflow(int(error.get("n_prompt_tokens") or 0), int(error.get("n_ctx") or 0))
    raise Failed(message[:300])
