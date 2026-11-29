"""Меню по правой кнопке в Проводнике: «Конвертировать в LOVI», «Сжать в LOVI»
и «Отправить на телефон».

Проводник запускает программу отдельно на каждый выделенный файл, поэтому просьбы
собираются в одну пачку: первая копия становится хозяйкой, остальные отдают ей путь
и выходят. Сами пункты прописывает установщик (installer/lovi.iss)."""
import json
import os

from . import convert, pdfmaker

PHONE = 3  # не раздел окна: открывается «Мост»
FLAGS = {"--convert": 1, "--compress": 2, "--phone": PHONE}  # номера разделов окна
VERBS = (("LOVI.Convert", "--convert", "Конвертировать в LOVI"),
         ("LOVI.Compress", "--compress", "Сжать в LOVI"))


def extensions(flag):
    both = (*pdfmaker.TYPES, ".gif", *convert.VIDEO_TYPES, *convert.AUDIO_TYPES)
    if flag == "--compress":
        both = (".pdf", *both)
    return sorted(set(both))


def request(argv):
    """(раздел, [пути]) из командной строки или None."""
    for number, word in enumerate(argv[1:], 1):
        if word in FLAGS:
            paths = [os.path.abspath(p) for p in argv[number + 1:] if os.path.isfile(p)]
            return (FLAGS[word], paths) if paths else None
    return None


def pack(wanted):
    """Что отправить уже запущенной программе."""
    if not wanted:
        return b"show"
    return json.dumps({"section": wanted[0], "paths": wanted[1]}).encode("utf-8") + b"\n"


def unpack(data):
    try:
        message = json.loads(data.decode("utf-8"))
        section = int(message["section"])
        paths = [p for p in message["paths"] if isinstance(p, str) and os.path.isfile(p)]
    except (ValueError, KeyError, TypeError):
        return None
    return (section, paths) if section in FLAGS.values() and paths else None


def entry(key, flag, title):
    """Один пункт меню: название, значок, много файлов сразу, команда."""
    return [
        f'Root: HKCU; Subkey: "{key}"; ValueType: string; ValueData: "{title}"; '
        'Flags: uninsdeletekey',
        f'Root: HKCU; Subkey: "{key}"; ValueType: string; ValueName: "Icon"; '
        'ValueData: "{app}\\LOVI.exe,0"',
        # Player: пункт виден и когда выделено больше 15 файлов
        f'Root: HKCU; Subkey: "{key}"; ValueType: string; ValueName: "MultiSelectModel"; '
        'ValueData: "Player"',
        f'Root: HKCU; Subkey: "{key}\\command"; ValueType: string; '
        f'ValueData: """{{app}}\\LOVI.exe"" {flag} ""%1"""']


def registry_lines():
    """Строки раздела [Registry] установщика."""
    lines = []
    for verb, flag, title in VERBS:
        for ext in extensions(flag):
            key = f"Software\\Classes\\SystemFileAssociations\\{ext}\\shell\\{verb}"
            lines += entry(key, flag, title)
    key = "Software\\Classes\\*\\shell\\LOVI.Phone"  # телефону годится любой файл
    return lines + entry(key, "--phone", "Отправить на телефон (LOVI Studio)")
