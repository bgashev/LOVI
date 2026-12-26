"""Плашки действий на полотне HotKey: кладутся куда угодно, место запоминается, бросок на другую меняет порядок."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QObject, QPoint, QPointF, Qt, Signal
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from lovi.hotkey import board as canvas, steps


class Service(QObject):
    began, stepped, share, ended = Signal(str), Signal(str, int), Signal(str, float, str), Signal(str, str, bool)
    taken = set()


def drag(board, start, end):
    for kind, at, held in ((QMouseEvent.MouseButtonPress, start, Qt.LeftButton), (QMouseEvent.MouseMove, end, Qt.LeftButton),
                           (QMouseEvent.MouseMove, end, Qt.LeftButton), (QMouseEvent.MouseButtonRelease, end, Qt.NoButton)):
        QApplication.sendEvent(board, QMouseEvent(kind, QPointF(at), QPointF(at), Qt.LeftButton, held, Qt.NoModifier))


class Drag(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        self.board = canvas.Board(Service())
        self.board.resize(800, 700)
        self.one = {"id": "a", "when": {"kind": "words"}, "steps": steps.check([{"do": "volume"}, {"do": "command"}])}
        self.board.show_one(self.one)
        self.saved = []
        self.board.placed.connect(lambda: self.saved.append(1))

    def middle(self, n):
        return self.board.box(n).center().toPoint()

    def test_free_place_stays(self):
        other = self.board.box(2).topLeft()
        drag(self.board, self.middle(1), QPoint(300, 500))
        self.assertEqual(self.saved, [1])
        self.assertAlmostEqual(self.board.place(1).x(), 300 - canvas.W / 2, delta=2)
        self.assertAlmostEqual(self.board.place(1).y(), 500 - canvas.H / 2, delta=2)
        self.assertLess((self.board.place(2) - other).manhattanLength(), 2)          # соседняя не поехала
        self.assertEqual([s["do"] for s in self.one["steps"]], ["volume", "command"])
        kept = steps.check(self.one["steps"])
        self.assertEqual(kept[0]["at"], self.one["steps"][0]["at"])                  # переживает сохранение

    def test_drop_on_another_swaps(self):
        moved = []
        self.board.moved.connect(lambda a, b: moved.append((a, b)))
        drag(self.board, self.middle(1), self.middle(2))
        self.assertEqual(moved, [(0, 1)])

    def test_stays_inside(self):
        drag(self.board, self.middle(1), QPoint(-500, -500))
        self.assertEqual(self.board.place(1), QPointF(8, 8))


if __name__ == "__main__":
    unittest.main()
