"""«Из картинки»: персонаж обводится с самой картинки, без чужого ИИ.

Рисует не пересказ по словам, а сам оригинал: фон убираем, цвета сводим к палитре, VTracer обводит их кривыми.
Где на фигуре видны шея, просвет между ног и отставленные руки, голова, руки и ноги уходят в свои детали и двигаются
от суставов. Чего не видно, то остаётся частью туловища: лучше не двигать, чем оторвать кусок. Лицо, стиль и сложение LOVI
на такого персонажа не накладываются."""
import re
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from .. import toolwork, vectorize

TALL, WIDE = 46.0, 60.0           # рост и наибольшая ширина персонажа в его единицах
WORK = 420                        # высота, на которой обводим: мельче теряются черты, крупнее рисунок не влезает
SHAPES, LETTERS = 390, 84_000     # пределы описания персонажа (kin.check), с запасом
TRIES = ((420, 24, 5), (360, 18, 8), (300, 14, 10), (240, 12, 14), (200, 8, 18))      # высота, цвета, мелкий мусор
PATH = re.compile(r'<path d="([^"]+)" fill="(#[0-9A-Fa-f]{6})"(?: transform="translate\((-?[\d.]+),\s*(-?[\d.]+)\)")?')
TOKEN = re.compile(r"[A-Za-z]|-?(?:\d+(?:\.\d*)?|\.\d+)")
TAKES = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "Q": 4, "S": 4, "Z": 0}

JUMP = "M12 4v12M7 9l5-5l5 5M5 20h14"
NOTE = "M9 18V5l11-2v12M9 18a3 3 0 1 1-6 0a3 3 0 0 1 6 0zM20 15a3 3 0 1 1-6 0a3 3 0 0 1 6 0z"
NOD = "M5 9l7 7l7-7"
EYE = "M2 12c3-6 17-6 20 0c-3 6-17 6-20 0zM12 9a3 3 0 1 0 0 6a3 3 0 0 0 0-6z"
STRETCH = "M12 3v18M7 8l5-5l5 5M7 16l5 5l5-5"


class NeedNet(Exception):
    """Фон пёстрый: чтобы отделить героя, нужна нейросеть «Убрать фон»."""


def cut(image):
    """Картинка RGBA → она же, но всё вокруг героя прозрачно, и обрезана по нему."""
    image = image.convert("RGBA")
    alpha = np.asarray(image)[..., 3]
    if (alpha < 16).mean() < .02:                                # прозрачности нет: фон надо убрать самим
        data = np.asarray(image)[..., :3].astype(np.float32)
        rim = np.concatenate([data[0], data[-1], data[:, 0], data[:, -1]])
        plain = (np.abs(rim - np.median(rim, axis=0)).max(axis=1) < 28).mean() > .9
        if plain:
            image = vectorize.drop_backdrop(image, 34)
        elif toolwork.model_ready():
            mask = toolwork.raw_mask(toolwork.on_white(image)).resize(image.size, Image.LANCZOS)
            image = image.copy()
            image.putalpha(mask)
        else:
            raise NeedNet
    solid = np.asarray(image)[..., 3] > 127
    rows, cols = np.flatnonzero(solid.any(axis=1)), np.flatnonzero(solid.any(axis=0))
    if len(rows) < 8 or len(cols) < 8:
        raise toolwork.Failed("на картинке не нашлось героя: возьми ту, где он крупно и на простом фоне")
    return image.crop((int(cols[0]), int(rows[0]), int(cols[-1]) + 1, int(rows[-1]) + 1))


def neck(image):
    """Строка, где голова переходит в туловище, или None: тогда персонаж двигается целиком."""
    solid = np.asarray(image)[..., 3] > 127
    wide = solid.sum(axis=1).astype(np.float32)
    high = len(wide)
    low, top = int(high * .25), int(high * .68)
    if top - low < 4:
        return None
    wide = np.convolve(wide, np.ones(5) / 5, "same")
    at = low + int(wide[low:top].argmin())
    if at <= low or at >= top - 1:
        return None
    head, body = wide[:at].max(), wide[at:].max()
    return at if wide[at] < .7 * min(head, body) else None


