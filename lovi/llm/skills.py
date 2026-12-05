"""Что LOVI AI умеет делать инструментами LOVI Studio прямо из чата (без окон, без Qt).

Каждое действие — это run(files, args, say, cancelled, ctx) → готовые файлы.
say(доля, подпись) двигает плашку в разговоре. Исходные файлы не меняются."""
import os
import re

from .. import compress as press
from .. import convert, pdfmaker, toolwork

VIDEO, AUDIO = convert.VIDEO_TYPES, convert.AUDIO_TYPES
PHOTO = tuple(pdfmaker.TYPES)
PDF = (".pdf",)
ARCHIVES = (".zip", ".7z", ".rar", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".cbz", ".cbr", ".iso")
ANY = None
URL = re.compile(r"(?:https?://|magnet:\?)[^\s<>\"']+")

# Всё, что есть в программе: по этому модель отвечает на вопросы «а как сделать…»
ABOUT = """Ты встроен в LOVI Studio и знаешь программу. Её разделы и инструменты:
Загрузчик (видео, фото, звук по ссылке: YouTube, Instagram, TikTok, Telegram и другие; плейлисты, субтитры, обрезка куска);
Конвертер (картинки, видео, звук в другие форматы, картинки в PDF); Компрессор (уменьшить вес фото, видео, звука, PDF);
QR-код (свой стиль); Удалить фон; Фоторедактор (кадр, цвет, зерно, фильтры, стереть объект); Видеоредактор;
Быстрая обрезка видео; Обрезать звук; Анализ звука (темп, тональность, аккорды, ноты, MIDI); Удалить голос (минус и вокал);
Запись экрана; Увеличить изображение (×2, ×4, ×8 нейросетью); Растр в вектор (SVG, PDF); LOVI AI (чат, картинки, видео, озвучка, клон голоса);
LOVI TouchPad (телефон как мышь); LOVI Камера (телефон как вебкамера и микрофон); LOVI Память (что занимает диск);
Разделить PDF; Соединить PDF; Порядок страниц; просмотрщики LOVI Фото, Плеер, PDF, CDR, Архив, Торрент; Мост (передать файлы с телефона).
Всё считается на компьютере человека. Кнопка «Разделы» справа сверху открывает остальные инструменты.
Если не уверен, что функция есть, так и скажи, не выдумывай."""

IN_CHAT = ("Прямо из чата ты можешь вызывать инструменты. Когда человек просит что-то сделать "
           "с файлом или ссылкой, вызови подходящий инструмент, а не объясняй, как это сделать. "
           "Не говори, что сделал, если инструмент не вызывал.")


class Skill:
    def __init__(self, key, title, accepts, run, say, params=None, many=False, need_files=True):
        self.key, self.title, self.accepts, self.run = key, title, accepts, run
        self.say, self.many, self.need_files = say, many, need_files
        self.params = params or {}

    def fits(self, path):
        return self.accepts is ANY or os.path.splitext(path)[1].lower() in self.accepts

    def schema(self):
        return {"type": "function", "function": {
            "name": self.key, "description": self.say,
            "parameters": {"type": "object", "properties": self.params}}}


def _text(about, *choices):
    return {"type": "string", "description": about, **({"enum": list(choices)} if choices else {})}


def _number(about):
    return {"type": "number", "description": about}


def _each(files, say, one):
    """По очереди над каждым файлом с общей полосой."""
    made = []
    for n, path in enumerate(files):
        def part(share, caption="", n=n):
            say((n + max(0.0, min(1.0, share))) / len(files), caption)
        result = one(path, part)
        made += result if isinstance(result, list) else [result]
    return made


class _Stop:
    """Архиватору нужен объект с is_set()."""

    def __init__(self, cancelled):
        self.is_set = cancelled


# --- действия -------------------------------------------------------------
def remove_voice(files, args, say, cancelled, ctx):
    from .. import voice
    keep = args.get("keep", "minus")
    kind = "wav" if args.get("format") == "wav" else "mp3"

    def one(path, part):
        music, vocal = voice.split(path, ctx["folder"], kind, part, cancelled,
                                   studio=bool(args.get("studio")))
        for extra, wanted in ((music, ("minus", "both")), (vocal, ("voice", "both"))):
            if keep not in wanted and os.path.exists(extra):
                os.remove(extra)  # только что созданный, не нужный файл
        return [p for p in (music, vocal) if os.path.exists(p)]

    return _each(files, say, one)


