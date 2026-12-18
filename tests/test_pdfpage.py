"""LOVI PDF внутри программы: открыть, листы, пометки, подпись, водяной знак, сохранить."""
import os
import tempfile
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication, QWidget

app = QApplication.instance() or QApplication([])


def spin(seconds=.05):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(.01)


class Host:
    settings = {}


class Box(QWidget):
    def __init__(self):
        super().__init__()
        self.host = Host()
        self.said, self.sent = [], []

    def say(self, text):
        self.said.append(text)

    def back(self, *_):
        pass

    def send(self, *args):
        self.sent.append(args)


class Pdf(unittest.TestCase):
    def setUp(self):
        from lovi.office import docxio
        from lovi.office.pdfpage import PdfPage
        self.folder = tempfile.mkdtemp()
        self.src = os.path.join(self.folder, "a.pdf")
        doc = docxio.new_document()
        doc.setHtml("<h1>Договор</h1>" + "<p>Строка для поиска: Павлодар.</p>" * 70)
        docxio.save_pdf(self.src, doc)
        self.box = Box()
        self.box.resize(1280, 800)
        self.page = PdfPage(self.box)
        self.page.setGeometry(0, 0, 1280, 800)
        self.box.show()
        self.page.show()
        self.page.add([self.src])
        spin()

    def tearDown(self):
        self.box.close()

    def test_open_and_pages(self):
        self.assertGreaterEqual(self.page.doc.pageCount(), 2)
        self.assertEqual(len(self.page.canvas.rects), self.page.doc.pageCount())

    def test_sheets_turn_delete_undo(self):
        count = self.page.doc.pageCount()
        self.page.open_mode("sheets")
        self.page.tiles.picked = {0}
        self.page.delete()
        self.assertEqual(self.page.doc.pageCount(), count - 1)
        self.page.undo()
        self.assertEqual(self.page.doc.pageCount(), count)

    def test_marks_and_signature_then_save(self):
        self.page.open_mode("mark")
        self.page.tool = "highlight"
        self.page.stamp_rect(0, QRectF(50, 50, 120, 18))
        picture = QImage(60, 20, QImage.Format_ARGB32)
        picture.fill(QColor("#1D2B6B"))
        self.page.signature = picture
        self.page.open_mode("sign")
        self.page.tool = "signature"
        rect = self.page.canvas.rects[0]
        self.page.place_at(0, rect.center())
        self.assertTrue(self.page.edits.changed)
        self.assertTrue(self.page.save())
        self.assertFalse(self.page.edits.changed)
        backups = os.path.join(tempfile.gettempdir(), "lovi-pdf-backup")
        self.assertTrue(os.listdir(backups))

    def test_watermark_and_search(self):
        steps = len(self.page.edits.steps)
        from unittest import mock
        with mock.patch("lovi.office.pdfpage.QInputDialog.getText", return_value=("КОПИЯ", True)):
            self.page.watermark()
        self.assertGreater(len(self.page.edits.steps), steps)
        self.page.search.setText("Павлодар")
        self.page.find_next()
        self.assertGreaterEqual(self.page.found_at, 0)

    def test_text_for_ai(self):
        self.assertIn("Павлодар", self.page.text_of([0]))


if __name__ == "__main__":
    unittest.main()
