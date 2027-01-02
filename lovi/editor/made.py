"""Сделанные в Cut картинки: градиенты-подложки и фигуры.

Рисуются в PNG, а дальше это обычная картинка поверх видео: двигается, тянется по времени,
анимируется и попадает в готовый ролик так же, как в окне. Всё описание лежит в clip.look."""
import hashlib
import json
import math
import os

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF, QTransform

GRAD = {"made": "grad", "side": "bottom", "color": "#000000", "second": "", "alpha": 80, "size": 45, "solid": 0,
        "curve": 60, "angle": 45, "texture": "none", "grain": 30, "cell": 30}
SHAPE = {"made": "shape", "form": "rect", "wide": 40, "high": 14, "color": "#FF5C39", "second": "", "angle": 0, "alpha": 100,
         "round": 20, "line": 0, "line_color": "#FFFFFF", "shadow": 30, "tilt": 0, "texture": "none", "grain": 30, "cell": 30}
SIDES = (("bottom", "Снизу"), ("top", "Сверху"), ("both", "Сверху и снизу"), ("left", "Слева"), ("right", "Справа"),
         ("edges", "По краям кадра"), ("centre", "Пятно в центре"), ("angle", "Под углом"), ("full", "Весь кадр"))
TEXTURES = (("none", "Гладко"), ("grain", "Зерно"), ("lines", "Полосы"), ("diagonal", "Косые полосы"), ("dots", "Точки"), ("grid", "Сетка"))
FORMS = (("rect", "Прямоугольник"), ("pill", "Капсула"), ("circle", "Круг"), ("line", "Черта"), ("slant", "Скос"), ("ribbon", "Лента"),
         ("bubble", "Реплика"), ("arrow", "Стрелка"), ("triangle", "Треугольник"), ("diamond", "Ромб"), ("hexagon", "Шестиугольник"),
         ("star", "Звезда"), ("burst", "Вспышка"), ("ring", "Кольцо"), ("frame", "Рамка"), ("corners", "Уголки"))
# название, отличия от GRAD
GRADS = (("Под субтитры", {}),
         ("Под заголовок", {"side": "top", "size": 40, "alpha": 70}),
         ("Кинополосы", {"side": "both", "size": 14, "solid": 85, "alpha": 100, "curve": 30}),
         ("Виньетка", {"side": "edges", "size": 60, "alpha": 65}),
         ("Сбоку под текст", {"side": "left", "size": 60, "alpha": 85}),
         ("Затемнить всё", {"side": "full", "alpha": 40}),
         ("Свет цветом", {"side": "angle", "color": "#FF5C39", "second": "#6A4BFF", "alpha": 55, "size": 100}),
         ("Пятно под центр", {"side": "centre", "size": 70, "alpha": 70}))
# название, отличия от SHAPE, где стоит (x, y в долях кадра)
SHAPES = (("Плашка имени", {"form": "rect", "wide": 34, "high": 13, "color": "#FFFFFF", "round": 14}, (-.26, .28)),
          ("Капсула", {"form": "pill", "wide": 30, "high": 9}, (0, .28)),
          ("Лента", {"form": "ribbon", "wide": 52, "high": 11, "round": 0}, (0, .25)),
          ("Скос", {"form": "slant", "wide": 44, "high": 13, "color": "#16130F", "round": 0}, (-.2, .28)),
          ("Стеклянная", {"form": "rect", "wide": 60, "high": 26, "color": "#FFFFFF", "alpha": 22, "line": 12, "round": 30, "shadow": 0}, (0, 0)),
          ("Черта", {"form": "line", "wide": 18, "high": 2, "color": "#FFD43B", "shadow": 0}, (0, .18)),
          ("Стрелка", {"form": "arrow", "wide": 16, "high": 12, "color": "#FFD43B"}, (0, 0)),
          ("Реплика", {"form": "bubble", "wide": 32, "high": 20, "color": "#FFFFFF", "round": 50}, (0, -.2)),
          ("Круг", {"form": "circle", "wide": 18, "high": 32}, (0, 0)),
          ("Кольцо", {"form": "ring", "wide": 20, "high": 36, "color": "#FFD43B", "line": 30, "shadow": 0}, (0, 0)),
          ("Рамка", {"form": "frame", "wide": 88, "high": 84, "color": "#FFFFFF", "line": 10, "round": 8, "shadow": 0}, (0, 0)),
          ("Уголки", {"form": "corners", "wide": 60, "high": 60, "color": "#FFFFFF", "line": 16, "shadow": 0}, (0, 0)),
          ("Вспышка", {"form": "burst", "wide": 22, "high": 39, "color": "#FFD43B"}, (0, 0)),
          ("Звезда", {"form": "star", "wide": 16, "high": 28, "color": "#FFD43B", "round": 0}, (0, 0)),
          ("Треугольник", {"form": "triangle", "wide": 16, "high": 24}, (0, 0)),
          ("Ромб", {"form": "diamond", "wide": 16, "high": 28}, (0, 0)),
          ("Шестиугольник", {"form": "hexagon", "wide": 20, "high": 30}, (0, 0)))