def remove_background(files, args, say, cancelled, ctx):
    problem = toolwork.unsupported()
    if problem:
        raise toolwork.Failed(problem)
    if not toolwork.model_ready():
        toolwork.fetch_model(lambda s: say(s, "Качаю нейросеть фона"), cancelled)
    back = args.get("background", "clear")
    back = back if back in ("clear", "white", "black") else "clear"
    return _each(files, say, lambda path, part: (
        part(.1, "Ищу фон"), toolwork.cutout(path, ctx["folder"], back, cancelled=cancelled))[1])


def upscale(files, args, say, cancelled, ctx):
    from PIL import Image, ImageOps

    from ..neural import upscaler
    from ..upscale import save
    factor = int(float(args.get("factor") or 2))
    factor = min(upscaler.FACTORS, key=lambda f: abs(f - factor))
    key = args.get("model")
    if key not in upscaler.MODELS:
        key = next((k for k in upscaler.MODELS if upscaler.ready(k)), "fast")

    def one(path, part):
        upscaler.prepare(key, part, cancelled)
        with Image.open(path) as opened:
            image = ImageOps.exif_transpose(opened)
            image.load()
        made = upscaler.upscale(image, key, factor, lambda s: part(s, "Увеличиваю"), cancelled)
        ext = "jpg" if path.lower().endswith((".jpg", ".jpeg")) else "png"
        target = convert.free_path(ctx["folder"], f"{toolwork._stem(path)} — ×{factor}", ext)
        save(made, target)
        return target

    return _each(files, say, one)


def convert_files(files, args, say, cancelled, ctx):
    fmt = str(args.get("format", "")).upper().lstrip(".")
    fmt = {"JPEG": "JPG", "TIF": "TIFF"}.get(fmt, fmt)

    def check(path):
        kind = convert.kind_of(path)
        allowed = [name for name, _ in convert.FORMATS.get(kind, ())]
        if fmt not in allowed:
            raise toolwork.Failed(f"в {fmt or '?'} не переделаю. Можно: {', '.join(allowed) or '—'}")
        return kind

    def finish(outcome):
        if outcome.error:
            raise toolwork.Failed(outcome.error)
        return list(outcome.outputs)

    def options(kind):
        """Настройки, названные словами или выбранные в плашке."""
        if fmt == "PDF":
            found = {name: args.get(name) for name in ("page", "margin")}
        elif kind == "aud" or fmt in ("MP3", "WAV", "FLAC", "M4A", "OGG", "OPUS"):
            found = {"bitrate": str(args.get("bitrate") or "")}
        else:
            found = {name: str(args.get(name) or "") for name in ("quality", "size")}
            if found["quality"] not in ("max", "great", "light"):
                found.pop("quality")
        return {name: value for name, value in found.items() if value}

    kinds = [check(path) for path in files]
    if fmt == "PDF":  # все картинки в один документ
        job = convert.Job(list(files), kinds[0], fmt, ctx["folder"], toolwork._stem(files[0]),
                          options(kinds[0]))
        return finish(convert.convert(job, lambda v: say(v, "Собираю PDF"), cancelled))
    return _each(files, say, lambda path, part: finish(convert.convert(
        convert.Job([path], convert.kind_of(path), fmt, ctx["folder"], toolwork._stem(path),
                    options(convert.kind_of(path))),
        lambda v: part(v, f"Конвертирую в {fmt}"), cancelled)))


def compress(files, args, say, cancelled, ctx):
    level = {"light": .75, "medium": .5, "strong": .2}.get(args.get("strength"), .5)
    target = float(args.get("target_mb") or 0) * 1048576

    def one(path, part):
        part(0.0, "Читаю файл")
        source = press.load(path, cancelled)
        k = press.level_for([source], target) if target else level
        result = press.compress(source, k, ctx["folder"], limit=int(target) or None,
                                progress=lambda v: part(v, "Сжимаю"), cancelled=cancelled)
        if result.error or not result.path:
            raise toolwork.Failed(result.error or "меньше сделать не получилось")
        return result.path

    return _each(files, say, one)


def trim(files, args, say, cancelled, ctx):
    def one(path, part):
        length = toolwork.media_info(path)["duration"]
        start = max(0.0, float(args.get("start") or 0))
        end = float(args.get("end") or 0) or length
        end = min(end, length)
        if end - start < .5:
            raise toolwork.Failed("не понял, какой кусок оставить")
        return toolwork.trim(path, start, end, ctx["folder"], progress=lambda v: part(v, "Режу"),
                             cancelled=cancelled)

    return _each(files, say, one)


