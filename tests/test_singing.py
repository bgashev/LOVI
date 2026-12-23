"""Мелодия голоса: своя высота и начало нот на синтезированном пении с известными нотами."""
import unittest

import numpy as np

from lovi.analysis import singing, transcribe

RATE = 22050
TUNE = ((60, .5), (58, .25), (60, .25), (63, .5), (63, .4), (65, 1.0), (63, .3), (60, .3), (58, .6), (60, 1.2))


def sing(tune, vibrato=.4, noise=.004):
    out, truth, at = [np.zeros(RATE // 4)], [], .25
    for midi, length in tune:
        t = np.arange(int(length * RATE)) / RATE
        bend = -1.2 * np.exp(-t / .025) + vibrato * np.sin(2 * np.pi * 5.5 * t) * np.clip((t - .2) / .2, 0, 1)
        phase = np.cumsum(440 * 2 ** ((midi + bend - 69) / 12)) / RATE
        wave = sum(np.sin(2 * np.pi * h * phase) / h ** 1.2 for h in range(1, 14))
        wave *= np.minimum(1, t / .03) * np.minimum(1, (length - t) / .06)
        out.append(wave)
        truth.append((at, at + length, midi))
        at += len(t) / RATE
    x = np.concatenate([*out, np.zeros(RATE // 2)])
    x = x / np.abs(x).max() * .5 + np.random.default_rng(1).normal(0, noise, len(x))
    return x.astype(np.float32), truth


class Singing(unittest.TestCase):
    def test_tune_is_heard_note_by_note(self):
        x, truth = sing(TUNE)
        found = singing.notes(x)
        self.assertEqual([n[2] for n in found], [n[2] for n in truth])
        for mine, real in zip(found, truth):
            self.assertLess(abs(mine[0] - real[0]), .07)

    def test_silence_and_noise_are_not_singing(self):
        self.assertEqual(singing.notes(np.zeros(RATE * 2, np.float32)), [])
        noise = np.random.default_rng(2).normal(0, .1, RATE * 3).astype(np.float32)
        self.assertLessEqual(len(singing.notes(noise)), 1)

    def test_short_slip_goes_home_but_long_foreign_note_stays(self):
        own = np.array([p in singing.SCALE[True] for p in range(12)])
        pitch = np.full(200, 57.0)
        slip = singing.foreign([[0, 50, 58, .8], [50, 60, 57, .5], [60, 110, 58, .8]], pitch, lambda t: own)
        self.assertEqual({n[2] for n in slip}, {58})
        self.assertEqual(singing.foreign([[0, 60, 57, .8]], pitch, lambda t: own)[0][2], 57)

    def test_leading_tone_needs_its_chord(self):
        part = [{"start": 0, "end": 60, "val": "Cm"}]
        for chord, own in (("Bb", False), ("G7", True)):
            known = transcribe.guide({"parts": part, "chords": [{"start": 5, "end": 7, "val": chord}]})
            self.assertEqual(bool(transcribe.ladder(known)(10)[11]), own)

    def test_old_ears_are_asked_again(self):
        self.assertFalse(transcribe.ready({"heard": {"voice": [[0, 1, 60, 1]], "back": []}}, "fast"))
        self.assertTrue(transcribe.ready({"heard": {"voice": [[0, 1, 60, 1]], "back": [], "ear": 2}}, "fast"))
        self.assertTrue(transcribe.ready({"heard": {"voice": [], "back": [[0, 1, 60, 1]]}}, "fast"))


if __name__ == "__main__":
    unittest.main()
