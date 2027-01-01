"""Цветокоррекция Cut: Log → обычный цвет, колёса, кривые, LUT. Всё это точка в точку, поэтому сводится в одну таблицу 3D:
по ней же красится кадр в окне и (файлом .cube через lut3d) готовый ролик. Расхождений между ними быть не может."""
import functools
import hashlib
import json
import math
import os
import tempfile

import numpy as np
from PySide6.QtGui import QColor, QImage

from . import matte

# Формулы кривых и цветовые охваты — из открытых описаний Apple, Sony, Panasonic, Canon и DJI
CAMS = (("", "Обычное видео"), ("apple", "Apple Log"), ("slog3", "S-Log3"), ("dlog", "D-Log"), ("vlog", "V-Log"), ("clog3", "C-Log3"))
WHITE = (.3127, .3290)
GAMUT = {"709": ((.64, .33), (.30, .60), (.15, .06)), "apple": ((.708, .292), (.170, .797), (.131, .046)), "slog3": ((.766, .275), (.225, .800), (.089, -.087)),
         "dlog": ((.71, .31), (.21, .88), (.09, -.08)), "vlog": ((.730, .280), (.165, .840), (.100, -.030)), "clog3": ((.740, .270), (.170, 1.140), (.080, -.100))}
LINE = [[0.0, 0.0], [.25, .25], [.75, .75], [1.0, 1.0]]
ZERO = {"cam": "", "lut": "", "mix": 100, "wheels": [[0.0, 0.0, 0.0] for _ in range(4)], "curves": [LINE] * 4,
        "exposure": 0, "temp": 0, "tint": 0, "con": 0, "pivot": 44, "sat": 50, "pick": {}}
# выборочная коррекция: кого красим (цвет и/или окно) и как
PICK = {"color": "", "range": 35, "soft": 40, "shape": "", "x": .5, "y": .5, "w": .5, "h": .5, "edge": .2, "invert": False,
        "exposure": 0, "temp": 0, "sat": 50, "hue": 0}
PICK_LIMITS = (("range", 0, 100), ("soft", 0, 100), ("x", 0, 1), ("y", 0, 1), ("w", .04, 2), ("h", .04, 2), ("edge", 0, 1),
               ("exposure", -100, 100), ("temp", -100, 100), ("sat", 0, 100), ("hue", -100, 100))
SIDE = 65                    # узлов по стороне: для окна берём ближайший, для ролика FFmpeg сам смешивает соседние


def number(value, low, high, start):
    ok = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    return max(low, min(high, value)) if ok else start


def clean_pick(data):
    """Пусто, пока не выбран ни цвет, ни окно."""
    if not isinstance(data, dict):
        return {}
    colour, shape = data.get("color"), data.get("shape")
    colour = colour.upper() if isinstance(colour, str) and len(colour) == 7 and QColor(colour).isValid() else ""
    shape = shape if shape in dict(matte.SHAPES) else ""
    if not (colour or shape):
        return {}
    out = {"color": colour, "shape": shape, "invert": bool(data.get("invert"))}
    for name, low, high in PICK_LIMITS:
        out[name] = number(data.get(name), low, high, PICK[name])
    return out


def windowed(data):
    """Настройки окна для маски или None: тогда всё укладывается в одну таблицу."""
    pick = (data or {}).get("pick") or {}
    if not pick.get("shape"):
        return None
    return {"shape": pick["shape"], "x": pick["x"], "y": pick["y"], "w": pick["w"], "h": pick["h"], "soft": pick["edge"], "invert": pick["invert"]}


def clean(data):
    """Настройки из файла проекта: всё чужое и кривое меняем на «как снято». Пустой словарь — цвет не трогали."""
    if not isinstance(data, dict) or not data:
        return {}
    out = {"cam": data.get("cam") if data.get("cam") in dict(CAMS) else "", "lut": data.get("lut") if isinstance(data.get("lut"), str) else "",
           "mix": number(data.get("mix"), 0, 100, 100), "exposure": number(data.get("exposure"), -100, 100, 0), "temp": number(data.get("temp"), -100, 100, 0),
           "tint": number(data.get("tint"), -100, 100, 0), "con": number(data.get("con"), -100, 100, 0), "pivot": number(data.get("pivot"), 0, 100, 44),
           "sat": number(data.get("sat"), 0, 100, 50)}
    wheels = data.get("wheels") if isinstance(data.get("wheels"), list) and len(data["wheels"]) == 4 else ZERO["wheels"]
    out["wheels"] = [[number(w[0], -1, 1, 0.0), number(w[1], -1, 1, 0.0), number(w[2], -.3, .3, 0.0)] if isinstance(w, list) and len(w) == 3 else [0.0, 0.0, 0.0] for w in wheels]
    curves = data.get("curves") if isinstance(data.get("curves"), list) and len(data["curves"]) == 4 else [LINE] * 4
    out["curves"] = [[[number(p[0], 0, 1, 0.0), number(p[1], 0, 1, 0.0)] for p in c[:16] if isinstance(p, list) and len(p) == 2] if isinstance(c, list) and len(c) >= 2 else LINE for c in curves]
    out["curves"] = [c if len(c) >= 2 else LINE for c in out["curves"]]
    out["pick"] = clean_pick(data.get("pick"))
    return {} if out == {**ZERO, "curves": [LINE] * 4} else out


