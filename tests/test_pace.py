"""Частота кадров: 120 на быстром мониторе, и назад к 60, если компьютер не поспевает."""
import os
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication

from lovi import pace

app = QApplication.instance() or QApplication([])


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


class Pace(unittest.TestCase):
    def test_plain_monitor(self):
        with mock.patch.object(pace, "refresh", return_value=60.0):
            self.assertEqual(pace.tune(QTimer()).interval(), 16)

    def test_fast_then_tired(self):
        with mock.patch.object(pace, "refresh", return_value=144.0):
            timer, hits = QTimer(), []
            pace.tune(timer).start()
            self.assertEqual(timer.interval(), 8)
            timer.timeout.connect(lambda: hits.append(1))
            wait(400)
            self.assertEqual(timer.interval(), 8)
            self.assertGreater(len(hits), 35)
            timer.timeout.connect(lambda: time.sleep(.014))   # тяжёлый кадр
            wait(900)
            self.assertEqual(timer.interval(), 16)
            timer.start()
            pace.tune(timer)
            self.assertEqual(timer.interval(), 16)            # сразу обратно не прыгает

    def test_stretching(self):
        pace.moved()
        self.assertTrue(pace.stretching())
        time.sleep(pace.CALM + .02)
        self.assertFalse(pace.stretching())


if __name__ == "__main__":
    unittest.main()
