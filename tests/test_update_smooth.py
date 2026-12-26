"""Плашка обновления: вырастает без скачка и не дышит, пока идут проценты."""
import unittest
from unittest import mock

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from lovi import updateline
from lovi.updateline import HIGH, UpdateLine

app = QApplication.instance() or QApplication([])


class Smooth(unittest.TestCase):
    @mock.patch.object(updateline, "reduced_motion", lambda: False)     # на сборочной машине эффекты выключены
    def test_grows_then_stays(self):
        window = QWidget()
        line = UpdateLine(window)
        line.hide()
        window.resize(500, 100)
        window.show()
        line.show_state("offer", "Новая 3.153")
        self.assertLess(line.width(), line.full_width())
        QTest.qWait(1100)
        self.assertEqual(line.width(), line.full_width())
        line.show_state("load", "Качаю 0%")
        QTest.qWait(800)
        wide = line.width()
        for share in (.05, .5, 1.0):
            line.show_state("load", f"Качаю {share * 100:.0f}%", progress=share)
            QTest.qWait(60)
            self.assertEqual(line.width(), wide)
        QTest.qWait(600)
        self.assertAlmostEqual(line.fill, 1.0)
        self.assertGreater(wide, HIGH)


if __name__ == "__main__":
    unittest.main()
