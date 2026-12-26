"""Стили аккомпанемента: в каждом такты полные, руки удобны, гармония одета по жанру."""
import os
import unittest

from lovi.analysis.score import arrange, musicxml, piano, styles
from lovi.llm import notesjob
from test_score import result

SONG = [("Вступление", "A", "C G Am F"), ("Куплет 1", "B", "C G/B Am7 Fmaj7 Dm G C/E B"),
        ("Припев", "C", "Ab Eb Bb Cm Ab Eb G Cm"), ("Куплет 2", "B", "Cm Ab Eb Bb"),
        ("Бридж", "D", "Fm G Cm Bb"), ("Финал", "E", "Cm Ab Eb Bb")]


def write(style, flair=3, bpm=120, size=4, song=SONG, key="C"):
    return arrange.arrange(result(song, bpm=bpm, key=key, size=size), 6, flair=flair, style=style)


def names(score):
    return [chord.name(m.signs, m.minor) for m in score.measures for _, chord in m.symbols]


class Styles(unittest.TestCase):
    def test_every_bar_is_playable(self):
        for style in styles.NAMES:
            for bpm in (68, 120, 172):
                for size in (3, 4):
                    for flair in (1, 2, 3, 4, 5):
                        with self.subTest(style=style, bpm=bpm, size=size, flair=flair):
                            score = write(style, flair, bpm, size)
                            self.assertTrue(musicxml.write(score))
                            for m in score.measures:
                                self.bar(m)

    def bar(self, m):
        for line, reach in ((m.left, 16), (m.right, 12)):
            at = 0
            for n in line:
                self.assertEqual(n.start, at)
                self.assertNotEqual(n.length, 3)          # похоже на триоль
                at += n.length
                if n.pitches:
                    low, high = min(n.pitches)[0], max(n.pitches)[0]
                    self.assertLessEqual(high - low, reach)
                    self.assertTrue(31 <= low and high <= 93)
            self.assertEqual(at, m.beats * 4)
        for t in range(m.beats * 4):
            left, right = ([p[0] for n in line if n.start <= t < n.start + n.length for p in n.pitches]
                           for line in (m.left, m.right))
            if left and right:
                self.assertLess(max(left), min(right))

    def test_harmony_is_dressed(self):
        song = [("Куплет", "A", "C Am F G C C C C")]
        self.assertEqual(names(write("jazz", 2, song=song))[:4], ["Cmaj7", "Am7", "Fmaj7", "G7"])
        self.assertEqual(names(write("jazz", 3, song=song))[3:5], ["Dm7", "G7"])       # оборот ii–V
        self.assertEqual(names(write("rock", 3, song=[("Куплет", "A", "Cmaj7 Am7 Fadd9 G")]))[:4], ["C", "Am", "F", "G"])
        self.assertIn("Gsus4", names(write("classic", 4, song=song)))
        pop = names(write("pop", 3, song=song))
        self.assertEqual([n for n in pop if "/" not in n][:4], ["C", "Am", "F", "G"])                 # аккорды песни на месте
        self.assertIn("C/B", pop)                                                                     # и бас между ними идёт

    def test_minor_two_five(self):
        score = write("jazz", 3, song=[("Куплет", "A", "Cm Fm G7 Cm Cm")], key="Cm")
        self.assertEqual(names(score)[2:4], ["Dm7b5", "G7"])

    def test_swing_and_pedal(self):
        self.assertTrue(write("jazz", bpm=130).swing)
        self.assertFalse(write("jazz", bpm=66).swing)            # баллада
        self.assertFalse(write("bossa").swing)
        self.assertEqual(write("jazz").hall, 1)
        chorus = write("jazz", 3, bpm=130).measures[12]
        self.assertEqual([n.length for n in chorus.left], [4, 4, 4, 4])      # шагающий бас
        self.assertFalse(chorus.pedal)

    def test_editor_swings_too(self):
        from lovi.notation import model, sound
        made = write("jazz", 5, bpm=120)
        score = model.from_arranged(made)
        clock = sound.Clock(score)
        self.assertAlmostEqual(clock.length, sum(m.beats for m in made.measures) / 2 + 1.6, places=3)      # фермата в конце
        self.assertAlmostEqual(clock.second(model.Q // 2), .5 * 2 / 3, places=3)
        self.assertEqual(clock.tick(.5 * 2 / 3), model.Q // 2)

    def test_words_in_chat(self):
        for words, style in (("сделай ноты в джазе", "jazz"), ("ноты в стиле босса-нова", "bossa"),
                             ("напиши ноты этой песни в классическом стиле", "classic"), ("ноты в лоу-фай", "lofi"),
                             ("рок ноты", "rock"), ("ноты на урок", "pop"), ("сделай ноты", "pop")):
            pick = notesjob.asked(words)
            self.assertEqual(pick["style"], style, words)
        self.assertEqual(notesjob.title(notesjob.asked("сделай ноты в джазе")), "Ноты: Аккомпанемент, джаз")

    def test_sounds(self):
        out = os.environ.get("LOVI_SHOTS")
        if not out:
            self.skipTest("звук пишется только по просьбе")
        from lovi import voice
        for style in styles.NAMES:
            audio, _ = piano.render(write(style, 4, 104, song=SONG[:3]), live=False)
            voice.write_audio(audio, os.path.join(out, f"{style}.mp3"), "mp3")


if __name__ == "__main__":
    unittest.main()
