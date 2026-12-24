"""Знаки по правилам нотного письма: что сеть увидела, но поняла не так, поправляем до записи.

Здесь нет подгонки под издание, только то, что верно в любых нотах: высота ноты не спорит с её местом на
листе, «Ped.» нажимает педаль, а звёздочка снимает, пунктир с восьмёркой держится, пока идут точки."""
import math
from statistics import median

from . import front, trace
from .vocab import POS_MAX

STAR = 2.4                  # «Ped.» шире этого (в промежутках линеек), звёздочка уже
LINE = 6.0                  # а это уже скобка педали целиком


def cls(rd, s):
    return rd.tok[s.i]["cls"]["v"] if s.i in rd.tok else s.cls


def real(rd, s):
    return s.i in rd.tok and rd.tok[s.i]["real"]["p"] >= .5


def add(rd, name, box, staff, bar):
    """Знак, который нашли сами."""
    L = rd.layout
    s = front.Sym(i=len(L.syms), cls=name, post={}, p=1.0, n=1, box=tuple(float(v) for v in box), staff=staff, bar=bar)
    L.syms.append(s)
    rd.tok[s.i] = {"real": {"p": 1.0, "det": 1.0, "ev": 0.0}, "cls": {"v": name, "p": 1.0}}
    return s


def bar_at(L, staff, x):
    bars = [L.syms[i].box for i in L.staves[staff].bars]
    return min(range(len(bars)), key=lambda j: max(bars[j][0] - x, x - bars[j][2], 0)) if bars else -1


def mend(rd, image=None):
    trace.hear(rd)              # до поправок запоминаем, что прочитано на самом деле
    insets(rd)
    heights(rd)
    pedals(rd)
    odd_groups(rd)
    if image is not None:
        import numpy as np
        octaves(rd, front.ink_mask(np.asarray(image.convert("L") if hasattr(image, "convert") else image)))
    return rd


# --- вставки ---------------------------------------------------------------------------
def insets(rd):
    """Мелкий станчик над или под строкой: редактор расшифровал украшение или предложил вариант. Это не ноты такта.
    Узнаём по трём и больше мелким головкам рядом, которые стоят далеко за станом, хотя сеть читает их как стоящие на стане."""
    L, found = rd.layout, {}
    for s in L.syms:
        if s.staff < 0 or not real(rd, s) or not cls(rd, s).startswith("note") or "pos" not in rd.tok[s.i]:
            continue
        sp, seen = L.staves[s.staff].sp, rd.tok[s.i]["pos"]["v"]
        place = (L.staves[s.staff].mid - s.cy) / (sp / 2)
        if abs(place) >= 13 and abs(seen) <= 10 and abs(seen - place) >= 8 and s.box[2] - s.box[0] <= 1.12 * sp:
            found.setdefault((s.staff, s.bar, place > 0), []).append(s)
    for group in found.values():
        if len(group) >= 3:
            for s in group:
                rd.tok[s.i]["inset"] = True
                rd.tok[s.i]["real"] = {**rd.tok[s.i]["real"], "p": 0.0}


# --- высота ------------------------------------------------------------------------------
def heights(rd):
    """Ступень ноты сеть называет числом, и на тесных нотах промахивается на три-четыре октавы. Место головки
    на листе такого не допускает: сверяем с ним, а перекос стана берём по соседним уверенным нотам."""
    L = rd.layout
    notes = [s for s in L.syms if s.staff >= 0 and real(rd, s) and cls(rd, s).startswith("note") and "pos" in rd.tok[s.i]]
    place = {s.i: (L.staves[s.staff].mid - s.cy) / (L.staves[s.staff].sp / 2) for s in notes}
    sure = {}
    for s in notes:
        r = rd.tok[s.i]["pos"]
        if r["p"] > .9 and abs(r["v"]) < 14 and abs(r["v"] - place[s.i]) < 3.5:
            sure.setdefault(s.staff, []).append((s.cx, r["v"] - place[s.i]))
    changed = 0
    for s in notes:
        r = rd.tok[s.i]["pos"]
        near = sorted(sure.get(s.staff, ()), key=lambda one: abs(one[0] - s.cx))[:7]
        due = place[s.i] + (median(d for _, d in near) if near else 0.0)
        if abs(r["v"] - due) <= 2.5 or r["p"] >= .97 and abs(r["v"]) < 14 and abs(r["v"] - due) < 4:
            continue
        seen = r.get("det")
        r["v"] = seen if seen is not None and abs(seen - due) <= 1.5 else max(-POS_MAX, min(POS_MAX, round(due)))
        changed += 1
    return changed


