"""«Аккомпанемент»: такты заполнены целиком, руки не сталкиваются, разделы звучат по-разному."""
import unittest

from lovi.analysis.score import arrange, musicxml
from test_score import result


class Accompaniment(unittest.TestCase):
    def check(self, score):
        for m in score.measures:
            total = m.beats * arrange.BEAT
            for line in (m.left, m.right):
                self.assertEqual(sum(n.length for n in line), total, f"такт {m.number}")
                at = 0
                for n in line:
                    self.assertEqual(n.start, at)
                    at += n.length
            low = [p[0] for n in m.right for p in n.pitches]
            high = [p[0] for n in m.left for p in n.pitches]
            if low and high:
                self.assertLess(max(high), max(low), f"такт {m.number}")

    def test_bars_are_full_on_any_tempo_and_meter(self):
        song = [("Вступление", "A", "C G Am F"), ("Куплет 1", "B", "C G/B Am7 Fmaj7 Dm G C/E B"),
                ("Припев", "C", "Ab Eb Bb Cm Ab Eb Bb Cm"), ("Куплет 2", "B", "Cm Ab Eb Bb"),
                ("Бридж", "D", "Fm G Cm Bb"), ("Финал", "E", "Cm Ab Eb Bb")]
        for bpm in (68, 120, 172):
            for beats in (3, 4):
                for flair in (1, 2, 3, 4, 5):
                    with self.subTest(bpm=bpm, beats=beats, flair=flair):
                        score = arrange.arrange(result(song, bpm=bpm, key="C", size=beats), 6, flair=flair)
                        self.check(score)
                        self.assertTrue(musicxml.write(score))

    def test_nothing_outside_key_and_chord(self):
        song = [("Куплет", "A", "C Am F G"), ("Припев", "B", "F G Em Am"), ("Бридж", "C", "Dm G C C")]
        white = {0, 2, 4, 5, 7, 9, 11}
        for flair in (1, 2, 3):                 # с четвёртой гармония уже наша: доминанта к припеву, минорная IV
            for m in arrange.arrange(result(song, bpm=96, key="C"), 6, flair=flair).measures:
                for line in (m.left, m.right):
                    self.assertLessEqual({p[0] % 12 for n in line for p in n.pitches}, white)

    def test_flairs_differ(self):
        song = [("Куплет", "A", "C G Am F"), ("Припев", "B", "C G Am F")]
        sizes = [sum(len(n.pitches) for m in arrange.arrange(result(song, bpm=100, key="C"), 6, flair=f).measures
                     for n in m.right + m.left) for f in (1, 2, 3, 4, 5)]
        self.assertEqual(len(set(sizes)), 5)

    def test_no_triplet_like_rhythm(self):
        """Группы по три шестнадцатых на слух — триоли: их быть не должно."""
        song = [("Куплет", "A", "C G Am F"), ("Припев", "B", "C G Am F"), ("Бридж", "C", "F G Am G")]
        for flair in (1, 2, 3, 4, 5):
            for m in arrange.arrange(result(song, bpm=92, key="C"), 6, flair=flair).measures:
                self.assertNotIn(3, {n.length for n in m.left + m.right})

    def test_dynamics(self):
        song = [("Вступление", "A", "C G Am F"), ("Куплет", "B", "C G Am F"), ("Припев", "C", "C G Am F"),
                ("Финал", "D", "C G Am C")]
        for flair in (1, 2, 3, 4, 5):
            m = arrange.arrange(result(song, bpm=92, key="C"), 6, flair=flair).measures
            loud = [sum(n.velocity for n in bar.right) / len(bar.right) for bar in m]
            part = [sum(loud[k:k + 4]) / 4 for k in (0, 4, 8, 12)]
            self.assertLess(part[0], part[1])
            self.assertLess(part[1] + .1, part[2])
            self.assertLess(part[3], part[1])
            self.assertTrue(m[0].dynamic and m[8].dynamic)

    def test_verse_and_chorus_differ(self):
        song = [("Куплет", "A", "C G Am F"), ("Припев", "B", "C G Am F")]
        m = arrange.arrange(result(song, bpm=100, key="C"), 6).measures
        shape = lambda bar: ([n.length for n in bar.left], [n.length for n in bar.right])
        self.assertNotEqual(shape(m[0]), shape(m[4]))


if __name__ == "__main__":
    unittest.main()
