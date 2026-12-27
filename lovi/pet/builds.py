"""Телосложения: тот же персонаж по тем же данным, но другого сложения. Голова и лицо только уменьшаются целиком."""

from PySide6.QtGui import QPainterPath

from . import figure, kin

NAMES = (("puffy", "Пухлый"), ("slim", "Стройный"), ("athlete", "Атлет"))
chosen = "puffy"                                        # как и лицо: одно на всю программу

# legs — насколько длиннее ноги, torso — туловище, head — голова, wide — ширина туловища у шеи, на поясе и у бёдер,
# arm — толщина и длина рук, leg — толщина, расстановка и ступни
KINDS = {
    "slim": dict(legs=6.0, torso=4.0, head=.86, wide=(.82, .66, .76), arm=(.66, 1.18), leg=(.62, .8, .82)),
    "athlete": dict(legs=5.0, torso=5.0, head=.83, wide=(1.45, .98, .72), arm=(1.45, 1.16), leg=(1.08, 1.08, 1.0)),
}


def use(key):
    global chosen
    chosen = key if key in dict(NAMES) else "puffy"


def of(data):
    """Персонаж выбранного сложения. Считаем один раз и держим при нём: ключи с «_» на диск не пишутся."""
    if chosen not in KINDS or data.get("free"):
        return data
    made = data.setdefault("_builds", {})
    if chosen not in made:
        made[chosen] = shape(data, chosen)
    return made[chosen]


