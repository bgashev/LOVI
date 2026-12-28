"""Персонаж, описанный деталями, а не кодом: новые пятеро и те, кого человек придумал сам.

Опора в (0, 0), вверх — минус, рост около 45. Общее (походка, прыжок, сон, танец, мяч, парашют, взгляд) делает эта
программа, а описание даёт детали и пять личных занятий. Чужого кода здесь не бывает: check() пропускает только числа,
цвета и пути из букв SVG.

ИИ пишет вслепую и ошибается в мелочах. Всё, что можно понять, чиним сами: находим деталь по роли или близкому имени,
чужой цвет заменяем, плохую фигуру пропускаем, занятия дополняем до пяти. Отказ — только когда рисовать нечего."""
import difflib
import functools
import re
from math import cos, isfinite, sin, sqrt, tau
from types import SimpleNamespace as Hero

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPainterPath, QPainterPathStroker

from ..hotkey import art
from . import bones, faces, figure

GAITS = ("step", "waddle", "hop", "glide")
ROLES = ("body", "head", "arm", "leg", "tail", "extra")
MOODS = ("calm", "happy", "wow", "angry", "sleepy", "shut")
CHANNELS = ("turn", "x", "y", "grow", "wide", "tall", "show", "front")
USUAL = {"turn": 0.0, "x": 0.0, "y": 0.0, "grow": 1.0, "wide": 1.0, "tall": 1.0, "show": 1.0}
LIMITS = {"turn": 3600, "x": 90, "y": 90, "grow": 6, "wide": 6, "tall": 6, "show": 1, "front": 1}
MOST = {"parts": 40, "props": 24, "draw": 40, "keys": 64}
LETTERS = re.compile(r"[MmLlHhVvCcSsQqTtAaZz0-9eE\s,.+\-]{2,16000}")    # длинные пути бывают у обведённых с картинки
PAINT = re.compile(r"#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})")


class Bad(ValueError):
    """Описание не подошло. Слова показываем человеку и отдаём ИИ на исправление."""


# --- проверка ---
def number(v, low, high, what):
    if isinstance(v, str) and len(v) < 24:                              # "12" и "12px" — тоже числа
        try:
            v = float(v.strip().removesuffix("px"))
        except ValueError:
            pass
    if isinstance(v, bool) or not isinstance(v, (int, float)) or isinstance(v, float) and not isfinite(v):
        raise Bad(f"{what}: нужно число")
    return float(max(low, min(high, v)))                                # целое любой длины сначала зажимаем


def words(v, most, what):
    if not isinstance(v, str) or not v.strip():
        raise Bad(f"{what}: нет текста")
    return " ".join(v.split())[:most]


def many(v, most, what):
    if v is None:
        return []
    if not isinstance(v, list):
        raise Bad(f"{what}: нужен список")
    if len(v) > most:
        raise Bad(f"{what}: слишком много, самое большее {most}")
    return v


def table(v, what):
    if v is None:
        return {}
    if not isinstance(v, dict):
        raise Bad(f"{what}: нужен объект")
    return v


def point(v, what, far=90):
    if isinstance(v, dict):
        v = [v.get("x"), v.get("y")]
    if not isinstance(v, (list, tuple)) or len(v) != 2:
        raise Bad(f"{what}: нужны два числа")
    return [number(a, -far, far, what) for a in v]


def paint(v, colours, what):
    """Имя из палитры или #цвет."""
    if isinstance(v, str):
        if v in colours:
            return colours[v]
        if PAINT.fullmatch(v):
            return v
    raise Bad(f"{what}: незнакомый цвет «{str(v)[:20]}»")


def road(v, what):
    if not isinstance(v, str) or not LETTERS.fullmatch(v):
        raise Bad(f"{what}: путь не читается")
    try:
        box = trace(v).boundingRect()
    except (IndexError, ValueError, KeyError, ZeroDivisionError, UnboundLocalError, OverflowError):
        raise Bad(f"{what}: путь не читается") from None
    if not all(isfinite(a) and abs(a) < 400 for a in (box.left(), box.top(), box.right(), box.bottom())):
        raise Bad(f"{what}: путь уходит далеко за лист")
    return v


# --- чиним то, что можно понять ---
NAMED = {"white": "#FFFFFF", "black": "#1B1718", "red": "#E5484D", "green": "#46A758", "blue": "#3E8EF7", "yellow": "#FFD43B", "orange": "#F7903D",
         "pink": "#F59BC0", "purple": "#8E6FD8", "violet": "#8E6FD8", "brown": "#8A5A3B", "gray": "#8D8D93", "grey": "#8D8D93", "gold": "#E8BD70", "silver": "#C3CAD5"}
RGB = re.compile(r"rgba?\(\s*(\d{1,3})[\s,]+(\d{1,3})[\s,]+(\d{1,3})[^)]*\)", re.I)
WHO = {"head": ("head", ""), "face": ("head", ""), "body": ("body", ""), "torso": ("body", ""), "tail": ("tail", ""), "arm": ("arm", ""), "leg": ("leg", ""),
       **{w: ("arm", "l") for w in ("arml", "leftarm", "lefthand", "handl", "larm")}, **{w: ("arm", "r") for w in ("armr", "rightarm", "righthand", "handr", "rarm")}}
WHOLE = ("hero", "all", "root", "whole", "character", "self")
ALIASES = {"rotate": "turn", "rotation": "turn", "angle": "turn", "scale": "grow", "scalex": "wide", "scaley": "tall", "opacity": "show", "alpha": "show"}
ICON = "M12 3l2.4 6.6L21 12l-6.6 2.4L12 21l-2.4-6.6L3 12l6.6-2.4Z"
# запасные занятия: двигают только самого героя, поэтому подходят кому угодно
SPARE = (("Прыгает", "M12 4v12M7 9l5-5l5 5M5 20h14", "happy", {"y": [[0, 0], [.35, -12], [.6, 0], [1, 0]], "tall": [[0, 1], [.2, .86], [.35, 1.08], [.6, .86], [.75, 1], [1, 1]]}),
         ("Качается", "M4 12q4-8 8 0q4 8 8 0", "calm", {"turn": [[0, 0], [.25, -9], [.75, 9], [1, 0]]}),
         ("Крутится", "M12 4a8 8 0 1 0 8 8M20 6v6h-6", "happy", {"wide": [[0, 1], [.25, -1], [.5, 1], [1, 1]]}),
         ("Кивает", "M6 9l6 6l6-6", "calm", {"tall": [[0, 1], [.2, .9], [.4, 1], [.6, .9], [.8, 1], [1, 1]]}),
         ("Потягивается", "M12 3v18M7 8l5-5l5 5M7 16l5 5l5-5", "sleepy", {"tall": [[0, 1], [.4, 1.16], [.6, 1.16], [1, 1]], "wide": [[0, 1], [.4, .9], [.6, .9], [1, 1]]}))


def plain(word):
    """Имя без регистра, пробелов и чёрточек: armR, arm_r и «Arm R» — одно и то же."""
    return re.sub(r"[\W_]+", "", str(word)[:40]).lower()


def soft(fn, usual, *args):
    """Не вышло разобрать мелочь — берём обычное значение."""
    try:
        return fn(*args)
    except (Bad, ValueError, TypeError, KeyError, IndexError, OverflowError):
        return usual


