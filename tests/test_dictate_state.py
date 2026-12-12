"""Диктовка в LOVI AI не должна «занимать» горячую клавишу для других программ."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

from lovi.dictate import service  # noqa: E402

APP = QApplication.instance() or QApplication([])


class AfterChat(unittest.TestCase):
    def test_world_press_works_after_dictating_in_chat(self):
        window = QWidget()
        window.settings = {"llm_folder": "/nonexistent"}
        made = service.Service(window)
        said = []
        made.overlay = lambda: type("Screen", (), {"notice": lambda _, text, bad: said.append(text)})()
        for left in ("app", "app-tap", "demo"):
            made.state = left
            made.on_press()
            self.assertEqual(made.state, "idle", left)
        self.assertEqual(len(said), 3)   # клавиша дошла до дела: сказала, чего не хватает


if __name__ == "__main__":
    unittest.main()
