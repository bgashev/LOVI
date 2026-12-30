"""Где рот: маленькая сеть YuNet (OpenCV Zoo, MIT) на onnxruntime. Нужна жесту «тсс»,
чтобы отличить палец у губ от пальца, которым ведут курсор. Кадры никуда не уходят."""
import math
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

    def find(self, picture):
        """Самое уверенное лицо: (рот x, рот y, ширина лица, высота лица) в точках кадра или None."""
        scale = SIDE / max(picture.size)
        small = picture.resize((round(picture.width * scale), round(picture.height * scale)), Image.BILINEAR)
        board = np.zeros((SIDE, SIDE, 3), np.float32)
        board[:small.height, :small.width] = np.asarray(small, np.float32)[:, :, ::-1]      # сеть ждёт BGR
        names = [o.name for o in self.session.get_outputs()]
        out = dict(zip(names, self.session.run(None, {"input": board.transpose(2, 0, 1)[None]})))
        return decode(out, scale)


def decode(out, scale):
    best, found = SURE, None
    for step in (8, 16, 32):
        cells = SIDE // step
        score = np.sqrt(np.clip(out[f"cls_{step}"][0, :, 0], 0, 1) * np.clip(out[f"obj_{step}"][0, :, 0], 0, 1))
        i = int(score.argmax())
        if score[i] <= best:
            continue
        best = float(score[i])
        row, column = divmod(i, cells)
        box, marks = out[f"bbox_{step}"][0, i], out[f"kps_{step}"][0, i].reshape(5, 2)
        corners = (marks[3:5] + (column, row)) * step                                       # уголки рта
        mouth = corners.mean(0)
        centre = (box[:2] + (column, row)) * step
        found = tuple(float(v) / scale for v in (mouth[0], mouth[1], math.exp(box[2]) * step, math.exp(box[3]) * step,
                                                 centre[0], centre[1]))
    return found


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
    if not y - .3 * height < tip[1] < y + .05 * height:             # кончик между губами и кончиком носа
        return False
    if base[1] < y + .1 * height:                                   # костяшка под подбородком
        return False
    crossing = base[0] + along[0] * (y - base[1]) / along[1]        # где палец пересекает линию рта
    return abs(crossing - x) < .11 * width and abs(tip[0] - x) < .14 * width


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
    return bool(size < .56 * height)
