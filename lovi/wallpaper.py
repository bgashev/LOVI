"""«Установить как»: картинка — на рабочий стол или на экран блокировки."""
import os
import subprocess
import sys
import time

from . import store

# экран блокировки меняет только сама Windows (WinRT): зовём её через PowerShell
LOCK = r'''
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.System.UserProfile.LockScreen, Windows.System.UserProfile, ContentType = WindowsRuntime]
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
$ways = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq "AsTask" -and $_.GetParameters().Count -eq 1 }
$give = ($ways | Where-Object { $_.GetParameters()[0].ParameterType.Name -eq "IAsyncOperation`1" })[0]
$done = ($ways | Where-Object { $_.GetParameters()[0].ParameterType.Name -eq "IAsyncAction" })[0]
$ask = $give.MakeGenericMethod([Windows.Storage.StorageFile]).Invoke($null, @([Windows.Storage.StorageFile]::GetFileFromPathAsync($env:LOVI_PICTURE)))
$null = $ask.Wait(8000)
$set = $done.Invoke($null, @([Windows.System.UserProfile.LockScreen]::SetImageFileAsync($ask.Result)))
if (-not $set.Wait(8000)) { exit 1 }
'''


def places():
    """Что умеет эта система: [(ключ, название)]."""
    if sys.platform == "win32":
        return [("desk", "Обои рабочего стола"), ("lock", "Экран блокировки")]
    if sys.platform == "darwin":
        return [("desk", "Обои рабочего стола")]
    return []


def keep(image, where):
    """Своя копия: исходник могут убрать или переименовать, а обои должны остаться. image — QImage."""
    folder = store.data_dir() / "wallpaper"
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob(where + "-*"):
        try:
            old.unlink()
        except OSError:
            pass
    target = folder / f"{where}-{int(time.time())}.{'png' if image.hasAlphaChannel() else 'jpg'}"
    if not image.save(str(target), None, 95):
        raise OSError("картинка не сохранилась")
    return str(target)


def put(image, where):
    """Поставить. Ошибка — исключение с понятными словами."""
    path = keep(image, where)
    if sys.platform == "win32" and where == "desk":
        import ctypes
        if not ctypes.windll.user32.SystemParametersInfoW(20, 0, path, 3):
            raise OSError("Windows не приняла картинку")
    elif sys.platform == "win32":
        made = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", LOCK],
                              env={**os.environ, "LOVI_PICTURE": path}, capture_output=True, timeout=40, creationflags=0x08000000)
        if made.returncode:
            raise OSError("Windows не разрешила сменить экран блокировки")
    elif sys.platform == "darwin":
        script = f'tell application "System Events" to tell every desktop to set picture to POSIX file "{path}"'
        if subprocess.run(["osascript", "-e", script], capture_output=True, timeout=40).returncode:
            raise OSError("macOS не разрешила: проверь «Конфиденциальность» → «Автоматизация»")
    else:
        raise OSError("на этой системе не умею")
