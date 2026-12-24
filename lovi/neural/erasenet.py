"""«Сильное удаление»: PowerPaint на Stable Diffusion 1.5, ускоренная до шести шагов (LCM).

Маленькая LaMa размазывает фон и не берёт большое. Эта сеть рисует фон заново: дерево, плитку, блики.
Чтобы вместо стёртого не вырос новый предмет, первые шаги ей нельзя смотреть внутрь дыры.

Веса качаются у авторов и раскладываются на месте, графы лежат рядом в erase.zip (как они сделаны —
tools/eraser_graphs.py)."""
import json
import os
import threading
import zipfile
from pathlib import Path

import numpy as np

from .. import modelload, store, toolwork
from . import redraw

_AT = "https://huggingface.co/"
UNET = ("powerpaint-unet.safetensors", _AT + "Sanster/PowerPaint-V1-stable-diffusion-inpainting/resolve/4104236baefdb2a1dd0f32812d8edbbfc4efd164/unet/"
        "diffusion_pytorch_model.fp16.safetensors?download=true", 1719154104, "5f94d5a6953eb1899cf5621f3c0c0bc52bf0cb5cab9c7c90b32fd88c7312634e")
LCM = ("lcm-sd15.safetensors", _AT + "latent-consistency/lcm-lora-sdv1-5/resolve/cf2fced511dbe7e26c8d1d397e728fbab875db4b/"
       "pytorch_lora_weights.safetensors?download=true", 134621556, "8f90d840e075ff588a58e22c6586e2ae9a6f7922996ee6649a7f01072333afe4")
VAE = ("powerpaint-vae.safetensors", _AT + "Sanster/PowerPaint-V1-stable-diffusion-inpainting/resolve/4104236baefdb2a1dd0f32812d8edbbfc4efd164/vae/"
       "diffusion_pytorch_model.fp16.safetensors?download=true", 167335342, "1a08607e9d4f473d67a63070490db0c1e95b50d94789dc02b63851ace9a79d44")
SIZE = UNET[2] + LCM[2] + VAE[2]
PARTS = ("encoder", "unet", "decoder")
SIDE, STEPS, GUIDED = 512, 6, 4         # сторона окна, шагов всего и сколько из них не смотрим в дыру
SPOT, TOTAL = .14, .26                  # больше этой доли кадра и эта сеть начинает выдумывать
SEED = 7
CHOICE = "eraser_strong"               # настройка: человек выбрал сильную сеть
_lock = threading.Lock()


def folder():
    return store.data_dir() / "models"


def files():
    return [f"erase-{part}{kind}" for part in PARTS for kind in (".onnx", "-cpu.onnx", ".data")]


def ready():
    return all((folder() / name).exists() for name in files())


def wanted():
    """Выбрана и скачана: ею стирают и ластик, и LOVI AI."""
    return bool(store.load_settings().get(CHOICE)) and ready()


def left():
    """Сколько байт осталось скачать."""
    return SIZE - sum(modelload.kept(name, size) for name, _, size, _ in (UNET, LCM, VAE))


def drop():
    """Убрать сеть с диска."""
    for name in files():
        (folder() / name).unlink(missing_ok=True)


# --- сборка --------------------------------------------------------------------------
def build(progress, cancelled):
    done, total = 0, UNET[2] + VAE[2]
    with zipfile.ZipFile(Path(__file__).with_name("erase.zip")) as box:
        layers = json.loads(box.read("lora.json"))
        for part in PARTS:
            source = redraw.Tensors(folder() / (UNET if part == "unet" else VAE)[0])
            lora = redraw.Tensors(folder() / LCM[0]) if part == "unet" else None

            def get(key):
                weight = source.get(key)
                base = layers.get(key[:-len(".weight")]) if lora and key.endswith(".weight") else None
                if base is None:
                    return weight
                down, up = (lora.get(f"{base}.lora_{side}.weight").astype(np.float32) for side in ("down", "up"))
                return redraw.merge(weight, down, up * (float(lora.get(base + ".alpha")) / down.shape[0]))

            data = folder() / f"erase-{part}.data"
            draft = data.with_suffix(f".{os.getpid()}.part")
            try:
                for size in redraw.lay(json.loads(box.read(part + ".json")), get, draft):
                    done += size
                    if cancelled():
                        raise toolwork.Cancelled()
                    progress(min(1.0, done / total), "Собираю нейросеть")
                os.replace(draft, data)
            finally:
                source.close()
                if lora:
                    lora.close()
                draft.unlink(missing_ok=True)
            for kind in (".onnx", "-cpu.onnx"):
                (folder() / f"erase-{part}{kind}").write_bytes(box.read(part + kind))


