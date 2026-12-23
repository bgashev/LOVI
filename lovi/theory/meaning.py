"""Что аккорд значит в тональности."""
from dataclasses import dataclass

MAJOR, MINOR = (0, 2, 4, 5, 7, 9, 11), (0, 2, 3, 5, 7, 8, 10)
SHAPES = {"": (0, 4, 7), "m": (0, 3, 7), "7": (0, 4, 7, 10), "m7": (0, 3, 7, 10), "maj7": (0, 4, 7, 11),
          "dim": (0, 3, 6), "dim7": (0, 3, 6, 9), "m7b5": (0, 3, 6, 10), "aug": (0, 4, 8), "sus4": (0, 5, 7),
          "sus2": (0, 2, 7), "6": (0, 4, 7, 9), "m6": (0, 3, 7, 9), "add9": (0, 2, 4, 7), "9": (0, 2, 4, 7, 10),
          "m9": (0, 2, 3, 7, 10), "maj9": (0, 2, 4, 7, 11), "5": (0, 7)}
ROMAN = ("I", "II", "III", "IV", "V", "VI", "VII")
FUNCTION = {False: "TSTSDTD", True: "TSTSDSD"}
SAY = {"T": "опора, здесь можно отдохнуть", "S": "уводит от опоры", "D": "тянет обратно в опору"}


@dataclass(frozen=True)
class Key:
    tonic: int
    minor: bool = False

    @property
    def scale(self):
        return tuple((self.tonic + s) % 12 for s in (MINOR if self.minor else MAJOR))

    @property
    def leading(self):
        """Вводный тон: в миноре он гармонический, повышенный."""
        return (self.tonic + 11) % 12


@dataclass(frozen=True)
class Meaning:
    roman: str               # «V7/ii», «♭VI», «vii°»
    function: str            # T, S или D
    kind: str                # own, dominant, secondary, borrowed, neapolitan, foreign
    target: int = None       # класс высоты, куда аккорд просится
    why: str = ""


def small(quality):
    """Малая терция в основе."""
    return SHAPES.get(quality, (0, 4))[1] == 3 or quality in ("dim", "m9")


def _figure(degree, quality, flat=""):
    out = ROMAN[degree]
    out = out.lower() if small(quality) else out
    tail = {"dim": "°", "dim7": "°7", "m7b5": "ø7", "aug": "+", "7": "7", "m7": "7", "maj7": "Δ", "sus4": "sus4",
            "sus2": "sus2", "9": "9", "m9": "9", "maj9": "Δ9"}.get(quality, "")
    return flat + out + tail


def explain(root, quality, key, after=None):
    """Meaning аккорда. after — корень следующего: по нему узнаётся побочная доминанта."""
    away = (root - key.tonic) % 12
    tones = {(root + t) % 12 for t in SHAPES.get(quality, (0, 4, 7))}
    steps = MINOR if key.minor else MAJOR
    inside = tones <= set(key.scale)
    # гармонический минор: мажорная V и уменьшённая на вводном тоне — самые свои из чужих
    if key.minor and away == 7 and not small(quality) and tones <= set(key.scale) | {key.leading}:
        return Meaning(_figure(4, quality), "D", "dominant", key.tonic,
                       "мажорная доминанта: вводный тон просится в тонику")
    if quality in ("dim", "dim7", "m7b5") and away == 11:
        return Meaning(_figure(6, quality), "D", "dominant", key.tonic, "вводный аккорд, тянет в тонику")
    # побочная доминанта: чужой мажорный (или септ-) аккорд, за которым его цель квинтой ниже
    goal = (root + 5) % 12
    strong = quality in ("7", "9") or quality == "" and not inside
    if strong and away != 7 and goal != key.tonic and goal in key.scale and (after == goal or not inside):
        degree = key.scale.index(goal)
        triad = {(goal + t) % 12 for t in (0, 3, 7)} <= set(key.scale)
        inner = ROMAN[degree].lower() if triad else ROMAN[degree]
        if after == goal or quality in ("7", "9"):
            return Meaning(_figure(4, quality) + "/" + inner, "D", "secondary", goal,
                           f"доминанта к ступени {inner}: на миг делает её опорой")
    if quality in ("dim", "dim7", "m7b5") and not inside and after == (root + 1) % 12 and after in key.scale:
        degree = key.scale.index(after)
        return Meaning(_figure(6, quality) + "/" + ROMAN[degree], "D", "secondary", after,
                       "вводный к следующему аккорду")
    if inside and away in steps:
        degree = steps.index(away)
        function = FUNCTION[key.minor][degree]
        target = key.tonic if function == "D" else None
        return Meaning(_figure(degree, quality), function, "own", target, SAY[function])
    if away == 1 and not small(quality):
        return Meaning(_figure(1, quality, "♭"), "S", "neapolitan", (key.tonic + 7) % 12,
                       "неаполитанский: тёмная подводка к доминанте")
    # заимствование из одноимённого лада
    other = MAJOR if key.minor else MINOR
    if away in other and tones <= {(key.tonic + s) % 12 for s in other} | {key.leading}:
        degree = other.index(away)
        flat = "♭" if not key.minor and away in (3, 8, 10) else ""
        function = "S" if degree in (1, 3, 5) or not key.minor and degree == 6 else FUNCTION[key.minor][degree]
        return Meaning(_figure(degree, quality, flat), function, "borrowed", None,
                       "взят из одноимённого " + ("мажора: светлеет" if key.minor else "минора: темнеет"))
    if away in steps:
        degree = steps.index(away)
        return Meaning(_figure(degree, quality), FUNCTION[key.minor][degree], "foreign", None, "краска вне лада")
    degree = min(range(7), key=lambda d: (steps[d] - away) % 12)
    return Meaning(_figure(degree, quality, "♭"), FUNCTION[key.minor][degree], "foreign", None, "краска вне лада")


def cadence(one, two):
    """Имя каденции для двух соседних Meaning в конце фразы; "" — её нет."""
    if one.function == "D" and one.kind != "secondary" and two.roman.rstrip("Δ79").upper() == "I":
        return "полная"
    if one.function == "D" and one.kind != "secondary" and two.roman.upper().startswith(("VI", "♭VI")) \
            and not two.roman.upper().startswith("VII"):
        return "прерванная"
    if one.function == "S" and two.roman.rstrip("Δ79").upper() == "I":
        return "плагальная"
    if two.function == "D" and two.roman.startswith("V") and "/" not in two.roman and not two.roman.startswith("VI"):
        return "половинная"
    return ""


def identify(midis):
    """(корень, вид, бас) аккорда по нотам; None, если это не аккорд. Бас None — корень внизу."""
    low = min(midis, default=None)
    classes = {m % 12 for m in midis}
    if len(classes) < 2:
        return None
    best = None
    for root in classes:
        shape = {(c - root) % 12 for c in classes}
        for order, (quality, tones) in enumerate(SHAPES.items()):
            tones = set(tones)
            if shape - tones:
                continue
            lost = tones - shape
            if lost - {7} or (len(classes) == 2 and quality != "5"):
                continue
            # корень в басу важнее всего, потом полнота, потом простота имени
            score = (0 if low % 12 == root else 3) + 2 * len(lost) + order * .05
            if best is None or score < best[0]:
                best = (score, root, quality)
    if not best:
        return None
    _, root, quality = best
    return root, quality, None if low % 12 == root else low % 12
