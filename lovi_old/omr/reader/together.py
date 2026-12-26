"""Такт всеми станами сразу: что стоит на листе друг над другом, то и звучит вместе.

Голоса сеть читает по одному. Когда ребро переходит со стана на стан или пауза спрятана, голос сам по себе в такт не
складывается, и ноты съезжают. Но место на бумаге видно: идём по такту слева направо, столбец за столбцом, и ищем
время каждого столбца так, чтобы голоса шли встык, а сеть была согласна. Длительности и высоты не трогаем."""
import math
from fractions import Fraction

from . import square

NEAR = .85                  # промежутков между линейками: ноты ближе этого стоят в одном столбце
GRID = 48
LOST, SILENT, EARLY, SPLIT, ALONE, PAST, SHORT, APART = -1.2, -1.0, -7.0, -1.6, -3.4, -9.0, -.8, -4.0
FLOOR, TRUST = math.log(.004), .55
WIDTH = 40                  # сколько вариантов держим
GAIN = 1.5                  # на столько общий счёт должен быть лучше прежнего
MOST = 150                  # столбцов в такте


class Voice:
    def __init__(self, key, st, number, events, starts, sp):
        self.key, self.st, self.number, self.events, self.sp = key, st, number, events, sp
        self.roots = [(e, s) for e, s in zip(events, starts) if e.kind in ("note", "rest") and not e.chord and e.grace == "none"]


def belief(e):
    """время (в 1/48 четверти) → логарифм веры сети; None — распределения нет."""
    import numpy as np
    if not e.dist or e.dist.get("beat") is None:
        return None
    beat, frac = (np.log(np.clip(np.asarray(e.dist[k], float), 1e-6, 1)) for k in ("beat", "frac"))
    table = (beat[:, None] + frac[None, :]).reshape(-1)
    return np.maximum(table - table.max(), FLOOR)


def columns(voices):
    """Столбцы такта: [[(голос, событие, прежнее начало)]] слева направо."""
    seen = sorted(((e.x, v, e, s) for v in voices for e, s in v.roots), key=lambda one: one[0])
    out = []
    for x, v, e, s in seen:
        last = out[-1] if out else None
        if last and x - last[0][0] <= NEAR * v.sp and all(o[1] is not v for o in last):
            last.append((x, v, e, s))
        else:
            out.append([(x, v, e, s)])
    return [[one[1:] for one in group] for group in out]


def long(e):
    return round(e.dur * GRID)


def step(v, e, t, ends, bar, faith, held):
    """Цена поставить ноту голоса на время t. held — длительности того, что в голосе звучало последним."""
    table = faith[id(e)]
    score = 0.0 if table is None else TRUST * (float(table[t]) if t < len(table) else FLOOR)
    end = ends.get(v.key)
    if end is None:
        score += SILENT if t > 1 else 0
    elif end > t + 1:                           # долгая нота под короткими — это ещё один голос, а не ошибка
        score += SPLIT if held.get(v.key, 0) > long(e) and ends.get((*v.key, "низ"), 0) <= t + 1 else EARLY
    elif end < t - 1:
        score += LOST
    return score + (PAST if t >= bar else 0)


def after(ends, held, v, e, t):
    end = ends.get(v.key)
    if end is not None and end > t + 1:
        ends[(*v.key, "низ")] = end
    ends[v.key], held[v.key] = t + long(e), long(e)


def close(ends, bar):
    return sum(PAST if end > bar + 1 else SHORT if end < bar - 1 else 0 for key, end in ends.items() if key[-1] != "низ")


def worth(rows, times, bar, faith):
    """Общий счёт расстановки: times[id(событие)] → 1/48 четверти."""
    total, last, ends, held = 0.0, -1, {}, {}
    for group in rows:
        here = [times[id(e)] for _, e, _ in group]
        t = max(set(here), key=here.count)
        total += APART * sum(abs(h - t) > 1 for h in here)
        if t <= last:
            total += EARLY
        if t and not any(abs(end - t) <= 1 for end in ends.values()):
            total += ALONE
        for v, e, _ in group:
            total += step(v, e, times[id(e)], ends, bar, faith, held)
        last = max(last, t)
        for v, e, _ in group:
            after(ends, held, v, e, times[id(e)])
    return total + close(ends, bar)


