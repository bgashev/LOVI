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
    naturals(rd)
    cancelled(rd)
    if image is not None:
        import numpy as np
        grey = np.asarray(image.convert("L") if hasattr(image, "convert") else image)
        smudges(rd, grey)
        octaves(rd, front.ink_mask(grey), faint(grey, rd.layout.sp), grey)
        brackets(rd, grey)
    return rd


def smudges(rd, grey):
    """Пятно или тень у ноты сеть принимает за диез. У настоящего знака тонкие чёрные палочки, а пятно серое и размытое:
    сверяем чёрноту с уверенными знаками этого же листа."""
    import numpy as np
    L, sure, shaky = rd.layout, [], []

    def black(s):
        x0, y0, x1, y1 = (int(round(v)) for v in s.box)
        part = grey[max(0, y0):y1, max(0, x0):x1]
        return float(np.percentile(part, 8)) if part.size else 0.0
    for s in L.syms:
        if real(rd, s) and cls(rd, s).startswith("accid"):
            (shaky if rd.tok[s.i]["real"]["p"] < .97 else sure).append(s)
    if len(sure) < 3 or not shaky:
        return
    ink, paper = float(np.median([black(s) for s in sure])), float(np.percentile(grey, 80))
    for s in shaky:
        if black(s) > ink + .28 * (paper - ink):
            rd.tok[s.i]["real"] = {**rd.tok[s.i]["real"], "p": .02}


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


