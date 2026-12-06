"""Сверка нот с аккордами: где звучащие ноты не вписываются в аккорд, ставим сомнение. Без Qt."""
from . import harmony

OUTSIDE = .5   # доля «чужих» нот (по длине и силе), с которой аккорд вызывает сомнение
MIN_WEIGHT = .6   # меньше этого нот слишком мало, чтобы судить


def tones_of(name):
    for i, (root, _, tones) in enumerate(harmony.CHORDS):
        if harmony.chord_name(i) == name:
            return {(root + t) % 12 for t in tones}
    return None


def check(chords, notes):
    """chords — метки «chord» разбора, notes — [[с, по, midi, сила]]. Правит метки на месте
    и возвращает, сколько отмечено."""
    marked = 0
    for chord in chords:
        if chord["st"] != "sure":
            continue
        inside = tones_of(chord["val"])
        if not inside:
            continue
        good = bad = 0.0
        for start, end, key, power in notes:
            overlap = min(end, chord["end"]) - max(start, chord["start"])
            if overlap <= 0:
                continue
            weight = overlap * (power or .1)
            if key % 12 in inside:
                good += weight
            else:
                bad += weight
        if good + bad < MIN_WEIGHT * (chord["end"] - chord["start"]) * .1:
            continue
        if bad / (good + bad) > OUTSIDE:
            chord["st"] = "doubt"
            chord["why"] = "Ноты, которые здесь звучат, плохо вписываются в этот аккорд."
            marked += 1
    return marked
