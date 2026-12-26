"""Открепление: капсула тает своей формой, без квадратной подложки."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QColor, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

from lovi import haze  # noqa: E402

app = QApplication.instance() or QApplication([])


class Round(QWidget):
    def paintEvent(self, _):
        p = QPainter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#ff0000"))
        p.drawEllipse(self.rect())


class Smoke(unittest.TestCase):
    def test_shot_has_no_square_behind(self):
        host = QWidget()
        host.resize(200, 200)
        dot = Round(host)
        dot.setGeometry(50, 50, 60, 60)
        host.show()
        image = haze.clear_shot(dot, dot.rect()).toImage()
        self.assertEqual(image.pixelColor(1, 1).alpha(), 0)
        self.assertEqual(image.pixelColor(image.width() // 2, image.height() // 2).red(), 255)
        host.close()


if __name__ == "__main__":
    unittest.main()
