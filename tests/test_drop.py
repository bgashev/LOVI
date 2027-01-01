"""«Капля» в Face ID."""
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from PySide6.QtCore import QRectF

from lovi.visor.drop import Drop

BOX = QRectF(100, 100, 260, 260)


class Shape(unittest.TestCase):
    def test_circle_stays_circle(self):
        drop = Drop(BOX)
        for i in range(24):
            angle = i / 24 * 2 * math.pi
            at, _ = drop.edge(angle, 10)
            self.assertAlmostEqual(at.x(), 230 + 140 * math.cos(angle), places=5)
            self.assertAlmostEqual(at.y(), 230 + 140 * math.sin(angle), places=5)

    def test_frame_always_fills_the_window(self):
        for size in (.5, .9, 1.0, 1.15, 1.4, 2.0):
            for x, y in ((.5, .5), (.05, .1), (.95, .9)):
                for image in ((640, 360), (640, 480)):
                    drop = Drop(BOX, (x, y, size), image)
                    window = drop.path().boundingRect()
                    self.assertTrue(drop.frame.adjusted(-.01, -.01, .01, .01).contains(window), (size, x, y, image))


if __name__ == "__main__":
    unittest.main()
