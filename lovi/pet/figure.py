"""Готовая милая фигура: чужой ИИ выбирает уши, хвост, мордочку и цвета, а пропорции, лицо и лапы уже нарисованы.

Рисовать зверя вслепую, числами, языковая модель умеет плохо: глаза вылезают, морда едет. Здесь это сделано заранее:
большая голова, низко и широко посаженные глаза, маленький нос, короткие лапы. Своё ИИ добавляет поверх: шляпу, шарф,
узор и предметы."""
import re

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QPainterPath, QTransform

EARS = ("fox", "cat", "bear", "bunny", "dog", "mouse", "horns", "none")
TAILS = ("fluffy", "long", "puff", "short", "dragon", "none")
FACES = ("mask", "muzzle", "patches", "beak", "plain")
MARKS = ("belly", "socks", "stripes", "spots", "brow")
IDS = ("tail", "body", "armL", "armR", "head", "earL", "earR", "face", "nose")

ROUND = "M0-46C10-46 18.5-40.5 18.5-31C18.5-21.5 10.5-16 0-16C-10.5-16-18.5-21.5-18.5-31C-18.5-40.5-10-46 0-46Z"
TUFTS = "M0-46C9-46 16.5-41 17.7-33C18.3-29 19.6-26.300 22-24C16.500-20.500 9.500-16 0-16C-9.500-16-16.500-20.500-22-24C-19.600-26.300-18.300-29-17.700-33C-16.500-41-9-46 0-46Z"
EAR = {"fox": ("M4.500-43C7-50 12-56.500 15.500-57.500C19-53 20.500-44 18-35C14-41 10-43 4.500-43Z", "M10-45C11.500-49.500 13.800-52.500 15.300-53C17-49.500 17.600-44.500 16.800-39.500C14.800-42.500 12.800-44.300 10-45Z"),
       "cat": ("M4-44C7-49.500 12-54 15-54.500C18-50 19-42.500 17.800-35Z", "M9.500-45.300C11.500-48.600 13.500-50.500 14.800-51C16.300-48 16.800-43.800 16.400-39.500Z"),
       "bunny": ("M6-41C3.500-54 7-75 14-76C21.500-76.500 21.500-56 16.800-37Z", "M9.300-44C7.800-55 10.200-70 14-70.800C18-71 18-56 14.800-41.500Z"),
       "dog": ("M12.500-43C19-45 25-37 24.500-28C24-22 18.500-20.500 17-25.500C15.500-31 13.500-36 12.500-43Z", ""),
       "horns": ("M6.500-43C7-49 10-53 14.500-54C14.500-49 14.500-44.500 12.500-40Z", "")}
OVAL = {"bear": ((12.5, -43.5, 6.6, 6.6), (12.8, -43.2, 3.7, 3.7)), "mouse": ((15.5, -44, 9.4, 9.4), (15.8, -43.6, 6, 6))}
FACE = "M-22-24C-17.500-28.500-11.500-28.500-7.500-24.800C-4.500-26-2-30 0-34C2-30 4.500-26 7.500-24.800C11.500-28.500 17.500-28.500 22-24C16.500-20.500 9.500-16 0-16C-9.500-16-16.500-20.500-22-24Z"
BODY = "M0-24C7-24 10.800-17 11.400-10.500C12-4.500 8-2.500 0-2.500C-8-2.500-12-4.500-11.400-10.500C-10.800-17-7-24 0-24Z"
TAIL = {"fluffy": ([("M-4-5C-15 0-31-4-33.500-18C-35-28-30-38.500-21.500-42C-22.500-35.500-19-31-14.500-26.500C-10-22-8.500-15-5-11Z", "main"),
                    ("M-33.800-21C-35-30-29.500-38.500-21.500-42C-22.500-35.500-19-31-15.300-27.300C-17-24.500-19.500-26.500-21.500-23C-24-26-27.500-19.500-33.800-21Z", "light")], ()),
        "short": ([("M-6-6C-13-6-18-11-17.500-18C-12-17.500-7-14-5-10Z", "main")], ()),
        "dragon": ([("M-4-4C-14-1-25-4-27-14C-27.500-18-26-21-24-22.500C-24-18-21-13.500-15-12.500C-10.500-11.800-7-13-5-14Z", "main"), ("M-24-22C-29-22-31-27-29-31C-26-30.500-21.500-28-21-23.500C-21.800-22.600-22.800-22-24-22Z", "accent")], ())}