def full(data):
    """Все настройки разом, своими копиями: их можно менять."""
    return json.loads(json.dumps({**ZERO, **(data or {})}))


def to_xyz(gamut):
    xyz = np.array([[x / y, 1.0, (1 - x - y) / y] for x, y in GAMUT[gamut]]).T
    x, y = WHITE
    return xyz * np.linalg.solve(xyz, np.array([x / y, 1.0, (1 - x - y) / y]))


def linear(x, cam):
    """Значения файла 0…1 → свет, который был перед камерой."""
    if cam == "apple":
        r0, rt, c, beta, gamma, delta = -.05641088, .01, 47.28711236, .00964052, .08550479, .69336945
        edge = c * (rt - r0) ** 2
        return np.where(x >= edge, np.exp2((x - delta) / gamma) - beta, np.sqrt(np.maximum(x, 0) / c) + r0)
    if cam == "slog3":
        return np.where(x >= 171.2102946929 / 1023, 10 ** ((x * 1023 - 420) / 261.5) * .19 - .01, (x * 1023 - 95) * .01125 / (171.2102946929 - 95))
    if cam == "vlog":
        return np.where(x < .181, (x - .125) / 5.6, 10 ** ((x - .598206) / .241514) - .00873)
    if cam == "dlog":
        return np.where(x <= .14, (x - .0929) / 6.025, (10 ** (3.89616 * x - 2.27752) - .0108) / .9892)
    if cam == "clog3":
        low = -(10 ** ((.12783901 - x) / .36726845) - 1) / 14.98325
        high = (10 ** ((x - .12240537) / .36726845) - 1) / 14.98325
        return .9 * np.where(x < .097465473, low, np.where(x <= .15277891, (x - .12512219) / 1.9754798, high))
    return x


def display(light):
    """Свет → обычный экран с мягким сгибом в светах (приближение ACES): серая карта встаёт около 41%."""
    v = np.maximum(light, 0) * .6
    return np.clip(v * (2.51 * v + .03) / (v * (2.43 * v + .59) + .14), 0, 1) ** (1 / 2.2)


def spline(points):
    """Плавная кривая через точки: 256 значений."""
    p = sorted(points)
    xs, ys = np.array([a for a, _ in p]), np.array([b for _, b in p])
    keep = np.concatenate(([True], np.diff(xs) > 1e-4))
    xs, ys = xs[keep], ys[keep]
    at = np.linspace(0, 1, 256)
    if len(xs) < 2:
        return at
    slope = np.gradient(ys, xs)
    k = np.clip(np.searchsorted(xs, at, "right") - 1, 0, len(xs) - 2)
    h = xs[k + 1] - xs[k]
    u = np.clip((at - xs[k]) / h, 0, 1)
    u2, u3 = u * u, u * u * u
    return np.clip((2 * u3 - 3 * u2 + 1) * ys[k] + (u3 - 2 * u2 + u) * h * slope[k] + (3 * u2 - 2 * u3) * ys[k + 1] + (u3 - u2) * h * slope[k + 1], 0, 1)


def tint_of(x, y):
    """Куда на колесе, того цвета и больше: (красный, зелёный, синий)."""
    far, turn = math.hypot(x, y), math.atan2(y, x)
    return np.array([far * math.cos(turn - o) for o in (0, -2.094, 2.094)])


