"""LOVI CDR: чёткий вид через CorelDRAW (сам CorelDRAW подменён)."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QImage, QPainter, QPdfWriter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from lovi.viewers import cdr, corel  # noqa: E402


class Export(unittest.TestCase):
    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.folder = os.path.join(box.name, "cache")
        self.source = os.path.join(box.name, "Лист 11.cdr")
        Path(self.source).write_bytes(b"PK demo")

    def fake(self, code, output=b"%PDF"):
        self.calls = []

        def run(command, env, **_):
            self.calls.append(env)
            self.assertNotEqual(env["LOVI_CDR"], self.source)  # открываем только копию
            self.assertEqual(Path(env["LOVI_CDR"]).read_bytes(), b"PK demo")
            if output:
                Path(env["LOVI_PDF"]).write_bytes(output)
            return subprocess.CompletedProcess(command, code)

        return run

    def test_makes_pdf_once_and_cleans_the_copy(self):
        run = self.fake(0)
        first = corel.export(self.source, self.folder, run=run)
        self.assertEqual(corel.export(self.source, self.folder, run=run), first)
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(os.listdir(self.folder), [os.path.basename(first)])
        self.assertEqual(self.calls[0]["LOVI_FORCE"], "")

    def test_busy_and_failure(self):
        with self.assertRaises(corel.Busy):
            corel.export(self.source, self.folder, run=self.fake(corel.BUSY, None))
        with self.assertRaises(OSError):
            corel.export(self.source, self.folder, run=self.fake(1))
        with self.assertRaises(OSError):
            corel.export(self.source, self.folder, run=self.fake(0, None))
        self.assertEqual(os.listdir(self.folder), [])


    def test_retries_once_and_writes_a_log(self):
        log = os.path.join(self.folder, "..", "export.log")
        seen = []

        def run(command, env, **_):
            seen.append(1)
            if len(seen) == 1:
                return subprocess.CompletedProcess(command, 1, b"", "COM класс не готов".encode())
            Path(env["LOVI_PDF"]).write_bytes(b"%PDF")
            return subprocess.CompletedProcess(command, 0, b"", b"")

        pdf = corel.export(self.source, self.folder, run=run, log=log)
        self.assertTrue(os.path.isfile(pdf))
        self.assertEqual(len(seen), 2)
        text = Path(log).read_text(encoding="utf-8")
        self.assertIn("COM класс не готов", text)
        self.assertIn("готово", text)


class Sharp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_pages_from_pdf_replace_the_thumbnail(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        pdf = os.path.join(box.name, "a.pdf")
        writer = QPdfWriter(pdf)
        painter = QPainter(writer)
        painter.drawText(200, 200, "1")
        writer.newPage()
        painter.drawText(200, 200, "2")
        painter.end()
        window = cdr.Viewer(None)
        self.addCleanup(window.close)
        window.path = "a.cdr"
        window.images = [QImage(256, 147, QImage.Format_RGB32)]
        window.show_sharp("a.cdr", "", "busy")
        self.assertFalse(window.sharpen.isHidden())
        self.assertEqual(window.chip.title, "Corel открыт")
        window.show_sharp("a.cdr", pdf, "")
        self.assertTrue(window.state == "" and len(window.images) == 2)
        self.assertEqual(max(window.images[0].width(), window.images[0].height()), cdr.SIDE)
        window.turn_page(1)
        self.assertFalse(window.images[1].isNull())
        self.assertEqual(window.chip.title, "Вектор")
        self.assertIn("мм", window.info.text())
        self.assertEqual(len(window.rail.pages), 2)
        window.pick_page(0)
        self.assertEqual((window.page, window.rail.current), (0, 0))


if __name__ == "__main__":
    unittest.main()
