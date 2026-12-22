"""«Подробно»: все услышанные ноты, без упрощения под аккорды.

Время в двенадцатых долях доли: помещаются и шестнадцатые, и триоли. Для каждой доли
выбирается своя сетка, руки делятся по высоте с памятью о том, где они были. В каждой руке
до двух голосов: выдержанные ноты звучат под мелодией столько, сколько их держали."""
from . import arrange as base
from . import spelling, tempo

TICKS = 12
GRIDS = ((1, .0), (2, .5), (4, 1.6), (3, 1.9))   # (частей в ударе, цена сложности)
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


def together(notes):
    """Ноты одного аккорда звучат не идеально разом: пальцы ложатся с разбросом в сотые доли
    секунды. Собираем их в один момент, иначе аккорд рассыплется на соседние шестнадцатые."""
    out, group = [], []

    def close():
        if group:
            weight = sum(n[3] + .05 for n in group)
            at = sum(n[0] * (n[3] + .05) for n in group) / weight
            out.extend((at, max(n[1], at + .03), *n[2:]) for n in group)
        group.clear()

    for note in sorted(notes):
        if group and (note[0] - group[-1][0] > .03 or note[0] - group[0][0] > .055
                      or any(n[2] == note[2] for n in group)):
            close()
        group.append(note)
    close()
    return out


