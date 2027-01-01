"""Cut, волна 2: громкость по ключам, корректирующий слой, озвучка. Всё проверяется на настоящем FFmpeg."""
import os
import subprocess
import tempfile
import unittest
import wave

import numpy as np

from lovi import convert
from lovi.editor import export, media
from lovi.editor.model import Project


def run(*args):
    subprocess.run([convert.tool(), "-v", "error", "-y", *args], check=True)


class Wave2(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.video = os.path.join(self.home, "v.mp4")
        run("-f", "lavfi", "-i", "color=c=0x808080:s=320x180:r=30:d=4", "-f", "lavfi", "-i", "sine=f=440:d=4",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", self.video)
        self.project = Project("16:9")
        self.clip = self.project.add(media.probe(self.video, self.home))

    def test_level_follows_keys(self):
        clip = self.clip
        clip.set_vkey(0.0)[1] = 1.0
        clip.set_vkey(2.0)[1] = 0.0
        self.assertAlmostEqual(clip.level(1.0), .5, 2)
        self.assertAlmostEqual(clip.level(3.5), 0.0, 2)
        clip.set_volume(2.0, .5)
        self.assertAlmostEqual(clip.level(2.0), .5, 2)
        right = self.project.split(clip.id, 1.0)
        self.assertAlmostEqual(right.level(1.0), .75, 2)            # разрезали: громкость осталась на тех же местах
        again = Project.from_json(self.project.to_json())
        self.assertEqual(again.clips[0].vkeys, clip.vkeys)
        clip.clear_vkeys(0.0)
        self.assertEqual((clip.vkeys, clip.volume), ([], 1.0))

    def test_keys_are_heard_in_the_file(self):
        self.clip.set_vkey(0.0)[1] = 1.0
        self.clip.set_vkey(1.5)[1] = 1.0
        self.clip.set_vkey(2.0)[1] = 0.0
        out, sound = os.path.join(self.home, "out.mp4"), os.path.join(self.home, "out.wav")
        export.render(self.project, out)
        run("-i", out, "-ac", "1", "-ar", "8000", sound)
        with wave.open(sound) as file:
            line = np.frombuffer(file.readframes(file.getnframes()), np.int16).astype(float)
        loud, quiet = np.abs(line[4000:8000]).mean(), np.abs(line[-8000:-4000]).mean()
        self.assertGreater(loud, 500)
        self.assertLess(quiet, loud * .05)

    def test_adjustment_layer_paints_only_its_time(self):
        layer = self.project.adjust(1.0, 1.0)
        self.assertEqual((layer.kind, layer.track, layer.start, layer.dur), ("adjust", "over", 1.0, 1.0))
        layer.bright = 1.5
        self.assertEqual(self.project.missing(), [])
        self.assertEqual(Project.from_json(self.project.to_json()).clips[-1].kind, "adjust")
        out = os.path.join(self.home, "out.mp4")
        export.render(self.project, out)

        def tone(t):
            raw = subprocess.run([convert.tool(), "-v", "error", "-ss", str(t), "-i", out, "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True, check=True).stdout
            return np.frombuffer(raw, np.uint8).mean()
        self.assertAlmostEqual(tone(.5), 128, delta=6)
        self.assertAlmostEqual(tone(1.5), 192, delta=8)
        self.assertAlmostEqual(tone(2.6), 128, delta=6)


if __name__ == "__main__":
    unittest.main()
