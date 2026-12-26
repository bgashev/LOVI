"""«Как в песне» и «Легко»: ноты, услышанные нейросетью, ложатся на найденные такты.

Чтобы не было грязи: длительности по восьмым и шестнадцатым, в аккордах только тоны
гармонии, случайные чужие звуки отбрасываются, руке не шире октавы."""
from . import arrange as base
from . import detail, spelling

SCALE = {False: (0, 2, 4, 5, 7, 9, 11), True: (0, 2, 3, 5, 7, 8, 10, 11)}


class Timeline:
    """Секунды → номер шестнадцатой от начала нот."""

    def __init__(self, bars, beats=()):
        self.bars, self.offsets, at = bars, [], 0
        self.ruler = detail.Ruler(bars, beats)
        for bar in bars:
            self.offsets.append(at)
            at += bar.beats * base.BEAT
        self.length = at

    def slot(self, t):
        if not self.bars or t >= self.bars[-1].end:
            return self.length
        x = self.ruler.at(t) * base.BEAT
        even = 2 * round(x / 2)  # восьмые предпочтительнее шестнадцатых
        return even if abs(x - even) < .65 else round(x)

    def bar_of(self, slot):
        for i in range(len(self.bars) - 1, -1, -1):
            if slot >= self.offsets[i]:
                return i
        return 0

    def chord(self, slot):
        i = self.bar_of(slot)
        beat = (slot - self.offsets[i]) // base.BEAT
        chords = self.bars[i].chords
        return chords[min(beat, len(chords) - 1)] if chords else None

    def fits(self, slot, midi):
        """«chord» — тон аккорда, «key» — из тональности, «» — чужой."""
        chord = self.chord(slot)
        if chord and midi % 12 in {(chord.root + t) % 12 for t in chord.tones} | {chord.low}:
            return "chord"
        bar = self.bars[self.bar_of(slot)]
        tonic = spelling._tonic(bar.signs, bar.minor)[1]
        return "key" if (midi - tonic) % 12 in SCALE[bar.minor] else ""


def placed(line, notes):
    """[(начало, конец, midi, сила)] в шестнадцатых; чужие короткие звуки выброшены."""
    out = []
    for start, end, midi, power in notes:
        a = line.slot(start)
        b = max(a + 1, line.slot(end))
        if a >= line.length:
            continue
        if not line.fits(a, midi) and (b - a < 4 or power < .5):
            continue
        out.append((a, min(b, line.length), midi, power))
    return out


def single(found, pick):
    """По одной ноте на каждую позицию начала."""
    best = {}
    for note in found:
        if note[0] not in best or pick(note) > pick(best[note[0]]):
            best[note[0]] = note
    return [best[a] for a in sorted(best)]


