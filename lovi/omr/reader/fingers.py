"""Аппликатура над нотами читается сетью как цифры триолей: отсеиваем (мысль MusicOCR, MIT).

Цифра триоли стоит над серединой группы и одна на группу; аппликатура — точно над своей нотой."""
from .net import measure_space


def middle(d):
    a, b, c, e = d["xyxy"]
    return (a + c) / 2, (b + e) / 2


def extra(dets):
    sp = measure_space(dets) or 10
    notes = [d for d in dets if d["cls"].startswith("note_") and d["conf"] >= .3]
    where = {id(n): middle(n) for n in notes}
    held = []
    for i, d in enumerate(dets):
        if d["cls"] != "tupletNum":
            continue
        x, y = middle(d)
        near = [(abs(where[id(n)][1] - y), k) for k, n in enumerate(notes)
                if abs(where[id(n)][0] - x) <= .6 * sp and abs(where[id(n)][1] - y) <= 7 * sp]
        if near:
            held.append((i, (x, y), notes[min(near)[1]]))
    beams = [d for d in dets if d["cls"] == "beam" and d["conf"] >= .3]
    groups, home = [[] for _ in beams], {}
    for n in notes if held else ():
        x, y = where[id(n)]
        near = [(abs(y - middle(b)[1]), k) for k, b in enumerate(beams)
                if b["xyxy"][0] - .7 * sp <= x <= b["xyxy"][2] + .7 * sp and abs(y - middle(b)[1]) <= 6 * sp]
        if near:
            home[id(n)] = min(near)[1]
            groups[home[id(n)]].append(n)
    out = set()
    for i, _, note in held:
        if id(note) in home:
            group = sorted(groups[home[id(note)]], key=lambda n: where[id(n)][0])
            if len(group) >= 3 and (note is group[0] or note is group[-1]):
                out.add(i)
    for a, (i, at, one) in enumerate(held):
        for j, to, two in held[a + 1:]:
            if one is two:
                continue
            if id(one) in home and home[id(one)] == home.get(id(two)):
                out |= {i, j}
                continue
            if abs(at[1] - to[1]) > 1.5 * sp:
                continue
            (ax, ay), (bx, by) = where[id(one)], where[id(two)]
            left, right = min(ax, bx) + .3 * sp, max(ax, bx) - .3 * sp
            between = any(n is not one and n is not two and left < where[id(n)][0] < right
                          and min(ay, by) - 4 * sp <= where[id(n)][1] <= max(ay, by) + 4 * sp for n in notes)
            if not between:
                out |= {i, j}
    return out


def clean(dets):
    drop = extra(dets)
    return [d for i, d in enumerate(dets) if i not in drop]
