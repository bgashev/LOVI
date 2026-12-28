"""Маленькая сеть чёткости: возвращает буквам края, которые съели камера, дрожь руки и сжатие.

Своя, обучена на документах (tools/crisp_train.py), лежит в программе и весит треть мегабайта. Работает с
яркостью листа, где тени уже убраны, поэтому на любой бумаге видит одно и то же."""
import threading
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

from .. import cores

NET = Path(__file__).with_name("crisp.onnx")
TILE, EDGE = 640, 24
SOFT, CLEAR = .41, .48       # крутизна края букв: ниже первой сеть молчит, выше второй работает в полную силу
_lock = threading.Lock()
_net = None


def net():
    global _net
    with _lock:
        if _net is None:
            import onnxruntime
            options = onnxruntime.SessionOptions()
            options.log_severity_level = 3
            options.add_session_config_entry("session.intra_op.allow_spinning", "0")
            options.intra_op_num_threads = cores.calm()
            _net = onnxruntime.InferenceSession(str(NET), options, providers=["CPUExecutionProvider"])
        return _net


def sharpen(tone, cancelled=lambda: False):
    """Яркость листа (0…1, 1 — бумага) → она же чётче. Полосами: память не растёт вместе с листом."""
    work = net()
    high, wide = tone.shape
    whole = np.pad(np.clip(tone, 0, 1.1).astype(np.float32), ((EDGE, EDGE + high % 2), (EDGE, EDGE + wide % 2)), "reflect")
    out = np.empty_like(tone, np.float32)
    for y in range(0, high, TILE):
        if cancelled():
            return tone
        part = whole[y:min(y + TILE + 2 * EDGE, whole.shape[0])]
        part = part[:part.shape[0] // 2 * 2]
        made = work.run(None, {"x": part[None, None]})[0][0, 0]
        rows = min(TILE, high - y)
        out[y:y + rows] = made[EDGE:EDGE + rows, EDGE:EDGE + wide]
    share = trust(tone)
    return tone + (out - tone) * share


def trust(tone):
    """Где сети можно верить (0…1). На смазанном месте она начала бы угадывать буквы, и «е» могла стать «о»:
    в документе это хуже мути, поэтому там её правка плавно сходит на нет."""
    high, wide = tone.shape
    k = max(1, max(high, wide) / 1100)
    small = np.asarray(Image.fromarray(tone.astype(np.float32)).resize((max(8, round(wide / k)), max(8, round(high / k))), Image.BOX))
    steep = np.hypot(ndimage.sobel(small, 0), ndimage.sobel(small, 1)) / 8
    rows, cols = max(1, small.shape[0] // 60), max(1, small.shape[1] // 60)
    marks, seen = np.zeros((rows, cols), np.float32), np.zeros((rows, cols), np.float32)
    for r in range(rows):
        for c in range(cols):
            box = np.s_[small.shape[0] * r // rows:small.shape[0] * (r + 1) // rows, small.shape[1] * c // cols:small.shape[1] * (c + 1) // cols]
            light, ink = np.percentile(small[box], 95), np.percentile(small[box], 2)
            if light - ink > .16:
                marks[r, c], seen[r, c] = np.percentile(steep[box], 99) / (light - ink), 1
    if not seen.any():
        return np.float32(1)
    near = ndimage.gaussian_filter(seen, 1.2) + 1e-4          # пустым клеткам — мнение соседей
    marks = ndimage.gaussian_filter(marks * seen, 1.2) / near
    share = np.clip((marks - SOFT) / (CLEAR - SOFT), 0, 1).astype(np.float32)
    return np.asarray(Image.fromarray(share).resize((wide, high), Image.BILINEAR))
