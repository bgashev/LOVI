"""Умные функции из установщика докачиваются сами и переживают обрыв."""
import os
import pathlib
import tempfile
import time
import unittest
import unittest.mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication, QWidget

from lovi import firstwish

app = QApplication.instance() or QApplication([])


class Wishes(unittest.TestCase):
    def setUp(self):
        box = pathlib.Path(tempfile.mkdtemp())
        patch = unittest.mock.patch.object(firstwish.store, "data_dir", lambda: box)
        patch.start()
        self.addCleanup(patch.stop)
        self.host = QWidget()
        self.host.settings = {}

    def spin(self, until, seconds=5):
        end = time.time() + seconds
        while time.time() < end and not until():
            app.processEvents()
            time.sleep(.005)
        self.assertTrue(until())

    def test_file(self):
        self.assertEqual(firstwish.read(), [])
        for bad in ("", "[]", "{", '{"want": 5}', '{"want": ["чужое", {}, "voice"], "llm": 1}'):
            firstwish.place().write_text(bad, encoding="utf-8")
            self.assertLessEqual(set(firstwish.read()), {"voice"})
        firstwish.write(["voice", "llm"])
        self.assertEqual(firstwish.read(), ["voice", "llm"])
        firstwish.write([])
        self.assertFalse(firstwish.place().exists())

    def test_goes_on_after_break(self):
        got, fail = [], {"cutout"}

        def jobs(key, _):
            def fetch(progress, cancelled):
                progress(.5, "качаю")
                if key in fail:
                    raise OSError("нет сети")
                got.append(key)
            return [(lambda: False, fetch)]
        firstwish.write(["cutout", "voice", "llm"])
        with unittest.mock.patch.object(firstwish, "loaders", jobs), unittest.mock.patch.object(firstwish, "RETRY", 10), unittest.mock.patch.object(firstwish, "LATER", 1):
            wish = firstwish.Wish(self.host)
            self.spin(lambda: got == ["voice", "llm"])
            self.assertEqual(firstwish.read()[0], "cutout")             # сеть пропала: останется на потом
            fail.clear()
            self.spin(lambda: not wish.left)
            self.assertFalse(firstwish.place().exists())
            wish.shutdown()

    def test_every_loader_exists(self):
        for key in firstwish.NAMES:
            for ready, fetch in firstwish.loaders(key, {}):
                self.assertIn(ready(), (True, False))
                self.assertTrue(callable(fetch))


if __name__ == "__main__":
    unittest.main()
