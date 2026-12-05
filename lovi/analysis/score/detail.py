"""«Подробно»: все услышанные ноты, без упрощения под аккорды.

Время в двенадцатых долях доли: помещаются и шестнадцатые, и триоли. Для каждой доли
выбирается своя сетка, руки делятся по высоте с памятью о том, где они были."""
from . import arrange as base
from . import spelling

TICKS = 12
GRIDS = ((1, .0), (2, .006), (4, .016), (3, .03))   # (долей на удар, штраф за сложность)
SPAN, FINGERS = 16, 5


class Ruler:
    """Секунды → положение в ударах от начала нот."""

    def __init__(self, bars, beats):
        self.marks = []
        for bar in bars:
            inside = [t for t in beats if bar.start - 1e-3 <= t < bar.end - 1e-3]
            if len(inside) != bar.beats:
                inside = [bar.start + (bar.end - bar.start) * i / bar.beats for i in range(bar.beats)]
            self.marks += inside
        self.marks.append(bars[-1].end if bars else 0.0)

    def at(self, t):
        marks = self.marks
        if t <= marks[0]:
            return 0.0
        lo, hi = 0, len(marks) - 1
        while hi - lo > 1:
            middle = (lo + hi) // 2
            lo, hi = (middle, hi) if marks[middle] <= t else (lo, middle)
        return min(len(marks) - 1.0, lo + (t - marks[lo]) / max(marks[lo + 1] - marks[lo], 1e-3))


def grids(places, count):
    """Сетка каждого удара: на сколько частей он поделён (1, 2, 4 или 3)."""
    inside = [[] for _ in range(count)]
    for x in places:
        beat = int(x + .12)                 # чуть раньше удара — это уже он
        if 0 <= beat < count:
            inside[beat].append(x - beat)
    out = []
    for found in inside:
        def error(item):
            parts, price = item
            return sum(abs(x - round(x * parts) / parts) for x in found) / max(len(found), 1) + price
        out.append(min(GRIDS, key=error)[0] if found else 1)
    return out


