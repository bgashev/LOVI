import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np  # noqa: E402
from PySide6.QtCore import QRectF  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from lovi.editor import captions, speech  # noqa: E402

APP = QApplication.instance() or QApplication([])
LONG = (["Кофе", "с", "собой"], ["Высококачественный", "энергетический", "напиток"], ["Достопримечательностями"], ["1", "000", "000"])


class Captions(unittest.TestCase):
    def test_always_inside_safe_margins(self):
        for wide, high in ((1920, 1080), (1080, 1920), (1080, 1080), (640, 360)):
            box = QRectF(0, 0, wide, high)
            for style in captions.STYLES:
                for y in (-.45, 0, .45):
                    for words in LONG:
                        area, _ = captions.block(box, words, {**captions.USUAL, "style": style[0], "y": y})
                        self.assertGreaterEqual(area.left(), wide * .08)
                        self.assertLessEqual(area.right(), wide * .92)
                        self.assertGreaterEqual(area.top(), high * .069)
                        self.assertLessEqual(area.bottom(), high * .921)

    def test_size_is_the_same_for_short_and_long_phrases(self):
        box = QRectF(0, 0, 1080, 1920)
        kept = {**captions.USUAL, "style": "pop"}
        # самое длинное слово берём с запасом: на Mac тот же шрифт шире, а не влезающее по правилу уменьшается
        sizes = {captions.layout(box, words, kept)[2] for words in (LONG[0], ["Вкусный", "энергетический", "напиток"])}
        self.assertEqual(len(sizes), 1)

    def test_preposition_moves_to_next_line(self):
        words = [[w, n * .3, n * .3 + .25] for n, w in enumerate("Мы идём в новый парк".split())]
        self.assertEqual([[w[0] for w in row] for row in captions.groups(words)], [["Мы", "идём"], ["в", "новый", "парк"]])


class Timing(unittest.TestCase):
    def test_words_snap_to_the_voice(self):
        rate = 16000
        audio = np.random.default_rng(1).normal(0, .002, rate * 3).astype(np.float32)
        for a, b in ((.50, .90), (1.40, 2.10)):
            t = np.arange(int((b - a) * rate)) / rate
            audio[int(a * rate):int(a * rate) + len(t)] += (.3 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)
        got = speech.tighten(audio, rate, [["раз", .56, .72], ["два", 1.32, 1.48]])
        self.assertEqual([w for w, _, _ in got], ["раз", "два"])
        for (_, a, b), (x, y) in zip(got, ((.50, .90), (1.40, 2.10))):
            self.assertAlmostEqual(a, x, delta=.03)
            self.assertAlmostEqual(b, y, delta=.04)


if __name__ == "__main__":
    unittest.main()
