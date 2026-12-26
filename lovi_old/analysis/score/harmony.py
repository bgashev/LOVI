"""Гармония для нот: из найденных аккордов в чистую сетку по долям.

1. Аккорд на каждую долю. 2. Выброс одиночных «дрожаний» на слабых долях.
3. Повторы разделов голосуют: куплет 2 помогает расслышать куплет 1.
Проверенное человеком (st == "ok") не меняется никогда."""
from collections import Counter
from dataclasses import dataclass, field

from ..model import parse
from . import spelling

QUALITY = {"": (0, 4, 7), "m": (0, 3, 7), "7": (0, 4, 7, 10), "m7": (0, 3, 7, 10),
           "maj7": (0, 4, 7, 11), "sus4": (0, 5, 7), "sus2": (0, 2, 7), "dim": (0, 3, 6),
           "aug": (0, 4, 8), "6": (0, 4, 7, 9), "m6": (0, 3, 7, 9), "m7b5": (0, 3, 6, 10),
           "dim7": (0, 3, 6, 9), "add9": (0, 4, 7, 14), "9": (0, 4, 7, 10, 14), "5": (0, 7)}
STEPS = {0: 0, 2: 1, 3: 2, 4: 2, 5: 3, 6: 4, 7: 4, 8: 4, 9: 5, 10: 6, 11: 6, 14: 1}


@dataclass(frozen=True)
class Chord:
    root: int                # высота 0…11
    quality: str
    bass: int = None         # другой тон в басу (C/E)

    @property
    def tones(self):
        return QUALITY[self.quality]

    @property
    def low(self):
        return self.root if self.bass is None else self.bass

    def triad(self):
        """Для начинающих: только трезвучие, без баса и надстроек."""
        if self.quality.startswith("dim") or self.quality == "m7b5":
            return Chord(self.root, "dim")
        if self.quality.startswith("m") and not self.quality.startswith("maj"):
            return Chord(self.root, "m")
        return Chord(self.root, "")

    def spelled(self, signs, minor):
        """[(буква, знак)] тонов аккорда по порядку tones."""
        base = spelling.root(self.root, signs, minor)
        return [spelling.above(base, t % 12, STEPS[t], signs) for t in self.tones]

    def bass_spelled(self, signs, minor):
        base = spelling.root(self.root, signs, minor)
        if self.bass is None:
            return base
        away = (self.bass - self.root) % 12
        letters = STEPS.get(away, STEPS.get(away + 12))
        return base if letters is None and away == 0 else \
            spelling.above(base, away, 1 if letters is None else letters, signs)

    def name(self, signs, minor):
        out = spelling.text(*spelling.root(self.root, signs, minor)) + self.quality
        if self.bass is not None and self.bass != self.root:
            out += "/" + spelling.text(*self.bass_spelled(signs, minor))
        return out


def read(value):
    """«Am7/E» → Chord; None, если это не аккорд."""
    head, _, tail = (value or "").partition("/")
    found = parse(head)
    if not found:
        return None
    high, quality = found
    if quality not in QUALITY:
        quality = "m" if quality.startswith("m") and not quality.startswith("maj") else ""
    low = parse(tail)
    return Chord(high, quality, None if not low or low[0] == high else low[0])


@dataclass
class Bar:
    start: float             # секунды в записи
    end: float
    chords: list             # по одному на долю; None — аккорда нет
    sure: list               # насколько верить: 2 проверено человеком, 1 уверенно, 0 под вопросом
    section: str = ""        # имя раздела, если он начинается здесь
    kind: str = ""           # какому разделу принадлежит
    signs: int = 0
    minor: bool = False
    group: int = 0           # номер раздела по порядку
    alt: list = field(default_factory=list)

    @property
    def beats(self):
        return len(self.chords)


def _cover(items, t):
    return next((m for m in items if m["start"] <= t < m["end"]), None)


def bars_of(result):
    """Такты с аккордом на каждую долю, ещё без чистки."""
    beats = list(result["beats"])
    edges = beats + [result["duration"]]
    starts = sorted({min(range(len(beats)), key=lambda i: abs(beats[i] - b)) for b in result["bars"]} | {0})
    sections = result.get("sections") or [[0, result["duration"], "", "A"]]
    out = []
    for a, b in zip(starts, starts[1:] + [len(beats)]):
        if b <= a:
            continue
        chords, sure, alt = [], [], []
        for i in range(a, b):
            item = _cover(result["chords"], (edges[i] + edges[i + 1]) / 2)
            chord = read(item["val"]) if item else None
            chords.append(chord)
            sure.append(0 if not item or item["st"] in ("doubt", "none") else 2 if item["st"] == "ok" else 1)
            alt.append([c for c in map(read, (item or {}).get("alt", [])) if c and c != chord])
        out.append(Bar(edges[a], edges[b], chords, sure, alt=alt))
    previous = None
    for bar in out:
        middle = (bar.start + bar.end) / 2
        index = next((n for n, s in enumerate(sections) if s[0] <= middle < s[1]), len(sections) - 1)
        bar.group, bar.kind = index, sections[index][3]
        if index != previous:
            bar.section = sections[index][2]
        previous = index
        part = _cover(result["parts"], middle) or result["parts"][-1]
        key = parse(part["val"])
        if key:
            bar.minor = key[1].startswith("m")
            bar.signs = spelling.fifths(key[0], bar.minor)
        elif out.index(bar):
            before = out[out.index(bar) - 1]
            bar.signs, bar.minor = before.signs, before.minor
    return out


