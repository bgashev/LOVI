"""«Стереть объект»: нейросеть LaMa дорисовывает то, что было под выделением."""
from ..lazynp import np

from .. import toolwork
from . import seamless

# OpenCV Zoo, models/inpainting_lama (Apache 2.0); адрес закреплён за коммитом
NAME = "inpainting_lama_2025jan.onnx"
URL = ("https://github.com/opencv/opencv_zoo/raw/48b10fa505aeb51fbd127fc60a5c660040e823b7/"
       "models/inpainting_lama/" + NAME)
SIZE = 92591623
SHA = "7df918ac3921d3daf0aae1d219776cf0dc4e4935f035af81841b40adcf74fdf2"
SIDE = 512
_net = None


def ready():
    return toolwork.fetched(NAME, SIZE)


def prepare(progress=lambda *_: None, cancelled=lambda: False, opener=None):
    toolwork.download(URL, NAME, SIZE, SHA, lambda s: progress(s, "Качаю нейросеть"),
                      cancelled, opener)


def run_net(image, mask):
    """image (1,3,512,512) 0..1, mask (1,1,512,512) 0/1 → картинка 0..255 (3,512,512)."""
    global _net
    if _net is None:
        _net = toolwork.open_net(NAME)
    names = [item.name for item in _net.get_inputs()]
    feed = {names[0]: image, names[1]: mask}
    if "image" in names and "mask" in names:
        feed = {"image": image, "mask": mask}
    out = _net.run(None, feed)[0][0]
    return out * 255 if float(out.max()) <= 1.5 else out


def clusters(mask, cells=96):
    """Отдельные пятна выделения (прямоугольники): каждое дорисовывается в своём окне."""
    high, wide = mask.shape
    step = max(1, max(high, wide) // cells)
    rows, cols = -(-high // step), -(-wide // step)
    pad = np.zeros((rows * step, cols * step), bool)
    pad[:high, :wide] = mask
    small = pad.reshape(rows, step, cols, step).any(axis=(1, 3))
    seen = np.zeros_like(small)
    found = []
    for y, x in zip(*np.nonzero(small)):
        if seen[y, x]:
            continue
        stack, seen[y, x] = [(y, x)], True
        top, left, bottom, right = y, x, y, x
        while stack:
            cy, cx = stack.pop()
            top, bottom = min(top, cy), max(bottom, cy)
            left, right = min(left, cx), max(right, cx)
            for ny in range(max(0, cy - 2), min(rows, cy + 3)):  # близкие пятна — вместе
                for nx in range(max(0, cx - 2), min(cols, cx + 3)):
                    if small[ny, nx] and not seen[ny, nx]:
                        seen[ny, nx] = True
                        stack.append((ny, nx))
        found.append((int(left * step), int(top * step), int(min(wide, (right + 1) * step)),
                      int(min(high, (bottom + 1) * step))))
    return found


SPOT, TOTAL = .06, .12      # больше этой доли кадра LaMa дорисовывает кашу: одно пятно и всё вместе
HUGE = "слишком большой кусок: до седьмой части кадра за раз"
HEAVY = "слишком большой кусок: выделяй мелкие предметы, до 6% кадра"


def widen(selection, size):
    """Выделение чуть шире нарисованного: иначе по контуру остаётся тень предмета."""
    from PIL import ImageFilter
    grow = max(3, round(max(size) / 400) | 1)
    grown = selection.convert("L").point(lambda v: 255 if v > 40 else 0)
    return grown.filter(ImageFilter.MaxFilter(min(grow, 15) | 1))


def too_big(mask, spot=SPOT, total=TOTAL):
    """Не великовато ли выделение для этой нейросети (у сильной свои пределы). mask — массив или «L» (белое — стереть).

    Считаем закрашенное, а не рамку вокруг: длинный провод через всё небо убирается хорошо."""
    from PIL import Image
    small = mask if isinstance(mask, Image.Image) else Image.fromarray((np.asarray(mask) > 0).astype(np.uint8) * 255, "L")
    small = small.convert("L")
    k = 480 / max(small.size)
    if k < 1:
        small = small.resize((max(1, round(small.width * k)), max(1, round(small.height * k))), Image.BILINEAR)
    data = np.asarray(small) > 40
    if data.mean() > total:
        return True
    return any(data[top:bottom, left:right].sum() > data.size * spot for left, top, right, bottom in clusters(data))


def window(box, size):
    """Квадрат вокруг пятна с запасом на окружение, насколько позволяет картинка."""
    wide, high = size
    side = max(box[2] - box[0], box[3] - box[1])
    side = int(max(side * 2.5, side + 160, SIDE))   # больше окружения — заплатка точнее по фону
    w, h = min(side, wide), min(side, high)
    left = max(0, min(wide - w, (box[0] + box[2] - w) // 2))
    top = max(0, min(high - h, (box[1] + box[3] - h) // 2))
    return left, top, left + w, top + h


def erase(picture, selection, progress=lambda *_: None, cancelled=lambda: False, run=run_net, strong=False, variant=0):
    """PIL RGB(A) + маска L (белое — стереть) → новая картинка того же размера. strong — сильной сетью."""
    from PIL import Image, ImageFilter
    from . import erasenet
    if too_big(selection, *((erasenet.SPOT, erasenet.TOTAL) if strong else (SPOT, TOTAL))):
        raise toolwork.Failed(HUGE if strong else HEAVY)
    if run is run_net:
        from .. import heavy
        from ..analysis import apart
        if heavy.outside():
            try:
                return heavy.erase(picture, selection, progress, cancelled, strong, variant)
            except apart.Unavailable:
                pass                # процесс не поднялся: считаем здесь
    alpha = picture.getchannel("A") if picture.mode == "RGBA" else None
    if strong:
        out = erasenet.erase(picture, selection, progress, cancelled, variant=variant)
        if alpha is not None:
            out = out.convert("RGBA")
            out.putalpha(alpha)
        return out
    out = picture.convert("RGB")
    grow, grown = max(3, round(max(picture.size) / 400) | 1), widen(selection, picture.size)
    boxes = clusters(np.asarray(grown) > 0)
    for i, box in enumerate(boxes):
        if cancelled():
            raise toolwork.Cancelled()
        progress(i / len(boxes), "Дорисовываю фон")
        area = window(box, out.size)
        piece, hole = out.crop(area), grown.crop(area)
        small = np.asarray(piece.resize((SIDE, SIDE), Image.LANCZOS), np.float32) / 255
        spot = np.asarray(hole.resize((SIDE, SIDE), Image.BILINEAR)) > 20
        made = run(small.transpose(2, 0, 1)[None].astype(np.float32),
                   spot[None, None].astype(np.float32))
        made = Image.fromarray(made.transpose(1, 2, 0).clip(0, 255).astype(np.uint8))
        made = made.resize(piece.size, Image.LANCZOS)
        try:   # шов прячем: цвет по краю, зерно и широкая кромка (см. seamless)
            joined = Image.fromarray(seamless.blend(np.asarray(piece), np.asarray(made),
                                                    np.asarray(hole)))
        except Exception:
            soft = hole.filter(ImageFilter.GaussianBlur(max(1.0, grow / 3)))
            joined = Image.composite(made, piece, soft)
        out.paste(joined, area[:2])
    progress(1.0, "Дорисовываю фон")
    if alpha is not None:
        out = out.convert("RGBA")
        out.putalpha(alpha)
    return out
