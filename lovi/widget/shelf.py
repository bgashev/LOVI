"""Размеры, раскладка по сетке и память о том, что где стоит."""
import json
import math
import sys
import uuid

from .. import store

SIZES = {"S": (160, 160), "M": (330, 160), "L": (330, 330), "T": (670, 160), "X": (670, 330)}
TITLES = {"S": "Маленький", "M": "Средний", "L": "Большой", "T": "Полоса", "X": "Огромный"}
NAMES = {"S": "S", "M": "M", "L": "L", "T": "Полоса", "X": "XL"}
CELL, GAP = 85, 10             # клетка вместе с промежутком: все размеры ложатся ровно
LEAST, MOST = (2, 2), (12, 8)  # клеток: меньше и больше за край не растянуть
EDGE = 22                      # от края рабочей области
LOOKS = (("glass", "Стекло"), ("black", "Сплошное"), ("card", "Карточка"))
STYLES = (("gauge", "Приборы"), ("thing", "Предметы"), ("scene", "Картины"))
TONES = (("lovi", "Как в LOVI", "ai"), ("system", "Как в системе", "pc"), ("light", "Светлые", "sun"), ("dark", "Тёмные", "moon"))
FILE = "widgets.json"
CODE = 1_400_000               # знаков: больше окно браузера не принимает


def cells(size):
    """Имя готового размера или уже (клеток в ширину, в высоту)."""
    if not isinstance(size, str):
        return tuple(size)
    w, h = SIZES[size]
    return (w + GAP) // CELL, (h + GAP) // CELL


def shape(one):
    """Сколько клеток занимает виджет: растянутый помнит своё, остальные живут по имени размера."""
    return (one["w"], one["h"]) if one.get("w") and one.get("h") else cells(one["s"])


def points(size):
    """Размер в точках экрана."""
    w, h = cells(size)
    return w * CELL - GAP, h * CELL - GAP


def preset(size):
    """Имя готового размера, если это он."""
    return next((name for name in SIZES if cells(name) == tuple(cells(size))), "")


def plan(names, wide, high):
    """Какую из готовых раскладок взять для любого окна и во сколько раз её увеличить."""
    def off(name):
        w, h = SIZES[name]
        return abs(math.log(wide / high * h / w)) + .3 * abs(math.log(min(wide / w, high / h)))
    name = min(names, key=off)
    w, h = SIZES[name]
    return name, min(wide / w, high / h)


def shapes(names):
    """Все размеры, в которых раскладкам names не тесно и не пусто."""
    out = {cells(n) for n in names}
    for w in range(LEAST[0], MOST[0] + 1):
        for h in range(LEAST[1], MOST[1] + 1):
            wide, high = points((w, h))
            name, k = plan(names, wide, high)
            a, b = SIZES[name]
            if .9 <= k <= 1.8 and wide / k / a <= 1.37 and high / k / b <= 1.16:          # лишней ширине дело найдётся, лишняя высота зияет
                out.add((w, h))
    return out


PET = {"on": False, "who": "cat", "look": "comic", "mood": "usual", "size": "usual", "face": "usual", "folders": True, "finder": False}      # finder: на Mac о доступе к значкам уже спрашивали


def pet(kept):
    """Персонаж: что сохранено, а испорченное — по умолчанию."""
    from ..pet import body, faces, looks, mind, own  # noqa: F401  own добавляет своих
    kept = dict(kept) if isinstance(kept, dict) else {}
    if kept.get("look") == "clay":                 # «Пластилина» больше нет
        kept["look"] = "flat"
    skip = {"finder", "build"}                     # "build": прежнее телосложение, выбора больше нет
    if sys.platform == "darwin" and not kept.get("finder"):
        skip.add("folders")                        # на Mac значки включала и выключала сама программа
    was = {k: v for k, v in {**PET, "look": "pixel"}.items() if k not in skip}
    if {k: v for k, v in kept.items() if k not in skip} == was:     # персонажа ни разу не настраивали: прежний «Пиксель» был не выбором, а умолчанием
        kept["look"] = PET["look"]
    if sys.platform == "darwin" and not kept.get("finder"):    # прежнее «значки выключены» поставила программа, а не человек
        kept["folders"] = True
    known = {"who": [h.key for h in body.HEROES], "look": [k for k, _ in looks.LOOKS], "mood": list(mind.SPEED), "size": list(looks.SIZES), "face": [k for k, _ in faces.KINDS]}
    return {k: (kept[k] if kept.get(k) in known[k] else usual) if k in known else bool(kept.get(k, usual)) for k, usual in PET.items()}


