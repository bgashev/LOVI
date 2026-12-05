"""Аккорды из ответов нейросети. Саму нейросеть здесь не запускаем."""
import unittest

import numpy as np

from lovi.analysis import chordnet, engine, harmony

RATE = 44100


class Fake:
    """Вместо нейросети: всегда уверенный до минор (класс 0)."""

    def run(self, _, feed):
        out = np.zeros((1, feed["feature"].shape[1], chordnet.CLASSES), np.float32)
        out[..., 0] = 12
        return [out]


class ChordNet(unittest.TestCase):
    def test_every_class_has_one_home(self):
        table = chordnet.mapping()
        self.assertEqual(table.shape, (170, len(harmony.CHORDS) + 1))
        np.testing.assert_array_equal(table.sum(axis=1), 1)

    def test_features_follow_pitch(self):
        t = np.arange(chordnet.RATE * 12) / chordnet.RATE
        feat, times = chordnet.features(np.sin(2 * np.pi * 440 * t).astype(np.float32))
        self.assertEqual(feat.shape[1], 144)
        self.assertEqual(len(feat), len(times))
        self.assertEqual(int(feat[20:80].mean(axis=0).argmax()), 90)  # ля первой октавы

    def test_engine_takes_the_network_word(self):
        t = np.arange(RATE * 10) / RATE
        tone = sum(np.sin(2 * np.pi * f * t) for f in (261.6, 311.1, 392.0))
        tone = (tone * .1 * (1 + (t % .5 < .05))).astype(np.float32)
        result = engine.analyze(np.stack([tone, tone]),
                                chords=lambda low: chordnet.listen(low, Fake()))
        self.assertEqual({c["val"] for c in result["chords"]}, {"Cm"})


if __name__ == "__main__":
    unittest.main()
