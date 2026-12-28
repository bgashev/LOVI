"""Скелет персонажа «один в один»: какие кости у кого бывают, за что держатся, насколько гнутся и как ходят.

Рисует чужой ИИ, а двигает LOVI: у сустава есть точка вращения (at) и предел угла. Сустав не выворачивается дальше
природного, кости не отрываются и не растягиваются по воле ИИ, а чего в скелете нет (предмет), то по частям не двигается.
Углы: плюс — по часовой стрелке, персонаж смотрит вправо, R — правая на рисунке (сбоку — ближняя к зрителю)."""
from math import cos, pi, sin

KINDS = ("human", "animal", "creature", "object")
LIMBS = ("armL", "armR", "legL", "legR")
LOWER = {"foreL": "armL", "foreR": "armR", "shinL": "legL", "shinR": "legR"}
NAMES = {"head": "голова", "body": "туловище", "tail": "хвост", "armL": "левая рука", "armR": "правая рука", "foreL": "левое предплечье",
         "foreR": "правое предплечье", "legL": "левая нога", "legR": "правая нога", "shinL": "левая голень", "shinR": "правая голень"}
PAWS = {**NAMES, "armL": "левая передняя лапа", "armR": "правая передняя лапа", "foreL": "низ левой передней лапы", "foreR": "низ правой передней лапы",
        "legL": "левая задняя лапа", "legR": "правая задняя лапа", "shinL": "низ левой задней лапы", "shinR": "низ правой задней лапы"}

# пределы углов; спереди заданы для правой стороны, левая — зеркально
FRONT = {"head": (-14, 14), "body": (-7, 7), "tail": (-40, 40), "arm": (-165, 20), "fore": (-135, 15), "leg": (-16, 8), "shin": (-10, 16)}
SIDE = {"head": (-25, 25), "body": (-15, 25), "tail": (-45, 45), "arm": (-170, 60), "fore": (-140, 0), "leg": (-75, 35), "shin": (0, 120)}
FOUR = {"head": (-30, 35), "body": (-8, 8), "tail": (-45, 45), "arm": (-45, 40), "fore": (-5, 80), "leg": (-40, 40), "shin": (-5, 70)}
SITS = {"head": (-16, 16), "body": (-5, 5), "tail": (-40, 40), "arm": (-14, 8), "fore": (-10, 10), "leg": (-10, 8), "shin": (-8, 10)}


def kind(data):
    return data.get("skeleton") if data.get("skeleton") in KINDS else ""


def side_view(data):
    return data.get("view") == "side"


def bones(what):
    """Кости этого скелета по порядку."""
    if what == "object":
        return ("body",)
    return ("body", "head", *(("tail",) if what != "human" else ()), "armL", "armR", "foreL", "foreR", "legL", "legR", "shinL", "shinR")


def required(what, without=()):
    """Без чего персонажа не собрать. У существа локти и колени по желанию, хвост — всегда."""
    out = [b for b in bones(what) if b != "tail" and not (what == "creature" and b in LOWER)]
    return [b for b in out if b == "body" or b not in without and LOWER.get(b) not in without]


def holds(what, bone):
    """За что держится кость. Ноги (и передние лапы) — сами по себе: тело качается, а ступни на полу."""
    if bone in LOWER:
        return LOWER[bone]
    if bone in ("head", "tail") or bone in ("armL", "armR") and what != "animal":
        return "body"
    return None


def role(bone):
    return {"fore": "arm", "shin": "leg"}.get(bone[:-1], bone.rstrip("LR"))


def limits(data, bone):
    what, name = bone.rstrip("LR"), kind(data)
    table_ = (FOUR if side_view(data) else SITS) if name == "animal" else SIDE if side_view(data) else FRONT
    low, high = table_[what]
    if name == "creature" and what == "arm" and not side_view(data):
        high = 45                                       # крылья машут шире рук
    if not side_view(data) and bone.endswith("L"):
        low, high = -high, -low
    return low, high


