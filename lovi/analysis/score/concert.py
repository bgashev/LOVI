"""Уровень «Концертный»: настоящая фортепианная фактура поверх аккордов. Время в шестнадцатых.

Правая поёт: мелодическая линия с проходящими нотами, подголоски на сильных долях, в припеве
октавами, в конце фразы пассаж к следующей. Левая: широкие волны 1-5-8-10, в припеве
шестнадцатые или «бас — аккорд», перед новой фразой октавный ход к следующему басу.
Всё считается без случайностей: повторяющиеся разделы звучат одинаково."""
from . import spelling

MAJOR = (0, 2, 4, 5, 7, 9, 11)
LOW, HIGH = 69, 84          # где живёт мелодия
# ритм мелодии на четыре доли: по такту фразы из четырёх
RHYTHM = {"calm": ((8, 4, 4), (12, 4), (6, 2, 8), (16,)),
          "flow": ((6, 2, 4, 4), (4, 2, 2, 4, 4), (6, 2, 4, 2, 2), (8, 4, 4)),
          "big": ((6, 2, 4, 4), (4, 4, 6, 2), (2, 2, 4, 2, 2, 4), (8, 4, 4)),
          "turn": ((4, 4, 4, 4), (4, 4, 4, 4), (4, 4, 4, 4), (4, 4, 4, 4))}
CONTOUR = (0, 2, 5, -4)     # фраза: начали, поднялись, вершина, спустились
LOUD = {"calm": .52, "flow": .64, "big": .84, "turn": .7}


def scale(chord, signs):
    """Высоты 0…11, из которых берутся проходящие ноты: гамма тональности с поправкой на аккорд."""
    key = signs * 7 % 12
    own = {(chord.root + t) % 12 for t in chord.tones}
    out = {(key + step) % 12 for step in MAJOR}
    out -= {pc for pc in out - own if (pc + 1) % 12 in own - out or (pc - 1) % 12 in own - out}
    return out | own


def near(pcs, target, low=LOW, high=HIGH):
    found = [m for m in range(low, high + 1) if m % 12 in pcs]
    return min(found, key=lambda m: (abs(m - target), m))


def step(pcs, at, way):
    """Соседняя ступень вверх (way=1) или вниз."""
    note = at + way
    while note % 12 not in pcs:
        note += way
    return note


def below(chord, top, count=1, deepest=11):
    """Тоны аккорда под мелодией, не ближе малой терции друг к другу."""
    pcs = {(chord.root + t) % 12 for t in chord.tones}
    out, last = [], top
    for note in range(top - 3, top - deepest - 1, -1):
        if note % 12 in pcs and last - note >= 3 and len(out) < count and note >= 60:
            out.append(note)
            last = note
    return out


def rhythm(mood, pos, total, fast):
    """Длительности мелодии, ровно на такт."""
    out, left = [], total
    for size in RHYTHM[mood][pos]:
        if not left:
            break
        size = min(size, left)
        out.append(size)
        left -= size
    while left:
        out.append(min(4, left))
        left -= out[-1]
    if fast:        # в быстрой песне шестнадцатые и «восьмая-восьмая» не нужны
        merged = []
        for size in out:
            if merged and merged[-1] < 4 and size < 4:
                merged[-1] += size
            else:
                merged.append(size)
        out = merged
    return out


