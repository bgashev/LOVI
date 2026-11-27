"""Обновление загрузчиков прямо с PyPI (работает и в .exe, без pip)."""
import hashlib
import io
import json
import shutil
import urllib.request
import zipfile

from . import __version__
from .store import MARKER, libs_dir

PACKAGES = ["yt-dlp", "yt-dlp-ejs", "gallery-dl"]


def _get(url) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "LOVI"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def _wheel(name):
    meta = json.loads(_get(f"https://pypi.org/pypi/{name}/json"))
    for item in meta["urls"]:
        if item["filename"].endswith("py3-none-any.whl"):
            return meta["info"]["version"], item
    raise RuntimeError(f"нет подходящей сборки {name}")


def update_all(report=lambda text: None) -> str:
    """Скачивает всё во временную папку и подменяет разом. Нужен перезапуск."""
    target = libs_dir()
    fresh = target.with_name("libs-new")
    shutil.rmtree(fresh, ignore_errors=True)
    versions = []
    needed = {}
    # yt-dlp жёстко привязан к своей версии yt-dlp-ejs
    for name in PACKAGES:
        report(f"Загружаю {name}…")
        if name == "yt-dlp-ejs" and needed.get(name):
            meta = json.loads(_get(f"https://pypi.org/pypi/{name}/{needed[name]}/json"))
            item = next(i for i in meta["urls"] if i["filename"].endswith(".whl"))
            version = needed[name]
        else:
            version, item = _wheel(name)
        data = _get(item["url"])
        if hashlib.sha256(data).hexdigest() != item["digests"]["sha256"]:
            raise RuntimeError(f"{name}: контрольная сумма не совпала")
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            archive.extractall(fresh)
            for member in archive.namelist():
                if name == "yt-dlp" and member.endswith(".dist-info/METADATA"):
                    for line in archive.read(member).decode().splitlines():
                        if line.startswith("Requires-Dist: yt-dlp-ejs=="):
                            needed["yt-dlp-ejs"] = line.split("==")[1].split(";")[0].strip()
        versions.append(f"{name} {version}")
    (fresh / MARKER).write_text(__version__, encoding="utf-8")
    old = target.with_name("libs-old")
    shutil.rmtree(old, ignore_errors=True)
    if target.exists():
        target.rename(old)
    fresh.rename(target)
    shutil.rmtree(old, ignore_errors=True)
    return ", ".join(versions)
