"""Значки узлов в сетке 24×24 и общие мазки HotKey."""
import re

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QTransform

PATHS = {
    "accent": "M7 20l5-12 5 12M9 15.5h6M12 5l3-3", "bold": "M7 4h6a4 4 0 0 1 0 8H7zM7 12h7a4 4 0 0 1 0 8H7z", "strike": "M4 12h16M16 7a4 3 0 0 0-4-3c-3 0-5 1.500-5 4 0 1.500 1 3 3 4M8 17a4 3 0 0 0 4 3c3 0 5-1.500 5-4",
    "quote": "M6 8h4v5a4 4 0 0 1-4 4M14 8h4v5a4 4 0 0 1-4 4", "text": "M5 6h14M5 11h14M5 16h9", "ai": "M12 3l1.9 5.6L19.5 10.5l-5.6 1.9L12 18l-1.9-5.6L4.500 10.500l5.600-1.900z", "swap": "M4 8h14M14 4l4 4-4 4M20 16H6M10 12l-4 4 4 4",
    "count": "M6 3h12v18H6zM9 7h6M9 12h.1M12 12h.1M15 12h.1M9 16h.1M12 16h.1M15 16h.1", "paste": "M9 4h6v3H9zM9 5H6v16h12V5h-3M9 13h6M9 17h4", "clip": "M9 4h6v3H9zM9 5H6v16h12V5h-3", "copy": "M8 8h11v12H8zM5 16V4h11",
    "key": "M3 7h18v10H3zM7 11h.1M11 11h.1M15 11h.1M8 14h8", "wins": "M4 4h7v16H4zM14 4h6v7h-6zM14 14h6v6h-6z", "grid": "M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z", "eye": "M3 12s3-6 9-6 9 6 9 6-3 6-9 6-9-6-9-6M4 4l16 16", "eyeon": "M3 12s3-6 9-6 9 6 9 6-3 6-9 6-9-6-9-6M9.500 12a2.500 2.500 0 1 0 5 0a2.500 2.500 0 1 0-5 0",
    "app": "M4 5h16v14H4zM4 9h16", "pin": "M9 3h6l-1 6 4 4H6l4-4zM12 13v8", "x": "M6 6l12 12M18 6L6 18", "vol": "M4 10v4h4l5 4V6L8 10zM17 9a4 4 0 0 1 0 6", "mic": "M12 3a3 3 0 0 0-3 3v5a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3M6 11a6 6 0 0 0 12 0M12 17v4",
    "play": "M8 5l11 7-11 7z", "moon": "M20 14A8 8 0 1 1 10 4a7 7 0 0 0 10 10", "sun": "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8M12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.500 1.500M17.500 17.500L19 19M5 19l1.500-1.500M17.500 6.500L19 5",
    "bell": "M6 16V11a6 6 0 0 1 12 0v5l1.500 2h-15zM10 21h4", "image": "M4 5h16v14H4zM4 16l5-5 4 4 3-3 4 4M15 9h.1", "lock": "M6 11h12v9H6zM8 11V8a4 4 0 0 1 8 0v3", "bolt": "M13 3L5 14h6l-1 7 8-11h-6z", "broom": "M14 4l-3 8M7 12h9l2 8H5zM9 20l1-4M13 20v-4",
    "again": "M20 12a8 8 0 1 1-2.500-5.800M20 3v5h-5", "undo": "M9 6L4 11l5 5M4 11h10a6 5 0 0 1 0 9h-3", "pc": "M4 5h16v11H4zM9 20h6M12 16v4", "short": "M4 7h7M4 12h4M4 17h7M14 12h6M17 9l3 3-3 3", "file": "M7 3h7l4 4v14H7zM14 3v4h4", "clock": "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18M12 7v5l3 2", "dir": "M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z",
    "save": "M5 4h11l3 3v13H5zM8 4v5h7V4M8 20v-6h8v6", "bin": "M5 7h14M9 7V4h6v3M7 7l1 13h8l1-13M10 11v5M14 11v5", "edit": "M4 20l1-4.5L16 4.5l3.5 3.5L8.5 19zM13.5 7l3.5 3.5", "globe": "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18", "code": "M8 8l-4 4 4 4M16 8l4 4-4 4M13 6l-2 12",
    "ask": "M4 5h16v11H9l-5 4zM9 10h6", "fork": "M6 4v5a4 4 0 0 0 4 4h4a4 4 0 0 1 4 4v3M6 9v11", "down": "M12 4v11M7 10l5 5 5-5M5 20h14", "press": "M12 3v6M9 6l3 3 3-3M12 21v-6M9 18l3-3 3 3M4 12h16", "phone": "M8 3h8a1 1 0 0 1 1 1v16a1 1 0 0 1-1 1H8a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1M11 18h2",
    "game": "M7 8h10a4 4 0 0 1 4 4l.500 4a2.300 2.300 0 0 1-4.300 1.300L16 15H8l-1.200 2.300A2.300 2.300 0 0 1 2.500 16l.500-4a4 4 0 0 1 4-4M8 10.500v2.500M6.750 11.750h2.500M15.500 11h.1M17.500 12.800h.1", "down1": "M6 9l6 6 6-6", "crop": "M4 8V5a1 1 0 0 1 1-1h3M16 4h3a1 1 0 0 1 1 1v3M20 16v3a1 1 0 0 1-1 1h-3M8 20H5a1 1 0 0 1-1-1v-3M8 12h8", "plus": "M12 5v14M5 12h14", "ok": "M5 12.500l4.500 4.500L19 7.500", "back": "M19 12H5M11 6l-6 6 6 6", "up": "M12 19V5M6 11l6-6 6 6", "stop": "M7 7h10v10H7z", "gear": "M4 8h10M18 8h2M4 16h2M10 16h10M16 6v4M8 14v4"}
