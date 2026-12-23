"""Убрать объект: у нейросети есть потолок по размеру, и программа говорит о нём сразу."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PIL import Image, ImageDraw

from lovi import toolwork
from lovi.neural import inpaint


def mask(*boxes, size=(1200, 800), width=0):
    out = Image.new("L", size, 0)
    for box in boxes:
        ImageDraw.Draw(out).line(box, 255, width) if width else ImageDraw.Draw(out).rectangle(box, 255)
    return out


class Limit(unittest.TestCase):
    def test_what_fits(self):
        self.assertFalse(inpaint.too_big(mask((100, 100, 300, 320))))                    # мусорка: 4,6%
        self.assertTrue(inpaint.too_big(mask((100, 100, 500, 400))))                     # полчеловека: 12%
        self.assertFalse(inpaint.too_big(mask((0, 100, 1199, 700), width=9)))            # провод через весь кадр
        small = [(x, 60, x + 190, 220) for x in (0, 330, 660)]
        self.assertFalse(inpaint.too_big(mask(*small)))                                  # три отдельных: 9%
        self.assertTrue(inpaint.too_big(mask(*small, *[(a, 460, b, 620) for a, _, b, _ in small])))   # шесть: уже много
        self.assertTrue(inpaint.too_big(np.ones((50, 50), bool)))
        self.assertFalse(inpaint.too_big(np.zeros((50, 50), bool)))

    def test_erase_refuses_before_work(self):
        def run(*_):
            raise AssertionError("нейросеть не должна была запускаться")
        with self.assertRaises(toolwork.Failed) as caught:
            inpaint.erase(Image.new("RGB", (1200, 800)), mask((0, 0, 900, 700)), run=run)
        self.assertIn("слишком большой", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
