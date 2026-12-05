"""Аранжировка для фортепиано в трёх уровнях.

1 «Простой»    — правая держит трезвучия, левая одну басовую ноту.
2 «Средний»    — аккорды с септимами и обращениями, ритм по разделам, в левой октавы.
3 «Концертный» — арпеджио в правой, ломаные фигуры 1-5-8-10 в левой, педаль, динамика.
4 «По записи»  — мелодия, бас и фактура, услышанные нейросетью (record.py);
                 «подробно» — все услышанные ноты (detail.py).
5 «Аккорды»    — левая берёт октаву, правая аккорд; можно повторять по долям и «нажать педаль».

Время внутри такта — в шестнадцатых (доля = 4)."""
from dataclasses import dataclass, field

from . import harmony, spelling

BEAT = 4
LEVELS = {1: "Простой", 2: "Средний", 3: "Концертный", 4: "По записи", 5: "Аккорды"}


@dataclass
class Note:
    start: int
    length: int
    pitches: list = field(default_factory=list)   # [(midi, буква, знак)]; пусто — пауза
    tie_from: bool = False
    tie_to: bool = False
    roll: bool = False        # арпеджиато (волнистая черта)
    fermata: bool = False
    velocity: float = .7
    triplet: bool = False


@dataclass
class Measure:
    number: int
    beats: int
    signs: int
    minor: bool
    section: str = ""
    symbols: list = field(default_factory=list)   # [(позиция, Chord)]
    right: list = field(default_factory=list)
    left: list = field(default_factory=list)
    pedal: list = field(default_factory=list)     # позиции, где педаль берётся заново
    dynamic: str = ""
    pickup: bool = False


@dataclass
class Score:
    level: int
    bpm: int
    size: int
    measures: list
    fixed: int = 0
    hall: bool = False        # «педаль»: звук тянется в большом зале
    unit: int = BEAT          # во скольких долях времени записана четверть


def role(bar_section):
    """Характер раздела по его имени."""
    low = (bar_section or "").lower()
    if low.startswith(("вступ", "финал", "концов")):
        return "calm"
    if low.startswith("припев"):
        return "big"
    if low.startswith(("бридж", "проигрыш", "предприпев")):
        return "turn"
    return "flow"


def spans(bar, simplify, most=0):
    """[(начало, длина, Chord или None)] внутри такта."""
    chords = [simplify(c) if c else None for c in bar.chords]
    if most == 1 and len(chords) >= 2:      # начинающим — не больше двух смен: 1-я и 3-я доли
        half = (len(chords) + 1) // 2
        for a, b in ((0, half), (half, len(chords))):
            seen = [c for c in chords[a:b] if c]
            pick = max(seen, key=seen.count) if seen else None
            chords[a:b] = [pick] * (b - a)
    out = []
    for i, chord in enumerate(chords):
        if out and out[-1][2] == chord:
            out[-1][1] += BEAT
        else:
            out.append([i * BEAT, BEAT, chord])
    return [tuple(x) for x in out]


def pieces(start, length, total):
    """Разбить длительность на записываемые, не ломая доли: [(начало, длина)]."""
    out, at, left = [], start, length
    while left > 0:
        for size in (16, 12, 8, 6, 4, 3, 2, 1):
            if size > left:
                continue
            if size == 16 and (at != 0 or total != 16):
                continue
            if size == 12 and (at % BEAT or (total == 16 and at not in (0, 4))):
                continue
            if size == 8 and (at % BEAT or (total == 16 and at not in (0, 4, 8))):
                continue
            if size == 6 and at % BEAT:
                continue
            if size == 4 and at % 2:
                continue
            if size == 3 and at % BEAT not in (0, 1):
                continue
            if size == 2 and at % 2 and size != 1:
                continue
            out.append((at, size))
            at, left = at + size, left - size
            break
    return out


def hold(out, start, length, total, pitches, **extra):
    """Добавить ноту (или паузу) любой длины: разбивается на части под лигой."""
    parts = pieces(start, length, total)
    for n, (at, size) in enumerate(parts):
        out.append(Note(at, size, list(pitches), tie_from=bool(pitches) and n > 0,
                        tie_to=bool(pitches) and n < len(parts) - 1,
                        roll=extra.get("roll", False) and n == 0,
                        fermata=extra.get("fermata", False) and n == len(parts) - 1,
                        velocity=extra.get("velocity", .7)))


def _closest(pc, low, high, near):
    found = [m for m in range(low, high + 1) if m % 12 == pc]
    return min(found, key=lambda m: abs(m - near))


