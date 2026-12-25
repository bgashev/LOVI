"""Стиль аккомпанемента: поп (accomp.py, bold.py), джаз, классика, рок, босса-нова, лоу-фай.

Стиль меняет три вещи:
  гармонию — джаз, босса и лоу-фай надстраивают септимы и нону, с третьей креативности джаз и босса
             раскладывают доминанту в оборот ii–V; классика и рок, наоборот, снимают лишние краски;
             в классике доминанта идёт в тонику с септимой, а с четвёртой креативности — с задержанием;
  фактуру  — шагающий бас и аккорды без баса, альбертиевы басы и вальс, октавная пульсация, бас и синкопы босса-новы;
  подачу   — свинг, педаль, общий уровень громкости.
Креативность 1–2 — ровное сопровождение, с третьей у правой руки своя мелодия (линия из bold.py).
Время в шестнадцатых (доля = 4)."""
from ...theory import meaning
from . import lead
from .accomp import bass_tones, lift
from .arrange import BEAT, _chord_notes, hold
from .bold import ladder, step, tune, under
from .harmony import Chord

NAMES = {"pop": "Поп", "jazz": "Джаз", "classic": "Классика", "rock": "Рок", "bossa": "Босса", "lofi": "Лоу-фай"}
RICH = ("jazz", "bossa", "lofi")
PEDAL = {"jazz": 1, "bossa": 1, "rock": 1, "classic": 2}      # не глубже: иначе бас расплывётся
SOFT = {"rock": (1.0, .05), "bossa": (.75, .09), "lofi": (.5, .17), "jazz": (.85, .06), "classic": (1.0, 0)}
WALK = 84                       # медленнее джаз — баллада: без свинга и шагающего баса


def style_of(value):
    return value if value in NAMES else "pop"


def swings(style, bpm):
    return style == "jazz" and WALK <= bpm <= 230


# --- гармония -----------------------------------------------------------------------------
def small(quality):
    return quality.startswith(("m", "dim")) and not quality.startswith("maj")


def dressed(chord, key, after, style, level):
    """Тот же аккорд в одежде стиля."""
    q, root = chord.quality, chord.root
    said = meaning.explain(root, q, key, after)
    pulls = said.function == "D" and not small(q) and said.target is not None
    if style in RICH:
        if q in ("", "add9"):
            if pulls:
                q = "7"
            else:
                q = "7" if (root + 11) % 12 not in key.scale and (root + 10) % 12 in key.scale else "maj7"
        elif q == "m":
            q = "m7"
        elif q == "dim":
            q = "m7b5" if (root + 10) % 12 in key.scale else "dim7"
    else:
        if q in ("add9", "6", "maj7", "sus2"):
            q = ""
        elif q in ("m7", "m6"):
            q = "m"
        elif q == "9":
            q = "7"
        if style == "classic":
            if q == "7" and not pulls:
                q = ""
            elif q == "" and pulls and level >= 2 and after == said.target:
                q = "7"
    return Chord(root, q, chord.bass)


def colour(measures, segments, style, level):
    """Гармония песни в стиле: segments того же вида, что вернул arrange.spans."""
    if style == "pop":
        return segments
    order = [(n, k, c) for n, parts in enumerate(segments) for k, (_, _, c) in enumerate(parts) if c]
    ahead, turn = {}, 0
    for (n, k, one), (_, _, two) in zip(order, order[1:]):
        ahead[n, k] = two
    out = []
    for n, (measure, parts) in enumerate(zip(measures, segments)):
        key, fresh = lead.key_of(measure), []
        for k, (start, length, chord) in enumerate(parts):
            if not chord:
                fresh.append((start, length, None))
                continue
            after = ahead.get((n, k))
            new = dressed(chord, key, after.root if after else None, style, level)
            half = length // 2 // BEAT * BEAT
            home = after is not None and after.root == (new.root + 5) % 12 and new.quality in ("7", "9")
            split = home and length >= 2 * BEAT and chord.bass is None and n + 1 < len(segments)
            before = fresh[-1][2] if fresh else next((c for _, _, c in reversed(out[-1]) if c), None) if out else None
            if split and style in ("jazz", "bossa") and level >= 3 \
                    and not (before and before.root == (new.root + 7) % 12):
                second = Chord((new.root + 7) % 12, "m7b5" if small(after.quality) else "m7")
                turn += 1
                rest = length - half
                fresh.append((start, half, second))
                # на пятёрке через раз доминанту в конце подменяет тритоновая: бас сползает на полтона
                if style == "jazz" and level == 5 and turn % 2 == 0 and rest >= 2 * BEAT:
                    fresh.append((start + half, rest - BEAT, new))
                    fresh.append((start + length - BEAT, BEAT, Chord((new.root + 6) % 12, "7")))
                else:
                    fresh.append((start + half, rest, new))
            elif split and style == "classic" and level >= 4 and n % 4 == 3:
                fresh += [(start, half, Chord(new.root, "sus4")), (start + half, length - half, new)]
            else:
                fresh.append((start, length, new))
        joined = []
        for part in fresh:
            if joined and joined[-1][2] == part[2]:
                joined[-1] = (joined[-1][0], joined[-1][1] + part[1], part[2])
            else:
                joined.append(part)
        out.append(joined)
    return out