def sound(voices, bar):
    """Каждый стан и так складывается: голоса идут встык, а вступают и умолкают только там, где на том же стане есть нота
    другого голоса. Тогда сдвиг нот по бумаге — это обычная разводка соседних секунд и двух голосов, а не ошибка."""
    staves = {}
    for v in voices:
        spans = [(round(s * GRID), round(s * GRID) + long(e)) for e, s in v.roots]
        staves.setdefault(v.key[:2], []).append(spans)
    for lines in staves.values():
        if not any(spans[0][0] <= 1 and abs(spans[-1][1] - bar) <= 1 and all(abs(a[1] - b[0]) <= 1 for a, b in zip(spans, spans[1:])) for spans in lines):
            return False
        for n, spans in enumerate(lines):
            marks = {0, bar} | {t for k, other in enumerate(lines) if k != n for one in other for t in one}
            holes = [(0, spans[0][0]), *((a[1], b[0]) for a, b in zip(spans, spans[1:])), (spans[-1][1], bar)]
            for a, b in holes:
                if b < a - 1 or b > a + 1 and not (any(abs(a - t) <= 1 for t in marks) and any(abs(b - t) <= 1 for t in marks)):
                    return False
    return True


def solve(rows, bar, faith):
    """Лучшая расстановка столбцов: (счёт, {id: время}) или None."""
    import numpy as np
    beam = [(0.0, -1, {}, {}, ())]
    for group in rows:
        tables = [faith[id(e)] for _, e, _ in group if faith[id(e)] is not None]
        hints = set()
        if tables:
            joint = np.sum([t[:bar] for t in tables], axis=0)
            hints = {int(k) for k in np.argsort(-joint)[:4]}
        grown = []
        for score, last, ends, held, path in beam:
            for t in {*ends.values(), *hints} if last >= 0 else {0, *hints}:
                if t <= last or t >= bar:
                    continue
                more = score + sum(step(v, e, t, ends, bar, faith, held) for v, e, _ in group)
                if t and not any(abs(end - t) <= 1 for end in ends.values()):
                    more += ALONE
                grown.append((more, t, ends, held, group, (*path, t)))
        if not grown:
            return None
        grown.sort(key=lambda one: -one[0])
        beam, known = [], set()
        for score, t, ends, held, _, path in grown:             # одинаковые продолжения не держим
            ends, held = dict(ends), dict(held)
            for v, e, _ in group:
                after(ends, held, v, e, t)
            mark = (t, tuple(sorted((str(k), n) for k, n in ends.items() if n > t)))
            if mark not in known:
                known.add(mark)
                beam.append((score, t, ends, held, path))
                if len(beam) >= WIDTH:
                    break
    best = max(((score + close(ends, bar), path) for score, _, ends, _, path in beam), key=lambda one: one[0])
    return best[0], {id(e): t for group, t in zip(rows, best[1]) for _, e, _ in group}


def groups(events):
    """Голос по кускам: [(главная нота или None, [форшлаги, она сама, ноты аккорда])]."""
    out, waiting = [], []
    for e in events:
        if e.kind == "gap":
            continue
        if e.grace != "none":
            waiting.append(e)
        elif e.chord and out:
            out[-1][1].append(e)
        else:
            out.append((e, [*waiting, e]))
            waiting = []
    if waiting:
        out.append((None, waiting))
    return out


def string(parts, times, number, blank):
    """Куски голоса подряд, а где он молчит — пробел."""
    out, cursor = [], Fraction(0)
    for root, all_ in parts:
        if root is not None:
            at = Fraction(times[id(root)], GRID)
            if abs(at - cursor) > Fraction(1, GRID):
                out.append(blank(x=root.x - .01, kind="gap", voice=number, dur=at - cursor))
                cursor = at
            root.onset, root.onset_p = float(at), 1.0
            cursor += root.dur
        for e in all_:
            e.voice = number
            out.append(e)
    return out


def rebuild(v, times, blank):
    """Голос с новыми началами. Долгая нота, под которой идут короткие, уходит в свободный голос стана."""
    upper, lower = [], []
    parts = groups(v.events)
    for n, (root, all_) in enumerate(parts):
        following = next((r for r, _ in parts[n + 1:] if r is not None), None)
        busy = max((times[id(r)] + long(r) for r, _ in lower if r is not None), default=0)
        if root is not None and following is not None and times[id(root)] + long(root) > times[id(following)] + 1 \
                and busy <= times[id(root)] + 1:
            lower.append((root, all_))
        else:
            upper.append((root, all_))
    v.st["voices"][v.number] = string(upper, times, v.number, blank)
    if lower:
        free = next((k for k in range(1, 5) if k not in v.st["voices"]), None)
        if free is None:
            v.st["voices"][v.number] = string(parts, times, v.number, blank)
        else:
            v.st["voices"][free] = string(lower, times, free, blank)


def plain(voices):
    """Снять дроби, в которых сеть не уверена: [(событие, дробь, длительность, скобка, цена)]."""
    from .vocab import TUPLETS
    out = []
    for v in voices:
        for e, _ in v.roots:
            odds = (e.dist or {}).get("tup")
            if e.tup not in TUPLETS or e.tup in ("none", "other") or odds is None:
                continue
            a, b = (float(odds[TUPLETS.index(t)]) for t in ("none", e.tup))
            if a < .03 or b > .97:
                return [undo(one) for one in out] and []
            out.append((e, e.tup, e.dur, e.tuplet_mark, .4 * math.log(a / max(a, b))))
            n, m = (int(k) for k in e.tup.split("/"))
            e.dur, e.tup, e.tuplet_mark = e.dur * Fraction(n, m), "none", ""
    return out


