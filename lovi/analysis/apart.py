"""Разбор звука и слух нот в отдельном процессе, чтобы анимация шла ровно.

В одном процессе с окном тяжёлый счёт держит общий замок Python, и кадры пропадают. Дочерний
процесс считает с пониженным приоритетом и сообщает ход строками; звук и итог лежат в папке
задания. Не запустился — вызывающий получает Unavailable и считает по-старому, в потоке."""
import atexit
import json
import os
import pickle
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import wave

import numpy as np

from .. import engine as downloader, toolwork
from ..neural import device
from . import dsp

MARK = "@@LOVI@@"
GRACE = 4.0         # с: столько отменённый процесс прибирает за собой
live = set()


class Unavailable(Exception):
    """Дочерний процесс не поднялся: считать придётся здесь."""


def write_wav(audio, target):
    """Своя копия для плеера: перемотка по ней точна до отсчёта, в отличие от MP3."""
    with wave.open(target, "wb") as out:
        out.setnchannels(2)
        out.setsampwidth(2)
        out.setframerate(dsp.RATE)
        for i in range(0, audio.shape[1], dsp.RATE * 10):
            piece = audio[:, i:i + dsp.RATE * 10].T.clip(-1, 1)
            out.writeframes((piece * 32767).astype("<i2").tobytes())


# --- что умеет дочерний процесс ------------------------------------------------------
def read(folder, ask, progress, cancelled):
    """Прочитать файл, разобрать, положить копию для плеера и сам звук."""
    from .. import voice
    from . import beatnet, chordnet, engine
    progress(0.0, "Читаем файл")
    audio = voice.read_audio(ask["path"])[:, :engine.LONGEST * dsp.RATE]
    forced = ask["bpm"]
    try:
        result = engine.analyze(audio, progress, cancelled, forced,
                                grid=None if forced else beatnet.maker(progress, cancelled),
                                chords=chordnet.maker(progress, cancelled))
    except engine.Cancelled:
        raise toolwork.Cancelled() from None
    except engine.TooShort as problem:
        raise toolwork.Failed(str(problem)) from None
    if ask.get("wav"):
        write_wav(audio, ask["wav"])
    np.save(os.path.join(folder, "audio.npy"), audio)
    return result


def hear(folder, ask, progress, cancelled):
    """Услышать ноты выбранной нейросетью (вместе с отделением голоса)."""
    from . import transcribe
    audio = np.load(os.path.join(folder, "audio.npy"))
    if ask["net"] == "piano":
        return transcribe.hear_piano(audio, progress, cancelled)
    if ask["net"] == "song":
        return transcribe.hear_song(audio, progress, cancelled)
    return transcribe.hear(audio, ask["minus"], progress, cancelled)


def listen(audio, net, minus, progress, cancelled):
    """Услышать ноты в отдельном процессе, а если он не поднялся — прямо здесь."""
    try:
        return run("hear", {"net": net, "minus": minus}, audio, progress, cancelled)[0]
    except Unavailable:
        pass
    from . import transcribe
    if net == "piano":
        return transcribe.hear_piano(audio, progress, cancelled)
    if net == "song":
        return transcribe.hear_song(audio, progress, cancelled)
    return transcribe.hear(audio, minus, progress, cancelled)


JOBS = {"read": read, "hear": hear}


# --- со стороны окна -----------------------------------------------------------------
def command(folder):
    base = [sys.executable]
    if not getattr(sys, "frozen", False):
        base.append(str(downloader.ENTRY))
    return base + ["--analysis", folder]


def _spawn(folder):
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    quiet = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)
    return subprocess.Popen(command(folder), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, env=env, encoding="utf-8", errors="replace",
                            creationflags=quiet)


