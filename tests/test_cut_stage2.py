import os
import subprocess
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QColor, QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from lovi import convert  # noqa: E402
from lovi.editor import export, media, view  # noqa: E402
from lovi.editor.model import BLENDS, Project, transfer  # noqa: E402

APP = QApplication.instance() or QApplication([])


def flat(folder, name, colour):
    image = QImage(320, 180, QImage.Format_RGB32)
    image.fill(QColor(colour))
    path = os.path.join(folder, name)
    image.save(path)
    return {"path": path, "kind": "image", "length": 0.0, "width": 320, "height": 180, "sound": False}


def pixel(video, folder):
    shot = os.path.join(folder, "shot.png")
    subprocess.run([convert.tool(), "-v", "error", "-y", "-i", video, "-frames:v", "1", shot], check=True)
    image = QImage(shot)
    c = image.pixelColor(image.width() // 2, image.height() // 2)
    return c.red(), c.green(), c.blue()


def expected(mode):
    base = QImage(1, 1, QImage.Format_RGB32)
    base.fill(QColor("#B43C64"))
    p = QPainter(base)
    p.setCompositionMode(view.MODES[mode])
    p.fillRect(0, 0, 1, 1, QColor("#5AC832"))
    p.end()
    c = base.pixelColor(0, 0)
    return c.red(), c.green(), c.blue()


class Blend(unittest.TestCase):
    def test_ready_video_matches_the_window(self):
        for key, *_ in BLENDS[1:]:
            with self.subTest(key):
                folder = tempfile.mkdtemp()
                p = Project()
                p.fmt = "16:9"
                p.add(flat(folder, "a.png", "#B43C64"), "main", dur=.5)
                top = p.add(flat(folder, "b.png", "#5AC832"), "over", at=0.0, dur=.5)
                top.blend = key
                out = os.path.join(folder, "out.mp4")
                export.render(p, out)
                for got, want in zip(pixel(out, folder), expected(key)):
                    self.assertLess(abs(got - want), 22, f"{key}: {pixel(out, folder)} вместо {expected(key)}")


class Carry(unittest.TestCase):
    def test_settings_move_between_clips(self):
        folder = tempfile.mkdtemp()
        p = Project()
        a = p.add(flat(folder, "a.png", "#000000"), "main", dur=1)
        b = p.add(flat(folder, "b.png", "#000000"), "main", dur=1)
        a.bright, a.blend, a.grade = 1.3, "screen", {}
        self.assertTrue(transfer(a, b))
        self.assertEqual((b.bright, b.blend, b.path != a.path), (1.3, "screen", True))
        self.assertEqual(Project.from_json(p.to_json()).clips[1].blend, "screen")


class Sound(unittest.TestCase):
    def test_voice_and_loudness_run_in_ffmpeg(self):
        clip = Project().add({"path": "a.wav", "kind": "audio", "length": 3.0, "width": 0, "height": 0, "sound": True}, "sound", dur=2.0)
        clip.loud = clip.voice = True
        clip.denoise = .5
        chain = export._sound(clip, 2.0, 48000)
        self.assertLess(chain.index("loudnorm"), chain.index("volume="))
        subprocess.run([convert.tool(), "-v", "error", "-f", "lavfi", "-i", "sine=f=300:d=3", "-af", chain, "-f", "null", "-"], check=True)
