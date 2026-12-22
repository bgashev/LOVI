"""Пустые окна просмотра: рамка «Брось сюда» с полями, значок рисуется без других инструментов."""
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
CODE = """
import importlib, sys
from PySide6.QtWidgets import QApplication
app = QApplication([])
view = importlib.import_module("lovi.viewers." + sys.argv[1]).Viewer()
view.resize(900, 600)
view.show()
app.processEvents()
image = view.grab().toImage()
row = image.height() // 2
edge = {image.pixelColor(x, row + y).name() for x in range(2, 12) for y in range(30)}
frame = {image.pixelColor(x, row + y).name() for x in range(13, 20) for y in range(30)}
print("поля", len(edge), "рамка", len(frame) > 1, flush=True)
import os; os._exit(0)
"""


class Empty(unittest.TestCase):
    def test_frame_has_margins(self):
        for name in ("player", "photo", "pdf"):     # каждое окно в чистом процессе
            with self.subTest(name), tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as data:
                env = dict(os.environ, LOVI_DATA=data, QT_QPA_PLATFORM="offscreen",
                           PYTHONPATH=ROOT, PYTHONIOENCODING="utf-8")
                made = subprocess.run([sys.executable, "-c", CODE, name], capture_output=True,
                                      env=env, encoding="utf-8", timeout=90)
                self.assertNotIn("Error calling Python", made.stderr)
                self.assertIn("поля 1 рамка True", made.stdout, made.stderr[-800:])


if __name__ == "__main__":
    unittest.main()
