"""Инструменты читаются заранее; не успели — экран ожидания доводит до страницы."""
import os
import threading
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication, QWidget

from lovi import toolbox, warmup

app = QApplication.instance() or QApplication([])


class Warmup(unittest.TestCase):
    def test_order_is_real(self):
        self.assertFalse(set(warmup.ORDER) - set(toolbox.FULL))

    def test_every_tool_has_a_figure(self):
        from lovi.home import draw_thing
        for key in warmup.ORDER:
            host = QWidget()
            veil = warmup.Waking.__new__(warmup.Waking)
            veil.key = key
            spots = warmup.figure(lambda p, box: warmup.Waking.thing(veil, p, box, draw_thing), 200)
            self.assertEqual(len(spots), 200, key)
            self.assertGreater(max(x for x, _ in spots) - min(x for x, _ in spots), .6, key)
            host.deleteLater()

    def test_waits_for_slow_disk(self):
        hold, real, opened = threading.Event(), warmup.importlib.import_module, []
        warmup._asked.pop("timer", None)
        warmup.importlib.import_module = lambda name: hold.wait(3)
        try:
            host = QWidget()
            host.resize(936, 640)
            host.show()
            veil = warmup.Waking(host, "timer", "Таймер", lambda: opened.append(time.monotonic()))
            loop = QEventLoop()
            QTimer.singleShot(1100, loop.quit)
            loop.exec()
            if os.environ.get("SHOT"):
                host.grab().save(os.environ["SHOT"])
            self.assertFalse(opened)
            hold.set()
            QTimer.singleShot(1900, loop.quit)
            loop.exec()
            self.assertEqual(len(opened), 1)
            veil.deleteLater()
        finally:
            warmup.importlib.import_module = real
            warmup._asked.pop("timer", None)


if __name__ == "__main__":
    unittest.main()
