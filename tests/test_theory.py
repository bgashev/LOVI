"""Теория: смысл аккордов, голосоведение и то, что готовые ноты его соблюдают."""
import unittest

from lovi.analysis import model
from lovi.analysis.score import arrange, lead
from lovi.theory import meaning, voices
from test_score import result

C, AM, CM = meaning.Key(0), meaning.Key(9, True), meaning.Key(0, True)


class Meaning(unittest.TestCase):
    def roman(self, key, *args):
        return meaning.explain(*args[:2], key, *args[2:]).roman

    def test_own(self):
        self.assertEqual([self.roman(C, r, q) for r, q in ((0, ""), (2, "m"), (4, "m"), (5, ""), (7, "7"), (9, "m"), (11, "dim"))],
                         ["I", "ii", "iii", "IV", "V7", "vi", "vii°"])
        self.assertEqual([self.roman(CM, r, q) for r, q in ((0, "m"), (8, ""), (3, ""), (10, ""), (5, "m"), (7, "m"))],
                         ["i", "VI", "III", "VII", "iv", "v"])

    def test_harmonic_minor_dominant(self):
        found = meaning.explain(4, "7", AM, 9)
        self.assertEqual((found.roman, found.function, found.target), ("V7", "D", 9))
        self.assertEqual(meaning.explain(8, "dim7", AM).function, "D")

    def test_secondary_borrowed_neapolitan(self):
        self.assertEqual(self.roman(C, 9, "7", 2), "V7/ii")
        self.assertEqual(self.roman(C, 2, "", 7), "V/V")
        self.assertEqual(self.roman(C, 6, "dim7", 7), "vii°7/V")
        self.assertEqual((self.roman(C, 5, "m"), self.roman(C, 8, ""), self.roman(C, 10, "")), ("iv", "♭VI", "♭VII"))
        self.assertEqual(meaning.explain(5, "m", C).kind, "borrowed")
        self.assertEqual(self.roman(C, 1, ""), "♭II")

    def test_cadences(self):
        say = lambda key, one, two: meaning.cadence(meaning.explain(*one, key, two[0]), meaning.explain(*two, key))
        self.assertEqual(say(C, (7, "7"), (0, "")), "полная")
        self.assertEqual(say(C, (7, "7"), (9, "m")), "прерванная")
        self.assertEqual(say(C, (5, ""), (0, "")), "плагальная")
        self.assertEqual(say(C, (5, ""), (7, "")), "половинная")
        self.assertEqual(say(AM, (4, "7"), (9, "m")), "полная")

    def test_name_by_notes(self):
        for notes, want in (((60, 64, 67), (0, "", None)), ((64, 67, 72), (0, "", 4)), ((57, 60, 64, 67), (9, "m7", None)),
                            ((55, 59, 65), (7, "7", None)), ((60, 65, 67), (0, "sus4", None)), ((48, 55), (0, "5", None))):
            self.assertEqual(meaning.identify(notes), want)
        self.assertIsNone(meaning.identify((60, 61, 62)))

    def test_in_analysis(self):
        data = result([("Куплет", "A", "C A7 Dm G7 C")], key="C")
        self.assertEqual([model.degree(data, c)[0] for c in data["chords"]], ["I", "V7/ii", "ii", "V7", "I"])


class Voices(unittest.TestCase):
    def test_parallels(self):
        self.assertEqual(voices.parallel(67, 48, 69, 50), 7)
        self.assertEqual(voices.parallel(72, 48, 74, 50), 0)
        self.assertIsNone(voices.parallel(67, 48, 65, 50))      # навстречу
        self.assertIsNone(voices.parallel(67, 48, 67, 48))      # стоят на месте

    def test_leading_tone_and_seventh_resolve(self):
        items = [{"root": 7, "tones": (0, 4, 7, 10), "bass": 43, "lead": 11, "seventh": 5, "resolves": True},
                 {"root": 0, "tones": (0, 4, 7), "bass": 48}]
        one, two = voices.plan(items)
        self.assertIn(next(n for n in one if n % 12 == 11) + 1, two)

    def test_check_finds_mistakes(self):
        events = [(0, 4, 0, [67], False), (0, 4, 1, [48], False), (4, 8, 0, [69], False), (4, 8, 1, [50], False),
                  (8, 12, 0, [50, 72], False), (8, 12, 1, [55], False)]
        kinds = [i.kind for i in voices.check(events, [(0, {}), (4, {}), (8, {})], lambda t: t // 4, lambda t: t % 4)]
        for kind in ("parallel", "span", "clash"):
            self.assertIn(kind, kinds)

    def test_written_scores_are_clean(self):
        """Ни параллелей мелодии с басом, ни столкновений рук, ни растяжек — на всех уровнях."""
        for line, key in (("Cm Ab Eb Bb", "Eb"), ("C G Am F", "C"), ("C G Am Em F C F G", "C"), ("Am Dm E7 Am F Dm E7 Am", "C"),
                          ("Dm7 G7 Cmaj7 Am7", "C"), ("C G/B Am7 F C/E Dm7 G7 C", "C"), ("C E7 Am D7 G C7 F G7", "C"),
                          ("G C D G Em C D7 G", "G"), ("Bm G D A Bm Em F# Bm", "D")):
            song = [("Вступление", "A", line), ("Куплет 1", "B", line), ("Припев", "C", line), ("Куплет 2", "B", line),
                    ("Бридж", "D", line), ("Припев", "C", line), ("Финал", "E", line)]
            for level, flair in ((5, 1), (6, 1), (6, 2), (6, 3), (6, 4), (6, 5)):
                for bpm in (72, 118, 160):
                    with self.subTest(line=line, level=level, flair=flair, bpm=bpm):
                        score = arrange.arrange(result(song, bpm=bpm, key=key), level, flair=flair)
                        self.assertEqual([i for i in lead.review(score) if i.hard], [])


if __name__ == "__main__":
    unittest.main()
