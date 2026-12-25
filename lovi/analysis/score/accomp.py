"""«Аккомпанемент»: фортепианное сопровождение по найденным аккордам, без услышанных нот.

Фактура зависит от раздела песни и внутри раздела не скачет:
  вступление и финал — бас и квинта половинами, аккорд перебором (волной);
  куплет             — левая раскладывает 1-5-10-5 и 1-5-8-10 по очереди (во второй раз ещё шире,
                       со второй ступенью лада), в правой по тактам двигается один голос;
  припев             — левая октавами с подхватом (во второй раз арпеджио), правая четвертью с точкой
                       (во второй раз по долям);
  бридж и проигрыш   — бас тянется, правая раскладывает аккорд вверх.
В конце каждого четвёртого такта перед сменой гармонии правая поднимается к следующему аккорду.
Креативность: 1 — ровные доли без украшений; 2 — описанное выше; 3–5 — у правой своя мелодическая
линия, левая шире, на 4 и 5 подводка к припеву (bold.py).
Громкость не зависит от уровня: её раскладывает express() по разделам, фразам и долям.
Время в шестнадцатых (доля = 4)."""
from . import lead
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
    if (chord.root + 2) % 12 not in scale(signs) or max(high) % 12 == chord.root:
        return None         # двигается внутренний голос: верх ведёт мелодию по плану
    out = [m + 2 if m % 12 == chord.root else m for m in high]
    return sorted(set(out)) if out != high else None


class Player:
    def __init__(self, bpm, flair=2, style="pop"):
        self.hands = Hands(5)
        self.bpm, self.flair, self.style = bpm, flair, style
        self.comped, self.three = None, False      # прошлый аккорд правой и счёт на три (styles.py)
        self.times = {}          # вид фактуры → сколько таких разделов уже было
        self.kind, self.turn = "verse", 0
        self.voice = None        # последняя нота мелодической линии (bold.py)
        self.frame = None        # (бас, место в плане) прошлой гармонии
        self.final = False       # идёт последний припев: мелодия октавами
        self.stop = False        # следующий такт — последний припев: перед ним тишина в басу
        self.fresh = False       # песня только начинается: первые такты куплета почти пустые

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
            sizes = (BEAT,) if second or self.bpm > SLOW_ENOUGH else (6, 2, 4, 4)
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


def write(measures, segments, bpm, flair=2, style="pop"):
    """measures — пустые такты, segments — [(начало, длина, Chord|None)] каждого."""
    from . import bold, styles
    player = Player(bpm, flair, style)
    player.hands.follow(lead.harmony(measures, segments), lambda chord, base: bass_tones(chord, base, 127)[2], True)
    player.section(measures[0].section if measures else "")
    kinds = [mood(m.section) if m.section or not n else None for n, m in enumerate(measures)]
    choruses = [n for n, kind in enumerate(kinds) if kind == "chorus"]
    verse = next((n for n, kind in enumerate(kinds) if kind == "verse"), -1)
    chords = [[c for _, _, c in s if c] for s in segments]
    since, places = 0, []
    for n, (measure, parts) in enumerate(zip(measures, segments)):
        if n and measure.section:
            player.section(measure.section)
            since = 0
        if kinds[n]:
            player.final = len(choruses) > 1 and n == choruses[-1]
        player.fresh = verse >= 0 and verse <= n < verse + 4 and not any(verse > c for c in choruses)
        player.stop = len(choruses) > 1 and n + 1 == choruses[-1]
        since += 1
        places.append((player.kind, player.turn, since - 1))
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
        if flair >= 3 or style != "pop":
            opens = bool(measures[n + 1].section) and mood(measures[n + 1].section) == "chorus"
            (bold if style == "pop" else styles).write_bar(player, measure, parts, since - 1, min(flair, 5),
                           chords[n + 1][0] if chords[n + 1] else None, opens)
            continue
        for spot, (start, length, chord) in enumerate(parts):
            if not chord:
                hold(measure.right, start, length, total, [])
                hold(measure.left, start, length, total, [])
                continue
            fill = (since % 4 == 0 and turns and spot == len(parts) - 1 and length >= 2 * BEAT
                    and player.kind in ("verse", "chorus"))
            if flair == 1:
                player.simple(measure, chord, start, length)
            else:
                player.cell(measure, chord, start, length, fill, since)
    express(measures, places, styles.SOFT.get(style, (1.0, 0)))


# --- громкость ----------------------------------------------------------------------------
LEVEL = {"calm": .36, "verse": .47, "bridge": .42, "chorus": .68}
MARKS = ((.40, "p"), (.50, "mp"), (.62, "mf"), (.74, "f"), (9, "ff"))


def places_of(measures):
    """[(вид, который раз, номер такта в разделе)] — для нот, написанных не здесь."""
    out, times, kind, turn, since = [], {}, "verse", 0, 0
    for n, measure in enumerate(measures):
        if measure.section or n == 0:
            kind, since = mood(measure.section), 0
            turn = times.get(kind, 0)
            times[kind] = turn + 1
        out.append((kind, turn, since))
        since += 1
    return out


def express(measures, places, manner=(1.0, 0)):
    """Нюансы: уровень раздела, дуга фразы, подъём к припеву, угасание в конце, вес долей.

    Сила, с которой ноту написали, остаётся разницей голосов внутри руки (.5 — середина).
    manner — насколько стиль сжимает перепады и насколько он громче или тише."""
    ends = [n for n in range(len(places)) if n + 1 == len(places) or places[n + 1][2] == 0]
    shown = ""
    for n, (measure, (kind, turn, since)) in enumerate(zip(measures, places)):
        end = next(e for e in ends if e >= n)
        size, left = end - (n - since) + 1, end - n
        level = (LEVEL[kind] + min(turn, 2) * .035) * manner[0] + manner[1]
        ahead = places[end + 1][0] if end + 1 < len(places) else ""
        slope, word = 0.0, ""                   # как меняется громкость за такт
        if kind == "bridge":                    # бридж растёт целиком
            slope = .22 / size
            level += slope * since
        elif ahead == "chorus" and kind != "chorus" and left < 2:
            slope = .07
            level += slope * (1 - left)
            word = "cresc." if left == min(1, size - 1) else ""
        elif not ahead and kind == "calm":      # песня уходит
            slope = -.10 / size
            level += slope * since
            word = "dim." if since == 1 else ""
        else:                                   # дуга фразы из четырёх тактов
            level += (0.0, .02, .035, -.015)[since % 4]
        if since == 0:
            sign = next(name for edge, name in MARKS if level < edge)
            measure.dynamic = sign if sign != shown else ""
            shown = sign
        elif word:
            measure.dynamic, shown = word, ""
        total = measure.beats * BEAT
        for hand, line in ((0, measure.right), (1, measure.left)):
            for spot, note in enumerate(line):
                if note.tie_from and spot:
                    note.velocity = line[spot - 1].velocity
                    continue
                beat = .035 if note.start == 0 else .012 if note.start == total // 2 else \
                    0.0 if note.start % BEAT == 0 else -.03
                alive = ((n * 7 + note.start * 5 + hand * 3) % 11 - 5) * .003     # не под линейку
                loud = level + slope * note.start / total + (note.velocity - .5) * .75 + beat + alive
                note.velocity = round(min(.95, max(.16, loud - (.07 if hand else 0))), 3)