def run(job, ask, audio=None, progress=lambda *_: None, cancelled=lambda: False):
    """(итог, звук или None). Отмена отпускает сразу, процесс догасает сам."""
    folder = tempfile.mkdtemp(prefix="lovi-apart-")
    process = None
    try:
        try:
            with open(os.path.join(folder, "ask.pkl"), "wb") as file:
                pickle.dump({"job": job, "ask": ask, "verdicts": dict(device.verdicts)}, file)
            if audio is not None:
                np.save(os.path.join(folder, "audio.npy"), audio)
            process = _spawn(folder)
        except OSError as problem:
            raise Unavailable(str(problem)) from None
        live.add(process)
        _follow(process, progress, cancelled)
        with open(os.path.join(folder, "answer.pkl"), "rb") as file:
            answer = pickle.load(file)
        if answer["error"] is not None:
            raise toolwork.Cancelled() if answer["stopped"] else toolwork.Failed(answer["error"])
        device.verdicts.update(answer["verdicts"])
        sound = np.load(os.path.join(folder, "audio.npy")) if job == "read" else None
        return answer["result"], sound
    finally:
        if process is None:
            shutil.rmtree(folder, ignore_errors=True)
        else:
            threading.Thread(target=_bury, args=(process, folder), daemon=True).start()


def _follow(process, progress, cancelled):
    """Пересказывать ход, пока процесс не закончит."""
    lines = queue.Queue()

    def listen():
        for line in process.stdout:
            lines.put(line)
        lines.put(None)

    threading.Thread(target=listen, daemon=True).start()
    up = False
    while True:
        if cancelled():
            raise toolwork.Cancelled()
        try:
            line = lines.get(timeout=.1)
        except queue.Empty:
            continue
        if line is None:
            if not up:
                raise Unavailable("процесс не ответил")
            raise toolwork.Failed("разбор неожиданно прервался, попробуй ещё раз")
        if not line.startswith(MARK):
            continue
        said = json.loads(line[len(MARK):])
        up = True
        if said == "done":
            return
        if said != "up":
            progress(*said)


def _bury(process, folder):
    """Попросить остановиться, подождать, добить и убрать папку."""
    try:
        if process.poll() is None:
            open(os.path.join(folder, "stop"), "w").close()
            process.wait(GRACE)
    except (OSError, subprocess.TimeoutExpired):
        process.kill()
        process.wait()
    live.discard(process)
    shutil.rmtree(folder, ignore_errors=True)


@atexit.register
def drop():
    for process in list(live):
        if process.poll() is None:
            process.kill()


# --- со стороны дочернего процесса ---------------------------------------------------
def serve(folder) -> int:
    if hasattr(os, "nice"):
        os.nice(5)

    def tell(what):
        try:
            sys.stdout.write(f"\n{MARK}{json.dumps(what)}\n")
            sys.stdout.flush()
        except OSError:         # окна больше нет: считать не для кого
            os._exit(1)

    said = [0.0, None]

    def progress(share, caption=""):
        now = time.monotonic()
        if caption == said[1] and share < 1 and now - said[0] < .1:
            return
        said[:] = now, caption
        tell([float(share), caption])

    stop = os.path.join(folder, "stop")
    tell("up")
    answer = {"result": None, "error": None, "stopped": False}
    try:
        with open(os.path.join(folder, "ask.pkl"), "rb") as file:
            ask = pickle.load(file)
        device.verdicts.update(ask["verdicts"])
        answer["result"] = JOBS[ask["job"]](folder, ask["ask"], progress, lambda: os.path.exists(stop))
    except toolwork.Cancelled:
        answer.update(error="", stopped=True)
    except MemoryError:
        answer["error"] = "не хватило памяти"
    except Exception as problem:
        answer["error"] = str(problem)[:160] or "неизвестная ошибка"
    answer["verdicts"] = dict(device.verdicts)
    try:
        with open(os.path.join(folder, "answer.pkl"), "wb") as file:
            pickle.dump(answer, file)
    except OSError:
        return 1
    tell("done")
    return 0
