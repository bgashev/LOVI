"""Кисти поверх маски нейросети: простая, прилипающая к краю и ИИ по клику.

Правки лежат двумя слоями: «вернуть» и «стереть». Они накладываются поверх маски,
поэтому ползунки края и фон можно менять и после работы кистью."""
import math

from .lazynp import np as numpy
from PIL import Image, ImageFilter

from . import toolwork

SIDE = 2048     # правки рисуются в таком размере и растягиваются под оригинал
HISTORY = 40    # сколько шагов можно отменить


class Edits:
    def __init__(self, width, height):
        self.add = numpy.zeros((height, width), numpy.uint8)
        self.cut = numpy.zeros((height, width), numpy.uint8)
        self.past = []   # шаги: список (прямоугольник, старый add, старый cut)
        self.step = None

    @property
    def size(self):
        return self.add.shape[1], self.add.shape[0]

    def empty(self):
        return not (self.add.any() or self.cut.any())

    def begin(self):
        self.step = []

    def end(self):
        if self.step:
            self.past.append(self.step)
            del self.past[:-HISTORY]
        self.step = None

    def paint(self, box, value, erase):
        """value: 0…255 в прямоугольнике box=(x0, y0, x1, y1)."""
        x0, y0, x1, y1 = box
        cut = numpy.s_[y0:y1, x0:x1]
        if self.step is not None:
            self.step.append((box, self.add[cut].copy(), self.cut[cut].copy()))
        on, off = (self.cut, self.add) if erase else (self.add, self.cut)
        on[cut] = numpy.maximum(on[cut], value)
        off[cut] = numpy.minimum(off[cut], 255 - value)

    def undo(self):
        """Отменяет последний шаг; возвращает задетый прямоугольник или None."""
        if not self.past:
            return None
        step = self.past.pop()
        for (x0, y0, x1, y1), add, cut in reversed(step):
            self.add[y0:y1, x0:x1] = add
            self.cut[y0:y1, x0:x1] = cut
        boxes = [item[0] for item in step]
        return (min(b[0] for b in boxes), min(b[1] for b in boxes),
                max(b[2] for b in boxes), max(b[3] for b in boxes))

    def clear(self):
        """Убирает все правки (это тоже отменяемый шаг)."""
        if self.empty():
            return
        width, height = self.size
        self.past.append([((0, 0, width, height), self.add.copy(), self.cut.copy())])
        self.add[:] = 0
        self.cut[:] = 0

    def apply(self, alpha):
        """Накладывает правки на маску alpha (картинка «L» любого размера)."""
        if self.empty():
            return alpha
        add = Image.fromarray(self.add).resize(alpha.size, Image.BILINEAR)
        cut = Image.fromarray(self.cut).resize(alpha.size, Image.BILINEAR)
        base = numpy.maximum(numpy.asarray(alpha), numpy.asarray(add))
        return Image.fromarray(numpy.minimum(base, 255 - numpy.asarray(cut)), "L")


def patch(width, height, x, y, radius):
    """Прямоугольник под круглым отпечатком и расстояния до центра; None вне кадра."""
    x0, y0 = max(int(x - radius), 0), max(int(y - radius), 0)
    x1 = min(int(math.ceil(x + radius)) + 1, width)
    y1 = min(int(math.ceil(y + radius)) + 1, height)
    if x0 >= x1 or y0 >= y1:
        return None
    across = numpy.arange(x0, x1, dtype=numpy.float32) - x
    down = numpy.arange(y0, y1, dtype=numpy.float32) - y
    return (x0, y0, x1, y1), numpy.hypot(across[None, :], down[:, None])


