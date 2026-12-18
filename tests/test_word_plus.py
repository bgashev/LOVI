"""LOVI Word, второй заход: страницы, поля и колонтитулы, автоформат, таблицы, мини-панель, файлы."""
import os
import tempfile
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent, QTextCursor
from PySide6.QtWidgets import QApplication, QWidget

app = QApplication.instance() or QApplication([])


def spin(seconds=.1):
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
        self.said = []

    def say(self, text):
        self.said.append(text)

    def back(self, *_):
        pass

    def send(self, *_):
        pass


def key(page, text, code=None):
    code = code or (Qt.Key_Space if text == " " else Qt.Key_unknown)
    page.sheet.keyPressEvent(QKeyEvent(QEvent.KeyPress, code, Qt.NoModifier, text))


class WordPlus(unittest.TestCase):
    def setUp(self):
        from lovi.office.word import WordPage
        self.box = Box()
        self.box.resize(1280, 800)
        self.page = WordPage(self.box)
        self.page.setGeometry(0, 0, 1280, 800)
        self.box.show()
        self.page.show()
        spin()

    def tearDown(self):
        self.box.close()

    def type(self, text):
        for ch in text:
            key(self.page, ch)
            if not (ch == " " and False):
                pass

    def test_real_pages(self):
        cursor = self.page.sheet.textCursor()
        cursor.insertText("строка текста\n" * 200)
        spin()
        self.assertGreaterEqual(self.page.paper.pages(), 3)
        self.assertEqual(self.page.paper.high, self.page.paper.pages() * self.page.page_h())

    def test_landscape_and_margins(self):
        tall = self.page.page_h()
        self.page.set_setup(portrait=False, margin="narrow")
        self.assertLess(self.page.page_h(), tall)
        self.assertEqual(self.page.doc.pageSize().height(), self.page.page_h())
        self.assertAlmostEqual(self.page.doc.documentMargin(), 48, delta=1)

    def test_autolist_and_heading(self):
        cursor = self.page.sheet.textCursor()
        cursor.insertText("-")
        self.page.sheet.setTextCursor(cursor)
        key(self.page, " ")
        self.assertIsNotNone(self.page.sheet.textCursor().currentList())
        cursor = self.page.sheet.textCursor()
        cursor.insertBlock()
        self.page.sheet.setTextCursor(cursor)
        key(self.page, "", Qt.Key_Return)      # Enter на пустом пункте — выход из списка
        self.assertIsNone(self.page.sheet.textCursor().currentList())
        cursor = self.page.sheet.textCursor()
        cursor.insertText("#")
        self.page.sheet.setTextCursor(cursor)
        key(self.page, " ")
        self.assertEqual(self.page.sheet.textCursor().blockFormat().headingLevel(), 1)
        self.assertGreaterEqual(self.page.sheet.textCursor().charFormat().fontPointSize(), 14)

    def test_dash_and_quotes(self):
        cursor = self.page.sheet.textCursor()
        cursor.insertText("a -")
        self.page.sheet.setTextCursor(cursor)
        key(self.page, "-")
        key(self.page, '"')
        self.assertIn("—«", self.page.doc.toPlainText())

    def test_table_contextual_tab_and_actions(self):
        from lovi.office import wordkit
        self.page.table(2, 2)
        self.page.sync()
        self.assertIn("table", [k for k, _ in self.page.tab_list])
        wordkit.table_action(self.page, "row-down")
        wordkit.table_action(self.page, "col-right")
        table = self.page.sheet.textCursor().currentTable()
        self.assertEqual((table.rows(), table.columns()), (3, 3))
        before = table.cellAt(self.page.sheet.textCursor()).column()
        key(self.page, "", Qt.Key_Tab)
        self.assertEqual(table.cellAt(self.page.sheet.textCursor()).column(), before + 1)

    def test_setup_survives_docx_and_pdf(self):
        from lovi.office import wordkit
        folder = tempfile.mkdtemp()
        self.page.sheet.textCursor().insertText("Привет\n" * 120)
        self.page.set_setup(header="Шапка", footer="Подвал", numbers=True, margin="wide")
        path = os.path.join(folder, "a.docx")
        self.assertTrue(self.page.write(path))
        setup = wordkit.read_setup(path)
        self.assertEqual(setup["header"], "Шапка")
        self.assertEqual(setup["margin"], "wide")
        self.assertTrue(setup["numbers"])
        pdf = os.path.join(folder, "a.pdf")
        self.assertTrue(self.page.write(pdf))
        with open(pdf, "rb") as handle:
            data = handle.read()
        self.assertGreaterEqual(data.count(b"/Type /Page\n") + data.count(b"/Type /Page "), 2)

    def test_minibar_on_selection(self):
        cursor = self.page.sheet.textCursor()
        cursor.insertText("Выделенные слова")
        cursor.movePosition(QTextCursor.Start)
        cursor.movePosition(QTextCursor.End, QTextCursor.KeepAnchor)
        self.page.sheet.setTextCursor(cursor)
        self.page.after_mouse()
        self.assertTrue(self.page.mini.isVisible())
        cursor.clearSelection()
        self.page.sheet.setTextCursor(cursor)
        self.page.sync()
        self.assertFalse(self.page.mini.isVisible())

    def test_outline_lists_headings(self):
        self.page.apply_style("h1")
        self.page.sheet.textCursor().insertText("Глава первая")
        self.page.toggle_nav()
        self.assertTrue(self.page.outline.isVisible())
        self.assertEqual([t for _, t, _ in self.page.outline.items], ["Глава первая"])

    def test_ai_needs_model_or_text(self):
        from lovi.office import ai
        with self.assertRaises(Exception):
            ai.job({}, "better", "   ")
        self.assertEqual(ai.clean("<think>x</think>«Готовый текст»"), "Готовый текст")


if __name__ == "__main__":
    unittest.main()
