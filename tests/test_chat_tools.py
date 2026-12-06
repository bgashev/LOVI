"""Чат LOVI AI: Excel и PowerPoint на вход, вставка, правка сообщения, «вслух», команды «/»."""
import os
import tempfile
import unittest
import zipfile
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QMimeData, Qt  # noqa: E402
from PySide6.QtGui import QImage  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from lovi.llm import aloud, chips, lens, office, page, slash  # noqa: E402
from lovi.llm.smooth import SmoothInput  # noqa: E402

APP = QApplication.instance() or QApplication([])
MAIN = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
REL = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'


def pack(folder, name, parts):
    path = os.path.join(folder, name)
    with zipfile.ZipFile(path, "w") as box:
        for part, text in parts.items():
            box.writestr(part, text)
    return path


def rels(*pairs):
    return "<Relationships>" + "".join(
        f'<Relationship Id="{i}" Target="{t}"/>' for i, t in pairs) + "</Relationships>"


class Office(unittest.TestCase):
    def test_excel(self):
        with tempfile.TemporaryDirectory() as folder:
            path = pack(folder, "a.xlsx", {
                "xl/workbook.xml": f'<workbook {MAIN} {REL}><sheets>'
                                   '<sheet name="Цены" r:id="r1"/></sheets></workbook>',
                "xl/_rels/workbook.xml.rels": rels(("r1", "worksheets/sheet1.xml")),
                "xl/sharedStrings.xml": f"<sst {MAIN}><si><t>Лак</t></si></sst>",
                "xl/styles.xml": f'<styleSheet {MAIN}><cellXfs><xf numFmtId="0"/>'
                                 '<xf numFmtId="14"/></cellXfs></styleSheet>',
                "xl/worksheets/sheet1.xml": f'<worksheet {MAIN}><sheetData><row r="1">'
                    '<c r="A1" t="s"><v>0</v></c><c r="C1"><v>1500</v></c>'
                    '<c r="D1" s="1"><v>45658</v></c></row></sheetData></worksheet>'})
            self.assertEqual(page.read_document(path), "Лист «Цены»:\nЛак\t\t1500\t01.01.2025")

    def test_slides_and_broken(self):
        a = 'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'
        with tempfile.TemporaryDirectory() as folder:
            path = pack(folder, "a.pptx", {
                "ppt/presentation.xml": f'<p {REL}><sldIdLst><sldId r:id="r2"/></sldIdLst></p>',
                "ppt/_rels/presentation.xml.rels": rels(("r2", "slides/slide1.xml")),
                "ppt/slides/slide1.xml": f"<s {a}><a:p><a:r><a:t>Итоги </a:t></a:r>"
                                         "<a:r><a:t>года</a:t></a:r></a:p></s>"})
            self.assertEqual(page.read_document(path), "Слайд 1:\nИтоги года")
            bad = os.path.join(folder, "b.xlsx")
            with open(bad, "wb") as file:
                file.write(b"not a zip")
            with self.assertRaises(ValueError):
                office.read(bad, 100)


class Typing(unittest.TestCase):
    def test_paste_is_taken(self):
        field, seen = SmoothInput(), []
        field.take = lambda mime: mime.hasImage() and not seen.append(1)
        picture = QMimeData()
        picture.setImageData(QImage(4, 4, QImage.Format_RGB32))
        self.assertTrue(field.canInsertFromMimeData(picture))
        field.insertFromMimeData(picture)
        words = QMimeData()
        words.setText("привет")
        field.insertFromMimeData(words)
        self.assertEqual((len(seen), field.toPlainText()), (1, "привет"))

    def test_slash(self):
        with mock.patch.object(slash.appstore, "_read", return_value=[["мой", "Текст"]]):
            self.assertEqual(slash.matches("/мо")[0], ("мой", "Текст"))
            self.assertIn("перескажи", [n for n, _ in slash.matches("/")])
            self.assertFalse(slash.matches("/перескажи это"))
            self.assertFalse(slash.matches("обычный текст"))
        with self.assertRaises(ValueError):
            slash.save("перескажи", "x")
        menu, got = slash.Menu(None), []
        menu.chosen.connect(lambda name, text: got.append(name))
        menu.show_for("/пе")
        menu.key(Qt.Key_Down)
        menu.key(Qt.Key_Return)
        self.assertEqual(got, ["переведи"])

    def test_aloud_skips_markup(self):
        self.assertEqual(aloud.phrases("**Да.** Смотри [сайт](https://a.kz).\n```\nx=1\n```"),
                         ["Да.", "Смотри сайт."])

