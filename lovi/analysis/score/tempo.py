"""Живой темп на листе: пометки rit., accel., a tempo, rubato и новый темп. Без Qt.

Ноты всегда стоят на долях, а то, как доли дышали, пишется словами, как в печатных нотах."""
import statistics

BEND = .12          # на столько должен измениться темп, чтобы это заметил слушатель
SAME = .06          # в этих пределах темп считается прежним
STAY = 4            # тактов: новый темп — это надолго, а не вздох в конце фразы


def lengths(bars, beats):
    """[[секунд в каждой доле такта]]."""
    from .detail import Ruler
    marks = Ruler(bars, beats).marks
    out, at = [], 0
    for bar in bars:
        out.append([max(.05, marks[k + 1] - marks[k]) for k in range(at, at + bar.beats)])
        at += bar.beats
    return out


def marks(spans, bpm):
    """{номер такта: [(доля, вид, темп)]}; вид — "tempo", "rit", "accel", "back", "rubato"."""
    pace = [60 / statistics.median(s) for s in spans]
    if len(pace) < 3:
        return {}
    out = {}

    def put(bar, beat, kind, value=0):
        out.setdefault(bar, []).append((beat, kind, int(round(value))))

    home, i = statistics.median(pace[:STAY]), 1
    if abs(home / bpm - 1) > BEND:
        put(0, 0, "tempo", home)
    while i < len(pace):
        change = pace[i] / home - 1
        if abs(change) <= SAME * 1.4:
            i += 1
            continue
        ahead = pace[i:i + STAY]
        steady = len(ahead) == STAY and all(abs(p / statistics.median(ahead) - 1) <= SAME for p in ahead)
        if steady and abs(statistics.median(ahead) / home - 1) > BEND * .8:
            home = statistics.median(ahead)          # темп сменился сразу и надолго
            put(i, 0, "tempo", home)
            i += STAY
            continue
        j, far = i, pace[i]                          # изгиб: до возврата или до нового ровного места
        while j < len(pace) and abs(pace[j] / home - 1) > SAME:
            if j > i and len(pace) - j >= STAY and all(
                    abs(p / statistics.median(pace[j:j + STAY]) - 1) <= SAME / 2 for p in pace[j:j + STAY]):
                break
            far = min(far, pace[j]) if change < 0 else max(far, pace[j])
            j += 1
        if abs(far / home - 1) > BEND:
            slow = far < home
            beat = next((k for k, s in enumerate(spans[i]) if (60 / s < home * (1 - SAME)) == slow
                         and abs(60 / s / home - 1) > SAME), 0)
            put(i, beat, "rit" if slow else "accel")
            if j < len(pace):
                if abs(pace[j] / home - 1) <= SAME:
                    put(j, 0, "back")
                else:
                    home = statistics.median(pace[j:j + STAY])
                    put(j, 0, "tempo", home)
        i = max(j, i + 1)
    count = sum(kind in ("rit", "accel") for items in out.values() for _, kind, _ in items)
    if count >= 4 and count >= len(pace) / 10:         # дышит вся пьеса: пометка в каждой строке только мешает
        return {0: [(0, "rubato", 0)]}
    return out


WORDS = {"rit": "rit.", "accel": "accel.", "back": "a tempo", "rubato": "rubato"}


def feel(cuts, places):
    """«compound» (6/8, 9/8, 12/8), «swing» или "" — чем на самом деле являются триоли.

    places — доли от удара у каждой ноты, по ударам. Сплошные триоли со средней нотой — это
    размер на восьмых; пара «длинная-короткая» без средней — свинг, его пишут ровными восьмыми."""
    split = [(c, p) for c, p in zip(cuts, places) if c > 1]
    third = [p for c, p in split if c == 3]
    if len(third) < 12 or len(third) < .7 * len(split):
        return ""
    second = sum(any(abs(x - 1 / 3) < .1 for x in p) for p in third)
    late = sum(any(abs(x - 2 / 3) < .1 for x in p) for p in third)
    if second >= .4 * len(third):
        return "compound"
    return "swing" if late >= .7 * len(third) else ""