RANGES = {"alpha": (0, 100), "size": (3, 100), "solid": (0, 95), "curve": (0, 100), "angle": (0, 359), "grain": (0, 100), "cell": (5, 100),
          "wide": (1, 100), "high": (1, 100), "round": (0, 100), "line": (0, 100), "shadow": (0, 100), "tilt": (-180, 180)}


def clean(spec):
    """Чужой или старый словарь → полный и безопасный."""
    base = SHAPE if (spec or {}).get("made") == "shape" else GRAD
    result = dict(base)
    for key, value in (spec or {}).items():
        if key in base and key != "made" and isinstance(value, (int, float) if isinstance(base[key], int) else str):
            result[key] = value
    for key, (low, high) in RANGES.items():
        if key in result:
            result[key] = max(low, min(high, int(result[key])))
    for key, rows in (("side", SIDES), ("form", FORMS), ("texture", TEXTURES)):
        if key in result and result[key] not in [r[0] for r in rows]:
            result[key] = base[key]
    return result


def _rgb(value):
    c = QColor(value)
    return np.array([c.red(), c.green(), c.blue()], np.float32)


def _ramp(k, spec):
    """0 у дальнего края подложки, 1 у ближнего: сплошная часть и мягкость перехода."""
    solid = spec["solid"] / 100
    k = np.clip(k / max(1e-3, 1 - solid), 0, 1)
    soft = k * k * (3 - 2 * k)                                  # без видимой границы на обоих концах
    share = spec["curve"] / 100
    return k * (1 - share) + soft * share


