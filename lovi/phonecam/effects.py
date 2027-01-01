"""Эффекты камеры: кожа, «помоложе», фон, цвет, свет, кадр за лицом и маски.

Лицо берём из сетки Visor (MediaPipe Face Mesh), человека на фоне отделяет person.onnx
(MediaPipe Selfie Segmentation, Apache 2.0). Всё считается на компьютере, в стороне от окна."""
import math
import threading
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen

from .. import journal

PERSON = Path(__file__).with_name("person.onnx")
BACKS = (("none", "Обычный"), ("blur", "Размытие"), ("studio", "Студия"), ("office", "Офис"), ("sunset", "Закат"))
COLORS = (("asis", "Как есть"), ("warm", "Тёплый"), ("cool", "Холодный"), ("film", "Плёнка"), ("bw", "Ч/б"))
MASKS = (("none", "Без маски"), ("glasses", "Очки"), ("ears", "Ушки"), ("crown", "Корона"), ("moustache", "Усы"))
DEFAULT = {"skin": 0, "young": 0, "back": "none", "blur": 60, "color": "asis", "tint": 70, "light": 0,
           "follow": False, "mask": "none"}
# точки сетки: овал лица и то, что сглаживать нельзя
OVAL = (10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378, 400, 377, 152, 148, 176,
        149, 150, 136, 172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109)
SHARP = ((33, 160, 158, 133, 153, 144), (362, 385, 387, 263, 373, 380),                       # глаза
         (70, 63, 105, 66, 107, 55, 65, 52, 53, 46), (336, 296, 334, 293, 300, 276, 283, 282, 295, 285),  # брови
         (61, 40, 37, 0, 267, 270, 291, 321, 314, 17, 84, 91))                                # губы
UNDER = ((226, 110, 24, 22, 112, 133, 145, 33), (446, 339, 254, 252, 341, 362, 374, 263))     # под глазами


def clean(stored) -> dict:
    out = dict(DEFAULT)
    stored = stored if isinstance(stored, dict) else {}
    for name, base in DEFAULT.items():
        value = stored.get(name)
        if isinstance(base, bool):
            if isinstance(value, bool):
                out[name] = value
        elif isinstance(base, int):
            if isinstance(value, int) and not isinstance(value, bool):
                out[name] = max(0, min(100, value))
        else:
            allowed = {"back": BACKS, "color": COLORS, "mask": MASKS}[name]
            if value in dict(allowed):
                out[name] = value
    return out


def active(fx) -> bool:
    return bool(fx["skin"] or fx["young"] or fx["light"] or fx["follow"] or fx["back"] != "none"
                or fx["color"] != "asis" and fx["tint"] or fx["mask"] != "none")


def to_picture(image: QImage) -> Image.Image:
    image = image.convertToFormat(QImage.Format_RGB888)
    return Image.frombuffer("RGB", (image.width(), image.height()), bytes(image.constBits()), "raw", "RGB",
                            image.bytesPerLine(), 1)


def to_image(picture: Image.Image) -> QImage:
    data = picture.tobytes()
    return QImage(data, picture.width, picture.height, picture.width * 3, QImage.Format_RGB888).copy()


def backdrop(kind, wide, high) -> Image.Image:
    """Нарисованные фоны: мягкие и слегка не в фокусе, чтобы не спорили с лицом."""
    image = QImage(wide, high, QImage.Format_RGB888)
    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    w, h = float(wide), float(high)

    def wash(top, bottom):
        fill = QLinearGradient(0, 0, 0, h)
        fill.setColorAt(0, QColor(top))
        fill.setColorAt(1, QColor(bottom))
        p.fillRect(image.rect(), fill)

    def block(colour, x, y, bw, bh, r=0.0):
        p.setBrush(QColor(colour))
        p.drawRoundedRect(QRectF(x * w, y * h, bw * w, bh * h), r * h, r * h)

    if kind == "studio":
        wash("#3a3d44", "#16171b")
        for x, colour in ((.12, "#33ff8a5c"), (.88, "#334c7dff")):
            p.setBrush(QColor.fromString(colour))
            p.drawEllipse(QPointF(x * w, .3 * h), .22 * h, .5 * h)
    elif kind == "office":
        wash("#e8e2d8", "#cfc6b8")
        block("#b9d0dc", .05, .08, .26, .5, .01)
        block("#f6f3ee", .175, .08, .008, .5)
        block("#8a6a50", .66, .36, .3, .025)
        for x, colour, tall in ((.68, "#b85c48", .14), (.72, "#4e6d5a", .17), (.76, "#d8a445", .11)):
            block(colour, x, .36 - tall, .028, tall)
        block("#5b8a5c", .86, .2, .07, .12, .06)
        block("#a8694c", .875, .29, .04, .07, .01)
    else:                       # закат
        wash("#2b2f63", "#ff9a6b")
        p.setBrush(QColor("#ffd9a0"))
        p.drawEllipse(QPointF(.74 * w, .62 * h), .13 * h, .13 * h)
        for colour, level in (("#5a3f6e", .7), ("#33294f", .82)):
            ridge = QPainterPath()
            ridge.moveTo(0, h)
            ridge.lineTo(0, level * h)
            ridge.cubicTo(.25 * w, (level - .16) * h, .45 * w, (level + .1) * h, .68 * w, (level - .03) * h)
            ridge.cubicTo(.82 * w, (level - .11) * h, .92 * w, level * h, w, (level - .06) * h)
            ridge.lineTo(w, h)
            p.setBrush(QColor(colour))
            p.drawPath(ridge)
    p.end()
    return to_picture(image).filter(ImageFilter.GaussianBlur(max(1, high / 160)))


