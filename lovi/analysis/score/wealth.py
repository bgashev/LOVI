"""Гармония побогаче: песня остаётся той же, а между её аккордами появляется движение.

Приёмы те, которыми пользуются живые аккомпаниаторы:
  ход баса        — между аккордами на терцию бас проходит через ступень (C, C/B, Am);
  сектаккорд      — перед ходом на кварту вверх в басу терция, она тянет в следующий бас (C/E, F);
  задержание      — доминанта в конце фразы сначала sus4, потом разрешается;
  минорная IV     — в последнем припеве и в финале светлая субдоминанта на миг темнеет (F, Fm, C);
  своя доминанта  — такт перед припевом заканчивается аккордом, который в этот припев тянет.
Первые два ничего не меняют в самой гармонии и работают с третьей креативности. Остальные с четвёртой: они меняют
ноты, и под голос их включают осознанно. Подряд один и тот же приём не идёт, иначе он становится манерой."""
from ...theory import meaning
from . import lead
from .arrange import BEAT
from .harmony import Chord

PLAIN = ("", "m", "7", "m7", "maj7", "add9", "6")


def places(measures):
    from .accomp import places_of
    return places_of(measures)


def between(low, goal, scale, dark=False):
    """Ступень лада посередине хода баса на терцию; None — не терция или ступени нет. dark — аккорд минорный: из него
    вниз идут через натуральную седьмую (Cm, Cm/B♭, A♭)."""
    away = (goal - low) % 12
    if dark and away in (8, 9):
        return (low - 2) % 12
    if away in (3, 4):
        found = [(low + k) % 12 for k in (2, 1) if (low + k) % 12 in scale and k < away]
    elif away in (8, 9):
        found = [(low - k) % 12 for k in (2, 1) if (low - k) % 12 in scale and k < 12 - away]
    else:
        return None
    return found[0] if found else None


def enrich(measures, segments, style, level):
    """segments того же вида: [[(начало, длина, Chord|None)] каждого такта]."""
    if level < 3 or style not in ("pop", "classic", "rock"):
        return segments
    where = places(measures)
    order = [(n, k, c) for n, parts in enumerate(segments) for k, (_, _, c) in enumerate(parts) if c]
    ahead = {(n, k): (m, two) for (n, k, _), (m, _, two) in zip(order, order[1:])}
    final = max((n for n, (kind, _, _) in enumerate(where) if kind == "chorus"), default=-1)
    closing = {n for n, (kind, turn, _) in enumerate(where) if final >= 0 and turn and kind == "chorus" and turn == where[final][1]}
    closing |= {n for n, (kind, _, _) in enumerate(where) if kind == "calm" and n > final}
    out, last = [], ("", -9)
    for n, (measure, parts) in enumerate(zip(measures, segments)):
        key, fresh, done = lead.key_of(measure), [], ""
        for k, (start, length, chord) in enumerate(parts):
            step = ahead.get((n, k))
            if not chord or not step or length < 2 * BEAT or n + 1 >= len(segments) or done:
                fresh.append((start, length, chord))
                continue
            goes, after = step
            half = length // 2 // BEAT * BEAT
            tail = half if length <= 2 * BEAT or level >= 5 and length == 4 * BEAT else BEAT
            ways = []
            said = meaning.explain(chord.root, chord.quality, key, after.root)
            pulls = said.function == "D" and said.target == after.root and chord.quality in ("", "7") and chord.bass is None
            opens = goes == n + 1 and where[goes][0] == "chorus" and where[goes][2] == 0
            if level >= 4 and pulls and where[n][2] % 4 == 3 and style != "classic":
                ways.append(("задержание", [(start, half, Chord(chord.root, "sus4")), (start + half, length - half, chord)]))
            if level >= 4 and opens and not pulls and not after.quality.startswith(("dim", "m7b5")) and chord.root != after.root:
                ways.append(("доминанта", [(start, half, chord), (start + half, length - half, Chord((after.root + 7) % 12, "7"))]))
            if level >= 4 and n in closing and not key.minor and chord == Chord((key.tonic + 5) % 12, chord.quality) and chord.quality in ("", "add9", "maj7") \
                    and after.root == key.tonic:
                ways.append(("минорная IV", [(start, half, chord), (start + half, length - half, Chord(chord.root, "m6" if level == 5 else "m"))]))
            if chord.bass is None and after.bass is None and chord.quality in PLAIN and not (style == "rock" and level < 4):
                third = (chord.root + chord.tones[1]) % 12
                walk = between(chord.root, after.root, key.scale, chord.quality.startswith("m") and chord.quality != "maj7")
                if walk is not None and walk not in {(chord.root + t) % 12 for t in chord.tones}:
                    ways.append(("ход баса", [(start, length - tail, chord), (start + length - tail, tail, Chord(chord.root, chord.quality, walk))]))
                elif (after.root - chord.root) % 12 == 5 and (after.root - third) % 12 in (1, 2) and chord.quality in ("", "m", "add9") and n % 2:
                    ways.append(("сектаккорд", [(start, length - half, chord), (start + length - half, half, Chord(chord.root, chord.quality, third))]))
            way = next((w for w in ways if not (w[0] == last[0] and n - last[1] < 2)), None)
            if way is None:
                fresh.append((start, length, chord))
                continue
            done, last = way[0], (way[0], n)
            fresh += way[1]
        out.append(fresh)
    return out
