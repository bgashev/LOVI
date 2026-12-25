"""Нотный редактор: лига мышью, авторы на листе, метроном и круг, сдвиг, своя тема, заставка."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest

from lovi.notation import edit, files, paper
from lovi.notation.model import Q, Score, at_place
from lovi.notation.page import latin
from lovi.notation.sound import Clock
from lovi.widgets import T
import test_notation_page


def tune(count=8):
    score = Score()
    for k in range(count):
        edit.put(score, 0, 0, k * Q, Q, [at_place(35 + k % 3)])
    return score


class Plain(unittest.TestCase):
    def test_credits_live_in_files(self):
        score = tune()
        score.author, score.credits = "Композитор", {"arranger": "Влад", "words": "Поэт", "subtitle": "Дуэт", "rights": "© 2026"}
        again = Score.parse(score.dump())
        self.assertEqual((again.author, again.credits), (score.author, score.credits))
        self.assertNotIn("credits", tune().dump())                         # без них файл прежний
        self.assertEqual(paper.credit(score, "arranger"), "Обработка: Влад")
        score.credits["arranger"] = "обр. Влада"
        self.assertEqual(paper.credit(score, "arranger"), "обр. Влада")     # своё слово не удваиваем

    def test_credits_in_musicxml(self):
        import tempfile
        score = tune()
        score.title, score.author, score.credits = "Вальс", "Композитор", {"arranger": "Влад", "words": "Поэт"}
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "a.musicxml")
            with open(path, "w", encoding="utf-8") as out:
                out.write(files.musicxml(score))
            again = files.from_musicxml(path)
        self.assertEqual((again.author, again.credits), ("Композитор", {"arranger": "Влад", "words": "Поэт"}))

    def test_latin_names(self):
        self.assertEqual([latin(0, False), latin(-2, False), latin(5, False), latin(0, True), latin(-2, True), latin(3, True)],
                         ["C-dur", "B-dur", "H-dur", "a-moll", "g-moll", "fis-moll"])

    def test_beats_and_pace(self):
        score = tune()
        score.bars, score.bpm = 2, 60
        beats = Clock(score).beats()
        self.assertEqual([round(t, 3) for t, _ in beats], [0, 1, 2, 3, 4, 5, 6, 7])
        self.assertEqual([s for _, s in beats], [True, False, False, False] * 2)
        self.assertAlmostEqual(Clock(score, .5).length, 16, 3)
        edit.set_meter(score, 0, 6, 8)
        self.assertEqual(sum(s for _, s in Clock(score).beats()), score.bars)
        self.assertEqual(len(Clock(score).beats()), score.bars * 2)          # в 6/8 две доли


class Tools(test_notation_page.Screen):
    def setUp(self):
        super().setUp()
        self.page.open_score(tune())

    def run(self, result=None):
        if type(self).__dict__.get(self._testMethodName) is None:
            return result
        return super().run(result)

    def heads(self):
        row = self.page.layout_.rows[0].row
        names = sorted((n for n in row.heads if n[0] == "n"), key=lambda n: row.heads[n].x())
        return names, [self.page.sheet.head_box(n).center().toPoint() for n in names]

    def test_slur_by_dragging_and_by_two_clicks(self):
        page, sheet = self.page, self.page.sheet
        page.picked = {}
        page.do_slur()
        self.assertEqual(page.linking, "slur")
        names, spots = self.heads()
        QTest.mousePress(sheet, Qt.LeftButton, pos=spots[0])
        QTest.mouseMove(sheet, (spots[0] + spots[2]) / 2)
        self.assertTrue(sheet.arc)
        QTest.mouseMove(sheet, spots[2])
        sheet.grab()                                                       # лига рисуется на ходу
        QTest.mouseRelease(sheet, Qt.LeftButton, pos=spots[2])
        ids = [int(n[1:].split("_")[0]) for n in names]
        self.assertEqual(page.score.slurs, [(ids[0], ids[2])])
        names, spots = self.heads()
        QTest.mouseClick(sheet, Qt.LeftButton, pos=spots[3])
        QTest.mouseClick(sheet, Qt.LeftButton, pos=spots[1])                # назад по времени — тоже лига
        self.assertEqual(page.score.slurs[-1], (ids[1], ids[3]))
        page.escape()
        self.assertEqual(page.linking, "")

    def test_tie_joins_only_same_notes(self):
        page = self.page
        page.score.events[1] = type(page.score.events[1])(**{**page.score.events[1].__dict__, "pitches": page.score.events[0].pitches})
        page.relay()
        page.picked = {}
        page.do_tie()
        names, _ = self.heads()
        page.on_link(names[2], names[3])
        self.assertEqual(len(page.score.events), 8)
        page.on_link(names[0], names[1])
        self.assertEqual((len(page.score.events), page.score.events[0].d), (7, 2 * Q))

    def test_names_on_the_sheet(self):
        page = self.page
        page.pen = False
        for name, line in (("author", "Шопен"), ("arranger", "Влад"), ("title", "Вальс")):
            page.edit_field(name)
            page.entry.setText(line)
            page.title_done()
        self.assertEqual((page.score.author, page.score.credits, page.score.title), ("Шопен", {"arranger": "Влад"}, "Вальс"))
        spot = paper.FIELDS["arranger"][0].center()
        c, k = page.sheet.corner(0), page.sheet.k
        self.assertEqual(page.sheet.field_at(QPointF(c.x() + spot.x() * k, c.y() + spot.y() * k)), "arranger")
        page.undo()
        self.assertEqual(page.score.title, "Без названия")

    def test_shift_and_repeat(self):
        page = self.page
        was = [e.pitches[0].midi for e in page.score.events]
        page.on_song("shift+")
        self.assertEqual([e.pitches[0].midi for e in page.score.events], [m + 1 for m in was])
        page.picked = {e.id: None for e in page.score.events[:2]}
        page.repeat_picked()
        line = page.score.line(0, 0)
        self.assertEqual([e.pitches[0].midi for e in line[2:4]], [e.pitches[0].midi for e in line[:2]])

    def test_own_look(self):
        from lovi.notation import sheet
        page, before = self.page, T["bg"]
        page.toggle_look()
        self.assertFalse(page.looks.isHidden())
        for mode in ("dark", "light"):
            page.looks.paper.changed.emit(mode)
            self.assertEqual((sheet.dark(), T["bg"]), (mode == "dark", before))     # вокруг листа ничего не поменялось
            page.sheet.grab()
        page.looks.paper.changed.emit("same")
        self.assertEqual(page.box.host.settings["notes_look"], "")
        page.escape()
        self.assertTrue(page.looks.isHidden())

    def test_waiting_paints(self):
        from lovi.notation import warm
        veil = warm.Waiting(self.page, lambda: None)
        veil.born -= 5
        self.assertFalse(veil.grab().isNull())
        veil.clock.stop()


if __name__ == "__main__":
    unittest.main()