def mix(a, b, share):
    """Цвет между двумя; не разобрали — первый."""
    try:
        one, two = ([int(c.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)] for c in (a, b))
    except (ValueError, AttributeError, IndexError):
        return a
    return "#" + "".join(f"{round(x + (y - x) * share):02X}" for x, y in zip(one, two))


def mirror(road):
    """Путь из M, C и Z заглавными → он же слева."""
    nums = iter(range(10 ** 6))
    return re.sub(r"[-+]?(?:\d+\.\d+|\d+|\.\d+)", lambda m: f"{-float(m[0]):g} " if next(nums) % 2 == 0 else f"{float(m[0]):g} ", road)


def pair(kind, right, left, **more):
    return [{"id": kind + "R", **right, **more}, {"id": kind + "L", **left, **more}]


ROOM = {"bunny": 21, "cat": 16.5, "fox": 16.5, "horns": 16, "bear": 15.5, "mouse": 15.5, "dog": 31}      # сколько места для шляпы между ушами


def written(path):
    """Путь Qt → буквы SVG."""
    out, n = [], 0
    while n < path.elementCount():
        e = path.elementAt(n)
        many = 3 if e.type == QPainterPath.ElementType.CurveToElement else 1
        dots = " ".join(f"{path.elementAt(n + k).x:.2f} {path.elementAt(n + k).y:.2f}" for k in range(many))
        out.append(("C" if many == 3 else "M" if e.type == QPainterPath.ElementType.MoveToElement else "L") + dots)
        n += many
    return "".join(out)


def crowned(parts, ears):
    """Шляпа садится между ушами, а не на них: по ушам зверя и узнают. Не разобрали рисунок — вернём как было, скажет check()."""
    if ears not in ROOM:
        return parts
    from . import kin
    hats, whole = [], QRectF()
    try:
        for one in parts:
            if not isinstance(one, dict) or one.get("in") not in (None, "head"):
                continue
            box = QRectF()
            for f in one["draw"]:
                box = box.united(kin.outline(f).boundingRect())
            if box.bottom() < -32 and box.center().y() < -41 and abs(box.center().x()) < 8:
                hats.append(one)
                whole = whole.united(box)
        if not hats or whole.width() <= ROOM[ears] + .2:
            return parts
        k = ROOM[ears] / whole.width()
        move = QTransform().translate(0, -42.5).scale(k, k).translate(-whole.center().x(), -whole.bottom())
        made = []
        for one in parts:
            if any(one is hat for hat in hats):
                spot = move.map(QPointF(*map(float, one.get("at", [0, -44]))))
                one = {**one, "at": [round(spot.x(), 2), round(spot.y(), 2)], "in": "head", "back": False,
                       "draw": [{**{q: v for q, v in f.items() if q not in ("oval", "box")}, "path": written(move.map(kin.outline(f))), **({"wide": max(.8, f.get("wide", 2) * k)} if f.get("line") else {})} for f in one["draw"]]}
            made.append(one)
        return made
    except (KeyError, TypeError, ValueError, IndexError, ZeroDivisionError, OverflowError, UnboundLocalError, AttributeError):
        return parts


