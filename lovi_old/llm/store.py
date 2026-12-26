"""Модели на диске: узнать файлы у Hugging Face, скачать с докачкой, проверить, удалить."""
import errno
import hashlib
import http.client
import json
import os
import re
import shutil
import ssl
import sys
import tarfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from ..analysis import words
from ..store import data_dir
from ..toolwork import Cancelled, Failed
from . import catalog, fetch, media, hear

HOST = "https://huggingface.co"
BIG = 48 << 20  # крупнее этого качаем несколькими соединениями
FALLBACK = ("Q4_K_M", "Q4_0", "MXFP4", "Q8_0")
SPLIT = re.compile(r"-(\d{5})-of-(\d{5})\.gguf$", re.I)


def default_folder() -> Path:
    # гигабайты не должны ездить в «перемещаемом профиле» Windows
    if sys.platform == "win32" and not os.environ.get("LOVI_DATA"):
        local = os.environ.get("LOCALAPPDATA")
        if local:
            return Path(local) / "LOVI" / "models"
    return data_dir() / "llm"


def _open(url, start=0, timeout=60, end=0):
    headers = {"User-Agent": "LOVI-Studio"}
    if start or end:
        headers["Range"] = f"bytes={start}-{end - 1 if end else ''}"
    context = None
    if url.startswith("https:"):
        try:
            import certifi
            context = ssl.create_default_context(cafile=certifi.where())
        except ImportError:
            context = ssl.create_default_context()
    return urllib.request.urlopen(urllib.request.Request(url, headers=headers),
                                  timeout=timeout, context=context)


def pick(tree, quant):
    """Из списка файлов репозитория выбрать нужные .gguf: [(путь, размер, sha256)]."""
    found = []
    for item in tree:
        path = item.get("path", "")
        low = path.lower()
        if item.get("type") != "file" or not low.endswith(".gguf"):
            continue
        name = low.rsplit("/", 1)[-1]
        if name.startswith(("mmproj", "mtp")) or "mmproj" in name or "-mtp" in name \
                or "draft" in name or name.startswith("dflash") or low.startswith("mtp/"):
            continue
        lfs = item.get("lfs") or {}
        found.append((path, int(lfs.get("size") or item.get("size") or 0), lfs.get("oid", "")))
    for want in (quant, *FALLBACK):
        match = sorted((f for f in found if re.search(
            r"(?<![a-z0-9])" + re.escape(want.lower()) + r"(?![a-z0-9_])", f[0].lower())),
            key=lambda f: (len(f[0]), f[0]))
        if match:
            first = match[0]
            part = SPLIT.search(first[0])
            if part:
                head = first[0][:part.start()]
                return sorted(f for f in found if f[0].startswith(head) and SPLIT.search(f[0]))
            return [first]
    return []


def remote_tree(repo):
    url = f"{HOST}/api/models/{repo}/tree/main?recursive=true"
    try:
        with _open(url) as answer:
            return json.load(answer)
    except urllib.error.HTTPError as error:
        raise Failed(f"хранилище моделей ответило {error.code}") from error
    except (OSError, ValueError) as error:
        raise Failed("нет связи с хранилищем моделей, проверь интернет") from error


def remote_part(repo, path):
    """Один конкретный файл репозитория: (размер, sha256)."""
    for item in remote_tree(repo):
        if item.get("path") == path:
            lfs = item.get("lfs") or {}
            return int(lfs.get("size") or item.get("size") or 0), lfs.get("oid", "")
    raise Failed(f"в хранилище нет файла {path.rsplit('/', 1)[-1]}")


def downloads(model):
    """Что качать: [(адрес, имя файла, размер, sha256)]."""
    if "archive" in model:
        url, size = model["archive"]
        return [(url, url.rsplit("/", 1)[-1], size, "")] + [(*extra, "") for extra in
                                                            model.get("extra", ())]
    if "files" in model:
        return [(*item, "") for item in model["files"]]
    if "parts" in model:
        return [(f"{HOST}/{repo}/resolve/main/{urllib.parse.quote(path)}",
                 path.rsplit("/", 1)[-1], *remote_part(repo, path))
                for repo, path, _ in model["parts"]]
    return [(f"{HOST}/{model['repo']}/resolve/main/{urllib.parse.quote(path)}",
             path.rsplit("/", 1)[-1], size, digest)
            for path, size, digest in remote_files(model)]


