"""Плеер из дорожек: смесь, плавная громкость, место, запасной путь без звуковой карты."""
import os
import tempfile
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PySide6.QtMultimedia import QMediaPlayer
from PySide6.QtWidgets import QApplication

from lovi.analysis import stems

APP = QApplication.instance() or QApplication([])


def spin(until, seconds=10):
    end = time.time() + seconds
    while time.time() < end and not until():
        APP.processEvents()
        time.sleep(.005)
    return until()


class Mix(unittest.TestCase):
    def test_blend_ramps_without_steps(self):
        wave = np.full((4000, 2), 16000, np.int16)
        out = stems.blend({"piano": wave}, {"piano": 0.0}, {"piano": 1.0}, 0, 2000)
        self.assertAlmostEqual(float(out[0, 0]), 16000 / 32768, 3)
        self.assertLess(np.abs(np.diff(out[:, 0])).max(), .001)
        self.assertAlmostEqual(float(out[-1, 0]), 0, 3)

    def test_blend_never_clips(self):
        loud = np.full((500, 2), 32000, np.int16)
        out = stems.blend({"a": loud, "b": loud, "c": loud}, {"a": 1.5, "b": 1.5, "c": 1.5}, {}, 0, 500)
        self.assertLessEqual(float(np.abs(out).max()), 1.0)

    def test_end_of_a_short_stem(self):
        out = stems.blend({"a": np.full((100, 2), 1000, np.int16)}, {}, {}, 50, 200)
        self.assertEqual(int(np.count_nonzero(out[:, 0])), 50)

    def test_mixing_is_cheap(self):
        """Три дорожки сводятся во много раз быстрее, чем играют."""
        three = {n: np.zeros((stems.RATE * 20, 2), np.int16) for n in "abc"}
        begin = time.perf_counter()
        for at in range(0, stems.RATE * 20, 1024):
            stems.blend(three, {"a": 1, "b": 1, "c": .5}, {"a": 1, "b": 1, "c": .5}, at, 1024)
        self.assertLess(time.perf_counter() - begin, 2.0)

    def test_plays_and_seeks(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            player, seen = stems.StemPlayer(), []
            player.mediaStatusChanged.connect(seen.append)
            tone = (np.sin(np.arange(stems.RATE * 2) / 20) * 9000).astype(np.int16)
            player.setStems({"piano": np.stack([tone, tone], 1)}, {"piano": .5}, os.path.join(folder, "mix.wav"))
            self.assertTrue(spin(lambda: any(s in (QMediaPlayer.LoadedMedia, QMediaPlayer.BufferedMedia) for s in seen)))
            player.setPosition(700)
            self.assertTrue(spin(lambda: abs(player.position() - 700) < 60))
            player.setGain("piano", .2)
            player.shutdown()


if __name__ == "__main__":
    unittest.main()
