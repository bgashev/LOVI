"""Разбор без вокала: сетка не едет, гармония чистится, правки не теряются, кэш надёжен."""
import copy
import os
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from lovi import toolwork
from lovi.analysis import backing, engine, model
from test_analysis import RATE, song


def singer(length):
    """Громкий «вокал» мимо аккордов: тянет ноты с вибрато и меняет их каждые две секунды."""
    t = np.arange(length) / RATE
    notes = np.array([61, 66, 58, 68, 63, 70])[(t // 2).astype(int) % 6]
    freq = 440 * 2 ** ((notes - 69) / 12) * (1 + .006 * np.sin(2 * np.pi * 5.5 * t))
    phase = 2 * np.pi * np.cumsum(freq) / RATE
    return (sum(np.sin(phase * k) / k for k in (1, 2, 3, 4)) * .22).astype(np.float32)


def right(result, truth):
    return sum(any(c["start"] <= (a + b) / 2 < c["end"] and c["val"] == n for c in result["chords"])
               for a, b, n in truth)


class Backing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.clean, cls.truth = song()
        cls.mix = (cls.clean + singer(cls.clean.shape[1])).astype(np.float32)
        cls.with_voice = model.prepare(engine.analyze(cls.mix))
        cls.without = model.prepare(engine.analyze(cls.mix, backing=cls.clean))

    def test_grid_is_the_same(self):
        for name in ("beats", "bars", "meters", "bpm", "lufs", "peak", "wave", "tempo"):
            self.assertEqual(self.with_voice[name], self.without[name], name)

    def test_chords_get_better(self):
        self.assertGreater(right(self.without, self.truth), right(self.with_voice, self.truth))
        self.assertGreaterEqual(right(self.without, self.truth), len(self.truth) - 2)

    def test_edits_survive_switching(self):
        source = copy.deepcopy(self.with_voice)
        chord = source["chords"][2]
        model.edit(chord, "Bm7")
        target = backing.carry(source, copy.deepcopy(self.without))
        found = [c for c in target["chords"] if c["st"] == "ok"]
        self.assertEqual([(c["val"], c["start"], c["end"]) for c in found],
                         [("Bm7", chord["start"], chord["end"])])
        spans = [(c["start"], c["end"]) for c in target["chords"]]
        self.assertTrue(all(a < b for a, b in spans))
        self.assertTrue(all(x[1] <= y[0] + .01 for x, y in zip(spans, spans[1:])))

    def test_differences(self):
        self.assertEqual(backing.differences(self.without, self.without), [])
        self.assertTrue(backing.differences(self.with_voice, self.without))

    def test_voice_share(self):
        self.assertIn("почти нет", backing.verdict(backing.share(self.clean, self.clean)))
        self.assertEqual(backing.verdict(backing.share(self.mix, self.clean)), "")
        self.assertIn("Кроме голоса", backing.verdict(backing.share(self.mix, self.mix * .02)))

    def test_cache(self):
        calls = []

        def remove(mix, progress, cancelled):
            calls.append(1)
            return mix * .5

        audio = self.mix[:, :RATE * 3]
        with tempfile.TemporaryDirectory() as folder:
            target = backing.cache(os.path.join(folder, "abc.json"))
            first = backing.make(audio, target, remove=remove)
            second = backing.make(audio, target, remove=remove)
            self.assertEqual(len(calls), 1)
            np.testing.assert_allclose(first, second, atol=1e-3)
            with open(target, "r+b") as file:   # оборванный файл пересчитывается
                file.truncate(1000)
            backing.make(audio, target, remove=remove)
            self.assertEqual(len(calls), 2)
            self.assertFalse([n for n in os.listdir(folder) if n.endswith(".tmp")])

    def test_cancel_leaves_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            target = os.path.join(folder, "x-minus.wav")
            with self.assertRaises(toolwork.Cancelled):
                backing.make(self.mix[:, :RATE], target, cancelled=lambda: True,
                             remove=lambda mix, p, c: mix)
            self.assertEqual(os.listdir(folder), [])


if __name__ == "__main__":
    unittest.main()
