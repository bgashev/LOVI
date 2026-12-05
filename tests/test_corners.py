"""Скруглённые углы окон — со сглаживанием; съехавшие карточки и дёрганье кнопок плеера."""
import os
import sys
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QRegion
from PySide6.QtWidgets import QApplication, QWidget

from lovi import frame


class Filled(QWidget):
    """Как окна LOVI: сами заливают весь прямоугольник."""

    def paintEvent(self, _):
        QPainter(self).fillRect(self.rect(), QColor("white"))


class Corners(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_way_by_system(self):
        self.assertEqual(frame.corner_way(False, "win32", 19045), "smooth")
        self.assertEqual(frame.corner_way(False, "win32", 22631), "system")
        self.assertEqual(frame.corner_way(True, "win32", 22631), "system")
        self.assertEqual(frame.corner_way(True, "win32", 19045), "mask")
        self.assertEqual(frame.corner_way(True, "darwin"), "smooth")

    def test_edge_is_antialiased(self):
        window = Filled()
        # проверяется наш способ: на Windows 11 (и на сборочной машине) углы гладит сама система
        with mock.patch.object(frame, "corner_way", return_value="smooth"):
            frame.prepare_corners(window, 20)
        window.resize(200, 150)
        window.show()
        frame.round_corners(window, False)
        QApplication.processEvents()
        # свой холст с прозрачностью: grab() на Windows отдаёт картинку без альфа-канала
        image = QImage(window.size(), QImage.Format_ARGB32_Premultiplied)
        image.fill(Qt.transparent)
        window.render(image, QPoint(), QRegion(), QWidget.DrawChildren)
        alpha = [image.pixelColor(x, y).alpha() for x in range(20) for y in range(20)]
        window.close()
        self.assertEqual(alpha[0], 0)
        self.assertTrue(any(10 < a < 245 for a in alpha), "край без полутонов — это маска")


class StillButtons(unittest.TestCase):
    def test_hover_does_not_move_neighbours(self):
        QApplication.instance() or QApplication([])
        from lovi.editor.controls import IconButton
        button = IconButton("play", "Следующий", still=True)
        button.step(1.0)
        self.assertEqual(button.width(), button.H)


if __name__ == "__main__":
    unittest.main()