def load():
    try:
        body = json.loads((store.data_dir() / FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        body = {}
    if not isinstance(body, dict):
        body = {}
    kept = []
    for one in body.get("all", []) if isinstance(body.get("all"), list) else []:
        try:
            if one["s"] in SIZES:
                own = {k: int(one[k]) for k, least, most in (("w", LEAST[0], MOST[0]), ("h", LEAST[1], MOST[1])) if isinstance(one.get(k), int) and least <= one[k] <= most}
                kept.append({**(own if len(own) == 2 else {}), "id": str(one["id"]), "k": str(one["k"]), "s": one["s"], "x": int(one["x"]), "y": int(one["y"]), "screen": str(one.get("screen", "")),
                             "data": one.get("data") if isinstance(one.get("data"), dict) else {}})
        except (KeyError, TypeError, ValueError):
            continue
    mine = [{"id": str(m.get("id", "")), "name": str(m.get("name", ""))[:60], "code": m["code"], "fit": m["fit"], "part": m.get("part"), "s": m["s"], "shot": str(m.get("shot", ""))}
            for m in (body.get("mine") if isinstance(body.get("mine"), list) else []) if isinstance(m, dict) and isinstance(m.get("code"), str) and isinstance(m.get("fit"), dict) and m.get("s") in SIZES]
    hide = body.get("hide") if isinstance(body.get("hide"), dict) else {}
    hide = {tab: [g for g in ("built", "mine") if isinstance(hide.get(tab), list) and g in hide[tab]] for tab in ("wid", "pet")}
    return {"cell": body.get("cell"), "hide": hide, "mine": mine, "pet": pet(body.get("pet")), "look": body.get("look") if body.get("look") in dict(LOOKS) else "glass", "style": body.get("style") if body.get("style") in dict(STYLES) else "thing", "tone": body.get("tone") if body.get("tone") in [t[0] for t in TONES] else "lovi", "on": bool(body.get("on", True)), "all": kept}


def save(state):
    path = store.data_dir() / FILE
    part = path.with_suffix(".part")
    part.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    part.replace(path)


def new(kind, size, data=None):
    return {"id": uuid.uuid4().hex[:10], "k": kind, "s": size, "x": 0, "y": 0, "screen": "", "data": data or {}}


def room(wide, high, cell=CELL):
    """Сколько клеток помещается на рабочей области."""
    return max(1, (wide - 2 * EDGE + GAP) // cell), max(1, (high - 2 * EDGE + GAP) // cell)


def free(all_, one, x, y, size, grid):
    w, h = cells(size)
    if x < 0 or y < 0 or x + w > grid[0] or y + h > grid[1]:
        return False
    for other in all_:
        if other is one or other["screen"] != one["screen"]:
            continue
        a, b = shape(other)
        if x < other["x"] + a and other["x"] < x + w and y < other["y"] + b and other["y"] < y + h:
            return False
    return True


def spot(all_, one, size, grid, near=None):
    """Свободное место: рядом с near, а без него справа сверху, где обычно нет значков. None — тесно."""
    found = [(x, y) for x in range(grid[0]) for y in range(grid[1]) if free(all_, one, x, y, size, grid)]
    if not found:
        return None
    if near is not None:
        return min(found, key=lambda c: (c[0] - near[0]) ** 2 + (c[1] - near[1]) ** 2)
    return min(found, key=lambda c: (-c[0], c[1]))