# --- педаль ------------------------------------------------------------------------------
def pedals(rd):
    """Знаки педали — к нижнему стану своей системы; звёздочку, прочитанную как «sf», возвращаем педали."""
    L = rd.layout
    marks = []
    for s in L.syms:
        if s.staff < 0 or s.i not in rd.tok:
            continue
        name, sp = cls(rd, s), L.staves[s.staff].sp
        wide, high = (s.box[2] - s.box[0]) / sp, (s.box[3] - s.box[1]) / sp
        if name != "pedal" and s.cls != "pedal" and not (name == "dynam_sf" and s.p < .7 and .9 <= wide <= 2.0 and .9 <= high <= 2.0):
            continue
        # система, под которой стоит знак
        under = [(s.cy - L.staves[sy.staves[-1]].y1, sy.staves[-1]) for sy in L.systems if s.cy > L.staves[sy.staves[-1]].y1 - sp]
        if under and min(under)[0] < 12 * sp:
            marks.append((s, min(under)[1], name, wide))
    words = [m for m in marks if m[2] == "pedal" and STAR <= m[3] < LINE and real(rd, m[0])]
    if not words:
        return
    for s, staff, name, wide in marks:
        row = [abs(w.cy - s.cy) for w, k, _, _ in words if k == staff]
        inline = row and min(row) < 2.5 * L.staves[staff].sp
        if name == "dynam_sf" and not inline or name != "dynam_sf" and not real(rd, s) and not (inline and s.p >= .25):
            continue
        r = rd.tok[s.i]
        r["cls"] = {**r["cls"], "v": "pedal"}
        r["real"] = {**r["real"], "p": max(.5, r["real"]["p"])}
        s.staff, s.bar = staff, bar_at(L, staff, s.cx)


