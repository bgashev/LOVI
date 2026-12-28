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

from ..lazynp import np

from .. import roles, toolwork
from ..neural import device
from . import dsp

MARK = "@@LOVI@@"
GRACE = 4.0         # с: столько отменённый процесс прибирает за собой
live = set()
inside = False      # мы и есть дочерний процесс


class Crashed(toolwork.Failed):
    """Дочерний процесс упал посреди счёта: сама работа, может быть, ни при чём."""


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
    return transcribe.hear(audio, ask["minus"], progress, cancelled, known=ask.get("known"))


def listen(audio, net, minus, progress, cancelled, known=None):
    """Услышать ноты в отдельном процессе, а если он не поднялся — прямо здесь."""
    try:
        return run("hear", {"net": net, "minus": minus, "known": known}, audio, progress, cancelled)[0]
    except Unavailable:
        pass
    from . import transcribe
    if net == "piano":
        return transcribe.hear_piano(audio, progress, cancelled)
    if net == "song":
        return transcribe.hear_song(audio, progress, cancelled)
    return transcribe.hear(audio, minus, progress, cancelled, known=known)


JOBS = {"read": read, "hear": hear}


# --- со стороны окна -----------------------------------------------------------------
def command(folder, role="sound"):
    return roles.command(role, "--analysis", folder)


LINGER = 240.0      # с: столько процесс с открытой нейросетью ждёт следующего дела
resting = []        # такие процессы: [(процесс, когда освободился)]
_pool = threading.Lock()


def _listen(process):
    """Строки процесса — в очередь: чтение не держит того, кто ждёт."""
    process.lines = queue.Queue()

    def read_on():
        for line in process.stdout:
            process.lines.put(line)
        process.lines.put(None)
    threading.Thread(target=read_on, daemon=True).start()
    return process


def _sitter(role):
    """Процесс, который не выходит после дела: нейросеть в нём уже открыта. Чужую роль не берём: имя в диспетчере было бы не то."""
    with _pool:
        for item in [item for item in reversed(resting) if item[0].role == role]:
            resting.remove(item)
            if item[0].poll() is None:
                return item[0]
    process = _listen(_spawn(None, role))
    process.role = role
    return process


def _rest(process):
    with _pool:
        resting.append((process, time.monotonic()))

    def leave():
        with _pool:
            old = [item for item in resting if time.monotonic() - item[1] >= LINGER - 1]
            resting[:] = [item for item in resting if item not in old]
        for one, _ in old:
            live.discard(one)
            one.kill()
    timer = threading.Timer(LINGER, leave)
    timer.daemon = True
    timer.start()


def _spawn(folder, role):
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    quiet = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)
    line = command(folder, role) if folder else roles.command(role, "--analysis-stay")
    return subprocess.Popen(line, stdin=subprocess.DEVNULL if folder else subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, env=env, encoding="utf-8", errors="replace",
                            creationflags=quiet)


def run(job, ask, audio=None, progress=lambda *_: None, cancelled=lambda: False, arrays=None,
        take=None, event=None, litter=(), stay=False):
    """(итог, звук или None). Отмена отпускает сразу, процесс догасает сам.
    arrays кладутся в папку задания, take(папка) забирает готовое, event(папка, номер) — часть
    работы готова; litter — файлы, которые не должны остаться, если дело не доведено до конца.
    stay — процесс не выходит, а ждёт следующего такого же дела."""
    folder = tempfile.mkdtemp(prefix="lovi-apart-")
    process, whole, role = None, False, roles.JOBS.get(job, "sound")
    try:
        try:
            with open(os.path.join(folder, "ask.pkl"), "wb") as file:
                pickle.dump({"job": job, "ask": ask, "verdicts": dict(device.verdicts)}, file)
            if audio is not None:
                np.save(os.path.join(folder, "audio.npy"), audio)
            for name, value in (arrays or {}).items():
                np.save(os.path.join(folder, name + ".npy"), value)
            if stay:
                process = _sitter(role)
                process.stdin.write(folder + "\n")
                process.stdin.flush()
            else:
                process = _spawn(folder, role)
        except OSError as problem:
            raise Unavailable(str(problem)) from None
        live.add(process)
        _follow(process, progress, cancelled,
                event and (lambda number: event(folder, number)))
        with open(os.path.join(folder, "answer.pkl"), "rb") as file:
            answer = pickle.load(file)
        if answer["error"] is not None:
            raise toolwork.Cancelled() if answer["stopped"] else toolwork.Failed(answer["error"])
        device.verdicts.update(answer["verdicts"])
        sound = np.load(os.path.join(folder, "audio.npy")) if job == "read" else None
        if take is not None:
            take(folder)
        whole = True
        return answer["result"], sound
    finally:
        if process is None:
            shutil.rmtree(folder, ignore_errors=True)
        elif stay and whole:
            shutil.rmtree(folder, ignore_errors=True)
            _rest(process)
        else:
            threading.Thread(target=_bury, args=(process, folder, () if whole else litter),
                             daemon=True).start()


def _follow(process, progress, cancelled, event=None):
    """Пересказывать ход, пока процесс не закончит."""
    lines = getattr(process, "lines", None) or _listen(process).lines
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
            raise Crashed("счёт неожиданно прервался: возможно, не хватило памяти")
        if not line.startswith(MARK):
            continue
        said = json.loads(line[len(MARK):])
        up = True
        if said == "done":
            return
        if isinstance(said, dict):
            event(said["ready"])
        elif said != "up":
            progress(*said)


def _bury(process, folder, litter=()):
    """Попросить остановиться, подождать, добить и убрать папку."""
    try:
        if process.poll() is None:
            open(os.path.join(folder, "stop"), "w").close()
            if process.stdin:
                process.stdin.close()       # постоянный процесс доделает и выйдет
            process.wait(GRACE)
    except (OSError, subprocess.TimeoutExpired):
        process.kill()
        process.wait()
    live.discard(process)
    shutil.rmtree(folder, ignore_errors=True)
    for path in litter:
        for _ in range(10):     # FFmpeg мог пережить процесс на миг и ещё держать файл
            try:
                os.remove(path)
                break
            except FileNotFoundError:
                break
            except OSError:
                time.sleep(.3)


@atexit.register
def drop():
    for process in list(live):
        if process.poll() is None:
            process.kill()


# --- со стороны дочернего процесса ---------------------------------------------------
def stay() -> int:
    """Дела одно за другим: папка на строку. Окно закрылось — выходим."""
    calm()
    for line in sys.stdin:
        if line.strip():
            serve(line.strip(), False)
    return 0


def calm():
    if hasattr(os, "nice"):
        os.nice(5)


def serve(folder, once=True) -> int:
    global inside
    inside = True
    if once:
        calm()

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
        halted = lambda: os.path.exists(stop)
        if ask["job"] in JOBS:
            answer["result"] = JOBS[ask["job"]](folder, ask["ask"], progress, halted)
        else:
            from .. import heavy
            answer["result"] = heavy.JOBS[ask["job"]](folder, ask["ask"], progress, halted, tell)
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