def listed(v, name="id"):
    """Список объектов, даже если ИИ прислал его объектом {имя: …}."""
    if isinstance(v, dict):
        v = [{name: key, **one} for key, one in v.items() if isinstance(one, dict)]
    return [one for one in v if isinstance(one, dict)] if isinstance(v, list) else []


def tint(v, colours, usual):
    """Цвет фигуры по имени, #коду или обычному слову. "" — «без цвета», usual — ничего не узнали."""
    if not isinstance(v, str):
        return usual
    s = v.strip()[:40]
    if s[:20] in colours:
        return colours[s[:20]]
    if PAINT.fullmatch(s):
        return s
    if s.lower() in ("none", "transparent"):
        return ""
    if PAINT.fullmatch("#" + s) and len(s) > 3:
        return "#" + s
    rgb = RGB.fullmatch(s)
    if rgb:
        return "#" + "".join(f"{min(255, int(n)):02X}" for n in rgb.groups())
    names = {plain(key): value for key, value in colours.items()}
    low = plain(s[:20])
    if low in names:
        return names[low]
    if low in NAMED:
        return NAMED[low]
    close = difflib.get_close_matches(low, list(names), 1, .75)
    return names[close[0]] if close else usual


def shade(colour):
    """Насколько цвет светлый: для выбора обычной линии."""
    h = colour.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return soft(lambda: int(h[-6:-4], 16) * 3 + int(h[-4:-2], 16) * 6 + int(h[-2:], 16), 0)


def figure_(one, colours, what):
    got = {}
    path = one.get("path", one.get("d"))
    oval, box = one.get("oval", one.get("ellipse", one.get("circle"))), one.get("box", one.get("rect"))
    if path is not None:
        got["path"] = road(path, what)
    elif oval is not None:
        if isinstance(oval, list) and len(oval) == 3:
            oval = [*oval, oval[2]]
        if not isinstance(oval, list) or len(oval) != 4:
            raise Bad(f"{what}: нужно 4 числа")
        got["oval"] = [number(a, -200, 200, what) for a in oval]
    elif box is not None:
        if isinstance(box, list) and len(box) == 4:
            box = [*box, 0]
        if not isinstance(box, list) or len(box) != 5:
            raise Bad(f"{what}: нужно 5 чисел")
        got["box"] = [number(a, -200, 200, what) for a in box]
    else:
        raise Bad(f"{what}: нужен path, oval или box")
    usual = next(iter(colours.values()))
    dark = min(colours.values(), key=shade)
    fill, line = one.get("fill"), one.get("line", one.get("stroke"))
    if fill:
        fill = tint(fill, colours, usual)
        if fill:
            got["fill"] = fill
    if line:
        line = tint(line, colours, dark)
        if line:
            got["line"] = line
    if not one.get("fill") and not one.get("line") and not one.get("stroke"):    # забыли цвет: контур — линией, замкнутое — заливкой
        if "path" in got and not got["path"].rstrip().endswith(("z", "Z")):
            got["line"] = dark
        else:
            got["fill"] = usual
    if "fill" not in got and "line" not in got:
        raise Bad(f"{what}: нет ни fill, ни line")
    if "line" in got:
        got["wide"] = soft(number, 2.0, one.get("wide", one.get("width", 2)), .3, 20, what)
    return got


def figures(v, colours, what):
    """Фигуры по порядку. Ту, что не читается, пропускаем: остальные нарисуются."""
    made = []
    if isinstance(v, dict):
        v = [v]
    for n, one in enumerate(v[:MOST["draw"]] if isinstance(v, list) else (), 1):
        if isinstance(one, dict):
            got = soft(figure_, None, one, colours, f"{what}, фигура {n}")
            if got:
                made.append(got)
    return made


def motion(v, what):
    """Ключевые кадры: {канал: [[время 0…1, значение], …]}. Непонятный кадр пропускаем."""
    v = {ALIASES.get(plain(key), key): value for key, value in v.items()} if isinstance(v, dict) else {}
    made = {}
    for name in CHANNELS:
        if name not in v:
            continue
        keys = v[name]
        if isinstance(keys, (int, float)) and not isinstance(keys, bool):
            keys = [[0, keys]]
        rows = []
        for key in keys[:MOST["keys"]] if isinstance(keys, list) else ():
            if not isinstance(key, list) or len(key) != 2:
                continue
            when = soft(number, None, key[0], 0, 1000, what)
            what_ = soft(number, None, key[1], 0 if name in ("show", "front") else -LIMITS[name], LIMITS[name], what)
            if when is not None and what_ is not None:
                rows.append([when, what_])
        if rows:
            last = max(r[0] for r in rows)
            if last > 1.5:                                              # время прислали в секундах или процентах
                rows = [[r[0] / last, r[1]] for r in rows]
            made[name] = sorted(([min(1.0, a), b] for a, b in rows), key=lambda r: r[0])
    if made:
        made["loop"] = soft(number, 0.0, v.get("loop", 0), 0, 30, what)  # 0 — как у всего занятия
        made["late"] = soft(number, 0.0, v.get("late", 0), 0, 1, what)
        made["even"] = bool(v.get("even"))                              # ровно, без разгона и торможения
    return made


def find(ref, parts):
    """Деталь, о которой речь: точное имя, то же имя иначе записанное, роль («head») или опечатка."""
    ref = str(ref)[:24]
    if any(p["id"] == ref for p in parts):
        return ref
    low = plain(ref)
    names = {plain(p["id"]): p["id"] for p in reversed(parts)}
    if low in names:
        return names[low]
    role, side = WHO.get(low, ("", ""))
    for one in parts:
        if one["role"] == role and (not side or one["side"] == side):
            return one["id"]
    close = difflib.get_close_matches(low, list(names), 1, .8)
    return names[close[0]] if close else None


def role_of(name):
    low = plain(name)
    if low in WHO:
        return WHO[low][0]
    return next((role for role in ("arm", "tail", "head", "body", "leg") if low.startswith(role)), "extra")