def road(d, dx, dy, scale, left, floor):
    """Путь из SVG (в том числе с относительными командами) → путь в координатах персонажа, только M L C Z."""
    tokens, out = TOKEN.findall(d), []
    n, command, at, start = 0, "M", (0.0, 0.0), (0.0, 0.0)

    def write(x, y):
        for value in ((x + dx - left) * scale, (y + dy - floor) * scale):
            out.append(f"{value:.2f}".rstrip("0").rstrip("."))
    while n < len(tokens):
        if tokens[n].isalpha():
            command = tokens[n]
            n += 1
        kind, relative = command.upper(), command.islower()
        if kind == "Z":
            out.append("Z")
            at = start
            command = "M"
            continue
        take = TAKES[kind]
        values = [float(v) for v in tokens[n:n + take]]
        n += take
        base = at if relative else (0.0, 0.0)
        if kind == "H":
            points = [(values[0] + base[0], at[1])]
        elif kind == "V":
            points = [(at[0], values[0] + base[1])]
        else:
            points = [(values[i] + base[0], values[i + 1] + base[1]) for i in range(0, take, 2)]
        out.append("L" if kind in "HV" else kind)
        for x, y in points:
            write(x, y)
        at = points[-1]
        if kind == "M":
            start = at
            command = "l" if relative else "L"      # числа после M без буквы — это отрезки
    return " ".join(out)


def shapes(flat, mask, speckle, scale, left, floor):
    """Кусок сведённой в палитру картинки (только точки из mask) → фигуры в координатах персонажа."""
    data = np.asarray(flat).copy()
    data[~mask] = 0
    svg = vectorize.trace(Image.fromarray(data, "RGBA"), "art", 1, flat.size, speckle)
    return [{"path": road(d, float(dx or 0), float(dy or 0), scale, left, floor), "fill": fill} for d, fill, dx, dy in PATH.findall(svg)]


# --- где руки и ноги -------------------------------------------------------------
def runs(row):
    """Сплошные отрезки строки: [(начало, конец)]."""
    edges = np.flatnonzero(np.diff(np.concatenate([[0], row.astype(np.int8), [0]])))
    return [(a, b) for a, b in zip(edges[::2], edges[1::2]) if b - a > 1]


def pieces(mask):
    """Отдельные пятна маски, крупные первыми."""
    found, left = [], mask.copy()
    while left.any() and len(found) < 40:
        field = Image.fromarray(np.where(left, 255, 0).astype(np.uint8), "L").copy()     # copy: в общий с numpy кусок не залить
        y, x = np.unravel_index(left.argmax(), left.shape)
        ImageDraw.floodfill(field, (int(x), int(y)), 128)
        one = np.asarray(field) == 128
        if not one.any():
            break
        found.append(one)
        left &= ~one
    return sorted(found, key=lambda one: -int(one.sum()))


def crotch(solid):
    """(строка, где ноги расходятся; колонка просвета) или None: юбка, один низ, ноги вместе."""
    high, wide = solid.shape
    middle = float(np.nonzero(solid)[1].mean())
    top, gaps, missed = None, [], 0
    for y in range(high - 1, int(high * .45), -1):
        found = runs(solid[y])
        gap = [(b + c) / 2 for (_, b), (c, _) in zip(found, found[1:]) if abs((b + c) / 2 - middle) < wide * .14]
        if gap:
            top, missed = y, 0
            gaps.append(min(gap, key=lambda v: abs(v - middle)))
        elif gaps:
            missed += 1
            if missed > 2:
                break
        elif y < high * .9:                     # у самого низа просвета может не быть (сомкнутые ступни), выше — уже нет ног
            break
    if top is None or not high * .08 <= high - top <= high * .52:
        return None
    return top, int(np.median(gaps))


