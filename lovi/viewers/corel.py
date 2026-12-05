"""Чёткий вид макета: сам CorelDRAW печатает копию файла в PDF (только Windows).

Внутри .cdr лежит лишь маленький эскиз, поэтому крупную картинку может дать только CorelDRAW.
Открываем всегда копию: оригинал и уже открытые документы не трогаем."""
import hashlib
import os
import shutil
import subprocess
import sys
import threading

WAIT, KEEP = 150, 20
BUSY = 3  # код выхода: CorelDRAW уже открыт, без разрешения в него не лезем
_one = threading.Lock()  # CorelDRAW один: файлы по очереди

SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$had = [bool](Get-Process CorelDRW -ErrorAction SilentlyContinue)
if ($had -and $env:LOVI_FORCE -ne '1') { exit 3 }
$app = New-Object -ComObject CorelDRAW.Application
$doc = $null
try {
  $doc = $app.OpenDocument($env:LOVI_CDR)
  try { $doc.PDFSettings.PublishRange = 0 } catch {}
  $doc.PublishToPDF($env:LOVI_PDF)
} finally {
  if ($doc) { try { $doc.Dirty = $false } catch {}; $doc.Close() }
  if (-not $had) { try { if (-not $app.Visible -and $app.Documents.Count -eq 0) { $app.Quit() } } catch {} }
}
"""


class Busy(Exception):
    """CorelDRAW сейчас открыт у человека."""


def available():
    if sys.platform != "win32":
        return False
    try:
        import winreg
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, r"CorelDRAW.Application\CLSID"))
    except OSError:
        return False
    return True


def cache_name(path):
    info = os.stat(path)
    mark = f"{os.path.abspath(path)}|{info.st_mtime_ns}|{info.st_size}"
    return hashlib.sha1(mark.encode("utf-8")).hexdigest()[:20]


def _tidy(folder):
    try:
        old = sorted((os.path.join(folder, n) for n in os.listdir(folder) if n.endswith(".pdf")),
                     key=os.path.getmtime, reverse=True)[KEEP:]
        for name in old:
            os.remove(name)
    except OSError:
        pass


def export(path, folder, force=False, wanted=lambda: True, run=subprocess.run):
    """Путь к PDF со всеми листами. Busy, если CorelDRAW открыт и force=False;
    OSError, если не получилось. Готовое берётся из памяти."""
    os.makedirs(folder, exist_ok=True)
    stem = os.path.join(folder, cache_name(path))
    target = stem + ".pdf"
    if os.path.isfile(target):
        return target
    copy = stem + (os.path.splitext(path)[1] or ".cdr")
    part = stem + ".part.pdf"
    with _one:
        if not wanted():
            raise OSError("уже не нужно")
        try:
            shutil.copyfile(path, copy)
            env = dict(os.environ, LOVI_CDR=copy, LOVI_PDF=part, LOVI_FORCE="1" if force else "")
            done = run(["powershell", "-NoProfile", "-NonInteractive", "-Command", SCRIPT],
                       env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=WAIT,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if done.returncode == BUSY:
                raise Busy()
            if done.returncode or not os.path.isfile(part) or not os.path.getsize(part):
                raise OSError("CorelDRAW не отдал PDF")
            os.replace(part, target)
        except subprocess.SubprocessError as error:
            raise OSError("CorelDRAW не ответил") from error
        finally:
            for name in (copy, part):
                if os.path.exists(name):
                    try:
                        os.remove(name)
                    except OSError:
                        pass
    _tidy(folder)
    return target
