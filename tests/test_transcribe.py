"""Ноты «по записи»: разбор находок нейросети и запись партитуры. Нейросети не запускаем."""
import unittest

import numpy as np

from lovi.analysis import notenet
from lovi.analysis.score import arrange, musicxml
from tests.test_score import result


class Notes(unittest.TestCase):
    def test_one_held_note(self):
        frames, onsets = np.zeros((200, 88)), np.zeros((200, 88))
        frames[20:80, 39] = .9
        onsets[20, 39] = .9
        self.assertEqual(notenet.notes(frames, onsets)[0][:3], (20, 80, 60))

    def test_windows_cover_the_sound(self):
        class Silent:
            def run(self, names, feed):
                return [np.zeros((1, 172, 88), np.float32) for _ in names]

        frames, _ = notenet.activations(np.zeros(notenet.RATE * 7), Silent())
        self.assertAlmostEqual(len(frames) * notenet.HOP / notenet.RATE, 7, delta=.15)


class Record(unittest.TestCase):
    def setUp(self):
        self.result = result([("Куплет", "A", "C G Am F")], bpm=120, key="C")
        start = self.result["bars"][0]
        sung = [[start + i * .5, start + i * .5 + .48, m, .8] for i, m in enumerate((72, 76, 79, 76))]
        sung.append([start + 2.0, start + 2.1, 73, .3])        # чужая короткая нота
        low = [[start + i * 2.0, start + i * 2.0 + 1.9, m, .8] for i, m in enumerate((36, 43, 45, 41))]
        self.result["heard"] = {"voice": sung, "back": low}
        self.score = arrange.arrange(self.result, 4)

    def test_bars_are_full_and_hands_fit(self):
        for m in self.score.measures:
            for hand in (m.right, m.left):
                self.assertEqual(sum(n.length for n in hand), m.beats * 4, m.number)
                for n in hand:
                    if n.pitches:
                        highs = [p[0] for p in n.pitches]
                        self.assertLessEqual(max(highs) - min(highs), 12)

    def test_melody_is_kept_and_noise_dropped(self):
        first = [max(p[0] for p in n.pitches) for n in self.score.measures[0].right if n.pitches]
        self.assertEqual(first, [72, 76, 79, 76])
        every = {p[0] for m in self.score.measures for n in m.right for p in n.pitches}
        self.assertNotIn(73, every)

    def test_written_out(self):
        self.assertIn("<measure", musicxml.write(self.score))


class ChordsLevel(unittest.TestCase):
    """Режим нот «Аккорды»: октава слева, аккорд справа."""

    def result(self):
        mark = lambda a, b, val: {"start": a, "end": b, "val": val, "st": "sure"}
        beats = [i * .5 for i in range(16)]
        return {"bpm": {"val": "120"}, "size": 4, "duration": 8.0, "beats": beats,
                "bars": beats[::4], "parts": [mark(0, 8, "C")],
                "chords": [mark(0, 2, "C"), mark(2, 4, "Am"), mark(4, 6, "F"), mark(6, 8, "G7")],
                "meters": [], "sections": []}

    def test_octave_and_chord(self):
        from lovi.analysis.score import arrange, musicxml
        score = arrange.arrange(self.result(), 5, repeat=True)
        first = score.measures[0]
        self.assertEqual(len(first.left), 1)
        low, high = [p[0] for p in first.left[0].pitches]
        self.assertEqual(high - low, 12)
        self.assertEqual([len(n.pitches) for n in first.right], [3, 3, 3, 3])
        self.assertEqual(first.pedal, [0])
        self.assertTrue(score.hall)
        self.assertIn("<measure", musicxml.write(score))

    def test_hold_without_pedal(self):
        from lovi.analysis.score import arrange
        score = arrange.arrange(self.result(), 5, repeat=False, pedal=False)
        self.assertEqual(len(score.measures[0].right), 1)
        self.assertEqual(score.measures[0].pedal, [])
        self.assertFalse(score.hall)


if __name__ == "__main__":
    unittest.main()
