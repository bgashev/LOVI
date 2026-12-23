"""Партии струнных к фортепиано: от одной скрипки до камерного оркестра.

Состав — сколько человек на каждой партии: {"violin1": 1, "violin2": 1, "viola": 1, "cello": 1, "bass": 0}.
Первые скрипки ведут подголосок: длинные ноты, которые идут навстречу басу и дышат там, где рояль занят.
Вторые скрипки и альты держат гармонию, меняясь ближайшим ходом (общий тон остаётся под смычком).
Виолончель ведёт бас; если есть контрабас, она выше и временами поёт в теноровом ключе.
Фактура зависит от раздела: куплет прозрачный, во втором появляется движение, припев полный.
Время в шестнадцатых (доля = 4), как во всей партитуре."""
from dataclasses import dataclass, field

from ...theory.voices import parallel
from . import lead, spelling
from .accomp import places_of
from .arrange import BEAT, hold, spelled
from .bold import ladder

ORDER = ("violin1", "violin2", "viola", "cello", "bass")
NAMES = {"violin1": "Скрипка I", "violin2": "Скрипка II", "viola": "Альт", "cello": "Виолончель", "bass": "Контрабас"}
MANY = {"violin1": "Скрипки I", "violin2": "Скрипки II", "viola": "Альты", "cello": "Виолончели", "bass": "Контрабасы"}
SHORT = {"violin1": "Скр. I", "violin2": "Скр. II", "viola": "Альт", "cello": "Влч.", "bass": "Кб."}
MOST = {"violin1": 8, "violin2": 8, "viola": 6, "cello": 6, "bass": 3}
READY = {"none": ("Без струнных", (0, 0, 0, 0, 0)), "solo": ("Скрипка", (1, 0, 0, 0, 0)),
         "trio": ("Трио", (1, 0, 0, 1, 0)), "quartet": ("Квартет", (1, 1, 1, 1, 0)),
         "chamber": ("Камерный", (5, 4, 3, 3, 1))}
REACH = {"violin1": (59, 91), "violin2": (55, 79), "viola": (48, 72), "cello": (36, 67), "bass": (28, 45)}
PLUCK = {"jazz": ("bass", "cello"), "bossa": ("bass", "cello"), "lofi": ("bass",)}       # кто в этом стиле играет щипком


@dataclass
class Part:
    key: str
    count: int
    measures: list = field(default_factory=list)     # по тактам — [Note]
    clefs: list = field(default_factory=list)        # по тактам — "G", "C3" (альтовый), "C4" (теноровый), "F"
    words: dict = field(default_factory=dict)        # такт → надпись (pizz., arco)
    pluck: list = field(default_factory=list)        # по тактам — щипком ли
    only: bool = False                               # вторых скрипок нет: просто «Скрипка»

    @property
    def name(self):
        text = (MANY if self.count > 1 else NAMES)[self.key]
        return text.removesuffix(" I") if self.only else text

    @property
    def short(self):
        return SHORT[self.key].removesuffix(" I") if self.only else SHORT[self.key]

    @property
    def shift(self):
        """На сколько полутонов пишется выше, чем звучит: контрабас — октавой выше."""
        return 12 if self.key == "bass" else 0


def band_of(value):
    """Состав из настроек: словарь, имя готового или мусор → словарь с числами в пределах."""
    if isinstance(value, str) and value in READY:
        value = dict(zip(ORDER, READY[value][1]))
    value = value if isinstance(value, dict) else {}
    out = {}
    for key in ORDER:
        try:
            out[key] = max(0, min(MOST[key], int(value.get(key, 0))))
        except (TypeError, ValueError):
            out[key] = 0
    return out


def ready_of(band):
    """Имя готового состава или "" для своего."""
    counts = tuple(band[k] for k in ORDER)
    return next((key for key, (_, made) in READY.items() if made == counts), "")


def called(band):
    """«Рояль и квартет» — для подписи под названием."""
    key = ready_of(band)
    if key == "none":
        return ""
    if key == "chamber":
        return "Камерный оркестр"
    if key:
        return {"solo": "Скрипка", "trio": "Скрипка и виолончель", "quartet": "Струнный квартет"}[key]
    return "Струнные: " + str(sum(band.values()))