@functools.lru_cache(maxsize=8)
def _file(path, stamp):
    """Чужой .cube: (сторона, таблица [синий][зелёный][красный] → RGB). Не таблица 3D — ValueError."""
    side, rows, low, high = 0, [], np.zeros(3), np.ones(3)
    with open(path, encoding="utf-8", errors="replace") as file:
        for line in file:
            part = line.split()
            if not part or part[0].startswith("#"):
                continue
            if part[0] == "LUT_3D_SIZE":
                side = int(part[1])
                if not 2 <= side <= 129:
                    raise ValueError("слишком большая таблица")
            elif part[0] == "DOMAIN_MIN":
                low = np.array(part[1:4], float)
            elif part[0] == "DOMAIN_MAX":
                high = np.array(part[1:4], float)
            elif part[0][0] in "-.0123456789":
                rows.append(part[:3])
                if len(rows) > 129 ** 3:
                    break
    if not side or len(rows) != side ** 3:
        raise ValueError("это не 3D LUT в формате .cube")
    table = np.array(rows, np.float32).reshape(side, side, side, 3)
    if not np.isfinite(table).all() or not (high > low).all():
        raise ValueError("в таблице есть нечисловые значения")
    return side, table, low, high


def read_cube(path):
    return _file(path, os.stat(path).st_mtime_ns)


def through(rgb, path):
    """Прогнать цвета (N×3) через чужой LUT, смешивая соседние узлы."""
    side, table, low, high = read_cube(path)
    at = np.clip((rgb - low) / (high - low), 0, 1) * (side - 1)
    base = np.minimum(at.astype(np.int32), side - 2)
    part = at - base
    out = np.zeros_like(rgb)
    for r in (0, 1):
        for g in (0, 1):
            for b in (0, 1):
                weight = (part[:, 0] if r else 1 - part[:, 0]) * (part[:, 1] if g else 1 - part[:, 1]) * (part[:, 2] if b else 1 - part[:, 2])
                out += table[base[:, 2] + b, base[:, 1] + g, base[:, 0] + r] * weight[:, None]
    return out


# Свои образы: считаются формулами, поэтому ни чужих файлов, ни чужих лицензий
LOOKS = (("look:teal", "Тил и оранж"), ("look:film", "Тёплая плёнка"), ("look:cold", "Холодный"), ("look:bleach", "Выбеленный"), ("look:mono", "Чёрно-белый"))


def look(rgb, name):
    light = (rgb @ np.array([.2126, .7152, .0722]))[:, None]
    soft = rgb * rgb * (3 - 2 * rgb)                              # мягкий S-контраст
    if name == "look:teal":
        out = rgb + (soft - rgb) * .35
        return out + np.clip(1 - light * 2, 0, 1) * np.array([-.05, .012, .05]) + np.clip(light * 2 - .7, 0, 1) * (1 - light) * np.array([.14, .03, -.10])
    if name == "look:film":
        out = .035 + (rgb + (soft - rgb) * .3) * .945
        return out + np.array([.03, .006, -.028]) * (1 - np.abs(light * 2 - 1) * .5)
    if name == "look:cold":
        return light + (rgb - light) * .82 + np.array([-.03, .0, .045]) * (1 - light * .6)
    if name == "look:bleach":
        return light + (soft - light) * .5 + (soft - rgb) * .25
    if name == "look:mono":
        return np.repeat(light + (light * light * (3 - 2 * light) - light) * .45, 3, 1)
    return rgb


def hues(rgb):
    """(тон в градусах, насыщенность, яркость) для N×3."""
    high, low = rgb.max(1), rgb.min(1)
    span = high - low
    safe = np.where(span > 0, span, 1)
    r, g, b = rgb[:, 0], rgb[:, 1], rgb[:, 2]
    hue = np.where(high == r, (g - b) / safe, np.where(high == g, 2 + (b - r) / safe, 4 + (r - g) / safe)) * 60 % 360
    return hue, span / np.where(high > 0, high, 1), rgb @ np.array([.2126, .7152, .0722])


def qualified(rgb, pick):
    """Квалификатор: насколько каждый цвет (после основной коррекции) попадает в выбранный, 0…1."""
    if not pick.get("color"):
        return np.ones(len(rgb))
    c = QColor(pick["color"])
    want = np.array([[c.redF(), c.greenF(), c.blueF()]])
    (hue, sat, light), (h0, s0, l0) = hues(rgb), hues(want)
    soft = .004 + pick["soft"] / 100
    if s0[0] < .12:                      # выбрали серое, белое или чёрное: тон ничего не значит, берём по яркости
        width = .03 + pick["range"] / 100 * .3
        return np.clip((width - np.abs(light - l0[0])) / (soft * .3) + 1, 0, 1) * np.clip((.35 - sat) / .15, 0, 1)
    width = 5 + pick["range"] * .75      # градусы в каждую сторону
    far = np.abs((hue - h0[0] + 180) % 360 - 180)
    return np.clip((width - far) / (soft * 50) + 1, 0, 1) * np.clip((sat - .08) / .14, 0, 1)


