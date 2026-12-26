"""Загрузка нейросетей инструментов: докачка после обрыва, повтор при пропаже связи, место на диске.

Недокачанное лежит рядом как «имя.part» и ждёт следующего раза, даже после отмены или перезапуска."""
import errno
import hashlib
import http.client
import os
import re
import shutil
import threading
import time
import urllib.error
import urllib.request

from . import store
from .convert import Failed
from .pdfmaker import Cancelled

SPARE = 300 << 20       # столько места оставляем системе
BLOCK = 1 << 18
TRIES = 8               # подряд без единого нового байта; удачный кусок обнуляет счёт
OLD, ORPHAN = 30 * 86400, 86400     # забытые недокачанные и черновики прежних версий
FULL = (errno.ENOSPC, getattr(errno, "EDQUOT", errno.ENOSPC))
_busy, _guard = {}, threading.Lock()


def folder():
    return store.models_dir()


def busy():
    """Качается ли сейчас хоть одна нейросеть."""
    with _guard:
        return bool(_busy)


def words(size):
    return f"{size / (1 << 30):.1f} ГБ".replace(".", ",") if size >= 1 << 30 else f"{max(1, round(size / (1 << 20)))} МБ"


def kept(name, size=0):
    """Сколько байт файла уже на диске: готового или недокачанного."""
    for path in (folder() / name, folder() / (name + ".part")):
        try:
            found = path.stat().st_size
            return min(found, size) if size else found
        except OSError:
            pass
    return 0


def room(need):
    """Хватит ли места. Говорим заранее, а не на последнем проценте."""
    place = folder()
    place.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(place).free
    if need > 0 and need + SPARE > free:
        drive = os.path.splitdrive(str(place))[0]
        raise Failed(f"на диске{' ' + drive if drive else ''} мало места: нужно {words(need + SPARE)}, "
                     f"свободно {words(free)}")


class Turn:
    """Один файл качает кто-то один: и среди потоков, и среди процессов LOVI."""

    def __init__(self, name):
        self.name, self.file = name, None

    def take(self):
        with _guard:
            if self.name in _busy:
                return False
            _busy[self.name] = self
        locks = store.data_dir() / "locks"
        try:
            locks.mkdir(parents=True, exist_ok=True)
            self.file = open(locks / (self.name + ".lock"), "a+b")
            if os.name == "nt":
                import msvcrt
                self.file.seek(0)
                msvcrt.locking(self.file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.drop()
            return False
        return True

    def drop(self):
        if self.file:
            self.file.close()       # замок уходит вместе с файлом
            self.file = None
        with _guard:
            if _busy.get(self.name) is self:
                del _busy[self.name]


def _open(url, start=0):
    from . import appupdate
    request = urllib.request.Request(url, headers={"User-Agent": "LOVI", **(
        {"Range": f"bytes={start}-"} if start else {})})
    return urllib.request.urlopen(request, timeout=30, context=appupdate.certificates())


def _begins(answer):
    """С какого байта прислали: сервер вправе не понять просьбу и начать сначала."""
    if getattr(answer, "status", 200) != 206:
        return 0
    found = re.match(r"bytes (\d+)-", answer.headers.get("Content-Range") or "")
    return int(found[1]) if found else 0


def _sleep(seconds, cancelled):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        if cancelled():
            raise Cancelled()
        time.sleep(.1)


def _sweep(name):
    for path in folder().glob("*.part"):
        try:
            mine = path.name == name + ".part"
            limit = ORPHAN if re.search(r"\.\d+-\d+\.part$", path.name) else OLD
            if not mine and time.time() - path.stat().st_mtime > limit:
                path.unlink()
        except OSError:
            pass


def download(url, name, size, sha, progress, cancelled, opener=None):
    """opener(url) — подмена сети в проверках: отдаёт файл целиком, без докачки."""
    target = folder() / name
    ready = lambda: target.is_file() and target.stat().st_size == size
    if ready():
        return
    folder().mkdir(parents=True, exist_ok=True)
    turn = Turn(name)
    while not turn.take():      # тот же файл уже качают: ждём, а не качаем второй раз
        _sleep(.5, cancelled)
        progress(kept(name, size) / size)
        if ready():
            return
    try:
        if not ready():
            _sweep(name)
            _load(url, target, size, sha, progress, cancelled, opener)
    except OSError as error:
        if error.errno in FULL or getattr(error, "winerror", 0) in (39, 112):
            raise Failed("на диске кончилось место, скачанное сохранено") from None
        raise Failed("не получается записать нейросеть на диск") from None
    finally:
        turn.drop()


def _load(url, target, size, sha, progress, cancelled, opener):
    part = target.with_name(target.name + ".part")
    if part.exists() and part.stat().st_size > size:
        part.unlink()
    digest, done = hashlib.sha256(), 0
    if part.exists():           # отпечаток считаем и по тому, что скачали в прошлый раз
        with open(part, "rb") as file:
            while chunk := file.read(1 << 22):
                if cancelled():
                    raise Cancelled()
                digest.update(chunk)
                done += len(chunk)
    room(size - done)
    misses = 0
    while done < size:
        before = done
        try:
            answer = opener(url) if opener else _open(url, done)
            with answer, open(part, "ab") as file:
                if done and (opener or _begins(answer) != done):    # прислали с начала
                    file.truncate(0)
                    digest, done, before = hashlib.sha256(), 0, 0
                while True:
                    if cancelled():
                        raise Cancelled()
                    try:
                        chunk = answer.read(BLOCK)
                    except OSError as error:
                        raise _Lost() from error
                    if not chunk:
                        break
                    file.write(chunk)
                    digest.update(chunk)
                    done += len(chunk)
                    progress(min(done / size, 1.0))
        except urllib.error.HTTPError as error:
            if error.code not in (408, 429) and error.code < 500:
                raise Failed(f"хранилище нейросетей ответило {error.code}, попробуй позже") from None
        except (_Lost, http.client.HTTPException, urllib.error.URLError, TimeoutError, ConnectionError):
            pass
        if done >= size or opener:
            break
        misses = 0 if done > before else misses + 1
        if misses >= TRIES:
            raise Failed("нет связи: скачанное сохранено, продолжу с этого места" if done
                         else "нейросеть не скачалась: проверь интернет")
        _sleep(min(15, 1 + 2 * misses), cancelled)
    if done != size or digest.hexdigest() != sha:
        part.unlink(missing_ok=True)        # испорченное докачивать нельзя
        raise Failed("нейросеть скачалась с ошибкой, попробуй ещё раз")
    os.replace(part, target)


class _Lost(Exception):
    pass
