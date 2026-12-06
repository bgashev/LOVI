"""Генеративная заливка и расширение кадра: stable-diffusion.cpp (тот же движок, что рисует
картинки в LOVI AI) дорисовывает выделенное по описанию, остальной кадр остаётся нетронутым.

Работаем не по всему фото, а по окну вокруг выделения: так у модели хватает пикселей на деталь,
а большое фото не тормозит. Готовый кусок возвращается на место с мягкой кромкой."""
import os
import shutil
import subprocess
import tempfile

import numpy as np
from PIL import Image, ImageFilter

from .llm import media
from .toolwork import Failed

ORDER = ("zimage", "flux2k", "zimage-full", "sd15")   # что выбирает «Авто»: лучшая из скачанных
SHORT = {"zimage": "Z-Image Turbo", "flux2k": "FLUX.2 klein", "zimage-full": "Z-Image",
         "sd15": "SD 1.5"}
BACKGROUND = ("empty natural background that seamlessly continues the surrounding scene, "
              "same light and texture, no people, no objects, no text")
CONTINUE = "seamless natural continuation of the scene, same light, colors and perspective"
NEGATIVE = "blurry, low quality, deformed, text, watermark, frame, border"
LOW, HIGH = .25, 4.0    # во сколько раз можно менять окно до размера модели


def installed(store):
    """Скачанные модели картинок, лучшие первыми."""
    have = [m for m in media.IMAGE if store.path(m["key"])]
    rank = {key: i for i, key in enumerate(ORDER)}
    return sorted(have, key=lambda m: rank.get(m["key"], 99))


def choose(store, key="auto"):
    """Модель по ключу или лучшая скачанная («auto»). None, если подходящей нет."""
    have = installed(store)
    if key != "auto":
        found = next((m for m in have if m["key"] == key), None)
        if found:
            return found
    return have[0] if have else None


def window(box, size, minimum=640):
    """Окно вокруг выделения с запасом контекста, не выходящее за кадр."""
    wide, high = size
    x0, y0, x1, y1 = box
    reach = max(x1 - x0, y1 - y0)
    half = max(minimum // 2, int(reach * .5 + max(reach * .7, 96)))
    cw, ch = min(wide, half * 2), min(high, half * 2)
    left = max(0, min(wide - cw, (x0 + x1) // 2 - cw // 2))
    top = max(0, min(high - ch, (y0 + y1) // 2 - ch // 2))
    return left, top, left + cw, top + ch


def _grow(mask, amount):
    amount = max(1, int(amount)) * 2 + 1
    return mask.filter(ImageFilter.MaxFilter(min(amount, 31)))


def fill(store, model, picture, selection, prompt, progress, cancelled, popen=subprocess.Popen,
         seed=-1, whole=False):
    """picture (PIL) + selection (L, белое — дорисовать) → картинка того же размера.
    whole=True берёт кадр целиком (расширение)."""
    problem = media.engine_problem()
    if problem:
        raise Failed(problem[0].upper() + problem[1:])
    if media.forbidden(prompt):
        raise Failed(media.FORBIDDEN)
    alpha = picture.getchannel("A") if picture.mode == "RGBA" else None
    rgb = picture.convert("RGB")
    hole_full = selection.convert("L").resize(rgb.size, Image.BILINEAR).point(
        lambda v: 255 if v > 40 else 0)
    box = hole_full.getbbox()
    if not box:
        raise Failed("ничего не выделено")
    area = (0, 0, *rgb.size) if whole else window(box, rgb.size)
    piece, hole = rgb.crop(area), hole_full.crop(area)
    k = max(LOW, min(HIGH, model["side"] / max(piece.size)))
    w = max(64, round(piece.width * k / 64) * 64)
    h = max(64, round(piece.height * k / 64) * 64)
    work = piece.resize((w, h), Image.LANCZOS)
    cover = _grow(hole.resize((w, h), Image.NEAREST), max(2, w // 96))
    temp = tempfile.mkdtemp(prefix="lovi-fill-")
    try:
        init, mask, out = (os.path.join(temp, name) for name in ("init.png", "mask.png", "out.png"))
        work.save(init)
        cover.save(mask)
        files = media.model_files(store, model["key"])
        line = [media.engine_path(), *model["args"]]
        for _, path, flag in model["parts"]:
            line += [flag, files[path.rsplit("/", 1)[-1]]]
        line += ["-i", init, "--mask", mask, "--strength", "1.0", "-p", prompt,
                 "-W", str(w), "-H", str(h), "--seed", str(seed), "-o", out,
                 "--offload-to-cpu", "--vae-tiling", "--diffusion-fa"]
        if model["key"] == "sd15":
            line += ["-n", NEGATIVE]
        media.run_engine(line, progress, cancelled, popen)
        if not os.path.isfile(out):
            raise Failed("движок закончил, но картинки нет")
        made = Image.open(out).convert("RGB").resize(piece.size, Image.LANCZOS)
    finally:
        shutil.rmtree(temp, ignore_errors=True)
    # только мягкая кромка: подгонять цвет под окружение нельзя, иначе «красный мяч» станет
    # цвета фона. Шов модель сама держит, потому что окружение ей показано целиком.
    soft = hole.filter(ImageFilter.GaussianBlur(max(1.5, piece.width / 250)))
    joined = Image.composite(made, piece, soft)
    result = rgb.copy()
    result.paste(joined, area[:2])
    if alpha is not None:
        result = result.convert("RGBA")
        result.putalpha(alpha)
    return result


def expand(store, model, picture, sides, prompt, progress, cancelled, popen=subprocess.Popen,
           seed=-1):
    """Расширить кадр: sides = (слева, сверху, справа, снизу) в пикселях. Новая кайма
    сначала заполняется отражением края, потом модель дорисовывает её по смыслу."""
    left, top, right, bottom = (max(0, int(v)) for v in sides)
    if not (left or top or right or bottom):
        raise Failed("не указано, куда расширять")
    alpha = picture.getchannel("A") if picture.mode == "RGBA" else None
    rgb = picture.convert("RGB")
    wide, high = rgb.size
    if (wide + left + right) * (high + top + bottom) > 40_000_000:
        raise Failed("кадр получится слишком большим: расширь поменьше")
    array = np.asarray(rgb)
    pads = ((top, bottom), (left, right), (0, 0))
    try:
        base = np.pad(array, pads, mode="reflect")
    except ValueError:   # край шире самой картинки: отражать нечего
        base = np.pad(array, pads, mode="edge")
    canvas = Image.fromarray(base)
    canvas = canvas.filter(ImageFilter.GaussianBlur(max(2, max(left, top, right, bottom) // 40)))
    canvas.paste(rgb, (left, top))   # свою часть кадра держим чёткой
    hole = Image.new("L", canvas.size, 255)
    over = max(8, min(wide, high) // 40)   # небольшой захлёст на старый кадр, чтобы шва не было
    known = (left + (over if left else 0), top + (over if top else 0),
             left + wide - (over if right else 0), top + high - (over if bottom else 0))
    hole.paste(0, known)
    grown = fill(store, model, canvas, hole, prompt or CONTINUE, progress, cancelled, popen, seed,
                 whole=True)
    if alpha is not None:
        full = Image.new("L", grown.size, 255)
        full.paste(alpha, (left, top))
        grown = grown.convert("RGBA")
        grown.putalpha(full)
    return grown
