"""Капсула: просмотр фото и плеер."""
import os
import subprocess
import tempfile
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QColor, QImage, QMouseEvent
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])


def wait(ready, seconds=5):
    end = time.monotonic() + seconds
    while time.monotonic() < end and not ready():
        app.processEvents()
        time.sleep(.003)
    return ready()


def mouse(widget, kind, x, y, buttons=Qt.LeftButton):
    button = Qt.NoButton if kind == QEvent.MouseMove else Qt.LeftButton
    point = QPointF(x, y)
    QApplication.sendEvent(widget, QMouseEvent(kind, point, widget.mapToGlobal(point), button, buttons,
                                               Qt.NoModifier))


def drag(widget, start, end, y, steps=8):
    mouse(widget, QEvent.MouseButtonPress, start, y)
    for i in range(1, steps + 1):
        time.sleep(.004)
        mouse(widget, QEvent.MouseMove, start + (end - start) * i / steps, y)
    mouse(widget, QEvent.MouseButtonRelease, end, y, Qt.NoButton)


class PhotoTest(unittest.TestCase):
    def setUp(self):
        from lovi.viewers.photo import Viewer
        self.folder = tempfile.mkdtemp()
        self.paths = []
        for i, colour in enumerate(("red", "green", "blue", "white")):
            image = QImage(2400, 1600, QImage.Format_RGB32)
            image.fill(QColor(colour))
            self.paths.append(os.path.join(self.folder, f"{i}.jpg"))
            image.save(self.paths[-1])
        self.view = Viewer()
        self.view.resize(900, 640)
        self.view.show()
        self.view.load(self.paths[1])
        self.assertTrue(wait(lambda: len(self.view.canvas.near) == 2 and all(self.view.canvas.near.values())))

    def tearDown(self):
        self.view.shutdown()
        self.view.close()

    def test_drag_brings_neighbour(self):
        canvas = self.view.canvas
        drag(canvas, 700, 200, 300)
        self.assertTrue(wait(lambda: self.view.path == self.paths[2] and not canvas.slide))
        self.assertEqual(canvas.image.pixelColor(5, 5).blue() > 200, True)

    def test_short_drag_returns(self):
        canvas = self.view.canvas
        mouse(canvas, QEvent.MouseButtonPress, 400, 300)
        mouse(canvas, QEvent.MouseMove, 360, 300)
        self.assertAlmostEqual(canvas.slide, -40)
        time.sleep(.12)         # остановились и отпустили: без броска
        mouse(canvas, QEvent.MouseButtonRelease, 360, 300, Qt.NoButton)
        self.assertTrue(wait(lambda: not canvas.slide))
        self.assertEqual(self.view.path, self.paths[1])

    def test_fast_presses_are_not_lost(self):
        self.view.step(1)
        self.view.step(1)
        self.assertTrue(wait(lambda: self.view.path == self.paths[3]))

    def test_zoomed_flies_and_stays_inside(self):
        canvas = self.view.canvas
        canvas.set_zoom(1.0, animate=False)
        drag(canvas, 300, 880, 300)
        self.assertTrue(wait(lambda: not canvas.clock.isActive()))
        limit = canvas.limits()[0]
        self.assertLessEqual(abs(canvas.center.x()), limit + 1)
        self.assertEqual(self.view.path, self.paths[1])

    def test_everything_leaves_together(self):
        self.view.fade(0.0)
        self.assertFalse(self.view.cap.isVisible())
        self.assertEqual((self.view.title.alpha, self.view.drops.alpha), (0.0, 0.0))
        self.view.fade(1.0)
        self.assertTrue(self.view.cap.isVisible())

    def test_small_copy_is_used_when_far(self):
        shot = self.view.canvas.shot
        self.assertIs(shot.level(1.0), shot.image)
        self.assertLess(shot.level(.3).width(), 1300)
        self.assertGreaterEqual(shot.level(.3).width(), 2400 * .3)

    def test_menu_has_lovi_tools(self):
        names = [entry[0] for entry in self.view.lovi_entries() if entry]
        self.assertIn("Удалить фон", names)
        self.assertIn("Править в Photo", names)


class PlayerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from lovi import engine
        cls.folder = tempfile.mkdtemp()
        cls.songs = [os.path.join(cls.folder, f"{n}.wav") for n in "abc"]
        cls.film = os.path.join(cls.folder, "z.mp4")
        for path in cls.songs:
            subprocess.run([engine.ffmpeg_path(), "-v", "error", "-f", "lavfi", "-i",
                            "sine=300:duration=4", "-af", "volume='if(lt(t,2),0.05,1)':eval=frame", path], check=True)
        subprocess.run([engine.ffmpeg_path(), "-v", "error", "-f", "lavfi", "-i",
                        "testsrc=320x180:duration=3", cls.film], check=True)

    def setUp(self):
        from lovi.viewers.player import Viewer
        self.view = Viewer()
        self.view.resize(960, 640)
        self.view.show()

    def tearDown(self):
        self.view.shutdown()
        self.view.close()

    def test_empty_has_no_capsule(self):
        self.assertFalse(any(deck.cap.isVisible() for deck in self.view.decks))

    def test_music_and_video_have_their_own_capsule(self):
        self.view.load(self.songs[0])
        shown = [deck.cap.isVisible() for deck in self.view.decks]
        self.assertEqual(shown, [True, False])
        self.assertIsNone(self.view.page)       # очередь сама не открывается
        self.view.load(self.film)
        self.assertEqual([deck.cap.isVisible() for deck in self.view.decks], [False, True])
        self.assertTrue(self.view.decks[1].cap.isWindow())
        self.view.hide()
        self.assertFalse(self.view.decks[1].cap.isVisible())

    def test_cover_swipe_changes_song(self):
        self.view.load(self.songs[0])
        drag(self.view.stage, 600, 200, 260)
        self.assertTrue(wait(lambda: self.view.path == self.songs[1]))

    def test_click_past_buttons_keeps_playing(self):
        self.view.load(self.songs[0])
        stage, state = self.view.stage, self.view.player.playbackState
        self.assertTrue(wait(lambda: state() == state().PlayingState))
        mouse(stage, QEvent.MouseButtonPress, 480, 260)
        mouse(stage, QEvent.MouseButtonRelease, 480, 260, Qt.NoButton)
        self.assertEqual(state(), state().PlayingState)      # музыку случайным нажатием не остановить

    def test_wave_follows_loudness(self):
        from lovi.viewers import peaks
        found = peaks.read(self.songs[0])
        self.assertEqual(len(found), peaks.COUNT)
        self.assertLess(max(found[:100]), min(found[150:]) / 3)
        self.assertEqual(peaks.read(self.film), [])     # без звука волны нет

    def test_volume_is_one_for_both(self):
        self.view.louder(-5)
        self.assertEqual(self.view.decks[0].volume.value(), self.view.decks[1].volume.value())


if __name__ == "__main__":
    unittest.main()
