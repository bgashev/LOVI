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

    def test_grows_smoothly(self):
        sizes, shots = [], []

        def look():
            size = self.w.width(), self.w.height()
            if not sizes or sizes[-1] != size:
                sizes.append(size)
            if os.environ.get("SHOT") and self.tools.curtain is not None and self.tools.curtain.anim and self.tools.curtain.t - (shots[-1] if shots else -1) > .16:
                shots.append(self.tools.curtain.t)
                self.w.grab().save(f"{os.environ['SHOT']}open_{len(shots)}.png")
        start = self.w.width(), self.w.height()
        self.tools.open("dock")
        self.assertIsNotNone(self.tools.curtain)
        self.assertEqual((self.w.width(), self.w.height()), start)              # прыжка нет: сначала сборка, потом движение
        self.spin(1.2, look)
        self.assertIsNone(self.tools.curtain)
        self.assertGreater(len(sizes), 5)
        self.assertLess(max(abs(b[0] - a[0]) for a, b in zip(sizes, sizes[1:])), abs(sizes[-1][0] - start[0]) * .5)      # экран проверки узкий: там окно ужимается
        page = self.tools.page
        self.assertGreaterEqual(self.w.width(), min(page.want[0], self.w.screen().availableGeometry().width()))
        self.assertTrue(page.updatesEnabled())
        self.assertEqual(page.size(), self.tools.size())
        self.assertIn("dock", self.tools.awoken)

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
            self.spin(2.2)
            self.assertEqual(self.tools.page.key, "clicker")
            self.tools.back(False)
            self.tools.open("clicker")
            self.assertIsNone(self.tools.sleepy)
            self.spin(.8)


if __name__ == "__main__":
    unittest.main()
