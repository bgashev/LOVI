"""LOVI Word: лента, правки на листе и файлы (DOCX, TXT, Markdown, PDF) без экрана."""
import os
import tempfile
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QColor, QFont, QImage, QTextCursor, QTextListFormat
from PySide6.QtWidgets import QApplication, QWidget

app = QApplication.instance() or QApplication([])


def spin(seconds=.15):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(.01)


class Host:
    settings = {}

    def notice(self, *_):
        pass


class Box(QWidget):
    def __init__(self):
        super().__init__()
        self.host = Host()
        self.said, self.sent = [], []

    def say(self, text):
        self.said.append(text)

    def back(self, *_):
        pass

    def send(self, paths, where):
        self.sent.append((paths, where))


class WordTest(unittest.TestCase):
    def setUp(self):
        from lovi.office.word import WordPage
        self.tmp = tempfile.mkdtemp()
        self.box = Box()
        self.box.resize(1180, 780)
        self.page = WordPage(self.box)
        self.page.setGeometry(0, 0, 1180, 780)
        self.box.show()
        self.page.show()
        spin()

    def tearDown(self):
        self.box.close()

    def type(self, text):
        self.page.sheet.textCursor().insertText(text)

    def select_all(self):
        cursor = self.page.sheet.textCursor()
        cursor.select(QTextCursor.Document)
        self.page.sheet.setTextCursor(cursor)

    def test_ribbon_tabs_build(self):
        for key in ("file", "home", "ins", "layout", "view", "ai", "table"):
            self.page.pick_tab(key)
            spin(.05)
            self.assertTrue(self.page.ribbon.buttons, key)
        self.page.pick_tab("home")
        self.assertIn("bold", self.page.ribbon.buttons)
        self.assertNotIn("emoji", self.page.ribbon.buttons)

    def test_ribbon_fits_at_least_width(self):
        """На самом узком окне лента каждой вкладки помещается: ничто не наезжает друг на друга."""
        wide = self.page.least[0]
        self.box.resize(wide, 720)
        self.page.setGeometry(0, 0, wide, 720)
        for key in ("file", "home", "ins", "layout", "view", "ai", "table"):
            self.page.pick_tab(key)
            spin(.05)
            self.assertLessEqual(self.page.ribbon.sizeHint().width(), self.page.ribbon.width(), key)

    def test_bold_toggle_and_mark(self):
        self.page.pick_tab("home")
        self.type("Привет мир")
        self.select_all()
        self.page.act("bold", None)
        self.assertGreaterEqual(self.page.sheet.textCursor().charFormat().fontWeight(), QFont.Bold)
        self.page.mark()
        self.assertTrue(self.page.ribbon.buttons["bold"].on)
        self.page.act("bold", None)
        self.assertLess(self.page.sheet.textCursor().charFormat().fontWeight(), QFont.Bold)

    def test_lists_styles_alignment(self):
        self.type("Пункт")
        self.page.act("bullets", None)
        self.assertEqual(self.page.sheet.textCursor().currentList().format().style(), QTextListFormat.ListDisc)
        self.page.act("numbers", None)
        self.assertEqual(self.page.sheet.textCursor().currentList().format().style(), QTextListFormat.ListDecimal)
        self.page.act("numbers", None)
        self.assertIsNone(self.page.sheet.textCursor().currentList())
        self.page.apply_style("h2")
        self.assertEqual(self.page.sheet.textCursor().blockFormat().headingLevel(), 2)
        self.page.act("center", None)
        from PySide6.QtCore import Qt
        self.assertEqual(self.page.sheet.textCursor().blockFormat().alignment() & Qt.AlignHorizontal_Mask, Qt.AlignHCenter)

    def test_find_replace_all(self):
        self.type("кот и кот и кот")
        self.page.open_find(True)
        self.page.find.what.setText("кот")
        self.page.find.instead.setText("пёс")
        self.page.replace_all()
        self.assertEqual(self.page.doc.toPlainText(), "пёс и пёс и пёс")
        self.page.escape()
        self.assertFalse(self.page.find.isVisible())

    def test_template_and_tab_to_field(self):
        self.page.template("Счёт на оплату")
        self.assertIn("[номер]", self.page.doc.toPlainText())
        self.assertEqual(self.page.sheet.textCursor().selectedText(), "[номер]")
        self.assertTrue(self.page.next_field())
        self.assertEqual(self.page.sheet.textCursor().selectedText(), "[дата]")

    def test_docx_roundtrip(self):
        from lovi.office import docxio
        self.page.apply_style("h1")
        self.type("Заголовок")
        cursor = self.page.sheet.textCursor()
        cursor.insertBlock()
        self.page.apply_style("p")
        self.type("Жирный ")
        self.page.sheet.setTextCursor(self.page.sheet.textCursor())
        cursor = self.page.sheet.textCursor()
        cursor.movePosition(QTextCursor.PreviousWord, QTextCursor.KeepAnchor)
        self.page.sheet.setTextCursor(cursor)
        self.page.act("bold", None)
        end = self.page.sheet.textCursor()
        end.movePosition(QTextCursor.End)
        self.page.sheet.setTextCursor(end)
        self.page.table(2, 3)
        end = self.page.sheet.textCursor()
        end.movePosition(QTextCursor.End)          # из таблицы — в конец документа
        self.page.sheet.setTextCursor(end)
        self.page.put_image(self.make_image())
        self.page.page_break()
        self.type("Вторая страница")
        path = os.path.join(self.tmp, "a.docx")
        docxio.save(path, self.page.doc)
        from docx import Document
        out = Document(path)
        styles = [p.style.name for p in out.paragraphs]
        self.assertIn("Heading 1", styles)
        self.assertTrue(any(r.bold for p in out.paragraphs for r in p.runs if r.text.strip() == "Жирный"))
        self.assertEqual(len(out.tables), 1)
        self.assertEqual((len(out.tables[0].rows), len(out.tables[0].columns)), (2, 3))
        self.assertTrue(any(p.paragraph_format.page_break_before for p in out.paragraphs))
        self.assertTrue(out.inline_shapes)
        again = docxio.new_document()
        docxio.load(path, again)
        text = again.toPlainText()
        self.assertIn("Заголовок", text)
        self.assertIn("Вторая страница", text)
        self.assertEqual(again.begin().blockFormat().headingLevel(), 1)

    def test_open_and_save_text_and_markdown(self):
        md = os.path.join(self.tmp, "n.md")
        with open(md, "w", encoding="utf-8") as handle:
            handle.write("# Заголовок\n\n- раз\n- два\n")
        self.page.add([md])
        self.assertEqual(self.page.path, md)
        self.assertFalse(self.page.dirty)
        self.assertEqual(self.page.doc.begin().blockFormat().headingLevel(), 1)
        self.type("Ещё ")
        self.assertTrue(self.page.dirty)
        self.assertTrue(self.page.save())
        with open(md, encoding="utf-8") as handle:
            self.assertIn("Ещё", handle.read())
        txt = os.path.join(self.tmp, "t.txt")
        with open(txt, "wb") as handle:
            handle.write("Строка в cp1251".encode("cp1251"))
        self.page.add([txt])
        self.assertEqual(self.page.doc.toPlainText(), "Строка в cp1251")

    def test_pdf_export(self):
        from lovi.office import docxio
        self.type("Документ для PDF")
        path = os.path.join(self.tmp, "a.pdf")
        docxio.save(path, self.page.doc)
        with open(path, "rb") as handle:
            self.assertTrue(handle.read(5).startswith(b"%PDF"))

    def test_zoom_and_drop(self):
        self.page.set_zoom(1.5)
        self.assertAlmostEqual(self.page.desk.transform().m11(), 1.5)
        self.page.set_zoom(9)
        self.assertEqual(self.page.zoom, 2.0)
        self.type("на телефон")
        self.page.to_drop()
        self.assertEqual(self.box.sent[0][1], "phone")
        self.assertTrue(os.path.exists(self.box.sent[0][0][0]))

    def test_cover_and_case(self):
        self.type("текст")
        self.select_all()
        self.page.case()
        self.assertEqual(self.page.doc.toPlainText(), "ТЕКСТ")
        self.page.cover()
        self.assertTrue(self.page.doc.toPlainText().startswith("Название документа"))

    @staticmethod
    def make_image():
        image = QImage(120, 80, QImage.Format_RGB32)
        image.fill(QColor("#FF5C39"))
        return image


if __name__ == "__main__":
    unittest.main()
