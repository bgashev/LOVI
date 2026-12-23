"""Сетка долей из находок нейросети. Саму нейросеть здесь не запускаем."""
import unittest

import numpy as np

from lovi.analysis import beatnet, meter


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
        times, strong, size = meter.grid(beats, downs)
        self.assertEqual(size, 4)
        np.testing.assert_allclose(np.diff(times), .5)
        self.assertEqual(set(np.diff(strong).tolist()), {4})

    def test_nothing_found(self):
        self.assertIsNone(meter.grid(np.arange(4.0), np.array([0.0])))



class Grid(unittest.TestCase):
    """Живой темп и ошибки слуха не должны ломать такты."""

    def check(self, gaps, bars=None, drop=(), false=(), extra=()):
        times = np.concatenate([[.5], .5 + np.cumsum(gaps)])
        starts = np.cumsum([0] + list(bars or [4] * (len(times) // 4)))
        starts = [int(i) for i in starts if i < len(times)]
        beats = np.sort(np.concatenate([times, [(times[i] + times[i + 1]) / 2 for i in extra]]))
        downs = times[sorted((set(starts) - set(drop)) | set(false))]
        found, begins, size = meter.grid(beats, downs)
        np.testing.assert_allclose(found, times)
        self.assertEqual(begins, starts)
        return size

    def test_tempo_breathes(self):
        steady = np.full(159, .5)
        slower = steady.copy()
        slower[-40:] *= np.linspace(1, 1.9, 40)
        for gaps in (steady, slower, .5 * (1 + .3 * np.sin(np.arange(159) / 9)), .6 * np.linspace(1, .6, 159)):
            self.assertEqual(self.check(gaps), 4)

    def test_click_track_fills_the_quiet_intro(self):
        """Песня под метроном: тихое вступление, где сеть слышит триоли, получает ту же ровную сетку."""
        step, rng = .7059, np.random.default_rng(3)
        song = 40 * step + np.arange(300) * step + rng.normal(0, .008, 300)
        intro = np.arange(1, 40 * step, step * 4 / 3) + rng.normal(0, .03, len(np.arange(1, 40 * step, step * 4 / 3)))
        times, starts, size = meter.grid(np.concatenate([intro, song]), song[::4])
        self.assertEqual(size, 4)
        self.assertAlmostEqual(float(np.median(np.diff(times))), step, 3)
        self.assertLess(np.abs(np.diff(times) - step).max(), .01)
        self.assertEqual({b - a for a, b in zip(starts, starts[1:])}, {4})

    def test_mistakes_do_not_tear_bars(self):
        self.check(np.full(159, .5), drop=(16, 60, 100), false=(30, 77, 130), extra=(21, 90))

    def test_real_changes_are_kept(self):
        self.check(np.full(159, .5), bars=[4] * 15 + [2] + [4] * 25)
        self.assertEqual(self.check(np.full(159, .5), bars=[4] * 12 + [3] * 12 + [4] * 20), 4)
        self.assertEqual(self.check(np.full(119, .5), bars=[3] * 40, drop=(30, 60)), 3)


if __name__ == "__main__":
    unittest.main()