class Hands:
    """Помнит, где руки были в прошлый раз: ходы получаются короткими и плавными."""

    def __init__(self, level):
        self.level = level
        self.right = None
        self.bass = None

    def voicing(self, chord):
        """Midi-высоты аккорда для правой руки: обращение, ближайшее к прошлому."""
        tones = list(chord.tones)
        if self.level == 1:
            tones = tones[:3]
        elif self.level == 5:
            tones = tones[:4]
        elif len(tones) > 3:
            # квинта — самый «лишний» тон; основной тон и так в басу
            tones = tones[1:] if len(tones) == 4 else [tones[1], tones[3], tones[4]]
        classes = [(chord.root + t) % 12 for t in tones]
        low, high, centre = {1: (60, 79, 66), 2: (60, 79, 67), 3: (62, 84, 71),
                             5: (58, 79, 66)}[self.level]
        options = []
        for turn in range(len(classes)):
            order = sorted(classes, key=lambda c: (c - classes[turn]) % 12)
            for base in range(low, high - 3):
                if base % 12 != order[0]:
                    continue
                notes = [base]
                for c in order[1:]:
                    notes.append(notes[-1] + ((c - notes[-1]) % 12 or 12))
                if notes[-1] <= high and notes[-1] - notes[0] <= 12:
                    options.append(notes)

        def cost(notes):
            spread = abs(sum(notes) / len(notes) - centre) * .45
            if not self.right:
                return spread
            move = sum(min(abs(n - o) for o in self.right) for n in notes)
            return move + abs(notes[-1] - self.right[-1]) * 1.2 + spread

        best = min(options, key=cost)
        self.right = best
        return best

    def low(self, chord):
        low, high = {1: (43, 54), 2: (36, 47), 3: (36, 47), 5: (36, 47)}[self.level]
        near = self.bass if self.bass is not None else (low + high) // 2
        self.bass = _closest(chord.low, low, high, near)
        return self.bass


def spelled(midi, chord, signs, minor):
    """(midi, буква, знак) — знак берём из аккорда, а не из таблицы."""
    names = dict(zip(((chord.root + t) % 12 for t in chord.tones), chord.spelled(signs, minor)))
    step, alter = names.get(midi % 12) or chord.bass_spelled(signs, minor)
    if spelling.pc(step, alter) != midi % 12:
        step, alter = spelling.root(midi % 12, signs, minor)
    return midi, step, alter


def _chord_notes(midis, chord, bar):
    return [spelled(m, chord, bar.signs, bar.minor) for m in midis]


def _level1(measure, bar, hands, segments, last):
    total = measure.beats * BEAT
    for start, length, chord in segments:
        if not chord:
            hold(measure.right, start, length, total, [])
            hold(measure.left, start, length, total, [])
            continue
        right = _chord_notes(hands.voicing(chord), chord, bar)
        left = _chord_notes([hands.low(chord)], chord, bar)
        hold(measure.right, start, length, total, right, velocity=.62, fermata=last)
        hold(measure.left, start, length, total, left, velocity=.58, fermata=last)


def _level2(measure, bar, hands, segments, mood, bpm, last):
    total = measure.beats * BEAT
    loud = {"calm": .55, "flow": .65, "big": .8, "turn": .7}[mood]
    for start, length, chord in segments:
        if not chord:
            hold(measure.right, start, length, total, [])
            hold(measure.left, start, length, total, [])
            continue
        right = _chord_notes(hands.voicing(chord), chord, bar)
        base = hands.low(chord)
        left = _chord_notes([base, base + 12], chord, bar)
        if last:
            hold(measure.right, start, length, total, right, fermata=True, roll=True, velocity=loud)
            hold(measure.left, start, length, total, left, fermata=True, velocity=loud)
            continue
        step = {"calm": length, "turn": 8, "flow": 8, "big": 4 if bpm <= 132 else 8}[mood]
        at = start
        while at < start + length:
            size = min(step, start + length - at)
            hold(measure.right, at, size, total, right, velocity=loud - (.08 if at % 8 else 0))
            at += size
        low_step = 8 if mood == "big" else length
        at = start
        while at < start + length:
            size = min(low_step, start + length - at)
            hold(measure.left, at, size, total, left, velocity=loud - .05)
            at += size


