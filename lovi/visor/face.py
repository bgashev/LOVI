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
        found = tuple(float(v) / scale for v in (mouth[0], mouth[1], math.exp(box[2]) * step, math.exp(box[3]) * step))
    return found


def at_lips(points, face):
    """Палец поперёк губ: указательный стоит вертикально и проходит через рот. points — в точках кадра."""
    if face is None:
        return False
    x, y, width, height = face
    mouth = np.array((x, y))
    base, joint, tip = (np.asarray(points[i], np.float64) for i in (5, 6, 8))
    along = tip - base
    if along[1] > 0 or abs(along[0]) > .6 * abs(along[1]):      # палец не вверх
        return False
    if tip[1] > y + .06 * height:                               # кончик ниже рта
        return False
    part = tip - joint
    share = min(max(float(np.dot(mouth - joint, part) / max(np.dot(part, part), 1e-6)), 0.0), 1.0)
    return float(np.linalg.norm(mouth - (joint + part * share))) < .24 * width
