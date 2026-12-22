"""Одна шкала на всё: где мы в записи, на листе и в прослушивании роялем. Без Qt.

Место в пьесе считается в долях от начала нот (q). По нему находятся и секунда записи, и секунда
прослушивания, и точка на листе, поэтому бегунок не расходится с музыкой при любом темпе."""
import bisect


class Track:
    """Доли ↔ секунды одной дорожки. swing — записано ровно, звучит «длинная-короткая»."""

    def __init__(self, marks, swing=False):
        self.marks, self.swing = marks, swing

    def time(self, q):
        i = max(0, min(len(self.marks) - 2, int(q)))
        part = q - i
        if self.swing and 0 < part < 1:
            part = part * 4 / 3 if part < .5 else 2 / 3 + (part - .5) * 2 / 3
        return self.marks[i] + (self.marks[i + 1] - self.marks[i]) * part

    def beat(self, t):
        """Меньше нуля до первой доли, больше последней после конца: видно, что ноты молчат."""
        i = max(0, min(len(self.marks) - 2, bisect.bisect_right(self.marks, t) - 1))
        part = (t - self.marks[i]) / max(1e-6, self.marks[i + 1] - self.marks[i])
        if self.swing and 0 < part < 1:
            part = part * 3 / 4 if part < 2 / 3 else .5 + (part - 2 / 3) * 1.5
        return i + part


class Timing:
    def __init__(self, score):
        even = 60 / score.bpm
        piano, record, self.starts = [0.0], [score.begin], []
        for m in score.measures:
            self.starts.append(len(piano) - 1)
            real = m.spans if len(m.spans) == m.beats else [even] * m.beats
            for beat in range(m.beats):
                record.append(record[-1] + real[beat])
                piano.append(piano[-1] + (real[beat] if score.live else even))
        self.total = len(piano) - 1
        self.record, self.piano = Track(record, score.swing), Track(piano, score.swing)
        self.sizes = [m.beats for m in score.measures]
        # [(доля начала, доля конца, midi, рука, имена головок, (тик, midi))]
        self.notes = sorted((tick / score.unit, (tick + length) / score.unit, midi, line % 2,
                             names[n], (tick, midi))
                            for _, line, _, tick, length, pitches, names in score.notes()
                            for n, midi in enumerate(pitches))
        self.begins = [n[0] for n in self.notes]
        self.longest = max((n[1] - n[0] for n in self.notes), default=0)

    def measure(self, q):
        return max(0, bisect.bisect_right(self.starts, q + 1e-6) - 1)

    def number(self, q):
        """(какая доля такта с 1, сколько их в такте)."""
        index = self.measure(q)
        return max(1, min(self.sizes[index], int(q - self.starts[index] + 1e-6) + 1)), self.sizes[index]

    def between(self, a, b):
        """Ноты, которые звучат хоть где-то между долями a и b."""
        lo = bisect.bisect_left(self.begins, a - self.longest)
        return [n for n in self.notes[lo:bisect.bisect_right(self.begins, b)] if n[1] > a]

    def sounding(self, q):
        return [n for n in self.between(q, q) if n[0] <= q + 1e-6 < n[1]]
