"""Меню по правой кнопке в Проводнике: одна строка «LOVI ▸»,
а в ней «Конвертировать», «Сжать», архивы и «LOVI Drop» (отдать на соседний компьютер или телефон).

Проводник запускает программу отдельно на каждый выделенный файл, поэтому просьбы
собираются в одну пачку: первая копия становится хозяйкой, остальные отдают ей путь
и выходят. Сами пункты прописывает установщик (installer/lovi.iss)."""
import json
import os

from . import convert, fileicons, pdfmaker, viewers

PHONE = 3  # не раздел окна: открывается LOVI Drop
VIEW = 4  # открыть в просмотрщике: главное окно не нужно
PACK, EXTRACT = 5, 6  # «В архив» и «Распаковать здесь»
FLAGS = {"--convert": 1, "--compress": 2, "--phone": PHONE, "--view": VIEW,  # номера разделов
         "--pack": PACK, "--extract": EXTRACT}
# Windows подписывает пункт «Открыть с помощью» именем из самой программы, а не из реестра.
# Поэтому у каждого просмотрщика свой крошечный запускатель (их собирает installer/launchers.py)
LAUNCHERS = {"photo": "LOVI-Photo.exe", "player": "LOVI-Player.exe", "pdf": "LOVI-PDF.exe",
             "cdr": "LOVI-CDR.exe", "archive": "LOVI-Archive.exe", "torrent": "LOVI-Torrent.exe"}
# все действия лежат в одной строке «LOVI ▸». Имя подключа задаёт порядок в подменю
ITEMS = (("1convert", "--convert", "Конвертировать"), ("2compress", "--compress", "Сжать"),
         ("3extract", "--extract", "Распаковать здесь"), ("4pack", "--pack", "В архив"),
         ("5phone", "--phone", "LOVI Drop"))
EVERY = ("--pack", "--phone")  # есть на любом файле и на папке
RETIRED = ("LOVI.Convert", "LOVI.Compress", "LOVI.Extract", "LOVI.Pack", "LOVI.Phone")  # прежние отдельные строки

def extensions(flag):
    both = (*pdfmaker.TYPES, ".gif", *convert.VIDEO_TYPES, *convert.AUDIO_TYPES)
    if flag == "--compress":
        both = (".pdf", *both)
    return sorted(set(both))


def takes(section, path):
    """Что можно передать разделу: файл, папку (в архив и в Drop) или magnet-ссылку (посмотреть)."""
    if section == VIEW and path.startswith("magnet:?"):
        return True
    return os.path.isfile(path) or (section in (PACK, PHONE) and os.path.isdir(path))


def request(argv):
    """(раздел, [пути]) из командной строки или None."""
    for number, word in enumerate(argv[1:], 1):
        if word in FLAGS:
            paths = [p if p.startswith("magnet:") else os.path.abspath(p)
                     for p in argv[number + 1:] if takes(FLAGS[word], p)]
            return (FLAGS[word], paths) if paths else None
    # LOVI.exe выбрали руками в «Открыть с помощью»: путь приходит без ключа
    if argv[1:] and all(os.path.isfile(p) and viewers.kind_of(p) for p in argv[1:]):
        return VIEW, [os.path.abspath(p) for p in argv[1:]]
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
        paths = [p for p in message["paths"] if isinstance(p, str) and takes(section, p)]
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
                   "Фото, видео, музыка, PDF, макеты CorelDRAW, архивы и торренты"),
             value("Software\\RegisteredApplications", "LOVI", capabilities, "uninsdeletevalue")]
    for kind in viewers.KINDS:
        for ext in view_extensions(kind):  # у каждого расширения свой тип файла и свой значок
            lines += viewer(capabilities, ext[1:], kind, [ext])
            # прежние общие типы (LOVI.photo, LOVI.player, LOVI.music…) из «Открыть с помощью» убираем
            old = {"player": ("player", "music")}.get(kind, (kind,))
            lines += [f'Root: HKCU; Subkey: "Software\\Classes\\{ext}\\OpenWithProgids"; '
                      f'ValueType: none; ValueName: "LOVI.{name}"; Flags: deletevalue'
                      for name in old if name != ext[1:]]
    # magnet-ссылки: предлагаемся, но чужую программу не вытесняем
    key = "Software\\Classes\\LOVI.magnet"
    lines += program(key, "torrent", "LOVI Торрент: magnet-ссылка", "torrent")
    lines += [value(key, "URL Protocol", ""),
              value(capabilities + "\\URLAssociations", "magnet", "LOVI.magnet")]
    return lines + name_lines()


