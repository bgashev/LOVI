"""Настройки, история и пути приложения."""
import json
import os
import shutil
import sys
from pathlib import Path

from . import __version__

MARKER = "lovi-version.txt"


def data_dir() -> Path:
    base = os.environ.get("LOVI_DATA")
    if not base:
        if sys.platform == "darwin":
            root = str(Path.home() / "Library" / "Application Support")
        else:
            root = os.environ.get("APPDATA") or str(Path.home() / ".config")
        base = str(Path(root) / "LOVI")
    path = Path(base)
    path.mkdir(parents=True, exist_ok=True)
    return path


def models_dir() -> Path:
    """Нейросети инструментов. Обычно рядом с настройками, но человек может увезти их на другой диск:
    адрес лежит в models.where. Диск отключили — работаем с обычной папкой, а не падаем."""
    home = data_dir() / "models"
    try:
        there = Path((data_dir() / "models.where").read_text(encoding="utf-8").strip() or home)
        return there if there.is_absolute() and there.is_dir() else home
    except (OSError, ValueError):
        return home


def libs_dir() -> Path:
    """Сюда кнопка «Обновить» складывает свежие загрузчики."""
    return data_dir() / "libs"


def activate_libs() -> None:
    libs = libs_dir()
    if not libs.is_dir():
        return
    try:
        made_for = (libs / MARKER).read_text(encoding="utf-8").strip()
    except (OSError, ValueError):
        made_for = ""
    if made_for == __version__:
        sys.path.insert(0, str(libs))
    else:  # остались от прошлой версии LOVI: внутри новой загрузчики свежее
        shutil.rmtree(libs, ignore_errors=True)


def _read(name, default):
    try:
        value = json.loads((data_dir() / name).read_text(encoding="utf-8"))
        return value if isinstance(value, type(default)) else default
    except (OSError, ValueError):
        return default


def _write(name, value):
    target = data_dir() / name
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(target)


def load_settings() -> dict:
    settings = {
        "folder": str(Path.home() / "Downloads" / "LOVI"),
        "quality": "best",
        "cookies_mode": "none",
        "cookies_file": "",
        "theme": "light",
        "file_icons": "dark",  # значки файлов: dark, light, app, system
        "clip": True,  # трей и слежение за ссылками включены с первого запуска
        "links": True,        # предлагать скачать скопированную ссылку (выключается из трея)
        "shots": True,        # предлагать сохранить снимок экрана из буфера
        "shot_format": "png",
        "autostart": True,
        "heal": True,         # самолечение загрузчиков
        "gpu": True,          # считать нейросети ещё и видеокартой
    }
    stored = _read("settings.json", {})
    settings.update(stored)
    if not stored.get("gpu_default"):
        # раньше видеокарта по умолчанию была выключена и это записалось в настройки:
        # включаем один раз, дальше решает человек
        settings["gpu"] = True
        settings["gpu_default"] = True
    if not stored.get("typos_default"):
        # починка опечаток в QWERTY теперь включена у всех: включаем один раз, дальше решает человек
        settings["layout_typos"] = True
        settings["typos_default"] = True
    settings["cookies_mode"] = "browser"  # вход только через встроенный браузер
    return settings


_live = None   # настройки в памяти главного окна: оно пишет их на диск целиком


def share_settings(settings: dict):
    """Главное окно отдаёт свою копию: что сохранят в обход неё, попадёт и сюда."""
    global _live
    _live = settings


def save_settings(settings: dict):
    if _live is not None and settings is not _live:
        # иначе окно при следующем сохранении затёрло бы новое своей старой копией
        disk = load_settings()
        for name, value in settings.items():
            if name not in disk or disk[name] != value:
                _live[name] = value
    _write("settings.json", settings)


def load_history() -> list:
    return _read("history.json", [])


def save_history(items: list):
    _write("history.json", items[:200])
