"""Официальные веса PyTorch (.pth) → модель ONNX без самого PyTorch.

Веса читаются из zip-архива строгим разборщиком (никакой посторонний код из файла не
выполняется), а граф сети собирается здесь же маленьким писателем формата ONNX."""
import io
import pickle
import re
import struct
import zipfile
from collections import OrderedDict

from ..lazynp import np

DTYPES = {"FloatStorage": "float32", "HalfStorage": "float16"}


class _Weights(pickle.Unpickler):
    def __init__(self, data, archive, prefix):
        super().__init__(io.BytesIO(data))
        self.archive, self.prefix = archive, prefix

    def find_class(self, module, name):
        if module == "collections" and name == "OrderedDict":
            return OrderedDict
        if module == "torch._utils" and name in ("_rebuild_tensor_v2", "_rebuild_tensor"):
            return self.tensor
        if module == "torch" and name in DTYPES:
            return name
        raise pickle.UnpicklingError(f"в файле весов лишнее: {module}.{name}")

    def persistent_load(self, saved):
        _, kind, key, _, count = saved
        raw = self.archive.read(f"{self.prefix}data/{key}")
        return np.frombuffer(raw, DTYPES[kind], count)

    @staticmethod
    def tensor(storage, offset, size, stride, *_):
        count = int(np.prod(size)) if size else 1
        flat = storage[offset:offset + count]
        return flat.reshape(size).astype(np.float32)


def read_pth(path):
    with zipfile.ZipFile(path) as archive:
        name = next(n for n in archive.namelist() if n.endswith("data.pkl"))
        data = _Weights(archive.read(name), archive, name[:-len("data.pkl")]).load()
    for key in ("params_ema", "params"):
        if key in data:
            return data[key]
    return data


# --- писатель ONNX (protobuf вручную) ------------------------------------------------
def _varint(value):
    out = bytearray()
    value &= (1 << 64) - 1
    while True:
        low, value = value & 127, value >> 7
        out.append(low | (128 if value else 0))
        if not value:
            return bytes(out)


def _int(field, value):
    return _varint(field << 3) + _varint(value)


def _bytes(field, data):
    if isinstance(data, str):
        data = data.encode()
    return _varint(field << 3 | 2) + _varint(len(data)) + data


def _tensor(name, array):
    kind = {np.float32: 1, np.int64: 7}[array.dtype.type]
    return (b"".join(_int(1, d) for d in array.shape) + _int(2, kind) + _bytes(8, name)
            + _bytes(9, array.tobytes()))


def _value(name, shape):
    dims = b"".join(_bytes(1, _bytes(2, d) if isinstance(d, str) else _int(1, d)) for d in shape)
    return _bytes(1, name) + _bytes(2, _bytes(1, _int(1, 1) + _bytes(2, dims)))


