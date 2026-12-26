"""«Заметка»: чекбоксы, списки и даты, клавиши, сохранение, старые заметки."""
import datetime
import os
import tempfile
import unittest
from unittest import mock

home = tempfile.mkdtemp()
os.environ.update(HOME=home, XDG_DATA_HOME=home, APPDATA=home, QT_QPA_PLATFORM="offscreen", QTWEBENGINE_DISABLE_SANDBOX="1")
from PySide6.QtCore import QCoreApplication, QEvent, QMimeData, Qt
from PySide6.QtGui import QKeyEvent, QTextCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
from lovi import widgets
from lovi.widget import desk, pad, shelf

app = QApplication.instance() or QApplication([])
Mark = pad.Mark
DAY = datetime.timedelta(1)


class Host(QWidget):
    settings, hotkey, devices = {}, None, None

    def wake(self):
        pass


class Pads(unittest.TestCase):
    def setUp(self):
        widgets._still = True
        self.addCleanup(setattr, widgets, "_still", False)
        (shelf.store.data_dir() / shelf.FILE).unlink(missing_ok=True)
        self.desk = desk.Desk(Host())
        self.addCleanup(lambda: self.desk.shutdown())

    def note(self, words="", rows=None, size="M"):
        self.desk.add("note", size, {"text": words, **({"rows": rows} if rows else {})})
        self.tile = list(self.desk.tiles.values())[-1]
        self.pad = self.tile.pad()
        self.pad.hasFocus = lambda: True               # без настоящего экрана окно активным не бывает
        app.processEvents()
        return self.pad

    def go(self, row, end=True):
        block = self.pad.document().findBlockByNumber(row)
        one = QTextCursor(block)
        if end:
            one.movePosition(QTextCursor.EndOfBlock)
        self.pad.setTextCursor(one)

    def key(self, key, mods=Qt.NoModifier):
        QTest.keyClick(self.pad, key, mods)

    def type(self, words):
        for sign in words:
            app.sendEvent(self.pad, QKeyEvent(QEvent.KeyPress, 0, Qt.NoModifier, sign))

    def state(self):
        return [(b.text(), pad.read(b)) for b in self.pad.blocks()]

    def test_old_note_stays_plain(self):
        words = "🎄 С новым годом\n\n  отступ\tи табуляция\n[ ] не чекбокс"
        p = self.note(words)
        self.assertEqual((p.toPlainText(), p.rows()), (words, []))
        self.assertEqual(self.tile.one["data"], {"text": words})
        self.assertEqual({b.blockFormat().topMargin() for b in p.blocks()}, {0.0})
        self.go(0)
        self.type("!")
        self.assertEqual(self.tile.one["data"], {"text": words.replace("годом", "годом!")})

    def test_todo_keys(self):
        p = self.note("Мандарины")
        self.go(0)
        p.act("todo")
        self.key(Qt.Key_Return)
        self.type("Торт")
        self.assertEqual(self.state(), [("Мандарины", Mark("c")), ("Торт", Mark("c"))])
        self.key(Qt.Key_Return, Qt.ControlModifier)
        self.assertTrue(self.state()[1][1].done)
        self.key(Qt.Key_Return)
        self.assertEqual(self.state()[2], ("", Mark("c")))         # новая строка чистая, без отметки прежней
        self.key(Qt.Key_Backspace)
        self.assertEqual(self.state()[2], ("", Mark()))
        self.key(Qt.Key_Backspace)
        self.assertEqual([m.done for _, m in self.state()], [False, True])
        self.key(Qt.Key_Return)
        self.key(Qt.Key_Return)
        self.assertEqual(self.state()[2], ("", Mark()))            # Enter на пустом заканчивает список

    def test_day_moves_with_its_line(self):
        due = pad.today() + DAY
        p = self.note("Торт\nСалют", [["c", 0, due.isoformat(), 0, 0], ["c", 1, "", 0, 0]])
        self.go(0, end=False)
        self.key(Qt.Key_Return)
        self.assertEqual(self.state(), [("", Mark("c")), ("Торт", Mark("c", due=due)), ("Салют", Mark("c", True))])
        p.undo()
        self.assertEqual(self.state(), [("Торт", Mark("c", due=due)), ("Салют", Mark("c", True))])

    def test_fold(self):
        p = self.note("Подарки\nпосле")
        self.go(0)
        p.act("fold")
        self.type("Книга")
        p.act("todo")
        self.key(Qt.Key_Return)
        self.type("Свеча")
        self.assertEqual(self.state(), [("Подарки", Mark("f")), ("Книга", Mark("c", inner=True)), ("Свеча", Mark("c", inner=True)), ("после", Mark())])
        top = p.document().firstBlock()
        p.turn(top)
        self.assertEqual([b.isVisible() for b in p.blocks()], [True, False, False, True])
        self.assertEqual(p.textCursor().blockNumber(), 0)          # курсор не остался внутри свёрнутого
        self.assertEqual(p.toPlainText(), "Подарки\nКнига\nСвеча\nпосле")
        self.key(Qt.Key_Right)
        self.assertEqual(p.textCursor().blockNumber(), 3)
        self.key(Qt.Key_Backspace)                                 # приклеить к спрятанному нельзя: сначала раскрываем
        self.assertEqual((len(self.state()), top.next().isVisible()), (4, True))
        self.go(1)
        self.key(Qt.Key_Backtab)
        self.assertEqual([w for w, _ in self.state()], ["Подарки", "Свеча", "Книга", "после"])
        self.assertEqual(self.state()[2][1], Mark("c"))
        self.key(Qt.Key_Tab)
        self.assertTrue(self.state()[2][1].inner)
        self.go(0)
        p.act("fold")
        self.assertFalse(any(m.inner for _, m in self.state()))

    def test_enter_under_shut_fold_goes_after_it(self):
        p = self.note("Подарки\nКнига", [["f", 0, "", 0, 1], ["", 0, "", 1, 0]])
        self.assertFalse(p.document().lastBlock().isVisible())
        self.go(0)
        self.key(Qt.Key_Return)
        self.type("Торт")
        self.assertEqual(self.state()[1:], [("Книга", Mark(inner=True)), ("Торт", Mark())])

    def test_orphans_return_to_the_edge(self):
        p = self.note("Подарки\nКнига", [["f", 0, "", 0, 1], ["c", 0, "", 1, 0]])
        one = p.textCursor()
        one.setPosition(0)
        one.setPosition(8, QTextCursor.KeepAnchor)
        p.setTextCursor(one)
        self.key(Qt.Key_Delete)
        self.assertEqual(self.state(), [("Книга", Mark("c"))])
        self.assertTrue(p.document().firstBlock().isVisible())
        p.undo()
        self.assertEqual(self.state(), [("Подарки", Mark("f", shut=True)), ("Книга", Mark("c", inner=True))])

    def test_day(self):
        p = self.note("Торт")
        self.go(0)
        p.act("date")
        self.assertEqual(self.state()[0][1].kind, "c")             # день живёт у чекбокса
        p.days.press(("go", 1))
        self.assertEqual(self.state()[0][1].due, pad.today() + DAY)
        self.assertEqual(pad.day_words(pad.today() + DAY), "завтра")
        p.ask_day(p.document().firstBlock())
        self.assertIn(("off", 0), p.days.cells())
        QTest.keyClick(p.days, Qt.Key_Up)
        QTest.keyClick(p.days, Qt.Key_Return)
        late = pad.today() - 6 * DAY
        self.assertEqual(self.state()[0][1].due, late)
        self.assertIn("просрочено", p.accessibleDescription())
        self.assertEqual(self.tile.one["data"]["rows"], [["c", 0, late.isoformat(), 0, 0]])
        with mock.patch.object(pad, "today", lambda: late):        # настал другой день: подпись и место под неё меняются сами
            before = p.document().firstBlock().blockFormat().rightMargin()
            p.turn_day()
            self.assertEqual(pad.day_words(late), "сегодня")
            self.assertNotEqual(p.document().firstBlock().blockFormat().rightMargin(), before)
        p.ask_day(p.document().firstBlock())
        p.days.press(("off", 0))
        self.assertIsNone(self.state()[0][1].due)

    def test_months(self):
        p = self.note("Торт", [["c", 0, "2026-12-31", 0, 0]])
        p.ask_day(p.document().firstBlock())
        p.days.press(("turn", 1))
        self.assertEqual((p.days.month, len([k for k in p.days.cells() if k[0] == "day"])), (datetime.date(2027, 1, 1), 31))
        p.days.press(("day", 31))
        self.assertEqual(self.state()[0][1].due, datetime.date(2027, 1, 31))

    def test_kept_after_restart(self):
        p = self.note("Подарки\nКнига\nТорт")
        self.go(2)
        p.act("todo")
        p.tick(p.document().lastBlock())
        self.go(0)
        p.todo(p.document().firstBlock())
        kept = self.state()
        shelf.save(self.desk.state)
        self.desk.shutdown()
        self.desk = desk.Desk(Host())
        self.pad = list(self.desk.tiles.values())[0].pad()
        self.assertEqual(self.state(), kept)

    def test_broken_or_foreign_rows(self):
        for rows in ([["c", 1, "", 0, 0]], "мусор", [0, 0, 0, 0]):                  # число строк не сходится: текст правила прежняя версия
            self.assertEqual(pad.unpack(rows, 2), [Mark(), Mark()])
        self.assertEqual(pad.unpack([["c", 1, "не день", 0, 0], ["я", 1, "", 0, 0], None], 3), [Mark()] * 3)
        self.assertEqual(self.note("а\nб", ["мусор", ["c", 1, "", 0, 0]]).toPlainText(), "а\nб")

    def test_limit(self):
        p = self.note("я" * 3998)
        self.go(0)
        self.type("абв")
        self.key(Qt.Key_Return)
        body = QMimeData()
        body.setText("длинная\nвставка")
        p.insertFromMimeData(body)
        self.assertEqual((len(p.toPlainText()), len(self.tile.one["data"]["text"])), (4000, 4000))

    def test_paste_continues_the_list(self):
        due = pad.today()
        p = self.note("Торт", [["c", 1, due.isoformat(), 0, 0]])
        self.go(0)
        body = QMimeData()
        body.setHtml("<b>и</b>")
        body.setText(" и чай\r\nСалют")
        p.insertFromMimeData(body)
        self.assertEqual(self.state(), [("Торт и чай", Mark("c", True, due)), ("Салют", Mark("c"))])

    def test_capsule_and_mouse(self):
        p = self.note("Торт")
        cells = self.tile.handles.cells()
        self.assertEqual(list(cells), ["grip", "todo", "fold", "date", "size", "x"])
        self.assertEqual([self.tile.handles.WORDS[k] for k in ("todo", "fold", "date")], ["Чекбокс", "Список", "Дата"])
        self.go(0)
        self.tile.handles.place()
        QTest.mouseClick(self.tile.handles, Qt.LeftButton, pos=cells["todo"].center().toPoint())
        self.assertEqual((self.state(), p.here()), ([("Торт", Mark("c"))], ["todo"]))
        QTest.mouseClick(p.viewport(), Qt.LeftButton, pos=p.sign(p.document().firstBlock()).center().toPoint())
        self.assertTrue(self.state()[0][1].done)
        self.desk.add("clock", "S")
        self.assertNotIn("todo", list(self.desk.tiles.values())[-1].handles.cells())

    def test_without_cursor_adds_a_line(self):
        p = self.note("Торт")
        p.hasFocus = lambda: False
        p.act("todo")
        self.assertEqual(self.state(), [("Торт", Mark()), ("", Mark("c"))])

    def test_every_size_and_style_draws(self):
        due = pad.today()
        rows = [0, ["c", 0, due.isoformat(), 0, 0], ["c", 0, (due - DAY).isoformat(), 0, 0], ["f", 0, "", 0, 1], ["c", 0, due.isoformat(), 1, 0], ["c", 1, "", 0, 0]]
        words = "С Новым годом\nКупить мандарины\nОтправить открытки\nПодарки\nКнига\nНарядить ёлку"
        p = self.note(words, rows)
        for style in dict(shelf.STYLES):
            self.desk.restyle(style=style)
            for size in shelf.SIZES:
                self.assertTrue(self.desk.resize(self.tile, size))
                p.point(size != "S")
                self.assertFalse(self.tile.grab().isNull())
                self.assertEqual((p.toPlainText(), len([b for b in p.blocks() if b.isVisible()])), (words, 5))
                for _, _, box in p.spots():
                    self.assertLessEqual(box.right(), p.viewport().width() + 6)
        self.assertEqual(self.tile.one["data"]["text"], words)


if __name__ == "__main__":
    unittest.main()
