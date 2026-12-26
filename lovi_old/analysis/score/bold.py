"""Креативность 3–5: у правой руки своя мелодическая линия, у левой широкое арпеджио.

Линия строится так: ритм такта берётся из мотива раздела (мотив повторяется каждые четыре такта,
поэтому слышен как мысль), опорные ноты — тоны аккорда ближе к дуге фразы, слабые — проходящие
и соседние ступени лада. Под длинной нотой правая тихо раскладывает аккорд.
Чем выше уровень, тем подвижнее линия и богаче левая. Ритмы только из восьмых, четвертей и четверти
с точкой: рисунок 3+3+2 на слух путается с триолями."""
from ...theory.voices import hidden, parallel
from .accomp import added, bass_tones, scale
from .arrange import BEAT, _chord_notes, hold

RHYTHM = {      # вид → уровень → четыре такта мотива, длины в шестнадцатых
    "calm": {3: ((16,), (8, 8), (16,), (8, 8)),
             4: ((8, 8), (8, 4, 4), (8, 8), (12, 4)),
             5: ((8, 4, 4), (6, 2, 8), (8, 4, 4), (12, 4))},
    "verse": {3: ((8, 8), (12, 4), (8, 8), (8, 4, 4)),
              4: ((6, 2, 8), (8, 4, 4), (6, 2, 8), (4, 4, 4, 2, 2)),
              5: ((6, 2, 4, 4), (4, 2, 2, 8), (6, 2, 4, 4), (4, 2, 2, 4, 2, 2))},
    "chorus": {3: ((8, 4, 4), (8, 8), (8, 4, 4), (4, 4, 4, 4)),
               4: ((6, 2, 4, 4), (8, 4, 4), (6, 2, 4, 4), (4, 4, 4, 2, 2)),
               5: ((6, 2, 4, 2, 2), (8, 4, 2, 2), (6, 2, 4, 2, 2), (4, 2, 2, 4, 2, 2))},
    "bridge": {3: ((16,), (8, 8), (8, 8), (4, 4, 4, 4)),
               4: ((8, 8), (8, 4, 4), (4, 4, 8), (4, 4, 4, 4)),
               5: ((8, 8), (6, 2, 8), (4, 4, 4, 4), (2, 2, 2, 2, 2, 2, 2, 2))},
}
CONTOUR = {     # куда тянется линия относительно середины раздела, полутоны по долям такта
    "calm": ((0, 2), (3, 0), (-2, 1), (0, -3)),
    "verse": ((-3, 0), (2, 0), (0, 4), (2, -2)),
    "chorus": ((0, 3), (5, 2), (2, 5), (7, 3)),
    "bridge": ((-6, -4), (-3, 0), (0, 3), (3, 8)),
}
MIDDLE = {"calm": 77, "verse": 73, "chorus": 78, "bridge": 74}


def ladder(chord, signs):
    """Ступени, по которым можно идти на этом аккорде: лад, исправленный под его тоны."""
    tones = {(chord.root + t) % 12 for t in chord.tones}
    strange = tones - scale(signs)
    keep = {s for s in scale(signs) if not any((s - t) % 12 in (1, 11) for t in strange)}
    return keep | tones


def step(midi, steps, way):
    """Соседняя ступень: way = 1 вверх, -1 вниз."""
    midi += way
    while midi % 12 not in steps:
        midi += way
    return midi


def clip(sizes, start, length):
    """Кусок ритма такта, попавший в [start, start + length)."""
    out, at = [], 0
    for size in sizes:
        a, b = max(at, start), min(at + size, start + length)
        if b > a:
            out.append((a, b - a))
        at += size
    if at < start + length:
        a = max(at, start)
        out.append((a, start + length - a))
    return out


