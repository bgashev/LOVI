"""Сканер нот: такт складывается арифметикой — триоли без цифры, чужой голос, сшитый стан, бегунок вперёд."""
import os
import types
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np

from lovi.notation.paper import forward
from lovi.omr.reader import front, square
from lovi.omr.reader.vocab import TUPLETS
from lovi.omr.reader.write import Event, _duration


def note(x, typ="eighth", dots=0, tup=.6, voice=1, step="C", stem="", **more):
    odds = np.full(len(TUPLETS), .01)
    odds[TUPLETS.index("3/2")], odds[0] = tup, 1 - tup
    dist = {"tup": odds, "beat": np.full(16, 1 / 16), "frac": np.full(48, 1 / 48)}
    return Event(x=x, kind="note", typ=typ, dots=dots, voice=voice, step=step, stem=stem, dist=dist, onset=0.0, onset_p=1.0, **more)


class Rhythm(unittest.TestCase):
    def test_triplets_without_a_number(self):
        line = [note(n * 30) for n in range(12)]
        self.assertTrue(square.regroup(line, 4, _duration))
        self.assertEqual({e.tup for e in line}, {"3/2"})
        self.assertAlmostEqual(line[-1].onset, 11 / 3)

    def test_triplet_is_not_invented(self):
        line = [note(n * 30, "16th", tup=.01) for n in range(8)]
        self.assertFalse(square.regroup(line, 1.5, _duration))
        self.assertEqual({e.tup for e in line}, {"none"})

    def test_note_returns_to_its_voice(self):
        # целая и половинка рядом: половинку сеть отдала голосу целой
        line = [note(0, "whole", tup=.01, voice=2), note(16, "half", tup=.01, voice=2, step="B", stem="down"),
                note(160, "half", tup=.01, voice=1, step="A", stem="down")]
        self.assertTrue(square.settle(line, 4, 10, _duration))
        self.assertNotEqual(line[0].voice, line[1].voice)
        self.assertEqual(line[1].voice, line[2].voice)
        self.assertEqual([e.onset for e in line], [0, 0, 2])

    def test_chord_torn_between_voices(self):
        line = [note(0, "whole", tup=.01)]
        for n, voice in enumerate((1, 2, 1, 2)):
            line += [note(20 + n * 80, "quarter", tup=.01, voice=voice, step="E"), note(21 + n * 80, "quarter", tup=.01, voice=2, step="G", chord=True)]
        self.assertTrue(square.settle(line, 4, 10, _duration))
        self.assertEqual(len({e.voice for e in line[1:]}), 1)

    def test_halves_of_a_bent_staff_are_one(self):
        half = lambda y, x0, x1: front.Staff(bars=[], sp=12.0, y0=y - 24, y1=y + 24, x0=x0, x1=x1)
        made = front.single([half(1632, 753, 1415), half(1636, 184, 791), half(1782, 768, 1426), half(1787, 188, 763)], [])
        self.assertEqual([(round(s.x0), round(s.x1)) for s in made], [(184, 1415), (188, 1426)])

    def test_playhead_never_goes_back(self):
        made = forward([(0, 10), (10, 90), (20, 30), (30, 40), (40, 50), (50, 100)])
        self.assertEqual(made, [(0, 10), (20, 30), (30, 40), (40, 50), (50, 100)])


if __name__ == "__main__":
    unittest.main()
