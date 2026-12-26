"""Папки: нейросети переезжают целиком, отмена и беда ничего не теряют, строка показывает ход дела."""
import os
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("LOVI_DATA", tempfile.mkdtemp())
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

from lovi import movemodels, store
from lovi.convert import Failed
from lovi.pdfmaker import Cancelled
from lovi.prefs.kit import Card
from lovi.prefs.places import Drives, PlaceRow

app = QApplication.instance() or QApplication([])


class Move(unittest.TestCase):
    def setUp(self):
        self.old, self.new = Path(tempfile.mkdtemp()) / "models", Path(tempfile.mkdtemp())
        (self.old / "deep").mkdir(parents=True)
        (self.old / "a.onnx").write_bytes(b"a" * 9_000_000)
        (self.old / "deep" / "b.bin").write_bytes(b"b" * 1000)
        (self.old / "c.onnx.part").write_bytes(b"c" * 70)

    def tearDown(self):
        movemodels.settle_tools(store.data_dir() / "models")

    def test_everything_moves_and_address_follows(self):
        goal, seen = movemodels.spot(self.new), []
        movemodels.move(self.old, goal, lambda: movemodels.settle_tools(goal), progress=lambda d, t: seen.append(d / t))
        self.assertEqual((goal / "a.onnx").stat().st_size, 9_000_000)
        self.assertTrue((goal / "deep" / "b.bin").is_file() and (goal / "c.onnx.part").is_file())
        self.assertFalse(self.old.exists())
        self.assertEqual((store.models_dir(), seen[-1]), (goal, 1.0))
        self.assertEqual(movemodels.spot(goal), goal)
        goal.rename(self.new / "gone")                                   # диск отключили
        self.assertEqual(store.models_dir(), store.data_dir() / "models")

    def test_cancel_and_trouble_leave_all_as_it_was(self):
        goal = movemodels.spot(self.new)
        with self.assertRaises(Cancelled):
            movemodels.move(self.old, goal, self.fail, cancelled=lambda: (goal / "a.onnx.move").exists())
        self.assertEqual((len(movemodels.files(self.old)), goal.exists()), (3, False))

        def broken():
            raise OSError("диск")
        with self.assertRaises(Failed):
            movemodels.move(self.old, goal, broken)
        self.assertEqual((len(movemodels.files(self.old)), goal.exists()), (3, False))
        with self.assertRaises(Failed):
            movemodels.move(self.old, self.old / "deep" / "x", self.fail)

    def test_only_own_ai_models_travel(self):
        (self.old / "deep" / "model.json").write_text("{}")
        (self.old / "photos").mkdir()
        (self.old / "photos" / "me.jpg").write_bytes(b"1")
        movemodels.move(self.old, self.new, lambda: None, movemodels.ai_items(self.old))
        self.assertTrue((self.new / "deep" / "b.bin").is_file())
        self.assertTrue((self.old / "photos" / "me.jpg").is_file())
        self.assertFalse((self.new / "photos").exists())

    def test_row(self):
        box = QWidget()
        box.resize(660, 420)
        page = QVBoxLayout(box)
        card = Card("folder", "Папки", "Что где лежит. Модели можно увезти на другой диск", "#F6AA28")
        rows = [PlaceRow("load", "Загрузки", "C:\\Users\\LAGOM\\Downloads\\LOVI", lambda: None, lambda: None, top=False),
                PlaceRow("spark", "Модели LOVI AI", "C:\\Users\\LAGOM\\AppData\\Local\\LOVI\\models", lambda: None, lambda: None),
                PlaceRow("tool", "Модели инструментов", str(self.old), lambda: None, lambda: None)]
        for row in rows:
            card.add(row)
        rows[1].say("7,4 ГБ")
        rows[2].say("3,1 ГБ")
        page.addWidget(card)
        disk = Card("disk", "Место на диске", "Цветом отмечены модели LOVI", "#F6AA28")
        drives = disk.add(Drives())
        drives.put([("/", 9 << 30)])
        page.addWidget(disk)
        box.show()
        app.processEvents()
        shot = os.environ.get("SHOT")
        if shot:
            box.grab().save(shot + "places.png")
        got = []
        rows[2].moved.connect(got.append)
        rows[2].carry(self.new / "LOVI Models", lambda: None)
        self.assertTrue(rows[2].moving and rows[2].cancel.isVisible() and not rows[2].change.isVisible())
        rows[2].step(4e6, 9e6)
        if shot:
            box.grab().save(shot + "places2.png")
        end = time.monotonic() + 10
        while not got and time.monotonic() < end:
            app.processEvents()
            time.sleep(.01)
        self.assertEqual(got, [str(self.new / "LOVI Models")])
        self.assertFalse(rows[2].moving)
        self.assertEqual(rows[2].path.full, got[0])


if __name__ == "__main__":
    unittest.main()
