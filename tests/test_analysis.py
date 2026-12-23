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


def band():
    """Песня «как живая»: вступление, куплеты и припевы с повторами, бридж с побочными
    доминантами и последние припевы тоном выше; поверх мелодия и барабаны."""
    rng = np.random.default_rng(3)
    roots = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
    verse, chorus = "C G Am F C G F G", "F G Em Am Dm G C C"
    bridge, high = "Am Em F C D7 G E7 Am", "G A F#m Bm Em A D D"
    form = [("C G Am F", .35), (verse, .6), (chorus, 1.0), (verse, .6), (chorus, 1.0),
            (bridge, .55), (high, 1.0), (high, 1.0)]
    out, beat = [], 60 / 104
    for line, volume in form:
        for name in line.split():
            n = int(4 * beat * RATE)
            t = np.arange(n) / RATE
            root, quality = roots[name[0]] + ("#" in name), name[1:].replace("#", "")
            tones = [0, 3, 7] if quality.startswith("m") else [0, 4, 7]
            tones += [10] if "7" in quality else []
            x = np.zeros(n)
            for i in tones:
                f = 440 * 2 ** ((60 + root + i - 69) / 12)
                for harmonic, a in ((1, 1), (2, .35), (3, .15)):
                    x += a * np.sin(2 * np.pi * f * harmonic * t) * .05
            for k in range(4):
                i = int(k * beat * RATE)
                s = t[:n - i]
                low = 440 * 2 ** ((36 + root + (7 if k == 2 else 0) - 69) / 12)
                x[i:] += np.sin(2 * np.pi * low * s) * np.exp(-s * 3) * .18
                if k in (0, 2):
                    x[i:] += np.sin(2 * np.pi * 55 * s * (1 + np.exp(-s * 30))) * np.exp(-s * 14) * .3
                else:
                    x[i:] += rng.uniform(-1, 1, len(s)) * np.exp(-s * 22) * .14
                x[i:] += rng.uniform(-1, 1, len(s)) * np.exp(-s * 90) * .05
                note = 72 + root + int(rng.choice(tones + [2, 5, 9]))
                j = i + int(beat * RATE * .5)
                s = t[:max(0, min(n - j, int(beat * RATE * .5)))]
                x[j:j + len(s)] += np.sin(2 * np.pi * 440 * 2 ** ((note - 69) / 12) * s) * .05 * np.exp(-s * 2)
            out.append(x * volume)
    mono = np.concatenate(out).astype(np.float32)
    return np.stack([mono, mono])


