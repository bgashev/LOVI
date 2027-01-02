"""Надписи: текст рисуется в прозрачный PNG по размеру самих букв.

Дальше это обычная картинка поверх видео, поэтому предпросмотр и экспорт совпадают точно."""
import hashlib
import json
import os

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QFont, QFontDatabase, QFontMetricsF, QImage, QLinearGradient,
                           QPainter, QPainterPath, QPen, QPolygonF, QTextLayout, QTextOption, QTransform)

from ..typeface import DISPLAY, TEXT

LIMIT = 600
BASE = {"font": DISPLAY, "px": .08, "align": "center", "color": "#FFFFFF", "bold": True,
        "italic": False, "upper": False, "spacing": 0.0, "leading": 1.06, "outline": 0.0,
        "outline_color": "#000000", "shadow": .5, "glow": False, "plate": False,
        "plate_color": "#FF5C39", "plate_alpha": 1.0, "round": .5,
        # из чего собираются остальные виды надписей
        "decor": "",            # marker, underline, frame, bar, bubble, tape, quote
        "second": "",           # второй цвет букв: переход сверху вниз
        "extrude": 0.0,         # объём: слои позади букв
        "rgb": False, "hollow": False, "tilt": 0.0,
        "first": 1.0, "rest": 1.0,  # размер первой строки и остальных
        "rest_color": ""}       # своя плашка под остальными строками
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
    ("lower", "Визитка", {"px": .052, "plate": True, "align": "left", "round": .25, "shadow": 0.0,
                                  "rest": .68, "rest_color": "#FFFFFF"}, .28),
    ("quote", "Цитата", {"px": .06, "font": TEXT, "italic": True, "decor": "quote", "shadow": .5}, 0.0),
    ("marker", "Маркер", {"px": .072, "color": "#111111", "decor": "marker", "plate_color": "#FFD43B", "shadow": 0.0}, 0.0),
    ("underline", "Подчёрк", {"px": .074, "decor": "underline", "shadow": .45}, 0.0),
    ("frame", "Рамка", {"px": .055, "upper": True, "spacing": 12.0, "decor": "frame", "shadow": .35}, 0.0),
    ("bar", "Полоса сбоку", {"px": .056, "align": "left", "decor": "bar", "shadow": .5, "rest": .7}, .22),
    ("bubble", "Реплика", {"px": .048, "font": TEXT, "color": "#16130F", "decor": "bubble", "plate_color": "#FFFFFF", "shadow": 0.0}, -.22),
    ("tape", "Скотч", {"px": .055, "color": "#2A2418", "decor": "tape", "plate_color": "#F3E3B5", "shadow": 0.0, "tilt": -4.0}, -.2),
    ("price", "Ценник", {"px": .05, "first": 2.4, "plate": True, "plate_color": "#E5362F", "round": .35, "shadow": 0.0, "leading": 1.0}, 0.0),
    ("date", "Дата и место", {"px": .072, "first": .5, "upper": True, "spacing": 8.0, "shadow": .55}, 0.0),
    ("gradient", "Градиент", {"px": .11, "color": "#FF8A5B", "second": "#C45CFF", "upper": True, "shadow": .35}, 0.0),
    ("volume", "Объём", {"px": .105, "color": "#FFD43B", "upper": True, "extrude": 1.0, "outline_color": "#8A2D00", "shadow": .4}, 0.0),
    ("chroma", "Сдвиг цветов", {"px": .095, "upper": True, "rgb": True, "shadow": 0.0}, 0.0),
    ("terminal", "Машинка", {"px": .046, "align": "left", "color": "#7CFFB2", "plate": True, "plate_color": "#0B0F0D",
                             "plate_alpha": .92, "round": .15, "shadow": 0.0, "font": TEXT, "spacing": 4.0}, .2),
    ("sticker", "Наклейка", {"px": .09, "color": "#FF5C39", "outline": 1.0, "outline_color": "#FFFFFF", "shadow": .9, "tilt": -6.0}, 0.0),
    ("hollow", "Пустые буквы", {"px": .17, "upper": True, "hollow": True, "shadow": 0.0}, 0.0),
)
# с чем новая надпись ложится на ленту: пример слов, появление, уход
STARTS = {
    "lower": ("Влад Бгашев\nдизайнер", "left", "left"), "quote": ("Простое сложнее всего", "soft", "fade"),
    "marker": ("Главная мысль", "wipe", "fade"), "underline": ("Важно", "wipe", "fade"), "frame": ("Новая коллекция", "doors", "doors"),
    "bar": ("Шаг первый\nподготовка", "skew", "fade"), "bubble": ("А вот и я!", "pop", "pop"), "tape": ("Заметка", "stamp", "fade"),
    "price": ("4 990 ₸\nтолько сегодня", "stamp", "fade"), "date": ("12 января\nПавлодар", "soft", "soft"),
    "gradient": ("Вау", "grow", "fade"), "volume": ("Скидки", "bounce", "shrink"), "chroma": ("Глитч", "glitch", "glitch"),
    "terminal": ("> запуск проекта", "typing", "fade"), "sticker": ("Огонь", "pop", "pop"), "hollow": ("2027", "grow", "fade"),
}


