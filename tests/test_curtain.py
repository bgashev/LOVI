"""Инструмент открывается плавно: собирается под снимком, окно растёт понемногу, торопливый щелчок ничего не ломает."""
import os
import tempfile
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
from PySide6.QtCore import QCoreApplication, Qt

QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])


class Opening(unittest.TestCase):
    def setUp(self):
        from lovi import ui, warmup, widgets
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        for patch in (mock.patch.dict(os.environ, {"LOVI_DATA": folder.name}), mock.patch.object(widgets, "_still", False)):
            patch.start()
            self.addCleanup(patch.stop)
        for key in ("dock", "timer", "clicker"):
            warmup.read(key)
        self.w = ui.Window()
        self.addCleanup(self.w.close)
        self.w.resize(900, 640)
        self.w.show()
        self.spin(.3)
        self.w.set_section(ui.TOOLS)
        self.spin(.6)
        self.tools = self.w.tools

    def spin(self, seconds, seen=None):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            app.processEvents()
            if seen is not None:
                seen()
            time.sleep(.003)

    def test_size_stays(self):
        """Инструмент открывается в том окне, какое есть, и после выхода размер тот же."""
        room = self.w.screen().availableGeometry()
        least = min(960, room.width()), min(660, room.height())
        self.w.resize(max(900, least[0]), max(700, least[1]))
        self.spin(.2)
        start, sizes = (self.w.width(), self.w.height()), set()
        self.tools.open("dock")
        self.spin(1.2, lambda: sizes.add((self.w.width(), self.w.height())))
        self.tools.back()
        self.spin(.9, lambda: sizes.add((self.w.width(), self.w.height())))
        self.assertEqual(sizes, {start})

    def test_too_small_grows_to_least(self):
        """Окно сжато так, что инструмент не помещается: подрастает только до наименьшего."""
        self.w.resize(720, 620)
        self.spin(.2)
        self.tools.open("dock")
        self.spin(1.2)
        room, page = self.w.screen().availableGeometry(), self.tools.page
        self.assertEqual(self.w.width(), max(720, min(page.least[0], room.width())))
        self.assertEqual(self.w.height(), max(620, min(page.least[1], room.height())))
        self.assertEqual(page.size(), self.tools.size())

    def test_hurry(self):
        """Нажали другой инструмент или «Назад» посреди движения."""
        self.tools.open("dock")
        self.spin(.12)
        self.tools.open("timer")
        self.spin(.1)
        self.tools.open("clicker")
        self.tools.back()
        self.spin(.9)
        self.assertIsNone(self.tools.curtain)
        self.assertIsNone(self.tools.page)
        self.tools.open("timer")
        self.spin(.9)
        self.assertEqual(self.tools.page.key, "timer")
        for page in self.tools.pages.values():
            self.assertTrue(page.updatesEnabled())
        self.assertEqual(self.tools.page.size(), self.tools.size())

    def test_slow_gets_a_show(self):
        """Тяжёлый инструмент в следующий раз встречает заставкой, и только однажды за запуск."""
        self.w.settings["open_cost"] = {"clicker": 900}
        with mock.patch.dict(os.environ, {"QT_QPA_PLATFORM": "windows"}):
            self.tools.open("clicker")
            self.assertIsNotNone(self.tools.sleepy)
            self.spin(3.8)
            self.assertEqual(self.tools.page.key, "clicker")
            self.tools.back(False)
            self.tools.open("clicker")
            self.assertIsNone(self.tools.sleepy)
            self.spin(.8)


if __name__ == "__main__":
    unittest.main()