def steady_keys(bars, least=4):
    """Знаки при ключе меняем только на настоящую модуляцию, не на пару тактов."""
    runs, i = [], 0
    while i < len(bars):
        j = i + 1
        while j < len(bars) and bars[j].signs == bars[i].signs:
            j += 1
        runs.append((i, j))
        i = j
    for n, (a, b) in enumerate(runs):
        if b - a < least and len(runs) > 1:
            other = bars[runs[n - 1][0]] if n else bars[runs[1][0]]
            for bar in bars[a:b]:
                bar.signs, bar.minor = other.signs, other.minor


def smooth(bars):
    """Убрать одиночные дрожания и короткие дыры."""
    flat = [(bar, i) for bar in bars for i in range(bar.beats)]

    def get(n):
        bar, i = flat[n]
        return bar.chords[i]

    for n, (bar, i) in enumerate(flat):
        if bar.sure[i] == 2:
            continue
        here = bar.chords[i]
        left = get(n - 1) if n else None
        right = get(n + 1) if n + 1 < len(flat) else None
        strong = i == 0 or (bar.beats == 4 and i == 2)
        if left and left == right and here != left and not (strong and bar.sure[i] == 1):
            bar.chords[i] = left          # один удар «не туда» между двумя одинаковыми
        elif left and here != left and here != right and not strong and (here is None or bar.sure[i] == 0):
            bar.chords[i] = left          # сомнительный огрызок на слабой доле
    # дыра в пару долей — это ещё прежний аккорд
    n = 0
    while n < len(flat):
        if get(n) is None:
            m = n
            while m < len(flat) and get(m) is None:
                m += 1
            if n and m - n <= 2:
                for k in range(n, m):
                    flat[k][0].chords[flat[k][1]] = get(n - 1)
            n = m
        else:
            n += 1


def vote(bars):
    """Одинаковые разделы подсказывают друг другу. Возвращает, сколько долей исправлено."""
    groups = {}
    for bar in bars:
        groups.setdefault(bar.group, []).append(bar)
    families = {}
    for members in groups.values():
        families.setdefault(members[0].kind, []).append(members)
    fixed = 0
    for family in families.values():
        if len(family) < 2:
            continue
        length = Counter(len(m) for m in family).most_common(1)[0][0]
        for offset in range(max(len(m) for m in family)):
            row = [m[offset] for m in family if offset < len(m) and abs(len(m) - length) <= 4]
            for beat in range(min((b.beats for b in row), default=0)):
                weight = Counter()
                for bar in row:
                    chord = bar.chords[beat]
                    if chord:
                        weight[chord] += (.5, 1.0, 5.0)[bar.sure[beat]]
                if not weight:
                    continue
                best, score = weight.most_common(1)[0]
                for bar in row:
                    chord, sure = bar.chords[beat], bar.sure[beat]
                    if chord == best or sure == 2 or chord is None:
                        continue
                    near = bar.alt[beat] if beat < len(bar.alt) else []
                    # уверенное меняем только большинством, сомнительное — если спорили именно об этом
                    others = sum(1 for b in row if b.chords[beat] == best)
                    if (sure == 0 and (best in near or score >= 2)) or (others >= 3 and others > len(row) * .66):
                        bar.chords[beat] = best
                        fixed += 1
    return fixed


def trim_noise(bars):
    """Шум клипа до музыки (двери, голоса, гул) нейросеть иногда зовёт аккордом. Если перед первой
    настоящей музыкой долгая пустота, а до неё только сомнительное, это не музыка. То же в конце."""
    def cut(order):
        seen, firm = 0, False
        for n, bar in enumerate(order[:len(order) // 4]):
            if not any(bar.chords):
                continue
            after = order[n + 1:]
            hole = next((k for k, b in enumerate(after) if any(b.chords)), len(after))
            firm = firm or any(s for s, c in zip(bar.sure, bar.chords) if c)
            if hole >= (8 if firm else 4):      # перед песней в клипе бывает и чужая музыка
                seen = n + 1
        return seen
    for bar in bars[:cut(bars)]:
        bar.chords = [None] * bar.beats
    for bar in bars[::-1][:cut(bars[::-1])]:
        bar.chords = [None] * bar.beats


def grid(result):
    """Готовые такты для аранжировки и число долей, исправленных по повторам."""
    bars = bars_of(result)
    steady_keys(bars)
    smooth(bars)
    fixed = vote(bars)
    smooth(bars)
    return bars, fixed
