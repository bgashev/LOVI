"""Что спросить плашкой, когда настройки не названы словами. Без Qt.

form(...) отдаёт описание плашки или None: делать сразу. apply(...) превращает выбор в настройки."""
import re

from .. import convert

AS_IS = ("", "Как есть")


def row(key, label, options, pick=0, many=False):
    return {"key": key, "label": label, "options": [list(o) for o in options],
            "pick": [] if many else pick, "many": many}


def _title(files):
    name = re.split(r"[\\/]", files[0])[-1]
    return name if len(files) == 1 else f"{len(files)} файла: {name} и другие" \
        if len(files) < 5 else f"{len(files)} файлов: {name} и другие"


def _convert(args, files):
    kind = convert.kind_of(files[0])
    pictures = all(convert.kind_of(p) == "img" for p in files)
    fmt = str(args.get("format") or "").upper()
    if fmt:  # формат назван: спрашиваем только про лист, когда картинок несколько
        if fmt == "PDF" and pictures and len(files) > 1 \
                and not (args.get("page") or args.get("margin")):
            return {"button": "Собрать PDF", "rows": [
                row("page", "Лист", (("", "По фото"), ("a4", "A4"), ("a3", "A3"))),
                row("margin", "Поля", (("none", "Без"), ("thin", "Узкие"), ("normal", "Обычные")))]}
        return None
    quality = row("quality", "Качество",
                  (("max", "Максимум"), ("great", "Отличное"), ("light", "Лёгкое")), 1)
    if kind == "img":
        names = ("JPG", "PNG", "WEBP", "PDF", "TIFF")
        extra = [quality, row("size", "Размер",
                              (AS_IS, ("2048", "2048"), ("1080", "1080"), ("half", "50 %")))]
    elif kind == "vid":
        names = ("MP4", "MOV", "MKV", "GIF", "MP3")
        extra = [quality, row("size", "Размер",
                              (AS_IS, ("1080", "1080p"), ("720", "720p"), ("480", "480p")))]
    elif kind == "aud":
        names = ("MP3", "WAV", "FLAC", "M4A", "OGG")
        extra = [row("bitrate", "Битрейт", (("320", "320"), ("256", "256"), ("192", "192"),
                                            ("128", "128")))]
    else:
        return None
    return {"button": "Переделать",
            "rows": [row("format", "Формат", [(n, n) for n in names]), *extra]}


def _compress(args, files):
    if args.get("strength") or args.get("target_mb"):
        return None
    return {"button": "Сжать", "rows": [
        row("strength", "Сжатие", (("light", "Легче"), ("medium", "Обычное"), ("strong", "Жёстче")), 1),
        row("target_mb", "Уложить в", (("", "Не важно"), ("8", "8 МБ"), ("25", "25 МБ"),
                                       ("100", "100 МБ")))]}


def _sound(args, files):
    if any(key != "format" for key in args):
        return None
    return {"button": "Обработать", "rows": [
        row("ops", "Что", (("normalize", "Выровнять"), ("silence", "Тишина"), ("fade_in", "Вход"),
                           ("fade_out", "Выход"), ("mono", "Моно")), many=True),
        row("speed", "Скорость", (("0.9", "0.9×"), ("", "1×"), ("1.1", "1.1×"), ("1.25", "1.25×")), 1),
        row("volume", "Громкость", (("0.5", "−6 дБ"), ("", "0"), ("1.41", "+3 дБ"),
                                      ("2", "+6 дБ")), 1),
        row("format", "Формат", (AS_IS, ("mp3", "MP3"), ("wav", "WAV"), ("m4a", "M4A")))],
        "note": "Тишина: убрать по краям. Вход, выход: плавные"}


def _rotate(args, files):
    if args.get("degrees"):
        return None
    rows = [row("degrees", "Поворот", (("90", "90° вправо"), ("180", "180°"), ("270", "90° влево")))]
    if not args.get("pages"):
        rows.append(row("pages", "Листы", (("", "Все"), ("1", "Только первый"))))
    return {"button": "Повернуть", "rows": rows}


def _split(args, files, said):
    if args.get("pages") or args.get("mode") or re.search(r"кажд|по лист|по страниц|пополам", said):
        return None
    return {"button": "Разделить", "rows": [
        row("mode", "Как", (("", "Каждый лист"), ("half", "Пополам"), ("first", "Отделить первый")))]}


def _pages(args, files):
    if args.get("delete") or args.get("order") or args.get("reverse"):
        return None
    return {"button": "Сделать", "rows": [
        row("what", "Что", (("reverse", "Обратный порядок"), ("first", "Убрать первую"),
                            ("last", "Убрать последнюю"))),
    ], "note": "или напиши: «удали страницы 2, 4»"}


def _upscale(args, files):
    if args.get("model"):
        return None
    rows = [row("model", "Модель", (
        ("natural", "Фото"), ("web", "Сжатое"), ("art", "Логотип"), ("redraw", "Дорисовать")), 1)]
    if not args.get("factor"):
        rows.append(row("factor", "Увеличить", (("2", "×2"), ("4", "×4"), ("8", "×8")), 1))
    return {"button": "Улучшить", "rows": rows, "note": "Дорисовать: резче всего, но детали придумывает, только для себя"}


