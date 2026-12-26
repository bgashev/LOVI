"""Прокрутка с весом: разгон, докат, край, списки, тачпад; длинное объяснение HotKey видно целиком."""
import os
import tempfile
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("LOVI_DATA", tempfile.mkdtemp())
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QFontMetricsF, QWheelEvent
from PySide6.QtWidgets import QApplication, QListWidget, QPlainTextEdit, QScrollArea, QVBoxLayout, QWidget

from lovi import coast

app = QApplication.instance() or QApplication([])


def spin(seconds, till=lambda: False):
    end = time.monotonic() + seconds
    while time.monotonic() < end and not till():
        app.processEvents()
        time.sleep(.003)


def wheel(target, turn, pixels=0):
    event = QWheelEvent(QPointF(5, 5), QPointF(5, 5), QPoint(0, pixels), QPoint(0, turn), Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
    app.sendEvent(target, event)
    return event


class Weight(unittest.TestCase):
    def setUp(self):                                                 # на серверах сборки анимации Windows и Mac выключены
        patch = mock.patch.object(coast, "reduced_motion", lambda: False)
        patch.start()
        self.addCleanup(patch.stop)

    def test_calm_moves_at_once(self):
        box, inside = self.area()
        coast.under(inside)
        with mock.patch.object(coast, "reduced_motion", lambda: True):
            wheel(box.viewport(), -120)
        self.assertEqual(box.verticalScrollBar().value(), 84)
        self.assertFalse(box.coast_.down.clock.isActive())

    def area(self):
        box, inside = QScrollArea(), QWidget()
        inside.setFixedSize(200, 6000)
        box.setWidget(inside)
        box.resize(220, 400)
        box.show()
        return box, inside

    def test_rolls_on_and_settles(self):
        box, inside = self.area()
        coast.under(inside)
        coast.under(inside)                                          # второй раз ничего не портит
        bar, path = box.verticalScrollBar(), []
        wheel(box.viewport(), -120)
        self.assertLess(bar.value(), 60)                             # не прыгает сразу
        end = time.monotonic() + 2
        while box.coast_.down.clock.isActive() and time.monotonic() < end:
            spin(.01)
            path.append(bar.value())
        self.assertEqual(bar.value(), 84)
        self.assertEqual(path, sorted(path))
        for _ in range(5):
            wheel(box.viewport(), -120)
        spin(2, lambda: not box.coast_.down.clock.isActive())
        self.assertGreater(bar.value(), 84 * 6)                      # быстрые щелчки набирают ход
        was = bar.value()
        wheel(box.viewport(), 0, 37)
        self.assertEqual(bar.value(), was)
        wheel(box.viewport(), 37, 37)                                # тачпад ровно за пальцем
        self.assertEqual(bar.value(), was - 37)

    def test_edge_goes_to_outer_list(self):
        box, inside = self.area()
        column = QVBoxLayout(inside)
        rows = QListWidget()
        rows.addItems([str(n) for n in range(40)])
        rows.setFixedHeight(120)
        column.addWidget(rows)
        column.addStretch()
        app.processEvents()
        coast.under(rows.viewport())
        self.assertEqual(rows.verticalScrollMode(), QListWidget.ScrollPerPixel)
        wheel(rows.viewport(), -120)
        self.assertTrue(rows.coast_.down.clock.isActive() and not box.coast_.down.clock.isActive())
        spin(2, lambda: not rows.coast_.down.clock.isActive())
        rows.verticalScrollBar().setValue(rows.verticalScrollBar().maximum())
        wheel(rows.viewport(), -120)
        self.assertFalse(rows.coast_.down.clock.isActive())          # край: дальше листается страница

    def test_lines_are_left_alone(self):
        words = QPlainTextEdit("\n".join("строка" for _ in range(99)))
        coast.hold(words)
        self.assertFalse(words.coast_)


class Long(unittest.TestCase):
    def test_reason_is_shown_whole(self):
        from lovi.hotkey import hud, ready
        from lovi.studio import face
        words = "в этой программе нет оформления текста, а у русских букв нет жирных и наклонных двойников"
        rows = hud.fold(words, 380)
        self.assertEqual(" ".join(rows), words)
        self.assertGreater(len(rows), 1)
        self.assertTrue(all(QFontMetricsF(face(12, 500)).horizontalAdvance(r) <= 380 for r in rows))
        self.assertFalse(any("везде" in one[2] for one in ready.ALL if len(one) > 2) if hasattr(ready, "ALL") else False)


if __name__ == "__main__":
    unittest.main()
