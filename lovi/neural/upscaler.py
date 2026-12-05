"""Нейросети увеличения и аккуратная обработка по плиткам без швов."""
import os
import threading

import numpy as np

from .. import store, toolwork
from . import onnxbuild

_RELEASE = "https://github.com/xinntao/Real-ESRGAN/releases/download/"
_PHHOFM = "https://github.com/Phhofm/models/releases/download/"  # Philip Hofmann, CC BY 4.0
_HF = "https://huggingface.co/"
SCALE = 4  # все сети увеличивают вчетверо; ×2 получается уменьшением, ×8 — двумя проходами
LIMIT = 120_000_000  # больше стольких пикселей на выходе не делаем: не хватит памяти

MODELS = {
    "photo": dict(
        title="Фото: максимум деталей", note="кожа, ткань, пейзаж · медленно",
        credit="Real-ESRGAN x4plus", build=onnxbuild.rrdb, tile=160,
        url=_RELEASE + "v0.1.0/RealESRGAN_x4plus.pth", name="RealESRGAN_x4plus", size=67040989,
        sha="4fa0d38905f75ac06eb49a7951b426670021be3018265fd191d2125df9d682f1"),
    "fast": dict(
        title="Быстро: обычные фото", note="снимки из мессенджеров · быстрее всех",
        credit="Real-ESRGAN general x4v3", build=onnxbuild.compact, tile=256,
        url=_RELEASE + "v0.2.5.0/realesr-general-x4v3.pth", name="realesr-general-x4v3",
        size=4885111, sha="8dc7edb9ac80ccdc30c3a5dca6616509367f05fbc184ad95b731f05bece96292"),
    "art": dict(
        title="Рисунок и логотипы", note="чистые линии и заливки",
        credit="Real-ESRGAN x4plus anime 6B", build=onnxbuild.rrdb, tile=192,
        url=_RELEASE + "v0.2.2.4/RealESRGAN_x4plus_anime_6B.pth",
        name="RealESRGAN_x4plus_anime_6B", size=17938799,
        sha="f872d837d3c90ed2e05227bed711af5671a6fd1c9f7d7e91c911a61f155e99da"),
    # тяжёлые: заметно медленнее, зато больше фактуры и меньше «пластика»
    "real": dict(
        title="Реализм: чистые фото", note="камера, студия · очень тяжёлая", group="max",
        credit="4xNomos2 HQ DAT2 · CC BY 4.0", build=None, tile=128, square=True,
        url=_PHHOFM + "4xNomos2_hq_dat2/4xNomos2_hq_dat2_fp32.onnx", name="4xNomos2_hq_dat2",
        size=52855546, sha="f5b0b05f767ebc4b85431df6743f52995824eb3f965a8b9b97d94e5b896df5ca"),
    "web": dict(
        title="Реализм: сжатые фото", note="из соцсетей, с шумом · очень тяжёлая", group="max",
        credit="4xRealWebPhoto v4 DAT2 · CC BY 4.0", build=None, tile=128, square=True,
        url=_PHHOFM + "4xRealWebPhoto_v4_dat2/4xRealWebPhoto_v4_dat2_fp32_opset17.onnx",
        name="4xRealWebPhoto_v4_dat2", size=48760847, sha="a9a3a9099e0108b793556ed9cf2123a61a727bbc611dd8d93475f7144596589e"),
    "natural": dict(
        title="Натурально: фактура", note="мягче и без перешарпа · тяжёлая", group="max",
        credit="4xNomos8kSC · CC BY 4.0", build=onnxbuild.esrgan, tile=160,
        url=_PHHOFM + "4xNomos8kSC/4xNomos8kSC.pth", name="4xNomos8kSC",
        size=67076350, sha="d73b89267320411c7eb0ec7ab56ab17f1044f2408fed211588cee845bee48407"),
    "hat": dict(
        title="HAT: самая детальная", note="резко и подробно · самая медленная", group="max",
        credit="Real-HAT-GAN sharper · Apache 2.0", build=None, tile=192, square=True,
        url=_HF + "MahoCommerce/Real_HAT_GAN_sharper-ONNX/resolve/main/onnx/model.onnx",
        name="Real_HAT_GAN_sharper", size=161105121,
        sha="b3df277d8f68cf440eca120d39aa659fb08e2537a22d368646e79acfc2062db6"),
    "swin": dict(
        title="Swin2SR: бережная", note="без выдуманной фактуры · тяжёлая", group="max",
        credit="Swin2SR real-world · Apache 2.0", build=None, tile=128, square=True,
        url=_HF + "Xenova/swin2SR-realworld-sr-x4-64-bsrgan-psnr/resolve/main/onnx/model.onnx",
        name="swin2SR_realworld_x4", size=52772645,
        sha="f496dc73dcc01d778b1a12eb4c4038d6b27cd1c0b5bcd4258455ed6d7816c835"),
}
FACTORS = (2, 4, 8)
OVERLAP = 12
_lock = threading.Lock()
_open = {}  # одна открытая сеть: переключение моделей не копит память


def folder():
    return store.data_dir() / "models"


def ready(key):
    return (folder() / (MODELS[key]["name"] + ".onnx")).exists()


