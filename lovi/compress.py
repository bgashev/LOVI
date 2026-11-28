"""Движок компрессора: PDF, фото, видео и звук к нужному весу.

Всё сводится к одному уровню k от 0 (легче) до 1 (чётче). Для каждого файла известна
кривая «уровень -> вес», поэтому по вписанному весу подбирается уровень. Предпросмотр
делается тем же кодом, что и готовый файл. Оригиналы не трогаются."""
import io
import math
import os
import subprocess
import tempfile
import time
from dataclasses import dataclass, field

from PIL import Image, ImageOps

from . import convert, pdfmaker
from .convert import Failed, NO_WINDOW

ANCHORS = (0.0, .25, .5, .75, 1.0)
PDF_DPI = (60, 96, 144, 200, 300)
PDF_QUALITY = (28, 48, 66, 80, 90)
PIC_SCALE = (.35, .55, .75, 1.0, 1.0)
PIC_QUALITY = (30, 50, 68, 82, 92)
SIDES = (2160, 1440, 1080, 720, 480, 360, 240)
SMALL_IMAGE = 8192  # картинки легче этого не трогаем: выигрыш ничтожный
KIND_WORDS = {"pdf": "PDF", "img": "Фото", "vid": "Видео", "aud": "Звук"}


@dataclass
class Source:
    path: str
    kind: str
    size: int
    fmt: str = ""
    duration: float = 0.0
    pages: int = 1
    note: str = ""      # «12 страниц», «4032×3024», «03:15»
    warn: str = ""      # что стоит знать заранее
    curve: list = field(default_factory=list)
    data: dict = field(default_factory=dict)

    @property
    def name(self):
        return os.path.basename(self.path)


@dataclass
class Result:
    path: str = ""
    size: int = 0
    before: int = 0
    seconds: float = 0.0
    error: str = ""
    detail: str = ""


@dataclass
class Preview:
    before: object = None    # PDF: байты одной страницы; фото: PIL; видео и звук: PNG
    after: object = None
    sound: tuple = ()        # (путь WAV до, путь WAV после)


def kind_of(path):
    if path.lower().endswith(".pdf"):
        return "pdf"
    return convert.kind_of(path)


def _check(cancelled):
    if cancelled():
        raise pdfmaker.Cancelled()


def _mix(k, values):
    """Значение лестницы на уровне k (между ступенями по прямой)."""
    k = min(max(k, 0.0), 1.0) * (len(values) - 1)
    low = min(int(k), len(values) - 2)
    return values[low] + (values[low + 1] - values[low]) * (k - low)


def size_at(source, k):
    logs = [math.log(max(v, 1)) for v in source.curve]
    return int(round(math.exp(_mix(k, logs))))


def total(sources, k):
    return sum(size_at(s, k) for s in sources)


def level_for(sources, target):
    """Самый чёткий уровень, при котором общий вес не больше нужного."""
    if total(sources, 1) <= target:
        return 1.0
    low, high = 0.0, 1.0
    for _ in range(30):
        middle = (low + high) / 2
        if total(sources, middle) <= target:
            low = middle
        else:
            high = middle
    return low


def _monotone(values, limit):
    result, best = [], 1
    for value in values:
        best = max(best, min(int(value), limit))
        result.append(best)
    return result


# ====================================================================== PDF
def _open_pdf(path):
    import pikepdf
    try:
        return pikepdf.open(path)
    except pikepdf.PasswordError:
        raise Failed("PDF защищён паролем")
    except pikepdf.PdfError:
        raise Failed("PDF повреждён и не открывается")


def _times(m, n):
    a, b, c, d, e, f = m
    g, h, i, j, k, l = n
    return (a * g + b * i, a * h + b * j, c * g + d * i, c * h + d * j,
            e * g + f * i + k, e * h + f * j + l)