def process_audio(files, args, say, cancelled, ctx):
    """Всё, что умеет «Обрезать звук»: громкость, тишина, плавные края, скорость, моно."""
    def one(path, part):
        part(0.0, "Читаю звук")
        info = toolwork.media_info(path)
        length = info["duration"]
        a, b = 0.0, length
        if args.get("silence"):
            peaks = toolwork.waveform(path, length, 600, cancelled, absolute=True)
            a, b = toolwork.quiet_edges(peaks, length, a, b)
        number = lambda name, usual, low, high: max(low, min(high, float(args.get(name) or usual)))
        edit = {"a": a, "b": b, "cut": False, "norm": bool(args.get("normalize")),
                "mono": bool(args.get("mono")), "fi": number("fade_in", 0, 0, 10),
                "fo": number("fade_out", 0, 0, 10), "vol": number("volume", 1, .1, 4),
                "speed": number("speed", 1, .5, 2)}
        own = os.path.splitext(path)[1].lower().lstrip(".")
        form = str(args.get("format") or own).lower()
        if form not in ("mp3", "wav", "m4a", "flac", "ogg", "opus"):
            form = "mp3"
        return toolwork.export_edit(path, edit, form, ctx["folder"],
                                    lambda v: part(v, "Обрабатываю звук"), cancelled)

    return _each(files, say, one)


def pdf_pages(files, args, say, cancelled, ctx):
    """Убрать листы или переставить их."""
    def one(path, part):
        total = toolwork.page_count(path)

        def numbers(text):
            return [n for group in toolwork.parse_ranges(str(text), total) for n in group]

        edge = args.get("drop")
        delete = {0} if edge == "first" else {total - 1} if edge == "last" else \
            set(numbers(args["delete"])) if args.get("delete") else set()
        if args.get("order"):
            order = numbers(args["order"])
            order += [n for n in range(total) if n not in order]
        else:
            order = list(range(total))[::-1 if args.get("reverse") else 1]
        pages = [(path, n, 0) for n in order if n not in delete]
        if not pages:
            raise toolwork.Failed("так не останется ни одной страницы")
        if pages == [(path, n, 0) for n in range(total)]:
            raise toolwork.Failed("не понял, что поменять в страницах")
        return toolwork.build_pdf(pages, ctx["folder"], toolwork._stem(path) + " — страницы",
                                  lambda v: part(v, "Переставляю"), cancelled)

    return _each(files, say, one)


def to_phone(files, args, say, cancelled, ctx):
    raise toolwork.Failed("мост открывается плашкой в чате")  # page.py перехватывает раньше


def vectorize_picture(files, args, say, cancelled, ctx):
    from PIL import Image

    from .. import vectorize
    from ..vectorpage import build
    form = args.get("format", "svg")
    preset = args.get("style") if args.get("style") in vectorize.PRESETS \
        else next(iter(vectorize.PRESETS))

    def one(path, part):
        with Image.open(path) as opened:
            picture = opened.convert("RGBA")
        svg = build(picture, (preset, 0, 0, 2, "keep", False), {}, path, part, cancelled)[0]
        made = []
        stem = toolwork._stem(path) + " — вектор"
        if form in ("svg", "both"):
            target = convert.free_path(ctx["folder"], stem, "svg")
            with open(target, "w", encoding="utf-8") as file:
                file.write(svg)
            made.append(target)
        if form in ("pdf", "both"):
            target = convert.free_path(ctx["folder"], stem, "pdf")
            vectorize.write_pdf(svg, target)
            made.append(target)
        return made

    return _each(files, say, one)


def pdf_join(files, args, say, cancelled, ctx):
    if len(files) < 2:
        raise toolwork.Failed("для склейки нужно хотя бы два PDF")
    pages = [(path, n, 0) for path in files for n in range(toolwork.page_count(path))]
    return [toolwork.build_pdf(pages, ctx["folder"], toolwork._stem(files[0]) + " — вместе",
                               lambda v: say(v, "Склеиваю"), cancelled)]


def pdf_split(files, args, say, cancelled, ctx):
    path = files[0]
    total = toolwork.page_count(path)
    wanted = str(args.get("pages") or "").strip()
    if args.get("mode") == "half" and total > 1:
        middle = (total + 1) // 2
        groups = [list(range(middle)), list(range(middle, total))]
    elif args.get("mode") == "first" and total > 1:
        groups = [[0], list(range(1, total))]
    else:
        groups = toolwork.parse_ranges(wanted, total) if wanted else [[n] for n in range(total)]
    return toolwork.split_pdf(path, groups, ctx["folder"], lambda v: say(v, "Разделяю"), cancelled)


