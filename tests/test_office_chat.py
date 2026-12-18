"""Чат и документы: перевод DOCX движком LOVI Word, правка словами, пароль на PDF, быстрые слова."""
import os
import tempfile
import threading
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])


def ctx(folder):
    return {"folder": folder, "settings": {}, "notes": []}


def say(*_):
    pass


class OfficeChat(unittest.TestCase):
    def setUp(self):
        from docx import Document
        self.tmp = tempfile.mkdtemp()
        self.docx = os.path.join(self.tmp, "Договор.docx")
        doc = Document()
        doc.add_heading("Договор", 1)
        para = doc.add_paragraph("Стоимость составляет ")
        para.add_run("сто тысеч").bold = True
        para.add_run(" тенге.")
        table = doc.add_table(rows=1, cols=2)
        table.cell(0, 0).text = "Заказчик: Иван Иваныч"
        doc.save(self.docx)

    def test_docx_to_pdf_in_worker_thread(self):
        from lovi.llm import actions
        made = []
        worker = threading.Thread(target=lambda: made.extend(
            actions.doc_convert([self.docx], {"format": "pdf"}, say, lambda: False, ctx(self.tmp))))
        worker.start()
        worker.join(60)
        self.assertEqual(len(made), 1)
        with open(made[0], "rb") as handle:
            self.assertTrue(handle.read(5).startswith(b"%PDF"))

    def test_docx_to_markdown_and_txt(self):
        from lovi.llm import actions
        for target in ("md", "txt"):
            made = actions.doc_convert([self.docx], {"format": target}, say, lambda: False, ctx(self.tmp))
            with open(made[0], encoding="utf-8") as handle:
                self.assertIn("Договор", handle.read())

    def test_edit_document_keeps_bold(self):
        from docx import Document
        from lovi.llm import officeskills
        state = ctx(self.tmp)
        made = officeskills.edit_document([self.docx], {"changes": "тысеч => тысяч\nИваныч -> Иванович\nнет такого => x"},
                                          say, lambda: False, state)
        out = Document(made[0])
        runs = [r for p in out.paragraphs for r in p.runs]
        self.assertTrue(any(r.bold and r.text == "сто тысяч" for r in runs))
        self.assertEqual(out.tables[0].cell(0, 0).text, "Заказчик: Иван Иванович")
        self.assertIn("исправлений 2 из 3", state["notes"][0])
        self.assertTrue(os.path.exists(self.docx))   # оригинал на месте

    def test_parse_changes(self):
        from lovi.llm import officeskills
        self.assertEqual(officeskills.parse_changes("«а» => «б»\nмусор\nв → г"), [("а", "б"), ("в", "г")])

    def test_pdf_password_set_and_remove(self):
        import pikepdf
        from lovi.llm import officeskills
        source = os.path.join(self.tmp, "a.pdf")
        with pikepdf.new() as pdf:
            pdf.add_blank_page()
            pdf.save(source)
        locked = officeskills.pdf_password([source], {"action": "set", "password": "1234"}, say, lambda: False,
                                           ctx(self.tmp))[0]
        with self.assertRaises(pikepdf.PasswordError):
            pikepdf.open(locked)
        free = officeskills.pdf_password([locked], {"action": "remove", "password": "1234"}, say, lambda: False,
                                         ctx(self.tmp))[0]
        pikepdf.open(free).close()

    def test_quick_words(self):
        from lovi.llm import skills
        rules = {key: (pattern, make) for key, pattern, make in skills.RULES}
        import re
        pattern, make = rules["pdf_password"]
        text = "поставь пароль 7788 на этот pdf"
        self.assertTrue(re.search(pattern, text))
        self.assertEqual(make(text), {"action": "set", "password": "7788"})
        self.assertEqual(make("сними пароль 7788")["action"], "remove")
        pattern, make = rules["pdf_ocr"]
        self.assertTrue(re.search(pattern, "распознай скан в ворд"))

    def test_memos_cover_new_tools(self):
        from lovi.llm import memos
        self.assertTrue(any("LOVI Word" in t for t in memos.pick("исправь ошибки в этом договоре")))
        self.assertTrue(any("pdf_password" in t for t in memos.pick("поставь пароль на pdf")))
        self.assertTrue(any("TouchPad" in t for t in memos.pick("включи тачпад")))


if __name__ == "__main__":
    unittest.main()