# --- аккорды без баса ---------------------------------------------------------------------
def tones_of(chord, signs, level):
    """Классы высот для правой: терция и септима обязательно, дальше нона, квинта или терцдецима."""
    root, t, inside = chord.root, chord.tones, ladder(chord, signs)
    must = [t[1], t[3] if len(t) > 3 else t[2]] if len(t) > 2 else list(t)
    if chord.quality in ("m7b5", "dim7", "dim"):
        extra = [t[2], 0]
    elif chord.quality in ("7", "9"):
        nine = 2 if (root + 2) % 12 in inside else 1 if (root + 1) % 12 in inside and level >= 3 else 0
        extra = [nine, 9 if (root + 9) % 12 in inside and level >= 3 else 7]
    else:
        extra = [2 if (root + 2) % 12 in inside else 0, 7]
    out = []
    for tone in must + (extra if level >= 2 else extra[-1:]):
        if (root + tone) % 12 not in out:
            out.append((root + tone) % 12)
    return out


def comp(player, classes, floor):
    """Ближайшее к прошлому расположение: рука почти не двигается."""
    options = []
    for turn in range(len(classes)):
        for base in range(max(52, floor + 1), 76):
            if base % 12 != classes[turn]:
                continue
            notes = [base]
            for c in sorted(classes, key=lambda c: (c - classes[turn]) % 12)[1:]:
                notes.append(base + (c - classes[turn]) % 12)
            options.append(notes)
    near = player.comped

    def cost(notes):
        out = abs(sum(notes) / len(notes) - 65) * (.35 if near else 1)
        if near:
            out += sum(min(abs(n - o) for o in near) for n in notes) + abs(notes[-1] - near[-1])
        return out + 7 * (len(notes) > 1 and notes[-1] - notes[-2] == 1)      # полутон сверху режет слух
    player.comped = min(options, key=cost)
    return list(player.comped)


def beneath(top, classes, floor, count):
    """Тоны под мелодией: сперва терция и септима, в пределах октавы."""
    pool = [m for m in range(top - 3, max(floor, top - 13), -1) if m % 12 in classes and m % 12 != top % 12]
    pool.sort(key=lambda m: (classes.index(m % 12), -m))
    pick = []
    for m in pool:
        if all(m % 12 != x % 12 and abs(m - x) > 1 for x in pick):
            pick.append(m)
    return sorted(pick[:count])


