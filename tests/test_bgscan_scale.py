"""Разлёт фона на экране с масштабом: подложка того же размера, что фото (иначе виден увеличенный двойник предмета)."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication, QWidget

from lovi import bgscan


class Scaled(unittest.TestCase):
    def test_floor_matches_photo(self):
        app = QApplication.instance() or QApplication([])
        host = QWidget()
        scan = bgscan.Scan(host)
        scan.devicePixelRatioF = lambda: 1.5
        photo = QImage(400, 500, QImage.Format_ARGB32_Premultiplied)
        photo.fill(QColor("#808080"))
        host.resize(600, 700)
        host.show()
        scan.setGeometry(host.rect())
        if not scan.start(photo, QRectF(50, 50, 200, 250)):
            self.skipTest("движение выключено")
        floor = QImage(300, 375, QImage.Format_ARGB32_Premultiplied)      # в точках устройства, без пометки масштаба
        floor.fill(QColor("#ff0000"))
        self.assertTrue(scan.finish(scan.photo, floor))
        self.assertEqual(scan.floor.deviceIndependentSize(), scan.photo.deviceIndependentSize())
        scan.drop()
        host.close()
