"""Партитура.

Хранится то, что звучит: события (начало, длина, высоты) на руку и голос. Паузы, лиги через
тактовую черту, точки и рёбра не хранятся, а выводятся (derive.py), поэтому такт не может
«не сойтись». События неизменяемые: снимок для отмены — это просто копия списков."""
import json
from bisect import bisect_right
from dataclasses import asdict, dataclass, field, replace

from ..analysis.score import spelling

Q = 1680                     # тиков в четверти: делится и на 64-е, и на триоли, квинтоли, септоли
WHOLE = 4 * Q
RIGHT, LEFT = 0, 1           # станы
FORMAT = 2                   # 2 — со струнными; без них файл пишется прежним, его откроет и старая версия


@dataclass(frozen=True)
class Pitch:
    midi: int
    step: str                # C…B
    alter: int = 0
    finger: int = 0          # палец 1…5; 0 — не указан

    @property
    def octave(self):
        return spelling.octave(self.midi, self.step, self.alter)

    @property
    def place(self):
        """Номер ступени без знаков: соседние линейка и промежуток отличаются на 1."""
        return self.octave * 7 + spelling.LETTERS.index(self.step)


@dataclass(frozen=True)
class Event:
    id: int
    t: int
    d: int
    staff: int
    voice: int
    pitches: tuple           # Pitch по возрастанию
    loud: float = 0.0        # своя сила удара; 0 — по оттенкам
    arts: tuple = ()         # штрихи и украшения: ключи ARTS
    grace: tuple = ()        # форшлаг перед нотой: Pitch…

    @property
    def end(self):
        return self.t + self.d


@dataclass(frozen=True)
class Tuplet:
    """num нот вместо den на отрезке [t, t + d)."""
    t: int
    d: int
    staff: int
    voice: int
    num: int = 3
    den: int = 2

    @property
    def end(self):
        return self.t + self.d


@dataclass(frozen=True)
class Mark:
    """Надпись в точке времени. kind: dynam, chord, section, tempo (число ударов), words,
    lyric (слог под нотой правой руки; «-» на конце — слово продолжается на следующей ноте)."""
    t: int
    kind: str
    text: str
    staff: int = 0

    @property
    def name(self):
        return f"m-{self.kind}-{self.t}-{self.staff}"


@dataclass(frozen=True)
class Span:
    """Знак от и до. kind: cresc, dim, pedal, up8, down8."""
    t: int
    end: int
    kind: str
    staff: int = 0

    @property
    def name(self):
        return f"m-{self.kind}-{self.t}-{self.staff}"


ARTS = {"stacc": "Стаккато", "ten": "Тенуто", "acc": "Акцент", "marc": "Маркато", "ferm": "Фермата", "arp": "Арпеджиато",
        "trill": "Трель", "mord": "Мордент", "prall": "Пралльтриллер", "turn": "Группетто"}
DYNAMS = ("ppp", "pp", "p", "mp", "mf", "f", "ff", "fff", "sfz", "fp")
JUMPS = {"fine": "Fine", "dc": "D.C.", "dcfine": "D.C. al Fine", "segno": "Segno", "ds": "D.S.", "dsfine": "D.S. al Fine"}
# кто что сделал: подсказка на пустом месте и что дописать перед именем
CREDITS = {"subtitle": ("Подзаголовок", ""), "words": ("Автор слов", "Слова: "), "author": ("Композитор", ""),
           "arranger": ("Чья обработка", "Обработка: "), "rights": ("Авторские права", "")}
CLEFS = {"G": 30, "F": 18, "C3": 24, "C4": 22}   # ступень на нижней линейке; C3 — альтовый, C4 — теноровый
# струнные партии: ключ по умолчанию, название, сокращение
STRINGS = {"violin1": ("G", "Скрипка I", "Скр. I"), "violin2": ("G", "Скрипка II", "Скр. II"), "viola": ("C3", "Альт", "Альт"),
           "cello": ("F", "Виолончель", "Влч."), "bass": ("F", "Контрабас", "Кб.")}


def spell(midi, fifths, minor=False):
    """Высота → Pitch по правилам тональности."""
    step, alter = spelling.root(midi % 12, fifths, minor)
    return Pitch(midi, step, alter)


def key_alter(step, fifths):
    """Знак буквы при ключе."""
    if fifths < 0:
        return -1 if step in "BEADGCF"[:-fifths] else 0
    return 1 if step in "FCGDAEB"[:fifths] else 0


