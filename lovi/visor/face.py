"""Лица в кадре: маленькая сеть YuNet (OpenCV Zoo, MIT) на onnxruntime. Нужна жесту «тсс»,
чтобы отличить палец у губ от пальца, которым ведут курсор, и функциям с лицом. Кадры никуда не уходят."""
from pathlib import Path

import numpy as np
from PIL import Image

MODEL = Path(__file__).with_name("face.onnx")
SIDE = 640
SURE = .6               # насколько сеть уверена, что это лицо


class Faces:
    def __init__(self):
        import onnxruntime
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = 2
        self.session = onnxruntime.InferenceSession(str(MODEL), options, providers=["CPUExecutionProvider"])

    def every(self, picture):
        """Все лица кадра, крупные первыми: рамка, пять точек (глаза, нос, уголки рта) в точках кадра."""
        scale = SIDE / max(picture.size)
        small = picture.resize((round(picture.width * scale), round(picture.height * scale)), Image.BILINEAR)
        board = np.zeros((SIDE, SIDE, 3), np.float32)
        board[:small.height, :small.width] = np.asarray(small, np.float32)[:, :, ::-1]      # сеть ждёт BGR
        names = [o.name for o in self.session.get_outputs()]
        out = dict(zip(names, self.session.run(None, {"input": board.transpose(2, 0, 1)[None]})))
        return decode(out, scale)

    def find(self, picture):
        """Самое крупное лицо для жеста «тсс», см. mouth()."""
        return mouth(self.every(picture))


def mouth(faces):
    """(рот x, рот y, ширина, высота, середина x, середина y) главного лица или None."""
    if not faces:
        return None
    face = faces[0]
    x, y, width, height = face["box"]
    lips = face["marks"][3:5].mean(0)
    return float(lips[0]), float(lips[1]), width, height, x + width / 2, y + height / 2


def decode(out, scale):
    found = []
    for step in (8, 16, 32):
        cells = SIDE // step
        score = np.sqrt(np.clip(out[f"cls_{step}"][0, :, 0], 0, 1) * np.clip(out[f"obj_{step}"][0, :, 0], 0, 1))
        for i in np.flatnonzero(score > SURE):
            row, column = divmod(int(i), cells)
            box = out[f"bbox_{step}"][0, i]
            marks = (out[f"kps_{step}"][0, i].reshape(5, 2) + (column, row)) * step / scale
            centre = (box[:2] + (column, row)) * step / scale
            size = np.exp(box[2:4]) * step / scale
            found.append({"box": (float(centre[0] - size[0] / 2), float(centre[1] - size[1] / 2), float(size[0]), float(size[1])),
                          "marks": marks.astype(np.float64), "score": float(score[i])})
    found.sort(key=lambda f: -f["score"])
    kept = []
    for face in found:                              # соседние клетки видят одно и то же лицо
        if all(overlap(face["box"], other["box"]) < .3 for other in kept):
            kept.append(face)
    kept.sort(key=lambda f: -f["box"][2])
    return kept


def overlap(a, b):
    """Доля пересечения двух рамок (x, y, ширина, высота)."""
    wide = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    high = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    if wide <= 0 or high <= 0:
        return 0.0
    both = wide * high
    return both / (a[2] * a[3] + b[2] * b[3] - both)


def at_lips(points, face):
    """Палец поперёк губ: указательный стоит прямо, по середине рта, костяшка под подбородком.
    Так «тсс» отличается от пальца в носу: тот входит сбоку и под углом. points — в точках кадра."""
    if face is None:
        return False
    x, y, width, height = face[:4]
    base, tip = (np.asarray(points[i], np.float64) for i in (5, 8))
    along = tip - base
    if along[1] >= 0 or abs(along[0]) > .36 * abs(along[1]):        # не больше 20° от вертикали
        return False
    if not y - .6 * height < tip[1] < y + .05 * height:             # кончик от губ до переносицы: пальцы разной длины
        return False
    if base[1] < y + .1 * height:                                   # костяшка под подбородком
        return False
    crossing = base[0] + along[0] * (y - base[1]) / along[1]        # где палец пересекает линию рта
    return abs(crossing - x) < .11 * width and abs(tip[0] - x) < .14 * width


def covers(points, face, tips):
    """Кончики пальцев tips на самих глазах, носу или рте: тут чешут и трут, а не показывают жест."""
    if face is None:
        return False
    _x, _y, width, height, cx, cy = face
    return any(abs(float(points[t][0]) - cx) < .33 * width and cy - .34 * height < float(points[t][1]) < cy + .46 * height
               for t in tips)


def touching(points, face):
    """Рука у самого лица (чешет лоб, нос, подпирает щёку), а не выставлена к камере:
    накрывает лицо и по размеру рядом с ним. Протянутая вперёд рука выглядит заметно крупнее."""
    if face is None:
        return False
    _x, _y, width, height, cx, cy = face
    points = np.asarray(points, np.float64)
    near = points[[0, 4, 5, 8, 9, 12, 16, 20]]
    inside = ((np.abs(near[:, 0] - cx) < .62 * width) & (near[:, 1] > cy - .65 * height)
              & (near[:, 1] < cy + .6 * height))
    if not inside.any():
        return False
    size = max(np.linalg.norm(points[9] - points[0]), 1.15 * np.linalg.norm(points[17] - points[5]))
    return bool(size < .64 * height)