def prepare(key, progress=lambda *_: None, cancelled=lambda: False, opener=None):
    """Скачать веса (с проверкой отпечатка) и один раз собрать из них ONNX."""
    model = MODELS[key]
    target = folder() / (model["name"] + ".onnx")
    with _lock:
        if target.exists():
            return target
        if model["build"] is None:  # автор сам выложил готовый ONNX
            toolwork.download(model["url"], target.name, model["size"], model["sha"],
                              lambda s: progress(s, "Качаю нейросеть"), cancelled, opener)
            return target
        source = model["name"] + ".pth"
        toolwork.download(model["url"], source, model["size"], model["sha"],
                          lambda s: progress(s, "Качаю нейросеть"), cancelled, opener)
        progress(1.0, "Собираю нейросеть")
        try:
            data = model["build"](onnxbuild.read_pth(folder() / source))
            part = target.with_suffix(f".{os.getpid()}.part")
            part.write_bytes(data)
            os.replace(part, target)
        except Exception as problem:
            raise toolwork.Failed("не получилось собрать нейросеть: " + str(problem)[:100]) from None
        (folder() / source).unlink(missing_ok=True)
    return target


def session(key):
    if key not in _open:
        _open.clear()
        _open[key] = toolwork.open_net(MODELS[key]["name"] + ".onnx")
    return _open[key]


def tiles(length, size, overlap=OVERLAP):
    """Начала плиток вдоль стороны: соседние перекрываются, последняя прижата к краю."""
    if length <= size:
        return [0]
    step = size - overlap * 2
    starts = list(range(0, length - size, step))
    return starts + [length - size]


def feather(size, left, right, ramp):
    """Вес пикселей плитки вдоль стороны: к внутренним краям плавно сходит на нет."""
    weight = np.ones(size, np.float32)
    if ramp:
        slope = (np.arange(ramp, dtype=np.float32) + 1) / (ramp + 1)
        if left:
            weight[:ramp] = slope
        if right:
            weight[-ramp:] *= slope[::-1]
    return weight


def enlarge(rgb, run, tile, progress=lambda *_: None, cancelled=lambda: False, scale=SCALE,
            square=False):
    """rgb — uint8 (h, w, 3). Плитки с перекрытием складываются с плавным переходом."""
    high, wide = rgb.shape[:2]
    if square and min(high, wide) < tile:  # трансформерам нужна целая плитка: добиваем краями
        padded = np.pad(rgb, ((0, max(0, tile - high)), (0, max(0, tile - wide)), (0, 0)), "edge")
        made = enlarge(padded, run, tile, progress, cancelled, scale)
        return made[:high * scale, :wide * scale]
    tall, broad = min(tile, high), min(tile, wide)
    rows, cols = tiles(high, tall), tiles(wide, broad)
    out = np.zeros((high * scale, wide * scale, 3), np.float32)
    weight = np.zeros((high * scale, wide * scale, 1), np.float32)
    ramp, total, done = OVERLAP * scale, len(rows) * len(cols), 0
    for y in rows:
        for x in cols:
            if cancelled():
                raise toolwork.Cancelled()
            piece = rgb[y:y + tall, x:x + broad].astype(np.float32).transpose(2, 0, 1)[None] / 255
            made = np.clip(run(piece)[0].transpose(1, 2, 0), 0, 1)
            # по самому краю плитки сеть видит меньше контекста: этот кант почти не берём
            wy = feather(tall * scale, y > 0, y + tall < high, ramp)
            wx = feather(broad * scale, x > 0, x + broad < wide, ramp)
            mix = (wy[:, None] * wx[None, :])[..., None]
            where = (slice(y * scale, (y + tall) * scale), slice(x * scale, (x + broad) * scale))
            out[where] += made * mix
            weight[where] += mix
            done += 1
            progress(done / total)
    out /= weight
    return (out * 255 + .5).astype(np.uint8)


def run_net(key):
    net = session(key)
    name = net.get_inputs()[0].name
    return lambda piece: net.run(None, {name: piece})[0]


def plan(size, factor):
    """Что пропускать через сеть: ×8 — это ×4 по картинке, увеличенной первым проходом вдвое."""
    wide, high = size
    return [(wide, high), (wide * 2, high * 2)] if factor == 8 else [(wide, high)]


def upscale(image, key, factor, progress=lambda *_: None, cancelled=lambda: False):
    """PIL-картинка → увеличенная в factor раз (2, 4 или 8). Прозрачность сохраняется."""
    from PIL import Image
    if image.width * image.height * factor * factor > LIMIT or \
            image.width * image.height * SCALE * SCALE > LIMIT * 2:
        raise toolwork.Failed("картинка слишком большая для такого увеличения")
    alpha = image.getchannel("A") if "A" in image.getbands() else None
    rgb = np.asarray(image.convert("RGB"))
    run, tile = run_net(key), MODELS[key]["tile"]
    square = MODELS[key].get("square", False)
    first = .2 if factor == 8 else 1.0  # второй проход идёт по вчетверо большей площади
    made = Image.fromarray(enlarge(rgb, run, tile, lambda s: progress(s * first), cancelled,
                                   square=square))
    if factor == 8:
        half = made.resize((image.width * 2, image.height * 2), Image.LANCZOS)
        made = Image.fromarray(enlarge(np.asarray(half), run, tile,
                                       lambda s: progress(first + s * (1 - first)), cancelled,
                                       square=square))
    size = (image.width * factor, image.height * factor)
    if made.size != size:
        made = made.resize(size, Image.LANCZOS)
    if alpha is not None:
        made = made.convert("RGBA")
        made.putalpha(alpha.resize(size, Image.LANCZOS))
    return made
