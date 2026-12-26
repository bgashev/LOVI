"""Снимок страницы со списком (занавес при открытии) не должен сдвигать содержимое прокрутки."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QApplication, QScrollArea, QWidget

from lovi.curtain import Curtain
from lovi.llm.edges import Edges


class Block(QWidget):
    def paintEvent(self, _):
        QPainter(self).fillRect(0, 0, self.width(), 40, QColor("#ff0000"))


class Snapshot(unittest.TestCase):
    def test_short_list_stays_put(self):
        app = QApplication.instance() or QApplication([])
        window = QWidget()
        window.resize(400, 600)
        page = QWidget(window)                                   # как инструмент внутри окна
        page.setGeometry(0, 40, 300, 500)
        area = QScrollArea(page)
        area.setFrameShape(QScrollArea.NoFrame)
        area.setWidgetResizable(True)
        block = Block()
        block.setFixedHeight(100)
        area.setWidget(block)
        area.setGeometry(20, 150, 260, 300)
        area.viewport().setGraphicsEffect(Edges(area, 40))
        window.show()
        app.processEvents()
        spot = area.viewport().mapTo(page, QPoint(10, 10))
        self.assertEqual(Curtain.portrait(page).toImage().pixelColor(spot), QColor("#ff0000"))
        block.setFixedHeight(900)                                # список стал длинным: размытие вернулось
        app.processEvents()
        self.assertTrue(area.viewport().graphicsEffect().isEnabled())
        window.close()
