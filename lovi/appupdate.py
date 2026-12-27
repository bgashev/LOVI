"""Обновление самой программы из релизов GitHub.

Ходим по обычным ссылкам github.com, а не в API: у API лимит 60 запросов в час
на один IP, а у провайдера один адрес бывает общим на многих."""
import hashlib
import os
import ssl
import subprocess
import sys
import urllib.error
import urllib.request

from . import __version__
from .store import data_dir

REPO = "bgashev/LOVI"
MAC = sys.platform == "darwin"
SETUP = "LOVI-mac.dmg" if MAC else "LOVI-Setup.exe"  # у каждой системы свой файл релиза
RELEASES = f"https://github.com/{REPO}/releases"
LATEST = RELEASES + "/latest"  # переадресует на страницу свежего релиза


def enabled() -> bool:
    """Обновляется только собранная программа, не запуск из исходников."""
    return (os.name == "nt" or MAC) and bool(getattr(sys, "frozen", False))


def certificates():
    context = ssl.create_default_context()  # сертификаты Windows
    try:
        import certifi
        context.load_verify_locations(certifi.where())  # и запасной набор
    except Exception:
        pass
    return context


def _open(url):
    request = urllib.request.Request(url, headers={"User-Agent": "LOVI"})
    return urllib.request.urlopen(request, timeout=30, context=certificates())


def number(version: str) -> tuple:
    parts = [int(p) for p in version.strip().lstrip("vV").split(".")]
    while parts and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


def pick(address: str, current: str = __version__):
    """Описание обновления по адресу свежего релиза или None, если обновляться нечем."""
    head, mark, tag = address.partition("/releases/tag/")
    if not mark:  # релизов ещё нет
        return None
    try:
        if number(tag) <= number(current):
            return None
    except ValueError:
        return None
    files = f"{RELEASES}/download/{tag}/{SETUP}"
    return {"version": tag.lstrip("vV"), "url": files, "sum": files + ".sha256"}


def check():
    with _open(LATEST) as response:
        return pick(response.geturl())


def reason(error: Exception) -> str:
    """Настоящая причина неудачи человеческими словами."""
    if isinstance(error, urllib.error.HTTPError):
        return f"GitHub ответил ошибкой {error.code}. Попробуй позже."
    inner = getattr(error, "reason", error)
    if isinstance(inner, ssl.SSLCertVerificationError):
        return "Сертификат GitHub не прошёл проверку. Проверь дату, VPN, антивирус и файл hosts."
    if isinstance(error, urllib.error.URLError) or isinstance(inner, (TimeoutError, ConnectionError)):
        return "Нет связи с github.com. Проверь интернет или VPN."
    if isinstance(error, PermissionError):
        if MAC:
            return "macOS не дала заменить программу. Перетащи LOVI в «Программы»."
        return "Windows не дал записать файл обновления. Проверь антивирус."
    return str(error)[:160] or type(error).__name__


def checksum(path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as file:
        while chunk := file.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def download(release: dict, report=lambda done, total: None):
    """Качает установщик и сверяет контрольную сумму."""
    folder = data_dir() / "update"
    folder.mkdir(parents=True, exist_ok=True)
    target, part = folder / SETUP, folder / (SETUP + ".part")
    with _open(release["sum"]) as response:
        expected = response.read(200).decode("ascii").split()[0].lower()
    if target.is_file() and checksum(target) == expected:  # уже скачан в прошлый раз
        return target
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
                report(done, total)
    if digest.hexdigest() != expected:
        part.unlink(missing_ok=True)
        raise RuntimeError("файл скачался с ошибкой, попробуй ещё раз")
    part.replace(target)
    return target


def install(path, relaunch=None) -> None:
    """Запускает тихую установку. Программу после этого нужно сразу закрыть.

    relaunch: None — обычное обновление по кнопке (окно установщика, потом открыть LOVI);
    "tray", "light" или "" — автообновление без окон: вернуться в трей, в фон или не запускаться."""
    if MAC:
        from . import macupdate
        return macupdate.install(path, relaunch)
    env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")
    flags = (getattr(subprocess, "DETACHED_PROCESS", 0)
             | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
    how = ["/SILENT"] if relaunch is None else [
        "/VERYSILENT", f"/RELAUNCH={relaunch}" if relaunch else "/NORUN=1"]
    subprocess.Popen([str(path), *how, "/SUPPRESSMSGBOXES", "/NORESTART",
                      "/CLOSEAPPLICATIONS", "/FORCECLOSEAPPLICATIONS"],
                     env=env, close_fds=True, creationflags=flags)
