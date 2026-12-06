import unittest

import numpy as np

from lovi.neural import seamless


def scene(h=400, w=500):
    y, x = np.mgrid[0:h, 0:w]
    base = np.stack([90 + x * .12, 120 + y * .08, 150 - x * .05], -1)
    rng = np.random.default_rng(3)
    return np.clip(base + rng.normal(0, 4, base.shape), 0, 255).astype(np.uint8)


def hole(h=400, w=500):
    m = np.zeros((h, w), np.uint8)
    m[140:260, 180:320] = 255
    return m


class Seamless(unittest.TestCase):
    def test_colour_shift_is_removed_at_the_edge(self):
        orig = scene()
        m = hole()
        # нейросеть перерисовывает всё окно, и цвет у неё чуть «уехал» (как у LaMa)
        patch = np.clip(orig.astype(np.int16) + np.array([34, -22, 18]), 0, 255).astype(np.uint8)
        naive = orig.copy()
        naive[m > 0] = patch[m > 0]
        fixed = seamless.blend(orig, patch, m)

        def seam(img):
            inside = img[142:146, 190:310].astype(float)           # полоса у верхнего края дыры
            outside = img[134:138, 190:310].astype(float)
            return abs(inside.mean(axis=(0, 1)) - outside.mean(axis=(0, 1))).max()

        self.assertGreater(seam(naive), 15)
        self.assertLess(seam(fixed), 6)

    def test_outside_is_untouched_far_away(self):
        orig = scene()
        fixed = seamless.blend(orig, orig[::-1].copy(), hole())
        self.assertTrue((fixed[:60] == orig[:60]).all())
        self.assertTrue((fixed[:, :60] == orig[:, :60]).all())

    def test_smooth_patch_gets_grain(self):
        orig = scene()
        flat = np.full_like(orig, 128)
        fixed = seamless.blend(orig, flat, hole())
        centre = fixed[170:230, 210:290].astype(float)
        self.assertGreater(centre.std(), 2.0)

    def test_empty_hole_changes_nothing(self):
        orig = scene()
        fixed = seamless.blend(orig, orig, np.zeros(orig.shape[:2], np.uint8))
        self.assertTrue((fixed == orig).all())