def walk(data, bone, p):
    part, right = bone.rstrip("LR"), bone.endswith("R")
    half = 0.0 if right else pi
    s = 1 if right else -1
    if kind(data) == "animal" and side_view(data):              # шаг по диагоналям: передняя правая с задней левой
        ph = half if part in ("arm", "fore") else half + pi
        if part in ("arm", "leg"):
            return {}, -20 * sin(p + ph)
        if part in ("fore", "shin"):
            return {}, 42 * max(0.0, cos(p + ph))
        return {}, {"head": 3 * sin(p * 2), "tail": 12 * sin(p)}.get(part, 0.0)
    if side_view(data):
        swing = sin(p + half)
        if part == "leg":
            return {}, -24 * swing
        if part == "shin":
            return {}, 4 + 48 * max(0.0, cos(p + half))         # колено гнётся, пока нога идёт вперёд
        if part == "arm":
            return {}, 20 * swing
        if part == "fore":
            return {}, -14 - 14 * max(0.0, -swing)
        return {}, {"body": 3.0, "head": 2 * sin(p * 2), "tail": 12 * sin(p)}.get(part, 0.0)
    lift = max(0.0, sin(p + half))                              # спереди шаг — это поджатая нога, а не «ножницы»
    if part == "leg":
        return {"tall": 1 - .07 * lift}, -s * 1.5 * lift
    if part == "shin":
        return {"tall": 1 - .11 * lift}, 0.0
    if part == "arm":
        return {}, -s * (4 + 4 * sin(p + half + pi))
    if part == "fore":
        return {}, -s * 4
    return {}, {"body": 2.2 * sin(p), "head": -1.6 * sin(p), "tail": 12 * sin(p)}.get(part, 0.0)


def move(data, bone, o, t):
    """Что кость делает сама в общем состоянии: (сжатие, угол)."""
    part, right = bone.rstrip("LR"), bone.endswith("R")
    s, half = (1 if right else -1), (0.0 if right else pi)
    st, flat, four = o.st, side_view(data), kind(data) == "animal"
    if st in ("walk", "push"):
        return walk(data, bone, o.ph)
    if part == "tail":
        return {}, sin(t * (9 if st in ("dance", "ball") else 3.2)) * (16 if st != "sleep" else 4)
    if st == "sleep":
        return {}, 12 + sin(t * 2) * 1.5 if part == "head" else 0.0
    if st == "dance":
        beat = sin(t * 6.5 + half)
        lift = max(0.0, beat)
        if part == "head":
            return {}, sin(t * 6.5 + 1.57) * 8
        if part == "body":
            return {}, sin(t * 6.5) * 6
        if four:
            return {}, {"arm": -14 * beat, "fore": 36 * lift, "leg": 8 * beat, "shin": 10 * lift}[part]
        if part == "arm":
            return {}, (-90 - 40 * beat) if flat else -s * (70 + 40 * sin(t * 6.5 + half))
        if part == "fore":
            return {}, (-50 - 30 * beat) if flat else -s * (35 + 30 * sin(t * 13 + half))
        if flat:
            return {}, -26 * lift if part == "leg" else 40 * lift
        return {"tall": 1 - (.08 if part == "leg" else .12) * lift}, 0.0
    if st == "held":
        if part in ("arm", "fore"):
            return {}, sin(t * 11 + half) * 18 - (0 if flat or four else s * 22)
        if part in ("leg", "shin"):
            return {}, 20 + sin(t * 11 + half) * 14 if part == "shin" else sin(t * 11 + half) * (18 if flat or four else 6)
        return {}, sin(t * 7 + 1) * 7
    if st == "air":
        high = o.par > .2
        if part == "arm":
            return {}, -30 if four else -140 if high and flat else -90 if flat else -s * (135 if high else 80)
        if part == "fore":
            return {}, 40 if four else -30 if flat else -s * 20
        if part == "leg":
            return {}, -30 if flat else -25 if four else -s * 7
        if part == "shin":
            return {}, 55 if flat or four else 0.0
        return {}, -5.0 if part == "head" else 0.0
    if st == "ball" and right and part in ("leg", "shin"):
        kick = abs(cos(t * 1.45 % 1 * 3.1416)) ** 6
        if flat or four:
            return {}, -48 * kick if part == "leg" else 24 * kick
        return {"tall": 1 - .12 * kick}, -9 * kick if part == "leg" else 0.0
    # стоит: дышит, поглядывает и чуть покачивает руками
    if part == "head":
        return {}, sin(t * .9) * 2.2 + (o.gz[0] * 2 if o.look else 0)
    if part == "body":
        return {}, sin(t * .8) * .8
    if part == "arm" and not four:
        return {}, sin(t * 1.8) * 1.5 - (3 if flat else s * 3)
    if part == "fore" and not four:
        return {}, -6 - sin(t * 1.8) * 1.5 if flat else -s * 2
    return {}, 0.0


def pose(data, bone, o, t, own_):
    """Кость в этот миг: занятие и «всегда» от ИИ — только поворотом и в пределах сустава, остальное — походка LOVI."""
    keep = {k: v for k, v in own_.items() if k in ("show", "front")}
    if "turn" in own_:
        squash, turn = {}, own_["turn"]
    else:
        squash, turn = move(data, bone, o, t)
    low, high = limits(data, bone)
    return {**keep, **squash, "turn": max(low, min(high, turn))}, 0.0
