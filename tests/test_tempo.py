"""Окно «Темп» в Audio Editor: определение по звуку и ввод вручную без экрана."""
import os
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])

from lovi.audiolab import tempo  # noqa: E402

RATE = 44100


def drums(bpm, seconds=40):
    n = seconds * RATE
    x = np.zeros(n, np.float32)
    rng = np.random.default_rng(1)
    step = RATE * 60 / bpm
    for k in range(int(seconds * bpm / 60)):
        i = int(k * step)
        t = np.arange(2000) / RATE
        part = (np.sin(2 * np.pi * 60 * t) * np.exp(-t * 30)).astype(np.float32) * .9
        x[i:i + 2000] += part[:max(0, min(2000, n - i))]
        j = int(i + step / 2)
        x[j:j + 300] += rng.standard_normal(min(300, n - j)).astype(np.float32) * .15
    return np.stack([x, x])


def spin(seconds):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(.01)


class Detect(unittest.TestCase):
    def test_finds_tempo_within_a_percent(self):
        for bpm in (90, 128):
            found, alts = tempo.detect(drums(bpm))
            self.assertLess(abs(found - bpm), bpm * .01)
            self.assertTrue(any(abs(a - bpm * 2) < bpm * .03 or abs(a - bpm / 2) < bpm * .03 for a in alts))

    def test_short_and_silent(self):
        with self.assertRaises(tempo.TooShort):
            tempo.detect(np.zeros((2, RATE * 3), np.float32))
        with self.assertRaises(tempo.TooShort):
            tempo.detect(np.zeros((2, RATE * 20), np.float32))


class Window(unittest.TestCase):
    def test_fills_default_tempo_by_itself(self):
        d = tempo.TempoDialog(None, 120.0, lambda: drums(128, 30))
        d.show()
        spin(1.5)
        self.assertAlmostEqual(d.value(), 128, delta=1.5)
        d.close()

    def test_keeps_chosen_tempo_and_offers_found(self):
        d = tempo.TempoDialog(None, 97.0, lambda: drums(128, 30))
        d.show()
        spin(1.5)
        self.assertEqual(d.value(), 97.0)
        self.assertGreaterEqual(d.offers.count(), 2)
        d.close()

    def test_steps_halves_and_taps(self):
        d = tempo.TempoDialog(None, 100.0, None)
        d.step(1)
        self.assertEqual(d.value(), 101.0)
        d.scale(.5)
        self.assertEqual(d.value(), 50.5)
        d.put(250)
        d.scale(2)                       # за пределы не выходим
        self.assertEqual(d.value(), 250.0)
        d.taps = [time.monotonic() - .5 * k for k in range(4, 0, -1)]
        d.tapped()
        self.assertAlmostEqual(d.value(), 120, delta=6)
        self.assertFalse(d.auto.isEnabled())     # без звука определять нечего
        d.close()


if __name__ == "__main__":
    unittest.main()
