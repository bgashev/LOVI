"""Надписи: текст рисуется в прозрачный PNG по размеру самих букв.

Дальше это обычная картинка поверх видео, поэтому предпросмотр и экспорт совпадают точно."""
import hashlib
import json
import os

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import (QColor, QFont, QFontDatabase, QFontMetricsF, QImage, QPainter,
                           QPainterPath, QPen, QTextLayout, QTextOption)

from ..typeface import DISPLAY, TEXT

LIMIT = 600
BASE = {"font": DISPLAY, "px": .08, "align": "center", "color": "#FFFFFF", "bold": True,
        "italic": False, "upper": False, "spacing": 0.0, "leading": 1.06, "outline": 0.0,
        "outline_color": "#000000", "shadow": .5, "glow": False, "plate": False,
        "plate_color": "#FF5C39", "plate_alpha": 1.0, "round": .5}
# ключ, название, отличия от BASE, где стоит по высоте
PRESETS = (
    ("title", "Заголовок", {"px": .092}, 0.0),
    ("plate", "Плашка", {"px": .058, "plate": True, "shadow": 0.0}, .2),
    ("caption", "Субтитр", {"px": .048, "outline": .6, "shadow": 0.0, "font": TEXT}, .26),
    ("accent", "Акцент", {"px": .085, "color": "#FFD43B", "upper": True, "outline": .35,
                          "shadow": .7}, 0.0),
    ("neon", "Неон", {"px": .08, "color": "#E8FFF8", "glow": True, "shadow": 0.0,
                      "outline_color": "#18E0A8"}, 0.0),
    ("news", "Новости", {"px": .046, "plate": True, "plate_color": "#FFFFFF", "color": "#111111",
                         "align": "left", "round": 0.0, "shadow": 0.0, "upper": True}, .28),
    ("outline", "Контур", {"px": .1, "color": "#111111", "outline": .8,
                           "outline_color": "#FFFFFF", "shadow": 0.0, "upper": True}, 0.0),
    ("quiet", "Минимал", {"px": .044, "font": TEXT, "bold": False, "spacing": 18.0,
                          "upper": True, "shadow": .35}, -.3),
)
COLOURS = ("#FFFFFF", "#111111", "#FF5C39", "#FFD43B", "#3FD0A8", "#4DA3FF", "#FF6FB5")
FAVOURITE = (DISPLAY, TEXT, "Arial", "Arial Black", "Impact", "Segoe UI", "Helvetica Neue",
             "Georgia", "Times New Roman", "Verdana", "Trebuchet MS", "Courier New",
             "Comic Sans MS", "Montserrat", "Roboto")


def look(preset="title"):
    found = next((p for p in PRESETS if p[0] == preset), PRESETS[0])
    return {**BASE, **found[2], "preset": found[0]}


def families():
    """Шрифты для списка: сперва ходовые, потом все остальные."""
    have = QFontDatabase.families()
    first = [f for f in FAVOURITE if f in have]
    return first, [f for f in have if f not in first and not f.startswith((".", "@"))]


def clean(style):
    """Чужой или старый словарь оформления → полный и безопасный."""
    result = dict(BASE)
    for key, value in (style or {}).items():
        if key == "preset":
            result[key] = str(value)
        elif key in BASE:
            kind = type(BASE[key])
            if kind is float and isinstance(value, (int, float)):
                result[key] = float(value)
            elif isinstance(value, kind):
                result[key] = value
    result["px"] = max(.02, min(.3, result["px"]))
    result["leading"] = max(.7, min(2.5, result["leading"]))
    result["spacing"] = max(-10.0, min(80.0, result["spacing"]))
    return result


def lines(text, face, wide):
    """Текст по строкам не шире wide."""
    result = []
    for part in text.split("\n"):
        layout = QTextLayout(part, face)
        option = QTextOption()
        option.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        layout.setTextOption(option)
        layout.beginLayout()
        found = []
        while True:
            line = layout.createLine()
            if not line.isValid():
                break
            line.setLineWidth(wide)
            found.append(part[line.textStart():line.textStart() + line.textLength()].strip())
        layout.endLayout()
        result += found or [""]
    return result


