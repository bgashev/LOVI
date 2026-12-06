"""Значки файлов, которые открывает LOVI: чёрная плитка (или светлая), цветной знак, подпись.

Установщик кладёт готовые .ico в папку icons рядом с программой (их рисует
installer/launchers.py), а программа только переключает тип файла на нужный цвет."""
import struct
import sys
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter, QPainterPath, QPen

from . import viewers

# тип значка: подпись и цвет знака
TYPES = {"video": ("VIDEO", "#7A5CFF"), "music": ("AUDIO", "#FF5C39"), "photo": ("IMAGE", "#2F8CFF"),
         "pdf": ("PDF", "#E5484D"), "cdr": ("CDR", "#6DAA2C"), "archive": ("ZIP", "#F2A93B"),
         "torrent": ("TORRENT", "#17A673")}
TONES = ("dark", "light")
SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
AUDIO = (".mp3", ".wav", ".flac", ".aac", ".m4a", ".ogg", ".opus", ".wma", ".aif", ".aiff")


def extension_icons():
    """Значок на каждое расширение, которое открывает LOVI: знак вида и подпись-расширение."""
    found = {}
    for kind, extensions in viewers.KINDS.items():
        for ext in extensions:
            if ext != ".ts":  # его в системе не предлагаем: это ещё и код
                found[ext[1:]] = "music" if ext in AUDIO else {"player": "video"}.get(kind, kind)
    return found


EXT = {}


def all_keys():
    return [*TYPES, *(key for key in EXT if key not in TYPES)]


def spec(key):
    """(знак, подпись, цвет) значка по ключу."""
    if key in TYPES:
        return key, *TYPES[key]
    glyph = EXT[key]
    return glyph, key.upper(), TYPES[glyph][1]


def kind_for(progid_kind):
    """Какой значок у типа файла LOVI.<вид>."""
    return {"player": "video", "magnet": "torrent"}.get(progid_kind, progid_kind)


def file_name(kind, tone):
    return f"{kind}-{tone}.ico"


def line(path, *points):
    path.moveTo(*points[0])
    for point in points[1:]:
        path.lineTo(*point)


def glyph(p, kind, colour, width):
    """Знак в поле 100 × 100."""
    pen = QPen(colour, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    stroke, solid = QPainterPath(), QPainterPath()
    solid.setFillRule(Qt.WindingFill)
    if kind == "torrent":
        line(stroke, (50, 16), (50, 62))
        line(stroke, (30, 44), (50, 64), (70, 44))
        line(stroke, (22, 82), (78, 82))
    elif kind == "music":
        line(stroke, (38, 72), (38, 26), (76, 18), (76, 64))
        solid.addEllipse(QPointF(28, 73), 13, 11)
        solid.addEllipse(QPointF(66, 65), 13, 11)
    elif kind == "video":
        line(solid, (32, 24), (76, 50), (32, 76), (32, 24))
    elif kind == "photo":
        solid.addEllipse(QPointF(68, 30), 9, 9)
        line(solid, (14, 80), (38, 42), (55, 66), (66, 54), (86, 80), (14, 80))
    elif kind == "pdf":
        line(stroke, (26, 14), (60, 14), (76, 30), (76, 86), (26, 86), (26, 14))
        for y, end in ((44, 62), (57, 62), (70, 52)):
            line(stroke, (39, y), (end, y))
    elif kind == "cdr":  # перо с узлами
        line(stroke, (50, 12), (74, 52), (62, 72), (38, 72), (26, 52), (50, 12))
        line(stroke, (50, 14), (50, 46))
        stroke.addEllipse(QPointF(50, 52), 6, 6)
        line(stroke, (36, 86), (64, 86))
    else:  # archive: коробка с замком
        line(stroke, (16, 34), (84, 34), (84, 84), (16, 84), (16, 34), (26, 16), (74, 16), (84, 34))
        for y in (34, 46, 58):
            line(stroke, (50, y), (50, y + 4))
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    p.drawPath(stroke)
    p.setBrush(colour)
    p.drawPath(solid)


def paint(p, kind, tone, size):
    """Значок в квадрате size × size с началом в (0, 0)."""
    kind, label, colour = spec(kind)
    dark, small = tone == "dark", size <= 32
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.TextAntialiasing)
    p.scale(size / 256, size / 256)
    p.setPen(QPen(QColor("#4A453E" if dark else "#C9C2B6"), 9 if small else 3))
    p.setBrush(QColor("#151311" if dark else "#FFFDF9"))
    p.drawRoundedRect(QRectF(12, 12, 232, 232), 56, 56)
    p.save()
    if small:  # мелкому значку подпись не нужна: знак крупнее
        p.translate(43, 43)
        p.scale(1.7, 1.7)
        glyph(p, kind, QColor(colour), 13)
    else:
        p.translate(63, 36)
        p.scale(1.3, 1.3)
        glyph(p, kind, QColor(colour), 10)
    p.restore()
    if not small:
        font = QFont("Segoe UI")
        font.setWeight(QFont.ExtraBold)
        font.setPixelSize(34)
        wide = QFontMetricsF(font).horizontalAdvance(label)
        if wide > 186:
            font.setPixelSize(int(34 * 186 / wide))
        p.setFont(font)
        p.setPen(QColor("#F4F0EA" if dark else "#2A2723"))
        p.drawText(QRectF(12, 182, 232, 46), Qt.AlignCenter, label)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#FF5C39"))
        p.drawEllipse(QPointF(204, 50), 13, 13)
    p.restore()