def unjump(line):
    """Октавные ошибки: нота далеко от соседей возвращается к ним."""
    out = list(line)
    for i, (a, b, midi, power) in enumerate(line):
        near = sorted(n[2] for n in line[max(0, i - 4):i + 5])
        middle = near[len(near) // 2]
        moved = midi - 12 if midi > middle else midi + 12
        if abs(midi - middle) > 9 and abs(moved - middle) < abs(midi - middle) - 4:
            out[i] = (a, b, moved, power)
    return out


def melody(line, heard):
    """Голос, а где он молчит дольше такта — верхняя линия инструментов."""
    sung = placed(line, [n for n in heard.get("voice", []) if n[3] >= .25 and 45 <= n[2] <= 86])
    sung = single(sung, lambda n: (n[3], n[1] - n[0]))
    top = placed(line, [n for n in heard.get("back", []) if n[3] >= .3 and 60 <= n[2] <= 88])
    top = single(top, lambda n: (n[2], n[3]))
    busy = [False] * (line.length + 1)
    for a, b, _, _ in sung:
        busy[max(0, a - 12):min(line.length, b + 12)] = [True] * (min(line.length, b + 12) - max(0, a - 12))
    return unjump(sorted(sung + [n for n in top if not busy[n[0]]]))


def comfortable(notes, centre=(64, 74)):
    """Мужской голос пишут октавой выше: мелодия над левой рукой, а не внутри неё."""
    if not notes:
        return notes
    pitches = sorted(p for _, _, midi, _ in notes for p in [midi])
    middle, shift = pitches[len(pitches) // 2], 0
    while middle + shift < centre[0] - 2 and pitches[-1] + shift + 12 <= 88:
        shift += 12
    while middle + shift > centre[1] + 6:
        shift -= 12
    return [(a, b, midi + shift, power) for a, b, midi, power in notes]


def easy(measures, bars, heard, beats=()):
    """«Легко»: мелодия одной линией не мельче восьмых и один бас на смену аккорда."""
    line = Timeline(bars, beats)
    tune = {}
    for a, b, midi, power in comfortable(melody(line, heard)):
        start = 2 * round(a / 2)
        if start < line.length and (start not in tune or b - a > tune[start][1] - tune[start][0]):
            tune[start] = (start, max(start + 2, 2 * round(b / 2)), midi)
    right = events([(a, min(b, line.length), [midi]) for a, b, midi in (tune[k] for k in sorted(tune))])
    left, last = [], 45
    for i, bar in enumerate(bars):
        for beat, chord in enumerate(bar.chords):
            new = beat == 0 or chord != bar.chords[beat - 1]
            if not chord or not new or (beat % 2 and bar.beats != 3):
                continue
            last = base._closest(chord.low, 40, 53, last)
            left.append((line.offsets[i] + beat * base.BEAT, [last]))
    lefts = [(a, min(left[n + 1][0] if n + 1 < len(left) else line.length, a + 16), p)
             for n, (a, p) in enumerate(left)]
    for measure in measures:
        measure.right.clear()
        measure.left.clear()
    put(measures, line, "right", right, .75)
    put(measures, line, "left", lefts, .5)


def events(starts):
    """[(начало, конец, [midi])] без наложений и без огрызков с паузами.

    Короткая нота дотягивается до конца доли, щели до четверти затягиваются."""
    out = []
    for i, (a, b, pitches) in enumerate(starts):
        following = starts[i + 1][0] if i + 1 < len(starts) else None
        whole = (a // base.BEAT + 1) * base.BEAT
        if b - a < base.BEAT:
            b = max(b, whole)
        if following is not None:
            b = following if following - b <= base.BEAT else min(b, following)
        if b > a:
            out.append((a, b, pitches))
    return out


def under(line, slot, top, candidates, most):
    """Тоны аккорда под мелодией: не ближе терции друг к другу и не дальше октавы."""
    chosen = [top]
    for midi in sorted(set(candidates), reverse=True):
        if len(chosen) > most:
            break
        if max(55, top - 12) <= midi <= chosen[-1] - 3 and line.fits(slot, midi) == "chord":
            chosen.append(midi)
    return sorted(chosen)


def right_hand(line, heard):
    back = placed(line, heard.get("back", []))
    solo = not heard.get("voice")
    out = []
    tune = melody(line, heard)
    for a, b, midi, _ in tune if solo else comfortable(tune):
        near = [n[2] for n in back if abs(n[0] - a) <= 1 and n[2] >= 52]
        if not solo and a % 8 == 0 and b - a >= 4 and (chord := line.chord(a)):
            near += [m for m in range(midi - 12, midi) if (m - chord.root) % 12 in
                     {t % 12 for t in chord.tones[:3]}]
        out.append((a, b, under(line, a, midi, near, 2)))
    return events(out)


def left_hand(line, heard):
    back = placed(line, heard.get("back", []))
    solo = not heard.get("voice")
    lows = {}
    for note in back:
        if note[2] < 55:
            lows.setdefault(note[0], []).append(note)
    for i, bar in enumerate(line.bars):      # на смене аккорда бас звучит всегда
        for beat, chord in enumerate(bar.chords):
            if chord and (beat == 0 or chord != bar.chords[beat - 1]):
                lows.setdefault(line.offsets[i] + beat * base.BEAT, [])
    out, last = [], 43
    for slot in sorted(lows):
        chord = line.chord(slot)
        # бас — по долям и «и»: чаще четверти не дробим
        if not chord or slot >= line.length or slot % 2 or (out and slot - out[-1][0] < base.BEAT):
            continue
        heard_low = min((n[2] for n in lows[slot]), default=None)
        note = (heard_low if heard_low is not None and line.fits(slot, heard_low) == "chord"
                else chord.low)
        # октава — ближайшая к прошлому басу: левая не скачет и не уходит в добавочные линейки
        low = base._closest(note % 12, 36, 51, last)
        last = low
        pitches = [low]
        if solo:  # у рояля соло в левой бывают и полные созвучия
            gap = 7 if low < 45 else 3
            for n in sorted(lows[slot] + [x for x in back if x[0] == slot and 55 <= x[2] < 60],
                            key=lambda n: n[2]):
                if (len(pitches) < 3 and low + gap <= n[2] <= low + 12 and n[2] - pitches[-1] >= 3
                        and line.fits(slot, n[2]) == "chord"):
                    pitches.append(n[2])
        end = max([n[1] for n in lows[slot]] + [slot + 4])
        out.append((slot, min(end, line.length), pitches))
    # бас держится до следующего удара, но не дольше такта
    return [(a, min(out[i + 1][0] if i + 1 < len(out) else line.length, a + 16), p)
            for i, (a, _, p) in enumerate(out)]


def put(measures, line, hand, found, velocity):
    for i, measure in enumerate(measures):
        offset, total = line.offsets[i], measure.beats * base.BEAT
        notes, at = getattr(measure, hand), 0
        for a, b, pitches in found:
            start, end = max(a - offset, 0), min(b - offset, total)
            if end <= start:
                continue
            if start > at:
                base.hold(notes, at, start - at, total, [])
            chord = line.chord(offset + start)
            written = [base.spelled(m, chord, measure.signs, measure.minor) if chord
                       else (m, *spelling.root(m % 12, measure.signs, measure.minor)) for m in pitches]
            first = len(notes)
            base.hold(notes, start, end - start, total, written, velocity=velocity)
            if a < offset:                      # продолжение из прошлого такта — под лигой
                notes[first].tie_from = True
            if b > offset + total:
                notes[-1].tie_to = True
            at = end
        if at < total:
            base.hold(notes, at, total - at, total, [])


def write(measures, bars, heard, beats=()):
    line = Timeline(bars, beats)
    put(measures, line, "right", right_hand(line, heard), .75)
    put(measures, line, "left", left_hand(line, heard), .55)
