"""Cut: задом наперёд, шумоподавление, лёгкий предпросмотр, HEVC / ProRes / GIF. Настоящий FFmpeg, крошечные ролики."""
import os
import subprocess
import tempfile
import time
import unittest

from PySide6.QtWidgets import QApplication

from lovi import convert
from lovi.editor import export, extra, media
from lovi.editor.model import Project

app = QApplication.instance() or QApplication([])


def make(folder, name, size="320x240", seconds=6):
    path = os.path.join(folder, name)
    subprocess.run([convert.tool(), "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s={size}:r=30:d={seconds}",
                    "-f", "lavfi", "-i", f"sine=d={seconds}", "-c:v", "libx264", "-preset", "ultrafast",
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", path], check=True)
    return path


def pixel(path, second):
    run = subprocess.run([convert.tool(), "-v", "error", "-ss", str(second), "-i", path, "-frames:v", "1", "-f",
                          "rawvideo", "-pix_fmt", "gray", "-vf", "scale=32:24", "-"], capture_output=True, check=True)
    return run.stdout


def apart(a, b):
    return sum(abs(x - y) for x, y in zip(a, b)) / len(a)


class Reverse(unittest.TestCase):
    def test_frames_go_backwards(self):
        with tempfile.TemporaryDirectory() as folder:
            source = make(folder, "a.mp4")
            back = extra.reverse(source, 0.0, 6.0, True, True, "", os.path.join(folder, "cache"))
            self.assertAlmostEqual(convert.probe(back)["duration"], 6.0, delta=.2)
            self.assertLess(apart(pixel(back, 0.5), pixel(source, 5.467)), apart(pixel(back, 0.5), pixel(source, .5)))

    def test_clip_and_back(self):
        project = Project("16:9")
        clip = project.add({"kind": "video", "path": "a.mp4", "length": 10.0, "width": 1, "height": 1, "sound": True},
                           src=2.0, dur=4.0)
        clip.keys = [[3.0, 0.0, 0.0, 1.0, 1.0]]
        project.reversed_clip(clip.id, "back.mp4", 4.0)
        self.assertEqual((clip.path, clip.src, clip.keys[0][0]), ("back.mp4", 0.0, 3.0))
        again = Project.from_json(project.to_json()).get(clip.id)
        self.assertEqual(again.rev["path"], "a.mp4")
        project.forward_clip(clip.id)
        self.assertEqual((clip.path, clip.src, clip.length, clip.keys[0][0], clip.rev), ("a.mp4", 2.0, 10.0, 3.0, {}))


class Export(unittest.TestCase):
    def test_new_formats_with_noise_removal(self):
        with tempfile.TemporaryDirectory() as folder:
            source = make(folder, "a.mp4", seconds=2)
            project = Project("16:9")
            clip = project.add(media.probe(source, folder))
            clip.denoise = .6
            for quality, name, codec in (("hevc", "h.mp4", "hevc"), ("prores", "p.mov", "prores"), ("gif", "g.gif", "gif")):
                out = export.render(project, os.path.join(folder, name), quality)
                report = subprocess.run([convert.tool(), "-hide_banner", "-i", out], capture_output=True).stderr.decode()
                self.assertIn(f"Video: {codec}", report, quality)


class Light(unittest.TestCase):
    def test_big_video_gets_small_copy(self):
        with tempfile.TemporaryDirectory() as folder:
            source = make(folder, "big.mp4", "2560x1440", 1)
            project = Project("16:9")
            clip = project.add(media.probe(source, folder))
            proxies = extra.Proxies(os.path.join(folder, "cache"))
            self.assertEqual(proxies.source(clip), clip.path)          # пока копии нет, показываем оригинал
            for _ in range(300):
                if proxies.made.get(clip.path):
                    break
                time.sleep(.1)
            small = proxies.source(clip)
            self.assertNotEqual(small, clip.path)
            self.assertEqual(media.probe(small, folder)["height"], 540)
            proxies.enabled = False
            self.assertEqual(proxies.source(clip), clip.path)


if __name__ == "__main__":
    unittest.main()