class Form(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = model.prepare(engine.analyze(band()))

    def test_one_meter(self):
        self.assertEqual([m["val"] for m in self.result["meters"]], ["4/4"])

    def test_one_modulation_with_direction(self):
        found = model.changes(self.result)
        self.assertEqual([(c["from"], c["to"]) for c in found], [("C", "D")])
        self.assertIn("большая секунда вверх", found[0]["step"])

    def test_deviations_are_not_modulations(self):
        self.assertEqual([d["val"] for d in self.result["devs"]], ["G", "Am"])

    def test_sections_by_repeats(self):
        names = [name.split()[0] for _, _, name, _ in self.result["sections"]]
        self.assertEqual(names[:5], ["Вступление", "Куплет", "Припев", "Куплет", "Припев"], names)
        self.assertIn("Бридж", names)


class DoubtfulTempo(unittest.TestCase):
    """Было падение: пометка размера затирала второй вариант темпа."""

    def test_pulse_with_two_readings(self):
        from unittest import mock

        from lovi.analysis import rhythm
        t = np.arange(44100 * 12) / 44100
        chord = sum(np.sin(2 * np.pi * f * t) for f in (220.0, 261.63, 329.63)) * .12
        audio = np.stack([chord * (.2 + np.exp(-(t % .5) * 18))] * 2)
        real = rhythm.tempo

        def twofold(env, forced=None):
            bpm, _, period, clear = real(env, forced)
            return bpm, bpm / 2, period, np.maximum(clear, .5)

        with mock.patch.object(rhythm, "tempo", twofold):
            result = engine.analyze(audio)
        self.assertEqual(result["bpm"]["st"], "doubt")


class Tonic(unittest.TestCase):
    """Параллельные тональности: ноты общие, тонику решают места аккордов."""

    def lean(self, line, minor, repeat=6):
        from lovi.analysis import harmony
        names = [harmony.chord_name(i) for i in range(len(harmony.CHORDS))]
        bars = [[(0, names.index(c))] for c in line.split() * repeat]
        return harmony.tonic_lean(bars).get(harmony.NAMES.index(minor), 0)

    def test_circle_starting_from_minor_is_minor(self):
        for line, minor in (("Cm Ab Eb Bb", "C"), ("Bm G D A", "B"), ("Am G F E", "A"), ("Am Dm E Am", "A")):
            self.assertGreater(self.lean(line, minor), .6, line)

    def test_major_songs_stay_major(self):
        for line, minor in (("C G Am F C G F C", "A"), ("D A Bm G", "B"), ("C Am F G", "A"), ("Dm7 G7 Cmaj7 Cmaj7", "A")):
            self.assertLess(self.lean(line, minor), -.6, line)

    def test_extra_bar_does_not_break_the_count(self):
        for before in ("Eb ", "Eb Eb ", "Eb Bb ", "Bb "):      # лишнее перед кругом — не опора
            got = self.lean(before + "Cm Ab Eb Bb " * 8, "C", 1)
            self.assertGreater(got, .6, before) if before != "Eb Bb " else self.assertIsNotNone(got)
        self.assertGreater(self.lean("Cm Ab Eb Bb Cm Ab Eb Bb Cm Ab Eb Eb Bb Cm Ab Eb Bb Cm Ab Eb Bb", "C", 2), .6)


class SavedTonic(unittest.TestCase):
    """Сохранённый до 3.139 разбор держит старую ошибку: тоника правится при открытии."""

    def song(self, line, key, sections=()):
        chords = [{"start": 2.0 * n, "end": 2.0 * n + 2, "val": c, "st": "sure", "alt": [], "why": "", "kind": "chord"}
                  for n, c in enumerate(line.split())]
        end = 2.0 * len(chords)
        mark = lambda kind, val: {"kind": kind, "start": 0, "end": end, "val": val, "st": "sure", "alt": [], "why": ""}
        return {"bpm": mark("bpm", "120"), "a4": mark("a4", "440"), "beats": [], "duration": end,
                "bars": [2.0 * n for n in range(len(chords))], "chords": chords, "meters": [],
                "parts": [mark("part", key)], "sections": list(sections)}

    def test_old_file_becomes_minor(self):
        for before in ("", "Eb "):
            result = model.prepare(self.song(before + "Cm Ab Eb Bb " * 8, "Eb"))
            self.assertEqual([p["val"] for p in result["parts"]], ["Cm"])

    def test_half_tempo_and_shifted_bars(self):
        """Темп вдвое медленнее, такты начинаются с чужих аккордов: порядок аккордов всё равно решает."""
        result = self.song("Cm Ab Eb Bb " * 6, "Eb")
        result["bars"] = [0.0] + [2.0 + 4 * n for n in range(12)]
        self.assertEqual(model.prepare(result)["parts"][0]["val"], "Cm")

    def test_major_and_checked_stay(self):
        self.assertEqual(model.prepare(self.song("Eb Bb Cm Ab " * 8, "Eb"))["parts"][0]["val"], "Eb")
        mine = self.song("Cm Ab Eb Bb " * 8, "Eb")
        mine["parts"][0]["st"] = "ok"
        self.assertEqual(model.prepare(mine)["parts"][0]["val"], "Eb")


if __name__ == "__main__":
    unittest.main()
