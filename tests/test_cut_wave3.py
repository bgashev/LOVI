"""Cut, волна 3: хромакей и маски. Всё проверяется на настоящем FFmpeg."""
import os
import subprocess
import tempfile
import unittest

import numpy as np
from PySide6.QtGui import QColor, QImage

from lovi import convert
from lovi.editor import export, matte, media
from lovi.editor.model import Clip, Project


def run(*args):
    subprocess.run([convert.tool(), "-v", "error", "-y", *args], check=True)


def flat(colour, wide=40, high=20):
    image = QImage(wide, high, QImage.Format_ARGB32)
    image.fill(QColor(colour))
    return image


def clip(**more):
    return Clip(1, "main", "x", "video", 0.0, 1.0, **more)


class Wave3(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()

    def video(self, name, source):
        path = os.path.join(self.home, name)
        run("-f", "lavfi", "-i", source, "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", path)
        return media.probe(path, self.home)

    def test_key_removes_only_the_backdrop(self):
        keyed = clip(key=dict(matte.KEY))
        self.assertLess(matte.apply(flat("#00b140"), keyed).pixelColor(5, 5).alpha(), 5)
        for colour in ("#c83030", "#e0b090", "#ffffff", "#101010"):
            self.assertGreater(matte.apply(flat(colour), keyed).pixelColor(5, 5).alpha(), 250, colour)
        self.assertEqual(matte.backdrop(flat("#0047bb")), "#0047BB")
        self.assertEqual(matte.backdrop(flat("#c83030")), matte.KEY["color"])

    def test_mask_shape_and_invert(self):
        mask = dict(matte.MASK, soft=0.0)
        shown = matte.apply(flat("#ffffff", 100, 100), clip(mask=mask))
        self.assertEqual((shown.pixelColor(50, 50).alpha(), shown.pixelColor(2, 2).alpha()), (255, 0))
        shown = matte.apply(flat("#ffffff", 100, 100), clip(mask=dict(mask, invert=True)))
        self.assertEqual((shown.pixelColor(50, 50).alpha(), shown.pixelColor(2, 2).alpha()), (0, 255))

    def test_saved_project_keeps_and_cleans(self):
        project = Project("16:9")
        made = project.add(self.video("a.mp4", "color=c=gray:s=160x90:d=1"))
        made.key, made.mask = dict(matte.KEY), dict(matte.MASK, w=.4)
        back = Project.from_json(project.to_json()).clips[0]
        self.assertEqual((back.key, back.mask), (made.key, made.mask))
        made.key, made.mask = {"color": "мусор", "amount": 50}, {"shape": "звезда"}
        back = Project.from_json(project.to_json()).clips[0]
        self.assertEqual((back.key["color"], back.key["amount"], back.mask["shape"]), (matte.KEY["color"], 1, "ellipse"))

    def pixel(self, path, x, y):
        raw = subprocess.run([convert.tool(), "-v", "error", "-ss", "0.5", "-i", path, "-frames:v", "1", "-vf", "scale=320:180", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
        return np.frombuffer(raw, np.uint8).reshape(180, 320, 3)[y, x].astype(int)

    def test_green_screen_over_video_in_the_file(self):
        project = Project("16:9")
        project.add(self.video("back.mp4", "color=c=0x2030c0:s=320x180:r=30:d=1"))
        top = project.add(self.video("green.mp4", "color=c=0x00b140:s=320x180:r=30:d=1,drawbox=x=120:y=60:w=80:h=60:color=0xd02020:t=fill"), "over")
        top.key, top.scale = dict(matte.KEY), 1.0
        out = os.path.join(self.home, "out.mp4")
        export.render(project, out)
        corner, middle = self.pixel(out, 20, 20), self.pixel(out, 160, 90)
        self.assertGreater(corner[2], 150)          # сквозь зелёный виден синий фон
        self.assertLess(corner[1], 90)
        self.assertGreater(middle[0], 150)          # красный предмет остался

    def test_mask_on_main_track_in_the_file(self):
        project = Project("16:9")
        made = project.add(self.video("white.mp4", "color=c=white:s=320x180:r=30:d=1"))
        made.mask = dict(matte.MASK, soft=0.0)
        out = os.path.join(self.home, "out.mp4")
        export.render(project, out)
        self.assertLess(self.pixel(out, 8, 8).max(), 30)
        self.assertGreater(self.pixel(out, 160, 90).min(), 220)


if __name__ == "__main__":
    unittest.main()