def pdf_rotate(files, args, say, cancelled, ctx):
    quarters = round(float(args.get("degrees") or 90) / 90) % 4

    def one(path, part):
        total = toolwork.page_count(path)
        wanted = str(args.get("pages") or "").strip()
        chosen = {n for g in toolwork.parse_ranges(wanted, total) for n in g} if wanted \
            else set(range(total))
        pages = [(path, n, quarters if n in chosen else 0) for n in range(total)]
        return toolwork.build_pdf(pages, ctx["folder"], toolwork._stem(path) + " — повёрнут",
                                  lambda v: part(v, "Поворачиваю"), cancelled)

    return _each(files, say, one)


def analyze_audio(files, args, say, cancelled, ctx):
    from .. import voice
    from ..analysis import beatnet, chordnet, dsp, engine, model

    def one(path, part):
        part(0.0, "Читаю файл")
        audio = voice.read_audio(path)[:, :engine.LONGEST * dsp.RATE]
        try:
            result = model.prepare(engine.analyze(
                audio, part, cancelled, grid=beatnet.maker(part, cancelled),
                chords=chordnet.maker(part, cancelled)))
        except engine.Cancelled:
            raise toolwork.Cancelled()
        except engine.TooShort:
            raise toolwork.Failed("запись слишком короткая для разбора")
        stem, name = toolwork._stem(path), os.path.basename(path)
        ctx["notes"].append(f"{name}: темп {result['bpm']['val']} BPM, тональность "
                            + ", ".join(dict.fromkeys(model.key_title(p["val"])
                                                      for p in result["parts"])))
        made = []
        for label, ext, data in (("разбор", "txt", model.report(result, name)),
                                 ("аккорды", "txt", model.sheet(result, name)),
                                 ("маркеры", "mid", model.midi(result))):
            target = convert.free_path(ctx["folder"], f"{stem} — {label}", ext)
            with open(target, "wb") as file:
                file.write(data if isinstance(data, bytes) else data.encode("utf-8"))
            made.append(target)
        return made

    return _each(files, say, one)


def make_qr(files, args, say, cancelled, ctx):
    import segno
    text = str(args.get("text") or "").strip()
    if not text:
        raise toolwork.Failed("не вижу, что положить в QR-код")
    style = args.get("style")
    if style in ("brand", "creative"):  # выбран в плашке; строгий идёт обычным путём, с SVG
        from . import qrstyle
        target = convert.free_path(ctx["folder"], "QR-код", "png")
        if not qrstyle.render(text, style).save(str(target)):
            raise toolwork.Failed("не смог сохранить картинку")
        return [str(target)]
    code = segno.make(text, error="m", micro=False)
    made = []
    for ext, extra in (("png", {"scale": 20}), ("svg", {"scale": 10})):
        target = convert.free_path(ctx["folder"], "QR-код", ext)
        code.save(target, border=4, **extra)
        made.append(target)
    return made


def download(files, args, say, cancelled, ctx):
    from .. import engine
    url = str(args.get("url") or "").strip()
    if not url.startswith("http"):
        raise toolwork.Failed("не вижу ссылку")
    what = args.get("what", "video")
    quality = {"audio": "mp3", "photos": "photos", "cover": "thumb"}.get(what, "best")
    height = int(float(args.get("height") or 0))
    if what == "video" and height:
        quality = str(min(engine.RESOLUTIONS, key=lambda r: abs(r - height)))
    chosen = str(args.get("quality") or "")  # выбрано в плашке
    if chosen and (engine.split_video(chosen)[0] or engine.split_audio(chosen)[0]):
        quality = chosen
    settings = dict(ctx["settings"], folder=ctx["folder"])
    job = None

    def update(state):
        if cancelled():
            job.stop()
        say(state.get("progress") or 0.0, state.get("state") or "Качаю")

    job = engine.Job(url, quality, settings, update)
    try:
        return [str(path) for path in job.run()]
    except engine.Cancelled:
        raise toolwork.Cancelled()
    except engine.Failure as problem:
        raise toolwork.Failed(str(problem))


def pack(files, args, say, cancelled, ctx):
    from ..viewers import arc
    fmt = args.get("format") if args.get("format") in arc.FORMATS else "zip"
    name = (toolwork._stem(files[0]) if len(files) == 1 else "Архив") + arc.FORMATS[fmt]
    try:
        return [arc.create(list(files), os.path.join(ctx["folder"], name), fmt,
                           password=str(args.get("password") or ""),
                           progress=lambda v, *_: say(v, "Упаковываю"), cancel=_Stop(cancelled))]
    except arc.Cancelled:
        raise toolwork.Cancelled()
    except arc.ArcError as problem:
        raise toolwork.Failed(str(problem))


