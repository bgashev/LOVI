"""«Дымка»: строка тает, соседи смыкаются, следов не остаётся; без движения всё убирается сразу."""
import os
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QApplication, QScrollArea, QWidget

from lovi import haze

app = QApplication.instance() or QApplication([])
TONES = ("#cc3333", "#33aa55", "#3366cc", "#ccaa33", "#8844cc", "#22aaaa")


class List(QWidget):
    HIGH, GAP = 40, 6

    def __init__(self, count):
        super().__init__()
        self.rows = list(TONES[:count])
        self.fit()

    def fit(self):
        self.setFixedHeight(len(self.rows) * 46)
        self.update()

    def box(self, n):
        return QRectF(0, n * 46, self.width(), 40)

    def paintEvent(self, _):
        p = QPainter(self)
        for n, tone in enumerate(self.rows):
            p.fillRect(self.box(n), QColor(tone))
        p.end()

    def drop(self, n):
        self.rows.pop(n)
        self.fit()


def spin(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(.004)


class Melt(unittest.TestCase):
    def setUp(self):
        self.area, self.list = QScrollArea(), List(6)
        self.area.setFrameShape(QScrollArea.NoFrame)
        self.area.setStyleSheet("background: #202020")
        self.area.setWidgetResizable(True)
        self.area.setWidget(self.list)
        self.area.resize(300, 276)
        self.area.show()
        spin(.05)

    def tone(self, y):
        """Цвет на экране, если убрать сам дым."""
        for one in self.area.findChildren(haze.Haze):
            one.hide()
        return self.area.grab().toImage().pixelColor(10, y).name()

    def remove(self, n, still=False, **more):
        with mock.patch.object(haze, "reduced_motion", lambda: still):
            haze.remove(self.list, self.list.box(n), lambda: self.list.drop(n), **more)

    def test_neighbours_wait_and_then_close_up(self):
        self.remove(1)
        self.assertEqual(len(self.list.rows), 5)                        # данные уже без строки
        self.assertEqual(len(self.area.findChildren(haze.Haze)), 1)
        self.assertEqual([self.tone(20), self.tone(66), self.tone(112)], [TONES[0], "#202020", TONES[2]])     # на экране пустое место, остальные стоят
        spin(1.3)
        self.assertFalse(self.area.findChildren(haze.Cover))
        self.assertEqual([self.tone(20), self.tone(66)], [TONES[0], TONES[2]])
        spin(2)
        self.assertFalse(self.area.findChildren(haze.Haze))

    def test_quick_and_impatient(self):
        self.remove(0, quick=True)
        spin(1.2)                                                       # сборочный Mac не всегда успевает за полсекунды
        self.assertFalse(self.area.findChildren(haze.Cover))
        self.remove(0)
        cover = self.area.findChildren(haze.Cover)[0]
        from PySide6.QtTest import QTest
        QTest.mouseClick(cover, Qt.LeftButton)                          # щёлкнули, не дожидаясь: список живой сразу
        spin(.05)
        self.assertEqual(self.tone(20), self.list.rows[0])

    def test_calm_people_and_hidden_rows(self):
        self.remove(2, still=True)
        self.assertEqual((len(self.list.rows), self.area.findChildren(haze.Haze)), (5, []))
        self.area.resize(300, 60)
        spin(.05)
        self.remove(4)                                                  # строка за краем: убрали без дыма
        self.assertEqual((len(self.list.rows), self.area.findChildren(haze.Haze)), (4, []))


if __name__ == "__main__":
    unittest.main()
