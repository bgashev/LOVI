"""«Моё»: закрепить булавкой, рукой и правой кнопкой, порядок, предел, память и место на экране."""
import os
import tempfile
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from lovi import mine

app = QApplication.instance() or QApplication([])


class Pinned(unittest.TestCase):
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
        self.mine = self.box.mine
        self.spin(.8)                    # прошлое окно досохраняет свои настройки
        self.mine.save([])

    def spin(self, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            app.processEvents()
            time.sleep(.004)

    def card(self, key):
        return next(c for c in self.box.cards if c.key == key)

    def pin(self, key):
        card = self.card(key)
        QTest.mouseClick(card, Qt.LeftButton, pos=card.pin_rect().center().toPoint())
        self.spin(.7)

    def pull(self, card, to):
        start = QPoint(40, 30)
        end = card.mapFrom(self.box, to)
        QTest.mousePress(card, Qt.LeftButton, pos=start)
        QTest.mouseMove(card, (start + end) / 2)
        QTest.mouseMove(card, card.mapFrom(self.box, to))
        self.spin(.4)                    # карточки разъехались: мышь осталась на месте, а не вместе с карточкой
        QTest.mouseRelease(card, Qt.LeftButton, pos=card.mapFrom(self.box, to))
        self.spin(.8)

    def test_pin_opens_nothing_and_is_remembered(self):
        self.box.enter("other")
        self.pin("hotkey")
        self.pin("qr")
        self.assertIsNone(self.box.page)                             # булавка не открывает инструмент
        self.assertEqual(self.window.settings["mine"], ["hotkey", "qr"])
        self.assertTrue(self.card("qr").pinned)
        self.assertEqual(self.mine.folder.count, 2)
        self.pin("qr")
        self.assertEqual(self.mine.names(), ["hotkey"])
        self.spin(1.3)
        self.assertFalse(self.mine.peek.isVisible())

    def test_folder_opens_and_card_works_inside(self):
        self.mine.save(["timer", "audio"])
        self.box.arrange()
        QTest.mouseClick(self.mine.folder, Qt.LeftButton)
        self.assertEqual([c.key for c in self.box.shown()], ["timer", "audio"])
        self.assertIsNone(self.box.page)
        self.card("timer").click()
        self.assertEqual(self.box.page.key, "timer")
        self.box.back(False)
        self.assertEqual(self.box.group, "mine")                     # вернулись туда же, откуда открыли

    def test_hand_brings_in_sorts_and_takes_out(self):
        self.box.enter("other")
        self.spin(.6)
        self.pull(self.card("disk"), self.mine.spot().center().toPoint())
        self.assertEqual(self.mine.names(), ["disk"])
        self.pull(self.card("timer"), QPoint(20, 400))               # мимо папки — ничего
        self.assertEqual(self.mine.names(), ["disk"])
        self.assertIsNone(self.box.page)
        self.mine.save(["disk", "timer", "qr"])
        self.box.enter("mine")
        self.spin(.6)
        self.pull(self.card("disk"), self.card("qr").geometry().center())
        self.assertEqual(self.mine.names(), ["timer", "qr", "disk"])
        self.pull(self.card("qr"), QPoint(self.box.width() // 2, 420))
        self.assertEqual(self.mine.names(), ["timer", "disk"])
        self.assertIsNone(self.mine.flight)

    def test_menu_limit_and_unknown(self):
        self.box.enter("other")
        menu = self.mine.menu(self.card("widget"), QPoint(0, 0))
        self.assertEqual([a.text() for a in menu.actions()], ["Открыть", "Закрепить в «Моё»"])
        menu.close()
        keys = [c.key for c in self.box.cards if not c.soon][:mine.MOST]
        self.mine.save(keys)
        self.box.arrange()
        self.pin(next(c.key for c in self.box.shown() if c.key not in keys and not c.soon))
        self.assertEqual(self.mine.names(), keys)
        self.window.settings["mine"] = ["нет такого", "qr"]
        self.assertEqual(self.mine.names(), ["qr"])

    def test_smaller_and_never_under_the_search(self):
        for size in ((720, 620), (900, 640), (1500, 950)):
            self.window.resize(*size)
            self.spin(.7)
            small, big = self.mine.folder.geometry(), self.box.tiles[0].geometry()
            self.assertLess(small.width(), big.width())
            self.assertGreaterEqual(small.top(), big.bottom())
            self.assertLess(small.bottom(), self.box.ask.y(), size)
            self.assertLessEqual(abs(small.center().x() - self.box.width() // 2), 1)


if __name__ == "__main__":
    unittest.main()
