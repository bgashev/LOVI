"""«Из картинки»: персонаж обводится с самой картинки, без чужого ИИ.

Рисует не пересказ по словам, а сам оригинал: фон убираем, цвета сводим к палитре, VTracer обводит их кривыми.
Если у фигуры есть шея, голова уходит в свою деталь и может кивать. Всё остальное оживляет программа: ходит вразвалку,
прыгает, танцует. Лицо, стиль и сложение LOVI на такого персонажа не накладываются."""
import re
from pathlib import Path

import numpy as np
from PIL import Image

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


def shapes(image, colours, speckle, scale, left, floor):
    """Кусок картинки → фигуры в координатах персонажа."""
    flat, _ = vectorize.flatten(image, "art", colours)
    svg = vectorize.trace(flat, "art", 1, flat.size, speckle)
    return [{"path": road(d, float(dx or 0), float(dy or 0), scale, left, floor), "fill": fill} for d, fill, dx, dy in PATH.findall(svg)]


def parts_of(name, found, at, parent=None, role="body"):
    """В одной детали не больше 40 фигур: остальные — в следующих, прицепленных к первой."""
    return [{"id": name if not n else f"{name}{n}", "role": role if not n else "extra", "at": at, "clean": True,
             "in": parent if not n else name, "draw": found[start:start + 40]}
            for n, start in enumerate(range(0, len(found), 40))]


def acts(head):
    nod = {"head": {"turn": [[0, 0], [.25, 11], [.45, -3], [.65, 9], [1, 0]]}} if head else {"hero": {"tall": [[0, 1], [.25, .93], [.45, 1.03], [.65, .94], [1, 1]]}}
    look = {"head": {"turn": [[0, 0], [.2, -10], [.45, -10], [.6, 10], [.85, 10], [1, 0]]}} if head else {"hero": {"turn": [[0, 0], [.25, -7], [.5, 0], [.75, 7], [1, 0]]}}
    dance = {"hero": {"turn": [[0, -8], [.5, 8], [1, -8]], "y": [[0, 0], [.25, -4], [.5, 0], [.75, -4], [1, 0]]}}
    if head:
        dance["head"] = {"turn": [[0, 7], [.5, -7], [1, 7]]}
    return [{"name": "Прыгает", "icon": JUMP, "loop": 1.6, "mood": "happy",
             "parts": {"hero": {"y": [[0, 0], [.2, 0], [.45, -13], [.7, 0], [1, 0]], "tall": [[0, 1], [.18, .85], [.32, 1.1], [.7, .86], [.82, 1], [1, 1]],
                                "wide": [[0, 1], [.18, 1.1], [.32, .94], [.7, 1.1], [.82, 1], [1, 1]]}}},
            {"name": "Пританцовывает", "icon": NOTE, "loop": 1.2, "mood": "happy", "parts": dance},
            {"name": "Кивает", "icon": NOD, "loop": 1.8, "mood": "calm", "parts": nod},
            {"name": "Осматривается", "icon": EYE, "loop": 3.2, "mood": "wow", "parts": look},
            {"name": "Тянется", "icon": STRETCH, "loop": 2.6, "mood": "sleepy",
             "parts": {"hero": {"tall": [[0, 1], [.35, 1.13], [.6, 1.13], [.85, .96], [1, 1]], "wide": [[0, 1], [.35, .92], [.6, .92], [.85, 1.03], [1, 1]]}}}]


def build(image, name, height, colours, speckle):
    small = image if image.height == height else image.resize((max(8, round(image.width * height / image.height)), height), Image.LANCZOS)
    scale = min(TALL / small.height, WIDE / small.width)
    left, floor = small.width / 2, small.height
    at = neck(small)
    y = lambda row: round((row - floor) * scale, 2)
    if at is None:
        parts = parts_of("body", shapes(small, colours, speckle, scale, left, floor), [0, y(small.height * .5)])
    else:
        over = max(3, small.height // 60)                        # заход внахлёст: при кивке не видно щели
        body = small.copy()
        body.paste((0, 0, 0, 0), (0, 0, small.width, at - over))
        head = small.copy()
        head.paste((0, 0, 0, 0), (0, at + over, small.width, small.height))
        parts = (parts_of("body", shapes(body, colours, speckle, scale, left, floor), [0, y(at + (small.height - at) / 2)])
                 + parts_of("head", shapes(head, colours, speckle, scale, left, floor), [0, y(at)], role="head"))
    return {"name": name, "note": "с картинки", "gait": "waddle", "free": True, "traced": True, "parts": parts, "acts": acts(at is not None)}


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
