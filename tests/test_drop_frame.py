"""Пока файл несут над окном, пунктирная рамка открытого инструмента оживает."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QWidget

from lovi.toolparts import DropZone
from lovi.ui import Window


class Frame(unittest.TestCase):
    def test_zone_warms_while_file_is_carried(self):
        app = QApplication.instance() or QApplication([])
        page = QWidget()
        zone = DropZone("photo", "Брось сюда фото", page)
        page.show()
        app.processEvents()
        window = type("W", (), {"tools": type("T", (), {"page": page})()})()
        Window.warm_zones(window, True)
        self.assertTrue(zone.hot)
        Window.warm_zones(window, False)
        self.assertFalse(zone.hot)
        page.close()