def _walk(stream, resources, matrix, found, depth, cancelled):
    """Находит картинки и размер, в котором они стоят на листе (в пунктах)."""
    import pikepdf
    xobjects = resources.get("/XObject") if resources is not None else None
    if xobjects is None or depth > 8:
        return
    stack, used = [], set()
    try:
        commands = pikepdf.parse_content_stream(stream, "q Q cm Do")
    except Exception:
        commands = []
    for operands, operator in commands:
        word = str(operator)
        if word == "q":
            stack.append(matrix)
        elif word == "Q":
            matrix = stack.pop() if stack else matrix
        elif word == "cm":
            matrix = _times(tuple(float(v) for v in operands), matrix)
        else:
            name = str(operands[0])
            item = xobjects.get(name)
            if item is None:
                continue
            used.add(name)
            kind = str(item.get("/Subtype", ""))
            if kind == "/Image":
                wide = math.hypot(matrix[0], matrix[1])
                high = math.hypot(matrix[2], matrix[3])
                old = found.get(item.objgen, (item, 0.0, 0.0))
                found[item.objgen] = (item, max(old[1], wide), max(old[2], high))
            elif kind == "/Form":
                _check(cancelled)
                inner = item.get("/Matrix")
                inner = tuple(float(v) for v in inner) if inner is not None else (1, 0, 0, 1, 0, 0)
                _walk(item, item.get("/Resources", resources), _times(inner, matrix), found,
                      depth + 1, cancelled)


def _page_images(page, cancelled=lambda: False):
    """{objgen: (картинка, ширина на листе, высота на листе)} для одной страницы."""
    found = {}
    try:
        resources = page.resources
    except Exception:
        resources = page.obj.get("/Resources")
    _walk(page, resources, (1, 0, 0, 1, 0, 0), found, 0, cancelled)
    return found


def _scan(pdf, cancelled):
    found, pages = {}, []
    for page in pdf.pages:
        _check(cancelled)
        here = _page_images(page, cancelled)
        pages.append(list(here))
        for key, (item, wide, high) in here.items():
            old = found.get(key, (item, 0.0, 0.0))
            found[key] = (item, max(old[1], wide), max(old[2], high))
    return found, pages


def _channels(space):
    """(каналов, палитра) для понятного цветового пространства, иначе None."""
    import pikepdf
    simple = {"/DeviceGray": 1, "/CalGray": 1, "/DeviceRGB": 3, "/CalRGB": 3, "/DeviceCMYK": 4}
    if isinstance(space, pikepdf.Name):
        return (simple[str(space)], False) if str(space) in simple else None
    if isinstance(space, pikepdf.Array) and len(space):
        head = str(space[0])
        if head == "/ICCBased":
            count = int(space[1].get("/N", 0))
            return (count, False) if count in (1, 3, 4) else None
        if head in simple:
            return simple[head], False
        if head == "/Indexed":
            base = _channels(space[1])
            return (base[0], True) if base and base[0] in (1, 3) and not base[1] else None
    return None


def _filters(item):
    import pikepdf
    value = item.get("/Filter")
    if value is None:
        return []
    return [str(v) for v in value] if isinstance(value, pikepdf.Array) else [str(value)]


def _decode_picture(item):
    """(PIL-картинка, это был JPEG) или None, если картинку лучше не трогать."""
    import pikepdf
    try:
        if item.get("/ImageMask", False) or "/SMaskInData" in item:
            return None
        if isinstance(item.get("/Mask"), pikepdf.Array):  # прозрачность по цвету
            return None
        space = _channels(item.get("/ColorSpace"))
        if not space:
            return None
        count, indexed = space
        width, height = int(item.Width), int(item.Height)
        bits = int(item.get("/BitsPerComponent", 8))
        if width * height > 120_000_000:
            return None
        filters = _filters(item)
        decode = item.get("/Decode")
        if filters == ["/DCTDecode"] and not indexed:
            image = Image.open(io.BytesIO(item.read_raw_bytes()))
            image.load()
            if image.mode != {1: "L", 3: "RGB", 4: "CMYK"}[count]:
                return None
            return image, True
        if bits != 8 or any(f in ("/JPXDecode", "/JBIG2Decode", "/CCITTFaxDecode", "/DCTDecode")
                            for f in filters):
            return None
        if decode is not None and not indexed:
            if [float(v) for v in decode] != [0.0, 1.0] * count:
                return None
        data = item.read_bytes()
        mode = {1: "L", 3: "RGB", 4: "CMYK"}[count]
        if indexed:
            if decode is not None and [float(v) for v in decode] != [0.0, 255.0]:
                return None
            table = item.ColorSpace[3]
            table = bytes(table) if isinstance(table, pikepdf.String) else table.read_bytes()
            plane = Image.frombytes("L", (width, height), data[:width * height])
            bands = [plane.point([table[min(i * count + c, len(table) - 1)] for i in range(256)])
                     for c in range(count)]
            image = bands[0] if count == 1 else Image.merge("RGB", bands)
        else:
            image = Image.frombytes(mode, (width, height), data[:width * height * count])
        if image.getcolors(64) is not None:  # схемы и логотипы: JPEG их только испортит
            return None
        return image, False
    except Exception:
        return None