# --- ритм мелодии -------------------------------------------------------------------------
SONG = {
    "jazz": {
        "calm": {3: ((16,), (8, 8)), 4: ((8, 8), (6, 2, 8)), 5: ((6, 2, 8), (4, 2, 2, 8))},
        "verse": {3: ((8, 8), (6, 2, 8), (8, 4, 4), (6, 10)), 4: ((4, 2, 2, 8), (6, 2, 8), (2, 2, 2, 2, 8), (6, 10)),
                  5: ((2, 2, 2, 2, 4, 4), (6, 2, 8), (2, 2, 2, 2, 2, 2, 4), (6, 2, 8))},
        "chorus": {3: ((6, 2, 8), (4, 4, 8), (6, 2, 4, 4), (6, 10)), 4: ((2, 2, 4, 6, 2), (6, 2, 8), (2, 2, 2, 2, 4, 4), (6, 10)),
                   5: ((2, 2, 2, 2, 2, 2, 4), (4, 2, 2, 6, 2), (2,) * 8, (6, 2, 8))},
        "bridge": {3: ((8, 8), (6, 10)), 4: ((6, 2, 4, 4), (6, 10)), 5: ((4, 2, 2, 2, 2, 4), (6, 2, 8))}},
    "classic": {
        "calm": {3: ((8, 8), (16,)), 4: ((8, 4, 4), (8, 8)), 5: ((6, 2, 8), (4, 4, 8))},
        "verse": {3: ((8, 4, 4), (8, 8), (8, 4, 4), (12, 4)), 4: ((6, 2, 4, 4), (4, 4, 8), (6, 2, 4, 4), (4, 2, 2, 8)),
                  5: ((6, 2, 2, 2, 2, 2), (4, 2, 2, 8), (6, 2, 2, 2, 2, 2), (4, 4, 8))},
        "chorus": {3: ((4, 4, 8), (4, 4, 4, 4), (4, 4, 8), (8, 8)), 4: ((8, 2, 2, 2, 2), (4, 4, 8), (8, 2, 2, 2, 2), (4, 4, 8)),
                   5: ((4, 1, 1, 1, 1, 4, 2, 2), (2, 2, 2, 2, 8), (4, 1, 1, 1, 1, 4, 2, 2), (2, 2, 4, 8))},
        "bridge": {3: ((4, 4, 4, 4), (8, 8)), 4: ((2, 2, 2, 2, 4, 4), (4, 4, 8)), 5: ((2,) * 8, (2, 2, 2, 2, 8))}},
    "rock": {
        "calm": {3: ((8, 8), (16,)), 4: ((8, 4, 4), (8, 8)), 5: ((4, 4, 8), (8, 4, 4))},
        "verse": {3: ((8, 8), (8, 4, 4)), 4: ((4, 4, 8), (4, 2, 2, 8)), 5: ((4, 2, 2, 4, 4), (2, 2, 4, 8))},
        "chorus": {3: ((4, 4, 4, 4), (8, 8)), 4: ((4, 4, 4, 2, 2), (4, 4, 8)), 5: ((4, 2, 2, 4, 2, 2), (4, 2, 2, 4, 4))},
        "bridge": {3: ((8, 8), (4, 4, 8)), 4: ((4, 4, 4, 4), (4, 4, 8)), 5: ((2, 2, 4, 2, 2, 4), (4, 4, 4, 4))}},
    "bossa": {
        "calm": {3: ((16,), (8, 8)), 4: ((8, 8), (6, 10)), 5: ((6, 6, 4), (6, 10))},
        "verse": {3: ((6, 6, 4), (4, 12)), 4: ((4, 2, 6, 4), (4, 6, 6)), 5: ((4, 2, 2, 4, 4), (2, 2, 6, 6))},
        "chorus": {3: ((6, 6, 4), (4, 6, 6)), 4: ((4, 2, 4, 2, 4), (4, 6, 2, 4)), 5: ((2, 2, 2, 4, 2, 4), (4, 2, 4, 2, 4))},
        "bridge": {3: ((8, 8), (6, 10)), 4: ((6, 6, 4), (4, 12)), 5: ((4, 2, 6, 4), (6, 10))}},
    "lofi": {
        "calm": {3: ((16,), (16,)), 4: ((16,), (8, 8)), 5: ((8, 8), (16,))},
        "verse": {3: ((8, 8), (16,)), 4: ((4, 4, 8), (8, 8)), 5: ((4, 2, 2, 8), (4, 4, 8))},
        "chorus": {3: ((8, 4, 4), (8, 8)), 4: ((4, 2, 2, 8), (6, 2, 8)), 5: ((4, 2, 2, 4, 4), (2, 2, 4, 8))},
        "bridge": {3: ((16,), (8, 8)), 4: ((8, 8), (4, 4, 8)), 5: ((4, 4, 8), (4, 2, 2, 8))}},
}
HITS = {        # где правая берёт аккорд, пока мелодии нет: стиль → креативность → чётный и нечётный такт
    "jazz": {1: (((0, 8), (8, 8)), ((0, 8), (8, 8))), 2: (((0, 4), (6, 8)), ((2, 4), (10, 6)))},
    "bossa": {1: (((0, 6), (6, 10)), ((0, 6), (6, 10))), 2: (((0, 4), (6, 4), (12, 4)), ((4, 4), (10, 6)))},
    "lofi": {1: (((0, 16),), ((0, 16),)), 2: (((0, 8), (10, 6)), ((0, 6), (6, 10)))},
    "rock": {1: (((0, 8), (8, 8)), ((0, 8), (8, 8))), 2: (((0, 8), (8, 4), (12, 4)), ((0, 4), (4, 4), (8, 4), (12, 2), (14, 2)))},
    "classic": {1: (((0, 8), (8, 8)), ((0, 16),)), 2: (((0, 8), (8, 4), (12, 4)), ((0, 8), (8, 8)))},
}


