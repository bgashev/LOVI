"""Стирание: вне выделения пиксели родные, внутри — то, что дорисовала сеть."""
import unittest
from unittest import mock

import numpy as np
from PIL import Image, ImageDraw

from lovi.neural import inpaint


def white(image, mask):
    return np.full((3, 512, 512), 255, np.float32)


class Erase(unittest.TestCase):
    def test_only_selection_changes(self):
        picture = Image.new("RGB", (900, 600), (10, 20, 30))
        mask = Image.new("L", picture.size, 0)
        draw = ImageDraw.Draw(mask)
        draw.ellipse((100, 100, 160, 160), fill=255)
        draw.ellipse((700, 400, 760, 460), fill=255)
        with mock.patch.object(inpaint.seamless, "blend", lambda orig, patch, hole: np.where((hole > 20)[..., None], patch, orig)):
            out = inpaint.erase(picture, mask, run=white)
        self.assertEqual(out.size, picture.size)
        self.assertEqual(out.getpixel((130, 130)), (255, 255, 255))
        self.assertEqual(out.getpixel((730, 430)), (255, 255, 255))
        self.assertEqual(out.getpixel((450, 300)), (10, 20, 30))
        self.assertEqual(out.getpixel((5, 5)), (10, 20, 30))

    def test_two_spots_two_windows(self):
        mask = np.zeros((600, 900), bool)
        mask[100:160, 100:160] = mask[400:460, 700:760] = True
        self.assertEqual(len(inpaint.clusters(mask)), 2)

    def test_window_stays_inside(self):
        for box in ((0, 0, 40, 40), (860, 560, 900, 600), (0, 0, 900, 600)):
            left, top, right, bottom = inpaint.window(box, (900, 600))
            self.assertTrue(0 <= left < right <= 900 and 0 <= top < bottom <= 600)


if __name__ == "__main__":
    unittest.main()
