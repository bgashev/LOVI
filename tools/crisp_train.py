"""Учит крошечную сеть чёткости для «Сканера» (lovi/scan/crisp.onnx) и записывает её в ONNX.

Данные придумываем сами: печатный текст разными шрифтами, таблицы, росчерки, печати и картинки. Чистую
страницу портим так, как это делает камера: размытие, дрожь руки, шум, сжатие, нехватка точек. Сеть учится
возвращать чистую. Запуск: python tools/crisp_train.py <папка> [минут]; нужны jax, optax, onnx, opencv."""
import glob
import math
import os
import subprocess
import sys
import time

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

WIDE, DEEP = 32, 9
RNG = np.random.default_rng(11)
LETTERS = "абвгдежзийклмнопрстуфхцчшщъыьэюяәғқңөұүһі"
LATIN = "abcdefghijklmnopqrstuvwxyz"


def fonts():
    listed = subprocess.run(["fc-list", ":lang=ru", "file"], capture_output=True, text=True).stdout.splitlines()
    own = glob.glob("lovi/fonts/*.ttf")
    return own + [x.split(":")[0].strip() for x in listed if x.split(":")[0].strip().endswith((".ttf", ".otf"))]


def word():
    r = RNG.random()
    if r < .15:
        return "".join(str(RNG.integers(10)) for _ in range(RNG.integers(1, 7))) + str(RNG.choice(["", ",", ".", "%", " ₸", "/12"]))
    said = "".join(RNG.choice(list(LETTERS if r < .75 else LATIN), RNG.integers(1, 11)))
    return (said.capitalize() if RNG.random() < .2 else said.upper() if RNG.random() < .06 else said) + str(
        RNG.choice(["", "", "", ",", ".", ":", ";", "-", "»", ")"]))


