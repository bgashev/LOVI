"""Проверка и установка недостающих загрузчиков."""
import importlib
import importlib.util
import subprocess
import sys
from pathlib import Path

REQUIRED = {"yt_dlp": "yt-dlp[default]", "gallery_dl": "gallery-dl",
            "imageio_ffmpeg": "imageio-ffmpeg", "deno": "deno"}


def missing() -> list:
    if getattr(sys, "frozen", False):  # в .exe всё уже внутри
        return []
    return [package for module, package in REQUIRED.items()
            if importlib.util.find_spec(module) is None]


def install(packages) -> None:
    python = Path(sys.executable)
    if python.name.lower() == "pythonw.exe":
        python = python.with_name("python.exe")
    result = subprocess.run(
        [str(python), "-m", "pip", "install", "--disable-pip-version-check", *packages],
        capture_output=True, text=True, errors="replace", stdin=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=900)
    if result.returncode:
        lines = (result.stderr or result.stdout).strip().splitlines()
        raise RuntimeError(lines[-1][:200] if lines else "pip завершился с ошибкой")
    importlib.invalidate_caches()
    still = missing()
    if still:
        raise RuntimeError("после установки нужен перезапуск: " + ", ".join(still))
