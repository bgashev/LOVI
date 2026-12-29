"""«Иней»: убрать инструмент с витрины, найти его поиском, вернуть, и что остаётся на месте."""
import os
import tempfile
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from lovi import frost

app = QApplication.instance() or QApplication([])


class Iced(unittest.TestCase):
    def setUp(self):
        from lovi import ui
        self.folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.folder.cleanup)
        patch = mock.patch.dict(os.environ, {"LOVI_DATA": self.folder.name})
        patch.start()
        self.addCleanup(patch.stop)
        self.window = ui.Window()
        self.addCleanup(self.window.close)
        self.window.resize(900, 700)
        self.window.show()
        self.window.open_start()
        self.window.set_section(ui.TOOLS)
        self.box = self.window.tools
        self.box.back(False)
        self.spin(.8)                    # прошлое окно досохраняет свои настройки
        self.box.frost.save([])
        self.box.pins.save([])
        self.box.enter("other")

    def spin(self, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            app.processEvents()
            time.sleep(.004)

    def keys(self):
        return [c.key for c in self.box.shown()]

    def press(self, key):
        QTest.mouseClick(self.box.frost.sheet.shelves.chips[key], Qt.LeftButton)
        self.spin(.7)

    def test_hide_in_sheet_and_come_back(self):
        frosty = self.box.frost
        self.assertTrue(frosty.eye.isVisible())
        QTest.mouseClick(frosty.eye, Qt.LeftButton)
        self.assertTrue(frosty.showing())
        self.assertTrue(self.box.deep())
        self.press("qr")
        self.press("timer")
        self.assertEqual(frosty.sheet.count, 2)
        self.assertEqual(self.box.host.settings[frost.KEY], ["qr", "timer"])
        self.assertFalse(frosty.sheet.shelves.chips["qr"].grab().isNull())    # иней рисуется без ошибок
        QTest.mouseClick(frosty.sheet.done, Qt.LeftButton)
        self.assertFalse(frosty.showing())
        self.assertNotIn("qr", self.keys())
        self.assertNotIn("timer", self.keys())
        frosty.open()
        self.press("qr")
        self.box.escape()                                                    # Esc закрывает только шторку
        self.assertFalse(frosty.showing())
        self.assertEqual(self.box.group, "other")
        self.assertIn("qr", self.keys())

    def test_title_stays_below_the_header(self):
        from PySide6.QtCore import QPoint
        self.box.frost.open()
        window, sheet = self.box.window(), self.box.frost.sheet
        tabs = window.switch.mapTo(window, QPoint(0, window.switch.height())).y()
        self.assertGreaterEqual(sheet.mapTo(window, QPoint(0, sheet.HEAD)).y(), tabs + 8)
        self.assertGreater(sheet.area.y(), sheet.HEAD + 50)       # список ниже заголовка и подсказки

    def test_freeze_and_thaw_are_smooth(self):
        self.box.frost.open()
        chip = self.box.frost.sheet.shelves.chips["qr"]
        with mock.patch.object(frost, "reduced_motion", lambda: False):
            for goal in (1.0, 0.0):
                QTest.mouseClick(chip, Qt.LeftButton)
                self.spin(.3)
                self.assertTrue(0.0 < chip.ice < 1.0, chip.ice)     # на полпути, а не щелчком
                self.assertFalse(chip.grab().isNull())
                self.spin(.8)
                self.assertEqual(chip.ice, goal)

    def test_search_still_finds(self):
        self.box.frost.hide("qr")
        self.box.search.setText("qr")
        card = next(c for c in self.box.shown() if c.key == "qr")
        self.assertEqual(card.mark(), "скрыт")
        self.assertFalse(self.box.frost.eye.isVisible())

    def test_hide_unpins_and_pin_returns(self):
        self.box.pins.save(["qr"])
        self.box.frost.hide("qr")
        self.assertEqual(self.box.pins.names(), [])
        self.box.pins.add("qr", self.box.rect().center().toPointF())
        self.assertFalse(self.box.frost.hidden("qr"))
        self.assertIn("qr", self.keys())

    def test_each_tool_once(self):
        keys = [k for _title, row in self.box.frost.groups for k in row]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertNotIn("llm", keys)


if __name__ == "__main__":
    unittest.main()