def spelled_rhythm(style):
    """Мотив повторяется каждые четыре такта; если задано два — они чередуются."""
    return {kind: {level: tuple(bars[k % len(bars)] for k in range(4)) for level, bars in levels.items()}
            for kind, levels in SONG[style].items()}


READY = {style: spelled_rhythm(style) for style in SONG}


# --- левая рука ---------------------------------------------------------------------------
def walk(base, chord, target, beats, steps, chromatic, bar):
    """Шагающий бас: тон на долю, последняя доля подводит к следующему басу."""
    tones = {(chord.root + t) % 12 for t in chord.tones}
    if target is None:
        target = base
    way = 1 if target > base or target == base and bar % 2 == 0 else -1
    if base + 9 * way > 55 or base + 9 * way < 31:
        way = -way
    line = [base]
    while len(line) < beats - 1:
        line.append(step(line[-1], tones, way))
    if beats > 1:
        last = line[-1]
        near = [target - 1, target + 1] if chromatic else \
            [step(target, steps, -1), step(target, steps, 1)]
        near = [m for m in near if m != last] or near
        line.append(min(near, key=lambda m: abs(m - last)) if beats > 2 or target != base
                    else step(base, tones, way))
    return line


def close(chord, base):
    """(низ, середина, верх) трезвучия в тесном расположении для альбертиевых басов."""
    low = base + 12 if base < 43 else base
    tones = {(chord.root + t) % 12 for t in chord.tones}
    if len(chord.tones) > 3 and chord.quality == "7":          # в доминанте важнее терция и септима
        tones.discard((chord.root + 7) % 12)
    middle = step(low, tones, 1)
    return low, middle, step(middle, tones, 1)