def lag(places):
    """Общий сдвиг нот от долей: нейросети ставят начало ноты чуть позже или раньше удара."""
    near = sorted(x - round(x) for x in places if abs(x - round(x)) < .16)
    return near[len(near) // 2] if len(near) >= 12 else 0.0


EIGHTHS = ((1, .0), (3, .4), (6, 1.4))              # то же, когда удар — четверть с точкой


def grids(places, count, sigma=.05, table=GRIDS):
    """Сетка каждого удара: на сколько частей он поделён (1, 2, 4 или 3).

    Решается для всей песни сразу: простое деление дешевле мелкого, а триоли среди ровных
    восьмых (и наоборот) должны доказать, что они не просто неровная игра."""
    inside = [[] for _ in range(count)]
    for x in sorted(set(places)):
        beat = int(x + .12)                 # чуть раньше удара — это уже он
        if 0 <= beat < count:
            inside[beat].append(x - beat)
    if not count:
        return []
    kinds, prices = [parts for parts, _ in table], dict(table)

    def cost(found, parts, price):
        if not found:
            return 0.0 if parts == 1 else 9.0
        spots = [round(x * parts) for x in found]
        # две разные ноты в одной клетке — сетка слишком крупная
        crowd = len(spots) - len(set(spots))
        return price + 2.5 * crowd + sum(min(((x - s / parts) / sigma) ** 2 / 2, 8)
                                         for x, s in zip(found, spots))

    # память о последнем непустом делении: четверть между триолями их не прерывает
    states = [(parts, feel) for parts in kinds for feel in (2, 3) if parts == 1 or parts % feel == 0 and parts != 6
              or parts == 6 and feel == 3]
    total, back = [cost(inside[0], p, prices[p]) for p, _ in states], []
    for found in inside[1:]:
        row, best = [], []
        for parts, feel in states:
            ways = [total[k] + (1.2 if states[k][1] != feel else 0.0) for k in range(len(states))]
            k = min(range(len(ways)), key=ways.__getitem__)
            best.append(k)
            row.append(ways[k] + cost(found, parts, prices[parts]))
        total = row
        back.append(best)
    at = min(range(len(states)), key=total.__getitem__)
    path = [at]
    for best in reversed(back):
        at = best[at]
        path.append(at)
    return [states[k][0] for k in reversed(path)]


def snap(x, cuts):
    """Ближайшая отметка сетки, в тиках."""
    beat = min(int(x), len(cuts) - 1)
    parts = cuts[beat]
    return beat * TICKS + round((x - beat) * parts) * (TICKS // parts)


def release(x, cuts, compound=False):
    """Где нота кончилась, в тиках. На ударе без деления различаем и половину: иначе восьмая
    с паузой превращается в четверть. Чуть недодержанная нота считается целой."""
    beat = min(int(x), len(cuts) - 1)
    part = x - beat
    if compound and cuts[beat] == 1 and part < 1:
        return beat * TICKS + (0 if part < .15 else 4 if part < .5 else 8 if part < .82 else TICKS)
    if cuts[beat] == 1 and part < 1:
        return beat * TICKS + (0 if part < .15 else TICKS // 2 if part < .62 else TICKS)
    return snap(x, cuts)


REST = (48, 72)         # где руки лежат сами собой
CROWD = 24              # сколько раскладок по рукам держим в памяти


def split(chords):
    """[(тик, [ноты])] → [(тик, левая, правая)].

    По одной высоте руки не разделить: альбертиевы басы часто играются в первой октаве. Поэтому
    для всей пьесы ищется раскладка, где руки мало прыгают, не растягиваются и не скрещиваются, а
    рука, которая держит ноту, не играет чужую фигуру, пока другая свободна."""
    beam = [(0.0, (46.0, 72.0), ((), ()), None)]
    for tick, notes in chords:
        notes = sorted(notes, key=lambda n: n["midi"])
        now, grown = tick / TICKS + .12, []
        for price, centre, held, path in beam:
            alive = [[h for h in held[x] if h[1] > now] for x in (0, 1)]
            for k in range(len(notes) + 1):
                parts, cost, where, holds = (notes[:k], notes[k:]), price, list(centre), []
                for x in (0, 1):
                    part = parts[x]
                    if not part:
                        holds.append(tuple(alive[x]))
                        continue
                    low, high = part[0]["midi"], part[-1]["midi"]
                    middle = (low + high) / 2
                    cost += .09 * min(abs(middle - centre[x]), 24) + .07 * abs(middle - REST[x])
                    cost += .1 * max(0, middle - 64 if x == 0 else 55 - middle)
                    down = [h[0] for h in alive[x]]
                    cost += 2.1 * max(0, max([high, *down]) - min([low, *down]) - 14)
                    cost += 17 * max(0, high - low - SPAN) + 20 * max(0, len(part) - FINGERS)
                    if down:
                        cost += 2.4 if not alive[1 - x] and not parts[1 - x] else 1.0
                    where[x] = centre[x] + (middle - centre[x]) * .2
                    holds.append(tuple(alive[x] + [(n["midi"], n["off"]) for n in part])[-6:])
                left, right = [h[0] for h in holds[0]], [h[0] for h in holds[1]]
                if left and right:
                    cost += max(0, max(left) - min(right))
                if parts[0] and not right:
                    cost += .5
                if not parts[0] and len(notes) > 1:
                    cost += 1.6
                grown.append((cost, tuple(where), tuple(holds), (path, k)))
        grown.sort(key=lambda state: state[0])
        seen, beam = set(), []
        for state in grown:
            key = (round(state[1][0]), round(state[1][1]))
            if key not in seen:
                seen.add(key)
                beam.append(state)
                if len(beam) == CROWD:
                    break
    cut, path = [], beam[0][3]
    while path:
        cut.append(path[1])
        path = path[0]
    out = []
    for (tick, notes), k in zip(chords, reversed(cut)):
        notes = sorted(notes, key=lambda n: n["midi"])
        hands = ([], [])
        for n, note in enumerate(notes):       # что человек переложил сам, то и остаётся
            hands[note["hand"] if note.get("hand") is not None else int(n >= k)].append(note)
        out.append((tick, *hands))
    return out


def reachable(part, top):
    """Не больше пяти нот в пределах децимы: крайняя (мелодия или бас) остаётся всегда."""
    if not part:
        return part
    keep = part[-1] if top else part[0]
    near = [n for n in part if abs(n["midi"] - keep["midi"]) <= SPAN]
    strong = sorted((n for n in near if n is not keep), key=lambda n: -n["power"])[:FINGERS - 1]
    return sorted([keep, *strong], key=lambda n: n["midi"])


BEAM = 24               # сколько вариантов раскладки по голосам держим в памяти
SECOND = .45            # цена завести второй голос: без нужды его нет
GOES_ON = .1            # цена следующей ноты в уже начатом втором голосе
MIXED = .6             # цена удара разницы в длине у нот одного аккорда
JOINED = .66            # нота прозвучала такую часть времени до следующей — пишем слитно, без паузы


def voices(columns, hand, cuts, compound=False):
    """Два голоса одной руки: [[(начало, конец, [midi], сила)], [...]].

    Верхний голос первый. Выдержанный аккорд под мелодией уходит во второй голос, а не
    обрывается первой же нотой. Перебор с памятью: что дешевле — укоротить ноту или
    завести второй голос."""
    finish = len(cuts) * TICKS
    steps = []
    for tick, left, right in columns:
        part = reachable(left if hand == 0 else right, hand == 1)
        if part:
            beat = min(tick // TICKS, len(cuts) - 1)
            least = tick + TICKS // max(3 if compound else 2, cuts[beat])
            steps.append((tick, [(n["midi"], min(finish, max(release(n["off"], cuts, compound), least)), n["power"],
                                  n["off"] * TICKS) for n in part]))

    def middle(ends):
        ends = sorted(ends)
        return ends[len(ends) // 2]

    # состояние: (цена, конец 1-го, низ 1-го, конец 2-го, верх 2-го, раскладка)
    beam = [(0.0, 0, 0, 0, 0, None)]
    for tick, notes in steps:
        grown = []
        for price, end_a, low_a, end_b, top_b, path in beam:
            for k in range(len(notes) + 1):          # notes[k:] — верхний голос, notes[:k] — нижний
                upper, lower = notes[k:], notes[:k]
                cost, a, la, b, tb = price, end_a, low_a, end_b, top_b
                if upper:
                    cost += min(max(0, end_a - tick) / TICKS, 2.0)            # оборвали прошлую
                    a, la = middle(n[1] for n in upper), upper[0][0]
                    cost += MIXED * min(4.0, sum(abs(n[1] - a) for n in upper) / TICKS)
                    if end_b > tick and la <= top_b:
                        cost += .8                                             # голоса скрестились
                if lower:
                    cost += (GOES_ON if b >= tick > 0 else SECOND) + min(max(0, end_b - tick) / TICKS, 2.0)
                    b, tb = middle(n[1] for n in lower), lower[-1][0]
                    cost += MIXED * min(4.0, sum(abs(n[1] - b) for n in lower) / TICKS)
                    if not upper and end_a <= tick:
                        cost += 1.0                                            # второй голос без первого
                    if not upper and end_a > tick and tb >= low_a:
                        cost += .8
                grown.append((cost, a, la, b, tb, (path, k)))
        grown.sort(key=lambda state: state[0])
        seen, beam = set(), []
        for state in grown:
            key = (max(state[1], tick), state[2], max(state[3], tick), state[4])
            if key not in seen:
                seen.add(key)
                beam.append(state)
                if len(beam) == BEAM:
                    break
    cut, path = [], beam[0][5]
    while path:
        cut.append(path[1])
        path = path[0]
    lines = [[], []]
    for (tick, notes), k in zip(steps, reversed(cut)):
        for line, part in ((lines[0], notes[k:]), (lines[1], notes[:k])):
            if part:
                line.append((tick, middle(n[1] for n in part), [n[0] for n in part],
                             sum(n[2] for n in part) / len(part), middle(n[3] for n in part)))
    return joined(*(legato(line, cuts, finish) for line in lines))


def joined(upper, lower):
    """Что в итоге звучит одинаково долго, пишется одним аккордом, а не двумя голосами."""
    at = {(a, b): n for n, (a, b, *_) in enumerate(upper)}
    upper, rest = list(upper), []
    for a, b, midis, power in lower:
        n = at.get((a, b))
        if n is None:
            rest.append((a, b, midis, power))
        else:
            upper[n] = (a, b, sorted(set(upper[n][2]) | set(midis)), max(power, upper[n][3]))
    return [upper, rest]


def legato(line, cuts, finish):
    """Следующая нота голоса обрывает прошлую. Пауза пишется, только если она слышна: живая рука
    отпускает клавишу чуть раньше срока, и это ещё не пауза."""
    out = []
    for i, (tick, end, midis, power, real) in enumerate(line):
        following = line[i + 1][0] if i + 1 < len(line) else finish
        if i + 1 < len(line) and following - end < TICKS and real - tick >= JOINED * (following - tick):
            end = following
        end = min(end, following)
        if end > tick:
            out.append((tick, end, midis, power))
    return out


def eighths(start, length, total):
    """То же для 6/8, 9/8, 12/8: удар — четверть с точкой, триолей нет."""
    out, at, end = [], start, start + length
    while at < end:
        left = end - at
        if at % TICKS == 0 and left >= TICKS:
            size = 48 if at == 0 and left >= 48 == total else 24 if left >= 24 and at % 24 == 0 else TICKS
        else:
            left = min(left, TICKS - at % TICKS)
            size = next(s for s in (8, 6, 4, 2) if s <= left and (s not in (8, 6) or at % 4 == 0))
        out.append((at, size, False))
        at += size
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


def put(measures, bars, cuts, hand, found, spell, second=False, compound=False):
    """second — второй голос: в тактах, где его нет, не пишется, паузы в нём не печатаются."""
    first = 0
    for measure, bar in zip(measures, bars):
        offset, total = first * TICKS, bar.beats * TICKS
        local = cuts[first:first + bar.beats]
        if second and not any(a < offset + total and b > offset for a, b, *_ in found):
            first += bar.beats
            continue
        notes, at = getattr(measure, hand), 0

        def add(start, length, pitches, tie_in=False, tie_out=False, velocity=.7):
            parts = eighths(start, length, total) if compound else pieces(start, length, total, local)
            for n, (spot, size, triplet) in enumerate(parts):
                notes.append(base.Note(
                    spot, size, list(pitches), velocity=velocity, triplet=triplet, hidden=second and not pitches,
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


def write(measures, bars, heard, beats, origins=None):
    """Заполняет такты всеми услышанными нотами. Позиции аккордов переводятся в те же тики.
    Возвращает «compound», «swing» или "": каким оказался счёт внутри доли.
    origins — сюда кладётся, из какой услышанной ноты вышла каждая: {(тик, midi): [партия, начало, midi]}."""
    ruler = Ruler(bars, beats)
    count = len(ruler.marks) - 1
    raw = [(ruler.at(a), ruler.at(b), midi, power, part, start)
           for part in ("voice", "back")
           for a, b, midi, power, start in together([(*n[:4], n[0]) for n in heard.get(part, [])])
           if bars and bars[0].start - .15 <= a < bars[-1].end]
    late = lag([x for x, *_ in raw])
    raw = [(max(0.0, x - late), max(0.0, y - late), *rest) for x, y, *rest in raw]
    beat = (ruler.marks[-1] - ruler.marks[0]) / max(count, 1)
    sigma = min(.075, max(.035, .022 / max(beat, .1)))
    cuts = grids([x for x, *_ in raw], count, sigma)
    inside = [[] for _ in range(count)]
    for x, *_ in raw:
        if int(x) < count:
            inside[int(x)].append(x - int(x))
    mood = tempo.feel(cuts, inside)
    if mood == "swing":                    # «длинная-короткая» → две ровные восьмые
        def even(x):
            part = x - int(x)
            return int(x) + (part * .75 if part < 2 / 3 else .5 + (part - 2 / 3) * 1.5)
        raw = [(even(x), even(y), *rest) for x, y, *rest in raw]
        cuts = grids([x for x, *_ in raw], count, sigma)
    compound = mood == "compound"
    if compound:
        cuts = grids([x for x, *_ in raw], count, sigma, EIGHTHS)
    columns, moved = {}, heard.get("hands") or {}
    for a, b, midi, power, part, start in raw:
        tick = snap(a, cuts)
        if tick >= count * TICKS:
            continue
        column = columns.setdefault(tick, {})
        if midi not in column or power > column[midi]["power"]:
            column[midi] = {"midi": midi, "off": b, "power": power, "hand": moved.get(f"{start}|{midi}")}
            if origins is not None:
                origins[tick, midi] = [part, start, midi]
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
    for hand, name in ((1, "right"), (0, "left")):
        upper, lower = voices(divided, hand, cuts, compound)
        put(measures, bars, cuts, name, upper, spell, compound=compound)
        put(measures, bars, cuts, name + "2", lower, spell, second=True, compound=compound)
    return mood
