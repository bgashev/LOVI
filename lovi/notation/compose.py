"""Партия для пустого стана одной кнопкой.

Опора — то, что уже играют остальные: по каждой доле видно, какие звуки звучат, из них складывается гармония.
Партия ведётся как второй голос в учебнике контрапункта: лучший путь по звукам аккордов сразу для всей пьесы —
плавный, навстречу мелодии, без параллельных квинт и октав и без толчеи с нотами рояля. Где мелодия стоит, партия
движется; где мелодия бежит, партия держит. Фразы дышат, вступление и паузы остаются паузами."""
import math
import random
from bisect import bisect_right
from dataclasses import dataclass

from .edit import tidy
from .model import LEFT, Q, RIGHT, TUNING, Event, Mark, Pitch, at_place, spell

# что за голос, диапазон и где ему удобно
ROLE = {"voice": ("lead", 57, 79, 69), "man": ("lead", 48, 67, 58), "soprano": ("lead", 60, 81, 71),
        "voice2": ("second", 55, 76, 65), "man2": ("second", 45, 65, 55), "alto": ("second", 53, 74, 63), "tenor": ("second", 47, 67, 58),
        "bassvoice": ("bass", 40, 62, 50), "flute": ("counter", 62, 91, 78), "violin1": ("counter", 60, 91, 76),
        "violin2": ("inner", 55, 79, 65), "viola": ("inner", 48, 72, 59), "cello": ("counter", 40, 67, 53),
        "bass": ("bass", 28, 48, 38), "bassguitar": ("groove", 28, 50, 38), "guitar": ("guitar", 40, 72, 55), "drums": ("drums", 0, 0, 0)}
SHAPES = {"": (0, 4, 7), "m": (0, 3, 7), "7": (0, 4, 7, 10), "m7": (0, 3, 7, 10), "dim": (0, 3, 6), "dim7": (0, 3, 6, 9),
          "maj7": (0, 4, 7, 11), "m7b5": (0, 3, 6, 10), "aug": (0, 4, 8), "sus4": (0, 5, 7)}
PLAIN = {"": 0, "m": 0, "7": .1, "m7": .16, "dim": .16, "dim7": .2, "maj7": .24, "m7b5": .22, "aug": .4, "sus4": .4}
MAJOR, MINOR = (0, 2, 4, 5, 7, 9, 11), (0, 2, 3, 5, 7, 8, 10)
LOUD = {"lead": "mf", "groove": "mf", "drums": "mp"}


@dataclass
class Slot:
    """Отрезок с одной гармонией."""
    t: int
    end: int
    root: int
    kind: str
    bass: int = 0                # какой звук внизу на самом деле
    rest: bool = False           # здесь все молчат
    fresh: bool = False          # начало фразы
    last: bool = False           # конец фразы

    @property
    def d(self):
        return self.end - self.t

    @property
    def tones(self):
        return tuple((self.root + x) % 12 for x in SHAPES[self.kind])


class Heard:
    """Что звучит у остальных."""

    def __init__(self, score, but):
        drums = {s for s in score.staves if score.kind(s) == "drums"}
        self.score = score
        self.notes = sorted((e.t, e.end, p.midi, e.staff, p) for e in score.sounding() if e.staff not in drums | {but} for p in e.pitches)
        self.begins = [n[0] for n in self.notes]
        self.longest = max((b - a for a, b, *_ in self.notes), default=0)
        self.tops = self.lead()

    def within(self, a, b):
        """[(сколько тиков внутри, высота, нота)]"""
        out = []
        for n in self.notes[bisect_right(self.begins, a - self.longest - 1):]:
            if n[0] >= b:
                break
            if n[1] > a:
                out.append((min(b, n[1]) - max(a, n[0]), n[2], n))
        return out

    def lead(self):
        """Мелодия: у кого верхний голос. [(начало, конец, высота)]"""
        score, here = self.score, {n[3] for n in self.notes}
        sung = [s for s in score.staves if s in here and score.kind(s) in ("voice", "man", "soprano", "violin1", "flute")]
        staff = sung[0] if sung else RIGHT if RIGHT in here else next((s for s in score.staves if s in here), RIGHT)
        by = {}
        for t, end, midi, s, _ in self.notes:
            if s == staff and (t not in by or midi > by[t][1]):
                by[t] = end, midi
        out = []
        for t, (end, midi) in sorted(by.items()):
            if out and t < out[-1][1]:
                if midi < out[-1][2] and out[-1][1] - t >= Q / 2 and out[-1][1] - out[-1][0] >= Q:
                    continue                                     # под долгой нотой ходит средний голос
                out[-1] = out[-1][0], t, out[-1][2]
            out.append((t, end, midi))
        return [n for n in out if n[1] > n[0]]


