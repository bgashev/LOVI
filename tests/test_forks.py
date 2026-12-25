"""Вилки и темп слышны: сила растёт от ноты к ноте, длинная нота растёт внутри себя, темп берётся из слов."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import numpy as np

from lovi.notation import sound
from lovi.notation.model import Q, Score, Span
from lovi.notation.tempi import pace_of


class Forks(unittest.TestCase):
    def test_levels(self):
        for kind, way in (("cresc", 1), ("dim", -1)):
            s = Score(bars=2)
            s.spans = [Span(0, 8 * Q, kind, 0)]
            levels = sound.loudness(s)
            self.assertGreater((levels[-1][1] - levels[0][1]) * way, .2)
            steps = np.diff([v for _, v in levels]) * way
            self.assertTrue((steps >= -1e-9).all())

    def test_swell_inside_note(self):
        up = sound.Swell.of(.5, .74, 2.0)
        wave = sound.swelled(np.ones((2, 2 * sound.RATE), np.float32), up)
        self.assertAlmostEqual(float(wave[0, 0]), 1.0, 2)
        self.assertGreater(float(wave[0, -1]), 1.8)
        half = sound.swelled(np.ones((2, 100), np.float32), up, sound.RATE)      # кусок с середины продолжает, а не начинает
        self.assertGreater(float(half[0, 0]), 1.3)
        self.assertIsInstance(up.times(.5), sound.Swell)
        self.assertNotIsInstance(sound.Swell.of(.5, .74, .1), sound.Swell)       # короткой ноте расти некуда

    def test_words_to_tempo(self):
        for text, low, high in (("Adagio", 55, 75), ("Allegro con brio", 120, 145), ("♩ = 96", 96, 96), ("Mässig geschwind", 90, 110),
                                ("Молто", None, None), ("Molto allegro", 140, 150), ("dolce", None, None)):
            self.assertTrue(pace_of(text) is None if low is None else low <= pace_of(text) <= high, (text, pace_of(text)))


if __name__ == "__main__":
    unittest.main()