def _pack_picture(image, wide, high, k):
    """JPEG картинки на уровне k с учётом того, как крупно она стоит на листе."""
    cap, quality = _mix(k, PDF_DPI), int(round(_mix(k, PDF_QUALITY)))
    scale = 1.0
    if wide > 1 and high > 1:
        dpi = min(image.width / wide, image.height / high) * 72
        scale = min(cap / dpi, 1.0) if dpi else 1.0
    if scale < .92:
        size = (max(round(image.width * scale), 1), max(round(image.height * scale), 1))
        image = image.resize(size, Image.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=quality, subsampling=0 if quality >= 86 else 2,
               optimize=True)
    return buffer.getvalue(), image.size


def _raw_length(item):
    try:
        return len(item.read_raw_bytes())
    except Exception:
        return 0


def _squeeze_image(item, wide, high, k):
    """Пережимает картинку на месте, если так выходит заметно легче."""
    import pikepdf
    old = _raw_length(item)
    if old < SMALL_IMAGE:
        return
    opened = _decode_picture(item)
    if not opened:
        return
    image, was_jpeg = opened
    mask = item.get("/SMask")
    matte = mask is not None and "/Matte" in mask
    if matte:  # маска привязана к размеру картинки
        wide = high = 0
    data, size = _pack_picture(image, wide, high, k)
    if len(data) > old * .92:
        return
    indexed = _channels(item.ColorSpace)[1]
    if indexed:
        item.ColorSpace = item.ColorSpace[1]
    decode = item.get("/Decode")
    item.write(data, filter=pikepdf.Name.DCTDecode)
    item.Width, item.Height, item.BitsPerComponent = size[0], size[1], 8
    if image.mode == "CMYK" and not was_jpeg:  # Pillow пишет CMYK перевёрнутым
        item.Decode = pikepdf.Array([1, 0] * 4)
    elif indexed and decode is not None:
        del item.Decode
    if mask is not None and not matte and size != image.size:
        _shrink_mask(mask, size)


def _shrink_mask(mask, size):
    import pikepdf
    try:
        if int(mask.get("/BitsPerComponent", 8)) != 8 or "/Decode" in mask:
            return
        width, height = int(mask.Width), int(mask.Height)
        if width <= size[0] or _raw_length(mask) < SMALL_IMAGE:
            return
        if _filters(mask) == ["/DCTDecode"]:
            image = Image.open(io.BytesIO(mask.read_raw_bytes())).convert("L")
        else:
            image = Image.frombytes("L", (width, height), mask.read_bytes()[:width * height])
        import zlib
        data = zlib.compress(image.resize(size, Image.LANCZOS).tobytes(), 9)
        if len(data) < _raw_length(mask):
            mask.write(data, filter=pikepdf.Name.FlateDecode)
            mask.Width, mask.Height = size
    except Exception:
        pass