def beat_of(score, bar):
    n, d = score.meter(bar)
    return Q * 4 // d * (3 if d >= 8 and n % 3 == 0 else 1)


def harmony(score, heard):
    """Аккорд на каждую долю: лучший путь, где смена чего-то стоит, а на сильной доле дешевле."""
    names = [(root, kind) for root in range(12) for kind in SHAPES]
    starts, cells = score.starts(), []
    for bar in range(score.bars):
        beat, t = beat_of(score, bar), starts[bar]
        while t < starts[bar + 1]:
            cells.append((t, min(t + beat, starts[bar + 1]), bar))
            t += beat
    paths, back = None, []
    for t, end, bar in cells:
        weight, got = [0.0] * 12, heard.within(t, end)
        low = min((midi for _, midi, _ in got), default=None)
        for share, midi, n in got:
            weight[midi % 12] += share / (end - t) * (1.5 if midi == low else 1.0 if n[3] != RIGHT else .75)
        total = sum(weight) or 1.0
        fifths, minor = score.key(bar)
        home = scale(fifths, minor)
        cost = []
        for root, kind in names:
            own = {(root + x) % 12 for x in SHAPES[kind]}
            hit = sum(weight[c] for c in own) / total
            miss = sum(1 for c in own if not weight[c]) / len(own)
            c = (1 - hit) * 2.2 + miss * .55 + PLAIN[kind] + .05 * len(own - home)
            if low is not None:
                c += 0 if low % 12 == root else .16 if low % 12 in own else .4
            cost.append(c if got else .1 * len(own - home))
        turn = .35 if t == starts[bar] else .5 if (t - starts[bar]) * 2 == end - t + (starts[bar + 1] - starts[bar]) else .6
        if paths is None:
            paths, back = cost, [None]
            continue
        best = min(range(len(names)), key=paths.__getitem__)
        now, way = [], []
        for n, c in enumerate(cost):
            stay, move = paths[n], paths[best] + turn
            now.append(c + min(stay, move))
            way.append(n if stay <= move else best)
        paths = now
        back.append(way)
    at, out = min(range(len(names)), key=paths.__getitem__), []
    for n in range(len(cells) - 1, -1, -1):
        out.append(names[at])
        if back[n]:
            at = back[n][at]
    return [(t, end, bar, *name) for (t, end, bar), name in zip(cells, reversed(out))]


def scale(fifths, minor):
    root = fifths * 7 % 12
    return {(root + x) % 12 for x in MAJOR} | ({(root + 8) % 12} if minor else set())      # в миноре вводный тон свой


def phrases(score, heard):
    """Такты, с которых начинаются фразы: мелодия вздохнула или прошло четыре такта."""
    starts, tops = score.starts(), heard.tops
    first = score.bar_at(tops[0][0]) if tops else 0
    out, last = {first}, first
    for bar in range(first + 1, score.bars):
        t = starts[bar]
        quiet = not any(a < t and b > t - Q for a, b, _ in tops)
        if bar - last >= 4 or quiet and bar - last >= 2:
            out.add(bar)
            last = bar
    return first, out


def slots(score, heard, most=2):
    """Доли с одной гармонией складываются в отрезки до полутакта (most — на сколько делить такт)."""
    out, starts = [], score.starts()
    first, fresh = phrases(score, heard)
    for t, end, bar, root, kind in harmony(score, heard):
        got = heard.within(t, end)
        low = min((m for _, m, _ in got), default=None)
        whole = starts[bar + 1] - starts[bar]
        cut = whole / most if most == 1 or whole % (most * beat_of(score, bar)) == 0 else whole
        edge = (t - starts[bar]) % cut == 0
        one = out[-1] if out else None
        if one and not edge and (one.root, one.kind) == (root, kind) and one.rest == (not got):
            one.end = end
            continue
        out.append(Slot(t, end, root, kind, root if low is None else low % 12, not got, t == starts[bar] and bar in fresh))
    intro = starts[first] if first <= 4 and heard.tops else 0
    for s, after in zip(out, [*out[1:], None]):
        s.rest = s.rest or s.t < intro
        s.last = after is None or after.fresh or after.rest
    return out


