"""«Обрезать звук»: полоска ставится где угодно, звук идёт с неё, правки слышны на ходу."""
import os
import tempfile
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, Qt, Signal
from PySide6.QtGui import QKeyEvent, QWheelEvent
from PySide6.QtMultimedia import QMediaPlayer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from lovi import audioedit, toolwork
from lovi.analysis.stems import RATE, blend
from test_audioedit import tone

app = QApplication.instance() or QApplication([])


class Deck(QObject):
    """Плеер без звуковой карты: место двигаем сами."""
    mediaStatusChanged = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.line, self.gain, self.at, self.on = None, None, 0, False

    def setStems(self, stems, gains, spare=""):
        self.line, self.gain, self.at = stems["all"], gains["all"], 0

    def setGain(self, _, value):
        self.gain = value

    def play(self):
        self.on = True

    def pause(self):
        self.on = False

    def setPosition(self, ms):
        self.at = ms

    def position(self):
        return self.at

    def shutdown(self):
        pass


class Lines(unittest.TestCase):
    def test_pieces_fades_and_mono(self):
        base = np.stack([np.full(1000, 1000, np.int16), np.full(1000, 3000, np.int16)], 1)
        line = audioedit.Line([(base, 100, 400, None), (base, 500, 900, 0)], whole=400, soft_in=100, soft_out=200)
        self.assertEqual(len(line), 700)
        whole = line[0:700]
        self.assertEqual((whole[10, 0], whole[299, 1]), (1000, 3000))        # сырой кусок без краёв
        self.assertAlmostEqual(whole[300, 0], 0, 0)
        self.assertAlmostEqual(whole[350, 0], 500, 0)
        self.assertAlmostEqual(whole[600, 0], 500, 0)
        parts = np.concatenate([line[a:a + 97] for a in range(0, 700, 97)])
        self.assertTrue(np.array_equal(parts, whole))                        # по кусочкам то же, что целиком
        self.assertEqual(len(line[650:900]), 50)
        self.assertEqual(audioedit.Line([(base, 0, 5, None)], mono=True)[0:5].tolist(), [[2000, 2000]] * 5)
        self.assertEqual(blend({"all": line}, {"all": 1.0}, {}, 0, 800).shape, (800, 2))