def connected(similar, seed):
    """Часть similar, до которой можно дойти от seed. Считается на уменьшенной копии."""
    stride = max(max(similar.shape) // 80, 1)
    small = similar[::stride, ::stride]
    grown = seed[::stride, ::stride] & small
    for _ in range(sum(small.shape)):
        wider = grown.copy()
        wider[1:] |= grown[:-1]
        wider[:-1] |= grown[1:]
        wider[:, 1:] |= grown[:, :-1]
        wider[:, :-1] |= grown[:, 1:]
        wider &= small
        if numpy.array_equal(wider, grown):
            break
        grown = wider
    spread = grown.copy()  # на шаг шире, чтобы уменьшение не обгрызало край
    spread[1:] |= grown[:-1]
    spread[:-1] |= grown[1:]
    spread[:, 1:] |= grown[:, :-1]
    spread[:, :-1] |= grown[:, 1:]
    full = spread.repeat(stride, 0).repeat(stride, 1)
    return full[:similar.shape[0], :similar.shape[1]]


class Stroke:
    """Один мазок. smart: берёт только цвета, похожие на тот, с которого начали."""

    def __init__(self, edits, photo, erase, radius, soft=3, smart=False, grip=5):
        self.edits, self.photo, self.erase = edits, photo, erase
        self.radius, self.soft = max(float(radius), 1.0), soft
        self.smart, self.tolerance = smart, 12 + grip * 8.0
        self.last, self.color = None, None
        edits.begin()

    def sample(self, x, y):
        height, width = self.photo.shape[:2]
        x = min(max(int(x), 0), width - 1)
        y = min(max(int(y), 0), height - 1)
        around = self.photo[max(y - 2, 0):y + 3, max(x - 2, 0):x + 3].reshape(-1, 3)
        return numpy.median(around, axis=0).astype(numpy.float32)

    def to(self, x, y):
        """Ведёт мазок в точку; возвращает задетый прямоугольник или None."""
        if self.last is None:
            points = [(x, y)]
            if self.smart:
                self.color = self.sample(x, y)
        else:
            lx, ly = self.last
            spacing = max(self.radius * (.35 if self.smart else .2), 1)
            count = int(math.hypot(x - lx, y - ly) / spacing)
            if not count:
                return None
            points = [(lx + (x - lx) * i / count, ly + (y - ly) * i / count)
                      for i in range(1, count + 1)]
        self.last = (x, y)
        touched = None
        for point in points:
            box = self.dab(*point)
            if box:
                touched = box if touched is None else (
                    min(touched[0], box[0]), min(touched[1], box[1]),
                    max(touched[2], box[2]), max(touched[3], box[3]))
        return touched

    def dab(self, x, y):
        width, height = self.edits.size
        found = patch(width, height, x, y, self.radius)
        if not found:
            return None
        box, far = found
        if self.smart:
            center = self.sample(x, y)
            if numpy.linalg.norm(center - self.color) < self.tolerance * .6:
                self.color = self.color * .8 + center * .2  # плавные переходы фона
            colors = self.photo[box[1]:box[3], box[0]:box[2]].astype(numpy.float32)
            apart = numpy.sqrt(((colors - self.color) ** 2).sum(axis=2))
            like = numpy.clip((self.tolerance - apart) / 12 + 1, 0, 1)
            circle = numpy.clip(self.radius - far + .5, 0, 1)
            near = like > .5
            reach = connected(near | (like > 0), near & (far <= self.radius * .55))
            value = circle * like * reach
        else:
            feather = max(self.radius * self.soft / 10, 1.0)
            value = numpy.clip((self.radius - far) / feather + (0 if self.soft else .5), 0, 1)
        self.edits.paint(box, (value * 255 + .5).astype(numpy.uint8), self.erase)
        return box

    def finish(self):
        self.edits.end()


# --- ИИ по клику: MobileSAM (Apache 2.0) с декодером Segment Anything ----------------
SOURCE = "https://github.com/danielgatis/rembg/releases/download/v0.0.0/"
MODELS = (("mobile_sam.encoder.onnx", 28157098,
           "413d0cde1c77c02405cd82a8e12c15f22fbf8e844c0fb3ef927cf04df9f586e5"),
          ("sam_vit_h_4b8939.decoder.onnx", 16500630,
           "43b5e1bc840d97ff4a08db991a9cd6cc33831c0bf2c70c0a48f5eba891ec9a46"))
CANVAS = (1024, 684)  # размер входа, под который собран кодировщик
_sessions = None


def ready():
    return all(toolwork.fetched(name, size) for name, size, _ in MODELS)


def fetch(progress=lambda *_: None, cancelled=lambda: False, opener=None):
    total = sum(size for _, size, _ in MODELS)
    done = 0
    for name, size, sha in MODELS:
        toolwork.download(SOURCE + name, name, size, sha,
                          lambda v, done=done, size=size: progress((done + v * size) / total),
                          cancelled, opener)
        done += size


def sessions():
    global _sessions
    if _sessions is None:
        _sessions = tuple(toolwork.open_net(name) for name, _, _ in MODELS)
    return _sessions


class Clicker:
    """Понимает одну картинку: долгий разбор один раз, дальше каждый клик мгновенный."""

    def __init__(self, image, nets=None):
        self.nets = nets or sessions()
        self.size = image.size
        width, height = image.size
        self.scale = min(CANVAS[0] / width, CANVAS[1] / height)
        canvas = Image.new("RGB", CANVAS)
        canvas.paste(image.convert("RGB").resize(
            (max(round(width * self.scale), 1), max(round(height * self.scale), 1)),
            Image.BILINEAR))
        encoder = self.nets[0]
        self.features = encoder.run(None, {encoder.get_inputs()[0].name:
                                           numpy.asarray(canvas, numpy.float32)})[0]

    def mask_at(self, x, y):
        """Маска объекта под точкой: массив 0…255 размера картинки."""
        width, height = self.size
        frame = (round(CANVAS[1] / self.scale), round(CANVAS[0] / self.scale))
        feed = {"image_embeddings": self.features,
                "point_coords": numpy.array([[[x * self.scale, y * self.scale], [0, 0]]],
                                            numpy.float32),
                "point_labels": numpy.array([[1, -1]], numpy.float32),
                "mask_input": numpy.zeros((1, 1, 256, 256), numpy.float32),
                "has_mask_input": numpy.zeros(1, numpy.float32),
                "orig_im_size": numpy.array(frame, numpy.float32)}
        raw = self.nets[1].run(None, feed)[0][0, 0]
        full = numpy.zeros((height, width), numpy.float32) - 20
        h, w = min(height, raw.shape[0]), min(width, raw.shape[1])
        full[:h, :w] = raw[:h, :w]
        soft = 1 / (1 + numpy.exp(-numpy.clip(full, -20, 20)))
        mask = Image.fromarray((soft * 255).astype(numpy.uint8), "L")
        return numpy.asarray(mask.filter(ImageFilter.MaxFilter(3)))  # захватить и кромку


def click(edits, clicker, x, y, erase):
    """Клик ИИ-кистью: объект целиком стирается или возвращается."""
    value = clicker.mask_at(x, y)
    rows, columns = numpy.nonzero(value > 8)
    if not len(rows):
        return None
    box = (int(columns.min()), int(rows.min()), int(columns.max()) + 1, int(rows.max()) + 1)
    part = value[box[1]:box[3], box[0]:box[2]]
    part = numpy.where(part > 8, part, 0).astype(numpy.uint8)
    edits.begin()
    edits.paint(box, part, erase)
    edits.end()
    return box