def undo(one):
    e, tup, dur, mark, _ = one
    e.tup, e.dur, e.tuplet_mark = tup, dur, mark


PLAIN = [(Fraction(4, 2 ** k) * (2 - Fraction(1, 2 ** dots)), t, dots) for k, t in enumerate(("whole", "half", "quarter", "eighth", "16th", "32nd")) for dots in (0, 1)]


def untangle(built, starts_of, length_of, blank):
    """Голос не может наезжать сам на себя: такую запись редактор рассыпает на паузы и огрызки. Нота, которая не кончилась
    к началу следующей, кончается вместе с ней; если такой длительности в нотах нет, следующая ждёт конца предыдущей."""
    changed = 0
    for ms in built:
        for m in ms:
            for st in m["staves"]:
                for number, events in list(st["voices"].items()) if st else ():
                    if any(e.kind == "mrest" or e.copied or "/" in e.tup and e.tup not in square.USUAL for e in events):
                        continue
                    bar = length_of(st["state"]["time"])
                    roots = [(e, s) for e, s in zip(events, starts_of(events, bar)[0]) if e.kind in ("note", "rest") and not e.chord and e.grace == "none"]
                    if not any(s + e.dur > t + Fraction(1, GRID) for (e, s), (_, t) in zip(roots, roots[1:])):
                        continue
                    parts, times, bad = groups(events), {}, False
                    for n, (e, s) in enumerate(roots):
                        after_ = roots[n + 1][1] if n + 1 < len(roots) else None
                        times[id(e)] = round(s * GRID)
                        if after_ is None or s + e.dur <= after_ + Fraction(1, GRID):
                            continue
                        room = after_ - s
                        near = next(((t, d, tup) for size, t, d in PLAIN for tup, k in (("none", 1), ("3/2", Fraction(2, 3))) if room > 0 and abs(size * k - room) < Fraction(1, GRID)), None)
                        if near is None:
                            bad = True
                            break
                        for one in next(all_ for r, all_ in parts if r is e):
                            if one.grace == "none":
                                one.typ, one.dots, one.tup, one.dur, one.beams, one.tuplet_mark = *near, room, [], ""
                    if not bad:
                        st["voices"][number] = string(parts, times, number, blank)
                        changed += 1
    return changed


def settle(built, starts_of, length_of, blank):
    """built — такты партий, как их держит write. Правит только места нот, и только где стало складнее."""
    moved = 0
    for m_i in range(max((len(ms) for ms in built), default=0)):
        voices, bar = [], None
        for p, ms in enumerate(built):
            for k, st in enumerate(ms[m_i]["staves"] if m_i < len(ms) else ()):
                if st is None:
                    continue
                bar = bar or length_of(st["state"]["time"])
                for number, events in st["voices"].items():
                    if any(e.kind == "mrest" for e in events) or any(e.copied for e in events):
                        continue
                    one = Voice((p, k, number), st, number, events, starts_of(events, bar)[0], st["sp"])
                    if one.roots:
                        voices.append(one)
        if len(voices) < 2 or not bar:
            continue
        if any("/" in e.tup and e.tup not in square.USUAL for v in voices for e, _ in v.roots):
            continue                            # пассаж из 10 или 13 нот уже собран по счёту, а в сетку 1/48 он не ложится
        size = round(bar * GRID)
        # каденция или музыка без тактов: черты нет, и такт такой длины, какой его делает самый длинный голос
        whole = sorted(round(starts_of(v.events, bar)[1] * GRID) for v in voices)
        if whole[-1] > 1.6 * size:
            size = whole[-1]
        rows = columns(voices)
        if len(rows) < 2 or len(rows) > MOST:
            continue
        now = {id(e): round(s * GRID) for v in voices for e, s in v.roots}
        faith = {id(e): belief(e) if size <= 16 * GRID else None for v in voices for e, _ in v.roots}
        calm = worth(rows, now, size, {k: None for k in faith})
        if calm > -1.0 or sound(voices, size):   # всё и так стоит ровно
            continue
        before = worth(rows, now, size, faith)
        found = solve(rows, size, faith)
        held = plain(voices)                    # а если дроби сеть придумала, чтобы голос хоть как-то влез?
        if held:
            other = solve(rows, size, faith)
            if other and other[0] + sum(cost for *_, cost in held) > (found[0] if found else -1e9) + .5:
                found = other[0] + sum(cost for *_, cost in held), other[1]
            else:
                for one in held:
                    undo(one)
                held = []
        if not (found and found[0] > before + GAIN):
            for one in held:
                undo(one)
        else:
            for v in voices:
                rebuild(v, found[1], blank)
            moved += 1
    return moved