def build(raw):
    """raw с полем figure → обычное описание: наши детали, а за ними детали ИИ."""
    fig = raw.get("figure")
    if not isinstance(fig, dict):
        return raw
    out = {k: v for k, v in raw.items() if k != "figure"}
    colours = dict(raw.get("colors") or {}) if isinstance(raw.get("colors"), dict) else {}
    for name, usual in (("main", "#F08A3C"), ("light", "#FFEBD2"), ("dark", "#A8502A"), ("accent", "#FFC95C"), ("ink", "#2E1B1A"), ("blush", "#F2766B")):
        colours.setdefault(name, usual)
    colours["deep"] = mix(colours["main"], colours["dark"], .13)         # тело и лапы чуть темнее головы: не сливаются
    colours["petal"] = mix(colours["blush"], colours["light"], .45)
    out["colors"] = colours
    ears = fig.get("ears") if fig.get("ears") in EARS else "none"
    tail = fig.get("tail") if fig.get("tail") in TAILS else "none"
    kind = fig.get("face") if fig.get("face") in FACES else "muzzle"
    marks = [m for m in fig.get("marks") or () if m in MARKS] if isinstance(fig.get("marks"), list) else ["belly"]
    paw = "dark" if "socks" in marks else "deep"
    head = TUFTS if kind == "mask" else ROUND
    parts = []
    if tail in TAIL:
        parts.append({"id": "tail", "role": "tail", "at": [-6, -7], "back": True, "draw": [{"path": r, "fill": "deep" if c == "main" else c} for r, c in TAIL[tail][0]]})
    elif tail == "long":
        rings = [{"path": "M-24.500-25C-24-28-26-31-27-30.500", "line": "dark", "wide": 5.2}] if "stripes" in marks or "socks" in marks else []
        parts.append({"id": "tail", "role": "tail", "at": [-7, -7], "back": True, "draw": [{"path": "M-6-6C-19-3-26-12-24.500-22C-24-26-25-30-27-30.500", "line": "deep", "wide": 5.2}, *rings]})
    elif tail == "puff":
        parts.append({"id": "tail", "role": "tail", "at": [-9, -9], "back": True, "draw": [{"oval": [-13, -9, 5.4, 5.2], "fill": "light"}]})
    body = [{"path": BODY, "fill": "deep"}]
    if "belly" in marks or kind == "beak":
        body.append({"oval": [0, -9.8, 7.4, 7.2], "fill": "light"})
    if "stripes" in marks:
        body += [{"path": r, "line": "dark", "wide": 2.2} for r in ("M-11-12C-9.500-11.500-8.500-11-7.800-10", "M11-12C9.500-11.500 8.500-11 7.800-10")]
    parts.append({"id": "body", "role": "body", "at": [0, -4], "draw": body})
    wide = 7.4 if kind == "beak" else 6
    arm = "M9.300-17.300C12.300-15.500 14-12.500 13.600-9.300"
    tip = lambda s: [{"oval": [s * 13.5, -9, wide / 2 + .3, wide / 2], "fill": paw}] if paw != "deep" else []
    parts += pair("arm", {"side": "r", "at": [9.5, -17], "draw": [{"path": arm, "line": "deep", "wide": wide}, *tip(1)]},
                  {"side": "l", "at": [-9.5, -17], "draw": [{"path": mirror(arm), "line": "deep", "wide": wide}, *tip(-1)]}, role="arm")
    parts.append({"id": "head", "role": "head", "at": [0, -19], "draw": [{"path": head, "fill": "main"}]})
    if ears in EAR:
        big, small = EAR[ears]
        tone = "accent" if ears == "horns" else "dark" if ears == "dog" else "main"
        inner = "petal"
        draw = lambda flip: [{"path": flip(big), "fill": tone}, *([{"path": flip(small), "fill": "dark" if ears == "fox" else inner}] if small else [])]
        parts += pair("ear", {"at": [12, -41], "draw": draw(lambda r: r)}, {"at": [-12, -41], "draw": draw(mirror)}, role="head", back=ears != "dog", **{"in": "head"})
    elif ears in OVAL:
        big, small = OVAL[ears]
        draw = lambda s: [{"oval": [s * big[0], *big[1:]], "fill": "dark" if "socks" in marks or kind == "patches" else "main"}, {"oval": [s * small[0], *small[1:]], "fill": "petal"}]
        parts += pair("ear", {"at": [12, -41], "draw": draw(1)}, {"at": [-12, -41], "draw": draw(-1)}, role="head", back=True, **{"in": "head"})
    spots = []
    if "stripes" in marks:
        spots += [{"path": r, "line": "dark", "wide": 2.3} for r in ("M0-45V-39.500", "M-5-44.300C-5-42.500-4.700-41-4.300-40", "M5-44.300C5-42.500 4.700-41 4.300-40")]
    if "spots" in marks:
        spots += [{"oval": o, "fill": "dark"} for o in ([-9.5, -40, 3.2, 2.5], [-4.5, -43, 1.7, 1.4], [11, -38.5, 2, 1.7])]
    if kind == "mask":
        spots.append({"path": FACE, "fill": "light"})
    if kind == "patches":
        spots += [{"path": r, "fill": "dark"} for r in (mirror("M3.500-28C3.500-33 7-36 10.500-34.500C14-33 14.500-28 12-24.800C9.500-22 3.500-23 3.500-28Z"), "M3.500-28C3.500-33 7-36 10.500-34.500C14-33 14.500-28 12-24.800C9.500-22 3.500-23 3.500-28Z")]
    if kind == "muzzle" and ears in ("bunny", "cat", "mouse"):           # две пухлые щёчки вместо медвежьей морды
        spots += [{"oval": [s * 3.3, -21.2, 4.5, 3.9], "fill": "light"} for s in (-1, 1)]
    elif kind in ("muzzle", "patches"):
        spots.append({"oval": [0, -21.8, 6.8, 4.7], "fill": "light"})
    if kind == "beak":
        spots.append({"path": "M0-32C3-39.500 14.500-39 14.500-29C14.500-21.500 7.500-17.500 0-17.500C-7.500-17.500-14.500-21.500-14.500-29C-14.500-39-3-39.500 0-32Z", "fill": "light"})
    if "brow" in marks:
        spots += [{"oval": [s * 7.4, -36.6, 2.2, 1.2], "fill": "light"} for s in (-1, 1)]
    if spots:
        parts.append({"id": "face", "role": "head", "in": "head", "at": [0, -19], "draw": spots})
    nose = {"beak": [{"path": "M-4.200-25.500C-2-27.300 2-27.300 4.200-25.500C3.200-22.800 1.200-21.300 0-21.300C-1.200-21.300-3.200-22.800-4.200-25.500Z", "fill": "accent"}], "plain": []}.get(
        kind, [{"path": "M-2.300-25.300C-1.500-26.300 1.500-26.300 2.300-25.300C2.300-23.900 .800-22.900 0-22.900C-.800-22.900-2.300-23.900-2.300-25.300Z", "fill": "ink"}, {"oval": [-.7, -25.1, .6, .4], "fill": "#FFFFFFAA"}])
    if nose and kind == "muzzle" and ears in ("bunny", "cat", "mouse"):
        nose[0]["fill"] = "blush"
        if ears == "bunny":
            nose = [{"box": [-2, -19.6, 4, 2.9, 1], "fill": "#FFFFFF"}, {"path": "M0-19.200V-17.300", "line": "petal", "wide": .7}, *nose]
        else:
            nose += [{"path": road, "line": "ink", "wide": .7} for road in ("M9.500-22.300L15.500-23.500", "M9.500-20.300L15.300-19.800", "M-9.500-22.300L-15.500-23.500", "M-9.500-20.300L-15.300-19.800")]
    if nose:
        parts.append({"id": "nose", "role": "head", "in": "head", "at": [0, -24], "clean": True, "draw": nose})
    own = raw.get("parts") if isinstance(raw.get("parts"), list) else []
    out["parts"] = parts + crowned([p for p in own if not (isinstance(p, dict) and p.get("id") in IDS)], ears)
    out["figure"] = {"ears": ears, "tail": tail, "face": kind, "marks": marks}
    out["legs"] = {"x": 5.6, "h": 5, "wide": 6.6, "ink": paw, "foot": "accent" if kind == "beak" else paw, "size": 3.3}
    light = kind == "patches"
    out["eyes"] = {"x": [-7.6, 7.6], "y": -28.8, "r": [2.7, 3.5] if light else [3.1, 4.1], "ink": "ink", "in": "head", "sweet": True}
    if light:
        out["eyes"]["glow"] = "light"
    if kind == "beak":
        out.pop("mouth", None)
    else:
        out["mouth"] = {"x": 0, "y": -20.4 if kind != "plain" else -21.5, "w": 4.6, "ink": "ink"}
    out["cheeks"] = {"x": 13.2, "y": -23.6, "ink": "blush"}
    return out