def ruled(mask, grey, sp, staves):
    """«8va» со сплошной чертой, а на снимке и частый пунктир сливается в сплошную: [(начало надписи, конец черты, высота)].
    Черта тонкая, вне стана, и слева на той же высоте стоит надпись, в которой есть восьмёрка."""
    import numpy as np
    from scipy import ndimage
    flat = ndimage.binary_closing(mask, np.ones((1, max(3, int(.6 * sp)) | 1), bool))
    flat = ndimage.binary_opening(flat, np.ones((1, int(2 * sp)), bool))
    marks, _ = ndimage.label(flat, np.ones((3, 3), int))
    runs = []
    for n, (rows_, cols) in enumerate(ndimage.find_objects(marks), 1):
        wide = cols.stop - cols.start
        if wide < 2.5 * sp:
            continue
        own = marks[rows_, cols] == n
        # надпись прилипла к началу черты: отрезаем столбцы, где краска есть и вдали от неё
        y = rows_.start + float(np.nonzero(own[:, -max(3, int(sp)):].any(axis=1))[0].mean()) if wide < 12 * sp else \
            rows_.start + float(np.nonzero(own[:, int(8 * sp):int(10 * sp)].any(axis=1))[0].mean())
        head = mask[max(0, int(y - 1.3 * sp)):int(y + 1.3 * sp) + 1, cols.start:cols.start + int(8 * sp)].copy()
        head[max(0, int(1.3 * sp - .38 * sp)):int(1.3 * sp + .38 * sp) + 2] = False
        tall = np.nonzero(head.any(axis=0))[0]
        cut = int(tall[-1]) + 1 if len(tall) else 0
        own, wide = own[:, cut:], wide - cut
        cols = slice(cols.start + cut, cols.stop)
        if not own.any():
            continue
        high = np.ptp(np.nonzero(own.any(axis=1))[0]) + 1
        if wide < 2.5 * sp or high > .5 * sp + .035 * wide or own.sum() / wide > .42 * sp:
            continue
        at = [float(np.nonzero(own[:, part].any(axis=1))[0].mean()) + rows_.start
              for part in (slice(0, int(sp)), slice(wide // 2 - int(sp) // 2, wide // 2 + int(sp) // 2 + 1), slice(-int(sp), None))
              if own[:, part].any()]
        if len(at) < 3 or abs(at[1] - (at[0] + at[2]) / 2) > .1 * sp + .002 * wide:       # выгнута: это лига, а не черта
            continue
        left, right = at[0], at[2]
        if any(st.y0 - .4 * sp < y < st.y1 + .4 * sp and st.x0 < cols.stop and cols.start < st.x1 for st in staves for y in (left, right)):
            continue
        runs.append([cols.start, cols.stop, left, right])
    lines = []
    for x0, x1, a, b in sorted(runs):
        last = next((one for one in lines if 0 <= x0 - one[1] < 3 * sp and abs(a - one[3]) < .35 * sp), None)
        if last:
            last[1], last[3] = x1, b
        else:
            lines.append([x0, x1, a, b])
    out = []
    for x0, x1, a, b in lines:
        box = max(0, int(a - 1.7 * sp)), int(a + 1.7 * sp), max(0, int(x0 - 6 * sp)), int(x0 - .1 * sp)
        if x1 - x0 < 3 * sp or box[3] - box[2] < 2 * sp:
            continue
        glyph = ndimage.zoom(grey[box[0]:box[1], box[2]:box[3]].astype(float), 3, order=1)
        near = np.nonzero(ndimage.zoom(mask[box[0]:box[1], box[2]:box[3]].astype(float), (1, 3), order=0).any(axis=0))[0]
        if not len(near) or glyph.shape[1] - near[-1] > 3 * 2.2 * sp:
            continue
        spot = eight_at(glyph, 3 * sp)
        if spot is not None:
            out.append((box[2] + spot / 3, float(x1), (a + b) / 2))
    return out


def eight_at(glyph, sp):
    """Где в надписи восьмёрка: одна фигура с двумя дырками, одна над другой. None — её нет."""
    import numpy as np
    from scipy import ndimage
    paper_, dark = np.percentile(glyph, 80), np.percentile(glyph, 1)
    for share in (.35, .5, .62):
        ink = glyph < paper_ - share * (paper_ - dark)
        marks, _ = ndimage.label(ink, np.ones((3, 3), int))
        for n, (rows_, cols) in enumerate(ndimage.find_objects(marks), 1):
            high, wide = rows_.stop - rows_.start, cols.stop - cols.start
            if not (1.0 * sp < high < 2.6 * sp and .45 * sp < wide < 1.9 * sp):
                continue
            own = np.pad(marks[rows_, cols] == n, 1)
            holes, many = ndimage.label(~own)
            sizes = [(int((holes == k).sum()), *ndimage.center_of_mass(holes == k)) for k in range(1, many + 1) if k != holes[0, 0]]
            sizes = [one for one in sizes if one[0] > .012 * high * wide]
            if len(sizes) == 2 and abs(sizes[0][1] - sizes[1][1]) > .28 * high and abs(sizes[0][2] - sizes[1][2]) < .5 * wide:
                return cols.start
    return None


def eighth(box, x, y, sp):
    """Стоит ли фигура размером с цифру прямо перед началом пунктира."""
    return -.8 * sp <= x - box[2] <= 2.2 * sp and box[1] - .8 * sp <= y <= box[3] + .8 * sp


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


def faint(grey, sp):
    """Две маски для мелкого или бледного листа: тонкие точки (темнее того, что над ними и под ними) и вся краска, даже светлая."""
    import numpy as np
    from scipy import ndimage
    paper_, dark = float(np.median(grey)), float(np.percentile(grey, 1))
    ink = max(1.0, paper_ - dark)
    tall = (max(3, int(.7 * sp)) | 1, 1)
    return ndimage.grey_closing(grey, size=tall).astype(int) - grey > .15 * ink, grey < paper_ - .2 * ink


def rows(mask, pale, grey, sp):
    """Пунктиры с обеих масок, без повторов: [(пунктир, уверены ли, что это черта, а не строка букв)]."""
    out = []
    for m in ([mask] if pale is None else [pale[0], mask]):
        for d in dotted(m, sp):
            sure = grey is None or steady(grey, d, sp)
            if m is not mask and not sure:
                continue
            if not any(abs(d[2] - o[2]) < .7 * sp and d[0] < o[1] and d[1] > o[0] for o, _ in out):
                out.append((d, sure))
    return out


def steady(grey, line, sp):
    """Ровный ли у пунктира шаг по всей длине. У строки мелких букв точки тоже находятся, но ритма у них нет."""
    import numpy as np
    from scipy import ndimage
    x0, x1, y = int(line[0]), int(line[1]), int(line[2])
    if x1 - x0 < 8 * sp:
        return False
    # над чертой и под ней пусто; у строки букв с одной стороны сами буквы
    dark = grey < np.median(grey) - .25 * (np.median(grey) - np.percentile(grey, 1))
    for a, b in ((-.95, -.45), (.45, .95)):
        side = dark[max(0, int(line[2] + a * sp)):max(1, int(line[2] + b * sp)) + 1, x0:x1]
        inked = side.any(axis=0)
        if inked.mean() > .35 and np.count_nonzero(np.diff(inked.astype(np.int8))) > .25 * (x1 - x0) / sp:
            return False                    # буквы то есть, то нет; сплошная черта рядом (вилка) мешать не должна
    band, best = grey[max(0, y - 3):y + 5, x0:x1].astype(float), 0.0
    for r in range(1, len(band) - 1):
        wave = band[r - 1:r + 2].min(0)
        wave = np.clip(wave - ndimage.uniform_filter1d(wave, int(3 * sp)), -60, 20)
        power = np.abs(np.fft.rfft(wave * np.hanning(len(wave)), 2 * len(wave))) ** 2
        rate = np.arange(len(power)) / (2 * len(wave))
        right = (rate > 1 / (1.4 * sp)) & (rate < 1 / (.25 * sp))
        top = int(np.argmax(np.where(right, power, 0)))
        best = max(best, power[max(0, top - 4):top + 5].sum() / max(power[right].sum(), 1e-6))
    return best >= (.5 if x1 - x0 > 60 * sp else .75)


def octaves(rd, mask, pale=None, grey=None):
    """«8» и пунктир за ней: октава держится до последней точки. Сеть видит восьмёрку редко, а длину почти никогда."""
    from scipy import ndimage
    L = rd.layout
    sp = L.sp
    figures, light = [[(c.start, r.start, c.stop, r.stop) for r, c in ndimage.find_objects(ndimage.label(m)[0])
               if 1.1 * sp <= r.stop - r.start <= 3.2 * sp and .6 * sp <= c.stop - c.start <= 2.6 * sp]
                      for m in (mask, mask if pale is None else pale[1])]
    notes = [s for s in L.syms if s.staff >= 0 and real(rd, s) and cls(rd, s).startswith("note")]
    seen = [s for s in L.syms if s.staff >= 0 and real(rd, s) and cls(rd, s).startswith("octave")]
    lines = []
    parts = []                          # новая восьмёрка после разрыва — новая октава
    for (x0, x1, y, step, gaps), sure in rows(mask, pale, grey, sp):
        starts = [x0] + [x for x in gaps if [b for b in figures if eighth(b, x, y, sp)]]
        parts += [(a, max(g for g in (b - 2 * sp, a)) if b != x1 else x1, y, step, sure) for a, b in zip(starts, starts[1:] + [x1])]
    for x0, x1, y, step, sure in parts:
        eight = [b for b in (figures + light if sure else figures) if eighth(b, x0, y, sp)]
        if sure and not eight:                   # к началу черты прилипли соседние цифры: восьмёрка висит на черте чуть дальше
            late = [b for b in figures + light if x0 < b[0] < x0 + 6 * sp and abs(b[1] - y) < .45 * sp and b[3] - b[1] > 1.4 * sp]
            if late and x1 - x0 > 16 * sp:
                eight = [max(late)]
                x0 = eight[0][0]
        tight = .1 if sure and eight and x1 - x0 > 10 * sp and step < .9 * sp else .6            # с восьмёркой впереди пунктир бывает и впритык к чужому стану
        if x1 - x0 < 3 * sp or any(st.y0 - tight * sp < y < st.y1 + tight * sp and st.x0 - sp < x1 and x0 < st.x1 + sp for st in L.staves):
            continue                    # пунктир на самом стане — это стёртая линейка
        close = [s for s in seen if s.box[0] - sp < x1 and s.box[2] > x0 - sp and abs(s.cy - y) < 2.5 * sp]
        if not (sure or close or eight and x1 - x0 < 8 * sp):
            continue                    # шага нет и сеть октавы не видела: это строка букв
        if eight or close or over_music(rd, notes, x0, x1, y):
            if close or x1 - x0 > 10 * sp or step < .9 * sp:         # короткий ряд редких точек — это стаккато
                lines.append((min([b[0] for b in eight] + [s.box[0] for s in close] + [x0]), x1 + .5 * step, y, close))
    if grey is not None:
        lines += [(x0, x1, y, [s for s in seen if s.box[0] - sp < x1 and s.box[2] > x0 - sp and abs(s.cy - y) < 2.5 * sp])
                  for x0, x1, y in ruled(mask, grey, sp, L.staves)]
    lines.sort(key=lambda one: one[0] - one[1])
    taken = []
    for x0, x1, y, close in lines:
        under, over = [], []
        for s in notes:
            if x0 - .5 * sp <= s.cx <= x1 + .8 * sp and abs(s.cy - y) < 16 * sp:
                (under if s.cy > y else over).append((abs(s.cy - y), s.staff))
        if not under and not over:
            continue
        above = under and (not over or min(under)[0] < 1.5 * min(over)[0])
        staff = min(under if above else over)[1]
        if not above and not close and x1 - x0 < 10 * sp or any(k == staff and x0 < b and x1 > a for k, a, b in taken):
            continue                    # две октавы разом на одном стане не ставят
        taken.append((staff, x0, x1))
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


# --- отмена знаков при ключе --------------------------------------------------------------
def cancelled(rd):
    """Знаки при ключе печатают в каждой строке. Строка началась голым ключом, а знаки «ещё действуют» — значит, их
    отменили раньше: после двойной черты или там, где стоят бекары без нот."""
    L = rd.layout

    def head(k):
        one = rd.tok.get(L.staves[k].bars[0]) if L.staves[k].bars else None
        return one if one is not None and "key" in one and one["clef"]["v"] is not None else None
    held, printed = {}, []
    for n, sy in enumerate(L.systems):
        heads = [head(k) for k in sy.staves]
        keys = [h["key"]["v"] for h in heads if h is not None]
        bare = len(keys) == len(sy.staves) and all(k is None for k in keys) and all(h["key"].get("p", 0) > .9 for h in heads)
        if any(k is not None for k in keys):
            printed.append(n)
        if n and bare and any(held.get(i) for i in range(len(sy.staves))) and len(L.systems[n - 1].staves) == len(sy.staves):
            spot = change(rd, L.systems[n - 1])
            if spot is None and len(printed) > 1:       # в этом издании ключ печатают в каждой строке, а тут его нет
                spot = n, 0
            if spot is not None:
                where = sy if spot[0] == n else L.systems[n - 1]
                for i, k in enumerate(where.staves):
                    if spot[1] < len(L.staves[k].bars) and held.get(i):
                        one = rd.tok.get(L.staves[k].bars[spot[1]])
                        if one is not None and "key" in one:
                            one["key"] = {**one["key"], "v": 0}
                held = {}
        for i, k in enumerate(sy.staves):
            for b in L.staves[k].bars:
                one = rd.tok.get(b)
                if one is not None and "key" in one and one["key"]["v"] is not None:
                    held[i] = one["key"]["v"]


def naturals(rd):
    """Бекары при ключе посреди строки сеть читает как те же диезы: «снова четыре диеза». Тот же ключ второй раз
    подряд не печатают, значит, это отмена. Заодно голова строки: один стан не спорит с остальными."""
    L, held = rd.layout, {}
    for sy in L.systems:
        heads = [rd.tok.get(L.staves[k].bars[0], {}) if L.staves[k].bars else {} for k in sy.staves]
        keys = [h["key"]["v"] for h in heads if "key" in h]
        if len(keys) >= 3 and sum(k is None for k in keys) >= len(keys) - 1:
            for h in heads:
                if "key" in h and h["key"]["v"] is not None and h["key"].get("p", 1) < .8:
                    h["key"] = {**h["key"], "v": None}
        count = max((len(L.staves[k].bars) for k in sy.staves), default=0)
        for j in range(count):
            now = [(i, rd.tok.get(L.staves[k].bars[j], {})) for i, k in enumerate(sy.staves) if j < len(L.staves[k].bars)]
            now = [(i, r) for i, r in now if "key" in r]
            again = [i for i, r in now if r["key"]["v"] and r["key"]["v"] == held.get(i)]
            if j and len(again) >= max(1, .6 * len(now)):
                for i, r in now:
                    r["key"] = {**r["key"], "v": 0}
            for i, r in now:
                if r["key"]["v"] is not None:
                    held[i] = r["key"]["v"]


def change(rd, sy):
    """Где в строке отменили знаки: (номер строки, такт). Бекар, за которым нет ноты, или двойная черта."""
    L, found = rd.layout, []
    for k in sy.staves:
        st, sp = L.staves[k], L.staves[k].sp
        bars = [L.syms[b].box for b in st.bars]
        mine = [s for s in L.syms if s.staff == k and s.i in rd.tok]
        notes = [s.cx for s in mine if real(rd, s) and cls(rd, s).startswith("note")]
        alone = [s.cx for s in mine if s.cls == "accid_natural" and not any(0 < x - s.cx < 3 * sp for x in notes)]
        heavy = [s.cx for s in mine if real(rd, s) and cls(rd, s).startswith("barLine") and cls(rd, s) != "barLine_single"]
        for weight, spots in ((2, alone), (1, heavy)):
            for x in spots:
                after = next((j for j, b in enumerate(bars) if b[0] > x - 2 * sp and any(b[0] < n < b[2] for n in notes + [
                    s.cx for s in mine if real(rd, s) and cls(rd, s).startswith(("rest", "mRest"))])), None)
                if after:
                    found += [after] * weight
    return (-1, max(sorted(set(found), reverse=True), key=found.count)) if found else None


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


# --- педаль скобкой ----------------------------------------------------------------------
def brackets(rd, grey):
    """Педаль чертой └──────┘ под нижним станом: ровная тонкая линия, на концах крючки вверх. Сеть её почти не видит.
    Без крючка с одной стороны педаль тянется из прошлой строки или в следующую."""
    import numpy as np
    from scipy import ndimage
    L, sp = rd.layout, rd.layout.sp
    paper_, black = float(np.median(grey)), float(np.percentile(grey, 1))
    ink = max(1.0, paper_ - black)
    level = grey.astype(np.uint8)
    # тонкое по вертикали: темнее того, что чуть выше и чуть ниже
    tall = max(3, int(.8 * sp)) | 1
    thin = ndimage.grey_closing(level, size=(tall, 1)).astype(int) - level > .16 * ink
    # тонкое по горизонтали: крючки
    post = ndimage.grey_closing(level, size=(1, tall)).astype(int) - level > .16 * ink
    thin_ink = grey < paper_ - .3 * ink
    found = []
    for sy in L.systems:
        low = sy.staves[-1]
        st = L.staves[low]
        below = [L.staves[o.staves[0]].y0 for o in L.systems if L.staves[o.staves[0]].y0 > st.y1 + 2 * sp
                 and L.staves[o.staves[0]].x0 < st.x1 and L.staves[o.staves[0]].x1 > st.x0]
        top = int(st.y1 + .9 * sp)
        end = int(min((st.y1 + min(below)) / 2 + 2 * sp if below else grey.shape[0], st.y1 + 15 * sp, grey.shape[0]))
        left, right = max(0, int(st.x0 - 3 * sp)), min(grey.shape[1], int(st.x1 + 2 * sp))
        if end - top < sp or right - left < 6 * sp:
            continue
        lines = flat(thin[top:end, left:right], sp, post[top:end, left:right])
        for x0, x1, y0, y1 in lines:
            x0, x1, y0, y1 = x0 + left, x1 + left, y0 + top, y1 + top
            y = (y0 + y1) / 2
            a, b = hook(post, x0, y0, sp), hook(post, x1, y1, sp)
            if not (a and b) and (not (a or b) or x1 - x0 < 2.5 * sp):
                continue
            row = thin_ink[max(0, int(y - .95 * sp)):int(y + .95 * sp) + 1, int(x0 + .3 * sp):max(int(x0 + .3 * sp) + 1, int(x1 - .3 * sp))]
            mid = min(int(.95 * sp), int(y))
            r = max(3, int(.42 * sp))
            most = .5 if x1 - x0 > 2.5 * sp else .3
            if row.size and (row[:mid - r].any(axis=0).mean() > most or row[mid + r:].any(axis=0).mean() > most):
                continue                    # вокруг чернила: это строка букв, а не черта
            found.append((low, x0, x1, y))
    groups = [s for s in L.syms if s.staff >= 0 and (s.cls.startswith("tuplet"))]
    made = 0
    for low, x0, x1, y in found:
        if any(s.box[0] < x1 and s.box[2] > x0 and abs(s.cy - y) < 1.6 * sp and s.p >= .3 for s in groups):
            continue                        # такая же скобка с цифрой посередине — группа
        for s in L.syms:
            if s.i in rd.tok and s.cls == "pedal" and s.box[0] < x1 and s.box[2] > x0 and abs(s.cy - y) < 1.5 * sp \
                    and s.box[2] - s.box[0] >= LINE * sp:
                rd.tok[s.i]["real"]["p"] = 0.0
        add(rd, "pedal_line", (x0, y - .5 * sp, x1, y + .5 * sp), low, bar_at(L, low, x0))
        made += 1
    return made


def flat(thin, sp, post):
    """Ровные горизонтальные линии: [(x0, x1, высота слева, справа)]. Штиль или лига, перечеркнувшие линию, её не рвут."""
    import numpy as np
    from scipy import ndimage
    fat = ndimage.binary_dilation(thin, np.ones((3, 1)))
    long_ = ndimage.binary_opening(ndimage.binary_closing(fat, np.ones((1, max(3, int(.2 * sp)) | 1))),
                                   np.ones((1, max(4, int(.7 * sp)))))
    marks, _ = ndimage.label(long_, np.ones((3, 3)))
    parts = []
    for k, (rows, cols) in enumerate(ndimage.find_objects(marks), 1):
        ys, xs = np.nonzero(marks[rows, cols] == k)
        wide = cols.stop - cols.start
        mid = np.array([ys[xs == x].mean() for x in range(0, wide, max(1, wide // 24)) if (xs == x).any()])
        at = np.array([x for x in range(0, wide, max(1, wide // 24)) if (xs == x).any()], float)
        if len(mid) < 3:
            continue
        slope, base = np.polyfit(at, mid, 1)
        if abs(slope) > .03 or np.abs(mid - slope * at - base).max() > .28 * sp:
            continue                        # вилка наклонная, лига гнётся
        parts.append([cols.start, cols.stop, rows.start + base, rows.start + base + slope * wide])
    parts.sort()
    out = []
    for x0, x1, y0, y1 in parts:
        near = [o for o in out if abs(o[3] - y0) < .3 * sp and -sp < x0 - o[1] < .9 * sp
                and not hook(post, o[1], o[3], sp) and not hook(post, x0, y0, sp)]     # два крючка рядом — две педали
        if near and x1 > near[-1][1]:
            near[-1][1], near[-1][3] = x1, y1
        elif not near:
            out.append([x0, x1, y0, y1])
    return out


def hook(post, x, y, sp):
    """Стоит ли на конце линии короткий крючок вверх (вниз — это скобка вольты или группы)."""
    r = max(1, int(.35 * sp))
    x, y = int(round(x)), int(round(y))
    box = post[max(0, int(y - 1.7 * sp)):y + 1, max(0, x - r):x + r + 1]
    if not box.size:
        return False
    up = box.any(axis=1)[::-1]              # от линии вверх
    run = 0
    for v in up[max(1, int(.12 * sp)):]:
        if not v:
            break
        run += 1
    down = post[y + max(2, int(.25 * sp)):int(y + 1.0 * sp), max(0, x - r):x + r + 1]
    return .3 * sp <= run <= 1.55 * sp and not (down.size and down.any(axis=1).mean() > .7)
