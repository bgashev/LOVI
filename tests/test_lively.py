"""Плитки инструментов: подсвечивает мышь или Tab, а не фокус, который раздаёт система."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QFocusEvent
from PySide6.QtWidgets import QApplication, QWidget

app = QApplication.instance() or QApplication([])
from lovi.home import Lively


class Glow(unittest.TestCase):
    def test_window_from_tray_lights_nothing(self):
        box = QWidget()
        one = Lively("qr", "QR", box)
        for reason, lit in ((Qt.ActiveWindowFocusReason, 0.0), (Qt.OtherFocusReason, 0.0), (Qt.TabFocusReason, 1.0)):
            one.focusOutEvent(QFocusEvent(QEvent.FocusOut, reason))
            one.ease.stop()
            one.glow = 0.0
            one.focusInEvent(QFocusEvent(QEvent.FocusIn, reason))
            self.assertEqual((one.keyed, one.ease.endValue()), (bool(lit), lit), reason)
        one.glow = 1.0
        box.show()
        box.hide()
        self.assertEqual((one.glow, one.keyed), (0.0, False))


if __name__ == "__main__":
    unittest.main()
