"""«Аккомпанемент»: фортепианное сопровождение по найденным аккордам, без услышанных нот.

Фактура зависит от раздела песни и внутри раздела не скачет:
  вступление и финал — бас и квинта половинами, аккорд перебором (волной);
  куплет             — левая раскладывает 1-5-10-5 и 1-5-8-10 по очереди (во второй раз ещё шире,
                       со второй ступенью лада), в правой по тактам двигается один голос;
  припев             — левая октавами с подхватом (во второй раз арпеджио), правая ритмом 3+3+2
                       (во второй раз по долям);
  бридж и проигрыш   — бас тянется, правая раскладывает аккорд вверх.
В конце каждого четвёртого такта перед сменой гармонии правая поднимается к следующему аккорду.
Фантазия: 1 «Просто» — ровные доли без украшений; 2 «Живо» — описанное выше; 3 «Смело» — фактура
меняется по тактам (bold.py): задержания, подходы баса, синкопы, пробежка перед припевом.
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


def lift(high, floor):
    """Обращения вверх, пока весь аккорд правой не окажется выше floor."""
    high = sorted(high)
    while high[0] <= floor:
        high = sorted(high[1:] + [high[0] + 12])
    return high


def scale(signs):
    """Ступени лада по знакам при ключе (мажор и параллельный натуральный минор)."""
    return {(7 * signs + step) % 12 for step in (0, 2, 4, 5, 7, 9, 11)}


def added(chord, signs, octave):
    """Вторая ступень над басом-тоникой аккорда, если она принадлежит ладу; иначе None."""
    if octave % 12 != chord.root or (chord.root + 2) % 12 not in scale(signs):
        return None
    return octave + 2


def moved(chord, high, signs):
    """Тот же аккорд, где тоника заменена на вторую ступень (add2 без диссонанса с ладом)."""
    if (chord.root + 2) % 12 not in scale(signs):
        return None
    out = [m + 2 if m % 12 == chord.root else m for m in high]
    return sorted(set(out)) if out != high else None


class Player:
    def __init__(self, bpm, flair=2):
        self.hands = Hands(5)
        self.bpm, self.flair = bpm, flair
        self.times = {}          # вид фактуры → сколько таких разделов уже было
        self.kind, self.turn = "verse", 0

    def section(self, title):
        self.kind = mood(title)
        self.turn = self.times.get(self.kind, 0)
        self.times[self.kind] = self.turn + 1

    def cell(self, measure, chord, start, length, fill, bar=0):
        """Одна гармония внутри такта: пишет обе руки. bar — номер такта внутри раздела."""
        total = measure.beats * BEAT
        base = self.hands.low(chord)
        fifth, octave, tenth = bass_tones(chord, base, 127)
        # левая раскладывается до децимы, поэтому правую при нужде поднимаем обращением
        high = lift(self.hands.voicing(chord), octave if self.kind in ("bridge", "chorus") else tenth)
        ninth = added(chord, measure.signs, octave)          # вторая ступень, только если она в ладу
        measure.pedal.append(start)

        def put(line, at, size, midis, loud, **extra):
            size = min(size, start + length - at)
            if size > 0:
                hold(line, at, size, total, _chord_notes(midis, chord, measure), velocity=loud, **extra)

        def run(line, pattern, step, loud, accent):
            for n, at in enumerate(range(start, start + length, step)):
                put(line, at, step, [pattern[n % len(pattern)]], accent if n == 0 else loud)

        def rhythm(line, cells, loud, accent):
            at, n = start, 0
            while at < start + length:
                size, midis = cells[n % len(cells)]
                put(line, at, size, midis, accent if n == 0 else loud)
                at, n = at + size, n + 1

        step = 4 if self.bpm > FAST else 2
        second = self.turn % 2 == 1
        colour = ninth or octave
        if self.kind == "calm":
            run(measure.left, [base, fifth, octave, tenth], BEAT, .44, .52)
            put(measure.right, start, length, high, .48, roll=True)
        elif self.kind == "verse":
            if second:          # второй куплет: волна шире, через вторую ступень
                wave = [base, fifth, octave, colour, tenth, colour, octave, fifth]
            elif bar % 2:       # нечётный такт — до-соль-ми-соль, чётный — вверх и обратно
                wave = [base, fifth, octave, tenth, octave, fifth, octave, fifth]
            else:
                wave = [base, fifth, tenth, fifth]
            run(measure.left, wave, step, .42, .55)
            moving = moved(chord, high, measure.signs)
            if second and length >= 2 * BEAT:          # правая дышит со второй доли
                put(measure.right, start, BEAT, [high[-1]], .5)
                put(measure.right, start + BEAT, length - BEAT, high[:-1] or high, .46)
            elif bar % 2 == 0 and length >= 4 * BEAT and moving:
                half = length // 2                     # подвижный голос: ступень уходит во вторую
                put(measure.right, start, half, high, .5)
                put(measure.right, start + half, length - half, moving, .46)
            else:
                put(measure.right, start, length, high, .5)
        elif self.kind == "bridge":
            put(measure.left, start, length, [base, fifth], .46)
            climb = [*high, high[0] + 12, high[1] + 12]
            for n, midi in enumerate(climb):
                at = start + n * 2
                if at < start + length:
                    last = n == len(climb) - 1
                    put(measure.right, at, length - n * 2 if last else 2, [midi], .42 + n * .03)
        else:                                          # припев
            pair = [base, octave]
            if second:
                run(measure.left, [base, fifth, octave, fifth, tenth, fifth, octave, fifth], step, .52, .68)
            else:
                rhythm(measure.left, [(6, pair), (2, [fifth]), (4, pair), (2, [fifth]), (2, [octave])], .54, .68)
            sizes = (BEAT,) if second or self.bpm > SLOW_ENOUGH else (6, 6, 4)
            moving = moved(chord, high, measure.signs)
            cells = [(size, high) for size in sizes]
            if bar % 2 == 0 and moving:                # каждый второй такт последний удар — с подвижным голосом
                cells = cells if len(cells) > 1 else cells * 4
                cells[-1] = (cells[-1][0], moving)
            rhythm(measure.right, cells, .56, .68)
        if fill:
            self.lead_in(measure, chord, high, start, length)

    def simple(self, measure, chord, start, length):
        """«Просто»: левая по долям, правая держит аккорд (в припеве — берёт на каждую долю)."""
        total = measure.beats * BEAT
        base = self.hands.low(chord)
        fifth, octave, _ = bass_tones(chord, base, 127)
        high = lift(self.hands.voicing(chord), octave)
        measure.pedal.append(start)

        def cells(line, pattern, loud):
            at, n = start, 0
            while at < start + length:
                size, midis = pattern[n % len(pattern)]
                size = min(size, start + length - at)
                hold(line, at, size, total, _chord_notes(midis, chord, measure),
                     velocity=loud + (.08 if n == 0 else 0))
                at, n = at + size, n + 1

        if self.kind == "chorus":
            cells(measure.left, [(2 * BEAT, [base, octave])], .56)
            cells(measure.right, [(BEAT, high)], .56)
        elif self.kind == "verse":
            cells(measure.left, [(BEAT, [base]), (BEAT, [fifth]), (BEAT, [octave]), (BEAT, [fifth])], .44)
            cells(measure.right, [(length, high)], .48)
        else:
            cells(measure.left, [(2 * BEAT, [base]), (2 * BEAT, [fifth])], .44)
            cells(measure.right, [(length, high)], .46)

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


def write(measures, segments, bpm, flair=2):
    """measures — пустые такты, segments — [(начало, длина, Chord|None)] каждого."""
    from . import bold
    player = Player(bpm, flair)
    player.titles = [m.section for m in measures]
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
            if flair == 1:
                player.simple(measure, chord, start, length)
            elif flair == 3:
                ahead = parts[spot + 1][2] if spot + 1 < len(parts) else \
                    chords[n + 1][0] if chords[n + 1] else None
                opens = spot == len(parts) - 1 and mood(measures[n + 1].section) == "chorus" \
                    and bool(measures[n + 1].section)
                bold.cell(player, measure, chord, start, length, since - 1, ahead, opens)
            else:
                player.cell(measure, chord, start, length, fill, since)