def check(raw):
    """Чужое описание → чистое. Лишнее выкидываем, числа зажимаем, мелочи чиним; Bad — только когда рисовать нечего."""
    raw = table(raw, "Персонаж")
    keys = ("parts", "acts", "colors", "figure")
    if not any(k in raw for k in keys):                                 # обёртка вида {"character": {…}}
        raw = next((v for v in raw.values() if isinstance(v, dict) and any(k in v for k in keys)), raw)
    raw = dict(raw)
    if raw.get("no_picture"):
        raise Bad("ИИ не увидел картинку: вставь в чат сначала её, потом промпт")
    for name, others in (("colors", ("colours", "palette")), ("acts", ("activities", "actions", "animations"))):
        if not raw.get(name):
            raw[name] = next((raw[k] for k in others if raw.get(k)), raw.get(name))
    if isinstance(raw.get("parts"), dict):
        raw["parts"] = listed(raw["parts"])
    free = raw.get("free") is True                      # «полная свобода ИИ»: без стиля, лица и сложения программы
    if free:
        raw.pop("figure", None)
    raw = figure.build(raw)
    out = {"name": soft(words, "Без имени", raw.get("name"), 18, "Имя"), "note": soft(words, "придуман с ИИ", raw.get("note"), 34, "Характер"),
           "gait": str(raw.get("gait")).lower() if str(raw.get("gait")).lower() in GAITS else "step"}
    if raw.get("figure"):
        out["figure"] = raw["figure"]
    skeleton = str(raw.get("skeleton", "")).lower()
    if skeleton in bones.KINDS and not raw.get("figure"):   # «один в один»: у кого какой скелет и с какой стороны нарисован
        out["skeleton"], out["view"] = skeleton, "side" if str(raw.get("view", "")).lower() == "side" else "front"
        if skeleton == "object":
            out["gait"] = "glide" if out["gait"] == "glide" else "hop"
        elif skeleton in ("human", "animal"):
            out["gait"] = "step"
    gone = [k for k in raw["without"] if k in bones.NAMES and k != "body"] if isinstance(raw.get("without"), list) else []
    if gone:                                            # таких частей нет у самого оригинала (предмет, привидение)
        out["without"] = gone
    if free:
        out["free"] = True
        if raw.get("traced") is True:                   # обведён с картинки: менять через ИИ там нечего
            out["traced"] = True
    if raw.get("story"):                                # занятия — маленькие истории: с начала и до конца
        out["story"] = True
    if raw.get("sway"):
        out["sway"] = soft(number, .12, raw["sway"], 0, .4, "Походка")
    colours = {}
    palette = raw.get("colors") if isinstance(raw.get("colors"), dict) else {}
    for key, value in list(palette.items())[:24]:
        got = tint(value, colours, "")
        if got:
            colours[str(key)[:20]] = got
    if not colours:
        colours = {"main": "#F08A3C", "light": "#FFEBD2", "dark": "#3A2A24"}
    out["colors"] = colours
    usual, dark = next(iter(colours.values())), min(colours.values(), key=shade)
    out["parts"], known, refs, lost = [], set(), [], 0
    for n, one in enumerate(listed(raw.get("parts"))[:MOST["parts"]], 1):
        key = base = str(one.get("id") or one.get("name") or f"part{n}")[:24]
        twin = 2
        while key in known or key == "hero":
            key, twin = f"{base[:21]}{twin}", twin + 1
        known.add(key)
        role = one.get("role") if one.get("role") in ROLES else role_of(key)
        at = soft(point, [0.0, -20.0], one.get("at", [0, -20]), "Деталь")
        side = one.get("side") if one.get("side") in ("l", "r") else ""
        if role in ("arm", "leg") and not side:
            low = plain(key)
            side = "l" if low.startswith("left") or low.endswith("l") else "r" if low.startswith("right") or low.endswith("r") else "l" if at[0] < 0 else "r"
        draw = one.get("draw", one.get("shapes"))
        if draw is None and any(k in one for k in ("path", "oval", "box")):
            draw = [one]
        made = {"id": key, "role": role, "side": side, "at": at, "in": None, "back": bool(one.get("back")), "clean": bool(one.get("clean")),
                "draw": figures(draw, colours, f"Деталь «{key}»")}
        lost += max(0, len(draw) - len(made["draw"])) if isinstance(draw, list) else 0
        always = motion(one.get("always"), f"Деталь «{key}»")
        if one.get("near"):
            made["near"] = soft(number, 0.0, one["near"], 0, 1.5, "Деталь")
        if always:
            always["loop"] = always["loop"] or 3.0
            made["always"] = always
        out["parts"].append(made)
        refs.append(one.get("in"))
    frame = bones.bones(out["skeleton"]) if out.get("skeleton") else ()
    by = {p["id"]: p for p in out["parts"]}
    for made, ref in zip(out["parts"], refs):           # держится за деталь ниже по списку — можно, по кругу — нет
        target = find(ref, out["parts"]) if ref is not None else None
        up = target
        while up and up != made["id"]:
            up = by[up]["in"]
        if target and not up:
            made["in"] = target
    for made in out["parts"]:                           # кости крепим сами: ИИ тут путается, а от этого зависит всё движение
        if made["id"] in frame:
            owner = bones.holds(out["skeleton"], made["id"])
            made["in"] = owner if owner in by else None
            made["role"] = bones.role(made["id"])
            made["side"] = made["id"][-1].lower() if made["id"][-1] in "LR" else ""
    for made in out["parts"]:                           # и после этого никакого «по кругу»
        seen_, up = set(), made
        while up["in"]:
            if up["id"] in seen_:
                made["in"] = None
                break
            seen_.add(up["id"])
            up = by[up["in"]]
    if not any(p["draw"] for p in out["parts"]):
        raise Bad("Нет ни одной детали: рисовать нечего. Попроси ИИ прислать персонажа целиком")
    legs = raw.get("legs")
    if free and any(p["role"] == "leg" and p["draw"] for p in out["parts"]):
        legs = None                                     # ноги нарисованы деталями: палочки поверх не нужны
    if isinstance(legs, dict):
        sizes = {name: soft(number, value, legs.get(name, value), low, high, "Ноги") for name, value, low, high in
                 (("x", 7.0, 2, 20), ("h", 7.0, 3, 24), ("wide", 4.6, 1, 12), ("size", 2.6, 1, 8))}
        ink = tint(legs.get("ink"), colours, dark) or dark
        out["legs"] = {**sizes, "ink": ink, "foot": tint(legs.get("foot"), colours, "") if legs.get("foot") else "",
                       "toe": tint(legs.get("toe"), colours, "") if legs.get("toe") else ""}
    eyes = raw.get("eyes")
    if isinstance(eyes, dict):
        xs = eyes.get("x")
        xs = xs[:4] if isinstance(xs, list) else [xs]
        xs = [a for a in (soft(number, None, a, -30, 30, "Глаза") for a in xs) if a is not None] or [-6.5, 6.5]
        r = eyes.get("r")
        if isinstance(r, (int, float)) and not isinstance(r, bool):
            r = [r, r * 1.35]
        r = soft(lambda: [number(a, .8, 14, "Глаза") for a in (r if len(r) == 2 else [3.1, 4.4])], [3.1, 4.4])
        optional = lambda name: (tint(eyes[name], colours, "") if eyes.get(name) else "")
        out["eyes"] = {"x": xs, "y": soft(number, -20.0, eyes.get("y", -20), -80, 0, "Глаза"), "r": r, "ink": tint(eyes.get("ink", "#221815"), colours, "#221815") or "#221815",
                       "white": optional("white"), "shine": eyes.get("shine", True) is not False, "box": bool(eyes.get("box")), "sweet": bool(eyes.get("sweet")),
                       "glow": optional("glow"), "in": find(eyes["in"], out["parts"]) if eyes.get("in") is not None else None}
        lid = soft(number, 0.0, eyes.get("lid", 0), 0, .8, "Глаза")
        if lid:                                         # полуприкрытые веки: доля глаза и цвет
            out["eyes"].update(lid=lid, shade=tint(eyes.get("shade"), colours, usual) or usual)
    mouth = raw.get("mouth")
    if isinstance(mouth, dict):
        sizes = {name: soft(number, value, mouth.get(name, value), low, high, "Рот") for name, value, low, high in
                 (("x", 0.0, -30, 30), ("y", -12.0, -80, 0), ("w", 5.6, 1, 24), ("line", 1.9, .8, 4))}
        out["mouth"] = {**sizes, "ink": tint(mouth.get("ink", "#221815"), colours, "#221815") or "#221815", "flat": bool(mouth.get("flat"))}
    cheeks = raw.get("cheeks")
    if isinstance(cheeks, dict):
        ink = tint(cheeks.get("ink"), colours, "#F2766B")
        if ink:
            out["cheeks"] = {"x": soft(number, 11.0, cheeks.get("x", 11), 2, 30, "Щёки"), "y": soft(number, -14.5, cheeks.get("y", -14.5), -80, 0, "Щёки"), "ink": ink}
    chute = raw.get("parachute") if isinstance(raw.get("parachute"), dict) else {}
    canvas = [c for c in (tint(c, colours, "") for c in (chute.get("colors") if isinstance(chute.get("colors"), list) else [])[:5]) if c]
    out["parachute"] = {"colors": canvas or list(colours.values())[:3], "draw": figures(chute.get("draw"), colours, "Парашют"), "square": bool(chute.get("square"))}

    def play(one, n):
        name = f"Занятие {n}"
        act = {"name": soft(words, name, one.get("name"), 26, name), "icon": soft(road, ICON, one.get("icon"), name), "loop": soft(number, 2.0, one.get("loop", 2), .3, 20, name),
               "mood": one.get("mood") if one.get("mood") in MOODS else "calm", "look": soft(point, None, one["look"], name, 3) if one.get("look") else None, "parts": {}, "props": []}
        for key, moves in (one.get("parts").items() if isinstance(one.get("parts"), dict) else ()):
            key = "hero" if plain(key) in WHOLE else find(key, out["parts"])
            got = motion(moves, name) if key else {}
            if got:
                act["parts"][key] = {**act["parts"].get(key, {}), **got}
        for m, prop in enumerate(listed(one.get("props"))[:MOST["props"]], 1):
            what = f"{name}, предмет {m}"
            move = prop.get("move") if isinstance(prop.get("move"), dict) else {}
            draw = figures(prop.get("draw", prop.get("shapes")), colours, what)
            if draw:
                act["props"].append({"at": soft(point, [0.0, 0.0], prop.get("at", [0, 0]), what), "back": bool(prop.get("back")),
                                     "in": find(prop["in"], out["parts"]) if prop.get("in") is not None else None, "draw": draw, "move": motion({**prop, **move}, what)})
        return act

    def moving(act):
        return bool(act["parts"]) or any(p["move"] for p in act["props"])

    def spare(n):
        _, _, _, hero_ = SPARE[n]
        return {"hero": motion(hero_, "Занятие")}
    acts = [play(one, n) for n, one in enumerate(listed(raw.get("acts"), "name")[:12], 1)]
    while len(acts) > 5:                                # лишние: сначала те, что стоят на месте
        acts.pop(next((n for n, a in enumerate(acts) if not moving(a)), len(acts) - 1))
    for n, act in enumerate(acts):
        if not moving(act):
            act["parts"] = spare(n)
    own_acts = len(acts)
    for n, (name, icon, mood, _) in enumerate(SPARE):
        if len(acts) < 5 and name not in [a["name"] for a in acts]:
            acts.append({"name": name, "icon": icon, "loop": 2.0, "mood": mood, "look": None, "parts": spare(n), "props": []})
    out["acts"] = acts
    if isinstance(raw.get("slide"), dict):              # едет на пузе вместо долгой ходьбы
        slide = play(raw["slide"], 6)
        if moving(slide):
            out["slide"] = slide
    drawn = [f for part in (*out["parts"], *(p for a in (*out["acts"], *filter(None, [out.get("slide")])) for p in a["props"]), out["parachute"]) for f in part["draw"]]
    if len(drawn) > 420 or sum(len(f.get("path", "")) for f in drawn) > 90_000:
        raise Bad("Рисунок слишком сложный: сделай проще, хватит 10-20 деталей")
    gaps = []                                           # заметная пропажа: говорим человеку, остальное чиним молча
    if own_acts < 5:
        gaps.append(f"получил только {own_acts} занятий из пяти, остальные добавил LOVI")
    if lost > 3:
        gaps.append("часть фигур не прочиталась")
    if gaps:
        out["_gaps"] = gaps
    return out


