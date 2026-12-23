"""Печёт людей для сцены из базовой сетки MakeHuman (CC0): тело, скелет, фрак, платье, причёски.

python bake_people.py <папка с base.obj, default.mhskel, default_weights.mhw и *.target> → lovi/hall/people.js
Один набор вершин на пол, лица разные: у каждого лица свои координаты и суставы."""
import base64
import json
import sys
from pathlib import Path

import numpy as np

SRC = Path(sys.argv[1])
OUT = Path(__file__).resolve().parents[2] / "lovi" / "hall" / "people.js"
SKIN, CLOTH, HAIR, EYE, SHOE, SKIRT, WHITE, LONG = range(8)

verts, faces, group = [], {}, None
for line in open(SRC / "base.obj"):
    if line.startswith("v "):
        verts.append([float(x) for x in line.split()[1:4]])
    elif line.startswith("g "):
        group = line.split()[1]
    elif line.startswith("f "):
        faces.setdefault(group, []).append([int(t.split("/")[0]) - 1 for t in line.split()[1:]])
BASE = np.array(verts)
N = len(BASE)


def target(name):
    out = np.zeros((N, 3))
    for line in open(SRC / f"{name}.target"):
        if line[0] != "#" and line.strip():
            i, x, y, z = line.split()
            out[int(i)] = float(x), float(y), float(z)
    return out


def shape(gender, race, age, weight):
    """race — {раса: доля}, age — 0 молодой … 1 пожилой, weight — -1 худой … 1 полный."""
    out = BASE.copy()
    for years, part in (("young", 1 - age), ("old", age)):
        if part:
            for name, share in race.items():
                out += part * share * target(f"{name}-{gender}-{years}")
            kind = "minweight" if weight < 0 else "maxweight"
            out += part * (1 - abs(weight)) * target(f"universal-{gender}-{years}-averagemuscle-averageweight")
            out += part * abs(weight) * target(f"universal-{gender}-{years}-averagemuscle-{kind}")
    return out


# --- скелет: из 163 костей остаются нужные ---
rig = json.load(open(SRC / "default.mhskel"))
weights = json.load(open(SRC / "default_weights.mhw"))["weights"]
KEEP = ["root", "spine05", "spine03", "spine01", "neck01", "head", "jaw"]
for s in "LR":
    KEEP += [f"clavicle.{s}", f"upperarm01.{s}", f"upperarm02.{s}", f"lowerarm01.{s}", f"lowerarm02.{s}", f"wrist.{s}"]
    KEEP += [f"finger{f}-{k}.{s}" for f in range(1, 6) for k in range(1, 4)]
    KEEP += [f"upperleg01.{s}", f"lowerleg01.{s}", f"foot.{s}"]
AT = {b: n for n, b in enumerate(KEEP)}


def owner(bone):
    while bone not in AT:
        bone = rig["bones"][bone]["parent"]
    return bone


parents = [-1 if b == "root" else AT[owner(rig["bones"][b]["parent"])] for b in KEEP]
W = np.zeros((N, len(KEEP)))
for bone, rows in weights.items():
    mine = AT[owner(bone)]
    for i, w in rows:
        W[int(i), mine] += w
TOTAL = W.sum(axis=1)


def joints(points):
    return np.array([points[rig["joints"][rig["bones"][b]["head"]]].mean(axis=0) for b in KEEP]), \
        np.array([points[rig["joints"][rig["bones"][b]["tail"]]].mean(axis=0) for b in KEEP])


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def normals(points, quads):
    out = np.zeros_like(points)
    q = np.array([f if len(f) == 4 else [*f, f[-1]] for f in quads])
    n = np.cross(points[q[:, 2]] - points[q[:, 0]], points[q[:, 3]] - points[q[:, 1]])
    for k in range(4):
        np.add.at(out, q[:, k], n)
    return out / (np.linalg.norm(out, axis=1, keepdims=True) + 1e-9)


def quads_of(name):
    return [f for f in faces[name]]


ARM = [AT[f"{b}.{s}"] for s in "LR" for b in ("upperarm01", "upperarm02", "lowerarm01", "lowerarm02")]
HAND = [AT[f"wrist.{s}"] for s in "LR"] + [AT[f"finger{f}-{k}.{s}"] for s in "LR" for f in range(1, 6) for k in range(1, 4)]
FOOT = [AT["foot.L"], AT["foot.R"]]
LEG = [AT[f"{b}.{s}"] for s in "LR" for b in ("upperleg01", "lowerleg01")]
HEAD = [AT["head"], AT["neck01"], AT["jaw"]]
of = lambda bones: W[:, bones].sum(axis=1)


