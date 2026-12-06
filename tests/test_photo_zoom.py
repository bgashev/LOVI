import os
import tempfile
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])


def spin(seconds):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(.02)


def wheel(view, steps, at=None):
    at = at or QPointF(view.width() / 2, view.height() / 2)
    event = QWheelEvent(at, view.mapToGlobal(at), QPoint(), QPoint(0, 120 * steps), Qt.NoButton,
                        Qt.NoModifier, Qt.NoScrollPhase, False)
    app.sendEvent(view, event)


class PhotoZoom(unittest.TestCase):
    def setUp(self):
        from lovi import toolbox, ui
        self.tmp = tempfile.mkdtemp()
        self.src = os.path.join(self.tmp, "a.jpg")
        Image.new("RGB", (4000, 2600), (90, 130, 150)).save(self.src)
        self.win = ui.Window()
        self.win.resize(1280, 860)
        self.win.show()
        self.win.open_target("photo")
        self.page = self.win.findChild(toolbox.PhotoEdit)
        self.page.add([self.src])
        spin(.4)

    def tearDown(self):
        self.win.close()

    def test_preview_is_sharper_than_old_900(self):
        self.assertGreaterEqual(max(self.page.small.size), 1200)

    def test_wheel_zooms_and_keeps_point(self):
        view = self.page.view
        at = QPointF(view.width() * .3, view.height() * .4)
        before = view.area()
        u = (at.x() - before.left()) / before.width()
        wheel(view, 3, at)
        self.assertGreater(view.zoom, 1.5)
        after = view.area()
        self.assertAlmostEqual((at.x() - after.left()) / after.width(), u, places=2)
        wheel(view, -30)
        self.assertEqual(view.zoom, 1.0)

    def test_zoom_loads_sharper_preview(self):
        view = self.page.view
        before = max(self.page.small.size)
        wheel(view, 8)
        spin(.6)
        self.assertGreater(max(self.page.small.size), before)

    def test_bar_shows_percent_and_buttons_work(self):
        self.page.zoombar.into.emit()
        self.assertGreater(self.page.view.zoom, 1.3)
        self.assertGreater(self.page.zoombar.percent, 130)
        self.page.zoombar.fit.emit()
        self.assertEqual(self.page.zoombar.percent, 100)

    def test_open_button_and_icons(self):
        page = self.page
        self.assertIn(page.open_btn, page.overlay)
        for btn in (page.hold_btn, page.next_btn, page.back_btn, page.prev, page.next):
            self.assertFalse(btn.icon().isNull())
        self.assertNotIn("→", page.next_btn.text())


class Hsl(unittest.TestCase):
    def test_hsl_moves_only_that_colour(self):
        from lovi import photo
        look = photo.neutral()
        look["hh3"], look["hs3"] = 100, -60
        green = photo.apply(Image.new("RGBA", (20, 20), (40, 160, 60, 255)), look).getpixel((3, 3))
        red = photo.apply(Image.new("RGBA", (20, 20), (200, 40, 40, 255)), look).getpixel((3, 3))
        self.assertNotEqual(green[:3], (40, 160, 60))
        self.assertTrue(all(abs(a - b) <= 2 for a, b in zip(red[:3], (200, 40, 40))))

    def test_tone_tints_shadows_not_highlights(self):
        from lovi import photo
        look = photo.neutral()
        look["ts0"], look["th0"] = 80, 220
        dark = photo.apply(Image.new("RGBA", (9, 9), (30, 30, 30, 255)), look).getpixel((2, 2))
        light = photo.apply(Image.new("RGBA", (9, 9), (240, 240, 240, 255)), look).getpixel((2, 2))
        self.assertGreater(dark[2], dark[0] + 10)
        self.assertLess(abs(light[2] - light[0]), 6)

    def test_neutral_is_untouched(self):
        from lovi import photo
        self.assertFalse(photo.colored(photo.neutral()))
