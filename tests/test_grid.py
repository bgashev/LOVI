"""LOVI Grid: формулы, правки, сортировка, файлы XLSX/CSV/PDF без экрана."""
import os
import tempfile
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QItemSelection, QItemSelectionModel
from PySide6.QtWidgets import QApplication, QWidget

app = QApplication.instance() or QApplication([])

from lovi.office import gridcore, gridio  # noqa: E402


def spin(seconds=.05):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(.01)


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

    def test_shown_and_series(self):
        self.assertEqual(gridcore.shown(1234.5, "money"), "1\u00a0234,50 ₸")
        self.assertEqual(gridcore.shown(.25, "pct"), "25 %")
        self.assertEqual(gridcore.series(["Пн"], 2), ["Вт", "Ср"])
        self.assertEqual(gridcore.series([2, 4], 2), [6, 8])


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


class Page(unittest.TestCase):
    def setUp(self):
        from lovi.office.grid import GridPage
        self.box = Box()
        self.box.resize(1280, 800)
        self.page = GridPage(self.box)
        self.page.setGeometry(0, 0, 1280, 800)
        self.box.show()
        self.page.show()
        spin()

    def tearDown(self):
        self.box.close()

    def select(self, top, left, bottom, right):
        model = self.page.model
        self.page.view.setCurrentIndex(model.index(top, left))
        self.page.view.selectionModel().select(QItemSelection(model.index(top, left), model.index(bottom, right)),
                                               QItemSelectionModel.ClearAndSelect)

    def test_edit_undo_redo(self):
        self.page.write_cells({(0, 0): "5", (1, 0): "=A1*2"})
        self.assertEqual(self.page.book.value(self.page.sheet, 1, 0), 10.0)
        self.page.undo()
        self.assertEqual(self.page.sheet.raw(1, 0), "")
        self.page.redo()
        self.assertEqual(self.page.sheet.raw(1, 0), "=A1*2")

    def test_autosum_and_fill(self):
        self.page.write_cells({(0, 0): "1", (1, 0): "2", (2, 0): "3"})
        self.select(0, 0, 2, 0)
        self.page.quick("SUM")
        self.assertEqual(self.page.sheet.raw(3, 0), "=СУММ(A1:A3)")
        self.page.write_cells({(0, 1): "=A1*10"})
        self.select(0, 1, 2, 1)
        self.page.fill(True)
        self.assertEqual(self.page.sheet.raw(2, 1), "=A3*10")
        self.assertEqual(self.page.book.value(self.page.sheet, 2, 1), 30.0)

    def test_insert_row_moves_refs(self):
        self.page.write_cells({(0, 0): "4", (1, 0): "=A1+1"})
        self.select(0, 0, 0, 0)
        self.page.insert_rows(False)
        self.assertEqual(self.page.sheet.raw(2, 0), "=A2+1")
        self.assertEqual(self.page.book.value(self.page.sheet, 2, 0), 5.0)

    def test_sort_keeps_header(self):
        self.page.write_cells({(0, 0): "Имя", (0, 1): "Сумма", (1, 0): "Б", (1, 1): "5", (2, 0): "А", (2, 1): "9"})
        self.select(1, 1, 1, 1)
        self.page.view.setCurrentIndex(self.page.model.index(1, 1))
        self.page.sort(True)
        self.assertEqual([self.page.sheet.raw(r, 0) for r in range(3)], ["Имя", "А", "Б"])

    def test_files_roundtrip(self):
        folder = tempfile.mkdtemp()
        self.page.write_cells({(0, 0): "Цена", (1, 0): "100", (2, 0): "=СУММ(A2:A2)*2"})
        self.page.sheet.styles[(0, 0)] = {"bold": True, "bg": "#FFE48A"}
        xlsx = os.path.join(folder, "t.xlsx")
        self.assertTrue(self.page.write(xlsx))
        book = gridio.load(xlsx)
        self.assertEqual(book.sheets[0].raw(2, 0), "=SUM(A2:A2)*2")
        self.assertEqual(book.value(book.sheets[0], 2, 0), 200.0)
        self.assertTrue(book.sheets[0].style(0, 0).get("bold"))
        csv_path = os.path.join(folder, "t.csv")
        self.assertTrue(self.page.write(csv_path))
        self.assertEqual(gridio.load(csv_path).sheets[0].raw(2, 0), "200")
        self.assertTrue(self.page.write(os.path.join(folder, "t.pdf")))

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

    def test_ribbons_fit(self):
        self.box.resize(self.page.least[0], 720)
        self.page.setGeometry(0, 0, self.page.least[0], 720)
        for key, _ in (("file", 0), ("home", 0), ("ins", 0), ("fx", 0), ("data", 0), ("view", 0), ("ai", 0)):
            self.page.pick_tab(key)
            spin(.03)
            self.assertLessEqual(self.page.ribbon.sizeHint().width(), self.page.ribbon.width(), key)


if __name__ == "__main__":
    unittest.main()