class Panel(unittest.TestCase):
    def setUp(self):
        from lovi.ui import Window
        self.folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.folder.cleanup)
        for patch in (mock.patch.dict(os.environ, {"LOVI_DATA": self.folder.name}), mock.patch.object(audioedit, "StemPlayer", Deck)):
            patch.start()
            self.addCleanup(patch.stop)
        self.window = Window()
        self.addCleanup(self.window.close)
        self.window.resize(1300, 860)
        self.window.show()
        self.window.tools.open("audio")
        self.page = self.window.tools.page
        self.page.add([tone(self.folder.name)])                               # 8 с: тишина, 6 с тона, тишина
        self.wait(lambda: self.page.loaded() and self.page.wave.fine is not None and self.page.bases)
        self.wave = self.page.wave
        app.processEvents()

    def tearDown(self):
        self.page.shutdown()

    def wait(self, ready, seconds=20):
        end = time.monotonic() + seconds
        while not ready() and time.monotonic() < end:
            app.processEvents()
            time.sleep(.005)
        self.assertTrue(ready())

    def point(self, second, share=.5):
        return QPoint(round(self.wave.x(second)), round(self.wave.track().height() * share))

    def ends(self, a, b):
        self.wave.set_end("a", a)
        self.wave.set_end("b", b)
        self.page.commit()

    def test_click_puts_the_head_anywhere(self):
        self.ends(2.0, 6.0)
        for second in (4.0, .5, 7.3):                                         # внутри выбранного и снаружи
            QTest.mouseClick(self.wave, Qt.LeftButton, pos=self.point(second))
            self.assertAlmostEqual(self.wave.head, second, 1)
        self.assertEqual((self.wave.edit["a"], self.wave.edit["b"]), (2.0, 6.0))    # границы на месте

    def test_handles_tongue_and_fades(self):
        self.ends(2.0, 6.0)
        QTest.mousePress(self.wave, Qt.LeftButton, pos=self.point(2.0))
        self.assertAlmostEqual(self.wave.edit["a"], 2.0, 1)                   # взялись — ничего не прыгнуло
        QTest.mouseMove(self.wave, self.point(3.0))
        QTest.mouseRelease(self.wave, Qt.LeftButton, pos=self.point(3.0))
        self.assertAlmostEqual(self.wave.edit["a"], 3.0, 1)
        at = self.wave.tongue().center().toPoint()
        QTest.mousePress(self.wave, Qt.LeftButton, pos=at)
        QTest.mouseMove(self.wave, at + QPoint(round(self.wave.x(1) - self.wave.x(0)), 0))
        QTest.mouseRelease(self.wave, Qt.LeftButton, pos=at)
        self.assertAlmostEqual(self.wave.edit["b"] - self.wave.edit["a"], 3.0, 1)
        self.ends(2.0, 6.0)
        knob = self.wave.knobs()["fi"].toPoint()
        QTest.mousePress(self.wave, Qt.LeftButton, pos=knob)
        QTest.mouseMove(self.wave, QPoint(round(self.wave.x(3.5)), knob.y()))
        QTest.mouseRelease(self.wave, Qt.LeftButton, pos=QPoint(round(self.wave.x(3.5)), knob.y()))
        self.assertAlmostEqual(self.wave.edit["fi"], 1.5, 1)
        self.page.step_back()
        self.assertEqual(self.wave.edit["fi"], 0.0)

    def test_plays_from_the_head(self):
        page, deck = self.page, self.page.player
        self.ends(2.0, 6.0)
        self.wave.set_head(4.0)
        page.toggle_play()
        self.assertTrue(deck.on)
        self.assertAlmostEqual(len(deck.line) / RATE, 2.0, 1)                 # от полоски до конца куска
        deck.at = 1000
        page.tick_play()
        self.assertAlmostEqual(self.wave.head, 5.0, 1)
        page.toggle_play()                                                    # пауза: полоска стоит, где остановили
        self.assertFalse(deck.on)
        self.assertAlmostEqual(self.wave.head, 5.0, 1)
        self.wave.set_head(1.0)                                               # снаружи: слышно выброшенное, потом кусок
        page.toggle_play()
        self.assertAlmostEqual(len(deck.line) / RATE, 5.0, 1)
        QTest.mouseClick(self.wave, Qt.LeftButton, pos=self.point(7.0))       # щёлкнули на ходу
        self.assertTrue(deck.on)
        self.assertAlmostEqual(len(deck.line) / RATE, 1.0, 1)
        deck.mediaStatusChanged.emit(QMediaPlayer.EndOfMedia)
        self.assertFalse(page.on_air)
        self.assertAlmostEqual(self.wave.head, 7.0, 1)                        # вернулась, откуда слушали

    def test_cut_is_skipped(self):
        page, deck = self.page, self.page.player
        self.ends(3.0, 5.0)
        page.mode.select("cut")
        self.wave.set_head(2.0)
        page.toggle_play()
        self.assertAlmostEqual(len(deck.line) / RATE, 4.0, 1)
        deck.at = 1500
        page.tick_play()
        self.assertAlmostEqual(self.wave.head, 5.5, 1)                        # вырезанное перескочили

    def test_changes_are_heard_at_once(self):
        page, deck = self.page, self.page.player
        page.toggle_play()
        deck.at = 2000
        page.tick_play()
        page.slid("vol", 50)
        self.assertEqual((deck.gain, page.on_air, deck.at), (.5, True, 2000))  # громкость — без перезапуска
        page.slid("speed", 125)
        self.wait(lambda: page.playing == page.heard() and not page.again.isActive() and not page.waiting)
        self.assertTrue(page.on_air)
        self.assertAlmostEqual(len(deck.line) / RATE, 6.0 / 1.25, 1)
        page.set_value("norm", True)
        self.wait(lambda: page.playing == page.heard() and not page.again.isActive() and not page.waiting)
        self.assertGreater(np.abs(deck.line[RATE:RATE * 2]).max(), 1000)

    def test_marks_and_loop(self):
        page, deck = self.page, self.page.player
        self.wave.set_head(2.5)
        QTest.keyClicks(page, "[")
        self.wave.set_head(6.5)
        app.sendEvent(page, QKeyEvent(QEvent.KeyPress, 0x042A, Qt.NoModifier, "ъ"))    # русская раскладка
        self.assertAlmostEqual(self.wave.edit["a"], 2.5, 1)
        self.assertAlmostEqual(self.wave.edit["b"], 6.5, 1)
        page.toggle_loop()
        page.toggle_play()
        deck.mediaStatusChanged.emit(QMediaPlayer.EndOfMedia)
        self.wait(lambda: abs(len(deck.line) / RATE - 4.0) < .1)
        self.assertTrue(page.on_air)

    def test_zoom(self):
        wave = self.wave
        at = QPointF(wave.x(3.0), 60)
        event = QWheelEvent(at, wave.mapToGlobal(at), QPoint(), QPoint(0, 360), Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
        app.sendEvent(wave, event)
        self.assertTrue(wave.zoomed())
        self.assertAlmostEqual(wave.value(at.x()), 3.0, 2)
        wave.head = 7.9
        wave.follow()
        self.assertTrue(wave.left <= 7.9 <= wave.right)
        QTest.mouseDClick(wave, Qt.LeftButton, pos=QPoint(200, 80))
        self.assertFalse(wave.zoomed())

    def test_nothing_overlaps(self):
        page = self.page
        for size in ((900, 640), (1100, 760), (1520, 960)):
            page.setGeometry(0, 0, *size)
            page.arrange()
            row = [i for i in (page.times["a"], page.mode, page.toggles, page.zoomer, page.times["b"]) if i.isVisibleTo(page)]
            foot = [page.listen, page.rides, page.format, page.dest, page.go_btn]
            for line in (row, foot):
                for one, two in zip(line, line[1:]):
                    self.assertLess(one.geometry().right() - 9, two.geometry().left() + 9, (size, one, two))
            self.assertGreater(page.wave.height(), 150)
            if os.environ.get("LOVI_SHOTS"):
                self.wave.edit.update(a=2.0, b=6.4, fi=1.0, fo=.6)
                self.wave.head = 3.3
                page.sync()
                page.grab().save(os.path.join(os.environ["LOVI_SHOTS"], f"trim-{size[0]}.png"))


if __name__ == "__main__":
    unittest.main()
