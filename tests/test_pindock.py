"""Док: закрепить булавкой, рукой и правой кнопкой, порядок, предел, память и место на экране."""
import os
import tempfile
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from lovi import pindock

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
        self.pins, self.dock = self.box.pins, self.box.pins.dock
        self.spin(.8)                    # прошлое окно досохраняет свои настройки
        self.pins.save([])
        self.box.arrange()

    def spin(self, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            app.processEvents()
            time.sleep(.004)

    def card(self, key):
        return next(c for c in self.box.cards if c.key == key)

    def spot(self, key):
        return next(s for s in self.dock.spots if s.key == key)

    def pin(self, key):
        card = self.card(key)
        QTest.mouseClick(card, Qt.LeftButton, pos=card.pin_rect().center().toPoint())
        self.spin(.7)

    def pull(self, item, to):
        start = QPoint(20, 30)
        QTest.mousePress(item, Qt.LeftButton, pos=start)
        for _ in range(3):
            QTest.mouseMove(item, item.mapFrom(self.box, to))
            self.spin(.15)
        QTest.mouseRelease(item, Qt.LeftButton, pos=item.mapFrom(self.box, to))
        self.spin(.8)

    def test_title_follows_layout(self):
        """Пока инструмент для брошенного файла просыпается, заголовок подборки не ложится на вкладки."""
        self.box.enter("other")
        self.assertEqual(self.box.sight, "inside")
        self.box.waiting = ["a.pdf"]                                 # файл уже ждёт, раскладка ещё прежняя
        self.assertEqual(self.box.sight, "inside")
        self.box.offer = ["qr", "viewpdf"]
        self.box.arrange()
        self.assertEqual(self.box.sight, "offer")
        self.assertFalse(any(c.isVisible() for c in self.box.crumbs))
        self.box.waiting = []
        self.box.arrange()
        self.assertEqual(self.box.sight, "inside")

    def test_dropped_file_of_any_kind(self):
        """Любой файл на витрину: подборка разложена, у каждого предложения есть карточка, вкладки живы."""
        from lovi import toolbox
        for kind in ("jpg", "png", "heic", "gif", "svg", "pdf", "mp4", "mp3", "txt"):
            path = os.path.join(self.folder.name, "a." + kind)
            with open(path, "wb") as f:
                f.write(b"x")
            self.box.back(False)
            self.box.enter("other")
            with mock.patch.object(self.box, "open", lambda *a, **k: None):
                self.box.take([path])
            if len(self.box.waiting) and len(self.box.offer or []) > 1 and self.box.sight == "offer":
                self.assertEqual([c.key for c in self.box.shown()], self.box.offer, kind)
            self.assertNotIn(toolbox.INSIDE_PHOTO[0], self.box.offer or [])
            if kind in ("jpg", "png", "pdf", "mp4", "mp3"):
                self.assertEqual(self.box.sight, "offer", kind)
            self.box.waiting = []
            self.box.enter("video")
            self.box.arrange()
            self.assertEqual(self.box.sight, "inside")

    def test_offer_once_for_life(self):
        """Второй раз тот же инструмент: предлагаем закрепить. Отказался, и больше никогда, ни для какого."""
        box, pins = self.box, self.pins
        def visit(key):
            box.open(key)
            self.spin(.1)
            box.back(False)
            box.enter("other")
            self.spin(1.3)
        visit("timer")
        self.assertIsNone(pins.offer)
        visit("hotkey")
        self.assertIsNone(pins.offer)                                # два разных по разу — ещё не повод
        visit("timer")
        self.assertEqual(pins.offer.key, "timer")
        one = pins.offer
        self.assertGreaterEqual(one.x(), 0)
        self.assertFalse(one.geometry().intersects(box.ask.geometry()))
        self.assertGreaterEqual(one.yes.x(), 56)
        if os.environ.get("SHOT"):
            self.window.grab().save(os.environ["SHOT"] + "offer.png")
        QTest.mouseClick(one.no, Qt.LeftButton)
        self.spin(.4)
        for key in ("timer", "hotkey", "hotkey", "qr", "qr"):
            visit(key)
            self.assertIsNone(pins.offer, key)
        self.assertTrue(self.window.settings["pin_told"])
        self.window.settings.update(pin_told=False, pin_seen={"timer": 1})
        visit("timer")
        QTest.mouseClick(pins.offer.yes, Qt.LeftButton)
        self.spin(.8)
        self.assertEqual(self.window.settings["pinned"], ["timer"])
        self.assertIsNone(pins.offer)
        self.window.settings.update(pin_told=False, pin_seen={"qr": 5})
        visit("qr")
        self.assertIsNone(pins.offer)                                # док уже не пуст: человек и так знает

    def test_pin_opens_nothing_and_is_remembered(self):
        self.assertFalse(self.dock.isVisible())                      # на главном пустой док не мешает
        self.box.enter("other")
        self.assertFalse(self.dock.isVisible())                      # и в разделе тоже: никаких вечных плашек
        self.pin("hotkey")
        self.pin("qr")
        self.assertIsNone(self.box.page)                             # булавка не открывает инструмент
        self.assertEqual(self.window.settings["pinned"], ["hotkey", "qr"])
        self.assertTrue(self.card("qr").pinned)
        self.assertEqual(self.spot("qr").faint, 0)
        self.pin("qr")
        self.assertEqual(self.pins.names(), ["hotkey"])

    def test_last_one_melts(self):
        """Открепили: значок, а с последним и вся капсула, уходит «Дымкой», потом следов не остаётся."""
        from lovi import haze
        with mock.patch.object(pindock, "reduced_motion", lambda: False), mock.patch.object(haze, "reduced_motion", lambda: False):
            for key in ("viewpdf", "qr"):
                self.pins.save([*self.pins.names(), key])
            self.spin(.4)
            for left in (1, 0):
                self.pins.remove(self.pins.names()[-1])
                [ghost] = self.window.findChildren(haze.Haze)
                self.assertEqual(self.dock.isVisible(), bool(left))
                self.spin(.13)
                self.assertGreater(ghost.at, 0)
                self.spin(1.8)
                self.assertFalse(self.window.findChildren(haze.Haze))

    def test_title_moves_with_folders_and_leaves_no_scraps(self):
        """Полка опустела на главном экране: заголовок, подсказка и папки едут вместе, обрывков старого текста нет."""
        with mock.patch.object(pindock, "reduced_motion", lambda: False), mock.patch("lovi.toolbox.reduced_motion", lambda: False):
            for keys in (["qr"], []):
                self.pins.save(keys)
                self.spin(1.0)
                seen = self.box.grab().toImage()
                self.assertEqual(self.box.shown()[0].y(), self.box.root_top() + 86)
                self.assertEqual(self.box.shelf, float(bool(keys)))
                self.assertLess(self.box.root_top() + 6 + 62, self.box.shown()[0].y())
                self.assertFalse(seen.isNull())
        painted = []
        with mock.patch.object(type(self.box), "update", lambda box, *a: painted.append(a)), mock.patch("lovi.toolbox.reduced_motion", lambda: True):
            self.pins.save(["qr"])
        self.assertIn((), painted)                                 # перерисована вся витрина, а не только место полки

    def test_spot_opens_and_cross_unpins(self):
        self.pins.save(["timer", "audio"])
        self.spin(.4)
        spot = self.spot("audio")
        QTest.mouseClick(spot, Qt.LeftButton, pos=spot.cross().center().toPoint())
        self.assertEqual((self.pins.names(), self.box.page), (["timer"], None))
        self.spin(.4)
        QTest.mouseClick(self.spot("timer"), Qt.LeftButton, pos=QPoint(15, 25))
        self.assertEqual(self.box.page.key, "timer")
        self.assertFalse(self.dock.isVisible())
        self.box.back(False)
        self.assertTrue(self.dock.isVisible())

    def test_hand_brings_in_sorts_and_takes_out(self):
        self.box.enter("other")
        self.spin(.6)
        self.pull(self.card("disk"), self.pins.area().center())
        self.assertEqual(self.pins.names(), ["disk"])
        self.pull(self.card("timer"), QPoint(20, 300))               # мимо дока — ничего
        self.assertEqual(self.pins.names(), ["disk"])
        self.assertIsNone(self.box.page)
        self.pins.save(["disk", "timer", "qr"])
        self.spin(.5)
        area = self.pins.area()
        self.pull(self.spot("disk"), QPoint(area.right() - 20, area.center().y()))
        self.assertEqual(self.pins.names(), ["timer", "qr", "disk"])
        self.pull(self.card("hotkey"), QPoint(area.x() + 10, area.center().y()))
        self.assertEqual(self.pins.names()[0], "hotkey")             # встал туда, где отпустили
        self.pull(self.spot("qr"), QPoint(450, 300))
        self.assertEqual(self.pins.names(), ["hotkey", "timer", "disk"])
        self.assertIsNone(self.pins.flight)

    def test_menu_limit_and_unknown(self):
        self.box.enter("other")
        menu = self.pins.menu(self.card("widget"), QPoint(0, 0))
        self.assertEqual([a.text() for a in menu.actions()], ["Открыть", "Закрепить", "Скрыть"])
        menu.close()
        keys = [c.key for c in self.box.cards if not c.soon][:pindock.MOST]
        self.pins.save(keys)
        menu = self.pins.menu(self.dock.spots[0], QPoint(0, 0))
        self.assertEqual([a.text() for a in menu.actions()], ["Открыть", "Открепить", "Скрыть"])
        menu.close()
        self.pin(next(c.key for c in self.box.shown() if c.key not in keys and not c.soon))
        self.assertEqual(self.pins.names(), keys)
        self.window.settings["pinned"] = ["нет такого", "qr"]
        self.assertEqual(self.pins.names(), ["qr"])

    def test_never_covers_anything(self):
        self.pins.save([c.key for c in self.box.cards if not c.soon][:pindock.MOST])
        for group in (None, "audio", "other"):
            if group:
                self.box.enter(group)
            for size in ((720, 620), (900, 640), (1500, 950)):
                self.window.resize(*size)
                self.spin(.7)
                dock = self.dock.geometry()
                self.assertLess(dock.bottom(), self.box.ask.y(), size)
                self.assertLessEqual(abs(dock.center().x() - self.box.width() // 2), 1)
                self.assertGreater(dock.top(), max(c.geometry().bottom() for c in self.box.shown()), (group, size))


if __name__ == "__main__":
    unittest.main()