PATHS.update({      # значки «Заметки»
    "todo": "M8.500 4h7a4.500 4.500 0 0 1 4.500 4.500v7a4.500 4.500 0 0 1-4.500 4.500h-7a4.500 4.500 0 0 1-4.500-4.500v-7a4.500 4.500 0 0 1 4.500-4.500zM8.200 12.300l2.700 2.700 5-5.600",
    "fold": "M4 5.500l3.500 3L4 11.500M12 8.500h8M12 13.500h8M12 18.500h5", "right1": "M9.500 6l6 6-6 6", "left1": "M14.500 6l-6 6 6 6",
    "date": "M8.500 5.500h7a4.500 4.500 0 0 1 4.500 4.500v5.500a4.500 4.500 0 0 1-4.500 4.500h-7a4.500 4.500 0 0 1-4.500-4.500v-5.500a4.500 4.500 0 0 1 4.500-4.500zM4.500 10.500h15M8.500 3.500v3.500M15.500 3.500v3.500"})
PATHS.update({      # значки аудиоредактора и ноутбук
    "laptop": "M5 5h14v10H5zM2.500 19h19",
    "scissors": "M6 4a2.500 2.500 0 1 0 0 5 2.500 2.500 0 0 0 0-5M6 15a2.500 2.500 0 1 0 0 5 2.500 2.500 0 0 0 0-5M8 8l12 9M8 16L20 7", "hush": "M4 12h3M10 12h.1M14 12h.1M17 12h3M9 7v10M15 7v10",
    "music": "M9 18V6l10-2v11M6.500 15.500a2.500 2.500 0 1 0 0 5 2.500 2.500 0 0 0 0-5M16.500 12.500a2.500 2.500 0 1 0 0 5 2.500 2.500 0 0 0 0-5", "even": "M5 14v-4M9 17V7M13 15V9M17 18V6",
    "wavy": "M4 12c2-6 4 6 6 0s4 6 6 0 2-3 4 0", "keepit": "M8 5H5v14h3M16 5h3v14h-3M9 12h6", "tail": "M4 7v10M8 9v6M12 10v4M16 11v2M20 12h.1", "duck": "M4 6h5c3 0 2 10 5 10h6"})
PATHS.update({      # значки Clicker
    "more": "M7 10l5 5 5-5", "find": "M11 5a6 6 0 1 0 0 12 6 6 0 0 0 0-12M15.500 15.500L20 20", "next": "M6 5l8 7-8 7zM18 5v14", "cloud": "M7 18a4 4 0 0 1-.5-8 6 6 0 0 1 11.500 1A3.500 3.500 0 0 1 17.500 18z", "caret": "M8 4c2.500 0 4 1 4 3v10c0 2-1.500 3-4 3M16 4c-2.500 0-4 1-4 3M16 20c-2.500 0-4-1-4-3",
    "day": "M4 6h16v14H4zM4 10h16M8 3v4M16 3v4", "wand": "M5 19L15 9M13 7l4 4M18 3v3M21 6h-3M19 13v2M8 4v2", "person": "M12 4a4 4 0 1 0 0 8 4 4 0 0 0 0-8M5 20c0-4 3-6 7-6s7 2 7 6", "box": "M4 8l8-4 8 4v8l-8 4-8-4zM4 8l8 4 8-4M12 12v8", "threads": "M4 5h6v5H4zM14 14h6v5h-6zM10 7.500h4a3 3 0 0 1 3 3V14",
    "aim": "M12 4v4M12 16v4M4 12h4M16 12h4M12 7a5 5 0 1 0 0 10 5 5 0 0 0 0-10M12 12h.1", "twice": "M9 5l11 5-4.500 1.800L13.700 16.500zM4 9l2 7 2.500 3.500",
    "menu": "M5 5h14v14H5zM8.500 9h7M8.500 12h7M8.500 15h4", "drag": "M4 4h6v6H4zM14 14h6v6h-6zM12 12l-2-2M7 14v3h3M17 10V7h-3", "wheel": "M12 3a5 5 0 0 0-5 5v8a5 5 0 0 0 10 0V8a5 5 0 0 0-5-5M12 7v4",
    "rec": "M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6", "look": "M3 12s3-6 9-6 9 6 9 6-3 6-9 6-9-6-9-6M12 9.500a2.500 2.500 0 1 0 0 5 2.500 2.500 0 0 0 0-5"})
