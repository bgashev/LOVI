"""Мост между нотами и теорией (lovi/theory): гармония партитуры, её план и проверка."""
from ...theory import meaning, voices
from . import spelling


def key_of(measure):
    """Тональность такта: знаки при ключе + лад."""
    step, alter = spelling.TONICS[measure.signs]
    tonic = spelling.pc(step, alter)
    return meaning.Key((tonic - 3) % 12 if measure.minor else tonic, measure.minor)


def harmony(measures, segments, unit=4):
    """[(тик от начала, номер такта, Chord, Key)] — только смены аккорда."""
    out, offset = [], 0
    for index, (measure, parts) in enumerate(zip(measures, segments)):
        for start, _, chord in parts:
            if chord and (not out or out[-1][2] != chord):
                out.append((offset + start, index, chord, key_of(measure)))
        offset += measure.beats * unit
    return out


def facts(line, n):
    """Что важно для голосов: вводный тон, септима и разрешается ли аккорд в тонику."""
    _, _, chord, key = line[n]
    after = line[n + 1][2].root if n + 1 < len(line) else None
    now = meaning.explain(chord.root, chord.quality, key, after)
    tones = {(chord.root + t) % 12 for t in chord.tones}
    goal = now.target if now.function == "D" else None
    lead = (goal + 11) % 12 if goal is not None else None
    seventh = next(((chord.root + t) % 12 for t in chord.tones if t in (9, 10)
                    and chord.quality in ("7", "9", "m7", "m7b5", "dim7")), None)
    return {"lead": lead if lead in tones else None, "seventh": seventh,
            "resolves": goal is not None and after == goal}


def plan(line, hands, above=None, high=False):
    """[ноты правой руки] на каждую смену аккорда. above(аккорд, бас) — выше чего держаться;
    high — левая занимает середину, правая живёт октавой выше."""
    items = []
    for n, (_, _, chord, _) in enumerate(line):
        bass = hands.low(chord)
        item = {"root": chord.root, "tones": chord.tones, "bass": bass, **facts(line, n)}
        if above:
            item["floor"] = above(chord, bass) + 1
        items.append(item)
    if high:
        return voices.plan(items, 60, 82, 70)
    return voices.plan(items)


def review(score):
    """[voices.Issue] написанной партитуры."""
    offsets, total = [], 0
    for m in score.measures:
        offsets.append(total)
        total += m.beats * score.unit
    rolled = {(i, line, k) for i, m in enumerate(score.measures) for line, notes in enumerate(m.lines)       # линии: левая, правая
              for k, n in enumerate(notes) if n.roll}
    events = sorted((tick, tick + length, 1 - line % 2, pitches, (i, line, spot) in rolled)
                    for i, line, spot, tick, length, pitches, _ in score.notes())

    def bar_of(t):
        return max(0, next((i for i, o in enumerate(offsets) if o > t), len(offsets)) - 1)

    line = score.harmony
    changes = [(line[n][0], facts(line, n)) for n in range(len(line))]
    return voices.check(events, changes, bar_of, lambda t: (t - offsets[bar_of(t)]) / score.unit)


def polish(score, rounds=3):
    """Убрать оставшиеся параллели мелодии с басом: последняя нота перед сменой уступает место."""
    from .arrange import spelled
    line = {tick: (chord, key) for tick, _, chord, key in score.harmony}
    order = sorted(line)
    for _ in range(rounds):
        bad = [i for i in review(score) if i.kind == "parallel"]
        if not bad:
            return score
        starts, total = [], 0
        for m in score.measures:
            starts.append(total)
            total += m.beats * score.unit
        every = score.notes()
        right = sorted((n for n in every if n[1] % 2), key=lambda n: n[3])
        left = [n for n in every if not n[1] % 2]
        for issue in bad:
            t = starts[issue.bar] + round(issue.at * score.unit)
            last = next((n for n in reversed(right) if n[3] < t), None)
            now = next((n for n in right if n[3] <= t < n[3] + n[4]), None)
            old = max((o for o in order if o < t), default=None)
            low, new = (next((min(n[5]) for n in left if n[3] <= x < n[3] + n[4]), None) for x in (old, t)) \
                if old is not None else (None, None)
            if None in (last, now, low, new):
                continue
            index, voice, spot, _, _, pitches, _ = last
            chord, key = line[old]
            top, goal, rest = max(pitches), max(now[5]), sorted(pitches)[:-1]
            tones = {(chord.root + c) % 12 for c in chord.tones}
            ways = [m for d in range(1, 8) for m in (top + d, top - d)
                    if m % 12 in (tones if rest or d > 2 else set(key.scale) | tones)]
            ways = [m for m in ways if not rest or 2 < m - rest[-1] and m - rest[0] <= voices.RIGHT]
            pick = next((m for m in ways if m > low + 12 and m != goal
                         and voices.parallel(m, low, goal, new) is None), None)
            if pick is None and rest and voices.parallel(rest[-1], low, goal, new) is None:
                fresh = rest
            elif pick is None:
                continue
            else:
                fresh = [*rest, pick]
            for i, k in score.chain(index, voice, spot):
                m = score.measures[i]
                m.lines[voice][k].pitches = [spelled(p, chord, m.signs, m.minor) for p in fresh]
    return score