class Concert:
    """Один на всю пьесу: помнит, где закончилась мелодия."""

    def __init__(self, hands, bpm, hold, notes):
        self.hands, self.bpm = hands, bpm
        self.hold, self.notes = hold, notes  # из arrange: записать ноту и подписать высоты
        self.last = 74

    def write(self, measure, bar, segments, mood, last, pos, ending, upcoming):
        """pos — такт фразы 0…3; ending — конец фразы; upcoming — первый аккорд следующего такта."""
        total = measure.beats * 4
        played = [(start, length, chord) for start, length, chord in segments if chord]
        for start, length, chord in segments:
            if not chord:
                for hand in (measure.right, measure.left):
                    self.hold(hand, start, length, total, [])
        if not played:
            return
        measure.pedal += [start for start, _, _ in played]
        if last:
            return self.finale(measure, bar, played, segments)
        voicings = {start: (self.hands.voicing(chord), self.hands.low(chord))
                    for start, _, chord in played}
        right, left = {}, {}
        for start, length, chord in segments:
            if not chord:
                continue
            voice, base = voicings[start]
            self.left(left, bar, chord, base, start, length, mood, ending and upcoming,
                      total)
        self.melody(right, bar, played, mood, pos, total, ending and upcoming)
        for start, length, chord in segments:
            if not chord:
                continue
            for hand, made in ((measure.right, right), (measure.left, left)):
                at = start
                while at < start + length:
                    pitches, size, loud, roll = made[at]
                    size = min(size, start + length - at)
                    self.hold(hand, at, size, total, self.notes(pitches, chord, bar),
                              velocity=loud, roll=roll)
                    at += size

    # --- правая ----------------------------------------------------------------------
    def melody(self, out, bar, played, mood, pos, total, upcoming):
        loud, fast = LOUD[mood], self.bpm > 112

        def chord_at(at):
            return next((c for s, l, c in played if s <= at < s + l), None)

        starts = []
        for start, length, _ in played:     # ритм режется по сменам аккордов
            at = 0
            for size in rhythm(mood, pos, total, fast):
                a, b = max(at, start), min(at + size, start + length)
                if a < b:
                    starts.append((a, b - a))
                at += size
        # опорные ноты — аккордовые, по рисунку фразы
        goal = min(HIGH - 1, max(LOW + 1, 76 + CONTOUR[pos] + (2 if mood == "big" else 0)))
        line = []
        for number, (at, size) in enumerate(starts):
            chord = chord_at(at)
            tones = {(chord.root + t) % 12 for t in chord.tones}
            share = (number + 1) / len(starts)
            target = round(self.last + (goal - self.last) * share) + (0, 2, -1, 1)[number % 4]
            strong = at % 8 == 0 or size >= 4
            if strong or not line:
                note = near(tones, target)
                if line and note == line[-1] and size < 8:
                    note = near(tones - {note % 12}, target)
            else:               # проходящая: шаг по гамме в сторону цели
                way = 1 if target >= line[-1] else -1
                note = min(HIGH, max(LOW, step(scale(chord, bar.signs), line[-1], way)))
            line.append(note)
        self.last = line[-1]
        for (at, size), note in zip(starts, line):
            chord = chord_at(at)
            strong = at % 8 == 0
            if mood == "turn" and size == 4 and not fast:
                # фигурация: мелодия сверху, под ней перебор по аккорду
                under = below(chord, note, 2, 14) or [note - 12]
                for n, pitch in enumerate((note, under[-1], under[0], under[-1])):
                    out[at + n] = ([pitch], 1, loud + .08 if not n else loud - .16, False)
                continue
            if mood == "flow" and size >= 6 and pos % 2 and not fast:
                # долгая нота: взяли, а под педалью по аккорду переливается эхо
                under = below(chord, note, 3, 16) or [note - 12]
                echo = (under[::-1] + under[1:-1])[: size - 2] or under
                out[at] = (sorted({under[0], note}), 2, loud + .06, False)
                for n in range(size - 2):
                    out[at + 2 + n] = ([echo[n % len(echo)]], 1, loud - .18, False)
                continue
            if mood == "big":
                pitches = [note - 12] + (below(chord, note, 2 if strong else 1) if strong or size >= 4
                                         else []) + [note]
            elif strong or size >= 8:
                pitches = below(chord, note, 2 if size >= 8 else 1) + [note]
            else:
                pitches = [note]
            pitches = sorted({p for p in pitches if p >= 60 and note - p <= 12})
            out[at] = (pitches, size, loud if strong else loud - .08,
                       mood == "calm" and len(pitches) > 2)
        if upcoming:
            self.run(out, bar, chord_at(total - 1), upcoming, total, loud, fast)

    def run(self, out, bar, chord, upcoming, total, loud, fast):
        """Последняя доля фразы: пассаж, который приводит в следующий такт."""
        size = 2 if fast else 1
        count = 4 // size
        begin = total - 4
        if begin not in out:      # длинную ноту укорачиваем до пассажа
            held = max(at for at in out if at < begin)
            pitches, length, force, roll = out[held]
            out[held] = (pitches, begin - held, force, roll)
        aim = near({(upcoming.root + t) % 12 for t in upcoming.tones}, max(79, self.last + 2),
                   75, HIGH)
        pcs = scale(chord, bar.signs)
        note, found = aim, []
        for _ in range(count):
            note = step(pcs, note, -1)
            found.insert(0, note)
        for at in [a for a in out if a >= begin]:
            del out[at]
        for n, note in enumerate(found):
            out[begin + n * size] = ([max(60, note)], size, loud - .1 + .03 * n, False)

    # --- левая -----------------------------------------------------------------------
    def left(self, out, bar, chord, base, start, length, mood, upcoming, total):
        loud = LOUD[mood] - .08
        third = next((t for t in chord.tones if t in (3, 4, 5, 2)), 7)
        fifth = next((t for t in chord.tones if t in (6, 7, 8)), 7)
        wave = [base, base + fifth, base + 12, base + 12 + third, base + 12 + fifth]
        stride = mood == "big" and self.bpm > 104
        if mood == "big" and not stride:
            shape, unit = [0, 1, 2, 3, 4, 3, 2, 1], 1
        elif mood == "flow":
            shape, unit = [0, 1, 2, 3, 4, 3, 2, 1], 2 if self.bpm <= 150 else 4
        elif mood == "turn":
            shape, unit = [0, 2, 1, 2, 3, 2, 1, 2], 2 if self.bpm <= 140 else 4
        else:
            shape, unit = [0, 1, 3, 1], 4
        at, n = start, 0
        while at < start + length:
            if stride:          # бас октавой на сильную, аккорд на слабую
                size = min(4, start + length - at)
                if n % 2 == 0:
                    pitches = [base, base + 12]
                else:
                    pitches = [base + 12, base + 12 + third, base + 12 + fifth]
                    pitches = [p - 12 if p > 67 else p for p in pitches]
                out[at] = (sorted(set(pitches)), size, loud if n % 2 == 0 else loud - .1, False)
            else:
                size = min(unit, start + length - at)
                note = wave[shape[n % len(shape)]]
                pitches = [note]
                if mood == "big" and n % 8 == 0:
                    pitches = [base, base + 12]
                out[at] = (pitches, size, loud + (.04 if n % len(shape) == 0 else -.1), False)
            at, n = at + size, n + 1
        if upcoming and start + length == total:     # октавный ход к следующему басу
            goal = base + (upcoming.low - base + 6) % 12 - 6
            goal += 12 if goal < 36 else -12 if goal > 50 else 0
            pcs = scale(chord, bar.signs)
            two = step(pcs, goal, -1)
            one = step(pcs, two, -1)
            for at in [a for a in out if a >= total - 4]:
                del out[at]
            held = max((a for a in out if a < total - 4), default=None)
            if held is not None:
                pitches, size, force, roll = out[held]
                out[held] = (pitches, min(size, total - 4 - held), force, roll)
            for at, note in ((total - 4, one), (total - 2, two)):
                note = note + 12 if note < 36 else note
                out[at] = ([note, note + 12], 2, loud + .02, False)

    # --- конец -----------------------------------------------------------------------
    def finale(self, measure, bar, played, segments):
        """Последний такт: широкий арпеджированный аккорд и бас в октаву."""
        total = measure.beats * 4
        start, _, chord = played[0]
        voice, base = self.hands.voicing(chord), self.hands.low(chord)
        top = near({voice[0] % 12}, voice[-1] + 3, voice[-1], voice[0] + 12) \
            if voice[0] + 12 >= voice[-1] else voice[-1]
        right = sorted(set([p for p in voice if top - p <= 12] + [top, top - 12]))
        fifth = next((t for t in chord.tones if t in (6, 7, 8)), 7)
        length = total - start
        self.hold(measure.right, start, length, total,
                  self.notes([p for p in right if p >= 60], chord, bar),
                  roll=True, fermata=True, velocity=.68)
        self.hold(measure.left, start, length, total,
                  self.notes([base, base + fifth, base + 12], chord, bar),
                  roll=True, fermata=True, velocity=.62)
