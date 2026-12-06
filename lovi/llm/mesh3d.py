"""Трёхмерная сетка: пробные объекты, чтение и запись GLB, OBJ, STL, сглаживание.

Сетка — это вершины (N×3) и треугольники (M×3 номера вершин). Всё на numpy, без внешних
библиотек: так 3D работает и в собранной программе."""
import json
import struct
from pathlib import Path

import numpy as np


class Mesh:
    def __init__(self, verts, faces):
        self.verts = np.asarray(verts, dtype=np.float32).reshape(-1, 3)
        self.faces = np.asarray(faces, dtype=np.int32).reshape(-1, 3)

    def centred(self, height=1.0):
        """Поставить на «стол»: центр по осям X и Z, низ в нуле, высота height."""
        v = self.verts.copy()
        low, high = v.min(axis=0), v.max(axis=0)
        v[:, 0] -= (low[0] + high[0]) / 2
        v[:, 2] -= (low[2] + high[2]) / 2
        v[:, 1] -= low[1]
        size = max(float(high[1] - low[1]), 1e-6)
        return Mesh(v * (height / size), self.faces)

    def size(self):
        return tuple(float(x) for x in (self.verts.max(axis=0) - self.verts.min(axis=0)))

    def normals(self):
        a, b, c = (self.verts[self.faces[:, i]] for i in range(3))
        n = np.cross(b - a, c - a)
        length = np.linalg.norm(n, axis=1, keepdims=True)
        return n / np.maximum(length, 1e-12)

    def smooth(self, rounds=2, amount=.5):
        """Сгладить: каждая вершина тянется к среднему соседей; мелкие бугры уходят."""
        v = self.verts.copy()
        n = len(v)
        edges = np.concatenate([self.faces[:, [0, 1]], self.faces[:, [1, 2]], self.faces[:, [2, 0]]])
        edges = np.concatenate([edges, edges[:, ::-1]])
        count = np.bincount(edges[:, 0], minlength=n).astype(np.float32)
        for _ in range(rounds):
            total = np.zeros_like(v)
            np.add.at(total, edges[:, 0], v[edges[:, 1]])
            mean = total / np.maximum(count, 1)[:, None]
            v += (mean - v) * np.where(count[:, None] > 0, amount, 0)
        return Mesh(v, self.faces)

    def scaled_to(self, millimetres):
        """Самая большая сторона станет millimetres (для печати)."""
        big = max(max(self.size()), 1e-9)
        return Mesh(self.verts * (millimetres / big), self.faces)


# --- пробные объекты ---------------------------------------------------------------------
def grid_faces(rows, cols, wrap_cols=True, wrap_rows=False):
    faces = []
    for r in range(rows - (0 if wrap_rows else 1)):
        r2 = (r + 1) % rows
        for c in range(cols if wrap_cols else cols - 1):
            c2 = (c + 1) % cols
            a, b, d, e = r * cols + c, r * cols + c2, r2 * cols + c, r2 * cols + c2
            faces += [(a, b, d), (b, e, d)]
    return faces


def knot(turns=3, tube=.32, rings=120, sides=22):
    """Тор-узел: красивый пробный объект."""
    t = np.linspace(0, 2 * np.pi, rings, endpoint=False)
    p, q = 2, turns
    r = np.cos(q * t) + 2
    centre = np.stack([r * np.cos(p * t), np.sin(q * t) * 1.2, r * np.sin(p * t)], axis=1)
    ahead = np.roll(centre, -1, axis=0) - centre
    ahead /= np.linalg.norm(ahead, axis=1, keepdims=True)
    side = np.cross(ahead, np.array([0, 1, 0.]))
    side /= np.maximum(np.linalg.norm(side, axis=1, keepdims=True), 1e-9)
    up = np.cross(side, ahead)
    ring = np.linspace(0, 2 * np.pi, sides, endpoint=False)
    verts = []
    for i in range(rings):
        for a in ring:
            verts.append(centre[i] + tube * (np.cos(a) * side[i] + np.sin(a) * up[i]))
    return Mesh(verts, grid_faces(rings, sides, True, True))


def vase(rows=60, sides=48):
    """Ваза вращения."""
    y = np.linspace(0, 1, rows)
    radius = .45 + .28 * np.sin(y * 3.1) ** 2 + .08 * np.sin(y * 14) - .25 * y ** 3
    verts = []
    for i in range(rows):
        for a in np.linspace(0, 2 * np.pi, sides, endpoint=False):
            verts.append((radius[i] * np.cos(a), y[i] * 1.6, radius[i] * np.sin(a)))
    return Mesh(verts, grid_faces(rows, sides, True, False))


SAMPLES = {"узел": knot, "ваза": vase}


