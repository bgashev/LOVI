"""Окна Qt не удаляются из фоновых потоков и из сигнала собственной анимации."""
import gc
import os
import sys
import threading
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from lovi import upkeep, zoom

app = QApplication.instance() or QApplication([])


class Ring(QWidget):
    """Окно, которое ссылается само на себя: его убирает только сборщик мусора."""

    def __init__(self, dead):
        super().__init__()
        self.me = self
        self.tick = QTimer(self)
        self.tick.start(5)
        self.destroyed.connect(lambda *_: dead.append(threading.current_thread()),
                               Qt.DirectConnection)


class Upkeep(unittest.TestCase):
    def test_garbage_dies_in_main_thread(self):
        dead = []
        gc.collect()
        with mock.patch.object(upkeep, "EVERY", 20):
            sweeper = upkeep.Sweeper()
        self.addCleanup(gc.enable)
        for _ in range(5):
            Ring(dead)

        def litter():
            until = time.monotonic() + 1
            while time.monotonic() < until:
                for _ in range(400):
                    ring = []
                    ring.append(ring)
                time.sleep(.001)

        worker = threading.Thread(target=litter)
        worker.start()
        QTest.qWait(1600)
        worker.join()
        sweeper.timer.stop()
        self.assertEqual(len(dead), 5)
        self.assertEqual(set(dead), {threading.main_thread()})

    def test_zoom_outlives_its_animation(self):
        window = QWidget()
        window.resize(300, 200)
        window.show()
        ended, dead = [], []
        keep = []

        def done():                 # главное окно в этот миг тоже отпускает снимок
            ended.append(1)
            keep.clear()

        shot = zoom.Zoom(window, done)
        keep.append(shot)
        shot.destroyed.connect(lambda *_: dead.append(1))
        shot.start()
        del shot
        for _ in range(100):
            QTest.qWait(20)
            if ended:
                break
        self.assertTrue(ended)
        self.assertTrue(zoom._leaving or dead)
        for _ in range(100):            # медленной машине двухсот миллисекунд на прощание мало
            if dead and not zoom._leaving:
                break
            QTest.qWait(50)
        self.assertEqual((len(zoom._leaving), len(dead)), (0, 1))


if __name__ == "__main__":
    unittest.main()
