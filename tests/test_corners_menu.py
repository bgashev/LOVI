"""Во весь экран углы прямые; меню просмотрщика со значками и «Установить как»."""
import os
import tempfile
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QMenu, QWidget

from lovi import menusigns, store, wallpaper, widgets

app = QApplication.instance() or QApplication([])


class Corners(unittest.TestCase):
    def test_size_counts_too(self):
        window = QWidget()
        window.resize(300, 200)
        window.show()
        self.assertFalse(widgets.is_full(window))
        window.setGeometry(window.screen().availableGeometry())     # развернула система, окно о себе не знает
        self.assertFalse(window.isMaximized())
        self.assertTrue(widgets.is_full(window))
        self.assertEqual(widgets.corner(window), 0)
        window.close()

    def test_viewer_menu(self):
        from lovi import viewers
        from lovi.viewers import photo
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            path = os.path.join(folder, "a.png")
            image = QImage(80, 60, QImage.Format_RGB32)
            image.fill(0x3377AA)
            image.save(path)
            window = viewers.open_viewer(None, "photo", path)
            end = time.monotonic() + 5
            while window.canvas.image.width() != 80 and time.monotonic() < end:
                app.processEvents()
            put = []
            with mock.patch.object(wallpaper, "places", lambda: [("desk", "Обои рабочего стола")]), \
                    mock.patch.object(wallpaper, "put", lambda image, where: put.append((image.width(), where))):
                seen = {}

                class Menu(QMenu):
                    def exec(self, *_):
                        for action in self.actions():
                            if not action.isSeparator():
                                seen[action.text()] = menusigns.name_of(action.text()) and not action.icon().isNull()
                        return next(a for a in self.actions() if a.menu()).menu().actions()[0]
                with mock.patch.object(photo, "QMenu", Menu):
                    window.more_menu()
                end = time.monotonic() + 5
                while not put and time.monotonic() < end:
                    app.processEvents()
            self.assertEqual(put, [(80, "desk")])
            self.assertTrue(all(seen.values()))
            self.assertIn("Установить как", seen)
            window.grab()
            window.close()

    def test_every_viewer_row_has_a_sign(self):
        """Новая строка в меню просмотрщиков без значка — забытая строка."""
        import re
        from pathlib import Path
        from lovi.viewers import base
        folder = Path(base.__file__).parent
        for name in ("photo", "player", "torrent", "pdf", "cdr", "archive", "base"):
            text = (folder / f"{name}.py").read_text(encoding="utf-8")
            rows = re.findall(r'menu\.addAction\("([^"]+)"\)|tool_entry\("([^"]+)"|\badd\("([^"]+)", (?:self|lambda)', text)
            for row in rows:
                title = next(filter(None, row))
                self.assertTrue(menusigns.name_of(title), (name, title))

    def test_wallpaper_keeps_its_own_copy(self):
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(store, "data_dir", lambda: Path(folder)):
            image = QImage(20, 20, QImage.Format_RGB32)
            image.fill(0)
            one = wallpaper.keep(image, "desk")
            with mock.patch.object(wallpaper.time, "time", lambda: 5):
                two = wallpaper.keep(image, "desk")
            self.assertTrue(os.path.exists(two))
            self.assertFalse(os.path.exists(one))


if __name__ == "__main__":
    unittest.main()
