"""Правописание: какой буквой и с каким знаком записать ноту в данной тональности."""

LETTERS = "CDEFGAB"
NATURAL = (0, 2, 4, 5, 7, 9, 11)
# тональности по числу знаков: мажорная тоника (буква, знак)
TONICS = {-6: ("G", -1), -5: ("D", -1), -4: ("A", -1), -3: ("E", -1), -2: ("B", -1), -1: ("F", 0),
          0: ("C", 0), 1: ("G", 0), 2: ("D", 0), 3: ("A", 0), 4: ("E", 0), 5: ("B", 0), 6: ("F", 1)}
FIFTHS = {0: 0, 1: -5, 2: 2, 3: -3, 4: 4, 5: -1, 6: 6, 7: 1, 8: -4, 9: 3, 10: -2, 11: 5}
# смещение от тоники в полутонах → ступень (0…6): хроматику пишем так, как принято
DEGREE = (0, 1, 1, 2, 2, 3, 3, 4, 5, 5, 6, 6)


def pc(step, alter=0):
    return (NATURAL[LETTERS.index(step)] + alter) % 12


def fifths(tonic_pc, minor):
    """Знаки при ключе для тональности."""
    return FIFTHS[(tonic_pc + 3) % 12 if minor else tonic_pc % 12]


def _tonic(signs, minor):
    """(номер буквы тоники, её высота)."""
    step, alter = TONICS[signs]
    at, high = LETTERS.index(step), pc(step, alter)
    if minor:  # параллельный минор на малую терцию ниже
        return (at - 2) % 7, (high - 3) % 12
    return at, high


def _written(letter, high):
    """(буква, знак) для высоты high, записанной буквой номер letter."""
    alter = (high - NATURAL[letter % 7] + 6) % 12 - 6
    return LETTERS[letter % 7], alter


def simple(step, alter, signs):
    """Дубль-знаки и ми-диез с до-бемолем вне тональности пишем проще."""
    high = pc(step, alter)
    odd = abs(alter) > 1 or (abs(signs) < 6 and (step, alter) in (("E", 1), ("B", 1), ("F", -1), ("C", -1)))
    if not odd:
        return step, alter
    if high in NATURAL:
        return LETTERS[NATURAL.index(high)], 0
    shift = 1 if signs >= 0 else -1
    return LETTERS[NATURAL.index((high - shift) % 12)], shift


def root(high, signs, minor):
    """Основной тон аккорда (или бас): по его ступени в тональности."""
    letter, tonic = _tonic(signs, minor)
    away = (high - tonic) % 12
    degree = DEGREE[away]
    if minor and away == 1:
        degree = 1
    return simple(*_written(letter + degree, high), signs)


def above(base, semitones, letters, signs=0):
    """Нота выше base=(буква, знак) на semitones полутонов и letters букв (терция — 2 буквы)."""
    at = LETTERS.index(base[0])
    return simple(*_written(at + letters, (pc(*base) + semitones) % 12), signs)


def octave(midi, step, alter):
    """Номер октавы для записи (си-диез и до-бемоль переходят границу)."""
    return (midi - alter) // 12 - 1


def text(step, alter):
    return step + {-2: "bb", -1: "b", 0: "", 1: "#", 2: "##"}[alter]
