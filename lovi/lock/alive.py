"""Не экран и не распечатка ли перед камерой. Две маленькие сети MiniFASNet из Silent-Face-Anti-Spoofing
(Minivision, Apache 2.0), переведённые в ONNX. Смотрят на один кадр вокруг лица, ничего делать не просят.
Ошибаться может в обе стороны, поэтому это одна из проверок замка, а не единственная. Кадры никуда не уходят."""
from pathlib import Path

import numpy as np

SIDE = 80
NETS = (("live27.onnx", 2.7), ("live40.onnx", 4.0))      # сеть и во сколько раз вырез шире лица
DARK = 60                                                # средняя яркость лица, ниже которой сеть путается


def cut(rgb, box, scale):
    """Вырез вокруг лица 80×80 в BGR, как при обучении: не выходит за кадр и тянется без сглаживания."""
    high, wide = rgb.shape[:2]
    x, y, box_w, box_h = box
    scale = min((high - 1) / box_h, (wide - 1) / box_w, scale)
    new_w, new_h = box_w * scale, box_h * scale
    left = min(max(x + box_w / 2 - new_w / 2, 0), wide - 1 - new_w)
    top = min(max(y + box_h / 2 - new_h / 2, 0), high - 1 - new_h)
    part = rgb[int(top):int(top + new_h) + 1, int(left):int(left + new_w) + 1, ::-1].astype(np.float32)
    rows, columns = part.shape[:2]
    ys = np.clip((np.arange(SIDE) + .5) * rows / SIDE - .5, 0, rows - 1)
    xs = np.clip((np.arange(SIDE) + .5) * columns / SIDE - .5, 0, columns - 1)
    y0, x0 = ys.astype(int), xs.astype(int)
    y1, x1 = np.minimum(y0 + 1, rows - 1), np.minimum(x0 + 1, columns - 1)
    fy, fx = (ys - y0)[:, None, None], (xs - x0)[None, :, None]
    above = part[y0][:, x0] * (1 - fx) + part[y0][:, x1] * fx
    below = part[y1][:, x0] * (1 - fx) + part[y1][:, x1] * fx
    return np.rint(above * (1 - fy) + below * fy).transpose(2, 0, 1)[None].astype(np.float32)


def dark(rgb, box):
    x, y, wide, high = (int(v) for v in box)
    face = rgb[max(y, 0):y + high, max(x, 0):x + wide]
    return face.size > 0 and float(face.mean()) < DARK


class Alive:
    def __init__(self):
        import onnxruntime
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = 2
        self.nets = [(onnxruntime.InferenceSession(str(Path(__file__).with_name(name)), options,
                                                   providers=["CPUExecutionProvider"]), scale)
                     for name, scale in NETS]

    def score(self, picture, box):
        """(насколько это живое лицо от 0 до 1, темно ли). picture — кадр RGB, box — рамка лица."""
        rgb = np.asarray(picture)
        total = 0.0
        for net, scale in self.nets:
            out = net.run(None, {"face": cut(rgb, box, scale)})[0][0]
            odds = np.exp(out - out.max())
            total += float(odds[1] / odds.sum())        # второй ответ сети — «живое лицо»
        return total / len(self.nets), dark(rgb, box)
