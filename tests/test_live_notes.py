"""Живой темп, сложные размеры, свинг, аккорды вместе с нотами и MuScriptor (без самой нейросети)."""
import math
import unittest
import xml.etree.ElementTree as ET

import numpy as np

from lovi.analysis import meter, rechord, songnet, transcribe
from lovi.analysis.score import arrange, detail, musicxml, piano, tempo
from lovi.analysis.score.harmony import Bar, Chord


def _song(chords, extra=None):
    marks = [{"kind": "chord", "start": i * 2.0, "end": i * 2.0 + 2, "val": v, "st": "sure", "alt": [], "why": ""}
             for i, v in enumerate(chords)]
    end = len(chords) * 2.0
    mark = {"kind": "bpm", "start": 0, "end": end, "val": "120", "st": "sure", "alt": [], "why": ""}
    return {"beats": [i * .5 for i in range(len(chords) * 4)], "duration": end, "size": 4,
            "bars": [i * 2.0 for i in range(len(chords))], "chords": marks, "meters": [], "bpm": mark,
            "a4": dict(mark, kind="a4", val="440"), "parts": [dict(mark, kind="part", val="C")]}


class Chords(unittest.TestCase):
    def test_notes_correct_wrong_chords(self):
        result = _song(["C", "Am", "C", "G"])                    # третий такт на самом деле Dm/F
        notes = []
        for bar, midis in enumerate(((36, 60, 64, 67), (45, 60, 64, 69), (41, 62, 65, 69), (43, 62, 67, 71))):
            notes += [[bar * 2.0, bar * 2 + 1.9, m, .7] for m in midis]
        heard = {"voice": [], "back": notes}
        assert rechord.apply(result, heard) == 4
        assert [c["val"] for c in result["chords"]] == ["C", "Am", "Dm/F", "G"]
        assert rechord.apply(result, heard) == 0                 # второй раз ничего не портит

    def test_checked_by_human_stays(self):
        result = _song(["C", "C"])
        result["chords"][1]["st"] = "ok"
        heard = {"voice": [], "back": [[t, t + 1.9, m, .8] for t in (0.0, 2.0) for m in (43, 62, 67, 71)]}
        rechord.apply(result, heard)
        assert [c["val"] for c in result["chords"]] == ["G", "C"]

    def test_silence_keeps_chords(self):
        result = _song(["C", "F"])
        assert rechord.apply(result, {"voice": [], "back": []}) == 0


def written(count, size, places, spans=None):
    """Такты с нотами в долях places каждого удара. Возвращает (партитура, настроение)."""
    spans = spans or [.6] * (count * size)
    beats = np.concatenate([[1.0], 1 + np.cumsum(spans)])
    chord = Chord(0, "")
    bars = [Bar(beats[i * size], beats[i * size + size], [chord] * size, [1] * size) for i in range(count)]
    notes = []
    for i, span in enumerate(spans):
        for n, x in enumerate(places):
            following = places[n + 1] if n + 1 < len(places) else 1
            notes.append((beats[i] + x * span, beats[i] + (following - .04) * span, 72 + (i + n) % 5, .8))
    measures = [arrange.Measure(i + 1, size, 0, False) for i in range(count)]
    mood = detail.write(measures, bars, {"back": notes}, list(beats[:-1]))
    lengths = tempo.lengths(bars, list(beats[:-1]))
    found = tempo.marks(lengths, 100)
    for n, m in enumerate(measures):
        m.spans, m.tempo = lengths[n], found.get(n, [])
    return arrange.Score(4, 100, size, measures, unit=detail.TICKS, compound=mood == "compound",
                         swing=mood == "swing", live=True), mood


