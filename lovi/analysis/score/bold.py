"""«Смело»: тот же набор аккордов, но каждый такт фразы сыгран по-своему.

Всё, что не входит в аккорд, берётся только из лада по ключу: задержание (sus4 → терция),
вторая ступень, подходящая нота баса перед сменой гармонии, пробежка перед припевом."""
from .accomp import added, bass_tones, lift, scale
from .arrange import BEAT, _chord_notes, hold


def near(midi, signs, down=True):
    """Соседняя ступень лада под (или над) нотой."""
    step = -1 if down else 1
    midi += step
    while midi % 12 not in scale(signs):
        midi += step
    return midi


def suspended(chord, high, signs):
    """Аккорд, где терция задержана квартой; None, если кварта не из лада."""
    third = (chord.root + chord.tones[1]) % 12
    fourth = (chord.root + 5) % 12
    if chord.tones[1] not in (3, 4) or fourth not in scale(signs):
        return None
    return sorted({m + (fourth - third) % 12 if m % 12 == third else m for m in high})


def even(midis, size, loud, count):
    return [(size, [midis[n % len(midis)]], loud + (.1 if n == 0 else 0)) for n in range(count)]


def cell(player, measure, chord, start, length, bar, ahead, opens):
    """bar — номер такта в разделе; ahead — следующий аккорд; opens — дальше начинается припев."""
    total = measure.beats * BEAT
    signs, kind, fast = measure.signs, player.kind, player.bpm > 140
    base = player.hands.low(chord)
    fifth, octave, tenth = bass_tones(chord, base, 127)
    twelfth = fifth + 12
    high = lift(player.hands.voicing(chord), twelfth if kind == "verse" else tenth)
    top = high[-1]
    ninth = added(chord, signs, octave) or octave
    count = length // 2
    sus = suspended(chord, high, signs)
    measure.pedal.append(start)
    second = player.turn % 2 == 1
    way = (bar + (2 if second else 0)) % 4

    if kind == "verse":
        if way == 0:            # широкая волна и задержание, которое разрешается в терцию
            left = even([base, fifth, tenth, twelfth, tenth, fifth], 2, .42, count)
            right = [(length // 2, sus, .52), (length - length // 2, high, .46)] if sus else [(length, high, .5)]
        elif way == 1:          # правая рассыпается сверху вниз синкопами 3+3+2
            left = even([base, fifth, octave, fifth], BEAT, .44, length // BEAT)
            line = [top, high[-2], high[0], high[-2], top, high[0]]
            right = [(size, [line[n]], .52 if n % 3 == 0 else .44) for n, size in enumerate((3, 3, 2, 3, 3, 2))]
        elif way == 2:          # левая через вторую ступень, правая вступает со второй доли
            left = even([base, fifth, octave, ninth, tenth, ninth, octave, fifth], 2, .42, count)
            right = [(2, [top], .52), (2, high[:-1], .4), (BEAT + 2, high, .48), (2, [near(top, signs, False)], .46),
                     (BEAT, high, .44)]
        else:                   # бас долгими, правая поднимается по аккорду и дальше вверх
            left = [(2 * BEAT, [base, fifth], .48), (2 * BEAT, [octave], .42)]
            climb = [*high, *[m + 12 for m in high]]
            right = even(climb[:7], 2, .42, 7) + [(2, [climb[-1]], .5)]
            right = [(s, m, .4 + n * .02) for n, (s, m, _) in enumerate(right)]
    elif kind == "chorus":
        full = sorted({*high, high[0] + 12})
        low = [base, octave]
        if way % 2 == 0:
            left = [(6, low, .7), (2, low, .54), (BEAT, [fifth], .56), (BEAT, low, .6)]
            right = [(3, full, .72), (3, full, .6), (2, full, .58), (2, high, .54), (2, full, .66), (4, full, .6)]
        else:                   # аккорд на доле, верхний голос отвечает на «и»
            left = even([base, fifth, octave, fifth, tenth, fifth, octave, fifth], 2, .54, count)
            right = []
            for n in range(length // BEAT):
                right += [(2, full, .7 if n == 0 else .6), (2, [near(full[-1], signs, False) if n % 2 else full[-1]], .5)]
    elif kind == "calm":
        left = even([base, fifth, tenth, twelfth], BEAT, .42, length // BEAT)
        bells = [m + 12 if m + 12 <= 91 else m for m in (top, high[-2], high[0], high[-2])]
        right = [(2 * BEAT, high, .44), (BEAT, [bells[0]], .42), (BEAT, [bells[1]], .38)] if bar % 2 == 0 \
            else [(BEAT, [bells[0]], .42), (BEAT, [bells[1]], .4), (BEAT, [bells[2]], .38), (BEAT, [bells[3]], .36)]
    else:                       # бридж: нарастает
        left = [(BEAT, [base, octave], .42 + .07 * n) for n in range(length // BEAT)]
        climb = [*high, high[0] + 12, high[1] + 12]
        right = even(climb, 2, .42, len(climb))
        right = [(s, m, .4 + n * .05) for n, (s, m, _) in enumerate(right)]
        right[-1] = (max(2, length - 2 * (len(right) - 1)), right[-1][1], right[-1][2])

    if fast:                    # быстро: короткие ноты склеиваем попарно, руки успевают
        left, right = thin(left), thin(right)
    left, right = fit(left, length), fit(right, length)
    if opens and length >= 2 * BEAT:        # перед припевом: пробежка вверх по ладу
        step = 2 if fast or player.bpm > 104 else 1
        notes = [top + 12 if top + 12 <= 88 else top]
        for _ in range(2 * BEAT // step - 1):
            notes.append(near(notes[-1], signs))
        notes.reverse()
        right = fit(right, length - 2 * BEAT) + [(step, [m], .46 + .03 * n) for n, m in enumerate(notes)]
    elif ahead and ahead != chord and kind in ("verse", "chorus") and way % 2 == 1 and length >= 2 * BEAT:
        target = player.hands.low(ahead)    # подход баса: ступень под следующим
        left = fit(left, length - 2) + [(2, [near(target, signs)], .5)]

    for line, cells in ((measure.left, left), (measure.right, right)):
        at = start
        for size, midis, loud in cells:
            hold(line, at, size, total, _chord_notes(midis, chord, measure), velocity=loud)
            at += size


def thin(cells):
    out = []
    for size, midis, loud in cells:
        if out and out[-1][0] < BEAT and size < BEAT:
            out[-1] = (out[-1][0] + size, out[-1][1], out[-1][2])
        else:
            out.append((size, midis, loud))
    return out


def fit(cells, length):
    """Ровно length: лишнее отрезаем, недостающее добираем повтором рисунка."""
    out, used, n = [], 0, 0
    while used < length:
        size, midis, loud = cells[n % len(cells)]
        size = min(size, length - used)
        out.append((size, midis, loud))
        used, n = used + size, n + 1
    return out
