"""Как записать такт: паузы, точки, лиги, рёбра — по правилам, а не как получилось."""
from dataclasses import dataclass, field

from .model import Q, VOICES, WHOLE

VALUES = [(WHOLE >> k, dots) for k in range(7) for dots in (1, 0)]     # (основа, точек) от длинных к коротким
TWICE = {(WHOLE >> k) * 7 // 4: (WHOLE >> k, 2) for k in range(1, 5)}   # две точки: только нотам, паузы так не пишут


def ticks(base, dots):
    return base * (2 ** (dots + 1) - 1) // 2 ** dots


@dataclass
class Item:
    t: int                   # место в такте
    base: int                # целая = 6720 … шестьдесят четвёртая = 105
    dots: int
    event: object = None     # None — пауза
    part: int = 0            # который кусок события
    tied: bool = False       # дальше лига
    tuplet: object = None
    whole: bool = False      # пауза на весь такт
    beam: int = 0            # номер группы под ребром; 0 — сама по себе

    @property
    def d(self):
        return ticks(self.base, self.dots)


def compound(n, d):
    return d >= 8 and n % 3 == 0 and n > 3


def strength(at, n, d):
    """Вес места в такте: 4 — начало, 3 — середина, 2 — доля, ниже — дробления."""
    if at == 0:
        return 4
    unit = WHOLE // d
    size = n * unit
    if compound(n, d):
        group = 3 * unit
        if at % group == 0:
            return 3
        return 1 if at % unit == 0 else 0 if at % (unit // 2) == 0 else -1
    if n % 2 == 0 and n >= 4 and at == size // 2:
        return 3
    if at % unit == 0:
        return 2
    k = 1
    while k < 6:
        unit //= 2
        if unit and at % unit == 0:
            return 2 - k
        k += 1
    return -6


def _single(length):
    return next(((base, dots) for base, dots in VALUES if ticks(base, dots) == length), None)


def split(a, b, n, d, rest=False):
    """[(место, основа, точек)] для звука или паузы от a до b внутри такта n/d."""
    value = _single(b - a) or (None if rest else TWICE.get(b - a))
    step = Q // 16
    inner = [(strength(x, n, d), x) for x in range(a - a % step + step, b, step)]
    top = max(inner, default=(-9, 0), key=lambda i: (i[0], -i[1]))
    own = strength(a, n, d)
    if value:
        base, dots = value
        fine = own >= top[0]
        if not fine and not rest and not dots:
            fine = own == top[0] - 1 and top[0] < 4          # простая синкопа читается одной нотой
        if rest and dots and not (compound(n, d) and own >= 3):
            fine = False
        if fine or not inner:
            return [(a, base, dots)]
    if not inner:                                             # мельче шестьдесят четвёртой
        base = next((v for v, dots in VALUES if not dots and v <= b - a), WHOLE >> 6)
        return [(a, base, 0)] + (split(a + base, b, n, d, rest) if a + base < b else [])
    middle = top[1]
    if value and rest and own >= top[0]:                      # пауза с точкой: крупная часть на сильном месте
        middle = a + value[0]
    return split(a, middle, n, d, rest) + split(middle, b, n, d, rest)


def _inside(x, events, start):
    """Содержимое многоли: внутри неё время растянуто в num/den раз."""
    out, at = [], x.t
    slot, small = x.d // x.num, WHOLE >> 6

    def stretch(length):
        """Сколько это внутри многоли. На 11 или 13 тики нацело не делятся: берём ближайшую настоящую длину."""
        size = length * x.num / x.den
        near = round(size / small) * small
        return near if near and abs(near - size) < small / 8 else int(size)
    for e in [*events, None]:
        until = max(e.t, x.t) if e else x.end
        if until - at <= x.num // 2:                          # расхождение от округления, а не пауза
            at = max(at, until)
        while at < until:                                     # пустые места — паузами по ячейке
            size = min(until - at, slot)
            for _, base, dots in _plain(stretch(size)):
                out.append(Item(at - start, base, dots, tuplet=x))
                at += ticks(base, dots) * x.den // x.num
                if not base:
                    return out
        if e:
            end = min(e.end, x.end)
            parts = _plain(stretch(end - max(e.t, x.t)))
            for k, (_, base, dots) in enumerate(parts):
                out.append(Item(at - start, base, dots, e, k, k < len(parts) - 1 or e.end > x.end, x))
                at += ticks(base, dots) * x.den // x.num
            at = end
    return out


def _plain(length):
    """Длина без оглядки на доли: от крупного к мелкому."""
    out, left = [], length
    while left >= WHOLE >> 6:
        base, dots = next((b, k) for b, k in VALUES if ticks(b, k) <= left)
        out.append((0, base, dots))
        left -= ticks(base, dots)
    return out or [(0, WHOLE >> 6, 0)]


def bar(score, index, staff, voice, line=None):
    """[Item] одного голоса в такте; [] — второй голос здесь молчит."""
    start = score.starts()[index]
    size = score.size(index)
    end = start + size
    n, d = score.meter(index)
    early = score.early(index)                                # затакт: доли считаются от конца
    events = [e for e in (score.line(staff, voice) if line is None else line) if e.t < end and e.end > start]
    tuplets = sorted((x for x in score.tuplets if x.staff == staff and x.voice == voice and start <= x.t < end),
                     key=lambda x: x.t)
    if not events and not tuplets:
        return [] if voice else [Item(0, WHOLE, 0, whole=True)]
    out, at = [], start

    def rest(until):
        nonlocal at
        if until > at:
            out.extend(Item(t, base, dots) for t, base, dots in _split(at - start, until - start, n, d, early, True))
        at = max(at, until)

    queue = sorted([*((x.t, 0, x) for x in tuplets), *((max(e.t, start), 1, e) for e in events)], key=lambda q: q[:2])
    for t, kind, thing in queue:
        if kind == 0:
            rest(t)
            out.extend(_inside(thing, [e for e in events if thing.t <= e.t < thing.end or e.t < thing.t < e.end], start))
            at = max(at, thing.end)
            continue
        if any(x.t <= thing.t < x.end for x in tuplets) or at > max(thing.t, start):
            until = min(thing.end, end)                       # хвост ноты, вышедшей из многоли
            if until > at:
                _sound(out, thing, at, until, start, end, n, d, early)
                at = until
            continue
        rest(t)
        until = min(thing.end, end, *(x.t for x in tuplets if x.t >= t))
        if until > at:
            _sound(out, thing, at, until, start, end, n, d, early)
            at = until
    rest(end)
    _parts(out, score, index)
    beams(out, n, d, early)
    return out


def _split(a, b, n, d, early, rest=False):
    return [(t - early, base, dots) for t, base, dots in split(a + early, b + early, n, d, rest)] if early else split(a, b, n, d, rest)


def _sound(out, event, a, b, start, end, n, d, early=0):
    parts = _split(a - start, b - start, n, d, early)
    for k, (t, base, dots) in enumerate(parts):
        out.append(Item(t, base, dots, event, 0, k < len(parts) - 1 or event.end > b))


def _parts(items, score, index):
    """Номер куска внутри события: десятки — такт от начала звука, единицы — место в такте."""
    count = {}
    for item in items:
        if item.event:
            key = item.event.id
            if key not in count:
                count[key] = 10 * (index - score.bar_at(item.event.t))
            item.part = count[key]
            count[key] += 1


def beams(items, n, d, early=0):
    """Рёбра: по долям, восьмые в чётных размерах — по полтакта, многоли — отдельно."""
    unit = 3 * WHOLE // d if compound(n, d) else max(Q, WHOLE // d)
    size = n * WHOLE // d
    wide = unit
    if not compound(n, d):
        if n == 4 and d == 4 or n == 2 and d == 2:
            wide = size // 2
        elif d == 4 and n in (2, 3):
            wide = size
        elif d == 8 and n == 3:
            unit = wide = size

    def groups(width, only):
        """Группы шириной width; only — брать лишь те, где одни восьмые."""
        out, run = [], []
        for item in [*items, None]:
            fits = item is not None and item.event is not None and item.base < Q and item.beam == 0
            if fits and run and ((item.t + early) // width != (run[-1].t + early) // width or item.tuplet is not run[-1].tuplet
                                 or run[-1].t + _real(run[-1]) != item.t):
                out.append(run)
                run = []
            if fits:
                run.append(item)
            elif run:
                out.append(run)
                run = []
        return [g for g in out if len(g) > 1 and (not only or all(i.base == Q // 2 and not i.dots and not i.tuplet for i in g))]

    number = 0
    for width, only in ((wide, True), (unit, False)):
        for group in groups(width, only):
            if only and width != unit and len(group) < 3:
                continue
            number += 1
            for item in group:
                item.beam = number


def _real(item):
    return item.d * item.tuplet.den // item.tuplet.num if item.tuplet else item.d


def silent(voices, staff):
    """Голоса стана, чьи паузы не рисуем: если рядом звучит главный голос, пауза второго только наслаивается на его ноты."""
    here = [v for (s, v), items in voices.items() if s == staff and items]
    sounding = [v for v in here if any(i.event for i in voices[staff, v])]
    return set(here) - {min(sounding)} if sounding else set()


@dataclass
class Bar:
    index: int
    voices: dict = field(default_factory=dict)               # (стан, голос) → [Item]


def bars(score, first, last):
    """[Bar] для тактов first…last-1."""
    lines = {(s, v): score.line(s, v) for s in score.staves for v in range(VOICES)}
    out = []
    for index in range(first, last):
        out.append(Bar(index, {lane: bar(score, index, *lane, line) for lane, line in lines.items()}))
    return out
