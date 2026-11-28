"""Пакет картинок в один PDF.

JPEG вкладывается в документ байт в байт: качество не теряется, поворот из EXIF
делается матрицей страницы. Остальные форматы пакуются без потерь (Flate).
Файл пишется по странице, поэтому большие пачки не копятся в памяти."""
import hashlib
import io
import os
import struct
import time
import zlib
from dataclasses import dataclass, field

from PIL import Image, ImageOps

try:  # HEIC с айфона: без библиотеки такие файлы честно попадут в «не читается»
    from pi_heif import register_heif_opener
    register_heif_opener()
    HEIF = True
except ImportError:
    HEIF = False

Image.MAX_IMAGE_PIXELS = 600_000_000  # широкоформатные макеты крупнее обычного лимита

TYPES = (".jpg", ".jpeg", ".jfif", ".png", ".webp", ".bmp", ".tif", ".tiff", ".gif", ".ico",
         ".heic", ".heif", ".avif")
PAGES = {"a4": (595.28, 841.89), "a3": (841.89, 1190.55)}
MARGINS = {"none": 0.0, "thin": 14.17, "normal": 42.52}  # 0, 5 и 15 мм
LIMIT = 14400.0  # самая большая сторона страницы, которую понимают читалки
SPACES = {"L": ("/DeviceGray", 1, b"GRAY"), "RGB": ("/DeviceRGB", 3, b"RGB "),
          "CMYK": ("/DeviceCMYK", 4, b"CMYK")}


class Cancelled(Exception):
    pass


@dataclass
class Result:
    path: str
    pages: int
    size: int
    seconds: float
    skipped: list = field(default_factory=list)  # (путь, причина)


@dataclass
class Picture:
    width: int       # пиксели в самом потоке
    height: int
    mode: str
    data: bytes
    filter: str
    turn: int = 1    # ориентация EXIF 1..8
    dpi: float = 96.0
    icc: bytes = b""
    extra: str = ""


def is_image(path):
    return os.path.splitext(path)[1].lower() in TYPES


def reason(error):
    if isinstance(error, FileNotFoundError):
        return "файл перемещён или удалён"
    if isinstance(error, PermissionError):
        return "нет доступа к файлу"
    if isinstance(error, (MemoryError, Image.DecompressionBombError)):
        return "картинка слишком большая"
    return "файл повреждён или не картинка"


def _dpi(image):
    try:
        value = float(image.info.get("dpi", (0, 0))[0])
    except (TypeError, ValueError, ZeroDivisionError, IndexError):
        return 96.0
    return value if 50 <= value <= 1200 else 96.0


def _icc(image, mode):
    data = image.info.get("icc_profile") or b""
    return data if len(data) > 128 and data[16:20] == SPACES[mode][2] else b""


def _idat(image):
    """Сжатые строки PNG: PDF читает их как есть (предиктор 15)."""
    buffer = io.BytesIO()
    image.save(buffer, "PNG", compress_level=6, icc_profile=None)
    raw, at, parts = buffer.getvalue(), 8, []
    while at < len(raw):
        size = struct.unpack(">I", raw[at:at + 4])[0]
        if raw[at + 4:at + 8] == b"IDAT":
            parts.append(raw[at + 8:at + 8 + size])
        at += size + 12
    return b"".join(parts)


def _flatten(image):
    """Приводит кадр к L, RGB или CMYK; прозрачность ложится на белый лист."""
    if image.mode in ("RGB", "L", "CMYK"):
        return image
    if image.mode == "1":
        return image.convert("L")
    if image.mode.startswith(("I", "F")):  # 16 бит на канал
        scale = 1 / 256 if image.getextrema()[1] > 255 else 1
        return image.convert("F").point(lambda v: v * scale).convert("L")
    if image.mode in ("RGBA", "LA", "PA", "La", "RGBa") or "transparency" in image.info:
        gray = image.mode in ("LA", "La")
        layer = image.convert("RGBA")
        sheet = Image.new("RGB", layer.size, "white")
        sheet.paste(layer, mask=layer.getchannel("A"))
        return sheet.convert("L") if gray else sheet
    return image.convert("RGB")


