import unittest
import numpy as np
from lovi.audiolab import core


class Cross(unittest.TestCase):
    def test_equal_power_overlap(self):
        pr = core.Project()
        src = pr.add_source(np.full((2, core.RATE * 3), .5, np.float32), "п")
        t = pr.tracks[0]
        a = core.clip(src, 0, 2); b = core.clip(src, 1, 2)
        t["clips"] += [a, b]
        self.assertAlmostEqual(pr.crossings(t)[a["id"]][1], 1.0, 2)
        self.assertAlmostEqual(pr.crossings(t)[b["id"]][0], 1.0, 2)
        out = pr.track_audio(t, core.RATE * 4)
        mid = out[0, int(1.5 * core.RATE)]
        self.assertGreater(float(mid), .6)
        self.assertLess(float(out[0, int(1.5 * core.RATE)]), .75)   # без кроссфейда было бы 1.0

    def test_markers_in_state(self):
        pr = core.Project()
        pr.markers.append({"id": "x", "at": 2.0, "name": "1"})
        s = pr.state(); pr.markers = []; pr.restore(s)
        self.assertEqual(pr.markers[0]["at"], 2.0)


class Page(unittest.TestCase):
    pass


if __name__ == "__main__":
    unittest.main()


class Clean(unittest.TestCase):
    def test_denoise_lowers_noise_keeps_tone(self):
        rng = np.random.default_rng(1)
        n = core.RATE * 3
        t = np.arange(n) / core.RATE
        tone = (np.sin(2 * np.pi * 440 * t) * (t > 1.0) * (t < 2.0)).astype(np.float32) * .5
        noisy = (tone + rng.standard_normal(n).astype(np.float32) * .02)[None, :].repeat(2, 0)
        out = core.denoise(noisy)
        quiet = slice(0, core.RATE // 2)
        self.assertLess(float(np.abs(out[0, quiet]).mean()), float(np.abs(noisy[0, quiet]).mean()) * .5)
        loud = slice(int(1.2 * core.RATE), int(1.8 * core.RATE))
        self.assertGreater(float(np.abs(out[0, loud]).max()), .4)

    def test_speech_spans(self):
        n = core.RATE
        a = np.zeros((2, n * 4), np.float32)
        a[:, n // 2:n] = .3
        a[:, 3 * n:3 * n + n // 2] = .3
        spans = core.speech_spans(a)
        self.assertEqual(len(spans), 2)
        self.assertAlmostEqual(spans[0][0], .42, delta=.05)


class Eq(unittest.TestCase):
    def test_response(self):
        self.assertAlmostEqual(core.eq_response({"mid": 6.0}, 1000), 6.0, delta=.3)
        self.assertAlmostEqual(core.eq_response({}, 1000), 0.0, places=3)
        self.assertLess(abs(core.eq_response({"mid": 6.0}, 50)), 1.0)