def flaws(data):
    """Что некрасиво, хотя и читается: понятные слова для человека и ИИ."""
    box, said = bounds(data), list(data.get("_gaps", ()))
    if data.get("free") and not data.get("traced"):
        said = limbs(data) + said
    if box.bottom() < -4 and not data.get("legs") and data["gait"] != "glide":
        said.append("висит над полом")
    if box.bottom() > 5:
        said.append("уходит ногами под пол")
    if -box.top() > (80 if (data.get("figure") or {}).get("ears") == "bunny" else 62) or box.width() > 84:
        said.append("слишком большой, не помещается")
    if -box.top() < 24:
        said.append("слишком маленький")
    if abs(box.center().x()) > 12:
        said.append("стоит боком от середины")
    if data.get("eyes"):
        eyes = data["eyes"]
        solid = skin(dict(data))
        if not all(box.contains(QPointF(x, eyes["y"])) for x in eyes["x"]):
            said.append("глаза мимо лица")
        elif not all(solid.contains(QPointF(x + s * eyes["r"][0], eyes["y"])) for x in eyes["x"] for s in (-.9, .9)):
            said.append("глаза вылезают за край головы")
        if len(eyes["x"]) == 2 and abs(sum(eyes["x"]) / 2 - solid.boundingRect().center().x()) > 6:
            said.append("лицо съехало набок")
    return said


# --- «один в один»: части должны быть целыми ---
def area(f):
    """Всё, что фигура закрашивает: и заливка, и толщина линии."""
    path = outline(f)
    if "line" not in f:
        return path
    pen = QPainterPathStroker()
    pen.setWidth(f.get("wide", 2))
    ring = pen.createStroke(path)
    return ring.united(path) if "fill" in f else ring


def box_of(shapes):
    box = QRectF()
    for one in shapes:
        box = box.united(one.boundingRect())
    return box


def touch(one, two):
    return any(a.intersects(b) for a in one for b in two)


def limbs(data):
    """Все ли кости присланы отдельно, целиком и держатся за тело. Пустой список — можно двигать."""
    what = bones.kind(data)
    if not what:
        return ["не указан тип скелета: skeleton human, animal, creature или object"]
    parts = data["parts"]
    by = {p["id"]: p for p in parts}
    frame = [b for b in bones.bones(what) if b in by]

    def bone_of(one):
        while one and one["id"] not in frame:
            one = by.get(one["in"])
        return one["id"] if one else "body"
    own_, loose_ = {b: [] for b in bones.bones(what)}, []
    for one in parts:
        own_.get(bone_of(one), loose_).extend(area(f) for f in one["draw"])
    names = bones.PAWS if what == "animal" else bones.NAMES
    tall = max(1.0, bounds(data).height())
    said, need = [], bones.required(what, data.get("without", ()))
    for bone in bones.bones(what):
        shapes, label = own_[bone], f"{names[bone]} ({bone})"
        if not shapes:
            if bone in need:
                said.append(f"нет отдельной части: {label}")
            continue
        if bone == "body":
            continue
        box, owner = box_of(shapes), bones.holds(what, bone) or "body"
        x, y = by[bone]["at"]
        if bone in bones.LIMBS or bone in bones.LOWER:
            whole = shapes + [a for low, up in bones.LOWER.items() if up == bone for a in own_.get(low, ())]
            if max(box_of(whole).width(), box_of(whole).height()) < tall * (.08 if bone in bones.LOWER else .16):
                said.append(f"{label}: обрубок, нужна целиком")
                continue
        if own_.get(owner) and not touch(shapes, own_[owner]):
            said.append(f"{label}: не соединяется с {'телом' if owner == 'body' else 'верхней частью'}")
        elif not box.adjusted(-4, -4, 4, 4).contains(QPointF(x, y)):
            said.append(f"{label}: сустав at стоит мимо")
    for one, two in (("armL", "armR"), ("legL", "legR")):
        pair = [own_.get(b, []) + [a for low, up in bones.LOWER.items() if up == b for a in own_.get(low, ())] for b in (one, two)]
        if all(pair) and (one == "legL" or what == "animal"):
            short, long = sorted(box_of(p).height() for p in pair)
            if short < long * .65:
                said.append(f"{names[one]} и {names[two]} разной длины: одна обрезана")
    feet = [box_of(own_[b]).bottom() for b in ("legL", "legR", "shinL", "shinR") if own_.get(b)]
    if feet and data["gait"] != "glide" and max(feet) < -4:
        said.append("ноги не достают до пола")
    return said