# как готовить фото перед сборкой: длинная сторона и качество JPEG; «orig» кладёт как есть
SHRINK = {"screen": (1920, 82), "mail": (1280, 70)}
# поворот на четверть по часовой поверх ориентации из EXIF
CLOCKWISE = {1: 6, 6: 3, 3: 8, 8: 1, 2: 7, 7: 4, 4: 5, 5: 2}


def turned(orientation, quarters):
    for _ in range(quarters % 4):
        orientation = CLOCKWISE[orientation]
    return orientation


def _smaller(frame, original, shrink):
    """Уменьшенная копия кадра в JPEG; если она не легче исходной, остаётся исходная."""
    if original.mode == "CMYK":  # перевод в RGB сдвинул бы цвета печатного макета
        return original
    edge, quality = SHRINK[shrink]
    image = frame.copy()
    image.thumbnail((edge, edge), Image.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=quality, optimize=True)
    data = buffer.getvalue()
    # готовый JPEG пережимаем только ради заметной экономии: иначе зря теряется качество
    gain = .85 if original.filter == "/DCTDecode" else 1
    if len(data) >= len(original.data) * gain:
        return original
    scale = image.width / frame.width  # лист «по фото» остаётся того же размера
    return Picture(image.width, image.height, image.mode, data, "/DCTDecode", 1,
                   original.dpi * scale, original.icc)


def pictures(path, shrink="orig"):
    """Страницы из одного файла: многостраничный TIFF даёт несколько."""
    with Image.open(path) as image:
        if image.format in ("JPEG", "MPO") and image.mode in SPACES:
            turn = image.getexif().get(274, 1)
            with open(path, "rb") as file:
                data = file.read()
            image.load()  # обрезанный файл должен отсеяться, а не испортить документ
            extra = " /Decode [1 0 1 0 1 0 1 0]" if image.mode == "CMYK" and "adobe" in image.info else ""
            whole = Picture(image.width, image.height, image.mode, data, "/DCTDecode",
                            turn if turn in range(1, 9) else 1, _dpi(image),
                            _icc(image, image.mode), extra)
            if shrink != "orig" and image.mode != "CMYK":
                upright = ImageOps.exif_transpose(image)
                small = _smaller(upright, whole, shrink)
                if small is not whole:
                    whole = small
            yield whole
            return
        count = getattr(image, "n_frames", 1) if image.format == "TIFF" else 1
        for number in range(count):
            image.seek(number)
            image.load()
            frame = _flatten(ImageOps.exif_transpose(image))
            icc = _icc(image, frame.mode)
            if frame.mode == "CMYK":
                data, extra = zlib.compress(frame.tobytes(), 6), ""
            else:
                colors = SPACES[frame.mode][1]
                data = _idat(frame)
                extra = (f" /DecodeParms << /Predictor 15 /Colors {colors} /BitsPerComponent 8"
                         f" /Columns {frame.width} >>")
            whole = Picture(frame.width, frame.height, frame.mode, data, "/FlateDecode",
                            1, _dpi(image), icc, extra)
            yield whole if shrink == "orig" else _smaller(frame, whole, shrink)


