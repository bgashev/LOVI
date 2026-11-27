"""Обновление самой программы из релизов GitHub."""
import hashlib
import json
import os
import ssl
import subprocess
import sys
import urllib.error
import urllib.request

from . import __version__
from .store import data_dir

REPO = "bgashev/LOVI"
SETUP = "LOVI-Setup.exe"
LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"


def enabled() -> bool:
    """Обновляется только установленная .exe-версия."""
    return os.name == "nt" and bool(getattr(sys, "frozen", False))


def _open(url):
    context = ssl.create_default_context()  # сертификаты Windows
    try:
        import certifi
        context.load_verify_locations(certifi.where())  # и запасной набор
    except Exception:
        pass
    request = urllib.request.Request(url, headers={"User-Agent": "LOVI"})
    return urllib.request.urlopen(request, timeout=30, context=context)


def number(version: str) -> tuple:
    parts = [int(p) for p in version.strip().lstrip("vV").split(".")]
    while parts and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


def pick(release: dict, current: str = __version__):
    """Описание обновления из ответа GitHub или None, если обновляться нечем."""
    try:
        tag = release["tag_name"]
        if number(tag) <= number(current):
            return None
    except (KeyError, ValueError, AttributeError):
        return None
    files = {a.get("name"): a for a in release.get("assets") or []}
    if SETUP not in files or SETUP + ".sha256" not in files:
        return None
    return {"version": tag.lstrip("vV"), "url": files[SETUP]["browser_download_url"],
            "sum": files[SETUP + ".sha256"]["browser_download_url"]}


def check():
    try:
        with _open(LATEST) as response:
            return pick(json.load(response))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:  # релизов ещё нет
            return None
        raise


def download(release: dict, report=lambda percent: None):
    """Качает установщик и сверяет контрольную сумму."""
    folder = data_dir() / "update"
    folder.mkdir(parents=True, exist_ok=True)
    target, part = folder / SETUP, folder / (SETUP + ".part")
    with _open(release["sum"]) as response:
        expected = response.read(200).decode("ascii").split()[0].lower()
    digest, done, shown = hashlib.sha256(), 0, -1
    with _open(release["url"]) as response, open(part, "wb") as file:
        total = int(response.headers.get("Content-Length") or 0)
        while chunk := response.read(262144):
            file.write(chunk)
            digest.update(chunk)
            done += len(chunk)
            percent = done * 100 // total if total else 0
            if percent != shown:
                shown = percent
                report(percent)
    if digest.hexdigest() != expected:
        part.unlink(missing_ok=True)
        raise RuntimeError("файл скачался с ошибкой, попробуй ещё раз")
    part.replace(target)
    return target


def install(path) -> None:
    """Запускает тихую установку. Программу после этого нужно сразу закрыть."""
    env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")
    flags = (getattr(subprocess, "DETACHED_PROCESS", 0)
             | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
    subprocess.Popen([str(path), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART",
                      "/CLOSEAPPLICATIONS", "/FORCECLOSEAPPLICATIONS"],
                     env=env, close_fds=True, creationflags=flags)
