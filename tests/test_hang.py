"""Чёрный ящик: живое окно ничего не пишет, замершее оставляет место, где стоит."""
import os
import pathlib
import tempfile
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])
from lovi import upkeep


class Hang(unittest.TestCase):
    def test_only_frozen_window_writes(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            path = pathlib.Path(folder) / "hang.log"
            box = upkeep.Pulse(wait=1, path=path)
            box.timer.setInterval(200)
            end = time.time() + 1.6
            while time.time() < end:
                app.processEvents()
                time.sleep(.01)
            self.assertEqual(path.read_text(encoding="utf-8"), "")
            time.sleep(1.4)                                    # окно «замерло»
            self.assertIn("test_only_frozen_window_writes", path.read_text(encoding="utf-8"))
            box.stop()


if __name__ == "__main__":
    unittest.main()