def hero(key, data):
    """Описание → запись, как у первых десяти."""
    first = next(iter(data["colors"].values()))
    return Hero(key=key, name=data["name"], note=data["note"], c=first, d=first, e=(0, -20, 6.5, 1), eye="", g=data["gait"], lid=0, acts=tuple(a["name"] for a in data["acts"]), data=data)


# --- размеры ---
@functools.lru_cache(maxsize=2048)
def trace(road_):
    return art.trace(road_)


def outline(one):
    if "path" in one:
        return trace(one["path"])
    path = QPainterPath()
    if "oval" in one:
        x, y, a, b = one["oval"]
        path.addEllipse(QPointF(x, y), abs(a), abs(b))
    else:
        x, y, w, h, r = one["box"]
        r = min(abs(r), abs(w) / 2, abs(h) / 2)
        path.addRoundedRect(QRectF(x, y, w, h).normalized(), r, r)
    return path


def bounds(data):
    """Коробка персонажа в покое, вместе с ногами."""
    box = QRectF()
    for one in data["parts"]:
        for f in one["draw"]:
            half = f.get("wide", 0) / 2 if "line" in f else 0
            box = box.united(outline(f).boundingRect().adjusted(-half, -half, half, half))
    if data.get("legs"):
        legs = data["legs"]
        box = box.united(QRectF(-legs["x"], -legs["h"], legs["x"] * 2, legs["h"]))
    return box


def middle(one):
    """Середина детали: в эту сторону она отлетает, пока персонаж собирается."""
    box = QRectF()
    for f in one["draw"]:
        box = box.united(outline(f).boundingRect())
    return box.center().x(), box.center().y()


def edge(data):
    """Общий контур персонажа, по которому перед сборкой пробегает свет."""
    whole = QPainterPath()
    whole.setFillRule(Qt.WindingFill)
    for one in data["parts"]:
        for f in one["draw"]:
            whole = whole.united(outline(f)) if "fill" in f else whole
    return whole.simplified()


def skin(data):
    """Сплошное лицо: деталь, на которой глаза, и всё, что ближе к ней."""
    if "_skin" not in data:
        whole, holds = QPainterPath(), (data.get("eyes") or {}).get("in")
        whole.setFillRule(Qt.WindingFill)
        for one in data["parts"]:
            if (one["id"] == holds or one["in"] == holds) if holds else one["role"] in ("body", "head"):
                for f in one["draw"]:
                    if "fill" in f:
                        whole = whole.united(outline(f))
        data["_skin"] = whole
    return data["_skin"]


def top(data):
    """Макушка: сюда крепится парашют. Тонкие усики и рога сбоку не в счёт: смотрим только середину."""
    if "_top" not in data:
        slot, high = QPainterPath(), 0.0
        slot.addRect(QRectF(-5, -90, 10, 100))
        for one in data["parts"]:
            if one["role"] in ("body", "head", "extra"):
                for f in one["draw"]:
                    if "fill" in f:
                        high = min(high, outline(f).intersected(slot).boundingRect().top())
        data["_top"] = max(26.0, min(62.0, -high))
    return data["_top"]


# --- движение ---
def value(rows, v, even):
    """Значение дорожки в долях круга v."""
    if v <= rows[0][0]:
        return rows[0][1]
    for (a, one), (b, two) in zip(rows, rows[1:]):
        if v <= b:
            q = (v - a) / (b - a) if b > a else 1.0
            return one + (two - one) * (q if even else q * q * (3 - 2 * q))
    return rows[-1][1]


def state(moves, t, loop):
    """Все каналы движения на миг t."""
    if not moves:
        return {}
    v = (t / (moves["loop"] or loop) + moves["late"]) % 1
    return {k: value(rows, v, moves["even"]) for k, rows in moves.items() if k in CHANNELS}


def common(one, o, t, act, sway=0.0):
    """Что деталь делает сама в общих состояниях: руки машут, хвост виляет."""
    role, side = one["role"], -1 if one["side"] == "l" else 1
    if act or role not in ("arm", "tail"):
        return 0.0
    if role == "tail":
        return sin(t * (9 if o.st in ("dance", "ball") else 3.2)) * (16 if o.st != "sleep" else 4)
    if o.st == "walk" and sway:                                         # переваливается: лапы врозь, для равновесия
        return -side * (34 + sin(o.ph * 2) * 7) + sin(o.ph) * 8
    if o.st in ("walk", "push"):
        return sin(o.ph) * 24 if o.st == "walk" else -72 + sin(o.ph) * 6
    if o.st == "dance":
        return -side * (92 + sin(t * 13) * 26)
    if o.st == "held":
        return -side * (100 + sin(t * 17) * 24)
    if o.st == "air":
        return -side * (106 if o.par > .2 else 84 + sin(t * 20) * 10)
    if o.st == "ball":
        return -side * (112 - 34 * abs(cos(t * 1.45 % 1 * 3.1416)))
    return -side * (3 + sin(t * 1.8) * 3)


def joints(one, o, t):
    """Руки, ноги и голова у своих, нарисованных как есть: (сдвиги, поворот) или None — пусть решает common().
    Плюс поворота — по часовой стрелке; side −1 — левая."""
    role, side, st = one["role"], -1 if one["side"] == "l" else 1, o.st
    half = 0.0 if side < 0 else 3.1416                                  # правая и левая идут в противофазе
    if role == "leg":
        if st in ("walk", "push"):
            return {"y": -max(0.0, cos(o.ph + half)) * 3}, sin(o.ph + half) * 24
        if st == "dance":
            step_ = max(0.0, sin(t * 6.5 + half))
            return {"y": -step_ * 3}, -side * step_ * 16
        if st == "air":
            return {}, -side * 6 if o.par > .2 else -side * 16 + sin(t * 14 + half) * 14       # под парашютом висят, в прыжке болтаются
        if st == "held":
            return {}, sin(t * 11 + half) * 24
        if st == "ball" and side > 0:
            return {}, -abs(cos(t * 1.45 % 1 * 3.1416)) ** 6 * 42       # удар по мячу
        return {}, 0.0
    if role == "arm" and st == "walk":
        return {}, -side * 5 + sin(o.ph) * 22
    if one["id"] == "head":                                             # только сама голова: уши и шляпы держатся за неё
        turn = {"walk": sin(o.ph * 2) * 2.5, "sit": sin(t * .9) * 2.2 + (o.gz[0] * 2 if o.look else 0), "sleep": 12 + sin(t * 2) * 1.5,
                "dance": sin(t * 6.5 + 1.57) * 9, "held": sin(t * 7 + 1) * 9, "air": -5.0, "ball": sin(t * 9.1) * 6}.get(st)
        return None if turn is None else ({}, turn)
    return None


