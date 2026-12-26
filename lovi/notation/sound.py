"""Рояль редактора: играет с любого места сразу, ноты готовятся чуть впереди игры."""
import threading
from bisect import bisect_left, bisect_right
from dataclasses import replace

import numpy as np
from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtMultimedia import QAudioFormat, QAudioSink, QMediaDevices

from ..analysis.score import bows, piano
from .model import LEFT, Q, STRINGS, Span, at_place
from . import voices

RATE = piano.RATE
BUFFER = int(RATE * .09) * 4
AHEAD = 5.0                  # на столько секунд вперёд готовим звуки
LOUD = {"ppp": .22, "pp": .29, "p": .38, "mp": .47, "mf": .57, "f": .70, "ff": .82, "fff": .92}


class Swell(float):
    """Сила ноты, которая за свою длину растёт или тает: вилка под длинной нотой у скрипки, голоса, духовых."""
    grow = 1.0        # во сколько раз громче к концу
    size = 1.0        # секунд, за которые это происходит

    @classmethod
    def of(cls, begin, end, seconds):
        if abs(end - begin) < .02 or seconds < .35:
            return begin
        out = cls(begin)
        out.grow, out.size = 10 ** ((end - begin) * 1.3), seconds
        return out

    def times(self, force):
        """Та же огибающая для громкости партии из микшера."""
        out = Swell(force)
        out.grow, out.size = self.grow, self.size
        return out


def swelled(wave, loud, skip=0):
    """Звук с вилкой внутри. skip — сколько отсчётов уже сыграно."""
    if not isinstance(loud, Swell):
        return wave
    way = np.clip((np.arange(wave.shape[1]) + skip) / (loud.size * RATE), 0, 1)
    return wave * (loud.grow ** way).astype(np.float32)


SLOWER = ("rit", "rall", "allarg", "замедл")
FASTER = ("accel", "string", "ускор")


def order(score):
    """Такты в порядке игры: репризы, вольты, Da Capo, Dal Segno, Fine."""
    signs = {}
    for bar, kind in score.repeats:
        signs.setdefault(bar, set()).add(kind)
    volta = {}
    for a, b, number in score.voltas:
        volta.update({bar: number for bar in range(a, b + 1)})
    out, bar, start, turn, last, done = [], 0, 0, 1, False, set()
    while bar < score.bars and len(out) < 5000:
        own = signs.get(bar, set())
        if "start" in own and bar != start:
            start, turn = bar, 1
        if bar in volta and volta[bar] < (max(volta.values()) if last else turn):
            bar += 1                                       # эта вольта уже сыграна
            continue
        out.append(bar)
        if last == "fine" and "fine" in own:
            break
        coda = next((b for b, k in score.repeats if k == "coda" and b > bar), None)
        if last == "coda" and "tocoda" in own and coda is not None:
            last, bar = "end", coda
            continue
        if "end" in own and (bar, turn) not in done and not last:
            limit = max([n for (a, b, n) in score.voltas if a > bar and a <= bar + 1], default=2)
            if turn < max(2, limit):
                done.add((bar, turn))
                turn += 1
                bar = start
                continue
        jump = next((k for k in own if k in ("dc", "dcfine", "dccoda", "ds", "dsfine", "dscoda")), None)
        if jump and not last:
            last = "fine" if jump.endswith("fine") else "coda" if jump.endswith("coda") else "end"
            bar = next((b for b, k in score.repeats if k == "segno"), 0) if jump.startswith("ds") else 0
            continue
        if "end" in own:
            start, turn = bar + 1, 1
        bar += 1
    return out