class Effects:
    """Обрабатывает кадры по одному. Модели читаются при первой надобности."""

    def __init__(self):
        self.mesh = self.faces = self.person = None
        self.mask = None            # прошлая маска человека: с ней края не дрожат
        self.centre = None          # где сейчас «камера», следящая за лицом
        self.backs = {}
        self.lock = threading.Lock()

    # --- что видно в кадре --------------------------------------------------------------
    def face(self, picture):
        if self.mesh is None:
            from ..visor import face, facemesh
            self.mesh, self.faces = facemesh.Mesh(), face.Faces()
        found = self.faces.every(picture) if self.mesh.points is None else []
        return self.mesh.follow(picture, found)

    def silhouette(self, picture):
        if self.person is None:
            import onnxruntime
            options = onnxruntime.SessionOptions()
            options.intra_op_num_threads = 2
            self.person = onnxruntime.InferenceSession(str(PERSON), options, providers=["CPUExecutionProvider"])
        small = np.asarray(picture.resize((256, 144), Image.BILINEAR), np.float32)[None] / 255
        now = self.person.run(None, {self.person.get_inputs()[0].name: small})[0][0, ..., 0]
        if self.mask is not None:
            now = now * .65 + self.mask * .35
        self.mask = now
        hard = np.clip((now - .25) / .5, 0, 1)
        soft = Image.fromarray((hard * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.1))
        return soft.resize(picture.size, Image.BILINEAR)

    # --- сами эффекты -------------------------------------------------------------------
    def apply(self, image: QImage, fx) -> QImage:
        with self.lock:
            try:
                return self._apply(image, fx)
            except Exception:       # эффект не должен оставлять человека без картинки
                journal.note()
                return image

    def _apply(self, image, fx):
        if not active(fx):
            return image
        picture = to_picture(image)
        needs_face = fx["skin"] or fx["young"] or fx["light"] or fx["follow"] or fx["mask"] != "none"
        points = self.face(picture) if needs_face else None
        if points is not None and (fx["skin"] or fx["young"]):
            picture = smooth(picture, points, fx["skin"] / 100, fx["young"] / 100)
        if fx["back"] != "none":
            picture = self.replace(picture, fx)
        if fx["light"]:
            picture = relight(picture, points, fx["light"] / 100)
        if fx["color"] != "asis" and fx["tint"]:
            picture = colour(picture, fx["color"], fx["tint"] / 100)
        result = to_image(picture)
        if points is not None and fx["mask"] != "none":
            wear(result, points, fx["mask"])
        if fx["follow"]:
            result = self.follow(result, points)
        else:
            self.centre = None
        return result

    def replace(self, picture, fx):
        person = self.silhouette(picture)
        wide, high = picture.size
        if fx["back"] == "blur":
            behind = soften(picture, person, max(.5, fx["blur"] / 100 * high / 4 / 18))
        else:
            key = (fx["back"], wide, high)
            if key not in self.backs:
                self.backs = {key: backdrop(*key)}
            behind = self.backs[key]
        return Image.composite(picture, behind, person)

    def follow(self, image, points):
        wide, high = image.width(), image.height()
        want = np.array((wide / 2, high / 2, 1.0))
        if points is not None:
            low, top = points.min(0), points.max(0)
            middle = (low + top) / 2
            zoom = max(1.0, min(2.2, high * .56 / max(1.0, float(top[1] - low[1]))))
            want = np.array((middle[0], middle[1] + high * .06 / zoom, zoom))
        self.centre = want if self.centre is None else self.centre + (want - self.centre) * .12
        x, y, zoom = self.centre
        cut_w, cut_h = wide / zoom, high / zoom
        left = max(0.0, min(wide - cut_w, x - cut_w / 2))
        top = max(0.0, min(high - cut_h, y - cut_h / 2))
        return image.copy(round(left), round(top), round(cut_w), round(cut_h)).scaled(
            wide, high, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)