def pick(quads, test):
    ok = test(np.array([BASE[f].mean(axis=0) for f in quads]), np.array([W[f].mean(axis=0) for f in quads]))
    return [f for f, yes in zip(quads, ok) if yes]


class Mesh:
    """Набирает куски: (четырёхугольники, часть, на сколько отойти от тела)."""

    def __init__(self):
        self.source, self.part, self.push, self.quads, self.sets = [], [], [], [], []
        self.trousers = False

    def add(self, quads, part, push=0.0):
        used = sorted({i for f in quads for i in f})
        new = {v: len(self.source) + n for n, v in enumerate(used)}
        self.source += used
        self.part += [part] * len(used)
        self.push += [float(push(BASE[v], v)) if callable(push) else push for v in used]
        self.sets.append((quads, len(self.push) - len(used), len(self.push)))
        self.quads += [[new[i] for i in f] for f in quads]

    def place(self, points):
        """Координаты всех вершин для одного лица."""
        src = np.array(self.source)
        out = points[src].copy()
        for quads, a, b in self.sets:
            n = normals(points, quads)
            out[a:b] += n[src[a:b]] * np.array(self.push[a:b])[:, None]
            if self.trousers and self.part[a] == CLOTH:
                self.coat(out, points, a, b)
                self.tailor(out, points, a, b)
            if self.part[a] == SKIRT:                # подол до пола и шире
                t = smoothstep(.6, -7.3, BASE[src[a:b], 1])
                middle = out[a:b, [0, 2]].mean(axis=0)
                out[a:b, 0] = middle[0] + (out[a:b, 0] - middle[0]) * (1 + .42 * t)
                out[a:b, 2] = middle[1] + (out[a:b, 2] - middle[1]) * (1 + .75 * t)
                out[a:b, 1] -= t ** 2 * (out[a:b, 1].min() - .012)
        return out


body, tights, skirt, long_hair = quads_of("body"), quads_of("helper-tights"), quads_of("helper-skirt"), quads_of("helper-hair")
eyes = quads_of("helper-l-eye") + quads_of("helper-r-eye")
teeth = quads_of("helper-upper-teeth") + quads_of("helper-lower-teeth")


def scalp(c, w):            # с запасом: ровную линию волос вырезает шейдер
    return (w[:, HEAD].sum(axis=1) > .5) & (c[:, 1] > np.interp(c[:, 2], (-.9, -.2, .3, .9, 1.4), (6.0, 6.0, 6.55, 7.1, 7.55)))


def hair_push(p, v):
    x, y, z = p
    crown = smoothstep(7.0, 8.4, y)
    side = 1 - smoothstep(.25, .8, abs(x)) if y > 7.9 else 0
    quiff = smoothstep(.5, 1.35, z) * smoothstep(7.6, 8.1, y)
    return .06 + .15 * crown + .16 * quiff * (.6 + .4 * np.tanh(x * 3 + .6)) + .03 * side


def man():
    m = Mesh()
    m.trousers = True
    m.add(pick(body, lambda c, w: ((w[:, HEAD].sum(1) > .35) & (c[:, 1] > 5.6)) | (w[:, HAND].sum(1) > .45)), SKIN)
    m.add(eyes, EYE)
    m.add(teeth, WHITE)

    def cut(p, v):
        up = 1 - of(LEG)[v] - of(FOOT)[v]
        shoulder = W[v, [AT["clavicle.L"], AT["clavicle.R"]]].sum() + .6 * W[v, [AT["upperarm01.L"], AT["upperarm01.R"]]].sum()
        coat = smoothstep(-.75, -.3, p[1])          # подол пиджака чуть ниже бёдер
        if of(ARM)[v] > .5:
            return .075 + .03 * min(1, shoulder)
        if up < .5:                                  # брюки: прямые, книзу шире щиколотки
            return .06 + .19 * smoothstep(-3.6, -7.4, p[1]) - .10 * smoothstep(-7.55, -7.9, p[1])
        return .05 + .09 * coat + .04 * min(1, shoulder) * smoothstep(4.6, 5.6, p[1]) + .13 * coat * smoothstep(1.6, -.3, p[1])
    m.add(pick(tights, lambda c, w: (w[:, HAND].sum(1) < .6) & (c[:, 1] > -7.35)), CLOTH, cut)
    m.add(pick(tights, lambda c, w: w[:, FOOT].sum(1) > .45), SHOE, .05)
    m.add(pick(body, scalp), HAIR, hair_push)
    return m