# --- рисунок ---
def ink(x, figs):
    for f in figs:
        path = outline(f)
        if "fill" in f:
            x.path, x.paint = QPainterPath(path), f["fill"]
            x.fill()
        if "line" in f:
            x.path, x.ink, x.wide, x.cap = QPainterPath(path), f["line"], f["wide"], "round"
            x.stroke()


def step(x, at, s, more=0.0):
    """Поставить кисть в сустав и повернуть, сдвинуть, растянуть вокруг него."""
    x.shift(at[0] + s.get("x", 0.0), at[1] + s.get("y", 0.0))
    turn = s.get("turn", 0.0) + more
    if turn:
        x.p.rotate(turn)
    g = s.get("grow", 1.0)
    a, b = g * s.get("wide", 1.0), g * s.get("tall", 1.0)
    if a != 1 or b != 1:
        x.scale(a, b)
    x.shift(-at[0], -at[1])


def pet(x, h, o, t, shade):
    from .body import after, clamp
    from . import builds
    d = builds.of(h.data)
    slip = getattr(o, "slip", 0.0)                       # 0 — стоит, 1 — лежит на пузе, между ними плюхается
    act = d["acts"][int(o.st[3])] if o.st.startswith("own") else d["slide"] if slip >= .5 and "slide" in d else None
    loop = act["loop"] if act else 1.0
    clock = t if act is None or act is d.get("slide") or not d.get("story") else getattr(o, "age", t)
    sleep, air, dance, glide = o.st == "sleep", o.st == "air", o.st == "dance", d["gait"] == "glide"
    moving = o.st in ("walk", "push")
    S, X, alpha, rot, up = o.sq, 1.0, 1.0, 0.0, 0.0
    if o.st == "poof":
        S = X = alpha = clamp(o.t / .2, 0, 1)
    if o.st == "pop":
        q = clamp(1 - o.t / .35, 0, 1)
        S = X = 1 + sin(q * 3.14) * .25 - (1 - q) * .9
    if alpha <= .02:
        return
    if o.st == "squish":
        S, X = S * 1.32, .42 + .04 * sin(t * 60)
    p = o.ph
    if moving:
        if d["gait"] == "hop":
            up = abs(sin(p * .7)) * 7
        elif d["gait"] == "waddle":
            rot = sin(p) * d.get("sway", .12)
        elif d["gait"] == "step":
            up = abs(sin(p)) * 2.5
    if 0 < slip < .5:
        rot, up = rot + slip * 2.2, up + sin(slip * 6.283) * 9
    if glide and not sleep:
        up = 5 + sin(t * 3) * 2.5
    if dance:
        up += abs(sin(t * 6.5)) * 6
        rot = sin(t * 6.5) * .2
        S *= 1 - max(0, -cos(t * 13)) ** 3 * .12
    if o.st == "ball":
        S *= 1 - abs(cos(t * 1.45 % 1 * 3.1416)) ** 14 * .16
    if o.st == "push":
        rot += .2 + sin(t * 18) * .015
    if air:
        rot += clamp((o.vx or 0) / 1500 * o.dir, -.2, .2)
        rot = rot * (1 - o.par) + sin(t * 2.2) * .12 * o.par
    if o.st == "held":
        rot = sin(t * 7) * .16
    breath = sin(t * 2) * .03 if sleep else sin(t * 3) * .012
    whole = state(act["parts"].get("hero"), clock, loop) if act else {}
    born = getattr(o, "born", 1.0)
    poses = {q["id"]: ({**state(q.get("always"), t, 3.0), **(state(act["parts"].get(q["id"]), clock, loop) if act else {})}, common(q, o, t, bool(act and q["id"] in act["parts"]), d.get("sway", 0))) for q in d["parts"]}
    by = {q["id"]: q for q in d["parts"]}
    if d.get("skeleton"):                        # у своих со скелетом всё движение идёт по костям, с пределами суставов
        frame = bones.bones(d["skeleton"])
        for q in d["parts"]:
            key, moved = q["id"], poses[q["id"]][0]
            if key in frame and key != "body" or key == "body" and d["skeleton"] != "object":
                poses[key] = bones.pose(d, key, o, t, moved)
            else:
                poses[key] = (moved, 0.0)
    elif d.get("free"):
        for q in d["parts"]:
            moved = None if act and q["id"] in act["parts"] else joints(q, o, t)
            if moved:
                poses[q["id"]] = ({**poses[q["id"]][0], **moved[0]}, moved[1])
    dx, dy = glance(o, act) if getattr(o, "born", 1.0) >= 1 else (0, 0)
    for one in d["parts"]:                      # клюв и маска поворачиваются за взглядом
        if one.get("near"):
            s = poses[one["id"]][0]
            s.update(x=s.get("x", 0.0) + dx * one["near"], y=s.get("y", 0.0) + dy * .6 * one["near"])
    for one in d["parts"]:                      # в сценке лапы держат верёвку или файл: их рисует props.py
        if one["role"] == "arm" and one["side"] in getattr(o, "bare", ()):
            poses[one["id"]][0]["show"] = 0.0
    if born < 1:
        for n, one in enumerate(d["parts"]):
            v = clamp((born - .5 * n / len(d["parts"])) / .5, 0, 1)
            k, (a, b) = (1 - v) ** 3, middle(one)
            s = poses[one["id"]][0]
            far = max(1.0, sqrt(a * a + (b + 20) ** 2))
            s.update(x=s.get("x", 0.0) + a / far * 46 * k, y=s.get("y", 0.0) + ((b + 20) / far * 40 - 14) * k, turn=s.get("turn", 0.0) + (70 if n % 2 else -70) * k,
                     show=s.get("show", 1.0) * min(1.0, v * 2.2), grow=s.get("grow", 1.0) * (.5 + .5 * v + .16 * sin(min(1.0, v) * 3.1416)))

    def into(key):
        """Встать в систему детали вместе со всеми, за кого она держится."""
        chain = []
        while key:
            chain.append(key)
            key = by[key]["in"]
        shown = 1.0
        for one in reversed(chain):
            s, more = poses[one]
            step(x, by[one]["at"], s, more)
            shown *= s.get("show", 1.0)
        return shown

    def props(back, held):
        for one in act["props"] if act else ():
            s = state(one["move"], clock, loop)
            behind = s["front"] < .5 if "front" in s else one["back"]
            if behind != back or bool(one["in"]) != held or s.get("show", 1) <= .01:
                continue
            x.save()
            x.alpha = alpha * s.get("show", 1.0)
            if one["in"]:
                into(one["in"])
            step(x, one["at"], s)
            ink(x, one["draw"])
            x.restore()

    styled = styled_face(d, o, t, act)
    head = head_of(d) if styled else None
    under = next((q["id"] for q in d["parts"] if head and on_head(q, head["id"], by) and q["role"] == "extra" and not q["back"] and not q["clean"] and not covers(q, d["eyes"])), None)

    def skinned():
        """Тень и румянец нового лица: на голове, но под волосами и шапкой."""
        nonlocal styled_skin
        if styled and not styled_skin:
            styled_skin = True
            x.save()
            shown = into((d.get("eyes") or {}).get("in"))
            x.alpha = alpha * shown
            if shown > .01:
                faces.skin(x, styled)
            x.restore()

    styled_skin = False

    def parts(kind):
        for one in d["parts"]:
            s = poses[one["id"]][0]
            behind = s["front"] < .5 if "front" in s else one["back"]
            if (0 if behind else 2 if one["clean"] else 1) != kind or not one["draw"]:
                continue
            if one["id"] == under:
                skinned()
            x.save()
            shown = into(one["id"])
            x.alpha = alpha * shown
            if shown > .01:
                ink(x, one["draw"])
            x.restore()

    x.save()
    x.shift(o.x, o.y)
    x.scale(o.dir, 1)
    x.alpha = alpha
    props(True, False)
    if o.flip:
        x.shift(0, -20)
        x.turn(o.flip)
        x.shift(0, 20)
    x.save()
    step(x, (0, -20), {k: v for k, v in whole.items() if k not in ("wide", "tall", "grow")})
    x.alpha = alpha * whole.get("show", 1.0)
    legs = d.get("legs")
    low = 0.0
    if legs and born < 1:
        x.alpha = alpha * clamp((born - .55) / .2, 0, 1)
    if legs and not getattr(o, "nolegs", False):     # на лестнице ноги рисует stage.py
        low = legs["h"] - 2 if sleep else 0.0
        if not sleep:
            for q in (0, 3.1416):
                s = 1 if q else -1
                a = sin(p + q) * 3.8 if moving else max(0, sin(t * 6.5 + q)) * 7 * s if dance else -4 if air else sin(t * 9 + q) * 3 if o.st == "held" else 0
                l = max(0, cos(p + q)) * 4.6 if moving else max(0, sin(t * 6.5 + q)) * 5 if dance else -2 if air else 0
                foot = s * legs["x"] * X + a, -legs["wide"] / 3 - l + (2 if air else 0)
                x.lines(((s * legs["x"] * X, -legs["h"] - 3 - up), foot), legs["wide"], legs["ink"])
                if legs["foot"]:
                    x.path = QPainterPath()
                    x.path.addEllipse(QPointF(foot[0] + .8, foot[1] + .3), legs["size"] * 1.25, legs["size"] * .85)
                    x.paint = legs["foot"]
                    x.fill()
                if legs.get("toe"):                     # кеды: светлая подошва и носок
                    a, b, w = foot[0] + .8, foot[1] + .3, legs["size"]
                    x.lines(((a - w * .8, b + w * .62), (a + w * .8, b + w * .62)), 1.5, legs["toe"])
                    x.lines(((a - w * .3, b - w * .35), (a + w * .35, b - w * .3)), 1, legs["toe"])
    x.shift(0, low - up)
    x.turn(rot)
    base = -(legs["h"] if legs else 0)
    x.shift(0, base)
    k = 1.6 if 2 - S > 1.6 else 1 / sqrt(max(.1, S))
    grow = whole.get("grow", 1.0)
    x.scale(X * k * (1.06 + breath if sleep else 1 - breath) * grow * whole.get("wide", 1.0), S * (.86 - breath * 2 if sleep else 1 + breath) * grow * whole.get("tall", 1.0))
    x.shift(0, -base)
    parts(0)
    parts(1)
    skinned()
    shade(x)
    parts(2)
    face(x, d, o, t, act, into, alpha, styled)
    props(False, True)
    x.restore()
    props(False, False)
    x.restore()
    x.alpha = 1
    x.save()
    x.shift(o.x, o.y)
    if o.par:
        canopy(x, d, o, t, air)
    x.restore()
    after(x, o, t, top(d))


