"""Ползунок фрагмента: линза «Стекло» не вылезает за дорожку, время следует за ней."""
import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from lovi.trim import Trim

app = QApplication.instance() or QApplication([])


class Glass(unittest.TestCase):
    def setUp(self):
        self.trim = Trim(200)
        self.trim.resize(430, 34)
        self.trim.choice.select("cut")
        self.trim.show()
        app.processEvents()
        self.track = self.trim.track

    def drag(self, start, end):
        middle = self.track.height() // 2
        QTest.mousePress(self.track, Qt.LeftButton, pos=QPoint(round(start), middle))
        QTest.mouseMove(self.track, QPoint(round(end), middle))
        QTest.mouseRelease(self.track, Qt.LeftButton, pos=QPoint(round(end), middle))

    def test_lens_stays_inside(self):
        for a, b in ((0, 60), (0, 200), (140, 200), (0, 1), (199, 200)):
            self.track.a, self.track.b = float(a), float(b)
            lens = self.track.window_rect()
            self.assertGreaterEqual(lens.left(), 3)
            self.assertLessEqual(lens.right(), self.track.width() - 3)

    def test_middle_moves_whole_piece(self):
        middle = self.track.x(30)
        self.drag(middle, middle + self.track.width() * .3)
        a, b = self.trim.cut()
        self.assertGreater(a, 30)
        self.assertEqual(b - a, 60)
        self.assertEqual(self.trim.fields[0].text(), f"{a // 60}:{a % 60:02d}")

    def test_edge_changes_length(self):
        self.drag(self.track.x(60) - 3, self.track.width() + 50)
        self.assertEqual((self.track.a, self.track.b), (0, 200))


if __name__ == "__main__":
    unittest.main()
