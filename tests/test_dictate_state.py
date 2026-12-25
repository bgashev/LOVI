"""Диктовка в LOVI AI не должна «занимать» горячую клавишу для других программ."""
import os
import sys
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
        made.problem = lambda kind, **_: said.append(kind)
        for left in ("app", "app-tap", "demo"):
            made.state = left
            made.on_press()
            self.assertEqual(made.state, "idle", left)
        self.assertEqual(said, ["nomodel"] * 3)   # клавиша дошла до дела: предложила скачать модель

    def test_model_folder_not_file(self):
        """Store.path отдаёт файл manifest.json, а распознаванию нужна его папка."""
        from unittest import mock
        window = QWidget()
        window.settings = {}
        made = service.Service(window)
        with mock.patch.object(service.model_store.Store, "path",
                               return_value=os.path.join("models", "hear-gigaam-v2", "manifest.json")):
            self.assertEqual(made.folder(), os.path.join("models", "hear-gigaam-v2"))

    def test_silent_microphone(self):
        import time
        window = QWidget()
        window.settings = {}
        made = service.Service(window)
        said = []
        made.problem = lambda kind, **_: said.append(kind)
        made.overlay = lambda: type("Screen", (), {"leave": lambda _: None})()
        made.ears.close_microphone = lambda: None
        made.state, made.where = "work", "world"
        made.began, made.ended, made.peak = time.monotonic() - 3, time.monotonic(), .0004
        made.on_text("", "")
        self.assertEqual(said, ["silent"])
        made.state, made.peak = "work", .05     # слышали, но слов нет: молчим
        made.on_text("", "")
        self.assertEqual(said, ["silent"])
        made.state = "work"
        made.on_text("", "Микрофон не найден")
        self.assertEqual(said, ["silent", "nomic"])


if __name__ == "__main__":
    unittest.main()


class OwnKey(unittest.TestCase):
    """Своё сочетание для «Диктовки везде»: запись, разбор и смена на лету."""

    def test_custom_combo(self):
        from PySide6.QtCore import Qt
        from lovi.dictate import keys
        combo = keys.from_qt(Qt.Key_D, Qt.ControlModifier | Qt.AltModifier)
        self.assertEqual(combo, "custom:ctrl+alt:D")
        self.assertEqual(keys.label(combo), "Control + Option + D" if sys.platform == "darwin" else "Ctrl + Alt + D")
        key = keys.Hotkey()
        key.choose(combo)
        self.assertEqual(key.table[key.combo][2], ord("D"))
        key.choose("f9")
        self.assertEqual((key.combo, key.table), ("f9", keys.COMBOS))
        key.choose("custom::Q")   # одна буква без модификатора не берётся
        self.assertEqual(key.combo, "f9")
        self.assertEqual(keys.label("непонятно"), "Ctrl + Пробел")

    def test_chip_records_combo(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        from lovi.dictate.page import KeyChips
        chips = KeyChips("ctrl_space")
        got, rec = [], []
        chips.changed.connect(got.append)
        chips.recording.connect(rec.append)
        chips.pick(len(chips.options) - 1)
        self.assertTrue(chips.listening)
        ctrl = Qt.MetaModifier if sys.platform == "darwin" else Qt.ControlModifier  # на Mac у Qt Ctrl — это Cmd
        QTest.keyClick(chips, Qt.Key_J, ctrl | Qt.ShiftModifier)
        self.assertEqual(got, ["custom:ctrl+shift:J"])
        self.assertEqual(rec, [True, False])
        self.assertEqual(chips.options[-1][1], "Control + Shift + J" if sys.platform == "darwin" else "Ctrl + Shift + J")
        chips.pick(len(chips.options) - 1)
        QTest.keyClick(chips, Qt.Key_Escape)
        self.assertFalse(chips.listening)

    def test_stuck_recognition_frees_key(self):
        window = QWidget()
        window.settings = {"llm_folder": "/nonexistent"}
        made = service.Service(window)
        said = []
        made.overlay = lambda: type("Screen", (), {"work": lambda _: None})()
        made.problem = lambda kind, **_: said.append(kind)
        made.finish()
        self.assertEqual(made.state, "work")
        made.unstick(made.run)
        self.assertEqual(made.state, "idle")
        self.assertEqual(said, ["stuck"])
