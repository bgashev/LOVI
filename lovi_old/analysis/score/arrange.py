"""Ноты для фортепиано, два вида.

5 «Аккорды»        — левая берёт октаву, правая аккорд: проверенная гармония без украшений.
6 «Аккомпанемент»  — живое сопровождение по тем же аккордам, фактура по разделам (accomp.py).

Виды 1 и 4 (ноты, услышанные нейросетью: record.py, detail.py) из программы убраны — получалось плохо.
Уровень 4 ещё пишет MIDI «как в записи» по просьбе в LOVI AI.

Время внутри такта — в шестнадцатых (доля = 4)."""
from dataclasses import dataclass, field

from . import lead, harmony, spelling

BEAT = 4
LEVELS = {6: "Аккомпанемент", 5: "Аккорды"}
HEARS = (1, 4)          # этим видам нужны ноты, услышанные в записи


def level_of(value, default=6):
    """Вид нот из настроек и старых разговоров: всё убранное теперь «Аккомпанемент»."""
    try:
        value = int(value)
    except (TypeError, ValueError):
        return default
    return value if value in LEVELS else default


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
    hidden: bool = False      # пауза второго голоса: место занимает, но не печатается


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
    right2: list = field(default_factory=list)    # второй голос руки; пусто — его в такте нет
    left2: list = field(default_factory=list)
    pedal: list = field(default_factory=list)     # позиции, где педаль берётся заново
    dynamic: str = ""
    pickup: bool = False
    tempo: list = field(default_factory=list)     # [(доля, вид, темп)] — см. tempo.py
    spans: list = field(default_factory=list)     # сколько секунд длилась каждая доля в записи

    @property
    def lines(self):
        """Все голоса такта; место в списке у голоса постоянное."""
        return self.left, self.right, self.left2, self.right2


@dataclass
class Score:
    level: int
    bpm: int
    size: int
    measures: list
    fixed: int = 0
    hall: int = 0             # педаль: 0 нет, 1 до доли, 2 до двух, 3 до смены гармонии
    unit: int = BEAT          # во скольких долях времени записан удар
    compound: bool = False    # удар — четверть с точкой: 6/8, 9/8, 12/8
    swing: bool = False       # восьмые записаны ровно, играются «длинная-короткая»
    live: bool = False        # прослушивание дышит вместе с записью
    begin: float = 0.0        # с какой секунды записи начинаются ноты
    origins: dict = field(default_factory=dict)   # (тик, midi) → услышанная нота: по ней нота правится
    harmony: list = field(default_factory=list)    # [(тик, такт, Chord, Key)] — смены аккордов (lead.py)
    strings: list = field(default_factory=list)    # [strings.Part] — партии струнных, если их просили

    def notes(self):
        """[(такт, голос, место, тик от начала, длина с лигами, [midi], [id на листе])] — каждая нота один раз."""
        out, offset = [], 0
        for index, m in enumerate(self.measures):
            for line, notes in enumerate(m.lines):
                for spot, note in enumerate(notes):
                    if note.pitches and not note.tie_from:
                        parts = self.chain(index, line, spot)
                        out.append((index, line, spot, offset + note.start,
                                    sum(self.measures[i].lines[line][k].length for i, k in parts),
                                    [p[0] for p in note.pitches],
                                    [[name(i, line, k, n) for i, k in parts] for n in range(len(note.pitches))]))
            offset += m.beats * self.unit
        return out

    def chain(self, index, line, spot):
        """Нота и всё, что привязано к ней лигами, в том числе за тактовой чертой: [(такт, место)]."""
        notes = self.measures[index].lines[line]
        pitches, parts = notes[spot].pitches, [(index, spot)]
        while notes[spot].tie_to:
            spot += 1
            if spot >= len(notes):
                index, spot = index + 1, 0
                if index >= len(self.measures) or not self.measures[index].lines[line]:
                    break
                notes = self.measures[index].lines[line]
            if not notes[spot].tie_from or notes[spot].pitches != pitches:
                break
            parts.append((index, spot))
        return parts


def name(measure, line, spot, pitch):
    """Имя головки ноты на листе."""
    return f"n{measure}-{line}-{spot}-{pitch}"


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
            # длинная нота не на долю: сперва дотянуть до доли, а не вести гирлянду лиг
            if size == 4 and (at % 2 or (at % BEAT and left > 4)):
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
        self.path, self.at = [], -1      # план голосов на всю песню: [(аккорд, ноты, бас, приметы)]

    def follow(self, line, above=None, high=False):
        """Обращения подбираются сразу на всю последовательность (lovi/theory/voices.py)."""
        notes = lead.plan(line, self, above, high)
        self.bass = None
        self.path = [(item[2], high, self.low(item[2]), lead.facts(line, n))
                     for n, (item, high) in enumerate(zip(line, notes))]

    def find(self, chord, move=False):
        """Место аккорда в плане: нынешний или следующий."""
        for spot in (self.at, self.at + 1, self.at - 1, self.at - 2):
            if 0 <= spot < len(self.path) and self.path[spot][0] == chord:
                if move:
                    self.at = spot
                return self.path[spot]
        return None

    def voicing(self, chord):
        """Midi-высоты аккорда для правой руки: обращение по плану, а без него — ближайшее к прошлому."""
        found = self.find(chord, True)
        if found:
            return list(found[1])
        tones = list(chord.tones)
        if self.level == 1:
            tones = tones[:3]
        elif self.level == 5:
            tones = tones[:4]
        elif len(tones) > 3:
            # квинта — самый «лишний» тон; основной тон и так в басу
            tones = tones[1:] if len(tones) == 4 else [tones[1], tones[3], tones[4]]
        classes = [(chord.root + t) % 12 for t in tones]
        low, high, centre = {1: (60, 79, 66), 5: (58, 79, 66)}[self.level]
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
        found = self.find(chord)
        if found:
            return found[2]
        low, high = {1: (43, 54), 5: (36, 47)}[self.level]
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


