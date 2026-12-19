import time
import unittest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest
from tests.test_audiolab import Page as Base, spin


class Smooth(Base):
    def test_loop_clears(self):
        p = self.page
        p.loop, p.looping = (1.0, 2.0), True
        p.deselect()
        self.assertIsNone(p.loop)
        p.loop, p.looping = (1.0, 2.0), True
        QTest.mouseClick(p.timeline, Qt.LeftButton, Qt.NoModifier, QPointF(600, 30).toPoint())
        self.assertIsNone(p.loop)
        p.loop, p.looping = (1.0, 2.0), True
        QTest.mouseClick(p.timeline, Qt.LeftButton, Qt.NoModifier, QPointF(600, 300).toPoint())
        self.assertIsNone(p.loop)

    def test_baked_cache(self):
        line = self.page.timeline
        line.grab()
        self.assertTrue(line.baked)
        n = len(line.baked)
        line.grab()
        self.assertEqual(len(line.baked), n)

    def test_playhead_clock(self):
        p = self.page
        p.anchor(1.0)
        a = time.perf_counter()
        spin(.05)
        self.assertLess(time.perf_counter() - a, 1)


if __name__ == "__main__":
    unittest.main()


class Marks(Base):
    def test_marker_flow(self):
        p = self.page
        p.playhead = 1.5
        p.add_marker()
        p.add_marker()                       # дубль на том же месте не создаётся
        self.assertEqual(len(p.project.markers), 1)
        p.playhead = 0.0
        p.jump_marker(1)
        self.assertAlmostEqual(p.playhead, 1.5, 2)
        p.undo()
        self.assertEqual(len(p.project.markers), 0)
        p.redo()
        p.timeline.grab()


class Click(Base):
    def test_clicks_track_and_toggle(self):
        from lovi.audiolab import clicks, core
        x = clicks.track(core.RATE * 3, 120)
        self.assertEqual(x.shape[0], core.RATE * 3)
        self.assertGreater(float(abs(x[:2000]).max()), .3)                     # первая доля
        spots = [i for i in range(0, len(x), 100) if abs(x[i:i + 100]).max() > .05]
        self.assertGreater(len(spots), 3)
        self.assertGreater(float(abs(x[:4000]).max()), float(abs(x[core.RATE // 2:core.RATE // 2 + 4000]).max()))
        p = self.page
        p.transport("click")
        self.assertTrue(p.metronome)
        p.transport("click")
        self.assertFalse(p.metronome)

    def test_count_in_before_record(self):
        p = self.page
        p.transport("click")
        p.project.bpm = 240
        p.transport("rec")                       # метроном включён: сначала предсчёт
        self.assertIsNotNone(p.counting)
        self.assertIsNone(p.recorder)
        p.transport("rec")                       # повторное R отменяет
        self.assertIsNone(p.counting)
        self.assertFalse(p.counted)


class Tools(Base):
    def test_pauses_and_noise(self):
        import numpy as np
        from lovi.audiolab import core
        p = self.page
        p.box.say = lambda *a, **k: None
        t = p.project.tracks[0]
        c = t["clips"][0]
        audio = p.project.sources[c["source"]].copy()
        audio[:, core.RATE:int(1.8 * core.RATE)] = 0           # тишина посреди клипа
        c["source"] = p.project.add_source(audio, "с паузой")
        p.chosen_clips = {c["id"]}
        p.remove_pauses()
        self.assertGreaterEqual(len(t["clips"]), 2)
        p.chosen_clips = {t["clips"][0]["id"]}
        before = t["clips"][0]["source"]
        p.denoise()
        self.assertNotEqual(t["clips"][0]["source"], before)
        p.undo()


class Stereo(Base):
    def test_stereo_lanes(self):
        import numpy as np
        from lovi.audiolab import core
        p = self.page
        c = p.project.tracks[0]["clips"][0]
        self.assertFalse(p.project.is_stereo(c["source"]))          # тон одинаковый в обоих каналах
        audio = p.project.sources[c["source"]].copy()
        audio[1] *= .3
        c["source"] = p.project.add_source(audio, "стерео")
        self.assertTrue(p.project.is_stereo(c["source"]))
        p.timeline.baked.clear()
        p.timeline.grab()
        self.assertTrue(p.timeline.baked)
        self.assertEqual(p.project.peaks(c["source"], 0, 1, 10, 0).shape, (10, 2))
