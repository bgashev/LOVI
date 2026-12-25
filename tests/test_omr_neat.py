"""Сканер нот: после чтения партитура записана грамотно, два голоса со словами не теряются."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from lovi.notation import mei
from lovi.notation.model import Q, Event, Score, spell
from lovi.omr import join, words

NOTE = "<note><pitch><step>{}</step><octave>{}</octave></pitch><duration>{}</duration><voice>{}</voice><type>{}</type>{}</note>"


def duet():
    def part(name, step, text, low):
        clef = "<clef><sign>G</sign><line>2</line>" + ("<clef-octave-change>-1</clef-octave-change>" if low else "") + "</clef>"
        lyric = lambda t: f"<lyric><syllabic>single</syllabic><text>{t}</text></lyric>"
        return (f'<part id="{name}"><measure number="1"><attributes><divisions>1</divisions><time><beats>4</beats><beat-type>4</beat-type></time>{clef}</attributes>'
                + "".join(NOTE.format(step, 3 if low else 4, 1, 1, "quarter", lyric(t)) for t in text.split()) + "</measure></part>")
    piano = ('<part id="P"><measure number="1"><attributes><divisions>1</divisions><staves>2</staves><clef number="1"><sign>G</sign><line>2</line></clef>'
             '<clef number="2"><sign>F</sign><line>4</line></clef></attributes>' + NOTE.format("C", 4, 4, 1, "whole", "<staff>1</staff>") + "<backup><duration>4</duration></backup>"
             + NOTE.format("C", 3, 4, 5, "whole", "<staff>2</staff>") + "</measure></part>")
    names = "".join(f'<score-part id="{i}"><part-name>{n}</part-name></score-part>' for i, n in (("A", "Part 1"), ("B", "Voice"), ("P", "Piano")))
    return f'<score-partwise><part-list>{names}</part-list>{part("A", "E", "Спи мо я ра", True)}{part("B", "C", "Ночь ти ха я", True)}{piano}</score-partwise>'


class Duet(unittest.TestCase):
    def test_both_singers_and_their_words(self):
        score = join.score_of(duet())
        self.assertEqual([k for k, _ in score.parts], ["man", "man2"])
        self.assertEqual([m.text for _, m in sorted(score.words(2).items())], ["Спи", "мо", "я", "ра"])
        self.assertEqual([m.text for _, m in sorted(score.words(3).items())], ["Ночь", "ти", "ха", "я"])
        page = mei.Writer(score, 0, score.bars).write()
        self.assertIn(">Ночь<", page)
        self.assertIn(">Спи<", page)
        from lovi.notation import files
        import tempfile
        path = os.path.join(tempfile.mkdtemp(), "a.musicxml")
        files.musicxml(score) if files.musicxml.__code__.co_argcount == 1 else None
        body = files.musicxml(score)
        open(path, "wb").write(body if isinstance(body, bytes) else body.encode())
        again = files.from_musicxml(path)
        self.assertEqual([m.text for _, m in sorted(again.words(3).items())], ["Ночь", "ти", "ха", "я"])


class Neat(unittest.TestCase):
    def score(self, *notes):
        one = Score(bars=2)
        one.events = [Event(n, t * Q, d * Q, 1, v, (spell(m, 0),)) for n, (v, t, d, m) in enumerate(notes)]
        return one

    def test_twins_become_chord(self):
        one = self.score((1, 0, 1, 28), (2, 0, 1, 40))
        join.neat(one)
        self.assertEqual([(e.voice, [p.midi for p in e.pitches]) for e in one.events], [(0, [28, 40])])

    def test_real_voices_stay(self):
        one = self.score((1, 0, 4, 36), (2, 0, 1, 50), (2, 1, 3, 52))
        join.neat(one)
        self.assertEqual(sorted((e.voice, e.pitches[0].midi) for e in one.events), [(0, 50), (0, 52), (1, 36)])

    def test_note_over_the_bar_is_left_alone(self):
        one = self.score((1, 3, 2, 40), (2, 3, 2, 52))
        join.neat(one)
        self.assertEqual([e.voice for e in one.events], [1, 2])


class Words(unittest.TestCase):
    def test_hands_and_umlauts(self):
        self.assertEqual(words.direction("L.H."), "L.H.")
        self.assertEqual(words.direction("m. s."), "m.s.")
        self.assertIsNone(words.direction("La"))
        self.assertIsNone(words.direction("Für Elise"))
        self.assertEqual(words.direction("leise"), "leise")
        self.assertEqual((words.latin("Fiir"), words.latin("Biischen"), words.latin("III"), words.latin("ii")), ("Für", "Büschen", "III", "ii"))


if __name__ == "__main__":
    unittest.main()
