"""LOVI Audio Editor: проект, клипы, эффекты через FFmpeg, сведение, отмена, экспорт."""
import os
import tempfile
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PySide6.QtWidgets import QApplication, QWidget

app = QApplication.instance() or QApplication([])

from lovi.audiolab import core  # noqa: E402


def tone(seconds=1.0, freq=440.0, level=.3):
    t = np.linspace(0, seconds, int(core.RATE * seconds), dtype=np.float32, endpoint=False)
    wave = (np.sin(2 * np.pi * freq * t) * level).astype(np.float32)
    return np.stack([wave, wave])


def spin(seconds=.05):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(.01)


class Core(unittest.TestCase):
    def setUp(self):
        self.project = core.Project()
        self.source = self.project.add_source(tone(2.0), "тон")
        self.project.tracks[0]["clips"].append(core.clip(self.source, 0.5, 2.0, "тон"))
        self.project.master = []

    def test_mix_places_clip(self):
        mix = self.project.mix()
        self.assertLess(abs(mix[:, :int(.4 * core.RATE)]).max(), 1e-6)
        self.assertGreater(abs(mix[:, int(1 * core.RATE)]).max(), 0)

    def test_split_and_fades(self):
        clip = self.project.tracks[0]["clips"][0]
        twin = self.project.split(clip["id"], 1.5)
        self.assertAlmostEqual(clip["length"] + twin["length"], 2.0)
        clip["fade_in"] = .5
        audio = self.project.clip_audio(clip)
        self.assertLess(abs(audio[:, :50]).max(), .01)

    def test_mute_solo_volume(self):
        second = core.track("Б", 1)
        second["clips"].append(core.clip(self.source, 0, 2.0))
        self.project.tracks.append(second)
        second["solo"] = True
        solo = self.project.mix()
        self.assertGreater(abs(solo[:, :int(.4 * core.RATE)]).max(), 0)
        second["solo"] = False
        self.project.tracks[0]["mute"] = True
        second["volume"] = -60
        self.assertLess(abs(self.project.mix()).max(), .01)

    def test_every_effect_runs(self):
        for kind in core.EFFECTS:
            self.project.tracks[0]["fx"] = [{"kind": kind, "params": core.default_params(kind), "on": True}]
            mix = self.project.mix()
            self.assertTrue(np.isfinite(mix).all(), kind)
            self.assertGreater(abs(mix).max(), 0, kind)

    def test_pitch_keeps_length(self):
        self.project.tracks[0]["fx"] = [{"kind": "pitch", "params": {"semitones": 5}, "on": True}]
        plain = core.Project()
        plain.master = []
        key = plain.add_source(tone(2.0), "тон")
        plain.tracks[0]["clips"].append(core.clip(key, .5, 2.0))
        self.assertAlmostEqual(self.project.mix().shape[1] / core.RATE, plain.mix().shape[1] / core.RATE + 2, delta=.2)

    def test_write_and_read(self):
        path = os.path.join(tempfile.mkdtemp(), "a.wav")
        core.write(self.project.mix(), path)
        self.assertGreater(core.read(path).shape[1], core.RATE * 2)


class Host:
    settings = {}


class Box(QWidget):
    def __init__(self):
        super().__init__()
        self.host = Host()
        self.said = []

    def say(self, text):
        self.said.append(text)

    def back(self, *_):
        pass

    def send(self, *_):
        pass


class Page(unittest.TestCase):
    def setUp(self):
        from lovi.audiolab.page import AudioPage
        self.folder = tempfile.mkdtemp()
        self.path = os.path.join(self.folder, "Голос.wav")
        core.write(tone(3.0, 220), self.path)
        self.box = Box()
        self.box.resize(1366, 820)
        self.page = AudioPage(self.box)
        self.page.setGeometry(0, 0, 1366, 820)
        self.box.show()
        self.page.show()
        self.page.add([self.path])
        for _ in range(300):
            spin(.02)
            if not self.page.loader.running and self.page.project.tracks[0]["clips"]:
                break

    def tearDown(self):
        self.page.stop()
        self.box.close()

    def test_import_split_undo(self):
        clips = self.page.project.tracks[0]["clips"]
        self.assertEqual(len(clips), 1)
        self.page.chosen_clips = {clips[0]["id"]}
        self.page.split_at(1.0)
        self.assertEqual(len(self.page.project.tracks[0]["clips"]), 2)
        self.page.undo()
        self.assertEqual(len(self.page.project.tracks[0]["clips"]), 1)
        self.page.redo()
        self.assertEqual(len(self.page.project.tracks[0]["clips"]), 2)

    def test_preset_and_panels(self):
        self.page.apply_preset("podcast")
        self.assertGreater(len(self.page.project.tracks[0]["fx"]), 3)
        for key in ("clip", "track", "voice", "master"):
            self.page.inspector_tab(key)
            spin(.02)
        self.page.set_view("mix")
        spin(.02)
        self.page.set_view("edit")

    def test_render_for_playback(self):
        self.page.rerender()
        for _ in range(400):
            spin(.02)
            if not self.page.work.running:
                break
        self.assertTrue(os.path.exists(self.page.render_file))


if __name__ == "__main__":
    unittest.main()
