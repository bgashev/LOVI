"""Разбор в отдельном процессе и лист нот при масштабе экрана больше 100 %."""
import os
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

import numpy as np

from lovi import toolwork
from lovi.analysis import apart, beatnet, chordnet


def song(folder, seconds=12):
    t = np.arange(44100 * seconds) / 44100
    tone = sum(np.sin(2 * np.pi * f * t) for f in (220.0, 261.63, 329.63)) * .12
    sound = (tone + np.sin(2 * np.pi * 110 * t) * np.exp(-(t % .5) * 18) * .4).astype(np.float32)
    path = os.path.join(folder, "песня.wav")
    apart.write_wav(np.stack([sound, sound]), path)
    return path


class Apart(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.temp.cleanup)

    def ask(self, path):
        return {"path": path, "bpm": 120.0, "wav": os.path.join(self.temp.name, "copy.wav")}

    def test_reads_song_in_other_process(self):
        steps = []
        ask = self.ask(song(self.temp.name))
        with mock.patch.dict(os.environ, HTTPS_PROXY="http://127.0.0.1:9"):     # без скачивания нейросетей
            result, audio = apart.run("read", ask, progress=lambda share, line: steps.append(line))
        self.assertAlmostEqual(float(result["bpm"]["val"]), 120, delta=2)
        self.assertEqual(audio.shape, (2, 44100 * 12))
        self.assertGreater(os.path.getsize(ask["wav"]), 44100 * 12 * 4)
        self.assertIn("Подбираем аккорды", steps)

    def test_problem_comes_back_as_words(self):
        with self.assertRaises(toolwork.Failed) as caught:
            apart.run("read", self.ask(os.path.join(self.temp.name, "нет.mp3")))
        self.assertIn("нет звука", str(caught.exception))

    def test_cancel_lets_go_at_once(self):
        began = time.monotonic()
        with self.assertRaises(toolwork.Cancelled):
            apart.run("read", self.ask(song(self.temp.name)), cancelled=lambda: True)
        self.assertLess(time.monotonic() - began, 2)
        for _ in range(150):
            if not apart.live:
                break
            time.sleep(.1)
        self.assertFalse(apart.live)

    def test_silent_child_means_unavailable(self):
        with mock.patch.object(apart, "command", lambda *_: [sys.executable, "-c", "pass"]):
            with self.assertRaises(apart.Unavailable):
                apart.run("read", self.ask("x"))


SHEET = """
import os, sys
sys.path[:0] = [{root!r}, os.path.join({root!r}, "tests")]
import test_notes_screen as t
from lovi.analysis import scoreview as v
from lovi.analysis.score import engrave
made = v.build(t.sonata(), 1, engrave.Options())
s = v.Sheets()
s.resize(1800, 900)
s.show_pages(made["pages"], engrave.Options(), made["timing"])
image, ratio = s.grab().toImage(), s.devicePixelRatioF()
_, first = s.route.bars[0]
box = s.shown(0, first)
y = [int((box.y() + box.height() * i / 60) * ratio) for i in range(61)]
def dark(x):
    return sum(image.pixelColor(int(x * ratio) + d, n).lightness() < 140 for n in y for d in (-1, 0, 1))
print(ratio, dark(box.right()), dark(box.right() + 12))
"""


class Sheet(unittest.TestCase):
    def test_bar_line_is_where_playhead_thinks(self):
        env = dict(os.environ, QT_SCALE_FACTOR="1.25", QT_QPA_PLATFORM="offscreen")
        run = subprocess.run([sys.executable, "-c", SHEET.format(root=ROOT)], env=env, capture_output=True, text=True)
        ratio, line, beside = map(float, run.stdout.split()[-3:])
        self.assertEqual(ratio, 1.25)
        self.assertGreater(line, beside * 1.4)       # рядом только нотные линейки


if __name__ == "__main__":
    unittest.main()
