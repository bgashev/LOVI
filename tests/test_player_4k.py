"""Плеер показывает видео, которое видеокарта не умеет (4K в AV1): кадры идут через FFmpeg."""
import os
import subprocess
import tempfile
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from lovi import engine
from lovi.viewers import bridge
from lovi.viewers.player import Viewer

APP = QApplication.instance() or QApplication([])
HDR = """  Duration: 01:02:03.50, start: 0.0
  Stream #0:0[0x1](und): Video: av1 (libdav1d) (Main) (av01 / 0x31307661), yuv420p10le(tv, bt2020nc/bt2020/smpte2084, progressive), 3840x2160 [SAR 1:1 DAR 16:9], 18000 kb/s, 59.94 fps, 60 tbr, 90k tbn (default)
      displaymatrix: rotation of -90.00 degrees
  Stream #0:1[0x2](und): Audio: aac (LC), 48000 Hz, stereo, fltp, 128 kb/s"""


def wait(ready, seconds=12):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        APP.processEvents()
        if ready():
            return True
        time.sleep(.003)
    return False


class Facts(unittest.TestCase):
    def test_reads_report(self):
        got = bridge.facts(HDR)
        self.assertEqual((got["codec"], got["wide"], got["high"], got["fps"]), ("av1", 2160, 3840, 59.94))
        self.assertEqual((got["space"], got["curve"], got["sound"], got["length"]), ("bt2020nc", "smpte2084", True, 3723.5))
        self.assertIsNone(bridge.facts("Stream #0:0: Audio: mp3"))

    def test_size_follows_screen(self):
        film = {"wide": 3840, "high": 2160, "fps": 30.0}
        self.assertEqual(bridge.fit(film, 1500), (1504, 844))
        self.assertEqual(bridge.fit(film, 9000), (2560, 1440))
        self.assertEqual(bridge.fit({**film, "fps": 60.0}, 9000), (1920, 1080))
        self.assertEqual(bridge.fit({"wide": 640, "high": 360, "fps": 25}, 3000), (640, 360))


class Film(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.mkdtemp()
        cls.loud, cls.mute = (os.path.join(cls.folder, n) for n in ("a.mp4", "b.mp4"))
        ran = subprocess.run([engine.ffmpeg_path(), "-v", "error", "-y", "-f", "lavfi", "-i",
                              "color=red:s=1280x720:r=25:d=3,format=yuv420p[a];color=blue:s=1280x720:r=25:d=3,"
                              "format=yuv420p[b];[a][b]concat", "-f", "lavfi", "-i", "sine=300:duration=6",
                              "-c:v", "libsvtav1", "-preset", "12", "-g", "25", "-c:a", "aac", cls.loud],
                             capture_output=True)
        if ran.returncode:
            raise unittest.SkipTest("в этом FFmpeg нет кодировщика AV1")
        subprocess.run([engine.ffmpeg_path(), "-v", "error", "-y", "-i", cls.loud, "-an", "-c", "copy", cls.mute], check=True)

    def setUp(self):
        Viewer.blind.clear()
        self.view = Viewer()
        self.view.resize(960, 640)
        self.view.show()

    def tearDown(self):
        self.view.shutdown()
        self.view.close()

    def colour(self):
        frame = self.view.sink_now().videoFrame()
        if not frame.isValid():
            return ""
        shade = frame.toImage().pixelColor(200, 200)
        return "red" if shade.red() > 150 else "blue" if shade.blue() > 150 else "?"

    def skip_if_card_knows(self):
        if not wait(lambda: self.view.bridge.on, 6) and self.colour():
            self.skipTest("эта видеокарта знает AV1")

    def check(self, path):
        view = self.view
        view.load(path)
        self.skip_if_card_knows()
        self.assertTrue(view.bridge.on)
        self.assertTrue(wait(lambda: self.colour() == "red"))
        self.assertAlmostEqual(view.player.duration(), 6000, delta=150)
        view.seek_share(.75)
        self.assertTrue(wait(lambda: self.colour() == "blue", 5))
        view.seek_share(.1)
        self.assertTrue(wait(lambda: self.colour() == "red", 5))
        view.player.pause()
        view.seek_share(.8)                         # на паузе картинка тоже меняется
        self.assertTrue(wait(lambda: self.colour() == "blue", 5))

    def test_with_sound(self):
        self.check(self.loud)

    def test_without_sound(self):
        self.check(self.mute)

    def test_picture_keeps_step_with_sound(self):
        view = self.view
        view.load(self.loud)
        self.skip_if_card_knows()
        self.assertTrue(wait(lambda: view.bridge.shown > .5))
        gaps = []
        wait(lambda: gaps.append(abs(view.bridge.shown - view.player.position() / 1000)) or view.bridge.shown > 3, 6)
        self.assertLess(sorted(gaps)[int(len(gaps) * .9)], .12)

    def test_next_film_is_ordinary_again(self):
        plain = os.path.join(self.folder, "c.mp4")
        subprocess.run([engine.ffmpeg_path(), "-v", "error", "-y", "-f", "lavfi", "-i",
                        "color=blue:s=320x240:d=3", plain], check=True)
        self.view.load(plain)
        self.assertTrue(wait(lambda: self.colour() == "blue"))
        self.view.load(self.loud)       # после обычного фильма тоже распознаёт немую картинку
        self.skip_if_card_knows()
        self.assertTrue(self.view.bridge.on)
        self.view.load(plain)
        self.assertFalse(self.view.bridge.on)
        self.assertTrue(wait(lambda: self.colour() == "blue"))
        self.assertFalse(wait(lambda: self.view.bridge.on, 1.5))

    def test_canvas_and_window_size(self):
        self.view.load(self.loud)
        self.skip_if_card_knows()
        self.view.set_look("light", 120)
        self.assertIs(self.view.bridge.sink, self.view.canvas.sink)
        self.assertTrue(wait(lambda: self.view.canvas.sink.videoFrame().isValid()))


if __name__ == "__main__":
    unittest.main()
