"""Инструмент со своей темой закрыли: вкладки категорий снова в цветах программы, активная видна."""
import os
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("LOVI_DATA", tempfile.mkdtemp())

from PySide6.QtWidgets import QApplication, QWidget

APP = QApplication.instance() or QApplication([])

from lovi import ui  # noqa: E402
from lovi.widgets import THEMES  # noqa: E402


class Page(QWidget):
    """Вместо настоящих нот: движок для проверки цвета не нужен."""
    key, full = "notes", False

    def __getattr__(self, name):
        if name.startswith("_") or name == "retheme":
            raise AttributeError(name)
        return lambda *a, **k: None


class Tabs(unittest.TestCase):
    def test_active_tab_after_light_tool(self):
        window = ui.Window()
        self.addCleanup(window.close)
        window.settings["theme"], window.settings["notes_look"] = "dark", "light"
        window.apply_theme(False)
        window.section, window.state = ui.TOOLS, "home"
        box = window.tools
        box.enter("audio")
        box.page = Page(box)
        window.sync_page()
        self.assertTrue(window.look_dark())       # своя тема есть только у листа, вокруг него тема программы
        box.back(False)
        window.sync_page()
        self.assertTrue(window.look_dark())
        for crumb in box.crumbs:
            want = THEMES["dark"]["fg" if crumb.key == "audio" else "mu"]
            self.assertIn(want, crumb.styleSheet(), crumb.text())


if __name__ == "__main__":
    unittest.main()