# --- гармония по кускам -------------------------------------------------------------------
@dataclass
class Spot:
    bar: int
    start: int              # внутри такта
    length: int
    chord: object
    key: object
    signs: int


def spots(score):
    """Куски с одним аккордом, по тактам. Опора — harmony: там только смены."""
    out, offset, change = [], 0, 0
    line = score.harmony
    now = None
    for bar, m in enumerate(score.measures):
        total = m.beats * score.unit
        cuts = [0]
        first = now
        inside = {}
        while change < len(line) and line[change][0] < offset + total:
            at = line[change][0] - offset
            now = line[change]
            if at <= 0:
                first = now
            else:
                cuts.append(at)
                inside[at] = now
            change += 1
        heard = any(n.pitches for n in m.right + m.left)
        for a, b in zip(cuts, [*cuts[1:], total]):
            item = inside.get(a, first)
            if item and heard:
                out.append(Spot(bar, a, b - a, item[2], item[3], m.signs))
        offset += total
    return out


def nearest(classes, low, high, near):
    pool = [m for m in range(low, high + 1) if m % 12 in classes]
    return min(pool, key=lambda m: (abs(m - near), m)) if pool else None


# --- голоса -------------------------------------------------------------------------------
def basses(line, places, has_bass, sings=lambda s: False):
    """[([ноты виолончели], контрабас)] на каждый кусок. sings(кусок) — виолончель здесь поёт выше."""
    out, near, low_near, song = [], 43, 33, 57
    for s in line:
        root = s.chord.low
        low = nearest({root}, 28, 45, low_near)
        low_near = low if low is not None else low_near
        top = 60 if has_bass else 55
        note = nearest({root}, 36, top, near)
        near = .7 * note + .3 * (48 if has_bass else 43)
        if sings(s) and s.length >= 8:
            tones = {(s.chord.root + t) % 12 for t in s.chord.tones}
            high = nearest(tones, 52, 64, song)
            second = nearest(tones - {high % 12}, 51, 64, high + (4 if places[s.bar][2] % 4 < 2 else -4)) or high
            song = .5 * second + .5 * 58
            out.append(([high, second], low))
        else:
            out.append(([note], low))
    return out


def inner(line, low):
    """[(вторая скрипка, альт)]: терция и септима (или квинта) ближайшим ходом, без пересечений."""
    out, before = [], None
    for s, (notes, _) in zip(line, low):
        cello, above, c = notes[0], max(notes), s.chord
        tones = [(c.root + t) % 12 for t in c.tones]
        must = tones[1] if len(tones) > 1 else tones[0]
        rest = [t for t in tones if t != must]
        if len(tones) > 3:
            rest = [tones[3], *[t for t in rest if t != tones[3]]]
        best = None
        for viola in range(50, 72):
            if viola % 12 not in tones or viola <= above:
                continue
            for violin in range(max(viola + 3, 56), min(viola + 13, 79)):
                if violin % 12 not in tones or violin % 12 == viola % 12:
                    continue
                pair = {viola % 12, violin % 12}
                cost = (0 if must in pair else 9) + (0 if rest and rest[0] in pair else 2)
                cost += abs(viola - 58) * .12 + abs(violin - 66) * .12
                if before:
                    cost += abs(viola - before[1]) + abs(violin - before[0])
                    cost += 6 * (parallel(before[1], before[2], viola, cello) is not None)
                    cost += 6 * (parallel(before[0], before[2], violin, cello) is not None)
                    cost += 6 * (parallel(before[0], before[1], violin, viola) is not None)
                if best is None or cost < best[0]:
                    best = (cost, violin, viola)
        if best is None:
            best = (0, nearest(tones, 60, 76, 66), nearest(tones, 50, 66, 57))
        before = (best[1], best[2], notes[-1])
        out.append((best[1], best[2]))
    return out


