import os
import tempfile
import unittest
from types import SimpleNamespace

home = tempfile.mkdtemp()
os.environ.update(HOME=home, XDG_DATA_HOME=home, APPDATA=home, LOVI_DATA=home + "/data")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

app = QApplication.instance() or QApplication([])
from lovi.pet import builder, forge


def shop(w=1100, h=620):
    room = QWidget()
    room.page = SimpleNamespace(clear_paper=lambda: QImage(8, 8, QImage.Format_RGB32))
    room.kept = {"look": "flat", "face": "usual", "build": "puffy"}
    room.desk = None
    one = forge.Forge(room)
    one.browse = lambda name: None
    room.resize(w, h)
    one.resize(w, h)
    room.show()
    one.show()
    app.processEvents()
    return room, one


class OneLine(unittest.TestCase):
    def test_nothing_is_obligatory_and_picks_reach_the_prompt(self):
        room, one = shop()
        self.assertTrue(one.stickers.isVisible() and one.more.isVisible() and one.drawer.isHidden() and one.scene.isHidden())
        self.assertFalse(one.make.isEnabled())
        spot = one.stickers.spots()[0].center().toPoint()
        QTest.mouseClick(one.stickers, Qt.LeftButton, pos=spot)          # одной наклейки уже хватает
        self.assertEqual(one.picks.kind, "Зверёк")
        self.assertTrue(one.make.isEnabled())
        self.assertEqual(one.lucky(), "Зверёк будет случайный. Напиши пару слов, чтобы задать своего")
        self.assertIn("придумай сам", one.words())
        one.idea.setText("рыжий")
        self.assertEqual((one.lucky(), "придумай сам" in one.words()), ("", False))
        one.idea.setText("")
        for kind in builder.KINDS:                                     # своя строка для каждой наклейки, без тире
            self.assertNotIn("—", builder.LUCKY[kind[0]][0])
        one.more.click()
        self.assertFalse(one.drawer.isHidden())
        for row, word in ((0, "хитрец"), (0, "мечтатель"), (0, "соня")):    # не больше двух: уходит самое давнее
            box = next(box for r, w, box in one.drawer.chips()[0] if (r, w) == (row, word))
            QTest.mouseClick(one.drawer, Qt.LeftButton, pos=box.center().toPoint())
        self.assertEqual(one.picks.chosen["Характер"], ["мечтатель", "соня"])
        self.assertIn("· 2", one.more.text())
        one.idea.setText("лис с фонарём")
        self.assertEqual(one.words(), "лис с фонарём. Это: Зверёк. Характер: мечтатель, соня.")
        one.drawer.done.click()
        self.assertFalse(one.drawer.opened)
        one.copy_task()
        self.assertEqual(one.step, 1)
        self.assertIn("Характер: мечтатель, соня.", QApplication.clipboard().text())
        self.assertTrue(one.paste.isVisible() and one.stickers.isHidden() and one.scene.isHidden())
        one.prev.click()
        self.assertEqual((one.step, one.idea.text()), (0, "лис с фонарём"))
        one.clean()
        self.assertEqual((one.picks.describe(), one.more.text()), ("", "Собрать по деталям"))

    def test_fits_any_window_without_overlaps(self):
        for w, h in ((676, 440), (900, 520), (1100, 620), (1500, 860)):
            room, one = shop(w, h)
            boxes = [item.geometry() for item in (one.idea, one.stickers, one.make, one.more, one.ready)]
            for n, box in enumerate(boxes):
                self.assertTrue(one.rect().contains(box), (w, h, n, box))
                for other in boxes[n + 1:]:
                    self.assertFalse(box.intersects(other), (w, h, box, other))
            for chip in one.chat_chips().values():
                self.assertFalse(chip.toRect().intersects(one.make.geometry()))
            self.assertLessEqual(one.make.width(), 320)                    # не на пол-экрана
            one.more.click()
            one.drawer.slide(1.0)                                          # не ждём, пока доедет
            self.assertTrue(one.rect().contains(one.drawer.geometry()), (w, h, one.drawer.geometry()))
            one.drawer.grab()
            one.drawer.close_up()
            one.have_code()
            app.processEvents()
            shown = [item.geometry() for item in (one.paste, one.prev, one.hand) if item.isVisible()]
            for n, box in enumerate(shown):
                self.assertTrue(one.rect().contains(box), (w, h, box))
                for other in shown[n + 1:]:
                    self.assertFalse(box.intersects(other), (w, h, box, other))
            one.grab()


if __name__ == "__main__":
    unittest.main()