_made = {}


def arc(path, x0, y0, rx, ry, big, sweep, x, y):
    """Дуга SVG → дуга Qt."""
    import math
    dx, dy = (x0 - x) / 2, (y0 - y) / 2
    if not dx and not dy:
        return
    k = max(1.0, math.sqrt(dx * dx / rx / rx + dy * dy / ry / ry))
    rx, ry = rx * k, ry * k
    q = max(0.0, (rx * rx * ry * ry - rx * rx * dy * dy - ry * ry * dx * dx) / (rx * rx * dy * dy + ry * ry * dx * dx))
    q = math.sqrt(q) * (-1 if big == sweep else 1)
    cx, cy = q * rx * dy / ry, -q * ry * dx / rx
    a = math.degrees(math.atan2((dy - cy) / ry, (dx - cx) / rx))
    b = math.degrees(math.atan2((-dy - cy) / ry, (-dx - cx) / rx)) - a
    b = b - 360 if not sweep and b > 0 else b + 360 if sweep and b < 0 else b
    cx, cy = cx + (x0 + x) / 2, cy + (y0 + y) / 2
    path.arcTo(QRectF(cx - rx, cy - ry, 2 * rx, 2 * ry), -a, -b)


def shape(name):
    if name not in _made:
        _made[name] = trace(PATHS.get(name, PATHS["bolt"]))
    return _made[name]


def trace(words):
    """Путь SVG → путь Qt."""
    path, x, y, sx, sy, word = QPainterPath(), 0.0, 0.0, 0.0, 0.0, ""
    bits = re.findall(r"[MmLlHhVvCcSsQqTtAaZz]|-?\d*\.?\d+", words)
    n, last, bend = 0, None, None
    take = lambda: float(bits[n])
    while n < len(bits):
        if bits[n].isalpha():
            word = bits[n]
            n += 1
        own, k = word.lower(), word.islower()
        ox, oy = (x, y) if k else (0.0, 0.0)
        if own == "z":
            path.closeSubpath()
            x, y, word = sx, sy, ""                       # числа после z без буквы — ошибка, а не вечный круг
            continue
        size = {"m": 2, "l": 2, "h": 1, "v": 1, "c": 6, "s": 4, "q": 4, "t": 2, "a": 7}[own]
        v = [float(b) for b in bits[n:n + size]]
        n += size
        if own == "m":
            x, y = ox + v[0], oy + v[1]
            sx, sy = x, y
            path.moveTo(x, y)
            word = "l" if k else "L"
        elif own == "a":
            to = ox + v[5], oy + v[6]
            arc(path, x, y, v[0], v[1], bool(v[3]), bool(v[4]), *to)
            x, y = to
        elif own == "c":
            last = ox + v[2], oy + v[3]
            to = ox + v[4], oy + v[5]
            path.cubicTo(ox + v[0], oy + v[1], *last, *to)
            x, y = to
        elif own == "s":
            first = (2 * x - last[0], 2 * y - last[1]) if last else (x, y)
            last = ox + v[0], oy + v[1]
            to = ox + v[2], oy + v[3]
            path.cubicTo(*first, *last, *to)
            x, y = to
        elif own in "qt":
            to = ox + v[-2], oy + v[-1]
            bend = (ox + v[0], oy + v[1]) if own == "q" else (2 * x - bend[0], 2 * y - bend[1]) if bend else (x, y)
            path.quadTo(*bend, *to)
            x, y = to
        else:
            x = ox + v[0] if own in "lh" else x
            y = oy + v[-1] if own in "lv" else y
            path.lineTo(x, y)
        if own not in "cs":
            last = None
        if own not in "qt":
            bend = None
    return path


def sign(p, name, box, colour, width=1.9):
    """Линейный значок, вписанный в box."""
    k = min(box.width(), box.height()) / 24
    move = QTransform().translate(box.center().x() - 12 * k, box.center().y() - 12 * k).scale(k, k)
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(colour), max(1.4, width * k), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPath(move.map(shape(name)))
    p.restore()


def around(rect, by):
    return rect.adjusted(-by, -by, by, by)


def dot(p, x, y, r, colour):
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(colour))
    p.drawEllipse(QPointF(x, y), r, r)
