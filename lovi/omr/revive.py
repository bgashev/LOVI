"""«Клинер», реставрация листа: маленькая своя сеть отделяет печать от пятен, карандаша, штампов и просвечивающей изнанки.

Обучена на нотных страницах, которые мы сами состарили и испачкали (tools/revive_train.py), лежит в программе и весит
около мегабайта. Видит не яркость, а долю от яркости бумаги рядом и отдельно синеву: так тень и желтизна ей не мешают,
а чернила ручки и печать видны сразу."""
import threading
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

from .. import cores

NET = Path(__file__).with_name("revive.onnx")
LONG = 2200                                       # длинная сторона, на которой сеть училась
STRIP, EDGE, STEP = 512, 96, 8
FINE, LEAN = .935, .03                            # уверенность чистого листа; насколько менее уверенное чтение восстановленного всё же лучше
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


def sure(result):
    """Насколько сеть уверена в прочитанном: среднее по тактам."""
    bars = [share for _, share in result["bars"]]
    return sum(bars) / len(bars) if bars else 0.0


def sized(image):
    k = LONG / max(image.size)
    return image.resize((round(image.width * k), round(image.height * k)), Image.BOX if k < .5 else Image.LANCZOS if k < 1 else Image.BICUBIC)


def shares(image):
    """Снимок → (доля яркости бумаги, синева)."""
    data = np.asarray(image.convert("RGB"), np.float32)
    high, wide = data.shape[:2]
    k = max(1, max(high, wide) // 260)
    small = np.asarray(image.convert("RGB").resize((max(1, wide // k), max(1, high // k)), Image.BOX), np.float32)
    reach = max(5, small.shape[1] // 32 | 1)
    out = np.empty_like(data)
    for n in range(3):
        paper = ndimage.gaussian_filter(ndimage.maximum_filter(small[..., n], reach), reach / 2)
        out[..., n] = data[..., n] / np.maximum(np.asarray(Image.fromarray(paper).resize((wide, high), Image.BILINEAR)), 1)
    tone = np.clip(out @ np.array([.299, .587, .114], np.float32), 0, 1.3)
    return tone, np.clip(out[..., 2] - out[..., 0], -.5, .5)


def print_of(image, cancelled=lambda: False):
    """Лист → белая бумага с одной печатью (серый) и доля яркости, какой её увидела сеть. Полосами: память не растёт."""
    tone, blue = shares(sized(image))
    high, wide = tone.shape
    pad = lambda a: np.pad(a, ((EDGE, EDGE + -high % STEP), (0, -wide % STEP)), "reflect")
    whole, out = np.stack([pad(tone), pad(blue)]).astype(np.float32), np.empty((high, wide), np.float32)
    work = net()
    for y in range(0, high, STRIP):
        if cancelled():
            return None
        part = whole[:, y:min(y + STRIP + 2 * EDGE, whole.shape[1])]
        rows = min(STRIP, high - y)
        out[y:y + rows] = work.run(None, {"x": part[None]})[0][0, 0, EDGE:EDGE + rows, :wide]
    return Image.fromarray((255 * (1 - out) + .5).astype(np.uint8))
