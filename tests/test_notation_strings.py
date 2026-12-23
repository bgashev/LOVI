"""Струнные в редакторе: станы, ключи, звук, файлы и правки."""
import json
import os
import tempfile
import unittest

from test_notation import APP  # noqa: F401  (создаёт приложение)
import test_notation_page
from test_score import result

from PySide6.QtCore import QPointF, Qt

from lovi.analysis.score import arrange, bows, strings
from lovi.notation import derive, edit, files, model, paper, sound

SHOTS = os.environ.get("LOVI_SHOTS")


def made(band="chamber"):
    return arrange.arrange(result(), 5, band=band)


def heard(score):
    return sorted((e.staff, e.t, e.d, tuple(p.midi for p in e.pitches)) for e in score.events if e.staff > 1)


class Strings(unittest.TestCase):
    def setUp(self):
        self.source = made()
        self.score = model.from_arranged(self.source, "Песня")

    def test_everything_arrives(self):
        score = self.score
        self.assertEqual([k for k, _ in score.parts], list(strings.ORDER))
        want = [(2 + n, note.pitches[0][0]) for n, part in enumerate(self.source.strings) for line in part.measures
                for note in line if note.pitches and not note.tie_from]
        self.assertEqual(sorted(want), sorted((s, p[0]) for s, _, _, p in heard(score)))
        self.assertEqual(score.first_clef(4), "C3")

    def test_file_there_and_back(self):
        again = model.Score.parse(self.score.dump())
        self.assertEqual(again.snapshot(), self.score.snapshot())
        self.assertEqual(json.loads(self.score.dump())["format"], 2)
        self.assertEqual(json.loads(model.from_arranged(made("none")).dump())["format"], 1)

    def test_sheet_knows_where_everything_is(self):
        """Головка каждой ноты стоит ровно на своей линейке в своём ключе — и клик туда даёт ту же ступень."""
        layout = paper.Layout(paper.Press(), self.score)
        events, count = {e.id: e for e in self.score.events}, 0
        for placed in layout.rows:
            row = placed.row
            self.assertEqual(len(row.edges), 7)
            self.assertLessEqual(placed.y + row.height, paper.HEIGHT - 60)
            for name, box in row.heads.items():
                if name[0] != "n":
                    continue
                id, _, k = map(int, name[1:].split("_"))
                e = events.get(id)
                y = box.center().y()
                self.assertLess(abs(row.y_of(e.staff, e.pitches[k].place, e.t) - y), row.space * .3, (e, name))
                self.assertEqual(row.place_of(e.staff, y, e.t), e.pitches[k].place)
                count += e.staff > 1
        self.assertGreater(count, 40)
        if SHOTS:
            files.pdf(self.score, os.path.join(SHOTS, "редактор струнные.pdf"))

    def test_musicxml(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "a.musicxml")
            with open(path, "w", encoding="utf-8") as out:
                out.write(files.musicxml(self.score))
            again = files.from_musicxml(path)
        self.assertEqual([k for k, _ in again.parts], [k for k, _ in self.score.parts])
        self.assertEqual(heard(again), heard(self.score))
        self.assertEqual(sorted(again.clefs), sorted(self.score.clefs))
        self.assertEqual(len([m for m in again.marks if m.kind == "section"]), len([m for m in self.score.marks if m.kind == "section"]))
        piano = lambda s: sorted((e.staff, e.t, e.d, tuple(p.midi for p in e.pitches)) for e in s.events if e.staff < 2)
        self.assertEqual(piano(again), piano(self.score))

    def test_sound(self):
        clock = sound.Clock(self.score)
        rows = sound.bowed(self.score, clock)
        when = lambda bar, spot: clock.second(self.score.starts()[bar] + int(spot * model.Q * 4 / 16)) if bar < self.score.bars else clock.length
        self.assertEqual(set(rows), {2, 3, 4, 5, 6})
        for staff, line in rows.items():
            self.assertEqual(len(line), len([e for e in self.score.events if e.staff == staff]))
            for (at, *_), e in zip(line, sorted((e for e in self.score.events if e.staff == staff), key=lambda e: e.t)):
                self.assertAlmostEqual(at, clock.second(e.t), 2)
        self.assertEqual(len(sound.notes(self.score, clock)), len([p for e in self.score.events if e.staff < 2 for p in e.pitches]))
        one = bows.one("cello", 1, 48, 1.0, .6)
        self.assertGreater(abs(one).max(), .02)
        self.assertGreater(files.midi(self.score).count(b"MTrk"), 7)

    def test_whole_audio_has_strings(self):
        both, alone = model.from_arranged(made("quartet")), model.from_arranged(made("quartet"))
        for score in (both, alone):
            edit.delete_bars(score, 4, score.bars - 1)
        edit.set_parts(alone, [])
        one, two = files.audio(both), files.audio(alone)
        size = min(one.shape[1], two.shape[1])
        self.assertGreater(abs(one[:, :size] - two[:, :size]).mean(), .002)

    def test_band_changes(self):
        before = {k: [e for e in heard(self.score) if e[0] == 2 + n] for n, (k, _) in enumerate(self.score.parts)}
        edit.set_parts(self.score, [("violin1", 1), ("cello", 1)])
        self.assertEqual(self.score.staves, [2, 3, 0, 1])
        self.assertEqual([e[1:] for e in heard(self.score) if e[0] == 3], [e[1:] for e in before["cello"]])
        edit.set_parts(self.score, [])
        self.assertFalse(heard(self.score))
        self.assertFalse([m for m in self.score.marks if m.staff > 1])
        paper.Layout(paper.Press(), self.score)


class OnPage(unittest.TestCase):
    setUp, tearDown = test_notation_page.Screen.setUp, test_notation_page.Screen.tearDown

    def test_click_and_play(self):
        page = self.page
        page.set_band("quartet")
        self.assertEqual(page.score.staves, [2, 3, 4, 5, 0, 1])
        self.assertEqual(page.band_name(), "Квартет и рояль")
        page.pen = True
        page.set_level(2)
        row = page.layout_.rows[0].row
        for staff, midi in ((4, 60), (5, 48)):                      # до первой октавы альту, малой — виолончели
            pitch = model.spell(midi, 0)
            box = page.sheet.on_screen(0, paper.QRectF(page.layout_.rows[0].x + row.x_of(0),
                                                       page.layout_.rows[0].y + row.y_of(staff, pitch.place), 0, 0))
            spot = page.sheet.spot_at(QPointF(box.x() + 1, box.y()))
            self.assertEqual((spot[1], spot[3]), (staff, pitch.place))
            page.on_press({"name": "", "spot": spot, "mods": Qt.NoModifier})
        self.assertEqual({(e.staff, e.pitches[0].midi) for e in page.score.events}, {(4, 60), (5, 48)})
        page.set_band("none")
        self.assertEqual((page.score.events, page.staff), ([], 0))
        page.undo()
        self.assertEqual(len(page.score.events), 2)
        if SHOTS:
            page.toggle_song()
            page.grab().save(os.path.join(SHOTS, "редактор квартет.png"))


if __name__ == "__main__":
    unittest.main()