class Feel(unittest.TestCase):
    def test_six_eight(self):
        score, mood = written(8, 2, (0, 1 / 3, 2 / 3))
        self.assertEqual(mood, "compound")
        root = ET.fromstring(musicxml.write(score).split("\n", 1)[1])
        self.assertEqual((root.find(".//beats").text, root.find(".//beat-type").text), ("6", "8"))
        self.assertIsNone(root.find(".//time-modification"))             # это не триоли
        for bar in root.iter("measure"):
            total = sum(int(n.find("duration").text) for n in bar.iter("note")
                        if n.find("staff").text == "1" and n.find("chord") is None)
            self.assertEqual(total, 24)

    def test_swing_is_written_even_and_sounds_swung(self):
        score, mood = written(8, 4, (0, 2 / 3))
        self.assertEqual(mood, "swing")
        self.assertEqual([n.length for n in score.measures[2].right if n.pitches], [6] * 8)
        self.assertIn("swing", musicxml.write(score))
        starts = [e[0] for e in piano.events(score)[0]][:3]
        self.assertAlmostEqual((starts[1] - starts[0]) / (starts[2] - starts[0]), 2 / 3, places=2)

    def test_triplets_among_eighths_stay_triplets(self):
        self.assertEqual(tempo.feel([2, 2, 3, 2] * 10, [[0, .5], [0, .5], [0, .33, .67], [0, .5]] * 10), "")

    def test_live_and_even_playback(self):
        spans = [.6] * 24 + [.6 + .1 * i for i in range(8)]
        score, _ = written(8, 4, (0,), spans)
        self.assertAlmostEqual(piano.events(score)[1][-1], sum(spans), places=3)
        self.assertAlmostEqual(piano.events(score, live=False)[1][-1], .6 * 32, places=3)


class Marks(unittest.TestCase):
    def kinds(self, pace, bpm=100):
        found = tempo.marks([[60 / p] * 4 for p in pace], bpm)
        return [(bar, kind) for bar in sorted(found) for _, kind, _ in found[bar]]

    def test_words(self):
        self.assertEqual(self.kinds([100, 102, 99, 101] * 5), [])
        self.assertEqual(self.kinds([100] * 8 + [90, 75, 60]), [(8, "rit")])
        self.assertEqual(self.kinds([100] * 8 + [88, 74] + [100] * 8), [(8, "rit"), (10, "back")])
        self.assertEqual(self.kinds([100] * 8 + [140] * 8), [(8, "tempo")])
        wavy = [100 * (1 + .25 * math.sin(i / 1.2)) for i in range(40)]
        self.assertEqual(self.kinds(wavy), [(0, "rubato")])

    def test_marks_reach_the_sheet(self):
        score, _ = written(12, 4, (0, .5), [.6] * 40 + [.7, .8, .9, 1.0, 1.1, 1.2, 1.3, 1.4])
        self.assertIn("rit.", musicxml.write(score))


class Meters(unittest.TestCase):
    def test_five_six_seven(self):
        times = np.arange(210) * .4
        for size in (5, 6, 7):
            self.assertEqual(meter.grid(times, times[::size])[2], size)

    def test_four_does_not_become_eight_or_five(self):
        times, rng = np.arange(200) * .5, np.random.default_rng(3)
        downs = [i for i in range(0, 200, 4) if rng.random() > .2] + [i for i in range(200) if rng.random() < .04]
        _, starts, size = meter.grid(times, times[sorted(set(downs))])
        self.assertEqual((size, starts), (4, list(range(0, 200, 4))))


class FakeNet:
    """Вместо нейросети: в каждом куске бас держится через стык, голос поёт одну ноту."""

    def __init__(self):
        self.prompts = []

    def write(self, piece, prompt, emit, cancelled):
        self.prompts.append(prompt)
        s = songnet
        first = len(self.prompts) == 1
        words = list(prompt) or [s.TIE]
        if first:
            words += [s.SHIFT + 100, s.PROGRAM + 33, s.POWER + 1, s.PITCH + 40]
        words += [s.SHIFT + 200, s.PROGRAM + s.VOICE, s.POWER + 1, s.PITCH + 69,
                  s.SHIFT + 300, s.POWER, s.PITCH + 69]
        if not first:
            words += [s.PROGRAM + 33, s.PITCH + 40]
        for word in words:
            emit(word)


class Songs(unittest.TestCase):
    def test_notes_cross_the_seam(self):
        net = FakeNet()
        heard = transcribe.hear_song(np.zeros((2, 44100 * 10), np.float32), net=net)
        self.assertEqual(net.prompts, [[], [songnet.PROGRAM + 33, songnet.PITCH + 40, songnet.TIE]])
        self.assertEqual(heard["back"], [[1.0, 8.0, 40, .7]])            # одна нота, а не две
        self.assertEqual(heard["voice"], [[2.0, 3.0, 69, .9], [7.0, 8.0, 69, .9]])

    def test_every_net_has_its_place(self):
        self.assertEqual(len({transcribe.slot(net) for net in transcribe.NETS}), len(transcribe.NETS))
        self.assertEqual(set(transcribe.TRUST), set(transcribe.NETS))


if __name__ == "__main__":
    unittest.main()