def pick_eyes(tree):
    """«Глаз» модели чата (mmproj): с ним она читает картинки и текст с экрана.
    Берём самый лёгкий из годных: Q8, потом F16, потом BF16. (путь, размер, sha256) или None."""
    found = []
    for item in tree:
        path = item.get("path", "")
        name = path.lower().rsplit("/", 1)[-1]
        if item.get("type") == "file" and name.endswith(".gguf") and "mmproj" in name:
            lfs = item.get("lfs") or {}
            rank = next((i for i, w in enumerate(("q8_0", "f16", "bf16", "f32")) if w in name), 9)
            found.append((rank, path, int(lfs.get("size") or item.get("size") or 0),
                          lfs.get("oid", "")))
    if not found:
        return None
    _, path, size, digest = min(found)
    return path, size, digest


def has_eyes(model):
    """Модель чата из витрины, у которой бывает «глаз» (умеет смотреть на картинки)."""
    return bool(model) and model.get("key") in catalog.SEES


def remote_files(model):
    tree = remote_tree(model["repo"])
    files = pick(tree, model["quant"])
    if not files:
        raise Failed("в хранилище не нашлось нужного файла модели")
    eyes = pick_eyes(tree) if has_eyes(model) else None
    return files + [eyes] if eyes else files   # «глаз» последним: первым идёт сама модель


RECONNECTS = 60     # попыток подряд без единого нового байта (около получаса)
LOST = re.compile(r"связь оборвалась|не целиком|нет связи|повреждён при скачивании")