class Graph:
    def __init__(self, weights):
        self.weights, self.nodes, self.consts, self.count = weights, [], OrderedDict(), 0

    def const(self, name, array):
        self.consts.setdefault(name, array)
        return name

    def node(self, op, inputs, **attrs):
        self.count += 1
        out = f"t{self.count}"
        body = b"".join(_bytes(1, i) for i in inputs) + _bytes(2, out) + _bytes(4, op)
        for key, value in attrs.items():
            item = _bytes(1, key)
            if isinstance(value, float):
                item += _varint(2 << 3 | 5) + struct.pack("<f", value) + _int(20, 1)
            elif isinstance(value, int):
                item += _int(3, value) + _int(20, 2)
            elif isinstance(value, str):
                item += _bytes(4, value) + _int(20, 3)
            else:
                item += b"".join(_int(8, v) for v in value) + _int(20, 7)
            body += _bytes(5, item)
        self.nodes.append(body)
        return out

    def conv(self, x, key):
        weight = self.weights[key + ".weight"]
        k = weight.shape[2]
        return self.node("Conv", [x, self.const(key + ".w", weight),
                                  self.const(key + ".b", self.weights[key + ".bias"])],
                         kernel_shape=[k, k], pads=[k // 2] * 4)

    def lrelu(self, x):
        return self.node("LeakyRelu", [x], alpha=.2)

    def nearest(self, x, factor):
        scales = self.const(f"scale{factor}", np.array([1, 1, factor, factor], np.float32))
        return self.node("Resize", [x, "", scales], mode="nearest",
                         coordinate_transformation_mode="asymmetric", nearest_mode="floor")

    def model(self, output):
        graph = b"".join(_bytes(1, n) for n in self.nodes) + _bytes(2, "lovi")
        graph += b"".join(_bytes(5, _tensor(n, a)) for n, a in self.consts.items())
        graph += _bytes(11, _value("image", [1, 3, "h", "w"]))
        graph += _bytes(12, _value(output, [1, 3, "H", "W"]))
        return _int(1, 8) + _bytes(7, graph) + _bytes(8, _bytes(1, "") + _int(2, 17))


def compact(weights):
    """SRVGGNetCompact: лёгкая сеть Real-ESRGAN (general-x4v3)."""
    g = Graph(weights)
    last = max(int(k.split(".")[1]) for k in weights)
    x = g.conv("image", "body.0")
    for i in range(1, last):
        if weights[f"body.{i}.weight"].ndim == 1:  # PReLU
            slope = g.const(f"body.{i}.s", weights[f"body.{i}.weight"].reshape(-1, 1, 1))
            x = g.node("PRelu", [x, slope])
        else:
            x = g.conv(x, f"body.{i}")
    x = g.conv(x, f"body.{last}")
    channels = weights[f"body.{last}.weight"].shape[0]
    factor = int(round((channels // 3) ** .5))
    x = g.node("DepthToSpace", [x], blocksize=factor, mode="CRD")
    return g.model(g.node("Add", [x, g.nearest("image", factor)]))


def rrdb(weights):
    """RRDBNet: большие сети Real-ESRGAN (x4plus и anime_6B)."""
    g = Graph(weights)
    scale = g.const("fifth", np.array(.2, np.float32))
    feat = g.conv("image", "conv_first")
    x = feat
    blocks = max(int(k.split(".")[1]) for k in weights if k.startswith("body.")) + 1
    for i in range(blocks):
        start = x
        for r in (1, 2, 3):
            dense = [x]
            for c in (1, 2, 3, 4):
                inside = dense[0] if len(dense) == 1 else g.node("Concat", dense, axis=1)
                dense.append(g.lrelu(g.conv(inside, f"body.{i}.rdb{r}.conv{c}")))
            out = g.conv(g.node("Concat", dense, axis=1), f"body.{i}.rdb{r}.conv5")
            x = g.node("Add", [g.node("Mul", [out, scale]), x])
        x = g.node("Add", [g.node("Mul", [x, scale]), start])
    feat = g.node("Add", [feat, g.conv(x, "conv_body")])
    for name in ("conv_up1", "conv_up2"):
        feat = g.lrelu(g.conv(g.nearest(feat, 2), name))
    return g.model(g.conv(g.lrelu(g.conv(feat, "conv_hr")), "conv_last"))


def esrgan(weights):
    """Та же RRDB-сеть, но с именами слоёв из старого ESRGAN (так выкладывают сети сообщества)."""
    blocks = 1 + max(int(k.split(".")[3]) for k in weights if ".RDB1." in k)
    plain = {"model.0": "conv_first", f"model.1.sub.{blocks}": "conv_body", "model.3": "conv_up1",
             "model.6": "conv_up2", "model.8": "conv_hr", "model.10": "conv_last"}
    renamed = {}
    for key, value in weights.items():
        stem, kind = key.rsplit(".", 1)
        inner = re.fullmatch(r"model\.1\.sub\.(\d+)\.RDB(\d)\.conv(\d)\.0", stem)
        name = f"body.{inner[1]}.rdb{inner[2]}.conv{inner[3]}" if inner else plain[stem]
        renamed[f"{name}.{kind}"] = value
    return rrdb(renamed)