def prepare(progress=lambda *_: None, cancelled=lambda: False, opener=None):
    with _lock:
        if ready():
            return
        done = 0
        modelload.room(left() + UNET[2] + VAE[2])
        for name, url, size, sha in (UNET, LCM, VAE):
            toolwork.download(url, name, size, sha,
                              lambda s, done=done, size=size: progress((done + s * size) / SIZE, "Качаю нейросеть, 2 ГБ"),
                              cancelled, opener)
            done += size
        try:
            build(progress, cancelled)
        except (toolwork.Cancelled, MemoryError):
            raise
        except OSError:
            raise toolwork.Failed("не хватило места на диске, скачанное сохранено") from None
        except Exception as problem:
            raise toolwork.Failed("не получилось собрать нейросеть: " + str(problem)[:100]) from None
        for name, *_ in (UNET, LCM, VAE):
            (folder() / name).unlink(missing_ok=True)


# --- работа --------------------------------------------------------------------------
class Net(redraw.Net):
    """Сеть с именованными входами; видеокарта или процессор — как в redraw."""

    def __init__(self, part):
        super().__init__(part)
        self.path = str(folder() / f"erase-{part}")

    def __call__(self, **feed):
        self.feed = feed
        return super().__call__(next(iter(feed.values())))

    def run(self, first):
        kind = first.dtype
        feed = {k: v.astype(np.float32 if k == "step" else kind) for k, v in self.feed.items()}
        return self.session.run(None, feed)[0].astype(np.float32)


def curve():
    """Сколько в картинке самой картинки на каждом из тысячи шагов шума."""
    return np.cumprod(1 - np.linspace(.00085 ** .5, .012 ** .5, 1000) ** 2)


def moments(steps=STEPS):
    """Моменты времени, на которых училась быстрая сеть: из пятидесяти берём steps."""
    ladder = (np.arange(1, 51) * 20 - 1)[::-1]
    return [int(ladder[i]) for i in np.floor(np.linspace(0, 50, steps, endpoint=False)).astype(int)]


def paint(image, hole, nets=Net, step=lambda share: None, cancelled=lambda: False, seed=SEED):
    """image (3, 512, 512) −1…1, hole (512, 512) булево → новая картинка того же вида."""
    from PIL import Image
    alphas, times, rng = curve(), moments(), np.random.default_rng(seed)
    encoder = nets("encoder")
    known = encoder(image=(image * ~hole)[None].astype(np.float32))
    del encoder                     # видеопамять — следующей сети
    small = np.asarray(Image.fromarray(hole.astype(np.uint8) * 255).resize((64, 64), Image.NEAREST), np.float32) / 255
    small = np.maximum(small, np.asarray(Image.fromarray(hole.astype(np.uint8) * 255).resize((64, 64), Image.BOX)) > 127)
    small = (small > .5).astype(np.float32)[None, None]
    net, z = nets("unet"), rng.standard_normal(known.shape).astype(np.float32)
    for n, t in enumerate(times):
        if cancelled():
            raise toolwork.Cancelled()
        noise = net(latent=np.concatenate([z, small, known], 1), step=np.array([t], np.float32), hole=small,
                    power=np.array([30.0 if n < GUIDED else 0.0], np.float32))
        a = alphas[t]
        clean = (z - (1 - a) ** .5 * noise) / a ** .5
        s = t * 10.0
        z = s / (s * s + .25) ** .5 * clean + .25 / (s * s + .25) * z
        if n + 1 < len(times):
            b = alphas[times[n + 1]]
            z = b ** .5 * z + (1 - b) ** .5 * rng.standard_normal(z.shape)
        z = z.astype(np.float32)
        step((n + 1) / (len(times) + 1))
    del net
    return nets("decoder")(latent=z)[0]


def erase(picture, selection, progress=lambda *_: None, cancelled=lambda: False, nets=Net, variant=0):
    """То же, что inpaint.erase, но сильной сетью. picture — RGB, selection — «L» (белое — стереть)."""
    from PIL import Image

    from . import inpaint, seamless
    out, grown = picture.convert("RGB"), inpaint.widen(selection, picture.size)
    boxes = inpaint.clusters(np.asarray(grown) > 0)
    for i, box in enumerate(boxes):
        if cancelled():
            raise toolwork.Cancelled()
        part = lambda s, i=i: progress((i + s) / len(boxes), "Рисую фон заново")
        part(0)
        area = inpaint.window(box, out.size)
        piece, hole = out.crop(area), grown.crop(area)
        small = np.asarray(piece.resize((SIDE, SIDE), Image.LANCZOS), np.float32).transpose(2, 0, 1) / 127.5 - 1
        spot = np.asarray(hole.resize((SIDE, SIDE), Image.BILINEAR)) > 20
        made = paint(small, spot, nets, part, cancelled, SEED + variant)
        made = ((np.clip(made, -1, 1) + 1) * 127.5 + .5).astype(np.uint8).transpose(1, 2, 0)
        made = Image.fromarray(np.ascontiguousarray(made)).resize(piece.size, Image.LANCZOS)
        out.paste(Image.fromarray(seamless.blend(np.asarray(piece), np.asarray(made), np.asarray(hole))), area[:2])
    progress(1.0, "Рисую фон заново")
    return out
