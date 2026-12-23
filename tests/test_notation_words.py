"""Нотный редактор: слова под нотами, двойная черта, картинка PNG."""
import os
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from lovi.notation import edit, files, paper
from lovi.notation.model import Q, Score, at_place

app = QApplication.instance() or QApplication([])


def song():
    score = Score(bars=2)
    for n in range(8):
        edit.put(score, 0, 0, n * Q, Q, [at_place(35 + n % 4)])
    return score


def words(score):
    return [(m.t // Q, m.text) for m in score.marks if m.kind == "lyric"]


class Words(unittest.TestCase):
    def test_line_falls_on_notes(self):
        score = song()
        self.assertEqual(edit.sing(score, Q, "Спи, мо-я _ ра-дость"), 0)
        self.assertEqual(words(score), [(1, "Спи,"), (2, "мо-"), (3, "я"), (5, "ра-"), (6, "дость")])
        self.assertEqual(edit.sung_line(score, Q), "Спи, мо-я")
        self.assertEqual(edit.sing(score, 6 * Q, "раз два три"), 1)
        edit.sing(score, Q, "")
        self.assertNotIn(1, dict(words(score)))
        again = Score.parse(score.dump())
        self.assertEqual(words(again), words(score))

    def test_words_are_on_the_sheet(self):
        score = song()
        edit.sing(score, 0, "Спи, мо-я ра-дость")
        edit.sign(score, 0, "dbl")
        layout = paper.Layout(paper.Press(), score)
        row = layout.rows[0].row
        shown = [text[4] for text in row.texts]
        for part in ("Спи,", "мо", "я", "ра", "дость"):
            self.assertIn(part, shown)
        self.assertIn("m-lyric-0-0", row.heads)       # слог можно выбрать на листе
        with tempfile.TemporaryDirectory() as folder:
            made = files.png(score, os.path.join(folder, "a.png"), wide=600)
            self.assertEqual(QImage(made[0]).width(), 600)

    def test_musicxml_keeps_words_and_bar(self):
        score = song()
        edit.sing(score, 0, "Спи, мо-я ра-дость, ус-ни")
        edit.sign(score, 0, "dbl")
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "a.musicxml")
            with open(path, "w", encoding="utf-8") as out:
                out.write(files.musicxml(score))
            back = files.from_musicxml(path)
        self.assertEqual(words(back), words(score))
        self.assertIn((0, "dbl"), back.repeats)


if __name__ == "__main__":
    unittest.main()