def woman():
    m = Mesh()
    m.add(pick(body, lambda c, w: ((w[:, HEAD].sum(1) > .2) & (c[:, 1] > 5.2)) | (w[:, HAND + ARM].sum(1) > .35)
                | (c[:, 1] > 4.2) & (w[:, HAND].sum(1) < .1)), SKIN)
    m.add(eyes, EYE)
    m.add(teeth, WHITE)
    m.add(pick(tights, lambda c, w: (w[:, HAND + ARM].sum(1) < .72) & (c[:, 1] > .2) & (c[:, 1] < 6.1)), CLOTH, .035)
    m.add(skirt, SKIRT, .05)
    m.add(pick(tights, lambda c, w: w[:, FOOT].sum(1) > .45), SHOE, .03)
    m.add(pick(body, scalp), HAIR, lambda p, v: hair_push(p, v) * 1.05 + .05)
    m.add(long_hair, LONG, .02)
    return m


def tailor(self, out, points, a, b):
    """Брюки прямого кроя: ткань висит вокруг ноги трубой, икры и колени под ней не читаются. Метры."""
    src = np.array(self.source[a:b])
    heads, _ = joints(points)
    rest = BASE[src]
    legs = (rest[:, 1] < -.62) & (of(ARM + HAND)[src] < .1)
    for s, sign in (("L", 1), ("R", -1)):
        hip, knee, ankle = heads[AT[f"upperleg01.{s}"]], heads[AT[f"lowerleg01.{s}"]], heads[AT[f"foot.{s}"]]
        mine = np.flatnonzero(legs & (rest[:, 0] * sign > 0))
        p = out[a:b][mine]
        y = p[:, 1]
        t1, t2 = np.clip((hip[1] - y) / (hip[1] - knee[1]), 0, 1), np.clip((knee[1] - y) / (knee[1] - ankle[1]), 0, 1.25)
        axis = np.where((y > knee[1])[:, None], hip + (knee - hip) * t1[:, None], knee + (ankle - knee) * t2[:, None])
        axis[:, 2] = axis[:, 2] - .004 - .012 * t2
        side = p - axis
        side[:, 1] = 0
        far = np.linalg.norm(side, axis=1) + 1e-6
        d = side / far[:, None]
        # прямая труба: у колена 9.8 см, у низа 10.2, вперёд-назад чуть длиннее, спереди стрелка
        want = np.interp(t1 + np.minimum(t2, 1), (0, .35, 1, 1.5, 2), (.060, .094, .092, .089, .094))
        crease = .012 * np.exp(-(d[:, 0] / .16) ** 2) * np.clip(t1 * 3 - .6, 0, 1) * (d[:, 2] > 0)
        want = want * (1 + .10 * np.abs(d[:, 2])) + crease
        blend = np.clip(t1 * 3.2 - .35, 0, 1)
        new = np.maximum(far, want) * (1 - blend) + want * blend + .0
        new = np.where(blend > .99, np.maximum(want, far * .92 + .004), new)
        moved = axis + d * new[:, None]
        moved[:, 1] = y - .035 * smoothstep(.75, 1.0, t2)         # низ ложится на туфлю
        # складка над туфлей
        moved[:, [0, 2]] += (d[:, [0, 2]].T * .004 * np.sin(t2 * 22) * smoothstep(.7, .9, t2)).T
        out[np.arange(a, b)[mine]] = moved


