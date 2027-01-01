"""«Дорисовать»: HYPIR — Stable Diffusion 2.1, обученная за один шаг возвращать фото резкость.

Веса качаются у авторов и собираются на месте: к основе прибавляется поправка HYPIR (LoRA), и всё
ложится рядом с готовыми графами ONNX из redraw.zip. Чтобы хватило 4 ГБ видеопамяти, картинка идёт
плитками по 512, а три сети открываются по очереди: сжать, дорисовать, развернуть."""
import json
import os
import struct
import threading
import zipfile
from pathlib import Path

from ..lazynp import np

from .. import cores, modelload, store, toolwork
from . import device
from .. import journal

_SD = "https://huggingface.co/sd2-community/stable-diffusion-2-1-base/resolve/main/"
UNET = ("sd21-unet.safetensors", _SD + "unet/diffusion_pytorch_model.fp16.safetensors?download=true", 1731904736,
        "28ec9cf3b239c0751c201b1f6fb46b551df5862731b30a37aa1360101cb3fbab")
VAE = ("sd21-vae.safetensors", _SD + "vae/diffusion_pytorch_model.fp16.safetensors?download=true", 167335342,
       "3e4c08995484ee61270175e9e7a072b66a6e4eeb5f0c266667fe1f45b90daf9a")
LORA = ("hypir-sd2.pth", "https://huggingface.co/lxq007/HYPIR/resolve/main/HYPIR_sd2.pth?download=true", 1038090392,
        "d538a2cb925451fab1f75adfe715ac2b1c8bb12fa32a0851ba01be2347b354d6")
SIZE = UNET[2] + VAE[2] + LORA[2]
AGREED = "hypir_terms"          # настройка: человек принял условия авторов
TERMS = ("HYPIR разрешена только для некоммерческого использования: для себя, но не для заказов и рабочих "
         "макетов. Часть деталей она придумывает, лицо может слегка измениться. Авторы: SupPixel, "
         "основа Stable Diffusion 2.1.")
PARTS = ("encoder", "unet", "decoder")
TILE, CELL = 512, 8             # плитка в пикселях; одна точка сжатой картинки — 8 пикселей
OVERLAP = {"encoder": 64, "unet": 128, "decoder": 64}
SHARE = {"encoder": .15, "unet": .45, "decoder": .4}
_lock = threading.Lock()


def folder():
    return store.models_dir()


def files():
    return [f"hypir-{part}{kind}" for part in PARTS for kind in (".onnx", "-cpu.onnx", ".data")]


def ready():
    return all((folder() / name).exists() for name in files())


def left():
    """Сколько байт осталось скачать."""
    return SIZE - sum(modelload.kept(name, size) for name, _, size, _ in (UNET, VAE, LORA))


def agreed():
    return bool(store.load_settings().get(AGREED))


# --- сборка --------------------------------------------------------------------------
class Tensors:
    """Чтение safetensors по одному весу: файл целиком в память не берём."""

    def __init__(self, path):
        self.file = open(path, "rb")
        size, = struct.unpack("<Q", self.file.read(8))
        self.table = json.loads(self.file.read(size))
        self.start = 8 + size

    def get(self, key):
        item = self.table[key]
        a, b = item["data_offsets"]
        self.file.seek(self.start + a)
        kind = {"F16": np.float16, "F32": np.float32}[item["dtype"]]
        return np.frombuffer(self.file.read(b - a), kind).reshape(item["shape"])

    def close(self):
        self.file.close()


def merge(weight, down, up):
    """Вес основы плюс поправка: up · down, для свёрток — по каждой точке ядра."""
    flat = up.reshape(up.shape[0], -1) @ down.reshape(down.shape[0], -1)
    return weight.astype(np.float32) + flat.reshape(weight.shape)


def lay(recipe, get, target):
    """Файл весов в том порядке, какого ждёт граф: [начало, длина, имя, перевернуть]."""
    with open(target, "wb") as out:
        for offset, length, key, turned in recipe:
            array = get(key)
            raw = (array.T if turned else array).astype(np.float16).tobytes()
            if len(raw) != length:
                raise ValueError(f"не тот размер: {key}")
            out.write(b"\0" * (offset - out.tell()))
            out.write(raw)
            yield len(raw)


