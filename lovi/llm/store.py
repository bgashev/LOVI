"""Модели на диске: узнать файлы у Hugging Face, скачать с докачкой, проверить, удалить."""
import hashlib
import json
import os
import re
import shutil
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from ..store import data_dir
from ..toolwork import Cancelled, Failed
from . import catalog

HOST = "https://huggingface.co"
FALLBACK = ("Q4_K_M", "Q4_0", "MXFP4", "Q8_0")
SPLIT = re.compile(r"-(\d{5})-of-(\d{5})\.gguf$", re.I)


def default_folder() -> Path:
    # гигабайты не должны ездить в «перемещаемом профиле» Windows
    if sys.platform == "win32" and not os.environ.get("LOVI_DATA"):
        local = os.environ.get("LOCALAPPDATA")
        if local:
            return Path(local) / "LOVI" / "models"
    return data_dir() / "llm"


def _open(url, start=0, timeout=60):
    headers = {"User-Agent": "LOVI-Studio"}
    if start:
        headers["Range"] = f"bytes={start}-"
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
                or "draft" in name:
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


def remote_files(model):
    url = f"{HOST}/api/models/{model['repo']}/tree/main?recursive=true"
    try:
        with _open(url) as answer:
            tree = json.load(answer)
    except urllib.error.HTTPError as error:
        raise Failed(f"хранилище моделей ответило {error.code}") from error
    except (OSError, ValueError) as error:
        raise Failed("нет связи с хранилищем моделей, проверь интернет") from error
    files = pick(tree, model["quant"])
    if not files:
        raise Failed("в хранилище не нашлось нужного файла модели")
    return files


class Store:
    def __init__(self, folder=None):
        self.folder = Path(folder) if folder else default_folder()

    def place(self, key) -> Path:
        return self.folder / key

    def _meta(self, key):
        try:
            return json.loads((self.place(key) / "model.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def path(self, key):
        """Файл модели для движка или None, если она не скачана целиком."""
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
        return sum(f.stat().st_size for f in place.iterdir()
                   if f.suffix in (".part", ".gguf"))

    def size(self, key) -> int:
        place = self.place(key)
        return sum(f.stat().st_size for f in place.iterdir()) if place.is_dir() else 0

    def remove(self, key):
        shutil.rmtree(self.place(key), ignore_errors=True)

    def download(self, key, progress, cancelled):
        """Скачать модель (или продолжить), проверить контрольную сумму."""
        model = catalog.find(key)
        progress(0.0, "Узнаю размер")
        files = remote_files(model)
        place = self.place(key)
        place.mkdir(parents=True, exist_ok=True)
        total = sum(size for _, size, _ in files)
        have = self.partial(key)
        if total - have > shutil.disk_usage(place).free - 500_000_000:
            raise Failed(f"на диске не хватит места: нужно {total / 1e9:.1f} ГБ")
        done = 0
        names = []
        for path, size, digest in files:
            name = path.rsplit("/", 1)[-1]
            target = place / name
            names.append((name, size))
            if not (target.is_file() and target.stat().st_size == size):
                url = f"{HOST}/{model['repo']}/resolve/main/{urllib.parse.quote(path)}"
                self._fetch(url, target, size, digest, done, total, progress, cancelled)
            done += size
        (place / "model.json").write_text(json.dumps(
            {"repo": model["repo"], "files": names}, ensure_ascii=False), encoding="utf-8")
        return self.path(key)

    def _fetch(self, url, target, size, digest, done, total, progress, cancelled):
        part = target.with_name(target.name + ".part")
        check = hashlib.sha256()
        start = 0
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
        except (OSError, ValueError) as error:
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


def fit(gb, ram) -> str:
    """"ok" — пойдёт легко, "tight" — впритык, "no" — не потянет."""
    if not ram:
        return "tight"
    need = gb * 1.15 + 1.2
    if need <= ram * .6:
        return "ok"
    return "tight" if need <= ram * .85 else "no"