def snap(x, cuts):
    """Ближайшая отметка сетки, в тиках."""
    beat = min(int(x), len(cuts) - 1)
    parts = cuts[beat]
    return beat * TICKS + round((x - beat) * parts) * (TICKS // parts)


def split(chords):
    """[(тик, [ноты])] → [(тик, левая, правая)]. Руки не пересекаются и не растягиваются."""
    centre = [45.0, 72.0]
    out = []
    for tick, notes in chords:
        notes = sorted(notes, key=lambda n: n["midi"])

        def cost(k):
            total = 0.0
            for hand, part in enumerate((notes[:k], notes[k:])):
                if not part:
                    continue
                total += sum(abs(n["midi"] - centre[hand]) for n in part)
                total += max(0, part[-1]["midi"] - part[0]["midi"] - SPAN) * 30
                total += max(0, len(part) - FINGERS) * 30
            return total

        k = min(range(len(notes) + 1), key=cost)
        left, right = notes[:k], notes[k:]
        for hand, part, rest in ((0, left, 45), (1, right, 72)):
            if part:
                middle = sum(n["midi"] for n in part) / len(part)
                centre[hand] += (middle - centre[hand]) * .35 + (rest - centre[hand]) * .08
        out.append((tick, left, right))
    return out


def reachable(part, top):
    """Не больше пяти нот в пределах децимы: крайняя (мелодия или бас) остаётся всегда."""
    if not part:
        return part
    keep = part[-1] if top else part[0]
    near = [n for n in part if abs(n["midi"] - keep["midi"]) <= SPAN]
    strong = sorted((n for n in near if n is not keep), key=lambda n: -n["power"])[:FINGERS - 1]
    return sorted([keep, *strong], key=lambda n: n["midi"])


def events(columns, hand, cuts):
    """[(начало, конец, [midi], сила)] одной руки: следующая нота обрывает прошлую."""
    found = [(tick, reachable(left if hand == 0 else right, hand == 1))
             for tick, left, right in columns]
    found = [(tick, part) for tick, part in found if part]
    out = []
    for i, (tick, part) in enumerate(found):
        following = found[i + 1][0] if i + 1 < len(found) else len(cuts) * TICKS
        beat = min(tick // TICKS, len(cuts) - 1)
        end = max(max(snap(n["off"], cuts) for n in part), tick + TICKS // cuts[beat])
        if following - end < TICKS // 2 + 1:     # слитно: без крошечных пауз
            end = following
        end = min(end, following, len(cuts) * TICKS)
        if end > tick:
            out.append((tick, end, [n["midi"] for n in part],
                        sum(n["power"] for n in part) / len(part)))
    return out


def pieces(start, length, total, cuts):
    """Длительность → записываемые части внутри такта: [(начало, длина, триоль)].

    cuts — сетки ударов этого такта."""
    out, at, end = [], start, start + length
    while at < end:
        beat = at // TICKS
        if at % TICKS == 0 and end - at >= TICKS:      # целые удары — обычными длительностями
            whole = base.pieces(beat * base.BEAT, (end - at) // TICKS * base.BEAT,
                                total // TICKS * base.BEAT)
            for _, size in whole:
                out.append((at, size * (TICKS // base.BEAT), False))
                at += size * (TICKS // base.BEAT)
            continue
        stop = min(end, (beat + 1) * TICKS)
        left = stop - at
        if cuts[beat] == 3:
            size = 8 if left >= 8 else 4
            out.append((at, size, True))
        else:
            size = next((s for s in (9, 6, 3) if s <= left and (s != 9 or at % TICKS in (0, 3))), 3)
            out.append((at, size, False))
        at += size
    return out


def put(measures, bars, cuts, hand, found, spell):
    first = 0
    for measure, bar in zip(measures, bars):
        offset, total = first * TICKS, bar.beats * TICKS
        local = cuts[first:first + bar.beats]
        notes, at = getattr(measure, hand), 0

        def add(start, length, pitches, tie_in=False, tie_out=False, velocity=.7):
            parts = pieces(start, length, total, local)
            for n, (spot, size, triplet) in enumerate(parts):
                notes.append(base.Note(
                    spot, size, list(pitches), velocity=velocity, triplet=triplet,
                    tie_from=bool(pitches) and (n > 0 or tie_in),
                    tie_to=bool(pitches) and (n < len(parts) - 1 or tie_out)))

        for a, b, midis, power in found:
            start, end = max(a - offset, 0), min(b - offset, total)
            if end <= start:
                continue
            if start > at:
                add(at, start - at, [])
            pitches = [spell(m, bar, (offset + start) // TICKS - first) for m in midis]
            add(start, end - start, pitches, a < offset, b > offset + total,
                round(min(1.0, .3 + .65 * power), 2))
            at = end
        if at < total:
            add(at, total - at, [])
        first += bar.beats


def write(measures, bars, heard, beats):
    """Заполняет такты всеми услышанными нотами. Позиции аккордов переводятся в те же тики."""
    ruler = Ruler(bars, beats)
    count = len(ruler.marks) - 1
    raw = [(ruler.at(a), ruler.at(b), midi, power)
           for part in ("voice", "back") for a, b, midi, power in heard.get(part, [])
           if bars and bars[0].start - .15 <= a < bars[-1].end]
    cuts = grids([x for x, *_ in raw], count)
    columns = {}
    for a, b, midi, power in raw:
        tick = snap(a, cuts)
        if tick >= count * TICKS:
            continue
        column = columns.setdefault(tick, {})
        if midi not in column or power > column[midi]["power"]:
            column[midi] = {"midi": midi, "off": b, "power": power}
    divided = split([(tick, list(column.values())) for tick, column in sorted(columns.items())])

    def spell(midi, bar, beat):
        chord = bar.chords[min(max(beat, 0), len(bar.chords) - 1)] if bar.chords else None
        return (base.spelled(midi, chord, bar.signs, bar.minor) if chord
                else (midi, *spelling.root(midi % 12, bar.signs, bar.minor)))

    pedal = sorted(round(ruler.at(a) * 4) / 4 for a, _ in heard.get("pedal", []))
    held = [(ruler.at(a), ruler.at(b)) for a, b in heard.get("pedal", [])]
    first = 0
    for measure, bar in zip(measures, bars):
        measure.symbols = [(at * TICKS // base.BEAT, chord) for at, chord in measure.symbols]
        marks = {int((x - first) * TICKS) for x in pedal if first <= x < first + bar.beats}
        if any(a < first < b for a, b in held):
            marks.add(0)
        measure.pedal = sorted(marks)
        first += bar.beats
    put(measures, bars, cuts, "right", events(divided, 1, cuts), spell)
    put(measures, bars, cuts, "left", events(divided, 0, cuts), spell)