def left_hand(player, style, chord, signs, length, bar, level, after):
    """[(длина, ноты, сила)] левой: кусок с аккордом, повторяется до конца куска."""
    base, kind = player.hands.low(chord), player.kind
    fifth, octave, tenth = bass_tones(chord, base, 127)
    quick = player.bpm > 140
    if style == "jazz":
        target = player.hands.low(after) if after else None
        swing = swings(style, player.bpm)
        seventh = next((base + (chord.root + t - base) % 12 for t in chord.tones if t in (9, 10, 11)), fifth)
        shell = [base, seventh] if seventh - base > 5 else [base, tenth]
        if swing and (kind == "chorus" and level >= 2 or kind == "verse" and level == 5):
            line = walk(base, chord, target, length // BEAT, ladder(chord, signs), level >= 4, bar)
            return [(BEAT, [m], .56 if n % 2 == 0 else .52) for n, m in enumerate(line)]
        if kind in ("calm", "bridge") or not swing:
            if level == 1:
                return [(8, [base], .5), (8, [fifth], .44)]
            return [(BEAT, [base], .5), (BEAT, [fifth], .4), (8, [tenth], .42)]
        if level == 1:
            return [(8, [base], .54), (8, [fifth], .48)]
        if level == 2:
            return [(8, [base], .54), (6, [fifth], .48), (2, [octave], .42)]
        return [(8, shell, .5), (8, [fifth] if level == 3 else [octave, tenth] if tenth - octave <= 5 and tenth <= 62 else [fifth, octave], .44)]
    if style == "bossa":
        under_fifth = fifth - 12 if fifth - 12 >= 33 else fifth
        if kind == "calm" or level == 1:
            return [(8, [base], .52), (8, [under_fifth], .46)]
        if length < 12:
            return [(6, [base], .55), (2, [fifth], .44)]
        lead_in = [base]
        if after and after != chord and level >= 4 and length % 16 == 0:
            target = player.hands.low(after)
            lead_in = [target - 1 if target > base or level < 5 else target + 1]
        return [(6, [base], .55), (2, [under_fifth], .44), (6, [under_fifth], .52), (2, lead_in, .44)][
            :3 if length % 16 == 12 else 4]
    if style == "lofi":
        if level == 1 or kind == "calm":
            return [(16, [base, fifth], .48)]
        if kind == "chorus":
            return [(6, [base], .55), (2, [base], .4), (8, [fifth], .46)]
        return [(BEAT, [base], .52), (BEAT, [fifth], .4), (8, [tenth], .42)] if bar % 2 == 0 or level < 4 else \
            [(BEAT, [base], .52), (2, [fifth], .38), (2, [octave], .38), (8, [tenth], .42)]
    if style == "rock":
        size = BEAT if quick else 2
        if kind == "calm" or level == 1:
            return [(8, [base, fifth], .52)]
        if kind == "bridge":
            return [(BEAT, [base, octave] if n == 0 else [m], .52) for n, m in enumerate((base, fifth, octave, fifth))]
        if kind == "verse":
            if level <= 3:
                return [(size, [base], .56 if n % 4 == 0 else .46) for n in range(8)]
            return [(size, [m], .56 if n % 4 == 0 else .46) for n, m in
                    enumerate((base, base, octave, base, fifth, base, octave, base))]
        if level <= 3:
            return [(BEAT, [base, octave], .62)]
        return [(size, [base, octave] if n % 4 == 0 else [octave if n % 2 else base], .62 if n % 4 == 0 else .5)
                for n in range(8)]
    # классика
    low, middle, high = close(chord, base)
    size = BEAT if quick else 2
    if player.three and kind != "calm":                         # на три — вальс
        return [(BEAT, [base], .52), (BEAT, [middle, high], .38), (BEAT, [middle, high], .36)]
    if kind == "calm" or level == 1:
        return [(8, [base, tenth] if tenth - base <= 16 and level > 1 else [base, octave], .46)]
    if kind == "bridge":
        return [(BEAT, [low], .46), (BEAT, [middle, high], .38)]
    if kind == "verse":
        if level == 5 and player.bpm <= 88:
            size = 1
        return [(size, [m], .46 if n == 0 else .36) for n, m in enumerate((low, high, middle, high))]
    wave = (base, fifth, octave, tenth, octave, fifth) if length % 16 == 12 else \
        (base, fifth, octave, tenth, octave, tenth, octave, fifth)
    return [(size, [base, octave] if n == 0 and level >= 4 else [m], .56 if n == 0 else .42) for n, m in enumerate(wave)]


# --- запись такта -------------------------------------------------------------------------
def lay(line, events, start, length, total, chord, measure):
    """Записать события руки в кусок такта: наложения обрезать, пустое закрыть паузами."""
    end, at = start + length, start
    events = sorted((e for e in events if start <= e[0] < end and e[2]), key=lambda e: e[0])
    for n, (begin, size, midis, loud, roll) in enumerate(events):
        stop = min(begin + size, end, events[n + 1][0] if n + 1 < len(events) else end)
        if begin > at:
            hold(line, at, begin - at, total, [])
        if stop > begin:
            hold(line, begin, stop - begin, total, _chord_notes(sorted(set(midis)), chord, measure),
                 velocity=loud, roll=roll)
        at = max(at, stop)
    if at < end:
        hold(line, at, end - at, total, [])


def pentatonic(measure):
    key = lead.key_of(measure)
    return {(key.tonic + s) % 12 for s in ((0, 3, 5, 7, 10) if key.minor else (0, 2, 4, 7, 9))}


def write_bar(player, measure, parts, bar, level, ahead, opens):
    """Как bold.write_bar, но в стиле player.style."""
    style, kind, signs = player.style, player.kind, measure.signs
    total = measure.beats * BEAT
    player.three = measure.beats % 3 == 0
    rich, sung = style in RICH, level >= 3
    line = tune(player, measure, parts, bar, level, READY[style]) if sung else []
    if style == "jazz" and level >= 4 and (bar % 4 == 1 or level == 5 and bar % 2):                      # подход к опорной ноте на полтона снизу
        for n in range(1, len(line) - 1):
            goal = line[n + 1]
            if line[n][1] == 2 and goal[1] >= BEAT and line[n][3] == goal[3] and line[n - 1][2] != goal[2] - 1:
                line[n][2] = goal[2] - 1
                break
    for spot, (start, length, chord) in enumerate(parts):
        if not chord:
            hold(measure.right, start, length, total, [])
            hold(measure.left, start, length, total, [])
            continue
        high = player.hands.voicing(chord) if not sung else None
        after = parts[spot + 1][2] if spot + 1 < len(parts) else ahead
        cells = left_hand(player, style, chord, signs, length, bar, level, after)
        left, at, n = [], start, 0
        while at < start + length:
            size, midis, loud = cells[n % len(cells)]
            left.append((at, size, midis, loud, False))
            at, n = at + size, n + 1
        walking = style == "jazz" and all(size == BEAT and len(m) == 1 for size, m, _ in cells)
        if not walking:
            measure.pedal.append(start)
        lay(measure.left, left, start, length, total, chord, measure)
        floor = max(m for e in left for m in e[2])
        classes = tones_of(chord, signs, level) if rich else None
        right = []
        if not sung:
            if rich:
                shape = comp(player, classes, floor)
            else:
                shape = lift(high, floor)
                if style == "rock" and kind == "chorus" and shape[-1] - 12 > floor:
                    shape = [shape[-1] - 12, *shape]        # верх удвоен октавой: звучит шире
                    shape = shape if shape[-1] - shape[0] <= 12 else shape[1:]
            plan = HITS[style][1 if kind == "calm" else level][bar % 2]
            hits = [(max(a, start), b) for a, b in plan if start <= a < start + length]
            if not hits or hits[0][0] > start and (length < total or level == 1):
                hits = [(start, (hits[0][0] - start) if hits else length), *hits]
            for n, (a, size) in enumerate(hits):
                right.append((a, size, shape, .52 if n == 0 else .47, style == "lofi" and n == 0 or kind == "calm" and n == 0))
        else:
            known = player.hands.find(chord)
            leading = known[3]["lead"] if known else None
            mine = [x for x in line if start <= x[0] < start + length]
            for n, (a, size, top, _) in enumerate(mine):
                while top <= floor + 2:
                    top += 12
                strong = n == 0 or size >= BEAT
                loud = .6 if size >= BEAT else .53
                if rich:
                    count = 3 if n == 0 else 2 if size >= 6 and level >= 4 else 0
                    chordal = beneath(top, classes, floor, count)
                elif style == "rock":
                    count = 2 if strong and kind == "chorus" else 2 if n == 0 else 0
                    chordal = under(top, chord, floor, count, leading)
                    if kind == "chorus" and strong and top - 12 > floor:
                        chordal = [top - 12, *(m for m in chordal if m > top - 10)][:2]
                else:
                    count = (2 if kind == "chorus" else 1) if n == 0 else 1 if size >= BEAT and level >= 4 else 0
                    chordal = under(top, chord, floor, count, leading)
                    if player.final and strong and top - 12 > floor:
                        chordal = [top - 12, *(m for m in chordal if m > top - 10)][:2]
                roll = style == "lofi" and n == 0 and len(chordal) > 1
                if style in ("lofi", "bossa") and size >= 8:       # под длинной нотой аккорд отвечает в синкопу
                    inner = beneath(top, classes, floor, 3)
                    right.append((a, 6, [*chordal, top], loud, roll))
                    right.append((a + 6, size - 6, inner, .4, False))
                else:
                    right.append((a, size, [*chordal, top], loud, roll))
            if style == "rock" and level >= 4 and bar % 4 == 3 and spot == len(parts) - 1 and length >= 8:
                steps, cut = pentatonic(measure), start + length - 8       # конец фразы: пентатоника вверх к следующей
                size, note = BEAT if player.bpm > 150 else 2, max(floor + 3, (player.voice or 74) - 7)
                right = [(a, min(s, cut - a), m, v, r) for a, s, m, v, r in right if a < cut]
                note = step(note, steps, 1)
                for k in range(8 // size):
                    right.append((cut + k * size, size, [note], .5 + .02 * k, False))
                    note = step(note, steps, 1)
        lay(measure.right, right, start, length, total, chord, measure)