def starts(preset):
    return STARTS.get(preset, ("Твой текст", "pop", "fade"))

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
    rows = []                                   # (слова, шрифт, его мерки, номер абзаца)
    for n, part in enumerate(text.split("\n")):
        own = QFont(face)
        share = s["first"] if n == 0 else s["rest"]
        if share != 1.0:
            own.setPixelSize(max(10, round(px * max(.3, min(3.5, share)))))
        metrics = QFontMetricsF(own)
        rows += [(row, own, metrics, n) for row in lines(part, own, wide * .86)]
    broad = [m.horizontalAdvance(row) for row, _, m, _ in rows]
    block = max(broad) or px
    steps = [m.height() * s["leading"] * (1.22 if s["plate"] else 1.0) for _, _, m, _ in rows]
    highs = list(steps)
    highs[-1] = max(steps[-1], rows[-1][2].height() * 1.2)
    total = int(sum(steps[:-1]) + highs[-1])
    decor = s["decor"]
    pad = round(px * (.75 if s["glow"] else .55))
    around = {"frame": px * .6, "bubble": px * .7, "tape": px * .8, "bar": px * .5}.get(decor, 0.0)
    above = px * .9 if decor == "quote" else px * .6 if decor == "bubble" else 0.0
    edge_x = pad + round(around)
    image = QImage(int(block) + edge_x * 2, min(high, total + edge_x * 2 + round(above)),
                   QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing)
    ink, edge, paint = QColor(s["color"]), QColor(s["outline_color"]), QColor(s["plate_color"])
    first_top = edge_x + (px * .9 if decor == "quote" else 0.0)
    body = QRectF(edge_x, first_top, block, total)
    p.setPen(Qt.NoPen)
    if decor == "bubble":
        bubble = body.adjusted(-px * .55, -px * .3, px * .55, px * .3)
        shape = QPainterPath()
        shape.addRoundedRect(bubble, px * .6, px * .6)
        tail = QPainterPath()
        tail.addPolygon(QPolygonF([QPointF(bubble.left() + px * .7, bubble.bottom() - 2), QPointF(bubble.left() + px * .35, bubble.bottom() + px * .6),
                                   QPointF(bubble.left() + px * 1.5, bubble.bottom() - 2)]))
        p.fillPath(shape.united(tail), paint)
    elif decor == "tape":
        strip = body.adjusted(-px * .6, -px * .1, px * .6, px * .1)
        teeth = [QPointF(strip.left(), strip.top())]
        teeth += [QPointF(strip.right(), strip.top())]
        teeth += [QPointF(strip.right() - (px * .18 if k % 2 else 0), strip.top() + strip.height() * k / 6) for k in range(1, 6)]
        teeth += [QPointF(strip.right(), strip.bottom()), QPointF(strip.left(), strip.bottom())]
        teeth += [QPointF(strip.left() + (px * .18 if k % 2 else 0), strip.bottom() - strip.height() * k / 6) for k in range(1, 6)]
        shape = QPainterPath()
        shape.addPolygon(QPolygonF(teeth))
        paint.setAlphaF(.94)
        p.fillPath(shape, paint)
    elif decor == "frame":
        p.setPen(QPen(ink, max(2.0, px * .06)))
        p.setBrush(Qt.NoBrush)
        p.drawRect(body.adjusted(-px * .5, -px * .25, px * .5, px * .25))
    elif decor == "bar":
        p.setBrush(paint)
        p.drawRoundedRect(QRectF(edge_x - px * .5, first_top + px * .12, px * .16, total - px * .24), px * .08, px * .08)
    elif decor == "quote":
        for k in (0, 1):                    # две запятые-капли: знак одинаковый на любой системе
            at = QPointF(image.width() / 2 + (k - .5) * px * .75, edge_x + px * .22)
            drop = QPainterPath()
            drop.addEllipse(at, px * .22, px * .22)
            tail = QPainterPath(QPointF(at.x() - px * .22, at.y()))
            tail.quadTo(at.x() - px * .18, at.y() - px * .42, at.x() + px * .18, at.y() - px * .52)
            tail.quadTo(at.x() + px * .02, at.y() - px * .3, at.x() + px * .14, at.y() - px * .16)
            p.fillPath(drop.united(tail), paint)
    pen = lambda colour, thick: QPen(colour, thick, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    shapes, top = [], first_top
    for i, (row, own, metrics, n) in enumerate(rows):
        room = block - broad[i]
        left = edge_x + {"left": 0.0, "right": room}.get(s["align"], room / 2)
        row_high = highs[i]
        base = top + (row_high - metrics.height()) / 2 + metrics.ascent()
        shape = QPainterPath()
        shape.setFillRule(Qt.WindingFill)                   # контуры букв налезают друг на друга: без дырок
        shape.addText(left, base, own, row)
        second = n > 0 and bool(s["rest_color"])
        shapes.append((shape, second))
        p.setPen(Qt.NoPen)
        if s["plate"] and row:
            gap = px * .4
            back = QColor(s["rest_color"] if second else s["plate_color"])
            back.setAlphaF(max(0.0, min(1.0, s["plate_alpha"])))
            p.setBrush(back)
            box = QRectF(left - gap, top + row_high * .04, broad[i] + gap * 2, row_high * .92)
            p.drawRoundedRect(box, box.height() / 2 * s["round"], box.height() / 2 * s["round"])
        if decor == "marker" and row:            # мазок маркера: чуть неровная полоса по нижней части букв
            p.setBrush(paint)
            lift = px * .06
            p.drawPolygon(QPolygonF([QPointF(left - px * .25, base - px * .5 + lift), QPointF(left + broad[i] + px * .3, base - px * .58),
                                     QPointF(left + broad[i] + px * .22, base + px * .14), QPointF(left - px * .18, base + px * .22)]))
        if decor == "underline" and row:
            p.strokePath(_wave(left, base + px * .2, broad[i], px), pen(paint, px * .11))
        top += steps[i]
    if s["glow"]:
        for blur, alpha in ((.62, 16), (.4, 30), (.24, 60), (.12, 120)):
            halo = QColor(edge)
            halo.setAlpha(alpha)
            for shape, _ in shapes:
                p.strokePath(shape, pen(halo, px * blur))
    if s["shadow"] > 0:  # мягкая тень: несколько полупрозрачных слоёв
        for blur, alpha in ((.24, 22), (.15, 40), (.07, 66)):
            dark = QColor(0, 0, 0, int(alpha * min(1.5, s["shadow"] * 1.6)))
            for shape, _ in shapes:
                moved = shape.translated(0, px * .07 * (.4 + s["shadow"]))
                p.strokePath(moved, pen(dark, px * blur * (.4 + s["shadow"])))
                p.fillPath(moved, dark)
    if s["extrude"] > 0:
        depth = max(1, round(px * .11 * min(2.0, s["extrude"])))
        for step in range(depth, 0, -1):
            for shape, _ in shapes:
                p.fillPath(shape.translated(step, step), edge)
    if s["rgb"]:
        for dx, colour in ((-px * .06, "#00E5FF"), (px * .06, "#FF2D95")):
            for shape, _ in shapes:
                p.fillPath(shape.translated(dx, 0), QColor(colour))
    if s["outline"] > 0:
        for shape, _ in shapes:
            p.strokePath(shape, pen(edge, px * .28 * min(1.0, s["outline"])))
    # на плашке того же цвета буквы не должны пропасть
    if s["plate"] and s["plate_alpha"] > .6 and abs(ink.lightness() - QColor(s["plate_color"]).lightness()) < 40:
        ink = QColor("#111111" if QColor(s["plate_color"]).lightness() > 150 else "#FFFFFF")
    for shape, second in shapes:
        if s["hollow"]:
            p.strokePath(shape, pen(ink, max(2.0, px * .025)))
        elif second:                             # вторая плашка светлая или тёмная: буквы под неё
            p.fillPath(shape, QColor("#111111" if QColor(s["rest_color"]).lightness() > 150 else "#FFFFFF"))
        elif s["second"]:
            box = shape.boundingRect()
            fade = QLinearGradient(box.topLeft(), box.bottomLeft())
            fade.setColorAt(0, ink)
            fade.setColorAt(1, QColor(s["second"]))
            p.fillPath(shape, fade)
        else:
            p.fillPath(shape, ink)
    p.end()
    if s["tilt"]:
        image = image.transformed(QTransform().rotate(max(-30.0, min(30.0, s["tilt"]))), Qt.SmoothTransformation)
        if image.height() > high:
            image = image.copy(0, (image.height() - high) // 2, image.width(), high)
    return image


def _wave(left, y, wide, px):
    """Черта от руки: слегка выгнута."""
    line = QPainterPath(QPointF(left, y + px * .04))
    line.quadTo(left + wide * .5, y - px * .1, left + wide, y)
    return line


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
