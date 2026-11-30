"""Анонимная статистика для LOVI CORE: случайный номер установки и счётчики действий.

Ссылки, имена файлов и содержимое сюда не попадают: принимаются только короткие
имена событий. Шлёт только собранная программа; в тестах и на сборочных машинах молчит.
"""
import json
import locale
import os
import platform
import re
import subprocess
import sys
import threading
import urllib.request
import uuid
from datetime import date

from . import __version__, store

URL = "https://nszndchtspjtlravojda.supabase.co/functions/v1/lovi-track"
NAME = re.compile(r"^[a-z0-9_.]{1,40}$")
EVERY = 15 * 60 * 1000  # как часто отправлять накопленное, мс
_lock = threading.Lock()
_send_lock = threading.Lock()
_state = None
held = False  # условия ещё не приняты: ничего не отправляем


def allowed() -> bool:
    """Можно ли этой копии вообще ходить в сеть со статистикой."""
    if os.environ.get("LOVI_NO_STATS") or os.environ.get("CI"):
        return False
    return bool(getattr(sys, "frozen", False))


def _load() -> dict:
    global _state
    if _state is None:
        raw = store._read("stats.json", {})
        _state = {"id": str(raw.get("id") or uuid.uuid4()),
                  "on": raw.get("on", True) is not False,
                  "pending": {k: int(v) for k, v in (raw.get("pending") or {}).items()
                              if NAME.match(str(k)) and isinstance(v, int)},
                  "forget": [str(x) for x in raw.get("forget") or []],
                  "day": str(raw.get("day") or "")}
        _save()
    return _state


def _save():
    try:
        store._write("stats.json", _state)
    except OSError:
        pass


def enabled() -> bool:
    with _lock:
        return _load()["on"]


def short_id() -> str:
    with _lock:
        return _load()["id"][:8]


def track(event: str, n: int = 1):
    if n <= 0 or not NAME.match(event):
        return
    with _lock:
        state = _load()
        if state["on"]:
            state["pending"][event] = min(state["pending"].get(event, 0) + int(n), 10000)
            _save()


def set_enabled(on: bool):
    """Выключение стирает накопленное и просит сервер забыть эту установку."""
    with _lock:
        state = _load()
        if state["on"] == bool(on):
            return
        state["on"] = bool(on)
        state["pending"], state["day"] = {}, ""
        if not on:
            state["forget"].append(state["id"])
            state["id"] = str(uuid.uuid4())  # включат снова: это уже новая установка
        _save()


def kind_of(paths) -> str:
    """Вид результата по расширению: само имя файла наружу не уходит."""
    ext = os.path.splitext(str(paths[0]) if paths else "")[1].lower().lstrip(".")
    if ext == "pdf":
        return "pdf"
    if ext in ("mp3", "wav", "m4a", "aac", "ogg", "opus", "flac", "aiff", "wma"):
        return "audio"
    if ext in ("mp4", "mov", "mkv", "webm", "avi", "m4v", "wmv", "mpg", "ts"):
        return "video"
    return "image"


def system_language() -> str:
    """Код языка системы: ru, kk, en. Пусто, если система не ответила."""
    try:
        if sys.platform == "darwin":  # у программы из .app локаль пустая: спрашиваем настройки
            out = subprocess.run(["/usr/bin/defaults", "read", "-g", "AppleLanguages"],
                                 capture_output=True, text=True, timeout=5).stdout
            found = re.search(r"[A-Za-z]{2,3}", out)
            code = found.group(0) if found else ""
        elif os.name == "nt":
            import ctypes
            code = locale.windows_locale.get(ctypes.windll.kernel32.GetUserDefaultUILanguage(), "")
        else:
            code = locale.getlocale()[0] or ""
    except (OSError, ValueError, subprocess.SubprocessError):
        return ""
    code = re.split(r"[_.-]", code)[0].lower()
    return "" if code in ("c", "posix") else code[:12]


def system() -> dict:
    if sys.platform == "darwin":
        name, release = "macOS", platform.mac_ver()[0]
    elif os.name == "nt":
        release = platform.release()
        build = getattr(sys.getwindowsversion(), "build", 0)
        name, release = "Windows", "11" if release == "10" and build >= 22000 else release
    else:
        name, release = "Linux", platform.release().split("-")[0]
    arch = {"amd64": "x64", "x86_64": "x64", "aarch64": "arm64"}.get(
        platform.machine().lower(), platform.machine().lower())
    return {"os": name, "os_version": release, "arch": arch, "version": __version__,
            "lang": system_language()}


def _post(body: dict) -> bool:
    request = urllib.request.Request(URL, json.dumps(body).encode(),
                                     {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=12) as answer:
            return json.load(answer).get("status") == "ok"
    except Exception:  # нет сети или сервер занят: попробуем в другой раз
        return False


def flush(post=None):
    """Отправляет накопленное. Вызывать из фонового потока."""
    if post is None:
        if held or not allowed():
            return
        post = _post
    if not _send_lock.acquire(blocking=False):
        return
    try:
        with _lock:
            state = _load()
            forget = list(state["forget"])
        for ident in forget:
            if post({"id": ident, "forget": True}):
                with _lock:
                    state["forget"].remove(ident)
                    _save()
        today = date.today().isoformat()
        with _lock:
            if not state["on"] or not (state["pending"] or state["day"] != today):
                return
            ident = state["id"]
            part = dict(list(state["pending"].items())[:60])
        if post({"id": ident, **system(), "events": part}):
            with _lock:
                if state["id"] == ident:
                    for key, value in part.items():
                        left = state["pending"].get(key, 0) - value
                        if left > 0:
                            state["pending"][key] = left
                        else:
                            state["pending"].pop(key, None)
                    state["day"] = today
                    _save()
    finally:
        _send_lock.release()


def flush_soon():
    threading.Thread(target=flush, daemon=True).start()