def shape(data, kind):
    """Новое описание персонажа. «Пухлый» — как нарисован."""
    if kind not in KINDS:
        return data
    k = KINDS[kind]
    parts = data["parts"]
    by = {p["id"]: p for p in parts}
    head = kin.head_of(data)
    hbox = None
    for f in head["draw"] if head else ():
        if "fill" in f:
            r = kin.outline(f).boundingRect()
            hbox = r if hbox is None else hbox.united(r)
    if hbox is None:                                        # головы не найти: оставляем как нарисован
        return data
    legs = data.get("legs")
    hip = legs["h"] if legs else 4.0                        # высота бёдер над полом
    blob = head["role"] != "head" or hbox.bottom() > -hip - 3   # голова и есть всё тело: уменьшаем целиком и ставим на ноги
    neck = min(hbox.bottom(), -hip - 6)
    torso = -hip - neck
    hip2, torso2 = hip + (k["legs"] * (.7 if blob else 1) if legs else 0), torso + k["torso"]
    neck2 = -hip2 - torso2
    cx = hbox.center().x()
    hs = k["head"] if not blob else 1 - (1 - k["head"]) * (.3 if kind == "athlete" else 1)      # комок-силач остаётся крупным

    def height(y):
        if y >= -hip:
            return y * hip2 / hip
        if y >= neck:
            return -hip2 + (y + hip) * torso2 / torso
        return neck2 + (y - neck)

    def width(y):
        top, middle, low = k["wide"]
        if y < neck:
            return top + (1 - top) * min(1.0, (neck - y) / 10)
        v = min(1.0, (y - neck) / torso)
        return top + (middle - top) * v / .65 if v < .65 else middle + (low - middle) * (v - .65) / .35

    solid = []                                             # фигуры тела до и после

    def body(x, y):
        return cx + (x - cx) * width(y), height(y)

    def headed(x, y):
        return cx + (x - cx) * hs, -hip2 + (y + hip) * hs if blob else neck2 + (y - neck) * hs

    def owner(one, role):
        while one:
            if one["role"] == role or role == "head" and one["id"] == head["id"]:
                return one
            one = by.get(one["in"])
        return None

    def rigid(one):
        """Всё, к чему крепятся руки: по нему меряем, где у нового тела бок."""
        return not one["back"] and not owner(one, "arm") and not owner(one, "tail")

    def edge(rows, y, side):
        """Где бок тела на высоте y, считая от середины. 0 — тела там нет."""
        band, found = QPainterPath(), 0.0
        band.addRect(cx if side > 0 else cx - 90, y - 1, 90, 2)
        for f in rows:
            if "fill" in f:
                cut = kin.outline(f).intersected(band)
                if not cut.isEmpty():
                    r = cut.boundingRect()
                    found = max(found, r.right() - cx if side > 0 else cx - r.left())
        return found

    def armed(arm):
        ax, ay = arm["at"]
        by_ = headed(ax, ay)[1] if blob else height(ay)
        side = 1 if ax >= cx else -1
        was, now = edge(solid[0], ay, side), edge(solid[1], by_, side)
        if was and now:                                      # плечо остаётся там же относительно бока
            bx = cx + (ax - cx) * max(.55, min(1.7, now / was))
        else:
            bx = headed(ax, ay)[0] if blob else body(ax, ay)[0]
        return lambda x, y: (bx + (x - ax) * k["arm"][1], by_ + (y - ay) * k["arm"][1])

    def place(one):
        """Как переносить точки этой детали: (перенос, во сколько раз радиусы, во сколько раз линии)."""
        if one is None:
            return None
        if owner(one, "head") or blob and not owner(one, "arm") and not owner(one, "tail"):
            return headed, hs, hs
        arm = owner(one, "arm")
        if arm:
            return armed(arm), k["arm"][1], k["arm"][0]
        tail = owner(one, "tail")
        if tail:                                            # хвост не тянем: переносим вслед за тем местом, откуда он растёт
            ax, ay = tail["at"]
            bx, by_ = body(ax, ay)
            return (lambda x, y: (x + bx - ax, y + by_ - ay)), 1.0, 1.0
        return body, None, 1.0

    def figures(rows, move, grow, thick):
        made = []
        for f in rows:
            g = dict(f)
            if "path" in f:
                path = QPainterPath(kin.trace(f["path"]))
                for n in range(path.elementCount()):
                    e = path.elementAt(n)
                    path.setElementPositionAt(n, *move(e.x, e.y))
                g["path"] = figure.written(path) + ("Z" if f["path"].rstrip().endswith(("Z", "z")) else "")
            else:
                key = "oval" if "oval" in f else "box"
                r = kin.outline(f).boundingRect()
                x, y = move(r.center().x(), r.center().y())
                s = grow if grow else (width(r.center().y()) + 1) / 2
                if key == "oval":
                    g[key] = [x, y, f[key][2] * s, f[key][3] * s]
                else:
                    g[key] = [x - r.width() * s / 2, y - r.height() * s / 2, r.width() * s, r.height() * s, f[key][4] * s]
            if "line" in f:
                g["wide"] = f["wide"] * thick
            made.append(g)
        return made

    out = {key: v for key, v in data.items() if not key.startswith("_")}
    made = {}

    def rebuild(p):
        move, grow, thick = place(p)
        made[p["id"]] = dict(p, at=list(move(*p["at"])), draw=figures(p["draw"], move, grow, thick))

    for p in parts:                                        # сначала тело: руки крепятся уже к новому
        if not owner(p, "arm"):
            rebuild(p)
    solid.append([f for p in parts if rigid(p) for f in p["draw"]])
    solid.append([f for p in parts if rigid(p) for f in made[p["id"]]["draw"]])
    for p in parts:
        if owner(p, "arm"):
            rebuild(p)
    out["parts"] = [made[p["id"]] for p in parts]

    def shifted(rows, at):
        """Свободный предмет не тянем: переносим целиком вслед за местом, где он появляется."""
        boxes = [kin.outline(f).boundingRect() for f in rows]
        if not boxes:
            return (lambda x, y: (x, y)), list(at)
        whole = boxes[0]
        for r in boxes[1:]:
            whole = whole.united(r)
        x, y = whole.center().x(), whole.center().y()
        nx, ny = body(x, y)
        move = lambda a, b: (a + nx - x, b + ny - y)
        return move, list(move(*at))

    def play(act):
        props = []
        for one in act["props"]:
            if one["in"]:
                move, grow, thick = place(by[one["in"]])
                props.append(dict(one, at=list(move(*one["at"])), draw=figures(one["draw"], move, grow, thick)))
            else:
                move, at = shifted(one["draw"], one["at"])
                props.append(dict(one, at=at, draw=figures(one["draw"], move, 1.0, 1.0)))
        return dict(act, props=props)

    out["acts"] = [play(a) for a in data["acts"]]
    if "slide" in data:
        out["slide"] = play(data["slide"])
    if legs:
        wide, apart, foot = k["leg"]
        out["legs"] = dict(legs, h=hip2, wide=legs["wide"] * wide, x=max(2.0, legs["x"] * apart), size=legs["size"] * foot)
    if data.get("eyes"):
        e = data["eyes"]
        move = headed if not e["in"] or owner(by[e["in"]], "head") else body
        out["eyes"] = dict(e, x=[move(x, e["y"])[0] for x in e["x"]], y=move(cx, e["y"])[1], r=[r * hs for r in e["r"]])
    if data.get("mouth"):
        m = data["mouth"]
        x, y = headed(m["x"], m["y"])
        out["mouth"] = dict(m, x=x, y=y, w=m["w"] * hs, line=m.get("line", 1.9) * hs)
    if data.get("cheeks"):
        c = data["cheeks"]
        out["cheeks"] = dict(c, x=c["x"] * hs, y=headed(cx, c["y"])[1])
    return out