def smooth(picture, points, skin, young):
    """Сглаживаем только кожу внутри овала: глаза, брови и губы остаются резкими."""
    wide, high = picture.size
    low, top = points[list(OVAL)].min(0), points[list(OVAL)].max(0)
    pad = (top - low).max() * .06
    box = (max(0, int(low[0] - pad)), max(0, int(low[1] - pad)),
           min(wide, int(top[0] + pad)), min(high, int(top[1] + pad)))
    if box[2] - box[0] < 24 or box[3] - box[1] < 24:
        return picture
    face = picture.crop(box)
    local = points - np.array(box[:2])
    zone = Image.new("L", face.size, 0)
    draw = ImageDraw.Draw(zone)
    draw.polygon([tuple(local[i]) for i in OVAL], fill=255)
    edge = max(3, face.width // 28)                      # вокруг глаз и бровей оставляем поле
    for part in SHARP:
        spots = [tuple(local[i]) for i in part]
        draw.polygon(spots, fill=0)
        draw.line(spots + spots[:1], fill=0, width=edge, joint="curve")
    soft = max(1.0, face.width / 90)
    zone = np.asarray(zone.filter(ImageFilter.GaussianBlur(soft)), np.float32)[..., None] / 255
    original = np.asarray(face, np.float32)
    strength = max(skin, young)
    radius = max(1.2, face.width / 75 * (.5 + strength))
    blurred = np.asarray(face.filter(ImageFilter.GaussianBlur(radius)), np.float32)
    gap = np.abs(original - blurred).mean(2, keepdims=True)
    limit = 10 + 26 * strength                       # всё, что контрастнее, — это черта лица, а не пора
    keep = np.exp(-(gap / limit) ** 2)
    out = original + (blurred - original) * keep * zone * min(1.0, .35 + strength) * (1 if strength else 0)
    if young:
        wider = np.asarray(face.filter(ImageFilter.GaussianBlur(radius * 2.2)), np.float32)
        out += np.clip(wider - out, 0, 45) * zone * .5 * young        # морщины и пятна светлеют до соседней кожи
        under = Image.new("L", face.size, 0)
        draw = ImageDraw.Draw(under)
        for part in UNDER:
            draw.polygon([tuple(local[i]) for i in part], fill=255)
        under = np.asarray(under.filter(ImageFilter.GaussianBlur(soft * 2)), np.float32)[..., None] / 255
        out += under * 16 * young
        out += zone * np.array((7.0, 1.0, 0.0), np.float32) * young   # чуть живее цвет
    result = picture.copy()
    result.paste(Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)), box[:2])
    return result


