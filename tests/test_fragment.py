import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lovi.analysis import dsp, rhythm  # noqa: E402


def clicks(bpm_of, seconds):
    audio = np.zeros(int(seconds * dsp.RATE), np.float32)
    burst = (np.random.default_rng(1).standard_normal(800) * np.exp(-np.arange(800) / 120)).astype(np.float32)
    t = .1
    while t < seconds - .1:
        i = int(t * dsp.RATE)
        audio[i:i + 800] += burst * .5
        t += 60 / bpm_of(t)
    return np.stack([audio, audio])


class Fragment(unittest.TestCase):
    def test_steady(self):
        audio = clicks(lambda t: 97.3, 40)
        found = rhythm.fragment(audio, 5, 25, 97)
        self.assertAlmostEqual(found["bpm"], 97.3, delta=.8)
        self.assertLess(found["high"] - found["low"], 3)

    def test_each_part_has_its_own_tempo(self):
        audio = clicks(lambda t: 90 if t < 30 else 120, 60)
        self.assertAlmostEqual(rhythm.fragment(audio, 2, 28, 100)["bpm"], 90, delta=1)
        self.assertAlmostEqual(rhythm.fragment(audio, 32, 58, 100)["bpm"], 120, delta=1.2)

    def test_too_short_and_silence(self):
        audio = clicks(lambda t: 100, 20)
        self.assertIsNone(rhythm.fragment(audio, 1, 3))
        self.assertIsNone(rhythm.fragment(audio * 0, 0, 10))


if __name__ == "__main__":
    unittest.main()
