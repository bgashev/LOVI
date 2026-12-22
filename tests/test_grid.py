"""Движок таблиц: формулы и файлы XLSX/CSV/PDF."""
import os
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])

from lovi.office import gridcore, gridio  # noqa: E402


class Formulas(unittest.TestCase):
    def setUp(self):
        self.book = gridcore.Book()
        self.sheet = self.book.sheets[0]

    def put(self, **cells):
        for ref, value in cells.items():
            r, c = gridcore.parse_ref(ref)
            self.book.set(self.sheet, r, c, value)

    def val(self, ref):
        return self.book.value(self.sheet, *gridcore.parse_ref(ref))

    def test_math_and_functions(self):
        self.put(A1="10", A2="20", A3="30", B1="=A1*2+1", B2="=СУММ(A1:A3)", B3="=SUM(A1:A3;5)",
                 B4="=СРЗНАЧ(A1:A3)", B5='=ЕСЛИ(A1>5;"да";"нет")', B6="=ОКРУГЛ(2,345;2)", B7='="x"&A1',
                 B8='=СЧЁТЕСЛИ(A1:A3;">15")', B9="=ВПР(20;A1:B3;2;0)", B10="=МАКС(A1:A3)-МИН(A1:A3)")
        self.assertEqual([self.val(f"B{i}") for i in range(1, 11)],
                         [21.0, 60.0, 65.0, 20.0, "да", 2.35, "x10", 2, 60.0, 20.0])

    def test_errors_and_cycles(self):
        self.put(A1="=A1", A2="=1/0", A3="=НЕТТАКОЙ(1)", A4="=A2+1", A5="=ЕСЛИОШИБКА(1/0;0)")
        self.assertEqual([self.val(f"A{i}") for i in range(1, 6)],
                         [gridcore.ERR_CYCLE, gridcore.ERR_DIV, gridcore.ERR_NAME, gridcore.ERR_DIV, 0.0])

    def test_other_sheet(self):
        other = gridcore.Sheet("Цены")
        self.book.sheets.append(other)
        self.book.set(other, 0, 0, "7")
        self.put(A1="='Цены'!A1*3")
        self.assertEqual(self.val("A1"), 21.0)

    def test_shown(self):
        self.assertEqual(gridcore.shown(1234.5, "money"), "1\u00a0234,50 ₸")
        self.assertEqual(gridcore.shown(.25, "pct"), "25 %")


class Files(unittest.TestCase):
    def test_files_roundtrip(self):
        folder = tempfile.mkdtemp()
        book = gridcore.Book()
        sheet = book.sheets[0]
        for spot, raw in {(0, 0): "Цена", (1, 0): "100", (2, 0): "=СУММ(A2:A2)*2"}.items():
            book.set(sheet, *spot, raw)
        sheet.styles[(0, 0)] = {"bold": True, "bg": "#FFE48A"}
        xlsx, csv_path, pdf = (os.path.join(folder, "t" + ext) for ext in (".xlsx", ".csv", ".pdf"))
        for path in (xlsx, csv_path, pdf):
            gridio.save(path, book)
        again = gridio.load(xlsx)
        self.assertEqual(again.sheets[0].raw(2, 0), "=SUM(A2:A2)*2")
        self.assertEqual(again.value(again.sheets[0], 2, 0), 200.0)
        self.assertTrue(again.sheets[0].style(0, 0).get("bold"))
        self.assertEqual(gridio.load(csv_path).sheets[0].raw(2, 0), "200")
        with open(pdf, "rb") as handle:
            self.assertTrue(handle.read(5).startswith(b"%PDF"))

    def test_phones_and_codes_survive(self):
        folder = tempfile.mkdtemp()
        source, target = os.path.join(folder, "a.csv"), os.path.join(folder, "a.xlsx")
        with open(source, "w", encoding="utf-8") as handle:
            handle.write("Код;Телефон;Сумма\n007;+77011234567;1,5\n")
        gridio.save(target, gridio.load(source))
        from openpyxl import load_workbook
        self.assertEqual([c.value for c in load_workbook(target).active[2]], ["007", "+77011234567", 1.5])

    def test_decimal_commas_for_excel(self):
        self.assertEqual(gridio.english("=ОКРУГЛ(2,345;2)"), "=ROUND(2.345,2)")
        self.assertEqual(gridio.english("=B2*0,12"), "=B2*0.12")
        self.assertEqual(gridio.english("=SUM(1,2)"), "=SUM(1,2)")

    def test_chat_converts_tables(self):
        from lovi.llm import actions
        folder = tempfile.mkdtemp()
        csv_path = os.path.join(folder, "t.csv")
        with open(csv_path, "w", encoding="utf-8") as handle:
            handle.write("Город;Сумма\nПавлодар;10\n")
        made = actions.doc_convert([csv_path], {"format": "xlsx"}, lambda *a: None, lambda: False,
                                   {"folder": folder, "notes": []})
        self.assertTrue(made[0].endswith(".xlsx"))
        self.assertEqual(gridio.load(made[0]).sheets[0].raw(1, 0), "Павлодар")


if __name__ == "__main__":
    unittest.main()