# --- октава ------------------------------------------------------------------------------
def dotted(mask, sp):
    """Пунктиры листа: ряды мелких точек с ровным шагом. [(x0, x1, y, шаг, где был разрыв)]"""
    from scipy import ndimage
    marks, _ = ndimage.label(mask)
    most = max(3.0, .75 * sp)
    dots = []
    for rows, cols in ndimage.find_objects(marks):
        high, wide = rows.stop - rows.start, cols.stop - cols.start
        if high <= most and wide <= 1.6 * most:
            dots.append(((cols.start + cols.stop - 1) / 2, (rows.start + rows.stop - 1) / 2))
    dots.sort()
    used, out = set(), []
    for i, one in enumerate(dots):
        if i in used:
            continue
        chain, step = [i], None
        while True:
            x, y = dots[chain[-1]]
            best = None
            for j in range(chain[-1] + 1, len(dots)):
                dx, dy = dots[j][0] - x, abs(dots[j][1] - y)
                if dx > (1.7 * sp if step is None else 4.6 * step):
                    break
                if j in used or dx < .3 * sp or dy > .35 * sp + .04 * dx:
                    continue
                miss = 0 if step is None else abs(dx / step - round(dx / step)) + .3 * (round(dx / step) - 1)
                if step is not None and abs(dx / step - round(dx / step)) > .3:
                    continue
                cost = miss + dy / sp + (dx / sp if step is None else 0)
                if best is None or cost < best[0]:
                    best = cost, j
            if best is None:
                break
            chain.append(best[1])
            if len(chain) >= 3:
                gaps = sorted(dots[b][0] - dots[a][0] for a, b in zip(chain, chain[1:]))
                step = gaps[(len(gaps) - 1) // 2]
        if len(chain) >= 6 and even([dots[k] for k in chain], step, sp):
            used.update(chain)
            ys = [dots[k][1] for k in chain]
            out.append((dots[chain[0]][0], dots[chain[-1]][0], sum(ys) / len(ys), step))
    return joined(out, sp)


def even(chain, step, sp):
    """Точки одной черты стоят на прямой и через равный шаг; крапинки букв и пыль так не ложатся."""
    import numpy as np
    x, y = np.array(chain, float).T
    if step > 1.4 * sp:
        return False
    off = y - np.polyval(np.polyfit(x, y, 1), x)
    gaps = np.diff(x) / step
    return off.std() < .14 * sp and (np.abs(gaps - 1) < .25).mean() >= .6


def joined(lines, sp):
    """Лига или штиль задевает точки, и пунктир рвётся на куски: куски на одной высоте с тем же шагом — одна черта."""
    out = []
    for x0, x1, y, step in sorted(lines):
        near = [one for one in out if -3 * sp < x0 - one[1] < 14 * sp and x1 > one[1] and abs(y - one[2]) < .5 * sp + .02 * (x0 - one[1])
                and (abs(step - one[3]) < .3 * one[3] or abs(y - one[2]) < .25 * sp)]
        if near:
            one = max(near, key=lambda o: o[1])
            one[1], one[2], one[3], one[4] = x1, y, min(step, one[3]), one[4] + [x0]
        else:
            out.append([x0, x1, y, step, []])
    return out


def eighth(box, x, y, sp):
    """Стоит ли фигура размером с цифру прямо перед началом пунктира."""
    return -.6 * sp <= x - box[2] <= 2.2 * sp and box[1] - .8 * sp <= y <= box[3] + .8 * sp


def over_music(rd, notes, x0, x1, y):
    """Длинный пунктир над верхним станом системы, а под ним все ноты: это октава, даже если цифру не разобрать.
    Больше там пунктиру быть нечем: «cresc. . . .» пишут между станами."""
    L = rd.layout
    tops = [(L.staves[sy.staves[0]].y0 - y, sy.staves[0]) for sy in L.systems if L.staves[sy.staves[0]].y0 > y]
    if not tops or x1 - x0 < 12 * L.sp:
        return False
    gap, staff = min(tops)
    if not 1.5 * L.sp < gap < 9 * L.sp or any(st.y0 < y < st.y1 for st in L.staves):
        return False
    held = [s for s in notes if s.staff == staff and x0 <= s.cx <= x1]
    return len(held) >= 4 and all(s.cy > y for s in held)


def octaves(rd, mask):
    """«8» и пунктир за ней: октава держится до последней точки. Сеть видит восьмёрку редко, а длину почти никогда."""
    from scipy import ndimage
    L = rd.layout
    sp = L.sp
    marks, _ = ndimage.label(mask)
    figures = [(c.start, r.start, c.stop, r.stop) for r, c in ndimage.find_objects(marks)
               if 1.1 * sp <= r.stop - r.start <= 3.2 * sp and .6 * sp <= c.stop - c.start <= 2.6 * sp]
    notes = [s for s in L.syms if s.staff >= 0 and real(rd, s) and cls(rd, s).startswith("note")]
    seen = [s for s in L.syms if s.staff >= 0 and real(rd, s) and cls(rd, s).startswith("octave")]
    lines = []
    parts = []                          # новая восьмёрка после разрыва — новая октава
    for x0, x1, y, step, gaps in dotted(mask, sp):
        starts = [x0] + [x for x in gaps if [b for b in figures if eighth(b, x, y, sp)]]
        parts += [(a, max(g for g in (b - 2 * sp, a)) if b != x1 else x1, y, step) for a, b in zip(starts, starts[1:] + [x1])]
    for x0, x1, y, step in parts:
        if x1 - x0 < 3 * sp or any(st.y0 - .6 * sp < y < st.y1 + .6 * sp and st.x0 - sp < x1 and x0 < st.x1 + sp for st in L.staves):
            continue                    # пунктир на самом стане — это стёртая линейка
        eight = [b for b in figures if eighth(b, x0, y, sp)]
        close = [s for s in seen if s.box[0] - sp < x1 and s.box[2] > x0 - sp and abs(s.cy - y) < 2.5 * sp]
        if eight or close or over_music(rd, notes, x0, x1, y):
            lines.append((min([b[0] for b in eight] + [s.box[0] for s in close] + [x0]), x1 + .5 * step, y, close))
    for x0, x1, y, close in lines:
        under, over = [], []
        for s in notes:
            if x0 - .5 * sp <= s.cx <= x1 + .8 * sp and abs(s.cy - y) < 16 * sp:
                (under if s.cy > y else over).append((abs(s.cy - y), s.staff))
        if not under and not over:
            continue
        above = under and (not over or min(under)[0] < 1.5 * min(over)[0])
        staff = min(under if above else over)[1]
        for s in close:
            rd.tok[s.i]["real"]["p"] = 0.0
        add(rd, "octave_8a" if above else "octave_8b", (x0, y - .7 * sp, x1, y + .7 * sp), staff, bar_at(L, staff, x0))
    # трель с волнистой чертой издали похожа на октаву: точек у неё нет, а сеть сомневалась и в трели
    for s in seen:
        if not real(rd, s):
            continue
        same = [o for o in L.syms if o.cls == "trill" and o.staff == s.staff and o.box[0] - sp < s.box[2] and o.box[2] > s.box[0] - sp
                and abs(o.cy - s.cy) < 2 * sp]
        if s.p < .6:                        # ни точек, ни уверенности: это не октава
            rd.tok[s.i]["real"]["p"] = 0.0
        if same and s.p < .6:
            one = max(same, key=lambda o: o.p)
            rd.tok[one.i]["real"] = {**rd.tok[one.i]["real"], "p": 1.0}
            rd.tok[one.i]["cls"] = {**rd.tok[one.i]["cls"], "v": "trill"}


# --- квинтоли и септоли ------------------------------------------------------------------
ODD = {5: "5/4", 7: "7/4"}


def odd_groups(rd):
    """Цифра над серединой ребра, а под ребром пять или семь равных нот: это квинтоль или септоль. Сеть верит в них
    слабо, потому что встречала редко, а такт без них длиннее, чем есть."""
    from .vocab import TUPLETS
    L = rd.layout
    digits = [s for s in L.syms if s.staff >= 0 and s.cls.startswith("tuplet") and s.cls != "tupletBracket" and s.p >= .1
              and s.box[2] - s.box[0] < 2.5 * L.staves[s.staff].sp]
    beams = [s for s in L.syms if s.staff >= 0 and s.cls == "beam" and real(rd, s)]
    notes = [s for s in L.syms if s.staff >= 0 and real(rd, s) and cls(rd, s).startswith("note") and "tup_p" in rd.tok[s.i]]
    for b in beams if digits else ():
        sp = L.staves[b.staff].sp
        group = sorted((n for n in notes if n.staff == b.staff and b.box[0] - .9 * sp <= n.cx <= b.box[2] + .9 * sp
                        and abs(n.cy - b.cy) <= 9 * sp and n.box[0] > b.box[0] - 1.6 * sp and n.box[2] < b.box[2] + 1.6 * sp), key=lambda n: n.cx)
        places = []
        for n in group:
            if not places or n.cx - places[-1] > .8 * sp:
                places.append(n.cx)
        tup = ODD.get(len(places))
        if not tup or len({cls(rd, n) for n in group}) != 1:
            continue
        middle = (places[0] + places[-1]) / 2
        if not any(abs(d.cx - middle) < 1.4 * sp and min(abs(d.cy - n.cy) for n in (*group, b)) < 5 * sp for d in digits):
            continue
        for n in group:
            r = rd.tok[n.i]
            odds = [v * .1 for v in r["tup_p"]]
            odds[TUPLETS.index(tup)] += .9
            r["tup_p"], r["tup"] = odds, {**r["tup"], "v": tup}