def unpack(files, args, say, cancelled, ctx):
    from ..viewers import arc

    def one(path, part):
        try:
            return arc.extract(path, ctx["folder"], password=str(args.get("password") or ""),
                               progress=lambda v, *_: part(v, "Распаковываю"), cancel=_Stop(cancelled))
        except arc.Cancelled:
            raise toolwork.Cancelled()
        except arc.NeedPassword:
            raise toolwork.Failed("архив с паролем: напиши «распакуй, пароль …»")
        except arc.ArcError as problem:
            raise toolwork.Failed(str(problem))

    return _each(files, say, one)


def photo_filter(files, args, say, cancelled, ctx):
    from .. import photo
    wanted = str(args.get("filter") or "").lower()
    names = [name for name, _ in photo.FILTERS]
    look = next((look for name, look in photo.FILTERS if wanted and wanted in name.lower()), None)
    if look is None:
        raise toolwork.Failed("такого фильтра нет. Есть: " + ", ".join(names[1:12]) + "…")
    full = {**photo.neutral(), **look}
    return _each(files, say, lambda path, part: (
        part(.2, "Обрабатываю"), photo.save(path, ctx["folder"], full, cancelled))[1])


# --- открыть инструмент (то, что без окна не делается) ---------------------
PLACES = {
    "loader": "Загрузчик", "convert": "Конвертер", "compress": "Компрессор", "qr": "QR-код",
    "cutout": "Удалить фон", "photo": "Фоторедактор", "editor": "Видеоредактор",
    "video": "Быстрая обрезка", "audio": "Обрезать звук", "analysis": "Анализ звука",
    "voice": "Удалить голос", "record": "Запись экрана", "upscale": "Увеличить изображение",
    "vector": "Растр в вектор", "touchpad": "LOVI TouchPad", "webcam": "LOVI Камера",
    "disk": "LOVI Память", "split": "Разделить PDF", "join": "Соединить PDF",
    "order": "Порядок страниц", "viewphoto": "LOVI Фото", "viewplayer": "LOVI Плеер",
    "viewpdf": "LOVI PDF", "viewcdr": "LOVI CDR", "viewarchive": "LOVI Архив",
    "viewtorrent": "LOVI Торрент", "phone": "Мост с телефоном",
}


SKILLS = {skill.key: skill for skill in (
    Skill("remove_voice", "Удаляю голос", AUDIO + VIDEO, remove_voice,
          "Разделить песню на минусовку и вокал (убрать голос или музыку)",
          {"keep": _text("что отдать", "minus", "voice", "both"),
           "format": _text("формат", "mp3", "wav")}),
    Skill("remove_background", "Убираю фон", PHOTO, remove_background,
          "Удалить фон с картинки",
          {"background": _text("чем заменить", "clear", "white", "black")}),
    Skill("upscale", "Увеличиваю", PHOTO, upscale, "Увеличить картинку нейросетью",
          {"factor": _number("2, 4 или 8")}),
    Skill("convert", "Конвертирую", PHOTO + VIDEO + AUDIO, convert_files,
          "Переделать файл в другой формат (MP3, WAV, MP4, GIF, JPG, PNG, WEBP, PDF…)",
          {"format": _text("нужный формат")}, many=True),
    Skill("compress", "Сжимаю", PHOTO + VIDEO + AUDIO + PDF, compress, "Уменьшить вес файла",
          {"strength": _text("насколько", "light", "medium", "strong"),
           "target_mb": _number("уложиться в столько мегабайт")}),
    Skill("trim", "Обрезаю", AUDIO + VIDEO, trim, "Вырезать кусок звука или видео",
          {"start": _number("начало, секунды"), "end": _number("конец, секунды")}),
    Skill("sound", "Обрабатываю звук", AUDIO, process_audio,
          "Обработать звук: выровнять громкость, убрать тишину по краям, плавные края, скорость, моно",
          {"normalize": {"type": "boolean"}, "silence": {"type": "boolean"},
           "mono": {"type": "boolean"}, "fade_in": _number("секунды"),
           "fade_out": _number("секунды"), "volume": _number("во сколько раз громче, 1 — как было"),
           "speed": _number("от 0.5 до 2"), "format": _text("формат", "mp3", "wav", "m4a", "flac")}),
    Skill("pdf_pages", "Меняю страницы", PDF, pdf_pages, "Удалить или переставить страницы PDF",
          {"delete": _text("какие убрать, например 2, 4-6"), "order": _text("новый порядок: 3,1,2"),
           "reverse": {"type": "boolean"}}),
    Skill("to_phone", "Мост с телефоном", ANY, to_phone,
          "Передать файлы на телефон или принять с телефона (QR-код прямо в чате)", need_files=False),
    Skill("vectorize", "Перевожу в вектор", PHOTO, vectorize_picture,
          "Перевести растровую картинку в вектор SVG или PDF",
          {"format": _text("формат", "svg", "pdf", "both")}),
    Skill("pdf_join", "Склеиваю PDF", PDF, pdf_join, "Соединить несколько PDF в один", many=True),
    Skill("pdf_split", "Разделяю PDF", PDF, pdf_split, "Достать листы из PDF",
          {"pages": _text("например 1-3, 5; пусто — каждый лист отдельно")}),
    Skill("pdf_rotate", "Поворачиваю PDF", PDF, pdf_rotate, "Повернуть страницы PDF",
          {"degrees": _number("90, 180 или 270"), "pages": _text("какие листы; пусто — все")}),
    Skill("analyze_audio", "Разбираю звук", AUDIO + VIDEO, analyze_audio,
          "Определить темп, тональность и аккорды, сделать MIDI"),
    Skill("make_qr", "Делаю QR-код", ANY, make_qr, "Сделать QR-код из текста или ссылки",
          {"text": _text("что зашить в код")}, need_files=False),
    Skill("download", "Скачиваю", ANY, download, "Скачать видео, звук или фото по ссылке",
          {"url": _text("ссылка"), "what": _text("что", "video", "audio", "photos", "cover"),
           "height": _number("качество видео, например 1080")}, need_files=False),
    Skill("pack", "Упаковываю", ANY, pack, "Запаковать файлы в архив",
          {"format": _text("формат", "zip", "7z"), "password": _text("пароль")}, many=True),
    Skill("unpack", "Распаковываю", ARCHIVES, unpack, "Распаковать архив",
          {"password": _text("пароль")}),
    Skill("photo_filter", "Накладываю фильтр", PHOTO, photo_filter,
          "Применить к фото фильтр фоторедактора по названию",
          {"filter": _text("название фильтра")}),
)}

