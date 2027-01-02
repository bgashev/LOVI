import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import unittest

from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

import time

from lovi.lock import glow

app = QApplication.instance() or QApplication([])


def frame(level):
    image = QImage(320, 240, QImage.Format_RGB888)
    image.fill(QColor(level, level, level))
    return image


def run(light, value, seconds):
    light.see(value)
    for _ in range(int(seconds * 30)):
        light.step(1 / 30)
        light.seen = value
    return light.level


class Glow(unittest.TestCase):
    def test_brightness_of_face_only(self):
        image = frame(220)                      # за спиной окно, а лицо тёмное
        for x in range(100, 220):
            for y in range(60, 180):
                image.setPixelColor(x, y, QColor(30, 30, 30))
        self.assertAlmostEqual(glow.brightness(image, (100, 60, 120, 120)), 30, delta=1)
        self.assertAlmostEqual(glow.brightness(frame(80)), 80, delta=1)

    def test_day_off_dark_full_and_back(self):
        light = glow.Light()
        self.assertEqual(run(light, 140, 2), 0)
        self.assertEqual(run(light, 20, 3), 1)
        light.seen = 130                        # свет дошёл до лица: держим, не моргаем
        self.assertEqual(run(light, 130, 2), 1)
        self.assertEqual(run(light, 230, 4), 0)

    def test_picture_glows_at_edges_only(self):
        light = glow.Light()
        run(light, 20, 3)
        image = light.picture(900, 600)
        self.assertGreater(image.pixelColor(1, 75).alpha(), 220)
        self.assertEqual(image.pixelColor(112, 75).alpha(), 0)


if __name__ == "__main__":
    unittest.main()


def test_shine_lights_in_the_dark_and_goes_with_its_window():
    from PySide6.QtGui import QColor, QImage
    from PySide6.QtWidgets import QApplication, QWidget

    app = QApplication.instance() or QApplication([])
    widget = QWidget()
    widget.show()
    shine = glow.Shine(widget)
    dark = QImage(64, 48, QImage.Format_RGB888)
    dark.fill(QColor(20, 20, 20))
    shine.see(dark, None)
    for _ in range(20):
        shine.tick(.1)
    assert shine.light.level > .5 and shine.veil.isVisible()
    widget.hide()
    shine.tick(.1)
    assert shine.light.level == 0
    assert shine.veil.isVisible()                 # не щёлкает, а тает
    end = time.monotonic() + 3
    while shine.veil.isVisible() and time.monotonic() < end:
        app.processEvents()
    assert not shine.veil.isVisible() and shine.veil.windowOpacity() == 1
