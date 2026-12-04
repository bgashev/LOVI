"""Меню по правой кнопке в Проводнике: «Конвертировать в LOVI», «Сжать в LOVI»
и «Отправить через Мост».

Проводник запускает программу отдельно на каждый выделенный файл, поэтому просьбы
собираются в одну пачку: первая копия становится хозяйкой, остальные отдают ей путь
и выходят. Сами пункты прописывает установщик (installer/lovi.iss)."""
import json
import os

from . import convert, pdfmaker, viewers

PHONE = 3  # не раздел окна: открывается «Мост»
VIEW = 4  # открыть в просмотрщике: главное окно не нужно
FLAGS = {"--convert": 1, "--compress": 2, "--phone": PHONE, "--view": VIEW}  # номера разделов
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


def view_extensions(kind):
    """Чем предлагаем LOVI в «Открыть с помощью». .ts не трогаем: это ещё и код."""
    return [ext for ext in viewers.KINDS[kind] if ext != ".ts"]


def value(key, name, data, flags=""):
    named = f'ValueName: "{name}"; ' if name else ""
    return (f'Root: HKCU; Subkey: "{key}"; ValueType: string; {named}ValueData: "{data}"'
            + (f"; Flags: {flags}" if flags else ""))


def viewer_lines():
    """Просмотрщики как программы для файлов. Умолчание не трогаем: его выбирает человек."""
    capabilities = "Software\\LOVI\\Capabilities"
    lines = [value(capabilities, "ApplicationName", "LOVI", "uninsdeletekey"),
             value(capabilities, "ApplicationDescription",
                   "Просмотр фото, видео, музыки, PDF и макетов CorelDRAW"),
             value("Software\\RegisteredApplications", "LOVI", capabilities, "uninsdeletevalue")]
    for kind in viewers.KINDS:
        progid = f"LOVI.{kind}"
        key = f"Software\\Classes\\{progid}"
        lines += [value(key, "", f"LOVI {viewers.TITLES[kind]}", "uninsdeletekey"),
                  value(key + "\\DefaultIcon", "", "{app}\\LOVI.exe,0"),
                  value(key + "\\shell\\open\\command", "",
                        '""{app}\\LOVI.exe"" --view ""%1""')]
        for ext in view_extensions(kind):
            lines += [value(f"Software\\Classes\\{ext}\\OpenWithProgids", progid, "",
                            "uninsdeletevalue"),
                      value(capabilities + "\\FileAssociations", ext, progid)]
    return lines


def registry_lines():
    """Строки раздела [Registry] установщика."""
    lines = []
    for verb, flag, title in VERBS:
        for ext in extensions(flag):
            key = f"Software\\Classes\\SystemFileAssociations\\{ext}\\shell\\{verb}"
            lines += entry(key, flag, title)
    key = "Software\\Classes\\*\\shell\\LOVI.Phone"  # «Мосту» годится любой файл
    return lines + entry(key, "--phone", "Отправить через LOVI Studio") + viewer_lines()
