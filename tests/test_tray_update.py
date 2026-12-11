"""Кнопка обновления в трее и подсказки в поле LOVI AI."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtGui import QIcon  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])


class TrayUpdate(unittest.TestCase):
    def test_item_follows_the_update(self):
        from lovi import clip
        tray = clip.Tray(QIcon())
        self.assertFalse(tray.update_item.isVisible())
        tray.update_name = "9.9"
        tray.refresh()
        self.assertTrue(tray.update_item.isVisible())
        self.assertEqual(tray.update_item.text(), "Обновить до 9.9")
        tray.update_stage, tray.update_share = "load", .42
        tray.refresh()
        self.assertEqual(tray.update_item.text(), "Качаю 9.9 · 42%")
        self.assertFalse(tray.update_item.isEnabled())


class Hints(unittest.TestCase):
    def test_words_turn(self):
        from lovi.llm.hints import ALL, EVERY, Hint
        from lovi.llm.smooth import SmoothInput
        field = SmoothInput()
        hint = Hint(field)
        self.assertEqual((EVERY, len(ALL), len(set(ALL))), (3000, 11, 11))
        first = hint.word()
        hint.next()
        self.assertNotEqual(hint.word(), first)
        field.setPlainText("привет")
        second = hint.word()
        hint.next()
        self.assertEqual(hint.word(), second)


if __name__ == "__main__":
    unittest.main()