def picture(text, style, size):
    """size: (ширина, высота) кадра. Возвращает QImage ровно по надписи."""
    wide, high = size
    s = clean(style)
    text = text.strip()[:LIMIT] or "Текст"
    if s["upper"]:
        text = text.upper()
    face = QFont(s["font"])
    face.setPixelSize(max(10, round(min(wide, high) * s["px"])))
    heavy = QFont.Black if s["font"] == DISPLAY else QFont.Bold
    face.setWeight(heavy if s["bold"] else QFont.Normal)
    face.setItalic(s["italic"])
    face.setLetterSpacing(QFont.PercentageSpacing, 100 + s["spacing"])
    px = face.pixelSize()
    metrics = QFontMetricsF(face)
    rows = lines(text, face, wide * .86)
    broad = [metrics.horizontalAdvance(r) for r in rows]
    block = max(broad) or px
    step = metrics.height() * s["leading"] * (1.22 if s["plate"] else 1.0)
    pad = round(px * (.75 if s["glow"] else .55))
    total = int(step * (len(rows) - 1) + max(step, metrics.height() * 1.2))
    image = QImage(int(block) + pad * 2, min(high, total + pad * 2),
                   QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing)
    ink, edge = QColor(s["color"]), QColor(s["outline_color"])
    row_high = max(step, metrics.height() * 1.2) if len(rows) == 1 else step
    shapes = []
    for i, row in enumerate(rows):
        room = block - broad[i]
        left = pad + {"left": 0.0, "right": room}.get(s["align"], room / 2)
        top = pad + i * step
        shape = QPainterPath()
        shape.addText(left, top + (row_high - metrics.height()) / 2 + metrics.ascent(), face, row)
        shapes.append(shape)
        if s["plate"] and row:
            gap = px * .4
            back = QColor(s["plate_color"])
            back.setAlphaF(max(0.0, min(1.0, s["plate_alpha"])))
            p.setPen(Qt.NoPen)
            p.setBrush(back)
            box = QRectF(left - gap, top + row_high * .04, broad[i] + gap * 2, row_high * .92)
            p.drawRoundedRect(box, box.height() / 2 * s["round"], box.height() / 2 * s["round"])
    pen = lambda colour, thick: QPen(colour, thick, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    if s["glow"]:
        for blur, alpha in ((.62, 16), (.4, 30), (.24, 60), (.12, 120)):
            halo = QColor(edge)
            halo.setAlpha(alpha)
            for shape in shapes:
                p.strokePath(shape, pen(halo, px * blur))
    if s["shadow"] > 0:  # мягкая тень: несколько полупрозрачных слоёв
        for blur, alpha in ((.24, 22), (.15, 40), (.07, 66)):
            dark = QColor(0, 0, 0, int(alpha * min(1.5, s["shadow"] * 1.6)))
            for shape in shapes:
                moved = shape.translated(0, px * .07 * (.4 + s["shadow"]))
                p.strokePath(moved, pen(dark, px * blur * (.4 + s["shadow"])))
                p.fillPath(moved, dark)
    if s["outline"] > 0:
        for shape in shapes:
            p.strokePath(shape, pen(edge, px * .28 * min(1.0, s["outline"])))
    # на плашке того же цвета буквы не должны пропасть
    if s["plate"] and s["plate_alpha"] > .6 and \
            abs(ink.lightness() - QColor(s["plate_color"]).lightness()) < 40:
        ink = QColor("#111111" if QColor(s["plate_color"]).lightness() > 150 else "#FFFFFF")
    for shape in shapes:
        p.fillPath(shape, ink)
    p.end()
    return image


def render(text, style, size, folder):
    """Сохранить надпись и вернуть словарь материала для Project.add."""
    style = clean(style)
    key = hashlib.sha1(json.dumps([text, style, list(size)], sort_keys=True,
                                  ensure_ascii=False).encode()).hexdigest()[:16]
    path = os.path.join(folder, f"title-{key}.png")
    image = picture(text, style, size)
    os.makedirs(folder, exist_ok=True)
    if not os.path.exists(path) and not image.save(path):
        raise OSError("не получилось сохранить надпись")
    return {"path": path, "kind": "text", "length": 0.0, "width": image.width(),
            "height": image.height(), "sound": False}