def png(kind, tone, size):
    image = QImage(size, size, QImage.Format_ARGB32)
    image.fill(Qt.transparent)
    p = QPainter(image)
    paint(p, kind, tone, size)
    p.end()
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(data)


def write_ico(path, kind, tone):
    """Один .ico со всеми размерами: Проводник берёт подходящий."""
    images = [png(kind, tone, size) for size in SIZES]
    offset = 6 + 16 * len(images)
    head = struct.pack("<HHH", 0, 1, len(images))
    for size, data in zip(SIZES, images):
        side = size % 256  # 256 записывается нулём
        head += struct.pack("<BBBBHHII", side, side, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    Path(path).write_bytes(head + b"".join(images))


def write_all(folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    for kind in all_keys():
        for tone in TONES:
            write_ico(folder / file_name(kind, tone), kind, tone)


# --- Windows: переключить цвет у уже зарегистрированных типов -------------------------

def tone_for(mode, app_dark, system_dark):
    if mode in TONES:
        return mode
    return "dark" if (app_dark if mode == "app" else system_dark) else "light"


def apply(tone, folder=None, registry=None, notify=None):
    """Пишет DefaultIcon типам LOVI.*; True, если что-то изменилось.
    Трогаем только то, что прописал установщик: из папки с исходниками ничего не меняется."""
    if registry is None:
        if sys.platform != "win32" or not getattr(sys, "frozen", False):
            return False
        import winreg as registry
    folder = Path(folder or Path(sys.executable).parent / "icons")
    changed = False
    for progid in (*EXT, "magnet"):
        icon = folder / file_name("torrent" if progid == "magnet" else progid, tone)
        if not icon.is_file():
            continue
        key = f"Software\\Classes\\LOVI.{progid}\\DefaultIcon"
        wanted = f"{icon},0"
        try:
            with registry.OpenKey(registry.HKEY_CURRENT_USER, key, 0,
                                  registry.KEY_READ | registry.KEY_WRITE) as opened:
                try:
                    now = registry.QueryValueEx(opened, "")[0]
                except OSError:
                    now = ""
                if now != wanted:
                    registry.SetValueEx(opened, "", 0, registry.REG_SZ, wanted)
                    changed = True
        except OSError:
            continue  # такого типа нет: программа не установлена
    if changed:
        if notify is None:
            import ctypes
            notify = ctypes.windll.shell32.SHChangeNotify
        notify(0x08000000, 0, None, None)  # Проводнику: значки сменились
    return changed


EXT.update(extension_icons())
