"""LOVI STUDIO ID: отсрочка, сохранённый вход и кадрирование аватарки."""
import json
import os
import tempfile
import unittest
from unittest import mock

from lovi import account, store
from lovi.account import api, session

USER = {"id": "u1", "email": "a@b.kz", "user_metadata": {"name": "Влад", "avatar": 0}}
ANSWER = {"user": USER, "refresh_token": "SECRET-R", "access_token": "A", "expires_in": 3600}


class Grace(unittest.TestCase):
    def test_new_people_get_none(self):
        self.assertEqual(account.grace_left(0), 0)

    def test_updated_get_seven_days(self):
        self.assertEqual(account.grace_left(1000.0, 1000.0), 7)
        self.assertEqual(account.grace_left(1000.0, 1000.0 + 6.5 * 86400), 1)
        self.assertEqual(account.grace_left(1000.0, 1000.0 + 7 * 86400), 0)

    def test_switch(self):
        with mock.patch.dict(os.environ, {"LOVI_ACCOUNT": "1"}):
            self.assertTrue(account.enforced())
        with mock.patch.dict(os.environ, {"LOVI_ACCOUNT": "0"}):
            self.assertFalse(account.enforced())


class Session(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        from pathlib import Path
        patch = mock.patch.object(store, "data_dir", lambda: Path(folder.name))
        patch.start()
        self.addCleanup(patch.stop)
        session.clear()

    def test_keep_and_clear(self):
        self.assertFalse(session.signed_in())
        session.keep(ANSWER)
        self.assertTrue(session.signed_in())
        self.assertEqual(session.who()["name"], "Влад")
        saved = json.loads((store.data_dir() / session.FILE).read_text(encoding="utf-8"))
        self.assertNotIn("A", saved.values())  # ключ доступа на диск не пишется
        session.clear()
        self.assertEqual(session.who(), {})

    @unittest.skipIf(os.name == "nt", "права файла проверяем не на Windows")
    def test_only_owner_reads(self):
        session.keep(ANSWER)
        self.assertEqual((store.data_dir() / session.FILE).stat().st_mode & 0o077, 0)

    def test_dead_key_signs_out(self):
        session.keep({**ANSWER, "expires_in": 1})
        dead = api.Failure(next(iter(api.DEAD)))
        with mock.patch.object(api, "refresh", side_effect=dead):
            with self.assertRaises(api.Failure) as caught:
                session.token()
        self.assertEqual(caught.exception.code, "signed_out")
        self.assertFalse(session.signed_in())

    def test_no_network_keeps_the_session(self):
        session.keep({**ANSWER, "expires_in": 1})
        with mock.patch.object(api, "refresh", side_effect=api.Failure("offline")):
            with self.assertRaises(api.Failure):
                session.token()
        self.assertTrue(session.signed_in())


class Crop(unittest.TestCase):
    def test_result_is_a_small_square(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtGui import QColor, QImage
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication([])
        from lovi.account.crop import Frame
        source = QImage(1600, 900, QImage.Format_RGB32)
        source.fill(QColor("#3366CC"))
        frame = Frame(source)
        frame.set_zoom(2.5)
        frame.rotate()
        data = frame.result()
        out = QImage()
        self.assertTrue(out.loadFromData(data, "JPEG"))
        self.assertEqual((out.width(), out.height()), (300, 300))
        self.assertLess(len(data), 256 * 1024)
        corner = out.pixelColor(1, 1)
        self.assertGreater(corner.blue(), corner.red())  # кадр всегда заполнен картинкой


class CodeTyping(unittest.TestCase):
    """Клетки кода принимают набор, стирание и вставку."""

    def test_type_erase_paste(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QApplication
        from lovi.account.codeboxes import CodeBoxes
        app = QApplication.instance() or QApplication([])
        boxes = CodeBoxes()
        QTest.keyClicks(boxes, "123")
        QTest.keyClick(boxes, Qt.Key_Backspace)
        self.assertEqual(boxes.code, "12")
        app.clipboard().setText("код: 654 321")
        QTest.keyClick(boxes, Qt.Key_V, Qt.ControlModifier)
        self.assertEqual(boxes.code, "654321")


class GateSteps(unittest.TestCase):
    """Вход по одному вопросу: шаг не пускает дальше с ошибкой."""

    def test_steps_and_consent(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication, QWidget
        from lovi.account.gate import PassGate
        app = QApplication.instance() or QApplication([])
        host = QWidget()
        host.resize(936, 640)
        gate = PassGate(host, "reg")
        self.assertEqual(gate.problem(), "Напиши, как тебя зовут.")
        gate.values.update(name="Влад", email="a@b.kz")
        gate.submit()
        app.processEvents()
        gate.submit()
        app.processEvents()
        self.assertEqual(list(gate.fields), ["pass"])
        gate.values["pass"] = "12345678"
        self.assertIn("оферту", gate.problem())
        gate.agreed = True
        self.assertEqual(gate.problem(), "")


if __name__ == "__main__":
    unittest.main()
