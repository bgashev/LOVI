"""Где в кадре лист: маленькая сеть, выученная на придуманных снимках (tools/leaf).

Раньше лист искали по прямым и яркости, и рамку уводили пятно фонарика, край стола и строки. Сеть узнаёт
бумагу целиком: четыре угла, пятно листа и ответ, есть ли лист вообще. На телефоне считает та же сеть
(leaf.bin, скрипт eye в camera.html), правила проверки в decode и там одни и те же."""
import base64
import math
import threading
from pathlib import Path

import numpy as np
from PIL import Image

HOME = Path(__file__).parent
WIDE, HIGH, IN_W, IN_H = 192, 256, 168, 224         # вход сети и место кадра в нём: поля дают углам выйти за кадр
SURE = .45                                          # столько уверенности нужно худшему углу
MATCH = .84                                         # и так рамка должна совпасть с пятном листа
_net, _lock = None, threading.Lock()


def net():
    global _net
    with _lock:
        if _net is None:
            import onnxruntime
            options = onnxruntime.SessionOptions()
            options.intra_op_num_threads = 2
            _net = onnxruntime.InferenceSession(str(HOME / "leaf.onnx"), options, providers=["CPUExecutionProvider"])
    return _net


def embed(html):
    """Страница камеры с сетью внутри."""
    return html.replace(b"__LEAF__", base64.b64encode((HOME / "leaf.bin").read_bytes()))


def place(size):
    """(ширина, высота, слева, сверху) кадра во входе сети."""
    k = min(IN_W / size[0], IN_H / size[1])
    wide, high = max(1, round(size[0] * k)), max(1, round(size[1] * k))
    return wide, high, (WIDE - wide) // 2, (HIGH - high) // 2


def order(quad):
    """Углы по часовой стрелке от левого верхнего."""
    middle = quad.mean(0)
    quad = quad[np.argsort(np.arctan2(quad[:, 1] - middle[1], quad[:, 0] - middle[0]))]
    return np.roll(quad, -int(np.argmin(quad.sum(1))), 0)


def decode(maps, say):
    """(углы во входе сети или None, уверенность худшего угла, есть ли лист, влез ли)."""
    there, whole = float(say[0]) > 0, float(say[1]) > 0
    high, wide = maps.shape[1:]
    quad, sure = np.zeros((4, 2)), 1.0
    for n in range(4):
        power = np.exp(maps[n] - maps[n].max())
        total = power.sum()
        y, x = np.unravel_index(int(power.argmax()), power.shape)
        y0, x0 = max(0, y - 2), max(0, x - 2)
        near = power[y0:y + 3, x0:x + 3]
        mass = near.sum()
        quad[n] = (near.sum(0) @ np.arange(x0, x0 + near.shape[1])) / mass * 4 + 1.5, (near.sum(1) @ np.arange(y0, y0 + near.shape[0])) / mass * 4 + 1.5
        sure = min(sure, float(mass / total))
    if not there or sure < SURE or not proper(quad) or overlap(maps[4], quad) < MATCH:
        return None, sure, there, whole
    return quad, sure, there, whole


def proper(quad):
    """Выпуклый, не щепка: углы не острые, противоположные стороны сравнимы."""
    side = [quad[(i + 1) % 4] - quad[i] for i in range(4)]
    long = [math.hypot(*s) for s in side]
    if min(long) < 14 or max(long[0], long[2]) > 2.2 * min(long[0], long[2]) or max(long[1], long[3]) > 2.2 * min(long[1], long[3]):
        return False
    for i in range(4):
        a, b = side[i], side[(i + 1) % 4]
        if (a[0] * b[1] - a[1] * b[0]) / (long[i] * long[(i + 1) % 4]) < .6:
            return False
    return True