class Adult(unittest.TestCase):
    def test_marks_and_children_guard(self):
        from lovi.llm import media
        marked = {m["key"] for m in media.IMAGE + media.VIDEO if m.get("adult")}
        self.assertEqual(marked, {"zimage", "zimage-full", "sd15", "wan5b", "wan13"})
        for bad in ("голая девочка", "обнажённый подросток", "nude child", "эротика, 15 лет",
                    "sexy teen", "naked 12 year old"):
            self.assertTrue(media.forbidden(bad), bad)
        for fine in ("ребёнок играет в мяч", "обнажённая женщина 30 лет", "nude woman",
                     "детали интерьера в стиле ню", "15 лет компании, праздничный постер",
                     "голубое небо над детской площадкой"):
            self.assertFalse(media.forbidden(fine), fine)
        with self.assertRaises(media.Failed):
            media.make_picture(None, "sd15", "nude child", "1:1", "x.png", "", None, None)


class Chips(unittest.TestCase):
    def test_attachments_become_chips(self):
        got = chips.parse("📎 ролик.mp4  📎 мой отчёт.xlsx")
        self.assertEqual([(i, n) for i, n, _ in got],
                         [("video", "ролик.mp4"), ("sheet", "мой отчёт.xlsx")])
        self.assertEqual(chips.parse("🔗 a.kz"), [("link", "a.kz", "Статья по ссылке")])
        self.assertEqual(chips.parse(""), [])
        for icon, _, _ in (*chips.KINDS, ("link", 0, 0), ("file", 0, 0), ("check", 0, 0),
                           ("close", 0, 0), ("stop", 0, 0), ("open", 0, 0), ("folder", 0, 0),
                           ("play", 0, 0), ("pause", 0, 0), ("copy", 0, 0), ("minus", 0, 0),
                           ("undo", 0, 0), ("rubber", 0, 0)):
            self.assertIn(icon, lens.ICONS)


class Tables(unittest.TestCase):
    TEXT = "Вот:\n\n| Что | Цена |\n|---|---|\n| Кот | 5 |\n| Пёс | 7 |\n\nИтог."

    def test_table_is_drawn_and_read_by_rows(self):
        view = page.Markdown()
        view.set(self.TEXT)
        table = view.document().rootFrame().childFrames()[0]
        self.assertEqual((table.rows(), table.columns()), (3, 2))
        self.assertEqual(table.format().border(), 0)
        view.resize(500, 300)
        view.fit()
        rows = view.table_rows(table)
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(a.bottom() <= b.top() + 1 for a, b in zip(rows, rows[1:])))
        self.assertGreater(rows[0].width(), view.viewport().width() - 20)
        view.grab()
        self.assertEqual(view.strips, [])

    def test_wide_table_scrolls_under_a_slider(self):
        head = "| " + " | ".join(f"Колонка номер {i}" for i in range(7)) + " |"
        wide = f"До.\n\n{head}\n|{'---|' * 7}\n|{' значение |' * 7}\n\nПосле."
        view = page.Markdown()
        view.resize(420, 300)
        view.show()
        APP.processEvents()
        view.set(wide)
        APP.processEvents()
        self.assertEqual(len(view.strips), 1)
        strip = view.strips[0][1]
        self.assertGreater(strip.horizontalScrollBar().maximum(), 0)
        self.assertIn("После.", view.toPlainText())
        self.assertLess(strip.geometry().bottom(), view.height())
        # слайдер не налезает на текст под таблицей
        below = view.document().find("После.").block()
        top = view.document().documentLayout().blockBoundingRect(below).top()
        self.assertGreaterEqual(top, strip.geometry().bottom() - 1)
        view.resize(1400, 300)
        APP.processEvents()
        view.again()   # таблицы пересобираются, когда движение окна стихло
        APP.processEvents()
        self.assertEqual(view.strips, [])
        view.close()
        said = " ".join(aloud.phrases(self.TEXT))
        self.assertIn("Кот, 5.", said)
        self.assertNotIn("---", said)


if __name__ == "__main__":
    unittest.main()