def _level3(measure, bar, hands, segments, mood, bpm, last):
    total = measure.beats * BEAT
    loud = {"calm": .5, "flow": .62, "big": .82, "turn": .68}[mood]
    unit = 2 if bpm <= 148 else 4                      # в быстрой песне — четвертями
    for start, length, chord in segments:
        if not chord:
            hold(measure.right, start, length, total, [])
            hold(measure.left, start, length, total, [])
            continue
        voice = hands.voicing(chord)
        base = hands.low(chord)
        third = next((t for t in chord.tones if t in (3, 4, 5, 2)), 7)
        fifth = next((t for t in chord.tones if t in (6, 7, 8)), 7)
        measure.pedal.append(start)
        if last:
            top = voice + [voice[0] + 12]
            hold(measure.right, start, length, total, _chord_notes(top, chord, bar),
                 roll=True, fermata=True, velocity=.6)
            hold(measure.left, start, length, total,
                 _chord_notes([base, base + fifth, base + 12], chord, bar),
                 roll=True, fermata=True, velocity=.55)
            continue
        # левая: ломаная фигура 1-5-8-10, характер зависит от раздела
        up = [base, base + fifth, base + 12, base + 12 + third]
        if mood == "calm":
            hold(measure.left, start, length, total,
                 _chord_notes([base, base + fifth], chord, bar), roll=True, velocity=loud)
        else:
            shape = {"flow": [up[0], up[1], up[2], up[1]], "big": [up[0], up[1], up[2], up[3], up[2], up[1]],
                     "turn": [up[0], up[2], up[1], up[2]]}[mood]
            step = unit if mood == "big" else max(unit, 4 if mood == "flow" else unit)
            at, n = start, 0
            while at < start + length:
                size = min(step, start + length - at)
                hold(measure.left, at, size, total,
                     _chord_notes([shape[n % len(shape)]], chord, bar),
                     velocity=loud - (0 if n % len(shape) == 0 else .14))
                at, n = at + size, n + 1
        # правая: арпеджио по обращению; в припеве сильная доля берётся аккордом
        ladder = voice + [voice[0] + 12]
        if mood == "calm":
            order, step = list(range(len(ladder))) + [len(ladder) - 2], max(unit, 4)
        elif mood == "turn":
            order, step = [len(ladder) - 1, 1, 2, 0, 1, 2], unit
        elif mood == "big":
            order, step = [None, 1, 2, len(ladder) - 1, 2, 1, 2, len(ladder) - 1], unit
        else:
            order, step = [0, 1, 2, len(ladder) - 1, 2, 1], unit
        at, n = start, 0
        while at < start + length:
            size = min(step, start + length - at)
            pick = order[n % len(order)]
            if pick is None:
                notes = [voice[0], voice[-2], voice[0] + 12]
                notes, accent = sorted(set(notes)), loud + .05
            else:
                notes, accent = [ladder[min(pick, len(ladder) - 1)]], loud - (0 if at % 8 == 0 else .12)
            hold(measure.right, at, size, total, _chord_notes(notes, chord, bar), velocity=accent)
            at, n = at + size, n + 1


def _chords(measure, bar, hands, segments, bpm, last, repeat, pedal):
    """Октава в левой, аккорд в правой. repeat — бить аккорд по долям (в быстрой песне через долю)."""
    total = measure.beats * BEAT
    for start, length, chord in segments:
        if not chord:
            hold(measure.right, start, length, total, [])
            hold(measure.left, start, length, total, [])
            continue
        right = _chord_notes(hands.voicing(chord), chord, bar)
        base = hands.low(chord)
        left = _chord_notes([base, base + 12], chord, bar)
        if pedal:
            measure.pedal.append(start)
        hold(measure.left, start, length, total, left, velocity=.56, fermata=last)
        step = length if last or not repeat else BEAT if bpm <= 150 else BEAT * 2
        at = start
        while at < start + length:
            size = min(step, start + length - at)
            hold(measure.right, at, size, total, right, fermata=last,
                 velocity=.64 if at == start else .52)
            at += size


def arrange(result, level, repeat=True, pedal=True, net="fast", full=False):
    """Разбор песни → Score выбранного уровня."""
    bars, fixed = harmony.grid(result)
    bpm = int(float(result["bpm"]["val"]))
    size = int(result.get("size") or 4)
    # пустые такты по краям (тишина) в нотах не нужны
    while bars and not any(bars[0].chords):
        title = bars[0].section
        bars.pop(0)
        if bars and not bars[0].section:
            bars[0].section = title
    while bars and not any(bars[-1].chords):
        bars.pop()
    simplify = (lambda c: c.triad()) if level == 1 else (lambda c: c)
    hands, out, mood = Hands(level), [], "flow"
    previous = None
    for n, bar in enumerate(bars):
        if bar.section:
            mood = role(bar.section)
        measure = Measure(n + 1, bar.beats, bar.signs, bar.minor, section=bar.section,
                          pickup=n == 0 and bar.beats < size)
        segments = spans(bar, simplify, most=1 if level == 1 else 0)
        for start, _, chord in segments:
            if chord and (chord != previous or start == 0 and (bar.section or n % 4 == 0)):
                measure.symbols.append((start, chord))
            previous = chord or previous
        if level == 3 and bar.section:
            measure.dynamic = {"calm": "p", "flow": "mp", "big": "f", "turn": "mf"}[mood]
        last = n == len(bars) - 1
        if last:
            chord = next((c for _, _, c in segments if c), None)
            segments = [(0, bar.beats * BEAT, chord)]
        if level == 1:
            _level1(measure, bar, hands, segments, last)
        elif level == 2:
            _level2(measure, bar, hands, segments, mood, bpm, last)
        elif level == 3:
            _level3(measure, bar, hands, segments, mood, bpm, last)
        elif level == 5:
            _chords(measure, bar, hands, segments, bpm, last, repeat, pedal)
        out.append(measure)
    unit = BEAT
    if level == 4:
        from . import detail, record
        heard = result.get("heard_piano" if net == "piano" else "heard") or {}
        if full:
            detail.write(out, bars, heard, result["beats"])
            unit = detail.TICKS
        else:
            record.write(out, bars, heard)
    if out and out[0].pickup:
        for m in out:
            m.number -= 1
    return Score(level, bpm, size, out, fixed, hall=level == 5 and pedal, unit=unit)