def soprano(line, places, low, middle, alone):
    """Опорные ноты подголоска: дуга на четыре такта, навстречу басу, без параллелей с ним."""
    out, before = [], None
    height = {"calm": 72, "verse": 73, "bridge": 75, "chorus": 80}
    arch = (0, 3, 5, 1)
    for n, s in enumerate(line):
        kind, turn, since = places[s.bar]
        aim = height[kind] + arch[since % 4] + (2 if turn and kind == "chorus" else 0) - (2 if alone else 0)
        c = s.chord
        tones = {(c.root + t) % 12 for t in c.tones}
        third = (c.root + c.tones[1]) % 12 if len(c.tones) > 1 else c.root
        cello, floor = low[n][0][0], middle[n][0] + 2 if not alone else 62
        best = None
        for m in range(max(floor, 62), 89):
            if m % 12 not in tones:
                continue
            cost = abs(m - aim) * .5 + (0 if m % 12 != c.root else .8) - (.6 if m % 12 == third else 0)
            if before:
                move = m - before[0]
                cost += abs(move) * .55 + (1.8 if move == 0 else 0) + (6 if abs(move) > 9 else 0)
                cost += 7 * (parallel(before[0], before[1], m, cello) is not None)
                if not alone:
                    cost += 4 * sum(parallel(before[0], x, m, y) is not None for x, y in zip(middle[n - 1], middle[n]))
                bass_move = cello - before[1]
                cost += .8 * (move * bass_move > 0)            # лучше навстречу басу
            if best is None or cost < best[0]:
                best = (cost, m)
        out.append(best[1] if best else 74)
        before = (out[-1], low[n][0][-1])
    return out


def between(a, b, steps):
    """Проходящая ступень от a к b; рядом стоящим — вспомогательная."""
    way = 1 if b > a else -1
    if b == a:
        way = 1
    m = a + way
    while m % 12 not in steps:
        m += way
    return m


def melody(line, tops, places, flair, middle, low):
    """[(кусок, начало, длина, высота, сила)]: длинные ноты с проходящими к следующей опоре."""
    out = []
    for n, (s, top) in enumerate(zip(line, tops)):
        kind, turn, since = places[s.bar]
        steps = ladder(s.chord, s.signs)
        after = tops[n + 1] if n + 1 < len(line) else top
        lively = flair >= 3 and (kind == "chorus" or turn or kind == "bridge")
        length, at = s.length, s.start
        loud = .56
        if length >= 16 and lively:
            tones = {(s.chord.root + t) % 12 for t in s.chord.tones}
            other = nearest(tones - {top % 12}, 62, 88, top + (4 if after >= top else -4)) or top
            step = between(other, after, steps)
            if flair >= 4 and since % 2:
                parts = [(6, top), (2, between(top, other, steps)), (4, other), (4, step)]
            else:
                parts = [(8, top), (4, other), (4, step)]
        elif length >= 16:
            parts = [(12, top), (4, between(top, after, steps))] if since % 4 == 3 or lively else [(length, top)]
        elif length >= 8 and lively and abs(after - top) > 2:
            parts = [(length - 2 if length % 8 == 0 and flair >= 4 else length - 4, top),
                     (2 if length % 8 == 0 and flair >= 4 else 4, between(top, after, steps))]
        else:
            parts = [(length, top)]
        if len(parts) > 1 and n + 1 < len(line):        # проходящая не должна вести параллелей к новой опоре
            under = [(middle[n][0], middle[n + 1][0]), (middle[n][1], middle[n + 1][1]), (low[n][0][-1], low[n + 1][0][0])]
            size, midi = parts[-1]
            for m in (midi, between(top, after, steps), between(after, after + 1, steps), between(after, after - 1, steps)):
                if all(parallel(m, a, after, b) is None for a, b in under):
                    parts[-1] = (size, m)
                    break
            else:
                parts = [*parts[:-2], (parts[-2][0] + size, parts[-2][1])]
        left = length
        for size, midi in parts:
            size = min(size, left)
            if size > 0:
                out.append([s, at, size, midi, loud])
            at, left = at + size, left - size
        if left > 0:
            out[-1][2] += left
    return out