def coat(self, out, points, a, b):
    """Пиджак: ткань натянута между выступами тела, а не обтягивает его. Метры.

    На каждой высоте берётся выпуклая оболочка туловища: ложбина спины, поясница и всё, что ниже, под ней
    пропадают. Плюс припуск на свободу, у пояса больше, к подолу расклешено."""
    from scipy.spatial import ConvexHull
    src = np.array(self.source[a:b])
    rest = BASE[src]
    arm = of(ARM + HAND)[src] + .5 * W[src][:, [AT["clavicle.L"], AT["clavicle.R"]]].sum(1) * (np.abs(rest[:, 0]) > 1.35)
    body_ = np.flatnonzero((rest[:, 1] > -.78) & (rest[:, 1] < 5.75) & (arm < .6))
    solid = np.flatnonzero((rest[:, 1] > -1.1) & (rest[:, 1] < 5.9) & (arm < .12))
    base = out[a:b].copy()
    new = base.copy()
    for i in body_:
        y = base[i, 1]
        near = base[solid][np.abs(base[solid][:, 1] - y) < .045][:, [0, 2]]
        if len(near) < 8:
            continue
        near = np.concatenate([near, near * [-1, 1]])
        hull = near[ConvexHull(near).vertices]
        middle = np.array([0, near[:, 1].mean()])
        d = base[i, [0, 2]] - middle
        far = np.linalg.norm(d) + 1e-6
        d /= far
        # луч из середины до оболочки
        best = 0
        for p, q in zip(hull, np.roll(hull, -1, axis=0)):
            e = q - p
            det = d[0] * -e[1] + e[0] * d[1]
            if abs(det) < 1e-9:
                continue
            t = ((p - middle)[0] * -e[1] + e[0] * (p - middle)[1]) / det
            u = (d[0] * (p - middle)[1] - d[1] * (p - middle)[0]) / det
            if t > 0 and -1e-6 <= u <= 1 + 1e-6:
                best = max(best, t)
        h = rest[i, 1]
        back = smoothstep(.1, -.6, d[1])
        ease = .008 + .010 * np.exp(-((h - 2.3) / 1.0) ** 2) * (1 + back) + .020 * smoothstep(.9, -.7, h)
        want = best + ease
        k = (1 - smoothstep(.12, .5, arm[i])) * (1 - .75 * smoothstep(5.0, 5.7, h))
        r = far * (1 - k) + max(want, far) * k
        new[i, [0, 2]] = middle + d * r
    # разгладить: ткань не держит мелочей
    index = {v: n for n, v in enumerate(src)}
    links = [set() for _ in src]
    for f in next(q for q, x, y in self.sets if x == a):
        for p, q in zip(f, f[1:] + f[:1]):
            links[index[p]].add(index[q])
            links[index[q]].add(index[p])
    soft = np.zeros(len(src))
    soft[body_] = (1 - smoothstep(.1, .6, arm[body_])) * smoothstep(-.78, -.45, rest[body_, 1]) * (1 - smoothstep(5.2, 5.75, rest[body_, 1]))
    for _ in range(5):
        mean = np.array([new[list(l)].mean(axis=0) if l else new[n] for n, l in enumerate(links)])
        new += (mean - new) * (.5 * soft)[:, None] * [1, .3, 1]
    out[a:b] = new


Mesh.tailor, Mesh.coat = tailor, coat


def pack(array, kind):
    return base64.b64encode(np.asarray(array, kind).tobytes()).decode()


LOOKS = {"man": [("caucasian", .15, -.25), ("caucasian", .75, .1), ("asian", .1, -.3), ("african", .25, 0), ("caucasian", .45, .35)],
         "woman": [("caucasian", 0, -.45), ("asian", .05, -.5), ("caucasian", .55, -.1), ("african", .1, -.35), ("caucasian", .25, -.55)]}
result = {"bones": [b.replace(".", "") for b in KEEP], "parents": parents}
for gender, made in (("man", man()), ("woman", woman())):
    src = np.array(made.source)
    skin = W[src].copy()
    bad = skin.sum(1) < 1e-6
    skin[bad, AT["head"]] = 1
    order = np.argsort(-skin, axis=1)[:, :4]
    top = np.take_along_axis(skin, order, 1)
    top /= top.sum(1, keepdims=True)
    heavy = np.round(top * 255).astype(int)
    heavy[:, 0] += 255 - heavy.sum(1)
    tris = np.array([t for f in made.quads for t in ([f[0], f[1], f[2]], [f[0], f[2], f[3]])])
    looks = []
    for race, age, weight in LOOKS[gender]:
        full = {race: .85, "caucasian": .15} if race != "caucasian" else {race: 1.0}
        points = shape(gender.replace("woman", "female").replace("man", "male") if gender == "man" else "female", full, age, weight)
        floor = points[:13380, 1].min()
        points[:, 1] -= floor
        points *= .1                    # дециметры → метры, стопы на нуле
        heads, tails = joints(points)
        for m in made.sets:
            pass
        push = made.push
        made.push = [p * .1 for p in push]
        placed = made.place(points)
        made.push = push
        looks.append({"at": pack(np.round(placed * 16000), "<i2"), "heads": np.round(heads, 4).tolist(), "tails": np.round(tails, 4).tolist(),
                      "race": race, "age": age, "tall": round(float(points[:13380, 1].max()), 3)})
    rest = BASE[src]
    result[gender] = {"count": len(src), "index": pack(tris, "<u2"), "part": pack(made.part, "u1"), "bone": pack(order, "u1"),
                      "weight": pack(heavy, "u1"), "rest": pack(np.round(rest * 3000), "<i2"), "looks": looks}
    print(gender, "вершин", len(src), "треугольников", len(tris), "рост", [k["tall"] for k in looks])
OUT.write_text("window.PEOPLE=" + json.dumps(result, separators=(",", ":")), encoding="utf-8")
print(OUT.stat().st_size // 1024, "КБ")