def melody_at(heard, t):
    n = bisect_right(heard.tops, (t, math.inf, 0)) - 1
    return heard.tops[n] if n >= 0 and heard.tops[n][1] > t else None


def clash(heard, a, b, midi):
    """Насколько нота толкается с соседями: малые секунды и большие септимы, взвешенные временем."""
    out = 0.0
    for share, other, _ in heard.within(a, b):
        gap = abs(other - midi)
        if gap % 12 in (1, 11) and share >= Q / 6:
            out += min(1.0, share / max(Q / 2, (b - a) * .5)) * (1.0 if gap < 13 else .5)
    return out


def leap(a, b):
    gap = abs(a - b)
    return (.9, 0, 0, .35, .45, .8, 3.0, 1.0, 1.6, 1.6, 3.0, 3.5, 1.7)[gap] if gap <= 12 else 5.0 + gap * .1


def route(heard, places, role, low, high, centre, dice):
    """Лучший путь по всем отрезкам сразу. Возвращает высоту на каждый отрезок (None — пауза)."""
    out, group = [None] * len(places), []
    for n, s in enumerate([*places, None]):
        if s is not None and not s.rest:
            group.append(n)
            continue
        if group:
            for n_, midi in zip(group, walk(heard, [places[i] for i in group], role, low, high, centre, dice)):
                out[n_] = midi
        group = []
    return out