def plays(kind, turn, since, key, band):
    """Вступает ли партия в этом такте. Одинокой скрипке молчать нечего, кроме пауз для дыхания."""
    few = sum(1 for k in ORDER if band[k]) <= 2
    if kind == "calm":
        return since >= 2 or key in ("viola", "cello") or few and since >= 1
    if kind == "verse" and turn == 0:
        if key == "violin1":
            return since >= 4
        if key == "bass":
            return since >= 4
        return since >= 0 if not few else since >= 4
    return True


def write(score, band, style="pop", flair=3):
    """[Part] к готовой партитуре фортепиано. Пустой состав — пустой список."""
    band = band_of(band)
    if not any(band.values()) or not score.harmony or not score.measures:
        return []
    line = spots(score)
    if not line:
        return []
    places = places_of(score.measures)
    plucked = PLUCK.get(style, ()) if flair >= 2 else ()

    def sings(s):
        """Контрабас держит низ, и виолончель свободна петь: второй куплет, бридж."""
        kind, turn, _ = places[s.bar]
        return bool(band["bass"]) and kind in ("verse", "bridge") and turn and flair >= 3 \
            and "cello" not in plucked and s.bar < len(score.measures) - 1
    low = basses(line, places, band["bass"] > 0, sings)
    middle = inner(line, low)
    alone = not (band["violin2"] or band["viola"])
    tops = soprano(line, places, low, middle, alone)
    last = len(score.measures) - 1
    events = {key: [[] for _ in score.measures] for key in ORDER}

    def add(key, s, at, size, midi, loud):
        kind, turn, since = places[s.bar]
        if s.bar != last and not plays(kind, turn, since, key, band):
            return
        lowest, highest = REACH[key]
        while midi < lowest:
            midi += 12
        while midi > highest:
            midi -= 12
        events[key][s.bar].append([at, size, midi, s, loud])

    for s, at, size, midi, loud in melody(line, tops, places, flair, middle, low):
        if s.bar == last:
            continue
        add("violin1", s, at, size, midi, loud)
    for n, s in enumerate(line):
        kind, turn, since = places[s.bar]
        voice, bass = low[n]
        cello = voice[0]
        violin, viola = middle[n]
        if s.bar == last:
            if s.start == 0 or not events["cello"][last]:
                whole = score.measures[last].beats * score.unit
                for key, midi in (("violin1", tops[n]), ("violin2", violin), ("viola", viola), ("cello", cello), ("bass", bass)):
                    add(key, s, 0, whole, midi, .5)
            continue
        pulse = kind == "chorus" and flair >= 4 and score.bpm < 150 and (style in ("pop", "rock", "classic"))
        for key, midi in (("violin2", violin), ("viola", viola)):
            if pulse and s.length >= 8 and turn:            # второй припев: средние голоса пульсируют восьмыми
                for k in range(0, s.length, 2):
                    add(key, s, s.start + k, 2, midi, .5 if k % 4 == 0 else .42)
            else:
                add(key, s, s.start, s.length, midi, .5)
        if len(voice) > 1:
            half = s.length // 2
            add("cello", s, s.start, half, cello, .56)
            add("cello", s, s.start + half, s.length - half, voice[1], .53)
        elif "cello" in plucked:
            fifth = nearest({(s.chord.root + (s.chord.tones[2] if len(s.chord.tones) > 2 else 7)) % 12}, 36, 60, cello + 4)
            for k in range(0, s.length, 8):
                add("cello", s, s.start + k, min(4, s.length - k), cello if k % 16 == 0 else fifth, .55)
        elif kind == "chorus" and s.length >= 16 and flair >= 3:
            fifth = nearest({(s.chord.root + (s.chord.tones[2] if len(s.chord.tones) > 2 else 7)) % 12}, 36, 60, cello)
            add("cello", s, s.start, 12, cello, .55)
            add("cello", s, s.start + 12, s.length - 12, fifth, .5)
        else:
            add("cello", s, s.start, s.length, cello, .53)
        if "bass" in plucked:
            for k in range(0, s.length, 8):
                add("bass", s, s.start + k, min(4, s.length - k), bass, .55)
        else:
            add("bass", s, s.start, s.length, bass, .52)

    out = []
    for key in ORDER:
        if band[key]:
            out.append(engrave_part(score, key, band[key], events[key], key in plucked))
    for part in out:
        part.only = part.key == "violin1" and not band["violin2"]
    express(score, out, places)
    return out