def tune(player, measure, parts, bar, level, rhythm=None):
    """Линия такта: [[начало, длина, высота, аккорд]]. rhythm — мотивы другого стиля."""
    kind, signs = player.kind, measure.signs
    total = measure.beats * BEAT
    sizes = (rhythm or RHYTHM)[kind][level][bar % 4]
    first, second = CONTOUR[kind][bar % 4]
    # второй раз тот же раздел звучит чуть выше
    middle = MIDDLE[kind] + (2 if player.turn else 0) + (1 if level == 5 else 0)
    notes = []
    for start, length, chord in parts:
        if not chord:
            continue
        tones = {(chord.root + t) % 12 for t in chord.tones}
        for n, (at, size) in enumerate(clip(sizes, start, length)):
            aim = middle + first + (second - first) * at / total
            strong = n == 0 or size >= BEAT
            if strong:
                was = notes[-1] if notes else None
                before = was[2] if was else player.voice
                here = player.hands.find(chord) if n == 0 else None
                bass, old = player.hands.low(chord), player.frame
                pool = [m for m in range(67, 90) if m % 12 in tones]
                # ближе к дуге, без больших скачков и без топтания на одной ноте
                pick = min(pool, key=lambda m: abs(m - aim) + .45 * abs(m - (before or aim))
                           + (4 if m == before else 0)
                           + (manners(before, old, m, bass, here) if n == 0 else 0))
                if n == 0:
                    player.hands.voicing(chord)          # план голосов идёт вместе с мелодией
                    player.frame = (bass, player.hands.find(chord))
                notes.append([at, size, pick, chord])
            else:
                notes.append([at, size, None, chord])
    for n, note in enumerate(notes):
        if note[2] is not None:
            continue
        steps = ladder(note[3], signs)
        before = notes[n - 1][2]
        after = next((x[2] for x in notes[n + 1:] if x[2] is not None), None)
        if after is None:
            # в стилях хвост такта бывает длинным: идём парами ступеней, иначе выйдет трель
            after = before + (3 if (n % 2 if not rhythm else ((n - 1) // 2 + bar) % 2 == 0) else -3)
        way = 1 if after > before else -1
        if after == before:                 # вспомогательная ступень
            note[2] = step(before, steps, -1 if rhythm and n % 4 == 3 else 1)
        elif abs(after - before) > 7:       # далеко: через тон аккорда
            tones = {(note[3].root + t) % 12 for t in note[3].tones}
            note[2] = step(before, tones, way)
        else:                               # проходящая
            note[2] = step(before, steps, way)
        note[2] = min(91, max(65, note[2]))
        ahead = notes[n + 1] if n + 1 < len(notes) else None
        if ahead and ahead[2] is not None and ahead[3] != note[3]:      # перед сменой гармонии не ведём параллелей
            low, new = player.hands.low(note[3]), player.hands.low(ahead[3])
            if parallel(note[2], low, ahead[2], new) is not None:
                for other in (step(ahead[2], steps, 1), step(ahead[2], steps, -1), step(before, steps, -way)):
                    if 65 <= other <= 91 and parallel(other, low, ahead[2], new) is None:
                        note[2] = other
                        break
    if notes:
        player.voice = notes[-1][2]
    return notes


def manners(before, old, midi, bass, here):
    """Штраф мелодии за невежливый вход в новую гармонию: параллели с басом, брошенный вводный тон."""
    if before is None or not old:
        return 0
    low, was = old
    cost = 9 if parallel(before, low, midi, bass) is not None else 2.5 if hidden(before, low, midi, bass) else 0
    if was:
        known = was[3]
        if known["lead"] is not None and known["resolves"] and before % 12 == known["lead"]:
            cost += 0 if midi == before + 1 else 6
        if known["seventh"] is not None and before % 12 == known["seventh"]:
            cost += 0 if midi - before in (0, -1, -2) else 5
    return cost


def under(top, chord, floor, count, lead=None):
    """Тоны аккорда под верхней нотой, не ближе терции к ней и в пределах октавы."""
    tones = {(chord.root + t) % 12 for t in chord.tones}
    if lead is not None and top % 12 == lead:      # вводный тон не удваиваем
        tones.discard(lead)
    pool = [m for m in range(top - 3, max(floor, top - 13), -1) if m % 12 in tones]
    # терция и септима важнее удвоенной тоники
    third = (chord.root + chord.tones[1]) % 12
    pool.sort(key=lambda m: (m % 12 != third, m % 12 == top % 12, -m))
    return sorted(pool[:count])


def left_hand(player, chord, signs, start, length, bar, level):
    """[(длина, ноты, сила)] левой руки."""
    base = player.hands.low(chord)
    fifth, octave, tenth = bass_tones(chord, base, 127)
    ninth = added(chord, signs, octave) or octave
    twelfth = fifth + 12 if fifth + 12 <= 64 else octave
    kind, slow = player.kind, player.bpm <= 84
    size = BEAT if player.bpm > 140 else 2
    if kind == "calm":
        line = [base, fifth, tenth, octave] if bar % 2 == 0 else [base, octave, tenth, fifth]
        return [(BEAT, [m], .5) for m in line]
    if kind == "bridge":
        if level == 3:
            return [(8, [base, fifth], .5), (8, [octave], .46)]
        return [(BEAT, [base, octave] if n == 0 else [m], .5) for n, m in enumerate((base, fifth, octave, fifth))]
    if kind == "verse" and player.fresh:        # начало песни: бас и воздух, волна придёт с пятого такта
        return [(8, [base, fifth if fifth - base <= 12 else octave], .46), (8, [tenth if bar % 2 else octave], .4)]
    if kind == "verse":
        waves = {3: ([base, fifth, octave, tenth, octave, fifth, octave, fifth],
                     [base, fifth, tenth, fifth, octave, fifth, tenth, fifth]),
                 4: ([base, fifth, octave, tenth, twelfth, tenth, octave, fifth],
                     [base, fifth, ninth, tenth, octave, fifth, tenth, fifth]),
                 5: ([base, fifth, ninth, tenth, twelfth, tenth, ninth, fifth],
                     [base, fifth, octave, tenth, twelfth, tenth, ninth, octave])}
        return [(size, [m], .5) for m in waves[level][bar % 2]]
    deep = [base - 12, base] if base >= 43 and level >= 4 else [base, octave]      # припев
    if level == 3:
        return [(BEAT, deep, .6), (BEAT, [fifth], .46), (BEAT, [octave], .5), (BEAT, [fifth], .46)]
    if level == 5 and slow:         # медленная песня: шестнадцатые, волна на две октавы
        wave = [base, fifth, octave, tenth, twelfth, tenth, octave, fifth]
        return [(1, deep if n == 0 else [wave[n % 8]], .58 if n == 0 else .44) for n in range(16)]
    wave = [None, fifth, octave, tenth, octave, fifth, tenth, fifth] if level == 4 or bar % 2 else \
        [None, fifth, octave, tenth, twelfth, tenth, octave, fifth]
    return [(size, deep if m is None else [m], .6 if m is None else .46) for m in wave]


def spread(cells, length):
    out, used, n = [], 0, 0
    while used < length:
        size, midis, loud = cells[n % len(cells)]
        size = min(size, length - used)
        out.append((size, midis, loud))
        used, n = used + size, n + 1
    return out


def write_bar(player, measure, parts, bar, level, ahead, opens):
    """bar — номер такта в разделе с нуля; ahead — аккорд следующего такта; opens — дальше припев."""
    total, signs, kind = measure.beats * BEAT, measure.signs, player.kind
    line = tune(player, measure, parts, bar, level)
    quick = player.bpm > 140
    for spot, (start, length, chord) in enumerate(parts):
        if not chord:
            hold(measure.right, start, length, total, [])
            hold(measure.left, start, length, total, [])
            continue
        measure.pedal.append(start)
        left = spread(left_hand(player, chord, signs, start, length, bar, level), length)
        after = parts[spot + 1][2] if spot + 1 < len(parts) else ahead
        if after and after != chord and length >= 8 and kind in ("verse", "chorus") \
                and (bar % 2 or level == 5) and left[-1][0] == 2:
            target = player.hands.low(after)            # бас подходит к следующему по ступени
            come = step(target, ladder(chord, signs), -1 if target > left[0][1][0] else 1)
            left[-1] = (2, [come], .48)
        if player.stop and opens and level >= 4 and spot == len(parts) - 1 and length >= 8:       # перед последним припевом левая замолкает
            left, used = [], 0
            for size, midis, loud in spread(left_hand(player, chord, signs, start, length, bar, level), length - 8):
                left.append((size, midis, loud))
            left = left or [(length - 8, [player.hands.low(chord)], .5)] if length > 8 else [(2, [player.hands.low(chord)], .5)]
            used = sum(size for size, *_ in left)
            left += [(length - used, [], 0)]
        floor = max(m for _, midis, _ in left for m in midis)
        at = start
        for size, midis, loud in left:
            hold(measure.left, at, size, total, _chord_notes(midis, chord, measure) if midis else [], velocity=loud)
            at += size

        mine = [n for n in line if start <= n[0] < start + length]
        run = opens and spot == len(parts) - 1 and length >= 8 and level >= 4
        if run:                 # перед припевом: вверх по ступеням, на 5 — шестнадцатыми, если темп позволяет
            unit = 1 if level == 5 and player.bpm <= 96 else 2
            count = 8 // unit
            cut = start + length - 8
            mine = [[a, min(s, cut - a), m, c] for a, s, m, c in mine if a < cut]
            steps = ladder(chord, signs)
            climb = [80 if level == 4 else 84]
            while climb[0] % 12 not in steps:
                climb[0] += 1
            for _ in range(count - 1):
                climb.append(step(climb[-1], steps, -1))
            climb = [m for m in reversed(climb)]
            while climb[0] <= floor:
                climb = [m + 12 for m in climb]
        for n, (at, size, top, _) in enumerate(mine):
            while top <= floor:
                top += 12
            head = n == 0
            if kind == "chorus":
                count = 3 if head and level >= 4 else 2 if size >= BEAT else 0
            elif kind == "calm":
                count = 1 if head else 0
            else:
                count = 2 if head else 1 if size >= BEAT and level >= 4 else 0
            known = player.hands.find(chord)
            lead = known[3]["lead"] if known else None
            chordal = under(top, chord, floor, count, lead)
            if player.final and size >= BEAT:            # последний припев: мелодия октавой, внутри один тон аккорда
                high = top if top - 12 > floor else top + 12
                if high <= 93:
                    top = high
                    chordal = [top - 12, *[m for m in under(top, chord, max(floor, top - 12), 1 if level >= 4 else 0, lead)]]
            elif kind == "chorus" and level == 5 and size >= BEAT and top + 12 <= 93 and top - 12 <= floor + 3:
                chordal = [m for m in chordal if m >= top - 9][:1]
            inner = under(top, chord, floor, 3, lead)
            if size >= 8 and level >= 4 and kind in ("verse", "chorus") and inner and not quick:
                # длинная нота звенит, а под ней тихо раскладывается аккорд
                hold(measure.right, at, 2, total, _chord_notes([*chordal, top], chord, measure), velocity=.6)
                order = [inner[-1], inner[0], inner[len(inner) // 2]]
                for k in range(1, size // 2):
                    hold(measure.right, at + k * 2, 2, total,
                         _chord_notes([order[(k - 1) % len(order)]], chord, measure), velocity=.36)
                if size % 2:
                    hold(measure.right, at + size - 1, 1, total, [], velocity=.3)
            else:
                hold(measure.right, at, size, total, _chord_notes([*chordal, top], chord, measure),
                     velocity=.6 if size >= BEAT else .52)
        if run:
            for k, midi in enumerate(climb):
                hold(measure.right, cut + k * unit, unit, total, _chord_notes([midi], chord, measure),
                     velocity=.46 + .12 * k / len(climb))