def soften(picture, person, radius):
    """Размытый фон без тёмного ореола: цвета самого человека в размытие не подмешиваются."""
    size = (max(1, picture.width // 4), max(1, picture.height // 4))
    small = np.asarray(picture.resize(size, Image.BILINEAR), np.float32)
    back = 1.02 - np.asarray(person.resize(size, Image.BILINEAR), np.float32) / 255

    def blur(plane):
        image = Image.fromarray(np.clip(plane + .5, 0, 255).astype(np.uint8))
        return np.asarray(image.filter(ImageFilter.GaussianBlur(radius)), np.float32)

    weight = np.maximum(blur(back * 250) / 250, .02)
    mixed = np.stack([blur(small[..., c] * np.minimum(back, 1)) / weight for c in range(3)], 2)
    return Image.fromarray(np.clip(mixed, 0, 255).astype(np.uint8)).resize(picture.size, Image.BILINEAR)


def relight(picture, points, power):
    """Подсветка лица: как лампа спереди, к краям кадра сходит на нет."""
    wide, high = picture.size
    if points is not None:
        cx, cy = points.mean(0)
        reach = float((points.max(0) - points.min(0)).max()) * 1.4
    else:
        cx, cy, reach = wide / 2, high / 2, high * .6
    ys, xs = np.mgrid[0:36, 0:64].astype(np.float32)
    gain = np.exp(-(((xs / 63 * wide - cx) / reach) ** 2 + ((ys / 35 * high - cy) / reach) ** 2))
    gain = Image.fromarray(((.3 + .7 * gain) * 255).astype(np.uint8)).resize(picture.size, Image.BILINEAR)
    lifted = picture.point([round(255 * (v / 255) ** (1 - .34 * power)) for v in range(256)] * 3)
    return Image.composite(lifted, picture, gain)


def colour(picture, name, power):
    if name == "bw":
        target = ImageEnhance.Contrast(picture.convert("L")).enhance(1.12).convert("RGB")
    else:
        lift, gain, saturation = {"warm": ((3, 0, -3), (1.05, 1.0, .93), 1.04),
                                  "cool": ((-4, 0, 6), (.92, 1.0, 1.09), 1.0),
                                  "film": ((16, 12, 18), (.98, .94, .86), .82)}[name]
        table = [max(0, min(255, round(lift[c] + v * gain[c]))) for c in range(3) for v in range(256)]
        target = ImageEnhance.Color(picture.point(table)).enhance(saturation)
    return Image.blend(picture, target, power)


def wear(image: QImage, points, mask):
    """Маска поверх лица: повторяет наклон головы и расстояние между глазами."""
    left = QPointF(*((points[33] + points[133]) / 2))
    right = QPointF(*((points[362] + points[263]) / 2))
    unit = math.hypot(right.x() - left.x(), right.y() - left.y())      # расстояние между зрачками
    if unit < 8:
        return
    turn = math.degrees(math.atan2(right.y() - left.y(), right.x() - left.x()))
    anchor = {"glasses": (left + right) / 2, "ears": QPointF(*points[10]), "crown": QPointF(*points[10]),
              "moustache": QPointF(*((points[2] + points[0]) / 2))}[mask]
    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing)
    p.translate(anchor)
    p.rotate(turn)
    p.scale(unit, unit)                 # дальше всё в «расстояниях между глазами»
    p.translate(0, {"ears": -.28, "crown": -.36}.get(mask, 0.0))     # над лбом, на волосах
    p.setPen(Qt.NoPen)

    def shape(colour, *spots):
        path = QPainterPath(QPointF(*spots[0]))
        for spot in spots[1:]:
            path.lineTo(QPointF(*spot))
        path.closeSubpath()
        p.setBrush(QColor(colour))
        p.drawPath(path)

    if mask == "glasses":
        p.setPen(QPen(QColor("#1b1a19"), .075, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(QColor(120, 170, 220, 45))
        for x in (-.52, .52):
            p.drawRoundedRect(QRectF(x - .42, -.29, .84, .6), .26, .26)
        p.drawLine(QPointF(-.1, -.08), QPointF(.1, -.08))
        p.drawLine(QPointF(-.94, -.1), QPointF(-1.2, -.18))
        p.drawLine(QPointF(.94, -.1), QPointF(1.2, -.18))
    elif mask == "ears":
        for side in (-1, 1):
            shape("#2b2624", (side * .35, -.12), (side * 1.15, -.98), (side * 1.18, .22))
            shape("#f29a94", (side * .55, -.18), (side * 1.04, -.7), (side * 1.07, .05))
    elif mask == "crown":
        shape("#f2b632", (-.85, .02), (-.95, -.85), (-.45, -.42), (0, -1.08), (.45, -.42), (.95, -.85), (.85, .02))
        for x, colour in ((-.45, "#e5484d"), (0, "#4c7dff"), (.45, "#e5484d")):
            p.setBrush(QColor(colour))
            p.drawEllipse(QPointF(x, -.16), .09, .09)
    else:
        p.setBrush(QColor("#2b1d17"))
        for side in (-1, 1):
            path = QPainterPath(QPointF(0, -.08))
            path.cubicTo(side * .25, -.24, side * .55, .06, side * .82, -.16)
            path.cubicTo(side * .72, .22, side * .25, .22, 0, .04)
            p.drawPath(path)
    p.end()


class Worker:
    """Своя нить: берёт только самый свежий кадр, чтобы задержка не копилась."""

    def __init__(self, done):
        self.done, self.effects = done, Effects()
        self.waiting = None
        self.cond = threading.Condition()
        self.closed = False
        self.thread = None

    def put(self, *job):
        with self.cond:
            self.waiting = job
            if self.thread is None:
                self.thread = threading.Thread(target=self.run, daemon=True)
                self.thread.start()
            self.cond.notify()

    def run(self):
        while True:
            with self.cond:
                while self.waiting is None and not self.closed:
                    self.cond.wait()
                if self.closed:
                    return
                (image, fx), self.waiting = self.waiting, None
            try:
                self.done(image, self.effects.apply(image, fx))
            except Exception:
                journal.note()

    def close(self):
        with self.cond:
            self.closed = True
            self.cond.notify()
