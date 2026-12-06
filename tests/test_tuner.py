import unittest

import numpy as np

from lovi.tuner import engine as t


def tone(freq, seconds=.3, rate=t.RATE, harmonics=(1, .5, .3)):
    x = np.arange(int(seconds * rate)) / rate
    return sum(a * np.sin(2 * np.pi * freq * (i + 1) * x) for i, a in enumerate(harmonics)).astype(np.float32) * .3


class Pitch(unittest.TestCase):
    def test_strings_are_found(self):
        for name, midi in t.INSTRUMENTS["guitar"][1] + t.INSTRUMENTS["bass"][1]:
            want = t.frequency(midi)
            got, clarity = t.pitch(tone(want))
            self.assertAlmostEqual(got, want, delta=want * .005, msg=name)
            self.assertGreater(clarity, .8)

    def test_note_and_cents(self):
        self.assertEqual(t.note_of(440.0)[:2], ("A", 4))
        name, octave, cents, midi = t.note_of(t.frequency(64) * 2 ** (20 / 1200))
        self.assertEqual((name, octave), ("E", 4))
        self.assertAlmostEqual(cents, 20, delta=.5)
        self.assertEqual(midi, 64)

    def test_reference_pitch_shifts_notes(self):
        self.assertEqual(t.note_of(432.0, 432.0)[:2], ("A", 4))
        self.assertAlmostEqual(t.note_of(440.0, 432.0)[2], 31.8, delta=.5)

    def test_silence_and_noise(self):
        self.assertEqual(t.pitch(np.zeros(4096, np.float32)), (0.0, 0.0))
        noise = (np.random.default_rng(1).normal(size=4096) * .1).astype(np.float32)
        self.assertLess(t.pitch(noise)[1], .6)

    def test_nearest_string(self):
        strings = t.INSTRUMENTS["guitar"][1]
        self.assertEqual(t.nearest(45.3, strings), 1)
        self.assertEqual(t.nearest(60, ()), -1)

    def test_reading_holds_then_fades(self):
        r = t.Reading()
        for _ in range(4):
            r.feed(440.0, .95)
        self.assertTrue(r.inside)
        for _ in range(30):
            r.feed(0.0, 0.0)
        self.assertFalse(r.sounding)


if __name__ == "__main__":
    unittest.main()
