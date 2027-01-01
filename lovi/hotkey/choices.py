"""Значки вариантов в выпадающих списках HotKey.

Значение: имя из art, «=знак» (короткая надпись) или ("spot", x, y, w, h) — место окна на экране."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen

from ..studio import text
from . import art

art.PATHS.update({
    "power": "M12 3v9M7.500 6.500a8 8 0 1 0 9 0",
    "restart": "M19 12a7 7 0 1 1-2.500-5.400M17 3v4h-4",
    "link": "M10 14l4-4M9 11l-3 3a3 3 0 0 0 4 4l3-3M15 13l3-3a3 3 0 0 0-4-4l-3 3",
    "mail": "M4 6h16v12H4zM4 7l8 6 8-6",
    "hash": "M9 4L7 20M17 4l-2 16M4 9h16M4 15h16",
    "sum": "M17 5H7l6 7-6 7h10",
    "alignl": "M4 6h16M4 10h10M4 14h16M4 18h10",
    "alignc": "M4 6h16M7 10h10M4 14h16M7 18h10",
    "alignr": "M4 6h16M10 10h10M4 14h16M10 18h10",
    "bullets": "M9 6h11M9 12h11M9 18h11M4 6h.1M4 12h.1M4 18h.1",
    "briefcase": "M4 8h16v11H4zM9 8V5h6v3M4 13h16",
    "heart": "M12 19l-7-7a4 4 0 0 1 7-5 4 4 0 0 1 7 5z",
    "reply": "M9 7l-5 5 5 5M4 12h9a7 7 0 0 1 7 7",
})

COMMON = {"switch": "swap", "on": "ok", "off": "x"}

ICONS = {
    ("look", "how"): {"bold": "=B", "italic": "=I", "under": "=U", "strike": "strike", "super": "=x²", "sub": "=x₂", "mono": "code",
                      "spoiler": "eye", "quote": "quote", "mark": "edit", "bigger": "=A+", "smaller": "=a−", "left": "alignl",
                      "middle": "alignc", "right": "alignr", "list": "bullets", "clear": "x"},
    ("change", "how"): {"layout": "key", "case": "=Aa", "upper": "=AB", "lower": "=ab", "sentence": "=Ab.", "title": "=Ab",
                        "typography": "=«»", "translit": "=Lat", "oneline": "fold", "lookalikes": "find", "noemoji": "x",
                        "notags": "code", "spaces": "broom", "sort": "=А–Я", "unique": "copy", "number": "=1.", "bullets": "bullets",
                        "unlist": "text", "inline": "=→", "column": "=↓", "flip": "swap", "money": "=₸", "spaced": "=1 000"},
    ("invent", "what"): {"fish": "text", "password": "lock", "date": "date", "stamp": "clock"},
    ("dig", "what"): {"phones": "phone", "mails": "mail", "links": "link", "tags": "hash", "numbers": "=123", "total": "sum"},
    ("ai", "how"): {"fix": "ok", "brief": "scissors", "expand": "plus", "formal": "briefcase", "warm": "heart", "reply": "reply",
                    "headline": "bold", "tags": "hash", "to:ru": "=RU", "to:kk": "=KZ", "to:en": "=EN"},
    ("place", "spot"): {"left": ("spot", 0, 0, .5, 1), "right": ("spot", .5, 0, .5, 1), "wide": ("spot", 0, 0, .66, 1),
                        "third1": ("spot", 0, 0, .34, 1), "third2": ("spot", .33, 0, .34, 1), "third3": ("spot", .66, 0, .34, 1),
                        "q1": ("spot", 0, 0, .5, .5), "q2": ("spot", .5, 0, .5, .5), "q3": ("spot", 0, .5, .5, .5),
                        "q4": ("spot", .5, .5, .5, .5), "center": ("spot", .2, .2, .6, .6), "full": ("spot", 0, 0, 1, 1)},
    ("mute", "what"): {"mic": "mic", "sound": "vol"},
    ("mute", "mode"): {"switch": "swap", "on": "x", "off": "ok"},          # «on» здесь значит «выключить звук»
    ("media", "what"): {"play": "play", "next": "next", "prev": "back"},
    ("theme", "kind"): {"switch": "swap", "dark": "moon", "light": "sun"},
    ("projector", "mode"): {"extend": "wins", "clone": "copy", "internal": "laptop", "external": "pc"},
    ("sleep", "act"): {"sleep": "moon", "off": "power", "restart": "restart"},
    ("plan", "plan"): {"save": "down", "normal": "even", "max": "bolt"},
    ("carry", "how"): {"copy": "copy", "move": "dir"},
    ("command", "shell"): {"powershell": "=PS", "cmd": "=C:\\"},
    ("command", "how"): {"wait": "clock", "leave": "next"},
    ("waitapp", "what"): {"open": "app", "close": "x"},
    ("if", "what"): {"link": "link", "text": "text", "file": "file", "app": "app", "word": "find", "work": "clock"},
    ("download", "what"): {"video": "play", "audio": "music", "photos": "image"},
    ("minus", "keep"): {"minus": "music", "voice": "mic", "both": "copy"},
    ("convert", "format"): {"JPG": "image", "PNG": "image", "WEBP": "image", "PDF": "file", "MP4": "play", "GIF": "play",
                            "MP3": "music", "WAV": "music"},
}


def of(step, field, options):
    """{вариант: значок} для списка поля."""
    table = ICONS.get((step, field), {})
    return {key: table.get(key, COMMON.get(key)) for key, _ in options if key in table or key in COMMON}


def painter(icon):
    """Значок → рисунок для строки меню (p, box, цвет)."""
    def draw(p, box, colour):
        if isinstance(icon, tuple):
            _, x, y, w, h = icon
            screen = QRectF(box.left(), box.top() + 2.5, box.width(), box.height() - 5)
            p.save()
            p.setRenderHint(QPainter.Antialiasing)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(colour), 1.4))
            p.drawRoundedRect(screen, 3, 3)
            inside = screen.adjusted(2, 2, -2, -2)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(colour))
            p.drawRoundedRect(QRectF(inside.left() + inside.width() * x, inside.top() + inside.height() * y,
                                     inside.width() * w, inside.height() * h), 1.5, 1.5)
            p.restore()
        elif icon.startswith("="):
            word = icon[1:]
            text(p, box.adjusted(-7, 0, 7, 0), word, 13 if len(word) < 3 else 11 if len(word) < 4 else 9.5, colour, 800)
        else:
            art.sign(p, icon, box, colour)
    return draw