def at_place(place, alter=None, fifths=0):
    """Ступень на стане → Pitch; без alter — как велит ключ."""
    step = spelling.LETTERS[place % 7]
    alter = key_alter(step, fifths) if alter is None else alter
    return Pitch((place // 7 + 1) * 12 + spelling.NATURAL[place % 7] + alter, step, alter)


@dataclass
class Score:
    title: str = "Без названия"
    author: str = ""
    bpm: int = 100
    bars: int = 16
    keys: list = field(default_factory=lambda: [(0, 0, False)])      # (такт, знаки, минор)
    meters: list = field(default_factory=lambda: [(0, 4, 4)])        # (такт, сколько, каких)
    events: list = field(default_factory=list)
    tuplets: list = field(default_factory=list)
    slurs: list = field(default_factory=list)                        # (id первого, id последнего)
    marks: list = field(default_factory=list)
    spans: list = field(default_factory=list)
    repeats: list = field(default_factory=list)                      # (такт, "start" | "end" | ключ JUMPS)
    voltas: list = field(default_factory=list)                       # (первый такт, последний, номер)
    clefs: list = field(default_factory=list)                        # (такт, стан, "G" | "F") — смены ключа
    parts: list = field(default_factory=list)                        # струнные над роялем: (партия, сколько человек); станы 2, 3, …
    credits: dict = field(default_factory=dict)                      # CREDITS → имя или строка
    top: int = 1                                                     # следующий свободный id

    # --- станы: 0 и 1 — рояль, дальше струнные ---
    @property
    def staves(self):
        """Станы сверху вниз."""
        return [*range(2, 2 + len(self.parts)), RIGHT, LEFT]

    def part(self, staff):
        """Струнная партия на этом стане или None."""
        return self.parts[staff - 2] if 2 <= staff < 2 + len(self.parts) else None

    def drop(self, staff):
        """На сколько ступеней звучит ниже написанного: контрабас — на октаву."""
        part = self.part(staff)
        return 7 if part and part[0] == "bass" else 0

    def first_clef(self, staff):
        part = self.part(staff)
        return STRINGS[part[0]][0] if part else "F" if staff == LEFT else "G"

    # --- сетка тактов ---
    def meter(self, bar):
        return next((n, d) for b, n, d in reversed(self.meters) if b <= bar)

    def key(self, bar):
        return next((f, m) for b, f, m in reversed(self.keys) if b <= bar)

    def size(self, bar):
        n, d = self.meter(bar)
        return n * WHOLE // d

    def starts(self):
        """Начала всех тактов и конец последнего."""
        stamp = (self.bars, tuple(self.meters))
        if getattr(self, "_stamp", None) != stamp:
            out = [0]
            for bar in range(self.bars):
                out.append(out[-1] + self.size(bar))
            self._stamp, self._starts = stamp, out
        return self._starts

    @property
    def end(self):
        return self.starts()[-1]

    def bar_at(self, t):
        return max(0, min(self.bars - 1, bisect_right(self.starts(), t) - 1))

    def key_at(self, t):
        return self.key(self.bar_at(t))

    def clef(self, bar, staff):
        return next((c for b, s, c in reversed(sorted(self.clefs)) if s == staff and b <= bar), self.first_clef(staff))

    def base(self, staff, t):
        """Какая ступень звучит на нижней линейке стана в момент t: зависит от ключа и октавного пунктира."""
        base = CLEFS[self.clef(self.bar_at(t), staff)] - self.drop(staff)
        for s in self.spans:
            if s.staff == staff and s.kind in ("up8", "down8") and s.t <= t < s.end:
                return base + (7 if s.kind == "up8" else -7)
        return base

    # --- поиск ---
    def get(self, id):
        return next((e for e in self.events if e.id == id), None)

    def line(self, staff, voice):
        return sorted((e for e in self.events if e.staff == staff and e.voice == voice), key=lambda e: e.t)

    def at(self, staff, voice, t):
        return next((e for e in self.events if e.staff == staff and e.voice == voice and e.t <= t < e.end), None)

    def tuplet_at(self, staff, voice, t):
        return next((x for x in self.tuplets if x.staff == staff and x.voice == voice and x.t <= t < x.end), None)

    def fresh(self):
        self.top += 1
        return self.top - 1

    # --- снимки и файл ---
    LISTS = ("keys", "meters", "events", "tuplets", "slurs", "marks", "spans", "repeats", "voltas", "clefs", "parts")

    def snapshot(self):
        return (self.title, self.author, self.bpm, self.bars, self.top, tuple(sorted(self.credits.items())), *(tuple(getattr(self, n)) for n in self.LISTS))

    def restore(self, shot):
        self.title, self.author, self.bpm, self.bars, self.top = shot[:5]
        self.credits = dict(shot[5])
        for name, value in zip(self.LISTS, shot[6:]):
            setattr(self, name, list(value))

    def dump(self):
        body = {name: getattr(self, name) for name in ("title", "author", "bpm", "bars", "top", "keys", "meters", "slurs", "repeats", "voltas", "clefs", "parts")}
        if self.credits:
            body["credits"] = self.credits
        high = lambda some: [[p.midi, p.step, p.alter, *([p.finger] if p.finger else [])] for p in some]
        body["events"] = [[e.id, e.t, e.d, e.staff, e.voice, round(e.loud, 3), high(e.pitches),
                           *([list(e.arts), high(e.grace)] if e.arts or e.grace else [])] for e in self.events]
        body["spans"] = [list(asdict(x).values()) for x in self.spans]
        body["tuplets"] = [list(asdict(x).values()) for x in self.tuplets]
        body["marks"] = [list(asdict(m).values()) for m in self.marks]
        return json.dumps({"lovi": "notes", "format": 2 if self.parts else 1, **body}, ensure_ascii=False, separators=(",", ":"))

    @classmethod
    def parse(cls, source):
        body = json.loads(source)
        if body.get("lovi") != "notes":
            raise ValueError("это не ноты LOVI")
        if body.get("format", 1) > FORMAT:
            raise ValueError("файл сделан в более новой версии LOVI")
        out = cls(body["title"], body.get("author", ""), int(body["bpm"]), int(body["bars"]))
        out.credits = {k: str(v) for k, v in dict(body.get("credits") or {}).items() if k in CREDITS and v}
        out.keys = [(int(b), int(f), bool(m)) for b, f, m in body["keys"]]
        out.meters = [tuple(map(int, m)) for m in body["meters"]]
        out.events = [Event(i, t, d, s, v, tuple(Pitch(*p) for p in pitches), loud, tuple(more[0]) if more else (),
                            tuple(Pitch(*p) for p in more[1]) if more else ())
                      for i, t, d, s, v, loud, pitches, *more in body["events"]]
        out.tuplets = [Tuplet(*x) for x in body.get("tuplets", [])]
        out.marks = [Mark(*m) for m in body.get("marks", [])]
        out.slurs = [tuple(s) for s in body.get("slurs", [])]
        out.spans = [Span(*x) for x in body.get("spans", [])]
        for name in ("repeats", "voltas", "clefs", "parts"):
            setattr(out, name, [tuple(x) for x in body.get(name, [])])
        out.top = max([int(body.get("top", 1)), *(e.id + 1 for e in out.events)])
        return out


def from_arranged(made, title="", author=""):
    """Ноты из «Анализа звука» (analysis.score.arrange.Score) → партитура редактора."""
    unit = Q // made.unit * (3 if made.compound else 1) // (3 if made.compound else 1)
    out = Score(title or "Без названия", author, int(made.bpm), len(made.measures))
    offset, starts, pedals = 0, [], []
    out.keys, out.meters = [], []
    for n, m in enumerate(made.measures):
        starts.append(offset)
        if not out.keys or out.keys[-1][1:] != (m.signs, m.minor):
            out.keys.append((n, m.signs, bool(m.minor)))
        if not out.meters or out.meters[-1][1:] != (m.beats, 4):
            out.meters.append((n, m.beats, 4))
        if m.section:
            out.marks.append(Mark(offset, "section", m.section))
        if m.dynamic:
            out.marks.append(Mark(offset, "dynam", m.dynamic))
        for at, chord in m.symbols:
            out.marks.append(Mark(offset + at * unit, "chord", chord.name(m.signs, m.minor)))
        down = [offset + at * unit for at in m.pedal]
        pedals += zip(down, [*down[1:], offset + m.beats * Q])          # такт без педали остаётся без неё
        offset += m.beats * Q
    for index, line, spot, _, length, pitches, _ in made.notes():
        note = made.measures[index].lines[line][spot]
        names = tuple(sorted((Pitch(*p) for p in note.pitches), key=lambda p: p.midi))
        out.events.append(Event(out.fresh(), starts[index] + note.start * unit, length * unit,
                                RIGHT if line % 2 else LEFT, line // 2, names, note.velocity,
                                ("ferm",) * note.fermata + ("arp",) * (note.roll and len(names) > 1)))
    out.spans = [Span(a, b, "pedal", LEFT) for a, b in sorted(set(pedals)) if b > a]
    for n, part in enumerate(made.strings):
        staff = 2 + n
        out.parts.append((part.key, part.count))
        was, going = STRINGS[part.key][0], None
        for bar, (clef, line) in enumerate(zip(part.clefs, part.measures)):
            if clef != was:
                out.clefs.append((bar, staff, clef))
                was = clef
            if bar in part.words:
                out.marks.append(Mark(starts[bar], "words", part.words[bar], staff))
            for note in line:
                if not note.pitches:
                    going = None
                    continue
                pitch = Pitch(*note.pitches[0])
                if note.tie_from and going is not None and out.events[going].pitches[0].midi == pitch.midi:
                    out.events[going] = replace(out.events[going], d=out.events[going].d + note.length * unit)
                    continue
                going = len(out.events)
                out.events.append(Event(out.fresh(), starts[bar] + note.start * unit, note.length * unit, staff, 0, (pitch,),
                                        note.velocity, ("ferm",) * note.fermata))
    if made.swing:
        out.marks.append(Mark(0, "words", "Swing"))
    return out


def moved(event, **changes):
    return replace(event, **changes)