OPEN = Skill("open_tool", "Открываю", ANY, None,
             "Открыть инструмент LOVI в окне (запись экрана, видеоредактор, тачпад, камера, "
             "память, торрент, фоторедактор и другое, что без человека не сделать)",
             {"tool": _text("какой", *PLACES)}, need_files=False)


def schemas():
    return [skill.schema() for skill in SKILLS.values()] + [OPEN.schema()]


def inputs(key, pools):
    """Файлы для действия: из первого набора (новые, потом прошлые результаты), где подходят."""
    skill = SKILLS[key]
    for pool in pools:
        found = [p for p in pool if skill.fits(p) and os.path.isfile(p)]
        if found:
            return found
    return []


# --- понять просьбу без модели ---------------------------------------------
_TIME = r"(\d{1,2}:\d{2}(?::\d{2})?|\d+(?:[.,]\d+)?)"


def _seconds(text):
    total = 0.0
    for part in text.replace(",", ".").split(":"):
        total = total * 60 + float(part)
    return total


def _voice_args(text):
    if re.search(r"(только|оставь|дай|скинь)[^.]{0,20}(голос|вокал|акапел)", text) \
            or re.search(r"(убери|удали|вырежи)[^.]{0,12}(музык|минус|инструментал)", text):
        return {"keep": "voice"}
    if re.search(r"(обе|оба|и то и другое|разделить на|раздели)", text):
        return {"keep": "both"}
    return {"keep": "minus"}


def _convert_args(text):
    names = {name for group in convert.FORMATS.values() for name, _ in group} | {"JPEG"}
    found = re.findall(r"(?:\bв\b|\bto\b|\bна\b)\s+\.?([a-zа-я0-9]{2,4})\b", text)
    russian = {"мп3": "MP3", "мп4": "MP4", "пдф": "PDF", "гиф": "GIF", "пнг": "PNG", "вав": "WAV"}
    for word in found:
        name = russian.get(word, word.upper())
        if name in names:
            return {"format": name}
    # формат не назван, но просят явно переделать: спросит плашка
    return {} if re.search(r"(конверт|переделай|преобразуй)", text) else None


def _sound_args(text):
    found = {}
    if re.search(r"нормализ|выровня\w*[^.]{0,12}(громк|звук|уров)", text):
        found["normalize"] = True
    if re.search(r"(убер|убрать|обреж|срежь|вырежь)\w*[^.]{0,16}тишин|без тишины", text):
        found["silence"] = True
    if re.search(r"\bмоно\b", text):
        found["mono"] = True
    if re.search(r"плавн\w+[^.]{0,16}(вход|начал|старт|кра[яй])|fade ?in", text):
        found["fade_in"] = 2
    if re.search(r"плавн\w+[^.]{0,24}(выход|конец|конц|кра[яй])|затухани|fade ?out", text):
        found["fade_out"] = 3
    times = re.search(r"в\s*(\d(?:[.,]\d+)?)\s*раз", text)
    if re.search(r"ускор|быстрее", text):
        found["speed"] = float(times[1].replace(",", ".")) if times else 1.15
    elif re.search(r"замедл|медленнее", text):
        found["speed"] = 1 / float(times[1].replace(",", ".")) if times else .9
    if re.search(r"громче", text):
        found["volume"] = 1.41
    elif re.search(r"\bтише\b", text):
        found["volume"] = .71
    return found


