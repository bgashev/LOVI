"""Сетка долей из находок нейросети. Саму нейросеть здесь не запускаем."""
import unittest

import numpy as np

from lovi.analysis import beatnet


class Fake:
    """Вместо нейросети: вершина каждые 25 кадров, сильная — каждые 100."""

    def run(self, _, feed):
        count = feed["spect"].shape[1]
        beat, down = np.full((1, count), -5.0), np.full((1, count), -5.0)
        beat[0, 6::25], down[0, 6::100] = 5, 5
        return beat, down


class BeatNet(unittest.TestCase):
    def test_spectrogram_shape(self):
        out = beatnet.spectrogram(np.random.default_rng(1).normal(0, .1, beatnet.RATE * 2))
        self.assertEqual(out.shape, (101, 128))
        self.assertGreaterEqual(out.min(), 0)

    def test_long_piece_is_stitched(self):
        beat, down = beatnet.frames(Fake(), np.zeros((3700, 128), np.float32))
        self.assertEqual(len(beat), 3700)
        self.assertGreater(beat.min(), -100)  # дыр между кусками нет
        self.assertGreater(len(beatnet.peaks(beat)), 100)

    def test_half_time_and_missed_downbeat(self):
        dense = np.arange(0, 8, .5)
        sparse = np.arange(8, 16, 1.0)
        beats = np.concatenate([dense, sparse, np.arange(16, 24, .5)])
        downs = np.array([0.0, 2, 4, 6, 8, 10, 12, 14, 16, 20, 22])  # такт на 18 пропущен
        times, strong, size = beatnet.tidy(beats, downs)
        self.assertEqual(size, 4)
        np.testing.assert_allclose(np.diff(times), .5)
        self.assertEqual(set(np.diff(strong).tolist()), {4})

    def test_nothing_found(self):
        self.assertIsNone(beatnet.tidy(np.arange(4.0), np.array([0.0])))


if __name__ == "__main__":
    unittest.main()
