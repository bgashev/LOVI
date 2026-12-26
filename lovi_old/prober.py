"""Разбор ссылки в отдельном процессе, чтобы он не тормозил анимации окна.

Один запасной процесс заранее загружает yt-dlp и ждёт задание: отвечает один раз и выходит."""
import atexit
import json
import os
import subprocess
import sys
import threading

from . import engine

MARK = "@@LOVI@@"
_lock = threading.Lock()
_spare = None


def command():
    base = [sys.executable]
    if not getattr(sys, "frozen", False):
        base.append(str(engine.ENTRY))
    return base + ["--probe"]


def _spawn():
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    return subprocess.Popen(command(), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, env=env, encoding="utf-8",
                            errors="replace",
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def warm():
    """Готовит запасной процесс."""
    global _spare
    with _lock:
        if _spare is None or _spare.poll() is not None:
            try:
                _spare = _spawn()
            except OSError:
                _spare = None


def drop():
    """Убирает запасной процесс (выход из программы, обновление загрузчиков)."""
    global _spare
    with _lock:
        spare, _spare = _spare, None
    if spare and spare.poll() is None:
        spare.kill()
        spare.wait()


def probe(url, settings) -> dict:
    global _spare
    with _lock:
        worker, _spare = _spare, None
    if worker is None or worker.poll() is not None:
        worker = _spawn()
    request = json.dumps({"url": url, "settings": settings})
    try:
        output, _ = worker.communicate(request + "\n", timeout=180)
    except subprocess.TimeoutExpired:
        worker.kill()
        worker.communicate()
        raise RuntimeError("Площадка слишком долго молчит. Попробуй ещё раз.") from None
    for line in output.splitlines():
        if line.startswith(MARK):
            answer = json.loads(line[len(MARK):])
            if "error" in answer:
                raise engine.Failure(answer["error"], bool(answer.get("stale")))
            info = answer["info"]
            if "qualities" in info:  # JSON превращает кортежи в списки
                info["qualities"] = [tuple(item) for item in info["qualities"]]
            return info
    raise RuntimeError("Разбор ссылки неожиданно прервался. Попробуй ещё раз.")


def serve() -> int:
    """Работа дочернего процесса."""
    try:  # тяжёлая загрузка заранее, пока ссылки ещё нет
        import yt_dlp
        import yt_dlp.extractor
        yt_dlp.extractor.gen_extractor_classes()
    except Exception:
        pass
    line = sys.stdin.readline() if sys.stdin else ""
    if not line.strip():
        return 0
    try:
        request = json.loads(line)
        answer = {"info": engine.probe(request["url"], request["settings"])}
        text = json.dumps(answer, default=str)
    except Exception as exc:
        text = json.dumps({"error": str(exc) or "Не получилось",
                           "stale": getattr(exc, "stale", False)})
    sys.stdout.write(f"\n{MARK}{text}\n")
    sys.stdout.flush()
    return 0


atexit.register(drop)