def arrange(result, level, repeat=False, pedal=True, net="fast", full=None, live=True, flair=3, style="pop",
            band=None):
    """Разбор песни → Score выбранного вида. full — все услышанные ноты; None — решить самим:
    соло рояля пишем целиком, песню с голосом — так, чтобы её можно было сыграть."""
    from . import styles
    level = level if level in HEARS else level_of(level)
    style = styles.style_of(style) if level == 6 else "pop"
    bars, fixed = harmony.grid(result)
    bpm = int(float(result["bpm"]["val"]))
    size = int(result.get("size") or 4)
    # пустые такты по краям (тишина) в нотах не нужны
    harmony.trim_noise(bars)
    while bars and not any(bars[0].chords):
        title = bars[0].section
        bars.pop(0)
        if bars and not bars[0].section:
            bars[0].section = title
    while bars and not any(bars[-1].chords):
        bars.pop()
    # начало срезано вместе с «Куплетом 1» — нумерация идёт заново
    named = {}
    for bar in bars:
        head, _, tail = bar.section.rpartition(" ")
        if head and tail.isdigit():
            named[head] = named.get(head, 0) + 1
            bar.section = f"{head} {named[head]}"
    simplify = (lambda c: c.triad()) if level == 1 else (lambda c: c)
    hands, out, written = Hands(level if level == 1 else 5), [], []
    previous = None
    if level == 5:
        hands.follow(lead.harmony(bars, [spans(bar, simplify, most=0) for bar in bars]),
                     lambda chord, bass: bass + 12)
    dressed = styles.colour(bars, [spans(bar, simplify, most=1 if level == 1 else 0) for bar in bars], style, flair)
    if level == 6 and bars:
        from . import wealth
        dressed = wealth.enrich([Measure(n + 1, b.beats, b.signs, b.minor, section=b.section) for n, b in enumerate(bars)], dressed, style, flair)
    for n, bar in enumerate(bars):
        measure = Measure(n + 1, bar.beats, bar.signs, bar.minor, section=bar.section,
                          pickup=n == 0 and bar.beats < size)
        segments = dressed[n]
        for start, _, chord in segments:
            if chord and (chord != previous or start == 0 and (bar.section or n % 4 == 0)):
                measure.symbols.append((start, chord))
            previous = chord or previous
        last = n == len(bars) - 1
        if last:
            chord = next((c for _, _, c in segments if c), None)
            segments = [(0, bar.beats * BEAT, chord)]
        if level == 1:
            _level1(measure, bar, hands, segments, last)
        elif level == 5:
            _chords(measure, bar, hands, segments, bpm, last, repeat, pedal)
        out.append(measure)
        written.append(segments)
    if level == 6 and out:
        from . import accomp
        accomp.write(out, written, bpm, flair, style)
    elif level == 5 and out:
        from . import accomp
        accomp.express(out, accomp.places_of(out))
    if level == 6 and out:
        if not pedal:
            for measure in out:
                measure.pedal.clear()
    unit, mood, origins = BEAT, "", {}
    if level in HEARS:
        from . import detail, record
        from ..transcribe import slot
        heard = result.get(slot(net)) or {}
    if level == 1 and (heard.get("voice") or heard.get("back")):
        record.easy(out, bars, heard, result["beats"])
    if level == 4:
        if full is None:
            full = not heard.get("voice")
        if full:
            mood = detail.write(out, bars, heard, result["beats"], origins)
            unit = detail.TICKS
        else:
            record.write(out, bars, heard, result["beats"])
    if out and out[0].pickup:
        for m in out:
            m.number -= 1
    if bars:
        from . import tempo
        spans_of = tempo.lengths(bars, result["beats"])
        found = tempo.marks(spans_of, bpm) if level == 4 else {}
        for n, (measure, lengths) in enumerate(zip(out, spans_of)):
            measure.spans, measure.tempo = lengths, found.get(n, [])
    hall = min(3 if pedal is True else int(pedal), styles.PEDAL.get(style, 3)) if level in (5, 6) else 0
    score = Score(level, bpm, size, out, fixed, hall=hall, unit=unit,
                 compound=mood == "compound", swing=mood == "swing" or styles.swings(style, bpm), live=live and level == 4,
                 begin=bars[0].start if bars else 0.0, origins=origins,
                 harmony=lead.harmony(out, written, unit))
    # в джазе и роке параллельные ходы — часть языка, их не правим
    if level in (5, 6) and style in ("pop", "classic"):
        lead.polish(score)
    if band and level in (5, 6):
        from . import strings
        score.strings = strings.write(score, band, style, flair)
    return score
