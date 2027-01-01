"""Cut: квалификатор и окно в студии цвета."""
import os
import subprocess
import tempfile
import unittest

home = tempfile.mkdtemp()
os.environ.update(HOME=home, XDG_DATA_HOME=home, APPDATA=home, LOVI_DATA=home, QT_QPA_PLATFORM="offscreen")
import numpy as np
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

from lovi import convert
from lovi.editor import grade

app = QApplication.instance() or QApplication([])


def picture():
    image = QImage(64, 36, QImage.Format_ARGB32)
    for x in range(64):
        for y in range(36):
            image.setPixelColor(x, y, QColor("#C03030" if x < 32 else "#3050C0"))
    return image


class Pick(unittest.TestCase):
    def test_empty_pick_is_dropped(self):
        self.assertEqual(grade.clean({"pick": {"exposure": -50}}), {})
        self.assertEqual(grade.clean({"pick": {"color": "мусор", "shape": "звезда"}}), {})

    def test_qualifier_touches_only_its_colour(self):
        data = grade.clean({"pick": {"color": "#C03030", "sat": 0}})
        out = grade.apply(picture(), data)
        red, blue = out.pixelColor(5, 5), out.pixelColor(60, 5)
        self.assertLess(abs(red.red() - red.blue()), 6)          # красный обесцветили
        self.assertLess(abs(blue.blue() - 0xC0), 4)              # синий не тронули

    def test_window_limits_the_change(self):
        data = grade.clean({"pick": {"shape": "rect", "x": .25, "y": .5, "w": .5, "h": 1, "edge": 0, "exposure": -100}})
        out = grade.apply(picture(), data)
        self.assertLess(out.pixelColor(5, 5).red(), 150)
        self.assertLess(abs(out.pixelColor(60, 5).blue() - 0xC0), 3)

    def test_video_matches_preview(self):
        data = grade.clean({"pick": {"shape": "ellipse", "color": "#C03030", "hue": 60}})
        want = grade.apply(picture(), data)
        source = picture()
        chain = grade.filters(data, (64, 36), "t")
        raw = subprocess.run([convert.tool(), "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", "64x36", "-i", "-",
                              "-vf", chain + "format=bgra", "-frames:v", "1", "-f", "rawvideo", "-"],
                             input=bytes(source.constBits()), capture_output=True, check=True).stdout
        got = np.frombuffer(raw, np.uint8).reshape(36, 64, 4).astype(int)
        for x, y in ((16, 18), (2, 2), (48, 18)):
            c = want.pixelColor(x, y)
            self.assertLess(np.abs(got[y, x, 2::-1] - (c.red(), c.green(), c.blue())).max(), 5, (x, y))

    def test_selection_greys_the_rest(self):
        out = grade.selection(picture(), grade.clean({"pick": {"color": "#C03030"}}))
        red, blue = out.pixelColor(5, 5), out.pixelColor(60, 5)
        self.assertGreater(red.red() - red.blue(), 100)
        self.assertLess(abs(blue.red() - blue.blue()), 4)


if __name__ == "__main__":
    unittest.main()
