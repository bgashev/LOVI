"""Снег при сворачивании стряхивается только с поля, которое видно."""
import unittest
import unittest.mock

from PySide6.QtWidgets import QApplication, QLineEdit, QPushButton, QWidget

from lovi import snow

app = QApplication.instance() or QApplication([])


class Minimize(unittest.TestCase):
    def setUp(self):
        self.window = QWidget()
        self.window.resize(900, 600)
        self.page = QWidget(self.window)
        self.page.setGeometry(0, 0, 900, 600)
        self.dock = QWidget(self.page)
        self.dock.setGeometry(150, 450, 600, 90)
        inner = QLineEdit(self.dock)
        inner.setGeometry(10, 10, 580, 70)
        self.drift = snow.Drift(self.page, self.dock)
        self.addCleanup(snow._live.discard, self.drift)
        self.window.show()
        self.drift.show()
        self.drift.heights = [10.0] * snow.COLS
        self.addCleanup(self.window.close)

    def leave(self):
        with unittest.mock.patch.object(snow, "active", lambda: True), unittest.mock.patch.object(snow.Drift, "slide_off") as shed:
            snow.leave(self.window, lambda: None)
        self.window._snow_leaving = False
        return shed.called

    def test_field_in_sight_sheds_snow(self):
        self.assertTrue(self.leave())

    def test_field_under_settings_keeps_snow(self):
        sheet = QWidget(self.window)
        sheet.setGeometry(0, 0, 900, 600)
        QPushButton("Настройки", sheet).setGeometry(20, 20, 120, 40)
        sheet.show()
        sheet.raise_()
        self.assertFalse(self.leave())


if __name__ == "__main__":
    unittest.main()
