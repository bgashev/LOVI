"""Анализ звука: движок на синтезированном треке с известным ответом, правка и выгрузка."""
import os
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from lovi.analysis import engine, model

RATE = 44100
PARTS = (("Am", 92, 4, "Am F C E Am F Dm E"), ("D", 92, 4, "D A Bm G D G A D"))


def song():
    rng = np.random.default_rng(1)
    pieces, truth, at = [], [], 0.0
    for _, bpm, meter, chords in PARTS:
        for name in chords.split():
            beat = 60 / bpm
            n = int(meter * beat * RATE)
            t = np.arange(n) / RATE
            root = 48 + "C D EF G A B".index(name[0])
            out = sum(np.sin(2 * np.pi * 440 * 2 ** ((root + i - 69) / 12) * t)
                      for i in (0, 3 if name.endswith("m") else 4, 7, 12)) * .08
            for k in range(meter):
                i = int(k * beat * RATE)
                x = t[:n - i]
                if k in (0, 2):
                    low = 440 * 2 ** ((root - 12 - 69) / 12)
                    out[i:] += np.sin(2 * np.pi * low * x) * np.exp(-x * 3) * (.3 if k == 0 else .2)
                out[i:] += rng.uniform(-1, 1, len(x)) * np.exp(-x * 60) * .08
            pieces.append(out)
            truth.append((at, at + n / RATE, name))
            at += n / RATE
    mono = np.concatenate(pieces).astype(np.float32)
    return np.stack([mono, mono]), truth


class Engine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audio, cls.truth = song()
        cls.result = model.prepare(engine.analyze(cls.audio))

    def test_tempo_and_tuning(self):
        self.assertIn(self.result["bpm"]["val"], ("92", "91", "93"))
        self.assertAlmostEqual(self.result["a4"]["val"], 440, delta=2)

    def test_chords(self):
        good = 0
        for start, end, name in self.truth:
            middle = (start + end) / 2
            good += any(c["start"] <= middle < c["end"] and c["val"] == name for c in self.result["chords"])
        self.assertGreaterEqual(good, len(self.truth) - 2)

    def test_modulation_found(self):
        keys = [p["val"] for p in self.result["parts"]]
        self.assertEqual(keys[-1], "D", keys)
        self.assertGreater(len(keys), 1)

    def test_lanes_cover_track_without_gaps(self):
        for name in model.LISTS:
            items = self.result[name]
            for a, b in zip(items, items[1:]):
                self.assertAlmostEqual(a["end"], b["start"], places=2, msg=name)
            self.assertAlmostEqual(items[-1]["end"], self.result["duration"], places=2)

    def test_edit_move_revert(self):
        item = self.result["chords"][2]
        start, value = item["start"], item["val"]
        self.assertTrue(model.nudge(self.result, item, 1))
        model.edit(item, "g7")
        self.assertEqual((item["val"], item["st"]), ("G7", "ok"))
        self.assertEqual(self.result["chords"][1]["end"], item["start"])
        model.revert(self.result, item)
        self.assertEqual((item["start"], item["val"]), (start, value))

    def test_export_and_session(self):
        data = model.midi(self.result)
        self.assertEqual(data[:4], b"MThd")
        self.assertEqual(int.from_bytes(data[18:22], "big"), len(data) - 22)
        self.assertIn("МОДУЛЯЦИИ", model.report(self.result, "проба.wav"))
        with tempfile.TemporaryDirectory() as folder:
            target = os.path.join(folder, "a", "x.json")
            model.save(target, self.result)
            self.assertEqual(model.load(target)["chords"], self.result["chords"])

    def test_silence_and_short(self):
        for audio in (np.zeros((2, RATE * 20), np.float32), self.audio[:, :RATE * 3]):
            with self.assertRaises(engine.TooShort):
                engine.analyze(audio)

    def test_noise_is_not_pretended_to_be_music(self):
        noise = np.random.default_rng(2).uniform(-.3, .3, (2, RATE * 20)).astype(np.float32)
        result = engine.analyze(noise)
        self.assertEqual({p["st"] for p in result["parts"]}, {"none"})
        self.assertEqual({c["st"] for c in result["chords"]}, {"none"})

    def test_values(self):
        self.assertTrue(model.valid("chord", "bbm7"))
        self.assertFalse(model.valid("part", "C7"))
        self.assertFalse(model.valid("bpm", "abc"))
        self.assertTrue(model.valid("meter", "7/8"))


if __name__ == "__main__":
    unittest.main()
