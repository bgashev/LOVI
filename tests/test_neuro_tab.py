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

    def tearDown(self):
        self.win.close()

    def test_tabs_without_ai(self):
        """Вкладка «Убрать» ушла: убрать объект — кнопка внизу, три вкладки."""
        self.assertEqual(self.page.tab.keys, ["edit", "filters", "crop"])
        self.assertEqual(self.page.erase_btn.text(), "Убрать объект")

    def test_need_net_plate_downloads(self):
        """п.4: нет нейросети — в карточке плашка с кнопкой «Скачать», после загрузки она прячется."""
        from lovi import toolbox
        have = {"x": False}

        def fetch(progress, cancelled):
            progress(.5)
            have["x"] = True
        plate = toolbox.NeedNet([(lambda: have["x"], fetch, 88_000_000)], 280)
        from PySide6.QtWidgets import QVBoxLayout, QWidget
        self.assertFalse(plate.isVisible())                            # сама по себе отдельным окном не вылезает
        room = QWidget()
        QVBoxLayout(room).addWidget(plate)
        room.show()
        spin(.05)
        self.assertFalse(plate.isHidden())
        self.assertIn("88 МБ", plate.go.text())
        plate.press()
        spin(.5)
        self.assertTrue(plate.isHidden())
        self.assertEqual(len(self.page.needs), 1)

    def test_no_expand_or_text_fill(self):
        """п.9: «Расширить» и заливка по описанию убраны, «Убрать» на LaMa остаётся."""
        from lovi import genfill, photohub, toolbox
        self.assertFalse(hasattr(self.page, "expand_frame"))
        self.assertEqual([k for k, _, _ in genfill.PRESETS], ["rm"])
        self.assertEqual([k for k, _ in photohub.MODES], ["photo", "upscale", "cutout"])
        self.assertNotIn("expand", toolbox.FULL)
        self.assertNotIn("fill", toolbox.FULL)

if __name__ == "__main__":
    unittest.main()