def _pages_args(text):
    if re.search(r"\bоткрой", text):
        return None  # просят сам инструмент
    if re.search(r"обратн|(перевер|развер)\w*[^.]{0,12}порядок", text):
        return {"reverse": True}
    numbers = re.search(r"(?:страниц\w*|лист\w*|порядке)\s*((?:\d+(?:\s*[-–]\s*\d+)?(?:\s*(?:,|и)\s*|\s+)?)+)",
                        text)
    if not numbers:
        return {}
    listed = re.sub(r"\s*(?:и|,)\s*|\s+(?=\d)", ",", numbers[1].strip(" ,"))
    return {"delete": listed} if re.search(r"(удали|убери|выкинь)", text) else {"order": listed}


def _compress_args(text):
    size = re.search(r"(\d+(?:[.,]\d+)?)\s*(мб|mb|мегабайт)", text)
    if size:
        return {"target_mb": float(size[1].replace(",", "."))}
    if re.search(r"(сильн|максимальн|очень|жёстк|жестк)", text):
        return {"strength": "strong"}
    if re.search(r"(слегка|немного|чуть|без потер)", text):
        return {"strength": "light"}
    return {}


def _trim_args(text):
    span = re.search(rf"(?:с|от)\s+{_TIME}\s*(?:сек\w*)?\s*(?:по|до|-)\s*{_TIME}", text)
    if span:
        return {"start": _seconds(span[1]), "end": _seconds(span[2])}
    first = re.search(rf"перв\w+\s+{_TIME}\s*(сек|мин)", text)
    if first:
        return {"start": 0, "end": _seconds(first[1]) * (60 if first[2] == "мин" else 1)}
    return None


def _upscale_args(text):
    factor = re.search(r"(?:[x×х]\s*([248])|\bв\s*([248])\s*раз|([248])\s*[x×х]\b)", text)
    return {"factor": int(next(g for g in factor.groups() if g))} if factor else {}


RULES = (
    ("remove_voice", r"((убер|удал|вырежь|вырежи|убрать)\w*[^.]{0,20}(голос|вокал|музык)|минус(овк\w*)?\b|"
                     r"караоке|акапел|раздел\w+[^.]{0,20}(голос|вокал)|(оставь|только|дай|скинь)[^.]{0,20}(вокал|голос\b))", _voice_args),
    ("remove_background", r"((убер|удал|убрать|вырежь|вырежи)\w*[^.]{0,20}фон|без фона)",
     lambda t: {"background": "white"} if "бел" in t else {}),
    ("upscale", r"(увелич|апскейл|upscale|повыс\w+ (качество|разрешение))", _upscale_args),
    ("vectorize", r"(в вектор|векториз|отрассируй|трассир|в svg|в свг)", lambda t: {}),
    ("pdf_join", r"((соедини|объедини|склей)\w*)", lambda t: {}),
    ("pdf_split", r"((раздели|разрежь|разбей)\w*(?=[^.]{0,20}(pdf|пдф|лист|страниц))|"
                  r"(раздели|разрежь|разбей)\w*(?=\s*$)|(достань|вытащи)\w*[^.]{0,12}(лист|страниц))",
     lambda t: {"pages": m[1].strip(" ,")} if (m := re.search(r"(?:лист\w*|страниц\w*|стр\.?)\s*"
                                                         r"([\d\s,\-–]+)", t)) else {}),
    ("pdf_pages", r"((удали|убери|выкинь)\w*[^.]{0,12}(страниц|лист(?!в))\w*|"
                  r"(перевер|развер)\w*[^.]{0,12}порядок|в обратном порядке|"
                  r"(поставь|переставь|расставь)\w*[^.]{0,20}(страниц|лист|порядк)\w*|порядок страниц)",
     _pages_args),
    ("sound", r"(нормализ|выровня\w*[^.]{0,12}(громк|звук|уров)|тишин|\bмоно\b|плавн\w+[^.]{0,16}(вход|выход|начал|конец|конц|кра)|"
              r"затухани|громче|\bтише\b|ускор|замедл|(обработай|улучши|почисти)\w*[^.]{0,12}звук)", _sound_args),
    ("pdf_rotate", r"(поверн|переверн)\w*",
     lambda t: {"degrees": int(m[1])} if (m := re.search(r"\b(90|180|270)\b", t)) else {}),
    ("analyze_audio", r"(тональност|аккорд|темп\b|bpm|бпм|проанализируй|разбери (трек|песню))",
     lambda t: {}),
    ("trim", r"(обреж|обрез|вырежь кусок|вырежи кусок|оставь (кусок|фрагмент)|оставь с )", _trim_args),
    ("compress", r"(сожми|сжать|сожмите|уменьш\w+[^.]{0,12}(вес|размер))", _compress_args),
    ("unpack", r"(распакуй|разархивируй|извлеки из архива)",
     lambda t: {"password": m[1]} if (m := re.search(r"пароль\s+(\S+)", t)) else {}),
    ("pack", r"(запакуй|заархивируй|в архив|в zip|в зип)", lambda t: {"format": "7z"} if "7z" in t else {}),
    ("convert", r"(конверт|переделай|переведи в|сделай из|сохрани как|преобразуй|формат)", _convert_args),
    ("to_phone", r"((отправ|скинь|перекинь|передай|кинь)\w*[^.]{0,20}на телефон|на телефон\w* (отправ|скинь|перекинь)\w*)",
     lambda t: {}),
)
OPENERS = (
    ("record", r"(запи[сш]\w* экран|скринкаст)"), ("touchpad", r"(тачпад|touchpad)"),
    ("webcam", r"(вебкамер|веб-камер|lovi камер)"), ("disk", r"(что занимает (место|диск)|lovi память)"),
    ("editor", r"(видеоредактор|смонтир)"), ("viewtorrent", r"(торрент)"),
    ("phone", r"(с телефона|на телефон)"),
)