def sample(prompt=""):
    """Пробный объект по слову в просьбе (пока вместо настоящего движка)."""
    word = prompt.lower()
    for name, make in SAMPLES.items():
        if name in word:
            return make().centred()
    return knot().centred()


# --- запись ------------------------------------------------------------------------------
def write_obj(mesh, path):
    lines = ["# LOVI Studio"]
    lines += [f"v {x:.6f} {y:.6f} {z:.6f}" for x, y, z in mesh.verts]
    lines += [f"f {a + 1} {b + 1} {c + 1}" for a, b, c in mesh.faces]
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_stl(mesh, path):
    """Двоичный STL: для 3D-печати."""
    tri = mesh.verts[mesh.faces]
    n = mesh.normals().astype("<f4")
    body = np.zeros(len(tri), dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
    body["n"], body["v"] = n, tri
    with open(path, "wb") as f:
        f.write(b"LOVI Studio".ljust(80, b" "))
        f.write(struct.pack("<I", len(tri)))
        f.write(body.tobytes())


def write_glb(mesh, path):
    pos = mesh.verts.astype("<f4")
    idx = mesh.faces.astype("<u4").reshape(-1)
    blob_pos, blob_idx = pos.tobytes(), idx.tobytes()
    data = blob_pos + blob_idx
    data += b"\0" * (-len(data) % 4)
    doc = {
        "asset": {"version": "2.0", "generator": "LOVI Studio"},
        "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1, "mode": 4,
                                    "material": 0}]}],
        "materials": [{"pbrMetallicRoughness": {"baseColorFactor": [.92, .9, .88, 1],
                                                "metallicFactor": 0, "roughnessFactor": .7}}],
        "buffers": [{"byteLength": len(data)}],
        "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": len(blob_pos), "target": 34962},
                        {"buffer": 0, "byteOffset": len(blob_pos), "byteLength": len(blob_idx),
                         "target": 34963}],
        "accessors": [{"bufferView": 0, "componentType": 5126, "count": len(pos), "type": "VEC3",
                       "min": pos.min(axis=0).tolist(), "max": pos.max(axis=0).tolist()},
                      {"bufferView": 1, "componentType": 5125, "count": len(idx), "type": "SCALAR"}],
    }
    text = json.dumps(doc, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    total = 12 + 8 + len(text) + 8 + len(data)
    with open(path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, total))
        f.write(struct.pack("<II", len(text), 0x4E4F534A) + text)
        f.write(struct.pack("<II", len(data), 0x004E4942) + data)


WRITERS = {".glb": write_glb, ".obj": write_obj, ".stl": write_stl}


def save(mesh, path):
    path = Path(path)
    WRITERS[path.suffix.lower()](mesh, path)
    return path


# --- чтение ------------------------------------------------------------------------------
def read_obj(path):
    verts, faces = [], []
    for line in Path(path).read_text(encoding="utf-8", errors="ignore").splitlines():
        parts = line.split()
        if line.startswith("v "):
            verts.append([float(x) for x in parts[1:4]])
        elif line.startswith("f "):
            ids = [int(p.split("/")[0]) - 1 for p in parts[1:]]
            faces += [(ids[0], ids[i], ids[i + 1]) for i in range(1, len(ids) - 1)]
    return Mesh(verts, faces)


def read_stl(path):
    raw = Path(path).read_bytes()
    count = struct.unpack("<I", raw[80:84])[0]
    body = np.frombuffer(raw, dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")],
                         count=count, offset=84)
    verts = body["v"].reshape(-1, 3)
    return Mesh(verts, np.arange(len(verts)).reshape(-1, 3))


def read_glb(path):
    raw = Path(path).read_bytes()
    size = struct.unpack("<I", raw[12:16])[0]
    doc = json.loads(raw[20:20 + size])
    binary = raw[20 + size + 8:]
    prim = doc["meshes"][0]["primitives"][0]

    def part(index, dtype, width):
        acc = doc["accessors"][index]
        view = doc["bufferViews"][acc["bufferView"]]
        start = view.get("byteOffset", 0) + acc.get("byteOffset", 0)
        return np.frombuffer(binary, dtype=dtype, count=acc["count"] * width,
                             offset=start).reshape(-1, width) if width > 1 else \
            np.frombuffer(binary, dtype=dtype, count=acc["count"], offset=start)

    verts = part(prim["attributes"]["POSITION"], "<f4", 3)
    acc = doc["accessors"][prim["indices"]]
    kind = {5125: "<u4", 5123: "<u2", 5121: "u1"}[acc["componentType"]]
    return Mesh(verts, part(prim["indices"], kind, 1).reshape(-1, 3))


def load(path):
    suffix = Path(path).suffix.lower()
    return {".glb": read_glb, ".obj": read_obj, ".stl": read_stl}[suffix](path)