def estimate(path, shrink="orig"):
    """Сколько байт этот файл займёт в готовом PDF."""
    return sum(len(p.data) + len(p.icc) // 2 + 400 for p in pictures(path, shrink))


def miniature(path, side=240):
    """Превью с сохранением пропорций: (байты RGBA, ш, в)."""
    with Image.open(path) as image:
        image.draft("RGB", (side * 2, side * 2))
        image.load()
        small = ImageOps.exif_transpose(image)
        if small.mode.startswith(("I", "F")):
            small = _flatten(small)
        small = small.convert("RGBA")
        small.thumbnail((side, side), Image.LANCZOS)
        return small.tobytes(), small.width, small.height


def layout(width, height, dpi, page="photo", margin="none", turn="auto"):
    """Размер листа и место картинки на нём: (лист_ш, лист_в, x, y, ш, в) в пунктах."""
    gap = MARGINS.get(margin, 0.0)
    if page not in PAGES:  # лист по размеру фото
        w, h = width * 72 / dpi, height * 72 / dpi
        scale = min(1.0, (LIMIT - 2 * gap) / max(w, h))
        w, h = max(w * scale, 3.0), max(h * scale, 3.0)
        return w + 2 * gap, h + 2 * gap, gap, gap, w, h
    short, long = PAGES[page]
    wide = width > height if turn == "auto" else turn == "land"
    sheet_w, sheet_h = (long, short) if wide else (short, long)
    scale = min((sheet_w - 2 * gap) / width, (sheet_h - 2 * gap) / height)
    w, h = width * scale, height * scale
    return sheet_w, sheet_h, (sheet_w - w) / 2, (sheet_h - h) / 2, w, h


# где на листе (доли X вправо, Y вниз) оказывается точка (s вправо, t вниз) из файла
TURNS = {1: lambda s, t: (s, t), 2: lambda s, t: (1 - s, t), 3: lambda s, t: (1 - s, 1 - t),
         4: lambda s, t: (s, 1 - t), 5: lambda s, t: (t, s), 6: lambda s, t: (1 - t, s),
         7: lambda s, t: (1 - t, 1 - s), 8: lambda s, t: (t, 1 - s)}


def matrix(turn, x, y, w, h):
    def point(u, v):
        across, down = TURNS[turn](u, 1 - v)
        return x + w * across, y + h * (1 - down)

    origin, right, up = point(0, 0), point(1, 0), point(0, 1)
    return (right[0] - origin[0], right[1] - origin[1],
            up[0] - origin[0], up[1] - origin[1], *origin)


class Writer:
    """Объекты PDF пишутся в файл сразу; таблица ссылок собирается в конце."""

    def __init__(self, file):
        self.file, self.offsets, self.pages, self.profiles = file, {}, [], {}
        self.count = 2  # 1 — каталог, 2 — список страниц
        file.write(b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n")

    def add(self, body, stream=None, number=None):
        if number is None:
            self.count += 1
            number = self.count
        self.offsets[number] = self.file.tell()
        self.file.write(f"{number} 0 obj\n".encode())
        if stream is None:
            self.file.write(f"<< {body} >>".encode())
        else:
            self.file.write(f"<< {body} /Length {len(stream)} >>\nstream\n".encode())
            self.file.write(stream)
            self.file.write(b"\nendstream")
        self.file.write(b"\nendobj\n")
        return number

    def space(self, picture):
        name, colors, _ = SPACES[picture.mode]
        if not picture.icc:
            return name
        key = hashlib.sha1(picture.icc).digest()
        if key not in self.profiles:
            self.profiles[key] = self.add(f"/N {colors} /Alternate {name} /Filter /FlateDecode",
                                          zlib.compress(picture.icc))
        return f"[/ICCBased {self.profiles[key]} 0 R]"

    def page(self, picture, page, margin, turn):
        space = self.space(picture)
        image = self.add(
            f"/Type /XObject /Subtype /Image /Width {picture.width} /Height {picture.height}"
            f" /ColorSpace {space} /BitsPerComponent 8 /Filter {picture.filter}{picture.extra}",
            picture.data)
        shown = (picture.width, picture.height)
        if picture.turn >= 5:
            shown = shown[::-1]
        sheet_w, sheet_h, *box = layout(*shown, picture.dpi, page, margin, turn)
        numbers = " ".join(f"{v:.4f}" for v in matrix(picture.turn, *box))
        content = self.add("", f"q {numbers} cm /Im Do Q".encode())
        self.pages.append(self.add(
            f"/Type /Page /Parent 2 0 R /MediaBox [0 0 {sheet_w:.4f} {sheet_h:.4f}]"
            f" /Resources << /XObject << /Im {image} 0 R >> >> /Contents {content} 0 R"))

    def finish(self, title):
        kids = " ".join(f"{n} 0 R" for n in self.pages)
        self.add(f"/Type /Pages /Count {len(self.pages)} /Kids [{kids}]", number=2)
        self.add("/Type /Catalog /Pages 2 0 R", number=1)
        text = (b"\xfe\xff" + title.encode("utf-16-be", "replace")).hex()
        info = self.add(f"/Title <{text}> /Producer (LOVI)")
        start = self.file.tell()
        self.file.write(f"xref\n0 {self.count + 1}\n0000000000 65535 f \n".encode())
        for number in range(1, self.count + 1):
            self.file.write(f"{self.offsets[number]:010d} 00000 n \n".encode())
        self.file.write(f"trailer\n<< /Size {self.count + 1} /Root 1 0 R /Info {info} 0 R >>\n"
                        f"startxref\n{start}\n%%EOF\n".encode())


def clean_name(name):
    """Имя без запрещённых в Windows знаков и без повторного «.pdf»."""
    name = "".join(c for c in name if c not in '<>:"/\\|?*' and ord(c) >= 32).strip(" .")
    if name.lower().endswith(".pdf"):
        name = name[:-4].rstrip(" .")
    reserved = {"con", "prn", "aux", "nul", *(f"{p}{i}" for p in ("com", "lpt") for i in range(1, 10))}
    if name.split(".")[0].lower() in reserved:
        name = "_" + name
    return name[:120] or "Документ"


def free_path(folder, name):
    """Готовые файлы не перезаписываются: «имя (2).pdf»."""
    path, number = os.path.join(folder, name + ".pdf"), 2
    while os.path.exists(path):
        path = os.path.join(folder, f"{name} ({number}).pdf")
        number += 1
    return path


def make_pdf(paths, folder, name, page="photo", margin="none", turn="auto",
             progress=None, cancelled=None, turns=None, shrink="orig"):
    """Собирает PDF в порядке списка. Нечитаемые файлы пропускаются и называются."""
    started, name = time.monotonic(), clean_name(name)
    os.makedirs(folder, exist_ok=True)
    part = os.path.join(folder, f".{name}.{os.getpid()}.{int(started * 1000)}.part")
    skipped = []

    def check():
        if cancelled and cancelled():
            raise Cancelled()

    try:
        with open(part, "wb") as file:
            writer = Writer(file)
            for index, path in enumerate(paths):
                check()
                source = pictures(path, shrink)
                quarters = turns[index] if turns else 0
                while True:
                    try:  # ошибки чтения картинки и ошибки записи PDF не смешиваются
                        picture = next(source, None)
                    except Exception as error:
                        skipped.append((path, reason(error)))
                        break
                    if picture is None:
                        break
                    check()
                    picture.turn = turned(picture.turn, quarters)
                    writer.page(picture, page, margin, turn)
                if progress:
                    progress(index + 1, len(paths))
            if not writer.pages:
                raise ValueError("Ни одна картинка не прочиталась")
            writer.finish(name)
        check()
        target = free_path(folder, name)
        os.replace(part, target)
    finally:
        if os.path.exists(part):
            os.remove(part)
    return Result(target, len(writer.pages), os.path.getsize(target),
                  time.monotonic() - started, skipped)


def thumbnail(path, side=96):
    """Миниатюра для списка: (байты RGBA, ш, в, ширина фото, высота фото, страниц)."""
    with Image.open(path) as image:
        pages = getattr(image, "n_frames", 1) if image.format == "TIFF" else 1
        width, height = image.size
        if image.getexif().get(274, 1) >= 5:
            width, height = height, width
        image.draft("RGB", (side * 2, side * 2))  # JPEG читается сразу уменьшенным
        image.load()
        small = ImageOps.exif_transpose(image)
        if small.mode.startswith(("I", "F")):
            small = _flatten(small)
        small = ImageOps.fit(small.convert("RGBA"), (side, side))
        return small.tobytes(), side, side, width, height, pages