class Clock:
    """Время игры ↔ место в партитуре: темпы, замедления, ферматы и повторы."""

    def __init__(self, score, pace=1.0):
        self.score = score
        starts = score.starts()
        tempos = [(0, float(score.bpm))] + sorted((m.t, float(m.text)) for m in score.marks
                                                  if m.kind == "tempo" and m.text.replace(".", "").isdigit())
        bends = []                                         # (от, до, во сколько раз к концу)
        words = sorted((m for m in score.marks if m.kind == "words"), key=lambda m: m.t)
        for n, m in enumerate(words):
            low = m.text.lower()
            goal = .62 if low.startswith(SLOWER) else 1.35 if low.startswith(FASTER) else None
            if goal:
                stop = [t for t, _ in tempos if t > m.t] + [w.t for w in words[n + 1:]] + [
                    starts[min(score.bars, score.bar_at(m.t) + 2)]]
                bends.append((m.t, max(m.t + 1, min(stop)), goal))
        holds = [(e.t, e.end) for e in score.events if "ferm" in e.arts]

        def speed(t):
            """Тиков в секунду."""
            bpm = [b for at, b in tempos if at <= t][-1]
            for a, b, goal in bends:
                if a <= t < b:
                    bpm *= 1 + (goal - 1) * (t - a) / (b - a)
            if any(a <= t < b for a, b in holds):
                bpm /= 1.8
            return bpm * Q / 60 * pace
        swing = [(m.t, low.startswith(("swing", "свинг"))) for m in words
                 if (low := m.text.lower()).startswith(("swing", "свинг", "straight", "ровно"))]
        plain = len(tempos) == 1 and not bends and not holds
        cuts = {t for t, _ in tempos} | {x for a, b, _ in bends for x in (a, b)} | {x for h in holds for x in h}
        cuts |= {a + (b - a) * k // 8 for a, b, _ in bends for k in range(8)}
        cuts = sorted(cuts)
        self.pieces, second = [], 0.0                      # (секунда, тик, тик конца, тиков в секунду)
        for bar in order(score):
            a, b = starts[bar], starts[bar + 1]
            marks = [a, b] if plain else sorted({a, b, *(c for c in cuts if a < c < b)})
            loose = next((on for t, on in reversed(swing) if t <= a), False) and score.meter(bar)[1] == 4
            if loose:                                      # восьмые записаны ровно, звучат «длинная-короткая»
                marks = sorted({*marks, *range(a, b, Q // 2)})
            for x, y in zip(marks, marks[1:]):
                rate = speed(x) * ((.75 if (x - a) % Q < Q // 2 else 1.5) if loose else 1)
                self.pieces.append((second, x, y, rate))
                second += (y - x) / rate
        self.length = second
        self.seconds = [p[0] for p in self.pieces]

    def tick(self, second):
        """Какое место звучит в эту секунду."""
        n = max(0, bisect_right(self.seconds, second) - 1)
        at, a, b, rate = self.pieces[n]
        return min(b - 1, int(a + max(0.0, second - at) * rate))

    def beats(self):
        """[(секунда, сильная ли)] — доли для метронома по порядку игры. В 6/8 и 12/8 доля — четверть с точкой."""
        score, starts, out = self.score, self.score.starts(), []
        for at, a, b, rate in self.pieces:
            bar = score.bar_at(a)
            n, d = score.meter(bar)
            size = 4 * Q // d * (3 if d == 8 and n % 3 == 0 and n > 3 else 1)
            zero = starts[bar] - score.early(bar)              # в затакте доли считаются от конца
            t = zero + -(-(a - zero) // size) * size
            while t < b:
                out.append((at + (t - a) / rate, t == zero))
                t += size
        return out

    def second(self, t):
        """Первая секунда, когда доходит до места t."""
        for at, a, b, rate in self.pieces:
            if a <= t < b:
                return at + (t - a) / rate
        return self.length

    def after(self, n, second, ticks):
        """Секунда через ticks тиков после second внутри куска n и дальше по порядку игры."""
        while n < len(self.pieces):
            at, a, b, rate = self.pieces[n]
            left = at + (b - a) / rate - second
            need = ticks / rate
            if need <= left + 1e-9:
                return second + need
            ticks -= left * rate
            second += left
            n += 1
        return second


FORK = .24      # вилка без оттенка на конце: примерно полтора оттенка, чтобы было слышно без сравнения


def loudness(score):
    """[(тик, сила)] по оттенкам и вилочкам."""
    marks = sorted((m for m in score.marks if m.kind == "dynam"), key=lambda m: m.t)
    out = [(0, .56)]
    steady = [m for m in marks if m.text in LOUD]
    ways = [(s.t, s.end, 1 if s.kind == "cresc" else -1) for s in score.spans if s.kind in ("cresc", "dim")]
    for n, m in enumerate(marks):                          # словами: cresc. и dim. до следующего оттенка
        if m.text.startswith(("cresc", "dim", "decresc")):
            ways.append((m.t, next((x.t for x in marks[n + 1:]), score.end), 1 if m.text.startswith("cresc") else -1))
    points = sorted([(m.t, 0, LOUD[m.text], 0) for m in steady] + [(a, 1, b, way) for a, b, way in ways])
    for at, kind, value, way in points:
        if kind == 0:
            out.append((at, value))
            continue
        begin = [v for t, v in out if t <= at][-1]
        goal = next((LOUD[m.text] for m in steady if value <= m.t <= value + Q), None)
        if goal is None or (goal - begin) * way < 0:
            goal = max(.16, min(.95, begin + FORK * way))
        out += [(at + (value - at) * k // 10, begin + (goal - begin) * k / 10) for k in range(1, 11)]
    return sorted(out, key=lambda x: x[0])


def _after(score):
    """{id: следующее событие того же голоса} — для глиссандо."""
    last, out = {}, {}
    for e in sorted(score.events, key=lambda e: e.t):
        lane = e.staff, e.voice
        if lane in last:
            out[last[lane]] = e
        last[lane] = e.id
    return out


def _slide(e, after, begin, seconds, loud):
    """Глиссандо: вторую половину ноты рука едет по клавишам до следующей."""
    a, b = e.pitches[-1].midi, after.pitches[-1].midi
    way = 1 if b > a else -1
    keys = [m for m in range(a + way, b, way) if e.staff > 1 or m % 12 not in (1, 3, 6, 8, 10)]
    if not keys:
        return []
    size = min(.09, seconds * .6 / len(keys))
    start = begin + seconds - size * len(keys)
    return [(start + k * size, size * 1.3, m, loud * .8) for k, m in enumerate(keys)]


def _sounds(score, e, line, loud, begin, seconds, after=None):
    """Звуки одного события: штрихи и украшения. [(секунда, длина, midi, сила)]"""
    out, arts = [], set(e.arts)
    if "breath" in arts:
        seconds *= .78
    if "gliss" in arts and after is not None:
        out += _slide(e, after, begin, seconds, loud)
    if "trem" in arts:                                     # тридцатьвторыми, пока нота длится
        count = max(2, int(seconds / .085))
        return out + [(begin + k * seconds / count, seconds / count, p.midi, max(.12, min(.95, loud * (1 if k % 2 == 0 else .86))))
                      for k in range(count) for p in e.pitches]
    if "acc" in arts:
        loud += .13
    if "marc" in arts:
        loud += .19
    share = .45 if "stacc" in arts and "ten" not in arts else .72 if "stacc" in arts or "marc" in arts else .98
    top = e.pitches[-1]
    if e.grace:
        begin = max(begin, .07)                            # перед самой первой нотой форшлагу тоже нужно место
        step = 0 if "gch" in arts else min(.07, .28 / len(e.grace))        # подряд — друг за другом, аккордом — разом
        for n, g in enumerate(e.grace):
            out.append((max(0.0, begin - .07 - step * (len(e.grace) - 1 - n)), max(.09, step), g.midi, loud * .8))
    wave = None
    fifths, _ = score.key_at(e.t)
    if arts & {"trill", "mord", "prall", "turn"}:
        above, below = at_place(top.place + 1, None, fifths).midi, at_place(top.place - 1, None, fifths).midi
        size = min(.085, seconds / 4)
        if "trill" in arts:
            count = max(3, int(seconds * .92 / size)) | 1
            wave = [(k * size, size, above if k % 2 else top.midi) for k in range(count)]
            wave[-1] = (wave[-1][0], max(size, seconds - wave[-1][0]), top.midi)
        elif "turn" in arts:
            wave = [(k * size, size, m) for k, m in enumerate((above, top.midi, below))] + [(3 * size, seconds - 3 * size, top.midi)]
        else:
            wave = [(0, size, top.midi), (size, size, above if "prall" in arts else below),
                    (2 * size, seconds - 2 * size, top.midi)]
    for k, pitch in enumerate(e.pitches):
        lead = k == (0 if e.staff else len(e.pitches) - 1)
        own = max(.12, min(.95, loud * (1 if lead else .84)))
        late = k * .042 if "arp" in arts else 0
        if wave and pitch is top:
            out += [(begin + at, max(.05, d), midi, own * (1 if n == 0 else .86)) for n, (at, d, midi) in enumerate(wave)]
        else:
            out.append((begin + late, max(.05, seconds * share - late), pitch.midi, own))
    return out


def feet(score):
    """Где держать педаль. К знакам в нотах добавляем пропуски: если левая рука играет ровно ту же фигуру, что рядом под педалью,
    пианист нажмёт её и здесь. В сами ноты ничего не дописываем."""
    spans = sorted((s for s in score.spans if s.kind == "pedal"), key=lambda s: s.t)
    if not spans:
        return spans
    low = sorted((e for e in score.sounding() if e.staff == LEFT), key=lambda e: e.t)
    times = [e.t for e in low]

    def figure(a, b):
        """Рисунок куска: когда вступает каждая нота и куда идёт мелодия. Короткие и колкие фигуры не в счёт."""
        some = low[bisect_left(times, a):bisect_left(times, b)]
        if len(some) < 3 or any(e.end > b or {"stacc", "marc"} & set(e.arts) for e in some):
            return None
        tops = [max(p.midi for p in e.pitches) for e in some]
        return tuple((e.t - a, e.d) for e in some), tuple((y > x) - (y < x) for x, y in zip(tops, tops[1:]))
    out, edge = list(spans), 0
    for n, s in enumerate([*spans, Span(score.end, score.end, "pedal", LEFT)]):      # последний — конец пьесы
        long, a, b = s.end - s.t, edge, s.t
        edge = max(edge, s.end)
        want = figure(s.t, s.end) if long > 0 and b - a >= long else None
        while want and b - long >= a and figure(b - long, b) == want:            # назад от знака, пока фигура та же
            b -= long
            out.append(replace(s, t=b, end=b + long))
        if n and want is None and a < b:                                         # и вперёд от прошлого знака
            was = spans[n - 1]
            long = was.end - was.t
            want, a = figure(was.t, was.end) if b - a >= long > 0 else None, was.end
            while want and a + long <= b and figure(a, a + long) == want:
                out.append(replace(was, t=a, end=a + long))
                a += long
    return sorted(out, key=lambda s: s.t)


def closing(score, events):
    """{(id, midi): (место снизу, сколько звуков)} — аккорды, которыми кончается пьеса или крупный раздел.

    Такой аккорд не ударяют, а берут: рука погружается в клавиши снизу вверх, бас чуть раньше верха, середина тише,
    акцент — это вес, а не толчок. Чем больше звуков разом, тем мягче каждый: иначе шесть нот складываются в грохот."""
    by = {}
    for e in events:
        by.setdefault(e.t, []).append(e)
    times, starts, out = sorted(by), score.starts(), {}
    edges = {starts[b] for b, _, _ in score.keys if 0 < b < score.bars} | {starts[b] for b, _, _ in score.meters if 0 < b < score.bars}
    edges |= {m.t for m in score.marks if m.kind in ("section", "tempo") and m.t} | {starts[b + 1] for b, k in score.repeats if k in ("end", "fine") and b < score.bars}
    for n, t in enumerate(times):
        some = by[t]
        after = times[n + 1] if n + 1 < len(times) else None
        long = max(e.d for e in some)
        beat = 4 * Q // score.meter(score.bar_at(t))[1]
        if after is not None:
            if long < 2 * beat or after < t + long:
                continue                                       # под ним ещё идёт движение: это не точка
            quiet = after - (t + long) >= score.full(score.bar_at(t))
            if not quiet and not any(t < edge <= after for edge in edges):
                continue
        tones = sorted({(p.midi, e.id) for e in some for p in e.pitches})
        if len(tones) < 3 and after is not None:
            continue
        out |= {(id, midi): (k, len(tones)) for k, (midi, id) in enumerate(tones)}
    return out


def taken(made, e, place):
    """Взять, а не ударить: см. closing()."""
    out = []
    for begin, seconds, midi, loud in made:
        k, count = place.get((e.id, midi), (0, 1))
        late = 0 if "arp" in e.arts else min(.10, .019 * (count - 1)) * (k / max(1, count - 1)) ** .85
        weight = 1.0 if k == count - 1 else .95 if k == 0 else .8
        out.append((begin + late, max(.05, seconds - late), midi, max(.12, loud * weight * min(1.0, (3 / count) ** .28))))
    return out


def notes(score, clock=None):
    """[(секунда, длительность, midi, сила)] всей пьесы по времени, с повторами."""
    clock = clock or Clock(score)
    levels = loudness(score)
    marks = [t for t, _ in levels]
    sudden = {m.t: m.text for m in score.marks if m.kind == "dynam" and m.text in ("sfz", "fp")}
    pedals = feet(score)
    events = sorted((e for e in score.sounding() if e.staff < 2), key=lambda e: e.t)      # струнные — в bowed()
    times = [e.t for e in events]
    after = _after(score) if any("gliss" in e.arts for e in events) else {}
    place = closing(score, events)
    ends = {id for id, _ in place}
    out = []
    for n, (at, a, b, rate) in enumerate(clock.pieces):
        for e in events[bisect_left(times, a):bisect_left(times, b)]:
            begin = at + (e.t - a) / rate
            seconds = clock.after(n, begin, e.d) - begin
            loud = e.loud or levels[bisect_right(marks, e.t) - 1][1] - (.06 if e.staff else 0) + (
                .03 if e.t == score.starts()[score.bar_at(e.t)] else 0)
            if sudden.get(e.t):
                loud = max(loud, .8)
            point = e.id in ends and not e.loud and "stacc" not in e.arts
            if point:                                      # точка пьесы или раздела: вес вместо удара
                loud = min(.84, loud + .04 * bool({"acc", "marc"} & set(e.arts)))
                made = taken(_sounds(score, replace(e, arts=tuple(a for a in e.arts if a not in ("acc", "marc"))), events, loud, begin, seconds,
                                     after.get(e.id)), e, place)
            else:
                made = _sounds(score, e, events, loud, begin, seconds, after.get(e.id))
            held = next((s for s in pedals if s.t <= e.t < s.end), None)
            if held and held.end > e.end:                  # под педалью звук живёт до её снятия
                until = clock.after(n, begin, held.end - e.t)
                made = [(x, max(d, until - x) if x + d > begin + seconds * .4 else d, m, v) for x, d, m, v in made]
            out += made
    return sorted(out)


def bowed(score, clock=None):
    """Струнные: {стан: [(секунда, длительность, midi, сила, щипком)]} по времени, с повторами."""
    if not score.parts:
        return {}
    clock = clock or Clock(score)
    levels = loudness(score)
    marks = [t for t, _ in levels]
    out, after = {}, _after(score)
    for staff in range(2, 2 + len(score.parts)):
        drums = score.kind(staff) == "drums"
        line = sorted((e for e in score.sounding() if e.staff == staff), key=lambda e: e.t)
        times = [e.t for e in line]
        last = line[-1].t if line and not drums else None
        said = sorted((m.t, m.text.lower().startswith("pizz")) for m in score.marks
                      if m.kind == "words" and m.staff == staff and m.text.lower().startswith(("pizz", "arco")))
        rows = []
        for n, (at, a, b, rate) in enumerate(clock.pieces):
            for e in line[bisect_left(times, a):bisect_left(times, b)]:
                begin = at + (e.t - a) / rate
                seconds = clock.after(n, begin, e.d) - begin
                loud = e.loud or levels[bisect_right(marks, e.t) - 1][1] - .04
                loud += (.13 * ("acc" in e.arts) + .19 * ("marc" in e.arts)) * (.3 if e.t == last else 1)      # последнюю ноту не толкают
                ends = 0 if drums or e.loud else levels[bisect_right(marks, e.end - 1) - 1][1] - levels[bisect_right(marks, e.t) - 1][1]
                pluck = next((on for t, on in reversed(said) if t <= e.t), False)
                share = .5 if "stacc" in e.arts else .78 if "breath" in e.arts else 1.0
                if drums or "trem" in e.arts or "gliss" in e.arts:
                    count = max(2, int(seconds / .1)) if "trem" in e.arts else 1
                    extra = _slide(e, after[e.id], begin, seconds, loud) if "gliss" in e.arts and e.id in after and not drums else []
                    for k in range(count):
                        for p in e.pitches:                # у ударных вместо высоты — ступень
                            rows.append((begin + k * seconds / count, max(.06, seconds / count * share), p.place if drums else p.midi,
                                         max(.15, min(.95, loud)), pluck))
                    rows += [(x, max(.06, d), m, max(.15, min(.95, v)), pluck) for x, d, m, v in extra]
                    continue
                for p in e.pitches:
                    force = max(.15, min(.95, loud))
                    rows.append((begin, max(.08, seconds * share), p.midi,
                                 force if pluck else Swell.of(force, max(.15, min(.95, loud + ends)), seconds * share), pluck))
        out[staff] = sorted(rows)
    return out


def gain(score, key):
    """Громкость партии из микшера: 0 — молчит. key — ключ партии, "" — рояль."""
    solo = [k for k in score.setup.get("alone", ()) if k == "" and 0 in score.staves or any(k == p for p, _ in score.parts)]
    if key in score.setup.get("mute", ()) or solo and key not in solo:
        return 0.0
    return float(score.setup.get("mix", {}).get(key, 1.0))


def tone_key(part, midi, seconds, loud, pluck=False, tied=False):
    """Имя звука партии: смычок из записей или свой."""
    if part[0] in STRINGS:
        return "bow", *part, midi, round(seconds, 1) or .1, round(loud, 1), pluck, tied
    return "own", part[0], midi, 0 if part[0] == "drums" else round(seconds, 1) or .1, round(loud, 1)


def pedal_moves(score, clock):
    """[(секунда, отпускают ли)] — когда нога работает педалью."""
    spans = feet(score)
    out = []
    for n, (at, a, b, rate) in enumerate(clock.pieces):
        for s in spans:
            if a <= s.t < b:
                begin = at + (s.t - a) / rate
                out += [(begin + .02, False), (clock.after(n, begin, s.end - s.t), True)]
    return sorted(out)


class Hall:
    """Помещение вживую: свёртка маленькими блоками, задержка 12 мс спрятана в самом отклике."""
    BLOCK = 512

    def __init__(self, space, pedal, look=None):
        size = self.BLOCK
        tail = piano.answer(space, pedal, look)[:, size:]
        count = max(1, -(-tail.shape[1] // size))
        padded = np.zeros((2, count * size), np.float32)
        padded[:, :tail.shape[1]] = tail
        self.parts = np.fft.rfft(padded.reshape(2, count, size), 2 * size, axis=2).astype(np.complex64)
        self.past = np.zeros_like(self.parts)
        self.at = 0
        self.rest = np.zeros((2, size), np.float32)
        self.came = np.zeros((2, 0), np.float32)
        self.gone = np.zeros((2, size), np.float32)
        self.quiet = 0

    def follow(self, old):
        """Принять дела у прежнего помещения: всё, что уже прозвучало, дозвучит в новом."""
        order = np.concatenate([old.past[:, old.at:], old.past[:, :old.at]], axis=1)
        n = min(order.shape[1], self.past.shape[1])
        self.past[:, :n], self.at = order[:, :n], 0
        self.rest, self.came, self.gone, self.quiet = old.rest.copy(), old.came.copy(), old.gone.copy(), 0
        return self

    def feed(self, dry):
        """Сухой звук → столько же отклика."""
        size, count = self.BLOCK, self.parts.shape[1]
        self.came = np.concatenate([self.came, dry], axis=1)
        made = [self.gone]
        while self.came.shape[1] >= size:
            block, self.came = self.came[:, :size], self.came[:, size:]
            self.quiet = 0 if np.abs(block).max() > 1e-5 else self.quiet + 1
            if self.quiet > count + 1:                     # давно тишина: считать нечего
                made.append(np.zeros((2, size), np.float32))
                continue
            self.at = (self.at - 1) % count
            self.past[:, self.at] = np.fft.rfft(block, 2 * size, axis=1)
            order = np.concatenate([self.past[:, self.at:], self.past[:, :self.at]], axis=1)
            wave = np.fft.irfft((order * self.parts).sum(axis=1), 2 * size, axis=1).astype(np.float32)
            made.append(wave[:, :size] + self.rest)
            self.rest = wave[:, size:]
        out = np.concatenate(made, axis=1)
        self.gone = out[:, dry.shape[1]:]
        return out[:, :dry.shape[1]]


class Piano(QObject):
    moved = Signal(float)        # секунда, что звучит сейчас
    stopped = Signal()
    failed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.bank, self.tones = {}, {}
        self.sink = self.device = None
        self.queue, self.live = [], []       # впереди: (отсчёт, ключ); звучат: [начало, звук]
        self.at = self.zero = 0              # отсчёт микшера; отсчёт, где секунда begin
        self.begin, self.finish, self.on = 0.0, 0.0, False
        self.idle = 0
        self.hold, self.held = set(), 0      # без этих звуков не начинаем; сколько уже ждём
        self.lock, self.wake, self.alive = threading.Lock(), threading.Event(), True
        self.wanted = []
        self.space, self.pedal, self.hall = piano.DEFAULT, False, None
        self.look, self.polish = dict(piano.PLAIN), piano.Polish()
        self.timer = QTimer(self)
        self.timer.setInterval(8)
        self.timer.timeout.connect(self.flush)
        self.rebuild, self.order_, self.next_hall = threading.Event(), None, None
        threading.Thread(target=self.prepare, daemon=True).start()
        threading.Thread(target=self.architect, daemon=True).start()

    # --- звуки готовятся в фоне ---
    @staticmethod
    def key(seconds, midi, loud):
        return midi, round(max(.1, seconds) * 10) / 10, round(loud * 20) / 20

    def prepare(self):
        while self.alive:
            self.wake.wait(1.0)
            self.wake.clear()
            while self.alive:
                with self.lock:
                    key = next((k for k in self.wanted if k not in self.tones), None)
                    if key is None:
                        self.wanted = []
                        break
                try:
                    self.bank = self.bank or piano.available()
                    if key[0] == "click":
                        time = np.arange(int(.05 * RATE)) / RATE
                        made = np.tile(np.sin(2 * np.pi * (1760 if key[1] else 1175) * time) * np.exp(-time * 95)
                                       * (.34 if key[1] else .2), (2, 1)).astype(np.float32)
                    elif key[0] == "pedal":
                        made = piano.press(0, key[1])[1] * .5
                    elif key[0] == "bow":
                        made = bows.one(*key[1:]) * .5
                    elif key[0] == "own":
                        made = voices.one(*key[1:]) * .5
                    else:
                        made = piano.tone(key[0], key[1], key[2], self.bank) * .5 if self.bank else np.zeros((2, 8), np.float32)
                except Exception:
                    made = np.zeros((2, 8), np.float32)
                with self.lock:
                    self.tones[key] = made
                    while len(self.tones) > 700:
                        self.tones.pop(next(iter(self.tones)))

    def want(self, keys, first=False):
        with self.lock:
            self.wanted = [*keys, *self.wanted] if first else [*self.wanted, *keys]
        self.wake.set()

    # --- карта ---
    def open(self):
        if self.sink:
            return True
        card, form = QMediaDevices.defaultAudioOutput(), QAudioFormat()
        form.setSampleRate(RATE)
        form.setChannelCount(2)
        form.setSampleFormat(QAudioFormat.Int16)
        if card.isNull() or not card.isFormatSupported(form):
            self.failed.emit("Нет устройства вывода звука")
            return False
        self.sink = QAudioSink(card, form, self)
        self.sink.setBufferSize(BUFFER)
        self.device = self.sink.start()
        if self.device is None:
            self.sink = None
            self.failed.emit("Не получилось открыть звук")
            return False
        self.at, self.idle = 0, 0
        self.timer.start()
        return True

    def set_space(self, space, pedal=None):
        """Сменить помещение на ходу: новое подхватывает со следующего звука."""
        pedal = self.pedal if pedal is None else pedal
        if (space, pedal) != (self.space, self.pedal) or self.hall is None and self.order_ is None:
            self.space, self.pedal = space, pedal
            self.next_hall = None                   # зал строится до полусекунды: в стороне, нажатие и страница его не ждут
            self.order_ = space, pedal, self.look
            self.rebuild.set()

    def set_look(self, look):
        """Настройка звучания: помещение, хвост, яркость, ширина. Слышно со следующего кусочка звука."""
        heavy = any(look[k] != self.look[k] for k in ("space", "echo", "length", "strings"))
        self.look, self.space = dict(look), look["space"]
        self.polish.look = self.look
        if heavy:                                   # отклик зала считается до четверти секунды: в стороне, звук его не ждёт
            self.order_ = self.space, self.pedal, self.look
            self.rebuild.set()

    def architect(self):
        """Строит помещения по последнему заказу: пока ползунок едет, промежуточные пропускаем."""
        warmed = False
        while self.alive:
            self.rebuild.wait(1.0)
            if not warmed and self.rebuild.is_set():
                warmed = True
                import scipy.signal  # noqa: F401 — грузится до секунды: здесь, а не на первом звуке с «Яркостью»
            if not self.rebuild.is_set():
                continue
            self.rebuild.clear()
            order = self.order_
            try:
                made = Hall(*order)
            except Exception:
                continue
            if order is self.order_:
                self.next_hall = made
            elif self.next_hall is None:            # тянут без остановки: пусть слышно и по дороге
                self.next_hall = made

    def echo(self, dry):
        """Отклик помещения. Новое подхватывает плавно: кусочек звука звучат оба."""
        fresh, self.next_hall = self.next_hall, None
        if fresh is None:
            return self.hall.feed(dry) if self.hall is not None else dry * 0
        if self.hall is None:
            self.hall = fresh
            return fresh.feed(dry) * np.linspace(0, 1, dry.shape[1], dtype=np.float32)
        fresh.follow(self.hall)
        was, now = self.hall.feed(dry), fresh.feed(dry)
        self.hall = fresh
        ramp = np.linspace(0, 1, dry.shape[1], dtype=np.float32)
        return was * (1 - ramp) + now * ramp

    def close(self):
        self.timer.stop()
        if self.sink:
            self.sink.stop()
            self.sink.deleteLater()
        self.sink = self.device = None
        self.live, self.queue = [], []

    def shutdown(self):
        self.alive = False
        self.wake.set()
        self.rebuild.set()
        self.on = False
        self.close()

    # --- управление ---
    def ping(self, midis, loud=.6, part=None):
        """Нажать клавиши: ноту поставили или выбрали. part — (партия, сколько человек), если это не рояль.
        У ударных midis — ступени на стане."""
        if self.on or not midis or not self.open():
            return
        keys = [tone_key(part, m, .8, loud) if part else self.key(.7, m, loud) for m in midis]
        self.want(keys, True)
        for one in self.live:                      # прошлая проба мягко уступает
            one[2] = min(one[2], self.at + int(.12 * RATE))
        self.queue = [(self.at, k, 1.0) for k in keys]

    def touch_key(self, midi, loud, part=None):
        """Клавиша поверх того, что уже играет (запись идёт под метроном)."""
        if part and part[0] == "drums":
            midi = voices.place_of(midi)
        key = tone_key(part, midi, .8, loud) if part else self.key(.7, midi, loud)
        self.want([key], True)
        with self.lock:
            self.queue.append((self.at, key, 1.0))

    def play(self, line, begin, finish, moves=(), band=(), clicks=(), level=1.0):
        """line — notes(); с секунды begin до finish. moves — pedal_moves(). band — [((партия, число), её ноты из bowed())].
        clicks — Clock.beats() для метронома. level — громкость рояля; у партии она третьей: (партия, ноты, громкость)."""
        if not self.open():
            return False
        self.live = []
        self.begin, self.finish = begin, finish
        self.set_space(self.space, bool(moves))
        line = [n for n in piano.touch(line) if n[0] >= begin - .006]
        keys = [self.key(*n[1:]) for n in line]
        self.zero = self.at + int(.12 * RATE)
        self.queue = [(self.zero + int((n[0] - begin) * RATE), k, level) for n, k in zip(line, keys)]
        self.queue += [(self.zero + int((at - begin) * RATE), ("pedal", up), level * self.look["knock"] / 100) for at, up in moves if at >= begin]
        self.queue += [(self.zero + int((at - begin) * RATE), ("click", strong), 1.0) for at, strong in clicks
                       if begin - .006 <= at < finish]
        for part, rows, *force in band:            # смычок начинает чуть раньше доли: звуку нужно раскрыться
            for n, (at, seconds, midi, loud, pluck) in enumerate(rows):
                if at < begin - .006:
                    continue
                before = rows[n - 1] if n else None
                tied = bool(before) and not before[4] and at - before[0] - before[1] < .03 and before[2] != midi
                key = tone_key(part, midi, seconds, loud, pluck, tied)
                start = self.zero + int((at - begin - (0 if pluck or key[0] == "own" else .03 if tied else .05)) * RATE)
                level_ = force[0] if force else 1.0
                self.queue.append((max(self.at, start), key, loud.times(level_) if isinstance(loud, Swell) else level_))
                if at < begin + AHEAD:
                    keys.append(key)
                    line.append((at,))
        soon = [("click", True), ("click", False)] * bool(clicks) + [("pedal", False), ("pedal", True)] * bool(moves) + [k for _, k in sorted(
            ((n[0], k) for n, k in zip(line, keys) if n[0] < begin + AHEAD), key=lambda x: x[0])]
        self.want(soon, True)
        # струнные достаются с диска дольше рояля: начинаем, когда первые звуки готовы, иначе вступление съестся
        self.hold, self.held = ({k for start, k, _ in self.queue if start < self.zero + .8 * RATE} if band else set()), 0
        self.on, self.heard = True, 0.0
        return True

    def stop(self):
        if not self.on:
            return
        self.on, self.queue, self.hold = False, [], set()
        for one in self.live:                      # гасим коротко, без щелчка
            one[2] = min(one[2], self.at + int(.08 * RATE))
        self.stopped.emit()

    def where(self):
        """Секунда пьесы, которая слышна сейчас."""
        played = int(self.sink.processedUSecs() * RATE / 1e6) if self.sink else self.at
        return self.begin + max(0, played - self.zero) / RATE

    def flush(self):
        if not self.device:
            return
        size = self.sink.bytesFree() // 4
        if size >= 64:
            self.device.write(self.mix(size))
        if self.on:
            now = self.heard = max(self.heard, self.where())     # часы звуковой карты порой отступают на миг: бегунок — нет
            self.moved.emit(min(now, self.finish))
            if now >= self.finish + .05:
                self.on = False
                self.queue = []
                self.stopped.emit()
        self.idle = 0 if self.on or self.live or self.queue else self.idle + 1
        if self.idle > 750:                        # эхо отзвучало, тишина: карту отпускаем
            self.close()

    def mix(self, size):
        out = np.zeros((2, size), np.float32)
        a, b = self.at, self.at + size
        waiting = []
        with self.lock:
            coming = []
            if self.hold:
                self.hold -= set(self.tones)
                self.held += size
                if not self.hold or self.held > 8 * RATE:
                    self.hold = set()
                else:                              # всё впереди сдвигается на этот кусочек тишины
                    self.zero += size
                    self.queue = [(start + size, key, force) for start, key, force in self.queue]
            for start, key, force in self.queue:
                if start >= b:
                    if start < b + AHEAD * RATE and key not in self.tones:
                        coming.append(key)
                    waiting.append((start, key, force))
                elif key in self.tones:
                    late = max(start, a)           # звук не успел: вступит сейчас, а не пропадёт
                    self.live.append([late, self.tones[key], late + self.tones[key].shape[1], force])
                elif a - start < RATE // 2:
                    waiting.append((start, key, force))
            self.queue = waiting
            known = set(self.wanted)
            self.wanted += [k for k in dict.fromkeys(coming) if k not in known]
        if coming:
            self.wake.set()
        left = []
        for one in self.live:
            start, tone, end, force = one
            stop = min(b, end, start + tone.shape[1])
            if stop > max(a, start):
                x, y = max(a, start), stop
                piece = tone[:, x - start:y - start]
                if end < start + tone.shape[1]:    # гаснет раньше срока
                    fade = np.clip((end - np.arange(x, y)) / (.08 * RATE), 0, 1)
                    piece = piece * fade
                piece = swelled(piece, force, x - start)
                out[:, x - a:y - a] += piece if force == 1 else piece * float(force)
            if end > b:
                left.append(one)
        self.live = left
        self.at = b
        if self.hall is None:
            self.set_space(self.space)
        out = self.polish(out + self.echo(out))
        # мягкий потолок вместо хрипа на громких аккордах
        out = np.where(np.abs(out) > .8, np.sign(out) * (.8 + .2 * np.tanh((np.abs(out) - .8) / .2)), out)
        return (out.T * 32767).astype("<i2").tobytes()