def walk(heard, places, role, low, high, centre, dice):
    paths, back, seen = {}, [], None
    phase, length = 0, 8
    for n, s in enumerate(places):
        phase = 0 if s.fresh else phase + 1
        top = melody_at(heard, s.t) or melody_at(heard, s.t + s.d // 2)
        ground = min((m for _, m, _ in heard.within(s.t, s.end)), default=None)
        want = centre + (3.5 if role == "counter" else 1.5 if role == "inner" else 0) * math.sin(math.pi * min(1.0, phase / length))
        cost = {}
        for midi in range(low, high + 1):
            c = midi % 12
            if c not in s.tones:
                continue
            own = 2.6 * clash(heard, s.t, s.end, midi) + (abs(midi - want) / 7) ** 2 * .8 + dice.random() * .5
            if role in ("bass", "groove"):
                own += 0 if c == s.bass or s.bass not in s.tones and c == s.root else .9 if c == s.root else 2.4
            else:
                own += .35 if c == s.root else 0
                if top:
                    own += 1.2 if midi == top[2] else .7 if c == top[2] % 12 else 0
                    own += 1.0 if 0 < midi - top[2] < 5 else 0                       # не лезет мелодии на голову
                if ground is not None and midi < ground:
                    own += .8 + (0 if c in (s.root, s.bass) else 1.6)                # ниже баса — только бас
            cost[midi] = own
        if not cost:
            cost = {min(range(low, high + 1), key=lambda m: abs(m - want)): 0.0}
        if not paths:
            paths = cost
            back.append({})
        else:
            now, way = {}, {}
            for midi, c in cost.items():
                best = None
                for old, price in paths.items():
                    price += leap(old, midi) * (.55 if role in ("bass", "groove") else 1.0) + (-.55 if role == "inner" and old == midi else 0)
                    for a, b in ((seen[0], top), (seen[1], ground)):
                        if a is None or b is None or old == midi:
                            continue
                        b = b[2] if isinstance(b, tuple) else b
                        a = a[2] if isinstance(a, tuple) else a
                        if a != b and abs(old - a) % 12 in (0, 7) and abs(midi - b) % 12 == abs(old - a) % 12:
                            price += 2.2 if role not in ("bass", "groove") else .3
                        if (midi - old) * (b - a) < 0:
                            price -= .25
                    if best is None or price < best[0]:
                        best = price, old
                now[midi], way[midi] = c + best[0], best[1]
            paths = now
            back.append(way)
        seen = top, ground
    at, out = min(paths, key=paths.get), []
    for way in reversed(back):
        out.append(at)
        at = way.get(at, at)
    return out[::-1]


def ladder(score, slot, a, b, bar):
    """Ступени между двумя звуками (не включая их): по тональности, но с изменёнными звуками аккорда."""
    fifths, minor = score.key(bar)
    home = {(fifths * 7 + x) % 12 for x in MAJOR}
    for tone in slot.tones:
        if tone not in home:                                     # звук аккорда вытесняет соседа из гаммы
            home -= {(tone + 1) % 12, (tone - 1) % 12} - set(slot.tones)
            home.add(tone)
    step = 1 if b > a else -1
    return [m for m in range(a + step, b, step) if m % 12 in home]


def busy(heard, a, b):
    """Сколько раз мелодия берёт новую ноту внутри отрезка."""
    return sum(1 for t, _, _ in heard.tops if a < t < b)


def sing(score, heard, places, line, role, dice):
    """Ритм: где мелодия стоит, партия идёт к следующему звуку; где бежит — держит."""
    out = []
    for n, (s, midi) in enumerate(zip(places, line)):
        if midi is None:
            continue
        after = line[n + 1] if n + 1 < len(line) else None
        bar = score.bar_at(s.t)
        free = busy(heard, s.t, s.end)
        beat = beat_of(score, bar)
        step = beat // 3 if beat % Q else Q // 2                 # в сложном размере восьмые, иначе восьмые от четверти
        if s.last:
            air = step if s.d > 2 * step and n + 1 < len(line) else 0
            out.append([s.t, s.d - air, midi])
            continue
        moves = after is not None and s.d >= 2 * beat and (free <= 1 if role == "counter" else free == 0 and dice.random() < .35)
        made = figure(score, heard, s, midi, after, step, bar, dice) if moves else None
        if made is None and after is not None and s.d >= beat and abs(after - midi) in (3, 4) and role != "inner" and free < 3:
            way = ladder(score, s, midi, after, bar)[:1]         # терция заполняется проходящей
            if way and clash(heard, s.end - step, s.end, way[0]) < .8:
                made = [[s.t, s.d - step, midi], [s.end - step, step, way[0]]]
        out += made or [[s.t, s.d, midi]]
    # одинаковые соседние звуки внутри фразы тянутся одной нотой не дольше такта
    glued, fresh = [], {s.t for s in places if s.fresh}
    for t, d, midi in out:
        if glued and glued[-1][2] == midi and glued[-1][0] + glued[-1][1] == t and t not in fresh and score.bar_at(glued[-1][0]) == score.bar_at(t) \
                and dice.random() < .8:
            glued[-1][1] += d
        else:
            glued.append([t, d, midi])
    return glued


def figure(score, heard, s, midi, after, step, bar, dice):
    """Мелодический ход внутри отрезка, пока мелодия стоит. None — пусть просто держит."""
    up = [m for m in range(midi + 1, midi + 10) if m % 12 in s.tones][:2]
    down = [m for m in range(midi - 1, midi - 10, -1) if m % 12 in s.tones][:2]
    ways = []
    for mid in up[:1] + down[:1]:                                # к соседнему звуку аккорда и по ступеням дальше
        road = ladder(score, s, mid, after, bar)
        if 1 <= len(road) <= 2:
            ways.append([mid, *road])
        elif abs(mid - after) <= 2 and mid != after:
            ways.append([mid])
    straight = ladder(score, s, midi, after, bar)
    if 1 <= len(straight) <= 3:
        ways.append(straight)
    if abs(after - midi) <= 2:
        ways += [[m] for m in up[:1] + down[:1]]
    dice.shuffle(ways)
    for way in ways[:4]:
        tail = step * len(way) if len(way) > 1 else 2 * step if s.d >= 6 * step and dice.random() < .5 else step
        size = tail // len(way)
        at, made, bad = s.end - tail, [], 0.0
        for m in way:
            bad += clash(heard, at, at + size, m)
            made.append([at, size, m])
            at += size
        if tail <= s.d - 2 * step and bad < .5 * len(way) + .2:
            return [[s.t, s.d - tail, midi], *made]
    return None


def lead_line(heard, low, high):
    """Мелодия, переложенная на голос: мельчайшие ноты отдаются роялю, октава выбирается по фразам."""
    out = []
    for t, end, midi in heard.tops:
        if end - t < Q / 3 and out and t - (out[-1][0] + out[-1][1]) < Q / 8:
            out[-1][1] = end - out[-1][0]
            continue
        out.append([t, end - t, midi])
    group, start = [], 0
    for n in range(1, len(out) + 1):
        if n == len(out) or out[n][0] - (out[n - 1][0] + out[n - 1][1]) >= Q or n - start >= 24:
            group.append(out[start:n])
            start = n
    for some in group:
        middle = sorted(m for *_, m in some)[len(some) // 2]
        by = min(range(-48, 49, 12), key=lambda k: (sum(1 for *_, m in some if not low <= m + k <= high), abs(middle + k - (low + high) / 2)))
        for note in some:
            note[2] += by
            while note[2] > high:
                note[2] -= 12
            while note[2] < low:
                note[2] += 12
    return out


def under(score, heard, tune, low, high, dice):
    """Второй голос: ритм мелодии, терции и сексты под ней, долгие ноты по аккорду."""
    where = harmony(score, heard)
    begins, out, last = [c[0] for c in where], [], None
    for t, d, top in tune:
        _, _, bar, root, kind = where[max(0, bisect_right(begins, t) - 1)]
        own = {(root + x) % 12 for x in SHAPES[kind]}
        fifths, minor = score.key(bar)
        home = {(fifths * 7 + x) % 12 for x in MAJOR} | own
        best = None
        for midi in range(max(low, top - 16), min(high, top - 1) + 1):
            if midi % 12 not in home:
                continue
            cost = {3: 0, 4: 0, 8: .3, 9: .3, 5: 1.0, 7: 1.3, 6: 1.6, 12: 2.0, 10: 2.2}.get(top - midi, 3.0)
            cost += (0 if midi % 12 in own else .5 + 1.2 * min(1, d / Q)) + 1.6 * clash(heard, t, t + d, midi) + dice.random() * .3
            if last is not None:
                cost += leap(last, midi) * .6
            if best is None or cost < best[0]:
                best = cost, midi
        last = best[1] if best else max(low, min(high, top))
        out.append([t, d, last])
    return out


def groove(score, places, line, dice):
    """Бас-гитара: основной тон на сильную, восьмые в движении, подход к следующему такту."""
    out, starts = [], score.starts()
    for n, (s, midi) in enumerate(zip(places, line)):
        if midi is None:
            continue
        beat = beat_of(score, score.bar_at(s.t))
        half = beat // 3 if beat % Q else beat // 2
        fifth = next((m for m in (midi + 7, midi - 5, midi + 12) if 28 <= m <= 50 and m % 12 in s.tones), midi)
        after = line[n + 1] if n + 1 < len(line) else None
        if s.d < 2 * beat or after is None:
            out.append([s.t, s.d, midi])
            continue
        cell = [(0, beat + half, midi), (beat + half, half, midi)] if dice.random() < .7 else [(0, beat, midi), (beat, beat, fifth)]
        t = s.t
        while t + 2 * beat <= s.end:
            out += [[t + a, d, m] for a, d, m in cell]
            t += 2 * beat
            cell = [(0, beat, midi), (beat, beat, fifth)]
        if t < s.end:
            out.append([t, s.end - t, midi])
        if s.end in starts and out[-1][1] >= half and 28 <= after - 1 and abs(after - midi) > 2 and dice.random() < .6:
            last = out[-1]
            tone = after - 1 if after > midi else after + 1      # полутон к новому басу
            if last[1] > half:
                last[1] -= half
                out.append([s.end - half, half, tone])
            else:
                last[2] = tone
    return out


def guitar(score, places, dice):
    """Перебор: бас большим пальцем, дальше струны по кругу; аппликатура умещается в четыре лада."""
    strings, out, near = TUNING["guitar"], [], 0
    for s in places:
        if s.rest:
            continue
        best = None
        for start in range(0, 8):
            got = []
            for string in strings:
                frets = [f for f in ({0} | set(range(max(1, start), start + 4))) if (string + f) % 12 in s.tones]
                got.append(string + min(frets, key=lambda f: abs(f - start)) if frets else None)
            bass = next((n for n in (5, 4, 3) if got[n] is not None and got[n] % 12 == s.root), None)
            if bass is None or any(got[n] is None for n in (0, 1, 2)):
                continue
            tones = {got[n] % 12 for n in (bass, 0, 1, 2)}
            cost = abs(start - near) * .3 + start * .15 + 2 * (len(set(s.tones[:3]) - tones))
            if best is None or cost < best[0]:
                best = cost, start, got, bass
        if best is None:
            continue
        _, near, got, bass = best
        beat = beat_of(score, score.bar_at(s.t))
        step = beat // 3 if beat % Q else Q // 2
        round_ = ((2, 1, 0, 1, 2, 1, 0) if dice.random() < .7 else (2, 1, 2, 0, 2, 1, 2))
        if s.last and s.d >= 2 * beat:
            out.append([s.t, s.d, sorted({got[n] for n in (bass, 2, 1, 0)})])
            continue
        for k in range(s.d // step):
            out.append([s.t + k * step, step, got[bass] if k == 0 else got[round_[(k - 1) % 7]]])
    return out


def drums(score, heard, dice):
    """Ударные: рисунок по размеру, тарелка на новой фразе, сбивка перед ней. Два голоса: руки и бочка."""
    hands, feet, starts = [], [], score.starts()
    first, fresh = phrases(score, heard)
    kick, snare, hat, crash, tom, floor = 31, 35, 39, 40, 37, 33
    eighths = score.bpm < 150
    for bar in range(score.bars):
        a, b = starts[bar], starts[bar + 1]
        if bar < min(first, 2) or not heard.within(a, b):
            continue
        beat = beat_of(score, bar)
        count = (b - a) // beat
        step = beat // 3 if beat % Q else Q // 2 if eighths else Q
        fill = bar + 1 in fresh and bar + 1 < score.bars and count >= 2
        for k in range((b - a) // step):
            t = a + k * step
            on = k * step % beat == 0
            n = k * step // beat
            some = [crash if k == 0 and bar in fresh else hat]
            back = n % 2 == 1 if count % 2 == 0 else n == count - 1 and count > 1
            if on and back:
                some.append(snare)
            if fill and n == count - 1:
                some = [(snare, tom, floor)[min(2, k * step % beat // step)]]
            hands.append([t, step, some])
        for n in range(count):
            if n % 2 == 0 if count % 2 == 0 else n == 0:
                feet.append([a + n * beat, beat, [kick]])
    return hands, feet


def piano(score, heard, places, dice):
    """Рояль под чужую мелодию: слева бас и разложенный аккорд, справа аккорды ближайшим ходом."""
    left, right, last, low = [], [], [], None
    for s in places:
        if s.rest:
            continue
        base = min((m for m in range(33, 53) if m % 12 == (s.bass if s.bass in s.tones else s.root)), key=lambda m: abs(m - (low or 42)) + abs(m - 42) * .4)
        low = base
        beat = beat_of(score, score.bar_at(s.t))
        step = beat // 3 if beat % Q else Q // 2
        above = [m for m in range(base + 5, base + 18) if m % 12 in s.tones]
        cell = [base, *above[1:4]] if len(above) > 3 else [base, *above]
        shape = [cell[0], *cell[1:], *cell[-2:0:-1]] or [base]
        if s.last and s.d >= 2 * beat:
            left.append([s.t, s.d, [base]])
        else:
            left += [[s.t + k * step, step, [shape[k % len(shape)]]] for k in range(s.d // step)]
        options = []
        for start in range(55, 68):
            some = [m for m in range(start, start + 12) if m % 12 in s.tones][:3]
            if len(some) == 3 and some[-1] <= 76:
                options.append(some)
        best = min(options, key=lambda some: sum(clash(heard, s.t, s.end, m) for m in some) * 2 + sum(
            min((abs(m - o) for o in last), default=abs(m - 64) * .3) for m in some) + dice.random() * .4)
        last = best
        right.append([s.t, s.d, best])
    return right, left


def named(score, heard, t, end, midi):
    """Буква и знак: как этот звук уже записан рядом у остальных, иначе по правилам тональности."""
    for wide in (0, 2 * Q, 6 * Q):
        for _, other, n in heard.within(t - wide, end + wide):
            if other % 12 == midi % 12:
                return Pitch(midi, n[4].step, n[4].alter)
    return spell(midi, *score.key_at(t))


def empty(score, staff):
    """Пустая ли партия: у рояля смотрим обе руки."""
    pair = (RIGHT, LEFT) if staff in (RIGHT, LEFT) else (staff,)
    return not any(e.staff in pair for e in score.events)


def ready(score, staff):
    """Есть ли, подо что сочинять."""
    pair = (RIGHT, LEFT) if staff in (RIGHT, LEFT) else (staff,)
    return any(e.staff not in pair and score.kind(e.staff) != "drums" for e in score.events)


def write(score, staff, seed=0):
    """Сочинить партию на стан. Всё, что на нём было, заменяется. True — ноты есть."""
    pair = (RIGHT, LEFT) if staff in (RIGHT, LEFT) else (staff,)
    if not ready(score, staff):
        return False
    gone = {e.id for e in score.events if e.staff in pair}
    score.events = [e for e in score.events if e.id not in gone]
    score.tuplets = [x for x in score.tuplets if x.staff not in pair]
    score.slurs = [s for s in score.slurs if not gone & set(s[:2])]
    score.marks = [m for m in score.marks if m.staff not in pair or m.kind != "dynam"]
    heard, dice = Heard(score, staff), random.Random(seed * 7919 + staff)
    role, low, high, centre = ("piano", 0, 0, 0) if staff in (RIGHT, LEFT) else ROLE[score.kind(staff)]
    lines, places = [], slots(score, heard, 1 if role in ("piano",) and score.bpm > 150 else 2)
    if role == "drums":
        hands, feet = drums(score, heard, dice)
        lines = [(staff, 0, hands), (staff, 1, feet)]
    elif role == "piano":
        right, left = piano(score, heard, places, dice)
        lines = [(RIGHT, 0, right), (LEFT, 0, left)]
    elif role == "guitar":
        lines = [(staff, 0, guitar(score, places, dice))]
    elif role in ("lead", "second"):
        tune = lead_line(heard, low, high)
        if role == "second" or any(score.kind(s) in ("voice", "man", "soprano") for s in {n[3] for n in heard.notes}):
            tune = under(score, heard, lead_line(heard, low + 4, high + 9), low, high, dice)
        lines = [(staff, 0, tune)]
    else:
        line = route(heard, places, role, low, high, centre, dice)
        lines = [(staff, 0, groove(score, places, line, dice) if role == "groove" else
                  [[s.t, s.d, m] for s, m in zip(places, line) if m is not None] if role == "bass" else sing(score, heard, places, line, role, dice))]
    made = []
    for own, voice, notes in lines:
        for t, d, some in notes:
            some = some if isinstance(some, list) else [some]
            pitches = tuple(sorted((at_place(m) for m in some) if role == "drums" else (named(score, heard, t, t + d, m) for m in some),
                                   key=lambda p: p.midi))
            if d > 0 and t + d <= score.end and pitches:
                made.append(Event(score.fresh(), t, d, own, voice, pitches))
    score.events += made
    if made and role != "drums":
        slurs(score, [e for e in made if e.staff == made[0].staff], places, role)
    if made:
        score.marks.append(Mark(min(e.t for e in made), "dynam", LOUD.get(role, "p" if role == "inner" else "mp"), made[0].staff))
    tidy(score)
    return bool(made)


def slurs(score, made, places, role):
    """Лиги по тактам внутри фразы: смычок и дыхание."""
    if role not in ("counter", "inner"):
        return
    fresh, group = {s.t for s in places if s.fresh}, []
    for e in [*made, None]:
        if group and (e is None or e.t != group[-1].end or e.t in fresh or score.bar_at(e.t) - score.bar_at(group[0].t) >= 2):
            if len(group) > 1:
                score.slurs.append((group[0].id, group[-1].id))
            group = []
        if e is not None:
            group.append(e)