def _texture(spec, wide, high, unit):
    """Множитель прозрачности (1 — без изменений) и добавка к яркости."""
    kind, strength = spec["texture"], spec["grain"] / 100
    if kind == "none" or not strength:
        return 1.0, 0.0
    cell = max(2.0, unit * spec["cell"] / 2000)
    y, x = np.mgrid[0:high, 0:wide].astype(np.float32)
    if kind == "grain":
        size = max(1, round(cell / 4))
        noise = np.random.default_rng(7).random((high // size + 1, wide // size + 1), np.float32)
        noise = np.repeat(np.repeat(noise, size, 0), size, 1)[:high, :wide]
        return 1.0, (noise - .5) * 120 * strength
    if kind == "lines":
        mark = (y % cell) < cell / 2
    elif kind == "diagonal":
        mark = ((x + y) % cell) < cell / 2
    elif kind == "dots":
        mark = ((x % cell - cell / 2) ** 2 + (y % cell - cell / 2) ** 2) < (cell * .3) ** 2
    else:
        mark = ((x % cell) < max(1.0, cell * .1)) | ((y % cell) < max(1.0, cell * .1))
    return np.where(mark, 1.0, 1 - strength), 0.0


def _image(array):
    """(h, w, 4) float RGBA → QImage."""
    data = np.ascontiguousarray(np.clip(array, 0, 255).astype(np.uint8))
    high, wide = data.shape[:2]
    return QImage(data.data, wide, high, wide * 4, QImage.Format_RGBA8888).copy()


def gradient(spec, size):
    wide, high = size
    s = clean(spec)
    part = s["size"] / 100
    y, x = np.mgrid[0:high, 0:wide].astype(np.float32)
    x, y = (x + .5) / wide, (y + .5) / high
    mix = None                                                   # где между первым и вторым цветом
    side = s["side"]
    if side in ("bottom", "top", "left", "right"):
        away = {"bottom": 1 - y, "top": y, "left": x, "right": 1 - x}[side]
        k = 1 - away / part
        mix = np.clip(away / part, 0, 1)
    elif side == "both":
        away = np.minimum(y, 1 - y)
        k = 1 - away / part
        mix = y
    elif side in ("edges", "centre"):
        r = np.sqrt((x - .5) ** 2 + (y - .5) ** 2) / math.sqrt(.5)
        k = (r - (1 - part)) / part if side == "edges" else 1 - r / part
        mix = r
    elif side == "angle":
        a = math.radians(s["angle"])
        along = (x - .5) * math.cos(a) + (y - .5) * math.sin(a)
        span = abs(math.cos(a)) + abs(math.sin(a))
        away = along / span + .5
        k = 1 - away / part
        mix = np.clip(away, 0, 1)
        if s["second"]:
            k = np.ones_like(x)
    else:
        k = np.ones_like(x)
        mix = y
    alpha = (np.ones_like(x) if side == "full" else _ramp(np.clip(k, 0, 1), s)) * s["alpha"] / 100 * 255
    colour = np.broadcast_to(_rgb(s["color"]), (high, wide, 3)).copy()
    if s["second"]:
        colour += (_rgb(s["second"]) - _rgb(s["color"])) * np.clip(mix, 0, 1)[..., None]
    fade, light = _texture(s, wide, high, min(wide, high))
    alpha = alpha * fade
    dither = np.random.default_rng(3).random((high, wide), np.float32) - .5     # иначе на тёмном видны ступеньки
    alpha = np.where(alpha > 0, alpha + dither, 0)
    if not isinstance(light, float):
        colour = colour + light[..., None]
    return _image(np.dstack([colour, alpha]))


def outline(form, box, roundness):
    """Контур фигуры в прямоугольнике box."""
    path = QPainterPath()
    w, h, x, y = box.width(), box.height(), box.left(), box.top()
    soft = min(w, h) / 2 * roundness / 100

    def poly(points):
        path.addPolygon(QPolygonF([QPointF(x + a * w, y + b * h) for a, b in points]))
        path.closeSubpath()
    if form in ("rect", "frame", "corners"):
        path.addRoundedRect(box, soft, soft)
    elif form in ("pill", "line"):
        path.addRoundedRect(box, min(w, h) / 2, min(w, h) / 2)
    elif form in ("circle", "ring"):
        path.addEllipse(box)
    elif form == "slant":
        lean = min(.3, h / max(1.0, w) * .6)
        poly([(lean, 0), (1, 0), (1 - lean, 1), (0, 1)])
    elif form == "ribbon":
        notch = min(.2, h / max(1.0, w) * .45)
        poly([(0, 0), (1, 0), (1 - notch, .5), (1, 1), (0, 1), (notch, .5)])
    elif form == "bubble":
        body = QRectF(x, y, w, h * .8)
        path.addRoundedRect(body, min(w, h * .8) / 2 * roundness / 100, min(w, h * .8) / 2 * roundness / 100)
        tail = QPainterPath()
        tail.addPolygon(QPolygonF([QPointF(x + w * .18, y + h * .7), QPointF(x + w * .14, y + h), QPointF(x + w * .36, y + h * .7)]))
        path = path.united(tail)
    elif form == "arrow":
        poly([(0, .32), (.58, .32), (.58, 0), (1, .5), (.58, 1), (.58, .68), (0, .68)])
    elif form == "triangle":
        poly([(.5, 0), (1, 1), (0, 1)])
    elif form == "diamond":
        poly([(.5, 0), (1, .5), (.5, 1), (0, .5)])
    elif form == "hexagon":
        poly([(.25, 0), (.75, 0), (1, .5), (.75, 1), (.25, 1), (0, .5)])
    else:
        count, inner = (5, .45) if form == "star" else (16, .78)
        points = []
        for n in range(count * 2):
            r = .5 if n % 2 == 0 else .5 * inner
            a = math.pi * n / count - math.pi / 2
            points.append((.5 + math.cos(a) * r, .5 + math.sin(a) * r))
        poly(points)
    return path


def shape(spec, size):
    """Картинка ровно по фигуре (с запасом под тень и поворот)."""
    wide, high = size
    s = clean(spec)
    unit = min(wide, high)
    w, h = max(2.0, wide * s["wide"] / 100), max(2.0, high * s["high"] / 100)
    stroke = unit * s["line"] / 1200
    hollow = s["form"] in ("frame", "ring", "corners")
    if hollow:
        stroke = max(2.0, stroke)
    turn = QTransform().rotate(s["tilt"])
    spread = turn.mapRect(QRectF(-w / 2, -h / 2, w, h))
    blur = unit * .03 if s["shadow"] else 0.0
    pad = math.ceil(stroke + blur * 2) + 2
    image = QImage(math.ceil(spread.width()) + pad * 2, math.ceil(spread.height()) + pad * 2, QImage.Format_ARGB32_Premultiplied)
    image.fill(0)
    box = QRectF(-w / 2, -h / 2, w, h)
    place = QTransform().translate(image.width() / 2, image.height() / 2).rotate(s["tilt"])
    path = place.map(outline(s["form"], box, s["round"]))
    p = QPainter(image)
    p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
    if s["shadow"]:
        small = max(1.0, blur / 2.5)
        soft = QImage(max(1, round(image.width() / small)), max(1, round(image.height() / small)), QImage.Format_ARGB32_Premultiplied)
        soft.fill(0)
        q = QPainter(soft)
        q.setRenderHint(QPainter.Antialiasing)
        q.scale(soft.width() / image.width(), soft.height() / image.height())
        q.translate(0, blur * .6)
        ink = QColor(0, 0, 0, round(255 * s["shadow"] / 100))
        if hollow:
            q.strokePath(path, QPen(ink, stroke))
        else:
            q.fillPath(path, ink)
        q.end()
        half = soft.scaled(max(1, soft.width() // 2), max(1, soft.height() // 2), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        p.drawImage(QRectF(image.rect()), half.scaled(soft.size(), Qt.IgnoreAspectRatio, Qt.SmoothTransformation))
    if s["second"]:
        a = math.radians(s["angle"])
        reach = QPointF(math.cos(a) * w / 2, math.sin(a) * h / 2)
        ramp = QLinearGradient(place.map(-reach), place.map(reach))
        ramp.setColorAt(0, QColor(s["color"]))
        ramp.setColorAt(1, QColor(s["second"]))
        brush = QBrush(ramp)
    else:
        brush = QBrush(QColor(s["color"]))
    p.setOpacity(s["alpha"] / 100)
    if s["form"] == "corners":
        arm = min(w, h) * .22
        p.setPen(QPen(brush, stroke, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        for cx, cy, dx, dy in ((box.left(), box.top(), 1, 1), (box.right(), box.top(), -1, 1), (box.right(), box.bottom(), -1, -1), (box.left(), box.bottom(), 1, -1)):
            p.drawPolyline(place.map(QPolygonF([QPointF(cx, cy + arm * dy), QPointF(cx, cy), QPointF(cx + arm * dx, cy)])))
    elif hollow:
        p.strokePath(path, QPen(brush, stroke))
    else:
        p.fillPath(path, brush)
        if s["line"]:
            p.setOpacity(min(1.0, s["alpha"] / 100 * 2.5))             # обводка у стекла остаётся заметной
            p.strokePath(path, QPen(QColor(s["line_color"]), stroke, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.end()
    if s["texture"] != "none":
        image = _grained(image, s, unit)
    return image


def _grained(image, s, unit):
    flat = image.convertToFormat(QImage.Format_RGBA8888)
    wide, high = flat.width(), flat.height()
    data = np.frombuffer(flat.constBits(), np.uint8).reshape(high, flat.bytesPerLine() // 4, 4)[:, :wide].astype(np.float32)
    fade, light = _texture(s, wide, high, unit)
    data[..., 3] *= fade
    if not isinstance(light, float):
        data[..., :3] += light[..., None]
    return _image(data)


def picture(spec, size):
    return shape(spec, size) if spec.get("made") == "shape" else gradient(spec, size)


def render(spec, size, folder):
    """Сохранить картинку и вернуть словарь материала для Project.add."""
    spec = clean(spec)
    key = hashlib.sha1(json.dumps([spec, list(size)], sort_keys=True).encode()).hexdigest()[:16]
    path = os.path.join(folder, f"{spec['made']}-{key}.png")
    os.makedirs(folder, exist_ok=True)
    if os.path.exists(path):
        image = QImage(path)
    else:
        image = picture(spec, size)
        if not image.save(path, "PNG", 80):
            raise OSError("не получилось сохранить картинку")
    return {"path": path, "kind": "image", "length": 0.0, "width": image.width(), "height": image.height(), "sound": False}


def native(width, height, size):
    """Масштаб клипа, при котором картинка лежит точка в точку."""
    return max(width / size[0], height / size[1])
