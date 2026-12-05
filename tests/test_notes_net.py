"""Transkun: свой спектр и разбор оценок; «подробная» запись нот. Без самих нейросетей."""
import unittest

import numpy as np

from lovi.analysis import pianonet, transcribe
from lovi.analysis.score import arrange, detail, musicxml
from lovi.analysis.score.harmony import Bar, Chord


class Piano(unittest.TestCase):
    def test_features_shape_and_silence(self):
        out = pianonet.features(np.zeros((2, 44100), np.float32))
        self.assertEqual(out.shape, (1, 45, 229, 6))
        self.assertAlmostEqual(float(np.abs(out).max()), 0, places=5)

    def test_viterbi_picks_the_scored_interval(self):
        score = np.full((8, 8, 2), -1, np.float32)
        score[5, 2, 0] = 4.0                       # конец 5, начало 2, первая дорожка
        self.assertEqual(pianonet.viterbi(score, [0, 0]), [[(2, 5)], []])

    def test_two_networks_keep_notes_apart(self):
        self.assertNotEqual(transcribe.slot("fast"), transcribe.slot("piano"))


class Detail(unittest.TestCase):
    def setUp(self):
        c = Chord(0, "")
        self.bars = [Bar(0.0, 2.4, [c] * 4, [1] * 4)]
        self.beats = [0.0, .6, 1.2, 1.8]

    def written(self, notes):
        measure = arrange.Measure(1, 4, 0, False)
        detail.write([measure], self.bars, {"back": notes}, self.beats)
        for hand in (measure.right, measure.left):
            at = 0
            for note in hand:
                self.assertEqual(note.start, at)
                at += note.length
            self.assertEqual(at, 48)
        return measure

    def test_triplets_sixteenths_and_hands(self):
        notes = [[i * .2, i * .2 + .2, 72 + i, .8] for i in range(3)]
        notes += [[.6 + i * .15, .75 + i * .15, 72, .8] for i in range(4)]
        notes += [[0.0, 2.4, 40, .7]]
        measure = self.written(notes)
        self.assertEqual([(n.start, n.length, n.triplet) for n in measure.right[:3]],
                         [(0, 4, True), (4, 4, True), (8, 4, True)])
        self.assertEqual([n.length for n in measure.right[3:7]], [3, 3, 3, 3])
        self.assertEqual(measure.left[0].pitches[0][0], 40)
        score = arrange.Score(4, 100, 4, [measure], unit=detail.TICKS)
        xml = musicxml.write(score)
        self.assertIn("<divisions>12</divisions>", xml)
        self.assertEqual(xml.count("<tuplet "), 2)

    def test_hand_keeps_to_five_notes(self):
        notes = [[0.0, .6, m, .5] for m in range(60, 90, 3)]
        measure = self.written(notes)
        for note in measure.right + measure.left:
            self.assertLessEqual(len(note.pitches), detail.FINGERS)


if __name__ == "__main__":
    unittest.main()