def glance(o, act):
    look = act["look"] if act and act["look"] else o.gz if o.look else (0, 0)
    return max(-2.4, min(2.4, look[0])), max(-2.0, min(2.0, look[1]))


def expression(eyes, o, act):
    """Настроение лица и куда смотрят глаза."""
    mood = act["mood"] if act else "shut" if o.st == "sleep" else ("calm" if eyes.get("lid") else "happy") if o.st == "dance" else "wow" if o.st in ("air", "held") else "pain" if o.st == "squish" else "calm"
    dx, dy = glance(o, act)
    born = getattr(o, "born", 1.0)
    if born < 1:                                          # только что собрался: открывает глаза и осматривается
        mood = "shut" if born < .8 else "calm"
        dx, dy = (sin((born - .8) / .2 * 6.283) * 2.4, -.3) if born > .8 else (0, 0)
    return mood, dx, dy


def head_of(d):
    """Деталь, на которой лицо."""
    holds = (d.get("eyes") or {}).get("in")
    return next((q for q in d["parts"] if q["id"] == holds), None) or next((q for role in ("head", "body") for q in d["parts"] if q["role"] == role and q["draw"]), None)


def on_head(one, head, by):
    while one:
        if one["id"] == head:
            return True
        one = by.get(one["in"])
    return False


def covers(one, eyes):
    """Деталь лежит под обоими глазами: это часть лица (маска, мордочка), а не волосы или шапка."""
    return any("fill" in f and all(outline(f).contains(QPointF(x, eyes["y"])) for x in eyes["x"]) for f in one["draw"])


def styled_face(d, o, t, act):
    """Всё для «Объёма» и «Искр». None — рисуем обычное лицо."""
    eyes, born = d.get("eyes"), getattr(o, "born", 1.0)
    if d.get("free") or faces.chosen == "usual" or not eyes or born < .72 or (eyes["box"] and faces.chosen == "volume"):   # квадратным глазам робота сферы не идут
        return None
    mood, dx, dy = expression(eyes, o, act)
    head = head_of(d)
    by, c = {q["id"]: q for q in d["parts"]}, d["colors"]
    first = next(iter(c.values()))

    def under_point(x, y, only_head):
        found = None
        for q in d["parts"]:
            if q["back"] or q["clean"] and only_head or q["role"] == "extra" and not covers(q, eyes) or only_head and not (head and on_head(q, head["id"], by)):
                continue
            for f in q["draw"]:
                if "fill" in f and outline(f).contains(QPointF(x, y)):
                    found = f["fill"], q
        return found

    mid = sum(eyes["x"]) / len(eyes["x"])
    made = []
    for at in eyes["x"]:
        spot = under_point(at, eyes["y"], True) or under_point(at, eyes["y"], False)
        made.append(faces.Eye(at + dx, eyes["y"] + dy, -1 if at < mid else 1, *eyes["r"], spot[0] if spot else first))
    ink = eyes.get("glow") or eyes["ink"]
    iris = eyes["glow"] if eyes.get("glow") else eyes["ink"] if eyes["box"] else next((c[k] for k in ("iris", "violet", "blue", "accent", "gold", "main") if k in c), "#6a7fb5")
    mouth, nose, m = None, None, d.get("mouth")
    if m:
        mouth = m["x"] + dx * .8, m["y"] + dy * .5, m["w"] / 2, m["flat"]
        at = mid, eyes["y"] + (m["y"] - eyes["y"]) * .56
        over = None                                         # что лежит на месте носа: свой нос, клюв или маска
        for kind in (0, 1, 2):
            for q in d["parts"]:
                if (0 if q["back"] else 2 if q["clean"] else 1) == kind and any("fill" in f and outline(f).contains(QPointF(*at)) for f in q["draw"]):
                    over = q
        if over is not None and head and (over["id"] == head["id"] or not over["clean"] and covers(over, eyes)):
            nose = at[0] + dx * .9, at[1] + dy * .6
    clip = None
    if head:
        clip = QPainterPath()
        clip.setFillRule(Qt.WindingFill)
        for f in head["draw"]:
            if "fill" in f:
                clip = clip.united(outline(f))
        clip = None if clip.isEmpty() else clip
    blink = 0.0 if (o.blink or 1) < 0 and mood in ("calm", "wow", "angry") else 1.0
    return faces.Face(made, ink, iris, faces.mix(c.get("hair") or c.get("dark") or ink, ink, .25), mood, blink, dx, dy, mouth, nose,
                      eyes.get("lid", 0.0), clip, any(q["role"] == "extra" and not q["back"] and head and on_head(q, head["id"], by) and not covers(q, eyes) for q in d["parts"]))


