"""Узнаёт хозяина: сеть SFace (OpenCV Zoo, Apache 2.0) превращает лицо в 128 чисел, похожие лица дают
похожие числа. Хранятся только числа, снимки нигде не остаются. Это удобство, а не пароль."""
from pathlib import Path

import numpy as np
from PIL import Image

MODEL = Path(__file__).with_name("sface.onnx")
SIZE = 128
SAME, OTHER = .36, .28          # похожесть выше первой: это он; ниже второй: чужой; между: как было
# где должны лечь глаза, нос и уголки рта на картинке 112×112, по которой учили сеть
PLACES = np.array([(38.2946, 51.6963), (73.5318, 51.5014), (56.0252, 71.7366), (41.5493, 92.3655),
                   (70.7299, 92.2041)], np.float64)


def fit(marks, places=PLACES):
    """Поворот, масштаб и сдвиг, переносящие пять точек лица на свои места: (a, b, tx, ty)."""
    rows = []
    for x, y in marks:
        rows.append((x, -y, 1, 0))
        rows.append((y, x, 0, 1))
    found = np.linalg.lstsq(np.array(rows, np.float64), np.asarray(places, np.float64).reshape(-1), rcond=None)[0]
    return tuple(float(v) for v in found)


def crop(picture, marks):
    """Выровненное лицо 112×112: глаза на одной линии и на своих местах."""
    a, b, tx, ty = fit(marks)
    back = np.linalg.inv(np.array([[a, -b, tx], [b, a, ty], [0, 0, 1]]))       # PIL спрашивает обратное
    return picture.transform((112, 112), Image.AFFINE, tuple(back[:2].reshape(-1)), Image.BILINEAR)


def like(one, two):
    """Похожесть двух наборов чисел: 1 — тот же снимок."""
    one, two = np.asarray(one, np.float64), np.asarray(two, np.float64)
    size = float(np.linalg.norm(one) * np.linalg.norm(two))
    return float(one @ two) / size if size else 0.0


def average(vectors):
    total = np.sum([np.asarray(v) / (np.linalg.norm(v) or 1) for v in vectors], axis=0)
    return [round(float(v), 5) for v in total / (np.linalg.norm(total) or 1)]


class Numbers:
    """Лицо → 128 чисел."""

    def __init__(self):
        import onnxruntime
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = 2
        options.log_severity_level = 3          # сеть сжатая, про это onnxruntime ворчит сотней строк
        self.session = onnxruntime.InferenceSession(str(MODEL), options, providers=["CPUExecutionProvider"])

    def of(self, picture, marks):
        face = np.asarray(crop(picture, marks).convert("RGB"), np.float32).transpose(2, 0, 1)[None]
        return self.session.run(None, {self.session.get_inputs()[0].name: face})[0][0]
