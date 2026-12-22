"""Поле «Брось сюда»: одно место и один размер у всех инструментов."""
import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from unittest import mock

from PySide6.QtCore import QPoint, QRect
from PySide6.QtWidgets import QApplication, QWidget

from lovi import toolbox
from lovi.toolparts import DropZone, field_rect

APP = QApplication.instance() or QApplication([])


class Host:
    settings = {}


class Box(QWidget):
    def __init__(self):
        super().__init__()
        self.host = Host()

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return mock.MagicMock()


class Field(unittest.TestCase):
    def test_same_place_everywhere(self):
        box = Box()
        box.resize(1100, 760)
        box.show()
        for key in ("photo", "cutout", "upscale", "vector", "video", "audio", "voice", "analysis", "words", "viewpdf"):
            real = "analysis" if key == "words" else key
            page = (toolbox.PAGES.get(real) or toolbox.full_page(real))(box)
            page.setGeometry(0, 0, 1100, 760)
            page.show()
            page.refresh()
            if key == "words":
                page.kind.select("words")
            for _ in range(8):
                APP.processEvents()
            shown = [z for z in page.findChildren(DropZone) if z.isVisibleTo(page) and z.width() > 300]
            self.assertEqual(len(shown), 1, key)
            place = QRect(shown[0].mapTo(page, QPoint(0, 0)), shown[0].size())
            self.assertEqual(place, field_rect(1100, 760), key)
            top = page.childAt(place.center())
            self.assertIs(top, shown[0], key)       # поверх поля ничего не лежит
            page.hide()
            if hasattr(page, "shutdown"):
                page.shutdown()


if __name__ == "__main__":
    unittest.main()