class Store:
    def __init__(self, folder=None):
        self.folder = Path(folder) if folder else default_folder()
        self.seen = {}   # ключ -> (когда проверили, путь): диск не дёргаем на каждый кадр

    def refresh(self):
        self.seen.clear()

    def place(self, key) -> Path:
        return self.folder / key

    def _meta(self, key):
        try:
            return json.loads((self.place(key) / "model.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def path(self, key):
        """Файл модели для движка или None, если она не скачана целиком."""
        known = self.seen.get(key)
        now = time.monotonic()
        if known and now - known[0] < 2.0:
            return known[1]
        found = self.look(key)
        self.seen[key] = (now, found)
        return found

    def look(self, key):
        if key.startswith("file:"):
            return key[5:] if os.path.isfile(key[5:]) else None
        meta = self._meta(key)
        if not meta:
            return None
        files = [self.place(key) / name for name, _ in meta.get("files", [])]
        if not files or any(not f.is_file() or f.stat().st_size != size
                            for f, (_, size) in zip(files, meta["files"])):
            return None
        return str(files[0])

    def partial(self, key) -> int:
        """Сколько байт уже лежит у недокачанной модели."""
        if self.path(key):
            return 0
        place = self.place(key)
        if not place.is_dir():
            return 0
        return sum(fetch.kept(f) if f.suffix == ".part" else f.stat().st_size
                   for f in place.iterdir()
                   if f.suffix in (".part", ".gguf", ".safetensors"))

    def size(self, key) -> int:
        place = self.place(key)
        return sum(f.stat().st_size for f in place.rglob("*") if f.is_file()) if place.is_dir() else 0

    def remove(self, key):
        shutil.rmtree(self.place(key), ignore_errors=True)
        self.refresh()

    def download(self, key, progress, cancelled):
        """Скачать модель (или продолжить), проверить контрольную сумму."""
        model = catalog.find(key) or media.find(key) or hear.find(key) or words.find(key)
        progress(0.0, "Узнаю размер")
        files = None
        for attempt in range(1, RECONNECTS + 1):   # список файлов тоже берётся из сети
            try:
                files = downloads(model)
                break
            except Failed as problem:
                if not LOST.search(str(problem)) or attempt == RECONNECTS:
                    raise
                for left in range(min(30, 2 * attempt), 0, -1):
                    if cancelled():
                        raise Cancelled()
                    progress(0.0, f"Нет связи · пробую снова через {left} с")
                    time.sleep(1)
        place = self.place(key)
        place.mkdir(parents=True, exist_ok=True)
        total = sum(size for _, _, size, _ in files)
        have = self.partial(key)
        if total - have > shutil.disk_usage(place).free - 500_000_000:
            raise Failed(f"на диске не хватит места: нужно {total / 1e9:.1f} ГБ")
        done = 0
        names = []
        meta = self._meta(key) or {}
        old, sums = meta.get("sha") or {}, {}
        for url, name, size, digest in files:
            target = place / name
            names.append((name, size))
            if digest:
                sums[name] = digest
            stale = bool(digest and old.get(name) and old[name] != digest)  # вышла новая сборка
            if stale or not (target.is_file() and target.stat().st_size == size):
                self._fetch(url, target, size, digest, done, total, progress, cancelled)
            done += size
        if "archive" in model:
            progress(1.0, "Распаковываю")
            archive = place / names[0][0]
            try:
                with tarfile.open(archive) as box:
                    box.extractall(place, filter="data")
            except (OSError, tarfile.TarError) as error:
                archive.unlink(missing_ok=True)
                raise Failed("архив повреждён, скачай ещё раз") from error
            archive.unlink()
            names = [(f.relative_to(place).as_posix(), f.stat().st_size)
                     for mask in ("*.onnx*", "tokens.txt", "tts.json", "*.bin")
                     for f in sorted(place.rglob(mask))]
        (place / "model.json").write_text(json.dumps(
            {"repo": model.get("repo", ""), "files": names, "sha": sums}, ensure_ascii=False),
            encoding="utf-8")
        self.refresh()
        if "archive" not in model:  # прошлая сборка под другим именем больше не нужна
            kept = {name for name, _ in names}
            for extra in place.iterdir():
                if extra.name.lower().startswith("mmproj") and has_eyes(model):
                    continue   # «глаз», докачанный отдельно, остаётся с моделью
                if extra.suffix in (".gguf", ".safetensors") and extra.name not in kept:
                    extra.unlink(missing_ok=True)
        return self.path(key)

    def eyes(self, key):
        """Путь к скачанному «глазу» модели или пустая строка."""
        path = self.path(key)
        if not path:
            return ""
        from .engine import eyes_beside
        return eyes_beside(path)

    def fetch_eyes(self, key, progress, cancelled):
        """Докачать к уже скачанной модели чата один «глаз» (~0,7–0,9 ГБ)."""
        model = catalog.find(key)
        if not has_eyes(model) or not self.path(key):
            raise Failed("эта модель не умеет смотреть на картинки")
        progress(0.0, "Узнаю размер")
        found = pick_eyes(remote_tree(model["repo"]))
        if not found:
            raise Failed("в хранилище нет «глаза» для этой модели")
        path, size, digest = found
        place, name = self.place(key), path.rsplit("/", 1)[-1]
        if size > shutil.disk_usage(place).free - 300_000_000:
            raise Failed(f"на диске не хватит места: нужно {size / 1e9:.1f} ГБ")
        target = place / name
        if not (target.is_file() and target.stat().st_size == size):
            url = f"{HOST}/{model['repo']}/resolve/main/{urllib.parse.quote(path)}"
            self._fetch(url, target, size, digest, 0, size, progress, cancelled)
        meta = self._meta(key) or {}
        files = [f for f in meta.get("files", []) if f[0] != name] + [[name, size]]
        meta.update(files=files, sha={**(meta.get("sha") or {}), **({name: digest} if digest else {})})
        (place / "model.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
        self.refresh()
        return str(target)

    def _fetch_parallel(self, url, target, part, size, digest, done, total, progress,
                        cancelled):
        def report(got, speed):
            all_got = done + got
            text = f"{all_got / 1e9:.2f} из {total / 1e9:.2f} ГБ"
            progress(min(1.0, all_got / total),
                     text + (f" · {fetch.speed_text(speed)}" if speed > 0 else ""))

        if not fetch.parallel(lambda a, b: _open(url, a, end=b), part, size, report, cancelled):
            return False  # сервер не отдаёт куски
        if digest:
            progress(min(1.0, (done + size) / total), "Проверяю скачанное")
            check = hashlib.sha256()
            with open(part, "rb") as file:
                for chunk in iter(lambda: file.read(1 << 22), b""):
                    if cancelled():
                        raise Cancelled()
                    check.update(chunk)
        fetch.plan_path(part).unlink(missing_ok=True)
        if part.stat().st_size != size or (digest and check.hexdigest() != digest):
            part.unlink(missing_ok=True)
            raise Failed("файл повреждён при скачивании, удалил его. Скачай ещё раз")
        part.replace(target)
        return True

    def _fetch(self, url, target, size, digest, done, total, progress, cancelled):
        """Обрыв связи не конец: переподключаемся сами и докачиваем с того же места.
        Пока файл растёт, попытки не кончаются; сдаёмся после долгой тишины."""
        part = target.with_name(target.name + ".part")

        def kept():
            try:
                return fetch.kept(part)
            except OSError:
                return 0

        attempt, best, spoiled = 0, kept(), 0
        while True:
            try:
                return self._fetch_once(url, target, size, digest, done, total, progress,
                                        cancelled)
            except Failed as problem:
                cause = problem.__cause__
                cause = getattr(cause, "__cause__", None) or cause
                if getattr(cause, "errno", None) == errno.ENOSPC:
                    raise Failed("на диске кончилось место: освободи и нажми «Продолжить»") from cause
                spoiled += "повреждён" in str(problem)
                have = kept()
                attempt = 1 if have > best else attempt + 1
                best = max(best, have)
                if not LOST.search(str(problem)) or attempt >= RECONNECTS or spoiled > 1:
                    raise
            pause = min(30, 2 * attempt)
            for left in range(pause, 0, -1):
                if cancelled():
                    raise Cancelled()
                progress(min(1.0, (done + best) / total) if total else 0.0,
                         f"Связь оборвалась · докачаю через {left} с (попытка {attempt})")
                time.sleep(1)

    def _fetch_once(self, url, target, size, digest, done, total, progress, cancelled):
        part = target.with_name(target.name + ".part")
        check = hashlib.sha256()
        start = 0
        if size > BIG or fetch.plan_path(part).exists():
            if self._fetch_parallel(url, target, part, size, digest, done, total, progress,
                                    cancelled):
                return
        if part.is_file() and part.stat().st_size <= size:
            progress(done / total, "Проверяю скачанное")
            with open(part, "rb") as old:
                for chunk in iter(lambda: old.read(1 << 22), b""):
                    if cancelled():
                        raise Cancelled()
                    check.update(chunk)
                    start += len(chunk)
        try:
            if start < size:
                with _open(url, start) as answer:
                    if start and answer.status != 206:  # докачку не дали: сначала
                        start, check = 0, hashlib.sha256()
                    with open(part, "ab" if start else "wb") as out:
                        while True:
                            if cancelled():
                                raise Cancelled()
                            chunk = answer.read(1 << 20)
                            if not chunk:
                                break
                            out.write(chunk)
                            check.update(chunk)
                            start += len(chunk)
                            got = done + start
                            progress(min(1.0, got / total),
                                     f"{got / 1e9:.2f} из {total / 1e9:.2f} ГБ")
        except Cancelled:
            raise
        except (OSError, ValueError, http.client.HTTPException) as error:
            raise Failed("связь оборвалась. Нажми «Продолжить»: докачаю с этого места") from error
        if start < size:
            raise Failed("файл пришёл не целиком. Нажми «Продолжить»")
        if start != size or (digest and check.hexdigest() != digest):
            part.unlink(missing_ok=True)
            raise Failed("файл повреждён при скачивании, удалил его. Скачай ещё раз")
        part.replace(target)


def memory_gb() -> float:
    """Сколько оперативной памяти в компьютере."""
    try:
        if sys.platform == "win32":
            import ctypes

            class Status(ctypes.Structure):
                _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong),
                            ("total", ctypes.c_ulonglong), ("rest", ctypes.c_ulonglong * 6)]

            status = Status()
            status.length = ctypes.sizeof(status)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
            return status.total / 2 ** 30
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2 ** 30
    except (OSError, ValueError, AttributeError):
        return 0.0


def video_gb() -> float:
    """Память самой большой видеокарты (только Windows: спрашиваем реестр)."""
    best = 0
    if sys.platform == "win32":
        import winreg
        root = (r"SYSTEM\CurrentControlSet\Control\Class"
                r"\{4d36e968-e325-11ce-bfc1-08002be10318}")
        for number in range(8):
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, rf"{root}\{number:04d}") as key:
                    size = winreg.QueryValueEx(key, "HardwareInformation.qwMemorySize")[0]
                best = max(best, int.from_bytes(size, "little") if isinstance(size, bytes) else size)
            except OSError:
                continue
    return best / 2 ** 30


def fast_chip() -> bool:
    """Есть ли на чём быстро считать 9B: видеокарта от 6 ГБ или Apple Silicon."""
    if sys.platform == "darwin":
        import platform
        return platform.machine() == "arm64"
    return video_gb() >= 5.5


def fit(gb, ram) -> str:
    """"ok" — пойдёт легко, "tight" — впритык, "no" — не потянет."""
    if not ram:
        return "tight"
    need = gb * 1.15 + 1.2
    if need <= ram * .6:
        return "ok"
    return "tight" if need <= ram * .85 else "no"