def viewer(capabilities, name, kind, extensions):
    progid = f"LOVI.{name}"
    key = f"Software\\Classes\\{progid}"
    lines = program(key, kind, f"LOVI {viewers.TITLES[kind]}", name)
    for ext in extensions:
        lines += [value(f"Software\\Classes\\{ext}\\OpenWithProgids", progid, "",
                        "uninsdeletevalue"),
                  value(capabilities + "\\FileAssociations", ext, progid)]
    return lines


def program(key, kind, title, icon):
    """Тип файла: название, значок, команда и подпись программы."""
    name = f"LOVI {viewers.TITLES[kind]}"
    return [value(key, "", title, "uninsdeletekey"),
            value(key + "\\DefaultIcon", "",
                  "{app}\\icons\\" + fileicons.file_name(icon, "dark") + ",0"),
            value(key + "\\Application", "ApplicationName", name),
            value(key + "\\Application", "ApplicationIcon", "{app}\\LOVI.exe,0"),
            value(key + "\\shell\\open\\command", "",
                  f'""{{app}}\\{LAUNCHERS[kind]}"" ""%1""')]


def name_lines():
    """Как Windows называет наши exe; старое «lovi.exe» из её кэша убираем."""
    applications = "Software\\Classes\\Applications"
    lines = [value(f"{applications}\\LOVI.exe", "FriendlyAppName", "LOVI Studio", "uninsdeletekey"),
             # сам LOVI.exe в «Открыть с помощью» не показываем: там уже есть просмотрщики
             value(f"{applications}\\LOVI.exe", "NoOpenWith", "")]
    lines += [value(f"{applications}\\{exe}", "FriendlyAppName", f"LOVI {viewers.TITLES[kind]}",
                    "uninsdeletekey") for kind, exe in LAUNCHERS.items()]
    cache = "Software\\Classes\\Local Settings\\Software\\Microsoft\\Windows\\Shell\\MuiCache"
    lines += [f'Root: HKCU; Subkey: "{cache}"; ValueType: none; '
              f'ValueName: "{{app}}\\LOVI.exe.{field}"; Flags: deletevalue'
              for field in ("FriendlyAppName", "ApplicationCompany")]
    return lines


def menu_places():
    """Где в реестре висит меню → какие действия в нём доступны."""
    takes_ = {"--convert": set(extensions("--convert")), "--compress": set(extensions("--compress")),
              "--extract": set(viewers.KINDS["archive"])}
    places = {f"Software\\Classes\\SystemFileAssociations\\{ext}\\shell":
              [flag for flag, known in takes_.items() if ext in known] + list(EVERY)
              for ext in sorted(set().union(*takes_.values()))}
    # у своих расширений полный список: их запись Проводник берёт вместо общей
    for where in ("*", "Directory"):
        places[f"Software\\Classes\\{where}\\shell"] = list(EVERY)
    return places


def group(key, flags):
    """Строка «LOVI ▸» с подменю."""
    lines = [value(key, "MUIVerb", "LOVI", "uninsdeletekey"),
             value(key, "Icon", "{app}\\LOVI.exe,0"),
             value(key, "SubCommands", ""),
             value(key, "MultiSelectModel", "Player")]
    for name, flag, title in ITEMS:
        if flag in flags:
            lines += entry(f"{key}\\shell\\{name}", flag, title)
    return lines


def context_lines():
    lines = []
    for shell, flags in menu_places().items():
        # при обновлении прежние отдельные строки убираем, иначе они останутся рядом с группой
        lines += [f'Root: HKCU; Subkey: "{shell}\\{verb}"; ValueType: none; Flags: deletekey'
                  for verb in RETIRED]
        lines += group(shell + "\\LOVI", flags)
    return lines


def registry_lines():
    """Строки раздела [Registry] установщика."""
    return context_lines() + viewer_lines()
