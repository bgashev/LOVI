"""«Аккомпанемент»: фортепианное сопровождение по найденным аккордам, без услышанных нот.

Фактура зависит от раздела песни и внутри раздела не скачет:
  вступление и финал — бас и квинта половинами, аккорд перебором (волной);
  куплет             — левая ведёт арпеджио 1-5-8-5 (во второй раз шире, до децимы), правая держит;
  припев             — левая октавами с подхватом, правая ритмом 3+3+2 (во второй раз по долям);
  бридж и проигрыш   — бас тянется, правая раскладывает аккорд вверх.
В конце каждого четвёртого такта перед сменой гармонии правая поднимается к следующему аккорду.
Время в шестнадцатых (доля = 4)."""
from .arrange import BEAT, Hands, _chord_notes, hold

CALM = ("вступ", "финал", "конц")
BRIDGE = ("бридж", "проигр", "соло")
FAST, SLOW_ENOUGH = 140, 152     # быстрее — восьмые в левой становятся четвертями


def mood(title):
    """Название раздела → вид фактуры."""
    text = (title or "").lower()
    if any(word in text for word in CALM):
        return "calm"
    if any(word in text for word in BRIDGE):
        return "bridge"
    return "chorus" if "припев" in text else "verse"


def bass_tones(chord, base, ceiling):
    """Ступени левой руки над басом: квинта, октава и верх (децима), всё ниже правой руки."""
    above = sorted({base + ((chord.root + t - base) % 12 or 12) for t in chord.tones})
    fifth_class = (chord.root + (chord.tones[2] if len(chord.tones) > 2 else chord.tones[-1])) % 12
    fifth = next((m for m in above if m % 12 == fifth_class), above[-1])
    if fifth - base < 5:
        fifth += 12
    octave = base + 12
    third = (chord.root + chord.tones[1]) % 12
    tenth = octave + ((third - octave) % 12 or 12)
    fifth = fifth if fifth < ceiling else fifth - 12 if fifth - 12 > base else base
    octave = octave if octave < ceiling else fifth
    return fifth, octave, tenth if tenth < ceiling else octave


class Player:
    def __init__(self, bpm):
        self.hands = Hands(5)
        self.bpm = bpm
        self.times = {}          # вид фактуры → сколько таких разделов уже было
        self.kind, self.turn = "verse", 0

    def section(self, title):
        self.kind = mood(title)
        self.turn = self.times.get(self.kind, 0)
        self.times[self.kind] = self.turn + 1

    def cell(self, measure, chord, start, length, fill):
        """Одна гармония внутри такта: пишет обе руки."""
        total = measure.beats * BEAT
        high = self.hands.voicing(chord)
        base = self.hands.low(chord)
        fifth, octave, tenth = bass_tones(chord, base, min(high))
        measure.pedal.append(start)

        def put(line, at, size, midis, loud, **extra):
            size = min(size, start + length - at)
            if size > 0:
                hold(line, at, size, total, _chord_notes(midis, chord, measure), velocity=loud, **extra)

        def run(line, pattern, step, loud, accent):
            for n, at in enumerate(range(start, start + length, step)):
                put(line, at, step, pattern[n % len(pattern)], accent if n == 0 else loud)

        def rhythm(line, sizes, midis, loud, accent):
            at, n = start, 0
            while at < start + length:
                size = sizes[n % len(sizes)]
                put(line, at, size, midis, accent if n == 0 else loud)
                at, n = at + size, n + 1

        step = 4 if self.bpm > FAST else 2
        second = self.turn % 2 == 1
        if self.kind == "calm":
            run(measure.left, [[base], [fifth]], 8, .46, .52)
            put(measure.right, start, length, high, .5, roll=True)
        elif self.kind == "verse":
            wave = [[base], [fifth], [octave], [tenth], [octave], [fifth]] if second else \
                [[base], [fifth], [octave], [fifth]]
            run(measure.left, wave, step, .42, .55)
            if second and length >= 2 * BEAT:          # второй куплет: правая дышит со второй доли
                put(measure.right, start, BEAT, [high[-1]], .5)
                put(measure.right, start + BEAT, length - BEAT, high[:-1] or high, .46)
            else:
                put(measure.right, start, length, high, .5)
        elif self.kind == "bridge":
            put(measure.left, start, length, [base, fifth] if fifth > base else [base], .46)
            climb = [*high, high[0] + 12]
            for n, midi in enumerate(climb):
                at = start + n * 2
                last = n == len(climb) - 1
                if at < start + length:
                    put(measure.right, at, length - n * 2 if last else 2, [midi], .44 + n * .03)
        else:                                          # припев
            pair = [base, octave] if octave == base + 12 else [base]
            rhythm(measure.left, (6, 2, 8), pair, .56, .68)
            rhythm(measure.right, (BEAT,) if second or self.bpm > SLOW_ENOUGH else (6, 6, 4), high, .56, .68)
        if fill:
            self.lead_in(measure, chord, high, start, length)

    def lead_in(self, measure, chord, high, start, length):
        """Последнюю долю правая проходит по тонам аккорда вверх — подводит к следующему."""
        end = start + length
        cut = end - BEAT
        kept = [n for n in measure.right if n.start + n.length <= cut]
        over = [n for n in measure.right if n.start < cut < n.start + n.length]
        measure.right[:] = kept
        total = measure.beats * BEAT
        for note in over:                              # ноту через границу укорачиваем
            hold(measure.right, note.start, cut - note.start, total, note.pitches, velocity=note.velocity)
        for n, midi in enumerate((high[-2], high[-1])):
            hold(measure.right, cut + n * 2, 2, total, _chord_notes([midi + 0], chord, measure),
                 velocity=.5 + n * .08)


def write(measures, segments, bpm):
    """measures — пустые такты, segments — [(начало, длина, Chord|None)] каждого."""
    player = Player(bpm)
    player.section(measures[0].section if measures else "")
    chords = [[c for _, _, c in s if c] for s in segments]
    since = 0
    for n, (measure, parts) in enumerate(zip(measures, segments)):
        if n and measure.section:
            player.section(measure.section)
            since = 0
        since += 1
        total = measure.beats * BEAT
        last = n == len(measures) - 1
        if last:
            chord = chords[n][0] if chords[n] else None
            if not chord:
                hold(measure.right, 0, total, total, [])
                hold(measure.left, 0, total, total, [])
                continue
            high, base = player.hands.voicing(chord), player.hands.low(chord)
            fifth, octave, _ = bass_tones(chord, base, min(high))
            measure.pedal.append(0)
            hold(measure.left, 0, total, total, _chord_notes(sorted({base, fifth, octave}), chord, measure),
                 velocity=.5, fermata=True, roll=True)
            hold(measure.right, 0, total, total, _chord_notes(high, chord, measure),
                 velocity=.56, fermata=True, roll=True)
            continue
        turns = bool(chords[n + 1]) and bool(chords[n]) and chords[n + 1][0] != chords[n][-1]
        for spot, (start, length, chord) in enumerate(parts):
            if not chord:
                hold(measure.right, start, length, total, [])
                hold(measure.left, start, length, total, [])
                continue
            fill = (since % 4 == 0 and turns and spot == len(parts) - 1 and length >= 2 * BEAT
                    and player.kind in ("verse", "chorus"))
            player.cell(measure, chord, start, length, fill)