def limbs(image):
    """Маски частей тела и суставы: {имя: (маска, (x, y) сустава)}. Что не нашлось — остаётся в туловище."""
    solid = np.asarray(image)[..., 3] > 127
    high, wide = solid.shape
    rows, cols = np.mgrid[0:high, 0:wide]
    at, legs = neck(image), crotch(solid)
    over = max(3, high // 60)                    # заход внахлёст: при повороте не видно щели
    found, taken = {}, np.zeros_like(solid)
    head = solid & (rows < at + over) if at is not None else None
    if head is not None:
        found["head"] = (head, (float(np.nonzero(solid[at])[0].mean()), at))
        taken |= solid & (rows < at - over)
    start = at + over if at is not None else int(high * .34)
    end = legs[0] if legs else int(high * .72)
    middle = legs[1] if legs else int(np.median(np.nonzero(solid)[1]))
    widths = [next((b - a for a, b in runs(solid[y]) if a <= middle < b), 0) for y in range(start, max(start + 1, end))]
    widths = [w for w in widths if w]
    if widths:                                   # руки: то, что торчит за туловище
        half = np.median(widths) / 2 + 1
        outside = solid & (rows >= start - over) & (np.abs(cols - middle) > half)
        for one in pieces(outside)[:6]:
            ys, xs = np.nonzero(one)
            side = "armL" if xs.mean() < middle else "armR"
            reach = np.abs(xs - middle).max() - half
            if side in found or one.sum() < solid.sum() * .012 or reach < wide * .07 or ys.min() > start + (end - start) * .55:
                continue
            near = np.abs(xs - middle) <= np.abs(xs - middle).min() + 2
            joint = (float(xs[near].mean()), float(ys[near].min() + over))
            cap = solid & ((cols - joint[0]) ** 2 + (rows - joint[1]) ** 2 <= (over * 2) ** 2)
            found[side] = (one | cap, joint)
            taken |= one
    if legs:
        low = solid & (rows >= legs[0] - over) & ~taken
        for name, half_ in (("legL", low & (cols < legs[1])), ("legR", low & (cols >= legs[1]))):
            big = pieces(half_)[:1]
            if big and big[0].sum() > solid.sum() * .02:
                xs = np.nonzero(big[0][legs[0]:legs[0] + over * 2])[1]
                found[name] = (half_, (float(xs.mean()) if len(xs) else float(legs[1]), legs[0]))
        if "legL" in found and "legR" in found:
            taken |= solid & (rows >= legs[0] + over)
        else:
            found.pop("legL", None)
            found.pop("legR", None)
    found["body"] = (solid & ~taken, (float(middle), (start + end) / 2))
    return found


def parts_of(name, found, at, parent=None, role="body"):
    """В одной детали не больше 40 фигур: остальные — в следующих, прицепленных к первой."""
    return [{"id": name if not n else f"{name}{n}", "role": role if not n else "extra", "at": at, "clean": True,
             "in": parent if not n else name, "draw": found[start:start + 40]}
            for n, start in enumerate(range(0, len(found), 40))]


def acts(has):
    """Пять занятий из того, что у этого персонажа есть: руки, ноги, голова."""
    arm, legs, head = "armR" in has or "armL" in has, "legL" in has and "legR" in has, "head" in has
    hand = "armR" if "armR" in has else "armL"
    side = 1 if hand == "armR" else -1
    jump = {"hero": {"y": [[0, 0], [.2, 0], [.45, -13], [.7, 0], [1, 0]], "tall": [[0, 1], [.18, .85], [.32, 1.1], [.7, .86], [.82, 1], [1, 1]],
                     "wide": [[0, 1], [.18, 1.1], [.32, .94], [.7, 1.1], [.82, 1], [1, 1]]}}
    dance = {"hero": {"turn": [[0, -6], [.5, 6], [1, -6]], "y": [[0, 0], [.25, -4], [.5, 0], [.75, -4], [1, 0]]}}
    stretch = {"hero": {"tall": [[0, 1], [.35, 1.09], [.6, 1.09], [.85, .97], [1, 1]], "wide": [[0, 1], [.35, .95], [.6, .95], [.85, 1.02], [1, 1]]}}
    for name, way in (("armL", 1), ("armR", -1)):
        if name in has:                          # руки: взлёт в прыжке, поочерёдно в танце, вверх в потягушках
            jump[name] = {"turn": [[0, 0], [.18, -18 * way], [.45, 105 * way], [.75, 0], [1, 0]]}
            dance[name] = {"turn": [[0, 80 * way if way > 0 else 0], [.5, 0 if way > 0 else 80 * way], [1, 80 * way if way > 0 else 0]]}
            stretch[name] = {"turn": [[0, 0], [.35, 120 * way], [.6, 128 * way], [.9, 0], [1, 0]]}
    if legs:
        dance["legL"] = {"turn": [[0, 14], [.25, 0], [1, 14]]}
        dance["legR"] = {"turn": [[0, 0], [.5, -14], [.75, 0], [1, 0]]}
        jump["legL"] = {"turn": [[0, 0], [.45, 18], [.75, 0], [1, 0]]}
        jump["legR"] = {"turn": [[0, 0], [.45, -18], [.75, 0], [1, 0]]}
    if head:
        dance["head"] = {"turn": [[0, 8], [.5, -8], [1, 8]]}
        stretch["head"] = {"turn": [[0, 0], [.4, -9], [.65, -9], [1, 0]]}
    if arm:
        wave = {hand: {"turn": [[0, 0], [.18, -125 * side], [.34, -158 * side], [.5, -118 * side], [.66, -158 * side], [.82, -125 * side], [1, 0]]}}
        if head:
            wave["head"] = {"turn": [[0, 0], [.2, 7 * side], [.8, 7 * side], [1, 0]]}
        third = ("Машет", NOD, "happy", 2.2, wave)
    else:
        nod = {"head": {"turn": [[0, 0], [.25, 11], [.45, -3], [.65, 9], [1, 0]]}} if head else {"hero": {"tall": [[0, 1], [.25, .93], [.45, 1.03], [.65, .94], [1, 1]]}}
        third = ("Кивает", NOD, "calm", 1.8, nod)
    look = {"head": {"turn": [[0, 0], [.2, -12], [.45, -12], [.6, 12], [.85, 12], [1, 0]]}} if head else {"hero": {"turn": [[0, 0], [.25, -7], [.5, 0], [.75, 7], [1, 0]]}}
    rows = (("Прыгает", JUMP, "happy", 1.6, jump), ("Пританцовывает", NOTE, "happy", 1.2, dance), third,
            ("Осматривается", EYE, "wow", 3.2, look), ("Тянется", STRETCH, "sleepy", 2.6, stretch))
    return [{"name": name, "icon": icon, "mood": mood, "loop": loop, "parts": parts} for name, icon, mood, loop, parts in rows]


ORDER = (("legL", "leg", "l", None), ("legR", "leg", "r", None), ("body", "body", "", None), ("head", "head", "", "body"),
         ("armL", "arm", "l", "body"), ("armR", "arm", "r", "body"))


def build(image, name, height, colours, speckle):
    small = image if image.height == height else image.resize((max(8, round(image.width * height / image.height)), height), Image.LANCZOS)
    scale = min(TALL / small.height, WIDE / small.width)
    left, floor = small.width / 2, small.height
    flat, _ = vectorize.flatten(small, "art", colours)          # палитра одна на всех: куски сходятся цвет в цвет
    cut_ = limbs(small)
    parts = []
    for part, role, side, parent in ORDER:
        if part not in cut_:
            continue
        mask, (x, y) = cut_[part]
        found = shapes(flat, mask, speckle, scale, left, floor)
        made = parts_of(part, found, [round((x - left) * scale, 2), round((y - floor) * scale, 2)], parent, role)
        for one in made[:1]:
            one["side"], one["clean"] = side, part.startswith(("head", "arm"))
        parts += made
    return {"name": name, "note": "с картинки", "gait": "waddle" if "legL" not in cut_ else "step", "free": True, "traced": True,
            "parts": parts, "acts": acts({p["id"] for p in parts})}


def size(data):
    drawn = [f for part in data["parts"] for f in part["draw"]]
    return len(drawn), sum(len(f["path"]) for f in drawn), max((len(f["path"]) for f in drawn), default=0)


def from_picture(path, name=""):
    """Файл картинки → описание персонажа. NeedNet — сначала нужна нейросеть для фона."""
    image, _ = toolwork.load_picture(str(path), 1600)
    image = cut(image)
    name = (name or Path(path).stem).replace("_", " ").strip()[:14] or "С картинки"
    if not re.search(r"[^\W\d_]{2}", name) or re.match(r"(?i)(img|image|photo|screenshot|снимок|фото)\b", name):
        name = "С картинки"
    for height, colours, speckle in TRIES:
        data = build(image, name, height, colours, speckle)
        many, letters, longest = size(data)
        if data["parts"] and many <= SHAPES and letters <= LETTERS and longest <= 16_000:
            data["colors"] = dict(zip(("main", "second", "third"), dict.fromkeys(f["fill"] for p in data["parts"] for f in p["draw"])))
            return data
    raise toolwork.Failed("картинка слишком пёстрая: возьми рисунок попроще или фото героя крупным планом")
