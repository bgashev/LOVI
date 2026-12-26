"""Обновление загрузчиков прямо с PyPI (работает и в .exe, без pip).

Свежий набор сначала проверяется отдельным процессом и только потом встаёт на место."""
import hashlib
import importlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

from . import __version__
from .store import MARKER, libs_dir

PACKAGES = ["yt-dlp", "yt-dlp-ejs", "gallery-dl"]
MODULES = ("yt_dlp", "yt_dlp_ejs", "gallery_dl")
ENTRY = Path(__file__).resolve().parent.parent / "main.py"


def _get(url) -> bytes:
    from . import appupdate  # там уже решены сертификаты на всех системах
    with appupdate._open(url) as response:
        return response.read()


def _meta(name, version=""):
    tail = f"/{version}" if version else ""
    return json.loads(_get(f"https://pypi.org/pypi/{name}{tail}/json"))


def _wheel(meta):
    for item in meta["urls"]:
        if item["filename"].endswith("py3-none-any.whl"):
            return item
    raise RuntimeError(f"нет подходящей сборки {meta['info']['name']}")


def number(version) -> tuple:
    """«2025.09.05» и «2025.9.5» — одно и то же."""
    return tuple(int(x) for x in re.findall(r"\d+", str(version)))


def current() -> dict:
    """Версии загрузчиков, которые работают прямо сейчас."""
    from gallery_dl.version import __version__ as photo
    from yt_dlp.version import __version__ as video
    return {"yt-dlp": video, "gallery-dl": photo}


def outdated() -> bool:
    return any(number(_meta(name)["info"]["version"]) > number(have)
               for name, have in current().items())


def fresh_dir() -> Path:
    return libs_dir().with_name("libs-new")


def fetch(report=lambda text: None) -> str:
    """Скачивает свежий набор в отдельную папку. Возвращает его версии."""
    fresh = fresh_dir()
    shutil.rmtree(fresh, ignore_errors=True)
    versions, needed = [], ""
    for name in PACKAGES:
        report(f"Загружаю {name}…")
        # yt-dlp жёстко привязан к своей версии yt-dlp-ejs
        meta = _meta(name, needed if name == "yt-dlp-ejs" else "")
        item = _wheel(meta)
        data = _get(item["url"])
        if hashlib.sha256(data).hexdigest() != item["digests"]["sha256"]:
            raise RuntimeError(f"{name}: контрольная сумма не совпала")
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            archive.extractall(fresh)
        if name == "yt-dlp":
            for line in meta["info"].get("requires_dist") or []:
                found = re.match(r"yt-dlp-ejs\s*==\s*([\w.]+)", line)
                if found:
                    needed = found[1]
        versions.append(f"{name} {meta['info']['version']}")
    (fresh / MARKER).write_text(__version__, encoding="utf-8")
    return ", ".join(versions)


def verify(folder) -> None:
    """Запускает отдельную копию LOVI на новом наборе: сломанный не пройдёт."""
    command = [sys.executable]
    if not getattr(sys, "frozen", False):
        command.append(str(ENTRY))
    result = subprocess.run(
        command + ["--engine-check", str(folder)], stdin=subprocess.DEVNULL,
        capture_output=True, timeout=180,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode:
        raise RuntimeError("новые загрузчики не прошли проверку, остаются прежние")


def check_engine(folder) -> int:
    """Тело той самой проверки (дочерний процесс)."""
    folder = os.path.realpath(folder)
    sys.path.insert(0, folder)
    for name in MODULES:
        module = importlib.import_module(name)
        if not os.path.realpath(module.__file__).startswith(folder + os.sep):
            raise RuntimeError(f"{name} загрузился не из новой папки")
    import gallery_dl.extractor
    import yt_dlp
    from yt_dlp.extractor import gen_extractor_classes
    if len(list(gen_extractor_classes())) < 500:
        raise RuntimeError("мало экстракторов")
    with yt_dlp.YoutubeDL({"quiet": True}):
        pass
    if gallery_dl.extractor.find("https://www.pinterest.com/pin/1/") is None:
        raise RuntimeError("gallery-dl не узнаёт ссылки")
    return 0


def swap() -> None:
    """Ставит проверенный набор на место; при сбое возвращает прежний."""
    target, fresh = libs_dir(), fresh_dir()
    old = target.with_name("libs-old")
    shutil.rmtree(old, ignore_errors=True)
    if target.exists():
        target.rename(old)
    try:
        fresh.rename(target)
    except OSError:
        if old.exists():
            old.rename(target)
        raise
    shutil.rmtree(old, ignore_errors=True)


def reload() -> None:
    """Забываем загруженные модули: следующий import возьмёт свежие, без перезапуска."""
    path = str(libs_dir())
    if path in sys.path:
        sys.path.remove(path)
    sys.path.insert(0, path)
    for name in list(sys.modules):
        if name.split(".")[0] in MODULES:
            del sys.modules[name]
    for name in list(sys.path_importer_cache):
        if name.startswith(path):
            del sys.path_importer_cache[name]
    importlib.invalidate_caches()
