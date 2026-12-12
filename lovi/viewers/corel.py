"""Чёткий вид макета: сам CorelDRAW печатает копию файла в PDF (только Windows).

Внутри .cdr лежит лишь маленький эскиз, поэтому крупную картинку может дать только CorelDRAW.
Открываем всегда копию: оригинал и уже открытые документы не трогаем."""
import hashlib
import os
import shutil
import subprocess
import sys
import threading
import time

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


def _log(log, text):
    """Строка в журнал выгрузок: по нему видно, почему чёткий вид не получился."""
    if not log:
        return
    try:
        os.makedirs(os.path.dirname(log), exist_ok=True)
        if os.path.isfile(log) and os.path.getsize(log) > 200_000:
            os.replace(log, log + ".old")
        with open(log, "a", encoding="utf-8") as file:
            file.write(time.strftime("%Y-%m-%d %H:%M:%S ") + text + "\n")
    except OSError:
        pass


def export(path, folder, force=False, wanted=lambda: True, run=subprocess.run, log="",
           tries=2):
    """Путь к PDF со всеми листами. Busy, если CorelDRAW открыт и force=False;
    OSError, если не получилось (одна повторная попытка: сразу после запуска COM-класс
    CorelDRAW иногда ещё не готов). Готовое берётся из памяти."""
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
            reason = ""
            for attempt in range(max(1, tries)):
                begun = time.time()
                try:
                    done = run(["powershell", "-NoProfile", "-NonInteractive", "-Command", SCRIPT],
                               env=env, stdin=subprocess.DEVNULL, capture_output=True,
                               timeout=WAIT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                except subprocess.TimeoutExpired:
                    reason = f"CorelDRAW не ответил за {WAIT} с"
                    _log(log, f"{os.path.basename(path)}: {reason} (попытка {attempt + 1})")
                    continue
                except subprocess.SubprocessError as error:
                    reason = f"CorelDRAW не ответил: {error}"
                    _log(log, f"{os.path.basename(path)}: {reason}")
                    continue
                if done.returncode == BUSY:
                    _log(log, f"{os.path.basename(path)}: CorelDRAW открыт, жду")
                    raise Busy()
                if not done.returncode and os.path.isfile(part) and os.path.getsize(part):
                    os.replace(part, target)
                    _log(log, f"{os.path.basename(path)}: готово за {time.time() - begun:.1f} с")
                    break
                text = (getattr(done, "stderr", b"") or b"")
                text = text.decode("utf-8", "replace") if isinstance(text, bytes) else str(text)
                reason = " ".join(text.split())[:300] or f"код {done.returncode}"
                _log(log, f"{os.path.basename(path)}: сбой, {reason} (попытка {attempt + 1})")
                if not wanted():
                    break
            else:
                raise OSError("CorelDRAW не отдал PDF: " + reason)
            if not os.path.isfile(target):
                raise OSError("CorelDRAW не отдал PDF: " + reason)
        finally:
            for name in (copy, part):
                if os.path.exists(name):
                    try:
                        os.remove(name)
                    except OSError:
                        pass
    _tidy(folder)
    return target
