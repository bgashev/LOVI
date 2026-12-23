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
FORMAT = 1


@dataclass(frozen=True)
class Pitch:
    midi: int
    step: str                # C…B
    alter: int = 0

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
    """Надпись в точке времени. kind: dynam, chord, section, tempo."""
    t: int
    kind: str
    text: str
    staff: int = 0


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
    pedals: list = field(default_factory=list)                       # тики, где педаль берётся заново
    top: int = 1                                                     # следующий свободный id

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
    LISTS = ("keys", "meters", "events", "tuplets", "slurs", "marks", "pedals")

    def snapshot(self):
        return (self.title, self.author, self.bpm, self.bars, self.top, *(tuple(getattr(self, n)) for n in self.LISTS))

    def restore(self, shot):
        self.title, self.author, self.bpm, self.bars, self.top = shot[:5]
        for name, value in zip(self.LISTS, shot[5:]):
            setattr(self, name, list(value))

    def dump(self):
        body = {name: getattr(self, name) for name in ("title", "author", "bpm", "bars", "top", "keys", "meters", "slurs", "pedals")}
        body["events"] = [[e.id, e.t, e.d, e.staff, e.voice, round(e.loud, 3), [[p.midi, p.step, p.alter] for p in e.pitches]]
                          for e in self.events]
        body["tuplets"] = [list(asdict(x).values()) for x in self.tuplets]
        body["marks"] = [list(asdict(m).values()) for m in self.marks]
        return json.dumps({"lovi": "notes", "format": FORMAT, **body}, ensure_ascii=False, separators=(",", ":"))

    @classmethod
    def parse(cls, source):
        body = json.loads(source)
        if body.get("lovi") != "notes":
            raise ValueError("это не ноты LOVI")
        if body.get("format", 1) > FORMAT:
            raise ValueError("файл сделан в более новой версии LOVI")
        out = cls(body["title"], body.get("author", ""), int(body["bpm"]), int(body["bars"]))
        out.keys = [(int(b), int(f), bool(m)) for b, f, m in body["keys"]]
        out.meters = [tuple(map(int, m)) for m in body["meters"]]
        out.events = [Event(i, t, d, s, v, tuple(Pitch(*p) for p in pitches), loud)
                      for i, t, d, s, v, loud, pitches in body["events"]]
        out.tuplets = [Tuplet(*x) for x in body.get("tuplets", [])]
        out.marks = [Mark(*m) for m in body.get("marks", [])]
        out.slurs = [tuple(s) for s in body.get("slurs", [])]
        out.pedals = list(body.get("pedals", []))
        out.top = max([int(body.get("top", 1)), *(e.id + 1 for e in out.events)])
        return out


def from_arranged(made, title="", author=""):
    """Ноты из «Анализа звука» (analysis.score.arrange.Score) → партитура редактора."""
    unit = Q // made.unit * (3 if made.compound else 1) // (3 if made.compound else 1)
    out = Score(title or "Без названия", author, int(made.bpm), len(made.measures))
    offset, starts = 0, []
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
        out.pedals += [offset + at * unit for at in m.pedal]
        offset += m.beats * Q
    for index, line, spot, _, length, pitches, _ in made.notes():
        note = made.measures[index].lines[line][spot]
        names = tuple(sorted((Pitch(*p) for p in note.pitches), key=lambda p: p.midi))
        out.events.append(Event(out.fresh(), starts[index] + note.start * unit, length * unit,
                                RIGHT if line % 2 else LEFT, line // 2, names, note.velocity))
    out.pedals = sorted(set(out.pedals))
    return out


def moved(event, **changes):
    return replace(event, **changes)