def face(x, d, o, t, act, into, alpha, styled=None):
    """Глаза, рот и щёки: моргают, смотрят по сторонам и показывают настроение."""
    eyes = d.get("eyes")
    born = getattr(o, "born", 1.0)
    if not eyes or born < .72:
        return
    mood, dx, dy = expression(eyes, o, act)
    x.save()
    if eyes["in"]:
        alpha *= into(eyes["in"])                       # голову спрятали — лица тоже нет
    x.alpha = alpha
    if styled:
        faces.face(x, styled)
        return x.restore()
    a, b = eyes["r"]
    blink = (o.blink or 1) < 0 and mood in ("calm", "wow", "angry")
    for n, at in enumerate(eyes["x"]):
        cx, cy = at + dx, eyes["y"] + dy
        if eyes["white"]:
            x.path = QPainterPath()
            x.path.addEllipse(QPointF(at + dx * .3, eyes["y"] + dy * .3), min(a * 1.75, a + 1.7), min(b * 1.5, b + 1.7))
            x.paint = eyes["white"]
            x.fill()
        if mood == "pain":
            s = 1 if at < 0 else -1
            x.lines(((cx - s * a, cy - 2.4), (cx + s * a * .7, cy), (cx - s * a, cy + 2.4)), 1.9, eyes["ink"])
        elif mood in ("happy", "shut", "sleepy") or blink:
            x.begin()
            x.arc(cx, cy + (1.6 if mood == "happy" else -1.4), a + .7, 3.5, 5.92) if mood == "happy" else x.arc(cx, cy - 1.2, a + .7, .36, 2.78)
            x.wide, x.cap, x.ink = 2.0, "round", eyes.get("glow") or eyes["ink"]
            x.stroke()
        else:
            k = 1.18 if mood == "wow" else 1.0
            if eyes["box"]:
                x.slab(cx - a * k, cy - b * k, a * 2 * k, b * 2 * k, min(a, 1.8), eyes["ink"])
            else:
                x.path = QPainterPath()
                x.path.addEllipse(QPointF(cx, cy), a * k, b * k)
                x.paint = eyes["ink"]
                x.fill()
            if eyes.get("sweet"):                       # большой блик сверху и маленький снизу: взгляд живой
                x.dot(cx + a * .3, cy - b * .4, a * .42, "#ffffff")
                x.dot(cx - a * .34, cy + b * .42, a * .2, "#ffffffb0")
            elif eyes["shine"]:
                x.dot(cx + a * .32, cy - b * .42, a * .36, "#ffffff")
            if eyes.get("lid") and mood == "calm":          # веко сверху: край ровный, взгляд невозмутимый
                x.save()
                x.begin()
                x.oval(cx, cy, a + .7, b + .7, 0, 0, 7)
                x.clip()
                x.paint, edge = eyes["shade"], cy - b + eyes["lid"] * 2 * b
                x.block(cx - a - 2, cy - b - 2, a * 2 + 4, edge - cy + b + 2)
                x.lines(((cx - a - 1, edge), (cx + a + 1, edge)), 1.1, eyes["ink"])
                x.restore()
            if mood == "angry":
                s = 1 if at < 0 else -1
                x.lines(((cx - s * (a + 1.6), cy - b - 2.6), (cx + s * (a + .8), cy - b + .6)), 2.0, eyes["ink"])
    if d.get("cheeks"):
        c = d["cheeks"]
        x.alpha = alpha * .55
        mid = sum(eyes["x"]) / max(1, len(eyes["x"]))            # щёки по сторонам от глаз, а не от середины листа: голова бывает сбоку
        solid = skin(d)
        for s in (-1, 1):
            if solid.contains(QPointF(mid + s * c["x"], c["y"])):       # мимо лица щека не висит
                x.path = QPainterPath()
                x.path.addEllipse(QPointF(mid + s * c["x"] + dx * .6, c["y"] + dy * .5), 2.7, 1.8)
                x.paint = c["ink"]
                x.fill()
        x.alpha = alpha
    m = d.get("mouth")
    if m and mood != "shut":
        cx, cy, w = m["x"] + dx * .8, m["y"] + dy * .5, m["w"] / 2
        if mood in ("wow", "pain"):
            x.path = QPainterPath()
            x.path.addEllipse(QPointF(cx, cy), w * .8, w if mood == "wow" else w * .5)
            x.paint = m["ink"]
            x.fill()
        elif m["flat"] or mood in ("angry", "sleepy"):
            x.lines(((cx - w, cy), (cx + w, cy)), 1.9, m["ink"])
        else:
            x.begin()
            x.arc(cx, cy - w * .55, w, .35, 2.8)
            x.wide, x.cap, x.ink = m.get("line", 1.9), "round", m["ink"]
            x.stroke()
    x.restore()


def canopy(x, d, o, t, air):
    """Парашют садится по настоящей макушке, цвета из палитры. Свой рисунок купола тоже можно."""
    k, high, own = o.par, top(d), d["parachute"]
    base, tall = -high - 20, 27 * k
    x.shift(0, -18)
    x.turn(sin(t * 2.2) * .12 + (0 if air else (1 - k) * 1.2))
    x.shift(0, 18)
    x.scale(.3 + .7 * k, 1)
    x.shift(0, (1 - k) * 18)
    rim = (-34, -20.4, -6.8, 6.8, 20.4, 34)
    for e in rim:
        x.lines(((e * .97, base), (e * .1, -high + 3)), 1, "#FFF6EA")
    x.dot(0, -high + 2.5, 2, own["colors"][0])
    if own["draw"]:                                       # свой купол: край на y = 0, ширина 68, высота до 30
        x.save()
        x.shift(0, base)
        x.scale(1, max(.05, k))
        ink(x, own["draw"])
        x.restore()
        return
    count = len(own["colors"])
    for q in range(5):
        l, r = rim[q], rim[q + 1]
        x.begin()
        if own["square"]:
            bow = lambda e: base - tall * .62 - 5 * (1 - (e / 34) ** 2)
            x.move(l, base + 1)
            x.line(l, bow(l))
            x.quad((l + r) / 2, bow((l + r) / 2) - .6, r, bow(r))
            x.line(r, base + 1)
        else:
            x.move(l, base)
            for e in range(9):
                x.line(l * cos(e * tau / 32), base - tall * sin(e * tau / 32))
            for e in range(9):
                x.line(r * sin(e * tau / 32), base - tall * cos(e * tau / 32))
        x.quad((l + r) / 2, base - 4.5, l, base)
        x.paint = own["colors"][min(q, 4 - q) % count if count < 5 else q]
        x.fill()
    x.dot(0, base - tall * (.8 if own["square"] else 1), 2.4, own["colors"][-1])