def build(progress, cancelled):
    from . import onnxbuild
    lora = onnxbuild.read_pth(folder() / LORA[0])
    done, total = 0, UNET[2] + VAE[2]
    with zipfile.ZipFile(Path(__file__).with_name("redraw.zip")) as box:
        for part in PARTS:
            source = Tensors(folder() / (UNET if part == "unet" else VAE)[0])

            def get(key):
                weight = source.get(key)
                stem = key[:-len(".weight")] if key.endswith(".weight") else ""
                down = lora.get(stem + ".lora_A.default.weight") if part == "unet" and stem else None
                return weight if down is None else merge(weight, down, lora[stem + ".lora_B.default.weight"])

            data = folder() / f"hypir-{part}.data"
            draft = data.with_suffix(f".{os.getpid()}.part")
            try:
                for size in lay(json.loads(box.read(part + ".json")), get, draft):
                    done += size
                    if cancelled():
                        raise toolwork.Cancelled()
                    progress(min(1.0, done / total), "Собираю нейросеть")
                os.replace(draft, data)
            finally:
                source.close()
                draft.unlink(missing_ok=True)
            for kind in (".onnx", "-cpu.onnx"):
                (folder() / f"hypir-{part}{kind}").write_bytes(box.read(part + kind))


def prepare(progress=lambda *_: None, cancelled=lambda: False, opener=None):
    with _lock:
        if ready():
            return
        if not agreed():
            raise toolwork.Failed("сначала прими условия HYPIR: Photo → «Увеличить» → «Дорисовать»")
        done, files = 0, (UNET, VAE, LORA)
        # собранная модель ложится рядом со скачанными частями: считаем место сразу на всё
        modelload.room(left() + UNET[2] + VAE[2])
        for name, url, size, sha in files:
            toolwork.download(url, name, size, sha,
                              lambda s, done=done, size=size: progress((done + s * size) / SIZE, "Качаю нейросеть, 3 ГБ"),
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
        for name, *_ in (UNET, VAE, LORA):
            (folder() / name).unlink(missing_ok=True)


# --- работа --------------------------------------------------------------------------
class Net:
    """Одна из трёх сетей: видеокарта, если включена, а при любой её беде — процессор.

    device.Net тут не годится: он держит сеть и в памяти, и на видеокарте сразу."""
    broken = False      # видеокарта не справилась: до перезапуска её больше не мучаем

    def __init__(self, part):
        self.path = str(folder() / f"hypir-{part}")
        self.session, self.gpu = None, False

    def open(self, gpu):
        import onnxruntime
        self.session = None
        options = onnxruntime.SessionOptions()
        options.log_severity_level = 3
        options.enable_mem_pattern = False
        options.enable_cpu_mem_arena = False
        names = ["CPUExecutionProvider"]
        if gpu:
            names.insert(0, device.provider()[0])
        path = self.path + (".onnx" if gpu else "-cpu.onnx")    # процессору 32 бита быстрее
        # на процессоре веса в 16 битах расширяются по ходу счёта: развернуть их заранее — это 7 ГБ памяти
        if not gpu:
            options.intra_op_num_threads = cores.calm()
            options.graph_optimization_level = onnxruntime.GraphOptimizationLevel.ORT_DISABLE_ALL
            options.add_session_config_entry("session.disable_prepacking", "1")
        self.session, self.gpu = onnxruntime.InferenceSession(path, options, providers=names), gpu

    def __call__(self, piece):
        feed = piece.astype(np.float32)
        if self.session is None and not Net.broken and device.enabled() and device.provider():
            try:
                self.open(True)
            except Exception:
                Net.broken = True
        if self.gpu:
            try:
                made = self.run(feed.astype(np.float16))
                if np.isfinite(made).all():
                    device.last["where"] = "gpu"
                    return made
            except Exception:
                journal.note()
            Net.broken = True
        if self.session is None or self.gpu:
            self.open(False)
        device.last["where"] = "cpu"
        return self.run(feed)

    def run(self, feed):
        return self.session.run(None, {self.session.get_inputs()[0].name: feed})[0].astype(np.float32)


def starts(length, size, overlap):
    if length <= size:
        return [0]
    return [*range(0, length - size, size - overlap), length - size]


def ramp(size, overlap, first, last):
    weight = np.ones(size, np.float32)
    slope = (np.arange(overlap, dtype=np.float32) + 1) / (overlap + 1)
    if not first:
        weight[:overlap] = slope
    if not last:
        weight[-overlap:] *= slope[::-1]
    return weight


def spread(source, net, part, progress, cancelled, fix=None):
    """Прогнать (каналы, h, w) через сеть плитками и сшить с плавными переходами."""
    shrink, grow = (CELL if part == "encoder" else 1), (CELL if part == "decoder" else 1)
    scale = 1 if part == "encoder" else CELL
    size, overlap = TILE // scale, OVERLAP[part] // scale
    _, high, wide = source.shape
    shape = (high * grow // shrink, wide * grow // shrink)
    out = np.zeros((3 if part == "decoder" else 4, *shape), np.float32)
    total = np.zeros(shape, np.float32)
    rows, cols = starts(high, size, overlap), starts(wide, size, overlap)
    side, soft = size * grow // shrink, overlap * grow // shrink
    for n, (y, x) in enumerate((y, x) for y in rows for x in cols):
        if cancelled():
            raise toolwork.Cancelled()
        made = net(source[None, :, y:y + size, x:x + size])[0]
        top, left = y * grow // shrink, x * grow // shrink
        if fix:
            made = fix(made, top, left)
        weight = (ramp(side, soft, y == rows[0], y == rows[-1])[:, None]
                  * ramp(side, soft, x == cols[0], x == cols[-1])[None])
        out[:, top:top + side, left:left + side] += made * weight
        total[top:top + side, left:left + side] += weight
        progress((n + 1) / (len(rows) * len(cols)))
    out /= total
    return out


def low(image):
    """Крупные пятна цвета без деталей: пять размытий с растущим шагом."""
    for level in range(5):
        step = 2 ** level
        for axis in (1, 2):
            pad = [(0, 0)] * 3
            pad[axis] = (step, step)
            wide = np.pad(image, pad, "edge")
            cut = [slice(None)] * 3
            parts = []
            for a, b in ((0, -2 * step), (step, -step), (2 * step, None)):
                cut[axis] = slice(a, b)
                parts.append(wide[tuple(cut)])
            image = (parts[0] + 2 * parts[1] + parts[2]) / 4
    return image


def tile_count(size, factor):
    """Плиток на среднем, самом долгом шаге."""
    wide, high = (max(TILE, side * factor) for side in size)
    return len(starts(wide, TILE, OVERLAP["unet"])) * len(starts(high, TILE, OVERLAP["unet"]))


def upscale(image, factor, progress=lambda *_: None, cancelled=lambda: False, nets=Net):
    """RGB-картинка Pillow → увеличенная и дорисованная."""
    from PIL import Image
    big = image.resize((image.width * factor, image.height * factor), Image.BICUBIC)
    rgb = np.asarray(big)
    more = [max(TILE, -(-side // CELL) * CELL) - side for side in rgb.shape[:2]]
    if any(more):
        rgb = np.pad(rgb, ((0, more[0]), (0, more[1]), (0, 0)), "symmetric")
    x = rgb.transpose(2, 0, 1).astype(np.float32) / 127.5 - 1

    def colours(made, top, left):       # цвет и свет берём у исходника, от сети — только детали
        return made - low(made) + low(x[:, top:top + TILE, left:left + TILE])

    value, begun = x, 0.0
    for part in PARTS:
        net = nets(part)
        value = spread(value, net, part, lambda s, b=begun, k=SHARE[part]: progress(b + s * k), cancelled,
                       colours if part == "decoder" else None)
        begun += SHARE[part]
        del net                         # освобождаем видеопамять до следующей сети
    made = ((np.clip(value, -1, 1) + 1) * 127.5 + .5).astype(np.uint8).transpose(1, 2, 0)
    return Image.fromarray(np.ascontiguousarray(made[:big.height, :big.width]))