def understand(question, files=()):
    """[(действие, настройки)] по простым правилам. Пустой список — пусть думает модель.

    Только явные просьбы: вопрос «как убрать фон?» без файла — это разговор."""
    text = " " + question.lower().replace("ё", "е") + " "
    rules_text = text
    if re.match(r"\s*(как|почему|зачем|что такое|можешь ли|умеешь|где)\b", text):
        return []
    link = URL.search(question)
    if link and not files:
        url = link[0].rstrip(".,)")
        if url.startswith("magnet:"):
            return [("open_tool", {"tool": "viewtorrent", "url": url})]
        if re.search(r"\b(qr|кьюар|куар)", text):
            return [("make_qr", {"text": url})]
        rest = text.replace(link[0].lower(), " ").strip(" .,!")
        if not rest or re.search(r"(скача|загруз|сохрани|download|качни)", rest):
            what = "audio" if re.search(r"(звук|аудио|мп3|mp3|песн|музык)", rest) else \
                "photos" if re.search(r"(фото|картинк)", rest) else \
                "cover" if re.search(r"обложк|превью", rest) else "video"
            height = re.search(r"\b(2160|1440|1080|720|480|360)p?\b", rest)
            return [("download", {"url": url, "what": what,
                                  **({"height": int(height[1])} if height else {})})]
        return []
    qr = re.match(r"\s*(?:сделай|создай|сгенерируй)?\s*(?:qr|кьюар|куар)[- ]?(?:код)?\s*"
                  r"(?:для|из|с текстом|:)\s*(.+)", question, re.I | re.S)
    if qr:
        return [("make_qr", {"text": qr[1].strip()})]
    found = []
    exts = {os.path.splitext(p)[1].lower() for p in files}
    for key, pattern, args in RULES:
        match = re.search(pattern, rules_text)
        if not match or not files:
            continue
        skill = SKILLS[key]
        if skill.accepts is not ANY and not exts & set(skill.accepts):
            continue
        values = args(text)
        if values is None:  # без обязательной настройки (формат, границы) пусть уточняет модель
            continue
        found.append((match.start(), key, values))
        rules_text = rules_text[:match.start()] + " " * len(match[0]) + rules_text[match.end():]
    if found:
        return [(key, values) for _, key, values in sorted(found, key=lambda f: f[0])]
    for tool, pattern in OPENERS:
        if re.search(pattern, text) and re.search(r"(открой|запусти|включи|начни|запиши|отправ|покажи)", text):
            return [("open_tool", {"tool": tool})]
    named = re.match(r"\s*(?:открой|запусти)\s+(?:мне\s+)?(.+?)[\s.!]*$", question, re.I)
    if named:
        wanted = named[1].lower()
        for tool, title in PLACES.items():
            if wanted in (title.lower(), title.lower().replace("lovi ", "")):
                return [("open_tool", {"tool": tool})]
    return []
