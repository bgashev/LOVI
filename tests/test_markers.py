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
