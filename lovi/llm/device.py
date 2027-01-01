"""Что LOVI AI знает о минуте и компьютере, на котором работает. Невидимая справка к вопросу человека.

Модель считает здесь же, на этом компьютере. Личного в справке нет: ни имени, ни путей, ни названий файлов,
ни места — только дата, время, часовой пояс, система и железо."""
import functools
import os
import shutil
import sys
import time

from .. import __version__
from . import store
from .. import journal

DAYS = ("понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье")
MONTHS = ("января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября",
          "ноября", "декабря")


def stamp(now=None):
    """«пятница, 1 января 2027, 02:24, UTC+05:00» по часам самого компьютера."""
    moment = time.localtime(now)
    shift = moment.tm_gmtoff or 0
    hours, minutes = divmod(abs(shift) // 60, 60)
    zone = f"UTC{'-' if shift < 0 else '+'}{hours:02d}:{minutes:02d}"
    return (f"{DAYS[moment.tm_wday]}, {moment.tm_mday} {MONTHS[moment.tm_mon - 1]} {moment.tm_year}, "
            f"{moment.tm_hour:02d}:{moment.tm_min:02d}, {zone}")


def system():
    if sys.platform == "win32":
        return "Windows 11" if sys.getwindowsversion().build >= 22000 else "Windows 10"
    if sys.platform == "darwin":
        import platform
        return f"macOS {platform.mac_ver()[0]}".strip()
    return "Linux"


@functools.lru_cache(maxsize=1)
def machine():
    parts = [system()]
    if os.cpu_count():
        parts.append(f"потоков процессора: {os.cpu_count()}")
    try:
        memory = store.memory_gb()
        if memory:
            parts.append(f"оперативной памяти: {round(memory)} ГБ")
    except Exception:
        journal.note()
    return ", ".join(parts)


def free():
    try:
        return f", свободно на системном диске: {shutil.disk_usage(os.path.expanduser('~')).free // 1024 ** 3} ГБ"
    except OSError:
        return ""


def note(now=None):
    return (f"[Справка LOVI, это не слова человека. Сейчас: {stamp(now)}. Компьютер: {machine()}{free()}. "
            f"Программа: LOVI Studio {__version__}. На вопросы о дате, времени и этом компьютере отвечай по этой справке, "
            "сам её не пересказывай.]")