def _load_pdf(source, cancelled):
    with _open_pdf(source.path) as pdf:
        count = len(pdf.pages)
        if not count:
            raise Failed("в PDF нет страниц")
        found, pages = _scan(pdf, cancelled)
        placed = {key: (wide, high) for key, (_, wide, high) in found.items()}
        weights = {key: _raw_length(item) for key, (item, _, _) in found.items()}
        big = sorted((k for k in weights if weights[k] >= SMALL_IMAGE), key=lambda k: -weights[k])
        # проба: самые тяжёлые картинки и понемногу из остальных
        rest = big[6:]
        chosen = big[:6] + rest[::max(len(rest) // 6, 1)][:6]
        sampled, sizes, useless = 0, [0] * len(ANCHORS), 0
        for key in chosen:
            _check(cancelled)
            item, wide, high = found[key]
            opened = _decode_picture(item)
            if not opened:
                useless += weights[key]
                continue
            sampled += weights[key]
            for index, k in enumerate(ANCHORS):
                data, _ = _pack_picture(opened[0], wide, high, k)
                sizes[index] += len(data) if len(data) <= weights[key] * .92 else weights[key]
        heavy = sum(weights[k] for k in big)
        share = sampled / (sampled + useless) if sampled + useless else 0
        movable = int(heavy * share)
        fixed = max(source.size - movable, 1024)
        curve = [fixed + (movable * s / sampled if sampled else 0) for s in sizes]
        source.curve = _monotone(curve, source.size)
        source.pages = count
        source.fmt = "PDF"
        source.data = {"placed": placed, "pages": pages, "signed": False}
        try:
            source.data["signed"] = bool(int(pdf.Root.AcroForm.get("/SigFlags", 0)) & 1)
        except Exception:
            pass
    word = "страниц" if 11 <= count % 100 <= 14 else {1: "страница", 2: "страницы", 3: "страницы",
                                                      4: "страницы"}.get(count % 10, "страниц")
    source.note = f"{count} {word}"
    if source.curve[0] > source.size * .8:
        source.warn = "Тут почти только текст и векторы: сильно меньше не станет"
    if source.data["signed"]:
        source.warn = "Файл с подписью: у сжатой копии она станет недействительной"


def _write_pdf(source, k, target, progress, cancelled):
    import pikepdf
    placed = source.data["placed"]
    with _open_pdf(source.path) as pdf:
        found, _ = _scan(pdf, cancelled)
        for number, (key, (item, wide, high)) in enumerate(found.items()):
            _check(cancelled)
            _squeeze_image(item, *placed.get(key, (wide, high)), k)
            progress(.9 * (number + 1) / len(found))
        _check(cancelled)
        try:
            pdf.remove_unreferenced_resources()
        except Exception:
            pass
        pdf.save(target, compress_streams=True, recompress_flate=True,
                 object_stream_mode=pikepdf.ObjectStreamMode.generate)


def _preview_pdf(source, k, page, cancelled):
    import pikepdf
    results = []
    for squeeze in (False, True):
        with _open_pdf(source.path) as pdf:
            page = min(max(int(page), 0), len(pdf.pages) - 1)
            if squeeze:
                for key, (item, wide, high) in _page_images(pdf.pages[page], cancelled).items():
                    _check(cancelled)
                    _squeeze_image(item, *source.data["placed"].get(key, (wide, high)), k)
            single = pikepdf.new()
            single.pages.append(pdf.pages[page])
            buffer = io.BytesIO()
            single.save(buffer)
            single.close()
            results.append(buffer.getvalue())
    return Preview(*results)


# ===================================================================== фото
def _picture_format(image, path):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".jpg", ".jpeg"):
        return "JPG"
    if ext in (".webp", ".avif"):
        return ext[1:].upper()
    alpha = "A" in image.getbands() or "transparency" in image.info
    if alpha and image.convert("RGBA").getchannel("A").getextrema()[0] < 255:
        return "WEBP"
    return "JPG"


def _open_picture(path):
    try:
        with Image.open(path) as image:
            image.load()
            result = ImageOps.exif_transpose(image)
            return result
    except Exception as error:
        raise Failed(pdfmaker.reason(error))


def _pack_photo(image, fmt, k):
    scale, quality = _mix(k, PIC_SCALE), int(round(_mix(k, PIC_QUALITY)))
    icc, exif = image.info.get("icc_profile"), image.info.get("exif")
    if image.mode == "CMYK" and fmt != "JPG":
        image, icc = convert._rgb_from_cmyk(image), None
    if image.mode != "CMYK":
        if fmt == "JPG":
            image = pdfmaker._flatten(image)
        elif image.mode not in ("RGB", "RGBA"):
            alpha = "A" in image.getbands() or "transparency" in image.info
            image = image.convert("RGBA" if alpha else "RGB")
    if scale < .99:
        image = image.resize((max(round(image.width * scale), 1),
                              max(round(image.height * scale), 1)), Image.LANCZOS)
    extra = {}
    if icc:
        extra["icc_profile"] = icc
    if exif:
        extra["exif"] = exif
    buffer = io.BytesIO()
    if fmt == "JPG":
        image.save(buffer, "JPEG", quality=quality, subsampling=0 if quality >= 88 else 2,
                   optimize=True, **extra)
    elif fmt == "WEBP":
        if max(image.size) > 16383:
            raise Failed("слишком большие стороны для WEBP")
        image.save(buffer, "WEBP", quality=quality, method=4, **extra)
    else:
        image.save(buffer, "AVIF", quality=max(quality - 14, 20), speed=7, **extra)
    return buffer.getvalue(), image.size


def _pages_inside(path):
    try:
        with Image.open(path) as image:
            return getattr(image, "n_frames", 1) if image.format == "TIFF" else 1
    except Exception:
        return 1


def _load_photo(source, cancelled):
    if _pages_inside(source.path) > 1:  # иначе в копию попала бы только первая страница
        raise Failed("в TIFF несколько страниц: собери из него PDF в конвертере и сожми PDF")
    image = _open_picture(source.path)
    source.fmt = _picture_format(image, source.path)
    sizes = []
    for k in ANCHORS:
        _check(cancelled)
        sizes.append(len(_pack_photo(image, source.fmt, k)[0]))
    source.curve = _monotone(sizes, source.size)
    source.note = f"{image.width}×{image.height}"
    source.data = {"size": image.size}
    if source.fmt.lower() not in source.path.lower()[-5:].replace("jpeg", "jpg"):
        source.warn = f"Сжатая копия будет в {source.fmt}"
    if source.curve[0] >= source.size * .95:
        source.warn = "Файл уже сжат до предела"


def _preview_photo(source, k):
    image = _open_picture(source.path)
    data, _ = _pack_photo(image, source.fmt, k)
    after = Image.open(io.BytesIO(data))
    after.load()
    return Preview(image, after)


# ============================================================ видео и звук
def _load_media(source, cancelled):
    info = convert.probe(source.path)
    _check(cancelled)
    length = info["duration"]
    if length <= 0:
        raise Failed("не удалось узнать длительность")
    source.duration = length
    source.note = f"{int(length) // 60}:{int(length) % 60:02d}"
    if source.kind == "vid":
        if not info["video"]:
            raise Failed("в файле нет картинки")
        import re
        line = info["video"][0]
        found = re.search(r"\b(\d{2,5})x(\d{2,5})\b", line)
        rate = re.search(r"([\d.]+) fps", line)
        width, height = (int(found[1]), int(found[2])) if found else (1280, 720)
        source.data = {"size": (width, height), "fps": float(rate[1]) if rate else 30.0,
                       "audio": bool(info["audio"])}
        source.fmt = "MP4"
        source.note += f" · {min(width, height)}p"
        floor = (90_000 + (48_000 if info["audio"] else 0)) * length / 8
        top = max(source.size * .92, floor * 1.15)
        source.curve = _monotone([floor * (top / floor) ** k for k in ANCHORS], source.size)
        if floor >= source.size * .8:
            source.warn = "Ролик уже сжат очень сильно"
    else:
        if not info["audio"]:
            raise Failed("в файле нет звука")
        ext = os.path.splitext(source.path)[1].lower()
        source.fmt = {".mp3": "MP3", ".m4a": "M4A", ".aac": "M4A", ".ogg": "OGG",
                      ".opus": "OPUS"}.get(ext, "MP3")
        current = source.size * 8 / length
        top = max(min(320_000, current * .92), 40_000)
        source.curve = _monotone([32_000 * (top / 32_000) ** k * length / 8 for k in ANCHORS],
                                 source.size)
        if source.fmt.lower() != ext[1:]:
            source.warn = f"Сжатая копия будет в {source.fmt}"
        if current < 48_000:
            source.warn = "Звук уже сжат очень сильно"


def video_plan(source, bytes_wanted):
    """Битрейты и сторона кадра под нужный вес."""
    rate = bytes_wanted * 8 / source.duration * .975  # запас на контейнер
    sound = min(max(rate * .12, 48_000), 160_000) if source.data["audio"] else 0
    picture = max(rate - sound, 40_000)
    width, height = source.data["size"]
    fps, short = source.data["fps"] or 30, min(width, height)
    side = short
    for step in (short, *[s for s in SIDES if s < short]):
        side = step
        pixels = width * height * (step / short) ** 2
        if picture / (pixels * fps) >= .045:
            break
    return int(picture), int(sound), side


def _video_filter(source, side):
    if side >= min(source.data["size"]):
        return "scale=trunc(iw/2)*2:trunc(ih/2)*2"
    return convert._scale(str(side))


def _audio_rate(source, k):
    return int(size_at(source, k) * 8 / source.duration)


def _audio_codec(fmt, rate):
    codec = {"MP3": "libmp3lame", "M4A": "aac", "OGG": "libvorbis", "OPUS": "libopus"}[fmt]
    result = ["-c:a", codec, "-b:a", str(max(rate, 32_000))]
    if rate < 56_000 and fmt in ("OGG", "M4A"):
        result += ["-ac", "1"]
    if fmt == "OPUS":
        result += ["-ar", "48000"]
    return result


def _ffmpeg(*arguments):
    run = subprocess.run([convert.tool(), "-hide_banner", "-nostdin", "-y", "-v", "error",
                          *arguments], capture_output=True, timeout=180, creationflags=NO_WINDOW)
    if run.returncode:
        tail = run.stderr.decode("utf-8", "replace").strip().splitlines()
        raise Failed("FFmpeg не справился: " + (tail[-1][-120:] if tail else "без объяснений"))


def _read(path):
    with open(path, "rb") as file:
        return file.read()


def _preview_video(source, k, spot, folder):
    moment = min(max(spot, 0), 1) * max(source.duration - .2, 0)
    start = max(moment - 1.0, 0.0)
    picture, _, side = video_plan(source, size_at(source, k))
    clip, one, two = (os.path.join(folder, n) for n in ("clip.mp4", "before.png", "after.png"))
    _ffmpeg("-ss", f"{start:.3f}", "-t", "2", "-i", source.path, "-map", "0:v:0", "-an",
            "-vf", _video_filter(source, side), "-c:v", "libx264", "-preset", "medium",
            "-b:v", str(picture), "-maxrate", str(picture * 3 // 2), "-bufsize", str(picture * 2),
            "-pix_fmt", "yuv420p", clip)
    _ffmpeg("-ss", f"{moment:.3f}", "-i", source.path, "-frames:v", "1", one)
    _ffmpeg("-ss", f"{moment - start:.3f}", "-i", clip, "-frames:v", "1", two)
    if not os.path.exists(two):  # самый конец ролика
        _ffmpeg("-i", clip, "-frames:v", "1", two)
    return Preview(_read(one), _read(two))


def _preview_audio(source, k, spot, folder):
    """10 секунд до и после: спектр, чтобы увидеть, и WAV, чтобы послушать."""
    span = min(source.duration, 10.0)
    start = min(max(spot, 0), 1) * max(source.duration - span, 0)
    before, packed, after = (os.path.join(folder, n) for n in
                             ("before.wav", f"clip.{source.fmt.lower()}", "after.wav"))
    cut = ("-ss", f"{start:.2f}", "-t", f"{span:.2f}", "-i", source.path, "-map", "0:a:0", "-vn")
    _ffmpeg(*cut, "-c:a", "pcm_s16le", "-ar", "44100", before)
    _ffmpeg(*cut, *_audio_codec(source.fmt, _audio_rate(source, k)), packed)
    _ffmpeg("-i", packed, "-c:a", "pcm_s16le", "-ar", "44100", after)
    pictures = []
    for wav in (before, after):
        png = wav[:-3] + "png"
        _ffmpeg("-i", wav, "-lavfi", "showspectrumpic=s=900x900:legend=0:color=fiery:scale=log",
                "-frames:v", "1", png)
        pictures.append(_read(png))
    return Preview(*pictures, sound=(before, after))


def _write_video(source, bytes_wanted, target, progress, cancelled):
    picture, sound, side = video_plan(source, bytes_wanted)
    with tempfile.TemporaryDirectory(prefix="lovi-pass-") as folder:
        head = [convert.tool(), "-hide_banner", "-nostdin", "-y", "-v", "error", "-i", source.path,
                "-map", "0:v:0"]
        video = ["-vf", _video_filter(source, side), "-c:v", "libx264", "-preset", "medium",
                 "-b:v", str(picture), "-pix_fmt", "yuv420p",
                 "-passlogfile:v", os.path.join(folder, "log")]
        tail = ["-progress", "pipe:1", "-nostats"]
        # «:v» обязательно: иначе новый FFmpeg ждёт журнал прохода и для звука
        convert.run_ffmpeg([*head, *video, "-pass:v", "1", "-an", "-f", "null", *tail, os.devnull],
                           source.duration, lambda v: progress(v * .45), cancelled)
        audio = (["-map", "0:a:0", "-c:a", "aac", "-b:a", str(sound), "-ac", "2"]
                 if sound else ["-an"])
        convert.run_ffmpeg([*head, *audio, *video, "-pass:v", "2", "-movflags", "+faststart",
                            *tail, target],
                           source.duration, lambda v: progress(.45 + v * .55), cancelled)
    return f"{side}p · {picture // 1000} кбит/с"


def _write_audio(source, bytes_wanted, target, progress, cancelled):
    rate = int(bytes_wanted * 8 / source.duration * .985)
    command = [convert.tool(), "-hide_banner", "-nostdin", "-y", "-v", "error", "-i", source.path,
               "-map", "0:a:0", "-vn", *_audio_codec(source.fmt, rate),
               "-progress", "pipe:1", "-nostats", target]
    convert.run_ffmpeg(command, source.duration, progress, cancelled)
    return f"{max(rate, 32_000) // 1000} кбит/с"


# ===================================================================== общее
def load(path, cancelled=lambda: False):
    """Читает файл и строит кривую веса. Ошибка бросается как Failed."""
    kind = kind_of(path)
    if not kind:
        raise Failed("такой файл сжимать не умею")
    try:
        source = Source(path, kind, os.path.getsize(path))
        if not source.size:
            raise Failed("файл пустой")
        {"pdf": _load_pdf, "img": _load_photo, "vid": _load_media, "aud": _load_media}[kind](
            source, cancelled)
    except (Failed, pdfmaker.Cancelled):
        raise
    except PermissionError:
        raise Failed("нет доступа к файлу")
    except Exception as error:
        raise Failed(str(error)[:140] or "не получилось прочитать файл")
    return source


def grade(source, k):
    """(оценка словами, тон 0 хорошо / 1 терпимо / 2 потери, подробности)."""
    if source.kind == "pdf":
        dpi = int(round(_mix(k, PDF_DPI)))
        word, tone = (("Для печати", 0) if dpi >= 220 else ("Отлично на экране", 0) if dpi >= 130
                      else ("Читается хорошо", 1) if dpi >= 90 else ("Заметны потери", 2))
        return word, tone, f"картинки до {dpi} dpi"
    if source.kind == "img":
        quality, scale = _mix(k, PIC_QUALITY), _mix(k, PIC_SCALE)
        word, tone = (("Не отличить", 0) if quality >= 80 and scale > .97
                      else ("Отличное", 0) if quality >= 66
                      else ("Заметно вблизи", 1) if quality >= 46 else ("Заметны потери", 2))
        width, height = source.data["size"]
        scale = scale if scale < .99 else 1
        return word, tone, f"{max(round(width * scale), 1)}×{max(round(height * scale), 1)}"
    if source.kind == "vid":
        picture, _, side = video_plan(source, size_at(source, k))
        width, height = source.data["size"]
        pixels = width * height * (side / min(width, height)) ** 2
        bits = picture / (pixels * (source.data["fps"] or 30))
        word, tone = (("Отличное", 0) if bits >= .09 else ("Хорошее", 0) if bits >= .06
                      else ("Заметно в движении", 1) if bits >= .035 else ("Заметны потери", 2))
        return word, tone, f"{side}p · {picture / 1e6:.1f} Мбит/с".replace(".", ",")
    rate = _audio_rate(source, k) // 1000
    word, tone = (("Не отличить", 0) if rate >= 190 else ("Хорошее", 0) if rate >= 125
                  else ("Слышно вблизи", 1) if rate >= 88 else ("Заметны потери", 2))
    return word, tone, f"{rate} кбит/с"


def preview(source, k, spot=0, folder="", cancelled=lambda: False):
    """spot: у PDF номер страницы, у видео и звука доля длительности.
    folder нужен видео и звуку для черновиков."""
    if source.kind == "pdf":
        return _preview_pdf(source, k, spot, cancelled)
    if source.kind == "img":
        return _preview_photo(source, k)
    make = _preview_video if source.kind == "vid" else _preview_audio
    return make(source, k, spot, folder)


def compress(source, k, folder, limit=None, progress=lambda v: None, cancelled=lambda: False):
    """Пишет сжатую копию. limit: вес, который нельзя превышать (если вписан вручную)."""
    started = time.monotonic()
    result = Result(before=source.size)
    draft, best = "", ""
    try:
        os.makedirs(folder, exist_ok=True)
        ext = source.fmt.lower()
        wanted = size_at(source, k) if limit is None else limit
        photo = _open_picture(source.path) if source.kind == "img" else None
        for attempt in range(4):
            _check(cancelled)
            draft = convert.draft(folder, ext)
            span = (lambda v, a=attempt: progress(v if a == 0 else .9 + v * .09))
            if source.kind == "pdf":
                _write_pdf(source, k, draft, span, cancelled)
                detail = grade(source, k)[2]
            elif source.kind == "img":
                data, size = _pack_photo(photo, source.fmt, k)
                with open(draft, "wb") as file:
                    file.write(data)
                detail = f"{size[0]}×{size[1]}"
            elif source.kind == "vid":
                detail = _write_video(source, wanted, draft, span, cancelled)
            else:
                detail = _write_audio(source, wanted, draft, span, cancelled)
            size = os.path.getsize(draft)
            if not best or size < result.size:
                if best:
                    os.remove(best)
                best, result.size, result.detail = draft, size, detail
            else:
                os.remove(draft)
            draft = ""
            if limit is None or size <= limit * 1.005:
                break
            # вышло тяжелее обещанного: берём ниже и повторяем
            if source.kind in ("vid", "aud"):
                wanted = int(wanted * limit / size * .98)
            else:
                if k <= 0:
                    break
                lower = level_for([source], size_at(source, k) * limit / size * .98)
                k = max(lower if lower < k - .005 else k - .12, 0.0)
        if result.size >= source.size * .98:
            raise Failed("меньше не выйдет: файл уже сжат")
        stem = os.path.splitext(source.name)[0]
        result.path = convert.free_path(folder, f"{stem} (сжатый)", ext)
        os.replace(best, result.path)
        best = ""
        progress(1.0)
    except pdfmaker.Cancelled:
        raise
    except Failed as error:
        result.error, result.size = str(error), 0
    except OSError:
        result.error, result.size = "не получилось записать файл: проверь папку и место на диске", 0
    except Exception as error:
        result.error, result.size = str(error)[:140] or "неизвестная ошибка", 0
    finally:
        for path in (draft, best):
            if path and os.path.exists(path):
                os.remove(path)
    result.seconds = time.monotonic() - started
    return result