def engrave_part(score, key, count, events, plucked):
    """События партии → ноты по тактам: паузы, лиги через тактовую черту, ключи."""
    part = Part(key, count)
    total_of = [m.beats * score.unit for m in score.measures]
    for bar, (m, row) in enumerate(zip(score.measures, events)):
        line, at = [], 0
        for start, size, midi, s, loud in sorted(row, key=lambda e: e[0]):
            if start < at:
                continue
            if start > at:
                hold(line, at, start - at, total_of[bar], [])
            size = min(size, total_of[bar] - start)
            hold(line, start, size, total_of[bar], [spelled(midi, s.chord, m.signs, m.minor)], velocity=loud,
                 fermata=bar == len(events) - 1)
            at = start + size
        if at < total_of[bar]:
            hold(line, at, total_of[bar] - at, total_of[bar], [])
        part.measures.append(line)
        part.pluck.append(plucked and bar < len(events) - 1)
    if not plucked:             # та же нота на стыке тактов — под одним смычком, но не дольше двух тактов
        held = 0
        for a, b in zip(part.measures, part.measures[1:]):
            one, two = a[-1], b[0]
            same = one.pitches and two.pitches and one.pitches[0][0] == two.pitches[0][0]
            if same and held < 1 and one.length >= 4 and two.length >= 4 and not two.fermata:
                one.tie_to = two.tie_from = True
                two.pitches = list(one.pitches)
                held += 1
            else:
                held = 0
    part.clefs = clefs(key, part.measures)
    if plucked:
        first = next((i for i, line in enumerate(part.measures) if any(n.pitches for n in line)), None)
        if first is not None:
            part.words[first] = "pizz."
            part.words[len(part.measures) - 1] = "arco"
    return part


def clefs(key, measures):
    """Ключ каждого такта. Меняется, только если новый удобнее хотя бы два такта подряд."""
    if key.startswith("violin"):
        return ["G"] * len(measures)
    base, other, edge = {"viola": ("C3", "G", 74), "cello": ("F", "C4", 61), "bass": ("F", "F", 200)}[key]
    want = []
    for line in measures:
        notes = [p[0] for n in line for p in n.pitches]
        want.append(None if not notes else other if sum(notes) / len(notes) >= edge - 2 and min(notes) >= edge - 9 else base)
    out, now = [], base
    for n, clef in enumerate(want):
        if clef and clef != now:
            near = [w for w in want[n:n + 3] if w][:2]
            if len(near) == 2 and all(w == clef for w in near):
                now = clef
        out.append(now)
    return out


def express(score, parts, places):
    """Сила нот: за основу берётся громкость рояля в том же такте, поэтому нюансы у всех общие."""
    for bar, m in enumerate(score.measures):
        notes = [n for n in m.right + m.left if n.pitches]
        level = sum(n.velocity for n in notes) / len(notes) if notes else .45
        kind, turn, since = places[bar]
        for part in parts:
            for n in part.measures[bar]:
                lift = .03 if part.key == "violin1" else -.03 if part.key in ("violin2", "viola") else 0
                n.velocity = round(max(.2, min(.95, level + lift + (n.velocity - .5) * .5)), 3)


def played(score, parts, when):
    """Что звучит: {партия: [(секунда, длительность, midi, сила, щипком)]}. when(такт, место) → секунды."""
    out = {}
    for part in parts:
        notes, going = [], None
        for bar, line in enumerate(part.measures):
            for n in line:
                a, b = when(bar, n.start), when(bar, n.start + n.length)
                if n.fermata:
                    b = a + (b - a) * 1.5
                if not n.pitches:
                    going = None
                    continue
                midi = n.pitches[0][0]
                if n.tie_from and going is not None and notes[going][2] == midi:
                    notes[going][1] = b - notes[going][0]
                else:
                    notes.append([a, b - a, midi, n.velocity, part.pluck[bar]])
                    going = len(notes) - 1
        out[part.key] = [tuple(x) for x in notes]
    return out