def _cutout(args, files):
    if args.get("background"):
        return None
    return {"button": "Убрать фон", "rows": [
        row("background", "Фон", (("clear", "Прозрачный"), ("white", "Белый"), ("black", "Чёрный"))),
        row("edge", "Край", (("", "Как есть"), ("-1", "Чуть уже"), ("-2", "Уже")), 0),
        row("clean", "Кайма", (("", "Оставить"), ("1", "Убрать цветную"))),
    ], "note": "В конце покажу «до / после»"}


def _style(args, files):
    if args.get("style") or args.get("semitones"):
        return None
    return {"button": "Обработать", "rows": [
        row("style", "Голос", (("podcast", "Подкаст"), ("radio", "Радио"), ("phone", "Телефон"), ("hall", "Зал"),
                               ("robot", "Робот"), ("deep", "Глубокий"), ("chip", "Бурундук"))),
    ], "note": "или напиши: «подними на 2 полутона»"}


def _vector(args, files):
    if args.get("style") and args.get("format"):
        return None
    rows = []
    if not args.get("style"):
        rows.append(row("style", "Режим", (("logo", "Логотип"), ("bw", "Чёрно-белый"),
                                            ("art", "Цветной"))))
    if not args.get("format"):
        rows.append(row("format", "Файл", (("svg", "SVG"), ("pdf", "PDF"), ("both", "Оба"))))
    return {"button": "В вектор", "rows": rows,
            "note": "Логотип: ровные заливки · Цветной: иллюстрации с оттенками"}


def _voice(args, files):
    if args.get("keep"):
        return None
    return {"button": "Разделить", "rows": [
        row("keep", "Отдать", (("minus", "Минус"), ("voice", "Голос"), ("both", "Оба"))),
        row("format", "Формат", (("mp3", "MP3"), ("wav", "WAV")))],
        "note": "После разделения можно послушать дорожки прямо в чате"}


def _disk(args):
    if args.get("where"):
        return None
    return {"button": "Посмотреть", "rows": [
        row("where", "Где", (("downloads", "Загрузки"), ("desktop", "Рабочий стол"),
                             ("documents", "Документы"), ("home", "Папка пользователя"),
                             ("drive", "Весь диск")))],
        "note": "Только считаю и показываю: ничего не удаляю", "title": "Что занимает место",
        "sub": "LOVI Память"}


def _record(args):
    rows = []
    if not args.get("what"):
        rows.append(row("what", "Что", (("screen", "Весь экран"), ("area", "Область"))))
    if not args.get("sound"):
        rows.append(row("sound", "Звук", (("system", "Из компьютера"), ("mic", "Микрофон"),
                                          ("both", "Оба"), ("none", "Без звука")), 0))
    if args.get("wait") is None:
        rows.append(row("wait", "Отсчёт", (("0", "Сразу"), ("3", "3 с"), ("5", "5 с")), 1))
    if not rows:
        return None
    return {"button": "Начать запись", "rows": rows, "title": "Запись экрана", "sub": "Запись экрана",
            "note": "LOVI свернётся, остановить можно кнопкой на маленькой панели или Ctrl+Shift+R"}


def form(key, args, files, said):
    """{"rows", "button", "title", "sub"} или None."""
    if key == "disk_usage":
        return _disk(args)
    if key == "record_screen":
        return _record(args)
    if not files:
        return None
    said = said.lower()
    if key == "convert":
        found = _convert(args, files)
    elif key == "compress":
        found = _compress(args, files)
    elif key == "sound":
        found = _sound(args, files)
    elif key == "upscale":
        found = _upscale(args, files)
    elif key == "remove_background":
        found = _cutout(args, files)
    elif key == "vectorize":
        found = _vector(args, files)
    elif key == "voice_style":
        found = _style(args, files)
    elif key == "remove_voice":
        found = _voice(args, files)
    elif key == "pdf_rotate":
        found = _rotate(args, files)
    elif key == "pdf_split":
        if re.search(r"пополам", said):
            args["mode"] = "half"
        found = _split(args, files, said)
    elif key == "pdf_pages":
        found = _pages(args, files)
    else:
        found = None
    if found:
        found["title"] = _title(files)
        found["sub"] = {"convert": "Конвертер", "compress": "Компрессор", "sound": "Обработка звука",
                        "pdf_rotate": "Повернуть PDF", "pdf_split": "Разделить PDF",
                        "pdf_pages": "Страницы PDF", "upscale": "Улучшение качества",
                        "remove_background": "Удаление фона", "vectorize": "Растр в вектор",
                        "remove_voice": "Удаление голоса", "voice_style": "Обработка голоса"}[key]
    return found


def apply(key, args, chosen):
    """chosen: {ключ строки: значение или список}. Пустые значения — «как обычно»."""
    args = dict(args)
    for name, value in chosen.items():
        if name == "ops":
            for op in value:
                args[op] = {"fade_in": 2, "fade_out": 3}.get(op, True)
        elif name == "what":
            args.update({"reverse": True} if value == "reverse" else {"drop": value})
        elif value != "":
            args[name] = value
    if key == "compress" and not args.get("strength"):
        args["strength"] = "medium"
    if key == "pdf_rotate" and not args.get("degrees"):
        args["degrees"] = 90
    return args
