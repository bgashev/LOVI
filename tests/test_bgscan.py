"""«Убрать фон»: сияние вокруг фото, потом фон улетает «Дымкой», а предмет стоит; остановка, ошибка и смена фото её не ломают."""
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PIL import Image, ImageDraw
from PySide6.QtCore import QCoreApplication, Qt

QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
from PySide6.QtWidgets import QApplication, QWidget

app = QApplication.instance() or QApplication(sys.argv[:1])
from lovi import bgscan
from lovi.toolbox import Cutout


class Fly(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        for patch in (mock.patch.object(bgscan, "reduced_motion", lambda: False), mock.patch.dict(os.environ, {"LOVI_DATA": folder.name})):
            patch.start()
            self.addCleanup(patch.stop)
        self.photo = os.path.join(folder.name, "a.png")
        image, self.mask = Image.new("RGB", (300, 400), (90, 120, 160)), Image.new("L", (300, 400), 0)
        ImageDraw.Draw(self.mask).ellipse((80, 80, 220, 340), fill=255)
        image.paste((220, 120, 60), mask=self.mask)
        image.save(self.photo)
        box = QWidget()
        box.host = mock.MagicMock()
        box.host.settings = {}
        box.say = lambda *a: None
        self.box, self.page = box, Cutout(box)
        self.page.resize(1100, 700)
        box.resize(1100, 700)
        box.show()
        self.page.show()
        self.page.add([self.photo])
        self.spin(.2)
        self.addCleanup(box.close)

    def spin(self, seconds, until=lambda: False):
        end = time.monotonic() + seconds
        while time.monotonic() < end and not until():
            app.processEvents()
            time.sleep(.004)

    def test_background_flies_away(self):
        page, scan = self.page, self.page.show_
        self.assertEqual((page.edge.value, page.soft.value), (-1, -1))
        page.think(True)
        self.assertTrue(scan.playing and page.view.veiled)
        self.spin(3, lambda: scan.light == 1)
        self.assertEqual(scan.light, 1.0)
        page.masks[self.photo] = self.mask
        page.show_at(0, True)
        page.think(False)                                       # работа кончилась раньше, чем склеилось готовое
        self.spin(8, lambda: scan.state == "haze")
        self.assertEqual(scan.state, "haze")
        self.assertGreater(scan.front.toImage().pixelColor(scan.front.rect().center()).alpha(), 250)
        self.spin(12, lambda: not scan.playing)
        self.assertFalse(scan.playing or page.view.veiled)
        self.assertIsNotNone(page.view.after)

    def test_stopped_and_dropped(self):
        page, scan = self.page, self.page.show_
        page.think(True)
        self.spin(.3)
        page.think(False)
        self.spin(3, lambda: not scan.playing)
        self.assertFalse(scan.playing or page.view.veiled)      # фото снова на месте, без фона его никто не показывал
        self.assertIsNone(page.view.after)
        page.think(True)
        self.spin(.1)
        page.unshow()
        self.assertFalse(scan.playing or page.view.veiled)


if __name__ == "__main__":
    unittest.main()
