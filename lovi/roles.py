"""Помощники LOVI: у каждого своё имя в диспетчере задач Windows.

Имя строки Windows берёт из самого файла программы, поэтому у каждой роли свой маленький .exe рядом
с LOVI.exe (собирает installer/roles.py). Внутри та же программа: код читается из LOVI.exe.
Нет файла роли, Mac или запуск из исходников — помощник стартует как раньше, из самой программы."""
import os
import sys

ROLES = {           # роль: файл, имя в диспетчере задач
    "dock": ("LOVI-Dock.exe", "LOVI Dock: панель задач"),
    "loader": ("LOVI-Loader.exe", "LOVI Загрузчик: ссылки"),
    "sound": ("LOVI-Sound.exe", "LOVI Анализ звука"),
    "voice": ("LOVI-Voice.exe", "LOVI Удалить голос"),
    "images": ("LOVI-Images.exe", "LOVI Photo: нейросеть"),
    "scan": ("LOVI-Scan.exe", "LOVI Сканер"),
    "speech": ("LOVI-Speech.exe", "LOVI Диктовка: речь в текст"),
    "locker": ("LOVI-Locker.exe", "LOVI Locker: запирает обратно"),
    "light": ("LOVI-Background.exe", "LOVI в фоне: Dock и виджеты"),
}
ENGINE = "LOVI AI: нейросеть"       # llama-server.exe: его подписывает сборка

JOBS = {"split": "voice", "book": "scan", "score": "scan",      # дела analysis/apart и heavy, остальное — «Анализ звука»
        **dict.fromkeys(("upscale", "mask", "masks", "erase", "wake"), "images")}


def names():
    """Имена процессов без .exe, как их видит HotKey."""
    return {os.path.splitext(file)[0].lower() for file, _ in ROLES.values()}


def program(role):
    """Файл роли или сама программа, если его нет."""
    if sys.platform == "win32" and getattr(sys, "frozen", False):
        own = os.path.join(os.path.dirname(sys.executable), ROLES[role][0])
        if os.path.isfile(own):
            return own
    return sys.executable


def command(role, *args):
    """Команда, которой запускается помощник."""
    base = [program(role)]
    if not getattr(sys, "frozen", False):
        base.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "main.py"))
    return [*base, *args]
