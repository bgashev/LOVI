"""Запись игры с MIDI-клавиатуры: такт счёта, потом сыгранное садится на лист там, где стоял курсор."""
from . import edit, midi_in
from .model import LEFT, Q, RIGHT


class Take:
    """Копит нажатия. lead — момент первой доли после счёта: время нажатий считается от него."""
    LATE = .02                       # столько клавиша идёт до программы

    def __init__(self, lead):
        self.lead = lead
        self.down, self.played = {}, []

    def press(self, midi, loud, now):
        self.release(midi, now)
        self.down[midi] = now - self.LATE, loud

    def release(self, midi, now):
        if midi in self.down:
            a, loud = self.down.pop(midi)
            self.played.append((a, max(now - self.LATE, a + .05), midi, loud))

    def finish(self, now):
        for midi in list(self.down):
            self.release(midi, now)
        return [x for x in self.played if x[0] > -.25]       # чуть раньше первой доли — это она и есть


def settle(score, start, staff, played, per_second):
    """Сыгранное (секунды от начала записи) → ноты с места start. На рояле делится по рукам."""
    rows = [(max(0.0, a) * per_second, max(0.0, b) * per_second, m, v) for a, b, m, v in played]
    if not rows:
        return []
    if staff in (RIGHT, LEFT) and {RIGHT, LEFT} <= set(score.staves):
        lanes = midi_in.hands(rows)
    else:
        lanes = [(staff, rows)]
    made = []
    for where, own in lanes:
        made += midi_in.seated(score, where, own, start, drums=score.kind(where) == "drums")
    edit.tidy(score)
    return made


def per_second(score, start):
    """Тиков в секунду там, где начали (без замедлений: они спутали бы сетку)."""
    tempo = [float(m.text) for m in sorted(score.marks, key=lambda m: m.t)
             if m.kind == "tempo" and m.t <= start and m.text.replace(".", "").isdigit()]
    return (tempo[-1] if tempo else score.bpm) * Q / 60