def adjusted(rgb, pick):
    """Что делаем с выбранным: оттенок → насыщенность → экспозиция → температура."""
    turn = pick["hue"] / 100 * math.pi
    c, s = math.cos(turn), math.sin(turn) / math.sqrt(3)
    a, up, down = c + (1 - c) / 3, (1 - c) / 3 + s, (1 - c) / 3 - s
    out = rgb @ np.array([[a, down, up], [up, a, down], [down, up, a]]).T
    grey = (out @ np.array([.2126, .7152, .0722]))[:, None]
    out = np.clip(grey + (out - grey) * (pick["sat"] / 50), 0, 1) * 2.0 ** (pick["exposure"] / 50 / 2.2)
    return np.clip(out + np.array([.1, 0, -.1]) * pick["temp"] / 100, 0, 1)


def selection(image, data):
    """Что выделено (QImage после основной коррекции): выбранное в цвете, остальное приглушённо-серым."""
    pick = (data or {}).get("pick") or {}
    base = apply(image, {**data, "pick": {}} if data else data).convertToFormat(QImage.Format_ARGB32)
    wide, high = base.width(), base.height()
    pixels = np.frombuffer(base.constBits(), np.uint8).reshape(high, base.bytesPerLine() // 4, 4)[:, :wide].copy()
    rgb = pixels[..., 2::-1].reshape(-1, 3) / 255
    weight = qualified(rgb, pick).reshape(high, wide)
    window = windowed(data)
    if window:
        weight = weight * matte._shaped(high, wide, window)
    grey = (pixels[..., :3] @ np.array([.0722, .7152, .2126]) * .25 + 90)[..., None]
    pixels[..., :3] = grey + (pixels[..., :3] - grey) * weight[..., None] + .5
    return QImage(pixels.tobytes(), wide, high, wide * 4, QImage.Format_ARGB32).copy()


def colours(rgb, data):
    """Вся цепочка для N×3 значений 0…1: вход → колёса → тон → кривые → LUT."""
    s = full(data)
    gain = 2.0 ** (s["exposure"] / 50)
    if s["cam"]:
        turn = np.linalg.solve(to_xyz("709"), to_xyz(s["cam"]))
        out = display((linear(rgb, s["cam"]) @ turn.T) * gain)
    else:
        out = np.clip(rgb * gain ** (1 / 2.2), 0, 1)
    wheels = s["wheels"]
    t = [tint_of(w[0], w[1]) for w in wheels]
    m = [w[2] for w in wheels]
    out = out * (1 + t[2] * .3 + m[2] * 1.6) + (t[0] * .18 + m[0]) * (1 - out) + (t[3] * .14 + m[3])
    out = np.clip(out, 0, 1.5) ** (2.0 ** -(t[1] * .5 + m[1] * 1.6))
    out = out + np.array([.1, 0, -.1]) * s["temp"] / 100 + np.array([.04, -.07, .04]) * s["tint"] / 100
    pivot = s["pivot"] / 100
    out = (out - pivot) * (1 + s["con"] / 130) + pivot
    grey = (out @ np.array([.2126, .7152, .0722]))[:, None]
    out = np.clip(grey + (out - grey) * (s["sat"] / 50), 0, 1)
    main = spline(s["curves"][0])
    at = np.linspace(0, 1, 256)
    for n in range(3):
        out[:, n] = np.interp(np.interp(out[:, n], at, main), at, spline(s["curves"][n + 1]))
    if s["lut"].startswith("look:"):
        out = out + (np.clip(look(out, s["lut"]), 0, 1) - out) * (s["mix"] / 100)
    elif s["lut"] and os.path.isfile(s["lut"]) and s["mix"] > 0:
        try:
            out = out + (through(out, s["lut"]) - out) * (s["mix"] / 100)
        except (OSError, ValueError):
            pass                                          # таблицу подменили или испортили: красим без неё
    out = np.clip(out, 0, 1)
    pick = s["pick"]
    if pick.get("color") or pick.get("shape"):            # окно накладывается отдельно, см. apply и filters
        out = out + (adjusted(out, pick) - out) * qualified(out, pick)[:, None]
    return np.clip(out, 0, 1)


def key(data):
    if not data:
        return ""
    stamp = os.stat(data["lut"]).st_mtime_ns if data.get("lut") and os.path.isfile(data["lut"]) else 0
    return json.dumps(data, sort_keys=True) + str(stamp)


@functools.lru_cache(maxsize=8)
def _lattice(text, side=SIDE):
    data = json.loads(text[:text.rfind("}") + 1])
    axis = np.linspace(0, 1, side)
    b, g, r = np.meshgrid(axis, axis, axis, indexing="ij")          # в .cube быстрее всех бежит красный
    return colours(np.stack((r.ravel(), g.ravel(), b.ravel()), 1), data).astype(np.float32)


def apply(image, data, side=SIDE):
    """QImage в новых красках. side поменьше — пока тянут ручку: считается в разы быстрее."""
    if not data or image.isNull():
        return image
    window = windowed(data)
    if not window:
        return _painted(image, data, side)
    base, over = _painted(image, {**data, "pick": {}}, side), _painted(image, data, side)
    wide, high = base.width(), base.height()
    a, b = (np.frombuffer(i.constBits(), np.uint8).reshape(high, i.bytesPerLine() // 4, 4)[:, :wide] for i in (base, over))
    weight = matte._shaped(high, wide, window)[..., None]
    out = a.copy()
    out[..., :3] = a[..., :3] + (b[..., :3].astype(np.float32) - a[..., :3]) * weight + .5
    return QImage(out.tobytes(), wide, high, wide * 4, QImage.Format_ARGB32).copy()


def _painted(image, data, side):
    image = image.convertToFormat(QImage.Format_ARGB32)
    wide, high = image.width(), image.height()
    pixels = np.frombuffer(image.constBits(), np.uint8).reshape(high, image.bytesPerLine() // 4, 4)[:, :wide]
    table = (_lattice(key(data), side) * 255 + .5).astype(np.uint8)[:, ::-1]          # в памяти порядок синий, зелёный, красный
    step = (np.arange(256) * (side - 1) + 127) // 255
    at = (step[pixels[..., 0]] * side + step[pixels[..., 1]]) * side + step[pixels[..., 2]]
    out = pixels.copy()
    out[..., :3] = table[at]
    return QImage(out.tobytes(), wide, high, wide * 4, QImage.Format_ARGB32).copy()


def cube_file(data, folder=None):
    """Таблица настроек файлом .cube для FFmpeg. Одинаковые настройки — один файл."""
    text = key(data)
    path = os.path.join(folder or tempfile.gettempdir(), "lovi-grade-" + hashlib.sha1(text.encode("utf-8")).hexdigest()[:16] + ".cube")
    if not os.path.isfile(path):
        with open(path + ".part", "w", encoding="ascii") as file:
            file.write(f"LUT_3D_SIZE {SIDE}\n")
            np.savetxt(file, _lattice(text), fmt="%.5f")
        os.replace(path + ".part", path)
    return path


def _quoted(path):
    return "'" + path.replace("\\", "/").replace(":", "\\:").replace("'", "'\\\\\\''") + "'"


def mask_file(window, wide, high, folder=None):
    """Окно серой картинкой нужного размера: по ней FFmpeg смешивает две коррекции."""
    text = json.dumps(window, sort_keys=True) + f"{wide}x{high}"
    path = os.path.join(folder or tempfile.gettempdir(), "lovi-window-" + hashlib.sha1(text.encode()).hexdigest()[:16] + ".png")
    if not os.path.isfile(path):
        grey = (matte._shaped(high, wide, window) * 255 + .5).astype(np.uint8)
        QImage(grey.tobytes(), wide, high, wide, QImage.Format_Grayscale8).save(path + ".part", "PNG")
        os.replace(path + ".part", path)
    return path


def filters(data, size=None, tag=""):
    """Цепочка FFmpeg с запятой на конце; считаем в 10 битах, чтобы небо не шло ступеньками.
    С окном нужны size (ширина, высота кадра в этом месте цепочки) и tag, чтобы имена узлов не путались."""
    if not data:
        return ""
    window = windowed(data) if size else None
    plain = {**data, "pick": {}} if windowed(data) else data
    lut = "lut3d=file={}:interp=tetrahedral".format
    base = lut(_quoted(cube_file(plain)))
    if window:
        wide, high = size
        out = (f"scale={wide}:{high},format=gbrp10le,split[pa{tag}][pb{tag}];[pa{tag}]{base}[pl{tag}];"
               f"[pb{tag}]{lut(_quoted(cube_file(data)))}[ps{tag}];movie={_quoted(mask_file(window, wide, high))},format=gbrp10le[pm{tag}];"
               f"[pl{tag}][ps{tag}][pm{tag}]maskedmerge,")
    else:
        out = f"format=gbrp10le,{base},"
    if data.get("cam"):                  # после перевода из Log это обычный цвет: так его и подписываем в ролике
        out += "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709,"
    return out
