import os
import tempfile
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])


def spin(seconds):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(.02)


class NeuroTab(unittest.TestCase):
    def setUp(self):
        from lovi import toolbox, ui
        self.tmp = tempfile.mkdtemp()
        self.src = os.path.join(self.tmp, "a.jpg")
        Image.new("RGB", (200, 120), (70, 110, 130)).save(self.src)
        self.win = ui.Window()
        self.win.resize(1280, 820)
        self.win.show()
        self.win.open_target("photo")
        self.page = self.win.findChild(toolbox.PhotoEdit)
        self.page.add([self.src])
        app.processEvents()
        self.page.tab.select("ai")
        self.page.pick_tab(None)

    def tearDown(self):
        self.win.close()

    def test_tab_shows_area(self):
        self.page.refresh()
        self.assertEqual(self.page.ai_area.isVisibleTo(self.page), self.page.tab.key() == "ai")

    def test_enlarge_swaps_picture_and_reverts(self):
        from lovi.neural import upscaler
        big = lambda image, key, factor, progress=None, cancelled=None: image.resize(
            (image.width * factor, image.height * factor))
        with mock.patch.object(upscaler, "upscale", big), mock.patch.object(upscaler, "ready", lambda k: True):
            first = self.page.paths[0]
            self.page.enlarge_photo(2)
            spin(1.5)
            self.assertNotEqual(self.page.paths[0], first)
            self.assertEqual(Image.open(self.page.paths[0]).size, (400, 240))
            self.page.neuro_revert()
            self.assertEqual(self.page.paths[0], first)

    def test_cutout_keeps_alpha_as_png(self):
        from lovi import toolwork
        mask = Image.new("L", (64, 64), 255)
        with mock.patch.object(toolwork, "raw_mask", lambda image, net=None: mask):
            self.page.cut_background()
            spin(1.5)
            path = self.page.paths[0]
            self.assertTrue(path.lower().endswith(".png"))
            self.assertEqual(Image.open(path).mode, "RGBA")

    def test_expand_calls_fillgen(self):
        from lovi import fillgen
        from lovi.llm import media
        seen = {}

        def fake(store, model, picture, sides, prompt, progress, cancelled, **kw):
            seen["sides"] = sides
            return picture.resize((picture.width + sum(sides[::2]), picture.height + sum(sides[1::2])))

        with mock.patch.object(fillgen, "expand", fake), \
                mock.patch.object(fillgen, "choose", lambda store, key="auto": {"key": "x", "name": "x"}), \
                mock.patch.object(media, "engine_problem", lambda: ""):
            self.page.sides = {"l", "r"}
            self.page.grow = 50
            self.page.expand_frame()
            spin(1.5)
        self.assertEqual(seen["sides"], (100, 0, 100, 0))
        self.assertEqual(Image.open(self.page.paths[0]).size, (400, 120))


if __name__ == "__main__":
    unittest.main()
