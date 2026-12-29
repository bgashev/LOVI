"""Разделы «Мои» и «Встроенные»: скрываются по кнопке, выбор запоминается, плашка «Создать» остаётся."""
import os
import tempfile
import unittest
from unittest import mock

home = tempfile.mkdtemp()
os.environ.update(HOME=home, XDG_DATA_HOME=home, APPDATA=home, LOVI_DATA=os.path.join(home, "data"), QT_QPA_PLATFORM="offscreen")

from PySide6.QtCore import QCoreApplication, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
app = QApplication.instance() or QApplication([])
from lovi.pet import body
from lovi.widget import folds, page, shelf


class Host(QWidget):
    def __init__(self):
        super().__init__()
        self.settings, self.hotkey, self.devices = {}, None, None

    def wake(self):
        pass


class Folds(unittest.TestCase):
    def test_hide_and_remember(self):
        host = Host()
        box = QWidget(host)
        box.host, box.back = host, lambda: None
        host.resize(1180, 780)
        one = page.WidgetPage(box)
        one.setGeometry(0, 0, 1180, 780)
        host.show()
        one.turn("pet")
        one.grab()
        app.processEvents()
        for grid, tab, many in ((one.gallery, "wid", len(page.KINDS)), (one.room.cast, "pet", body.READY)):
            full = len(grid.items() if tab == "wid" else grid.order())
            self.assertEqual((grid.cell(0).width(), grid.cell(0).height()), (268, 72))     # плашка «Создать» всегда одного размера
            tall = grid.height()
            spot = folds.button(grid.head("built"), True).center().toPoint()
            if tab == "pet":
                QTest.mouseClick(grid, Qt.LeftButton, pos=spot)
            else:
                grid.fold("built", False)
            left = len(grid.items() if tab == "wid" else grid.order())
            self.assertEqual(left, full - many, tab)              # остались «Создать» и свои
            self.assertLess(grid.height(), tall)
            self.assertIn("built", shelf.load()["hide"][tab])
            grid.fold("built", True)
            self.assertEqual(len(grid.items() if tab == "wid" else grid.order()), full)
            self.assertGreater(grid.cell(1).top(), grid.head("built").top())       # первая встроенная под своим заголовком
        one.desk.shutdown()

    def test_comic_is_the_default_but_a_choice_stays(self):
        self.assertEqual(shelf.pet(None)["look"], "comic")
        self.assertEqual(shelf.pet({**shelf.PET, "look": "pixel"})["look"], "comic")     # никогда не настраивали
        for chosen in ({**shelf.PET, "look": "flat"}, {**shelf.PET, "look": "pixel", "on": True}):
            self.assertEqual(shelf.pet(chosen)["look"], chosen["look"])

    def test_broken_file_hides_nothing(self):
        (shelf.store.data_dir() / shelf.FILE).write_text('{"hide": {"wid": "mine", "pet": ["x", "mine"]}}', encoding="utf-8")
        self.assertEqual(shelf.load()["hide"], {"wid": [], "pet": ["mine"]})
        (shelf.store.data_dir() / shelf.FILE).unlink()


if __name__ == "__main__":
    unittest.main()