def canvas(faces, pictures, side=768):
    """Чистая страница: 1 — бумага, 0 — чернила."""
    page = Image.new("L", (side, side), 255)
    draw = ImageDraw.Draw(page)
    y = int(RNG.integers(-20, 10))
    while y < side:
        kind = RNG.random()
        if kind < .10 and pictures:
            shot = pictures[RNG.integers(len(pictures))]
            w, h = int(RNG.integers(180, 620)), int(RNG.integers(120, 360))
            a, b = int(RNG.integers(0, max(1, shot.width - w))), int(RNG.integers(0, max(1, shot.height - h)))
            page.paste(shot.crop((a, b, a + w, b + h)), (int(RNG.integers(-60, side - 200)), y))
            y += h + 14
        elif kind < .18:
            x, ink = int(RNG.integers(0, side // 2)), int(RNG.integers(0, 130))
            for _ in range(int(RNG.integers(1, 4))):
                draw.line((0 if RNG.random() < .7 else x, y, side, y), fill=ink, width=int(RNG.integers(1, 5)))
                y += int(RNG.integers(6, 46))
        elif kind < .26:                # росчерк ручкой или карандашом
            t = np.linspace(0, 1, 160)
            wave = [sum(RNG.normal(0, 1 / (k + 1)) * np.sin(2 * math.pi * k * t * RNG.uniform(.6, 2) + RNG.uniform(0, 6)) for k in range(1, 6)) for _ in "xy"]
            x0, long, high = RNG.uniform(0, side * .5), RNG.uniform(120, 420), RNG.uniform(10, 40)
            points = [(x0 + long * a + 14 * b, y + 45 + high * c) for a, b, c in zip(t, *wave)]
            draw.line(points, fill=int(RNG.integers(20, 180)), width=int(RNG.integers(2, 6)), joint="curve")
            y += 100
        elif kind < .31:
            r = int(RNG.integers(40, 110))
            x = int(RNG.integers(r, side - r))
            draw.ellipse((x - r, y, x + r, y + 2 * r), outline=int(RNG.integers(30, 170)), width=int(RNG.integers(2, 9)))
            y += int(r * .8)
        else:
            size = int(np.exp(RNG.uniform(math.log(13), math.log(64))))
            try:
                face = ImageFont.truetype(str(RNG.choice(faces)), size)
            except OSError:
                continue
            ink, back = int(RNG.integers(0, 120) if RNG.random() < .8 else RNG.integers(120, 205)), None
            if RNG.random() < .07:
                back, ink = int(RNG.integers(20, 210)), 255 if RNG.random() < .7 else 0
            for _ in range(int(RNG.integers(1, 5))):
                line, x = " ".join(word() for _ in range(26)), int(RNG.integers(-40, 40))
                if back is not None:
                    draw.rectangle((0, y, side, y + size * 1.35), fill=back)
                try:
                    draw.text((x, y), line, font=face, fill=ink)
                except (OSError, ValueError):
                    break
                y += int(size * RNG.uniform(1.18, 1.5))
            y += int(RNG.integers(2, 20))
    return np.asarray(page)


def spoil(clean):
    """Как это увидела бы камера."""
    x = clean.astype(np.float32) / 255
    h, w = x.shape
    if RNG.random() < .55:              # точек не хватило: лист сняли издалека
        k = RNG.uniform(.42, .95)
        x = cv2.resize(cv2.resize(x, (max(8, int(w * k)), max(8, int(h * k))), interpolation=cv2.INTER_AREA), (w, h), interpolation=cv2.INTER_CUBIC)
    s = RNG.uniform(.25, 2.3)
    x = cv2.GaussianBlur(x, (0, 0), s, sigmaY=s * RNG.uniform(.7, 1.4))
    if RNG.random() < .25:              # рука дрогнула
        long, turn = int(RNG.integers(3, 8)), RNG.uniform(0, math.pi)
        kernel = np.zeros((9, 9), np.float32)
        for t in np.linspace(-long / 2, long / 2, 30):
            kernel[int(round(4 + t * math.sin(turn))), int(round(4 + t * math.cos(turn)))] = 1
        x = cv2.filter2D(x, -1, kernel / kernel.sum())
    noise = RNG.normal(0, 1, x.shape).astype(np.float32)
    if RNG.random() < .6:
        noise = cv2.GaussianBlur(noise, (0, 0), RNG.uniform(.5, 1.1))
        noise /= noise.std()
    x = x + noise * RNG.uniform(0, .045)
    if RNG.random() < .4:               # телефон уже подчеркнул края сам
        x = x + (x - cv2.GaussianBlur(x, (0, 0), 1.6)) * RNG.uniform(.2, .8)
    x = np.clip(x * RNG.uniform(.94, 1.03), 0, 1)
    if RNG.random() < .7:
        done, data = cv2.imencode(".jpg", (x * 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, int(RNG.integers(50, 96))])
        x = cv2.imdecode(data, 0).astype(np.float32) / 255
    return x


def batches(pages, count, side):
    while True:
        a, b = [], []
        for _ in range(count):
            page = pages[RNG.integers(len(pages))]
            pad = side + 24
            y, x = RNG.integers(0, page.shape[0] - pad), RNG.integers(0, page.shape[1] - pad)
            clean = page[y:y + pad, x:x + pad]
            if RNG.random() < .3:
                clean = 255 - ((255 - clean.astype(np.float32)) * RNG.uniform(.35, 1)).astype(np.uint8)
            if RNG.random() < .3:
                clean = np.rot90(clean).copy()
            a.append(spoil(clean)[12:-12, 12:-12])
            b.append(clean[12:-12, 12:-12].astype(np.float32) / 255)
        yield np.stack(a)[..., None], np.stack(b)[..., None]


def start():
    sizes = [4] + [WIDE] * (DEEP - 1) + [4]
    return [(RNG.normal(0, math.sqrt(2 / (9 * a)) * (.05 if n == DEEP - 1 else 1), (3, 3, a, b)).astype(np.float32), np.zeros(b, np.float32))
            for n, (a, b) in enumerate(zip(sizes, sizes[1:]))]


def net(weights, x):
    import jax
    import jax.numpy as jnp
    n, h, w, _ = x.shape
    y = x.reshape(n, h // 2, 2, w // 2, 2).transpose(0, 1, 3, 2, 4).reshape(n, h // 2, w // 2, 4) - .5
    first = None
    for i, (k, b) in enumerate(weights):
        y = jax.lax.conv_general_dilated(y, k, (1, 1), "SAME", dimension_numbers=("NHWC", "HWIO", "NHWC")) + b
        if i < DEEP - 1:
            y = jnp.where(y > 0, y, .1 * y)
            if i == 0:
                first = y
            elif i == DEEP - 2:
                y = y + first
    y = y.reshape(n, h // 2, w // 2, 2, 2).transpose(0, 1, 3, 2, 4).reshape(n, h, w, 1)
    return x + y


def save(weights, path):
    """ONNX руками: вход и выход — (1, 1, H, W), чётные стороны."""
    import onnx
    from onnx import TensorProto as P, helper as H, numpy_helper as N
    nodes, store = [H.make_node("SpaceToDepth", ["x"], ["s"], blocksize=2), H.make_node("Sub", ["s", "half"], ["y0"])], [
        N.from_array(np.array(.5, np.float32), "half")]
    last = "y0"
    for i, (k, b) in enumerate(weights):
        store += [N.from_array(np.asarray(k, np.float32).transpose(3, 2, 0, 1).copy(), f"k{i}"), N.from_array(np.asarray(b, np.float32), f"b{i}")]
        nodes.append(H.make_node("Conv", [last, f"k{i}", f"b{i}"], [f"c{i}"], pads=[1, 1, 1, 1], kernel_shape=[3, 3]))
        last = f"c{i}"
        if i < DEEP - 1:
            nodes.append(H.make_node("LeakyRelu", [last], [f"r{i}"], alpha=.1))
            last = f"r{i}"
            if i == DEEP - 2:
                nodes.append(H.make_node("Add", [last, "r0"], ["sum"]))
                last = "sum"
    nodes += [H.make_node("DepthToSpace", [last], ["d"], blocksize=2, mode="DCR"), H.make_node("Add", ["x", "d"], ["out"])]
    shape = [1, 1, "h", "w"]
    graph = H.make_graph(nodes, "crisp", [H.make_tensor_value_info("x", P.FLOAT, shape)], [H.make_tensor_value_info("out", P.FLOAT, shape)], store)
    model = H.make_model(graph, opset_imports=[H.make_opsetid("", 17)], producer_name="LOVI Studio")
    model.ir_version = 9
    onnx.checker.check_model(model)
    onnx.save(model, path)


def main(home, minutes):
    import jax
    import jax.numpy as jnp
    import optax
    os.makedirs(home, exist_ok=True)
    kept = os.path.join(home, "pages.npy")
    if os.path.exists(kept):
        pages = np.load(kept)
    else:
        pictures = []
        try:
            from skimage import data
            for name in ("astronaut", "coffee", "chelsea", "camera", "rocket", "coins", "brick", "grass", "gravel", "clock"):
                try:
                    pictures.append(Image.fromarray(getattr(data, name)()).convert("L").resize((900, 700)))
                except Exception:
                    continue
        except ImportError:
            pass
        faces = fonts()
        pages = np.stack([canvas(faces, pictures) for _ in range(420)])
        np.save(kept, pages)
        print("страниц", len(pages), "шрифтов", len(faces), "картинок", len(pictures), flush=True)
    weights, steps, began = start(), 0, time.time()
    spare = os.path.join(home, "weights.npz")
    if os.path.exists(spare):
        old = np.load(spare)
        weights = [(old[f"k{i}"], old[f"b{i}"]) for i in range(DEEP)]
    rate = lambda share: 2.4e-3 * (.02 + .98 * .5 * (1 + math.cos(math.pi * min(1, share))))
    tool = optax.inject_hyperparams(optax.adam)(learning_rate=2.4e-3)
    state = tool.init(weights)

    def loss(weights, x, y):
        out = net(weights, x)
        edge = lambda v: (v[:, 1:] - v[:, :-1], v[:, :, 1:] - v[:, :, :-1])
        return jnp.abs(out - y).mean() + .8 * sum(jnp.abs(a - b).mean() for a, b in zip(edge(out), edge(y)))

    @jax.jit
    def turn(weights, state, x, y):
        cost, grads = jax.value_and_grad(loss)(weights, x, y)
        moves, state = tool.update(grads, state)
        return optax.apply_updates(weights, moves), state, cost

    mean = None
    for x, y in batches(pages, 12, 96):
        share = (time.time() - began) / (minutes * 60)
        if share >= 1:
            break
        state.hyperparams["learning_rate"] = jnp.asarray(rate(share), jnp.float32)
        weights, state, cost = turn(weights, state, x, y)
        mean = float(cost) if mean is None else mean * .99 + .01 * float(cost)
        steps += 1
        if steps % 500 == 0:
            print(steps, round(mean, 5), f"{share:.0%}", flush=True)
            np.savez(spare, **{f"{n}{i}": np.asarray(v) for i, pair in enumerate(weights) for n, v in zip("kb", pair)})
            save(weights, os.path.join(home, "crisp.onnx"))
    save(weights, os.path.join(home, "crisp.onnx"))
    x, _ = next(batches(pages, 1, 96))
    import onnxruntime
    other = onnxruntime.InferenceSession(os.path.join(home, "crisp.onnx"), providers=["CPUExecutionProvider"]).run(None, {"x": x.transpose(0, 3, 1, 2)})[0]
    print("расхождение ONNX", float(np.abs(other.transpose(0, 2, 3, 1) - np.asarray(net(weights, x))).max()), "шагов", steps)


if __name__ == "__main__":
    main(sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 40)
