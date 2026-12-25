"""«Слои» в инструментах: сцена идёт за работой, сходится на готовое и сама уходит; отмена и быстрая работа её не ломают."""
import sys
import time
import types
import unittest
from unittest import mock

from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QImage, QPixmap
from PySide6.QtWidgets import QApplication, QWidget

from lovi import convertlayers, layershow, sand, voicelayers

app = QApplication.instance() or QApplication(sys.argv[:1])


def picture():
    image = QImage(400, 300, QImage.Format_RGB32)
    image.fill(QColor("#88AACC"))
    return image


class Moving(unittest.TestCase):
    """На серверах Windows и Mac анимации выключены в системе, а здесь проверяем именно их."""

    def setUp(self):
        patch = mock.patch.object(layershow, "reduced_motion", lambda: False)
        patch.start()
        self.addCleanup(patch.stop)


class Scene(Moving):
    def setUp(self):
        super().setUp()
        self.room = QWidget()
        self.room.resize(800, 600)
        self.room.show()
        self.show_ = layershow.Show(self.room)
        self.show_.resize(800, 600)
        self.over = []
        self.show_.over.connect(lambda: self.over.append(1))

    def go(self, seconds):
        for _ in range(int(seconds * 30)):
            if not self.show_.playing:
                return
            self.show_.last = time.monotonic() - 1 / 30
            self.show_.beat()
            self.show_.grab()

    def begin(self, **more):
        self.assertTrue(self.show_.start(picture(), QRectF(100, 100, 400, 300), **more))

    def test_follows_the_work_and_leaves(self):
        self.begin(middle=lambda: layershow.sketch(picture()), top=picture(), rows="down", base=lambda: layershow.blurred(picture()))
        self.show_.push(.5)
        self.go(4)
        self.assertAlmostEqual(self.show_.share, .5, delta=.03)
        self.assertTrue(self.show_.finish(picture(), True, QRectF(0, 0, 400, 300), picture()))
        self.go(4)
        self.assertEqual((self.over, self.show_.playing, self.show_.isVisible()), ([1], False, False))

    def test_very_fast_work_still_plays_to_the_end(self):
        self.begin()
        self.show_.finish()
        self.go(1)
        self.assertTrue(self.show_.playing)
        self.go(4)
        self.assertEqual(self.over, [1])

    def test_stopped(self):
        self.begin()
        self.go(1)
        self.show_.stop()
        self.go(1.2)
        self.assertFalse(self.show_.playing)
        self.assertFalse(self.show_.finish())

    def test_broken_layer_is_skipped(self):
        def broken():
            raise ValueError("нет слоя")
        self.begin(top=broken)
        self.go(2.5)
        self.assertTrue(self.show_.playing)

    def test_no_motion_no_scene(self):
        with mock.patch.object(layershow, "reduced_motion", lambda: True):
            self.assertFalse(self.show_.start(picture(), QRectF(0, 0, 10, 10)))
        self.assertFalse(self.show_.playing)


class Voice(unittest.TestCase):
    def test_light_waits_while_the_net_downloads(self):
        room = voicelayers.VoiceLayers(None)
        room.resize(900, 600)
        room.begin([.2, .8, .4] * 40)
        room.report(.7, "Качаю нейросеть · 40 МБ")
        self.assertEqual(room.scene.goal, 0)
        room.report(.4, "Быстро · 2 из 9")
        self.assertAlmostEqual(room.scene.goal, .4)
        room.end()
        self.assertFalse(room.isVisible() or room.scene.playing)


class Converting(Moving):
    def test_two_files_and_the_result(self):
        stage = convertlayers.Stage(None)
        stage.resize(1100, 740)
        units = [sand.Unit("img", "JPG", "a.jpg", "WEBP", "a.webp", ""), sand.Unit("vid", "MP4", "b.mp4", "GIF", "b.gif", "")]
        item = types.SimpleNamespace(sheet=picture(), thumb=None, path="", duration=0)
        stage.start(units, "Рядом", [item, item])
        stage.timer.stop()
        seen = set()
        units[0].state = "run"
        for n in range(30 * 16):
            t = n / 30
            units[0].state = "done" if t > .4 else "run"
            units[1].state = "done" if t > 8 else "run" if t > .5 else "wait"
            stage.advance(1 / 30)
            stage.show_.clock.stop()
            if stage.show_.playing:
                seen.add(stage.now)
                self.assertLess(stage.since(), 0)           # итог не выходит поверх слоёв
                stage.show_.last = time.monotonic() - 1 / 30
                stage.show_.beat()
            if n % 15 == 0:
                stage.render(QPixmap(1100, 740))
            if stage.report is not None:
                break
        self.assertEqual(seen, {0, 1})
        self.assertIsNotNone(stage.report)
        stage.reset()
        self.assertFalse(stage.show_.playing)


if __name__ == "__main__":
    unittest.main()