def overlap(paper, quad):
    """Насколько рамка совпала с пятном листа: два ответа сети проверяют друг друга."""
    high, wide = paper.shape
    y, x = np.mgrid[:high, :wide] * 4 + 1.5
    inside = np.ones((high, wide), bool)
    for i in range(4):
        (ax, ay), (bx, by) = quad[i], quad[(i + 1) % 4]
        inside &= (bx - ax) * (y - ay) - (by - ay) * (x - ax) >= 0
    seen = paper > 0
    # за кадром сеть бумаги не видит: сравниваем только то, что в кадре
    frame = (x >= (WIDE - IN_W) / 2) & (x < (WIDE + IN_W) / 2) & (y >= (HIGH - IN_H) / 2) & (y < (HIGH + IN_H) / 2)
    return float((inside & seen & frame).sum() / max(1, ((inside | seen) & frame).sum()))


def across(one, two):
    """Матрица перспективы: точки one → точки two."""
    rows, right = [], []
    for (x, y), (u, v) in zip(one, two):
        rows += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]
        right += [u, v]
    return np.append(np.linalg.solve(np.array(rows, float), np.array(right, float)), 1).reshape(3, 3)


def think(image):
    maps, say = net().run(None, {"x": np.asarray(image, np.float32).transpose(2, 0, 1)[None] / 255})
    return decode(maps[0], say[0])


def look(image):
    """{quad: углы в долях кадра или None, there: лист есть, whole: влез целиком, sure}."""
    side = image.width > image.height                # сеть училась на стоячем кадре
    frame = image.transpose(Image.ROTATE_90) if side else image
    wide, high, left, top = place(frame.size)
    room = Image.new("RGB", (WIDE, HIGH), (114, 114, 114))
    room.paste(frame.convert("RGB").resize((wide, high), Image.BOX, reducing_gap=None), (left, top))
    quad, sure, there, whole = think(room)
    if quad is not None:
        quad = (quad + .5 - [left, top]) / [wide, high]
        if side:                                     # обратно: повёрнутый x — это y, а y — 1−x
            quad = order(np.stack([1 - quad[:, 1], quad[:, 0]], 1))
    return {"quad": quad, "there": there, "whole": whole, "sure": sure}


def find(image):
    """Углы на снимке точнее, чем на живом кадре: нашли, вырезали с запасом и посмотрели ещё раз крупнее."""
    first = look(image)["quad"]
    if first is None:
        return None
    again = closer(image, first, 14)
    return np.clip(order(first if again is None else again), 0, 1)


def near(image, quad):
    """Лист там, где его видел живой кадр, или чуть в стороне: рука дёрнулась. None — рядом листа нет."""
    first = np.asarray(quad, float)
    for far in (34, 14):
        again = closer(image, first, far)
        if again is None:
            return None
        first = again
    return np.clip(order(first), 0, 1)


def closer(image, first, far):
    """Второй взгляд, крупнее: лист из рамки first занимает почти весь вход сети. far — на сколько точек входа рамка могла ошибиться."""
    size = np.array(image.size, float)
    pad = max(0, far - 14) * .5
    at = np.array([[24 + pad, 28 + pad], [168 - pad, 28 + pad], [168 - pad, 228 - pad], [24 + pad, 228 - pad]], float)      # сюда ляжет лист
    side = np.linalg.norm((np.roll(first, -1, 0) - first) * size, axis=1)
    if side[0] + side[2] > side[1] + side[3]:
        first = np.roll(first, 1, 0)                 # лежачий лист кладём стоя: точек на него придётся больше
    k = max(1, int(max(side) / 420))
    small = image.convert("RGB").reduce(k) if k > 1 else image.convert("RGB")
    points = first * [small.width, small.height]
    way = across(at, points)
    room = small.transform((WIDE, HIGH), Image.PERSPECTIVE, tuple(way.ravel()[:8]), Image.BICUBIC, fillcolor=(114, 114, 114))
    again = think(room)[0]
    if again is None or np.abs(again - at).max() >= far:
        return None
    back = np.c_[again + .5, np.ones(4)] @ way.T
    return back[:, :2] / back[:, 2:] / [small.width, small.height]
