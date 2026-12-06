"""Правки готового 3D-объекта словами: «сделай выше», «чуть тоньше», «поверни на 90».

Без Qt и без нейросети: просьба разбирается правилами, а сетка правится на месте за доли секунды.
understand(text) → [(операция, сила)]; apply(mesh, ops) → (новая сетка, что сделано)."""
import re

import numpy as np

from .mesh3d import Mesh

SMALL = r"(чуть|немного|слегка|капельку|едва|чутка)"
BIG = r"(намного|сильно|гораздо|значительно|раза? )"

# слово → (оси, направление). Ось Y — высота, X и Z — ширина и глубина.
AXIS = (
    (r"\b(выше|повыше|выс[оа]к\w*|вытяни\w*|вытяну\w*|удлини\w*|подними\w*)", "y", 1),
    (r"\b(ниже|пониже|низк\w*|приземист\w*|сплюсни\w*|приплюсни\w*|укороти\w*)", "y", -1),
    (r"\b(шире|пошире|толще|потолще|объ[её]мнее|раздай\w*|раздуй\w*)", "xz", 1),
    (r"\b(уже|поуже|тоньше|потоньше|стройнее|постройнее)", "xz", -1),
    (r"\b(длиннее|подлиннее)", "x", 1),
    (r"\b(короче|покороче)", "x", -1),
    (r"\b(больше|побольше|крупнее|покрупнее|увеличь\w*|увеличит\w*)", "xyz", 1),
    (r"\b(меньше|поменьше|мельче|помельче|уменьши\w*|уменьшит\w*)", "xyz", -1),
)


def strength(text):
    """Во сколько раз менять: «чуть» — 15 %, обычно — 30 %, «намного» — 70 %; числа — как сказано."""
    percent = re.search(r"на\s+(\d{1,3})\s*(%|процент)", text)
    if percent:
        return min(int(percent[1]), 300) / 100
    times = re.search(r"в\s+(\d+(?:[.,]\d+)?|два|полтора|три)\s*раз", text)
    if times:
        word = {"два": 2.0, "полтора": 1.5, "три": 3.0}.get(times[1])
        return (word or float(times[1].replace(",", "."))) - 1
    if re.search(SMALL, text):
        return .15
    if re.search(BIG, text):
        return .7
    if re.search(r"вдвое", text):
        return 1.0
    return .3


def understand(text):
    """[(операция, значение)] или [] — это не просьба поправить объект."""
    text = " " + text.lower().replace("ё", "е") + " "
    ops = []
    power = strength(text)
    for pattern, axes, way in AXIS:
        if re.search(pattern, text):
            ops.append(("stretch", (axes, 1 + power if way > 0 else 1 / (1 + power))))
    turn = re.search(r"(поверни|повернуть|разверни|вращай)\w*[^.]{0,20}?(\d{1,3})\s*(градус|°)?", text)
    if turn:
        ops.append(("turn", float(turn[2]) * (-1 if re.search(r"влево|против", text) else 1)))
    elif re.search(r"(поверни|повернуть|разверни)\w*", text):
        ops.append(("turn", 90.0))
    if re.search(r"(переверни|вверх (дном|ногами)|кверху)", text):
        ops.append(("flip", None))
    if re.search(r"(наклони|наклон)\w*", text):
        ops.append(("tilt", 15.0 * (-1 if re.search(r"назад|влево", text) else 1)))
    if re.search(r"(зеркал|отразь)\w*", text):
        ops.append(("mirror", None))
    if re.search(r"(сглад|округл|помягч|смягч|без углов|менее угловат)\w*", text):
        ops.append(("smooth", 2))
    size = re.search(r"(\d{1,4}(?:[.,]\d+)?)\s*(мм|см|миллиметр|сантиметр)", text)
    if size and re.search(r"(размер|высот|длин|сделай|для печати|напечат)", text):
        value = float(size[1].replace(",", "."))
        ops.append(("size", value * (10 if size[2] in ("см", "сантиметр") else 1)))
    if re.search(r"(как было|верни|отмени|отмена|назад|предыдущ)", text) and not ops:
        ops.append(("undo", None))
    return ops


def rotate(verts, axis, degrees):
    a = np.radians(degrees)
    c, s = np.cos(a), np.sin(a)
    matrix = {"y": [[c, 0, s], [0, 1, 0], [-s, 0, c]],
              "x": [[1, 0, 0], [0, c, -s], [0, s, c]],
              "z": [[c, -s, 0], [s, c, 0], [0, 0, 1]]}[axis]
    return verts @ np.array(matrix, dtype=np.float32).T


def apply(mesh, ops):
    """(новая сетка, [что сделано]). undo сюда не попадает: его решает тот, кто хранит прошлые."""
    verts, faces, done = mesh.verts.copy(), mesh.faces, []
    for name, value in ops:
        if name == "stretch":
            axes, k = value
            for axis in axes:
                verts[:, "xyz".index(axis)] *= k
            word = {"y": "высоту", "xz": "ширину", "x": "длину", "xyz": "размер"}[axes]
            done.append(f"{word} +{(k - 1) * 100:.0f} %" if k > 1
                        else f"{word} −{(1 - k) * 100:.0f} %")
        elif name == "turn":
            verts = rotate(verts, "y", value)
            done.append(f"повернул на {value:.0f}°")
        elif name == "flip":
            verts = rotate(verts, "x", 180)
            done.append("перевернул")
        elif name == "tilt":
            verts = rotate(verts, "x", value)
            done.append(f"наклонил на {abs(value):.0f}°")
        elif name == "mirror":
            verts[:, 0] *= -1
            faces = faces[:, ::-1]   # иначе грани вывернутся наизнанку
            done.append("отразил зеркально")
        elif name == "smooth":
            verts = Mesh(verts, faces).smooth(rounds=int(value), amount=.5).verts
            done.append("сгладил")
        elif name == "size":
            big = max(float((verts.max(axis=0) - verts.min(axis=0)).max()), 1e-9)
            verts = verts * (value / big)
            done.append(f"самая большая сторона {value:g} мм")
    out = Mesh(verts, faces)
    low = out.verts.min(axis=0)
    high = out.verts.max(axis=0)
    out.verts[:, 0] -= (low[0] + high[0]) / 2   # поставить обратно на «стол»
    out.verts[:, 2] -= (low[2] + high[2]) / 2
    out.verts[:, 1] -= low[1]
    return out, done
