"""Знаки редактора: на листе, в звуке, в файлах и под мышкой."""
import os
import random
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest

import test_notation_page as screen
from lovi.analysis.score import arrange
from lovi.notation import edit, files, model, paper, sound
from lovi.notation.model import Q, WHOLE, Mark, Span
from lovi.theory import hands
from test_score import result

PRESS = paper.Press()


def rich():
    score = model.from_arranged(arrange.arrange(result([("Куплет", "A", "Cm Ab Eb Bb " * 2), ("Припев", "B", "Cm Ab Eb Bb")],
                                                       bpm=100, key="Eb"), 6, flair=4), "Все знаки", "Проверка")
    b, line = score.starts(), score.line(0, 0)
    edit.span(score, b[0], b[1] + 2 * Q, "cresc")
    edit.span(score, b[1] + 2 * Q, b[3], "dim")
    edit.mark(score, b[3], "dynam", "sfz")
    for n, name in enumerate(("stacc", "ten", "acc", "marc", "ferm", "trill", "mord", "turn", "prall")):
        edit.art(score, {line[n].id}, name)
    edit.grace(score, {line[10].id})
    edit.fingers(score, {e.id for e in score.events if e.t < b[2]})
    edit.span(score, b[4], b[5], "up8", 0)
    edit.set_clef(score, 5, 1, "G")
    edit.set_clef(score, 6, 1, "F")
    edit.mark(score, b[4], "tempo", "72")
    edit.mark(score, b[6], "words", "rit.")
    edit.sign(score, 4, "start")
    edit.volta(score, 6, 6, 1)
    edit.volta(score, 7, 7, 2)
    edit.sign(score, 9, "segno")
    edit.sign(score, 11, "ds")
    edit.tuplet(score, 0, 1, b[8], Q)
    edit.put(score, 0, 1, b[8], Q // 3, [model.spell(60, -3)])
    edit.slur(score, {line[1].id, line[6].id})
    return score


def content(score):
    return sorted((e.t, e.d, e.staff, e.voice, e.pitches, tuple(sorted(e.arts)), e.grace) for e in score.events)


class OnPaper(unittest.TestCase):
    def test_every_note_stands_where_it_sounds(self):
        """Ключи и октавный пунктир меняют линейку: место головки обязано дать ту же ступень."""
        score = rich()
        layout, starts = paper.Layout(PRESS, score), score.starts()
        for e in score.events:
            page, box = layout.head(f"n{e.id}_0_0")
            row = next(p for p in layout.rows if f"n{e.id}_0_0" in p.row.heads)
            self.assertEqual(row.row.place_of(e.staff, box.center().y() - row.y, e.t), e.pitches[0].place, (e, starts))

    def test_signs_can_be_found(self):
        score = rich()
        layout = paper.Layout(PRESS, score)
        for item in [*score.marks, *score.spans]:
            self.assertIsNotNone(layout.head(item.name), item)

    def test_random_signs_never_break_the_sheet(self):
        rng = random.Random(11)
        score = model.Score(bars=8)
        for t in range(0, score.end, Q):
            edit.put(score, 0, 0, t, Q, [model.spell(rng.randrange(60, 84), 0)])
            edit.put(score, 1, 0, t, Q, [model.spell(rng.randrange(36, 58), 0)])
        for turn in range(900):
            ids = {e.id for e in rng.sample(score.events, min(3, len(score.events)))}
            a = rng.randrange(0, score.end, Q // 2)
            b = min(score.end, a + rng.choice((Q, 2 * Q, 5 * Q, 9 * Q)))
            bar = rng.randrange(score.bars)
            last = min(score.bars - 1, bar + rng.randrange(3))
            rng.choice((
                lambda: edit.art(score, ids, rng.choice(list(model.ARTS))), lambda: edit.grace(score, ids),
                lambda: edit.finger(score, {i: None for i in ids}, rng.randrange(6)),
                lambda: edit.mark(score, a, "dynam", rng.choice(model.DYNAMS)),
                lambda: edit.mark(score, a, rng.choice(("words", "section", "chord")), rng.choice(("Am", "A & <Б>", "rit."))),
                lambda: edit.mark(score, a, "tempo", str(rng.randrange(40, 200))),
                lambda: edit.span(score, a, b, rng.choice(("cresc", "dim", "pedal", "up8", "down8")), rng.randrange(2)),
                lambda: edit.sign(score, bar, rng.choice(("start", "end", *model.JUMPS))),
                lambda: edit.volta(score, bar, last, rng.choice((1, 2))),
                lambda: edit.set_clef(score, bar, rng.randrange(2), rng.choice("GF")),
                lambda: edit.insert_bars(score, bar) if score.bars < 14 else edit.delete_bars(score, bar, last),
                lambda: edit.set_key(score, bar, rng.randrange(-6, 7), rng.random() < .5),
                lambda: edit.set_meter(score, bar, *rng.choice(((3, 4), (4, 4), (6, 8)))) if score.bars < 14 else None,
                lambda: score.spans and edit.unmark(score, rng.choice(score.spans).name)))()
            if score.bars > 20:
                edit.delete_bars(score, 10, score.bars - 1)
            if not score.events:
                edit.put(score, 0, 0, 0, Q, [model.spell(72, 0)])
            if turn % 6 == 0:
                layout = paper.Layout(PRESS, score)
                self.assertEqual(sum(len(p.row.bars) for p in layout.rows), score.bars, turn)
                for e in score.events:
                    self.assertIsNotNone(layout.head(f"n{e.id}_0_0"), (turn, e))
                clock = sound.Clock(score)
                self.assertGreater(clock.length, 0)
                sound.notes(score, clock)
                again = model.Score.parse(score.dump())
                self.assertEqual(again.snapshot(), score.snapshot())


class Playing(unittest.TestCase):
    def test_order_of_bars(self):
        def order(bars, repeats=(), voltas=()):
            return sound.order(model.Score(bars=bars, repeats=list(repeats), voltas=list(voltas)))
        self.assertEqual(order(3), [0, 1, 2])
        self.assertEqual(order(4, [(1, "start"), (2, "end")]), [0, 1, 2, 1, 2, 3])
        self.assertEqual(order(4, [(1, "end")], [(1, 1, 1), (2, 2, 2)]), [0, 1, 0, 2, 3])
        self.assertEqual(order(4, [(1, "fine"), (3, "dcfine")]), [0, 1, 2, 3, 0, 1])
        self.assertEqual(order(4, [(1, "segno"), (3, "ds")]), [0, 1, 2, 3, 1, 2, 3])
        self.assertEqual(order(5, [(1, "end"), (2, "start"), (3, "end")]), [0, 1, 0, 1, 2, 3, 2, 3, 4])

    def test_tempo_fermata_and_rit(self):
        score = model.Score(bars=2, bpm=60)
        for k in range(8):
            edit.put(score, 0, 0, k * Q, Q, [model.spell(60 + k, 0)])
        self.assertAlmostEqual(sound.Clock(score).length, 8, 3)
        score.marks = [Mark(4 * Q, "tempo", "120")]
        self.assertAlmostEqual(sound.Clock(score).length, 6, 3)
        score.marks = [Mark(4 * Q, "words", "rit.")]
        self.assertGreater(sound.Clock(score).length, 8.8)
        score.marks = []
        edit.art(score, {score.events[0].id}, "ferm")
        clock = sound.Clock(score)
        self.assertAlmostEqual(clock.length, 8.8, 2)
        for t in range(0, score.end, Q // 2):
            self.assertAlmostEqual(clock.tick(clock.second(t) + 1e-6), t, delta=2)

    def test_ornaments_and_touch(self):
        score = model.Score(bars=1, bpm=60)
        e = edit.put(score, 0, 0, 0, Q, [model.spell(72, 0)])
        plain = sound.notes(score)[0]
        edit.art(score, {e.id}, "stacc")
        self.assertLess(sound.notes(score)[0][1], plain[1] * .6)
        edit.art(score, {e.id}, "stacc")
        edit.art(score, {e.id}, "trill")
        heard = sound.notes(score)
        self.assertEqual({n[2] for n in heard}, {72, 74})
        self.assertGreater(len(heard), 6)
        edit.art(score, {e.id}, "trill")
        edit.grace(score, {e.id})
        self.assertEqual([n[2] for n in sound.notes(score)][:2], [74, 72] if sound.notes(score)[0][0] < sound.notes(score)[1][0] else [72, 74])

    def test_hairpin_grows_to_the_next_mark(self):
        score = model.Score(bars=2)
        for k in range(8):
            edit.put(score, 0, 0, k * Q, Q, [model.spell(60, 0)])
        score.marks, score.spans = [Mark(0, "dynam", "p"), Mark(4 * Q, "dynam", "f")], [Span(0, 4 * Q, "cresc")]
        loud = [n[3] for n in sound.notes(score)]
        self.assertTrue(loud[1] < loud[2] < loud[3] < loud[5])

    def test_pedal_keeps_sound(self):
        score = model.Score(bars=1, bpm=60)
        edit.put(score, 1, 0, 0, Q, [model.spell(48, 0)])
        short = sound.notes(score)[0][1]
        edit.span(score, 0, WHOLE, "pedal", 1)
        self.assertGreater(sound.notes(score)[0][1], short * 3)


class Files(unittest.TestCase):
    def test_musicxml_there_and_back(self):
        score = rich()
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "ноты.musicxml")
            with open(path, "w", encoding="utf-8") as out:
                out.write(files.musicxml(score))
            again = files.from_musicxml(path)
        self.assertEqual(content(again), content(score))
        for name in ("keys", "meters", "repeats", "voltas", "clefs", "tuplets"):
            self.assertEqual(getattr(again, name), getattr(score, name), name)
        self.assertEqual(set(again.marks), set(score.marks))
        self.assertEqual(set(again.spans), set(score.spans))
        self.assertEqual((len(again.slurs), again.bpm, again.title, again.author), (1, 100, "Все знаки", "Проверка"))

    def test_foreign_file(self):
        """Как пишут другие программы: две партии, затакт, лига, триоль без пометок начала и конца."""
        note = lambda step, octave, d, more="": (f"<note><pitch><step>{step}</step><octave>{octave}</octave></pitch>"
                                                 f"<duration>{d}</duration><voice>1</voice>{more}</note>")
        third = "<time-modification><actual-notes>3</actual-notes><normal-notes>2</normal-notes></time-modification>"
        head = ("<attributes><divisions>6</divisions><key><fifths>1</fifths></key><time><beats>3</beats><beat-type>4</beat-type>"
                "</time><clef><sign>{}</sign><line>{}</line></clef></attributes>")
        part = lambda name, clef, body: f'<part id="{name}"><measure number="0">{head.format(*clef)}{body[0]}</measure>' + \
            "".join(f'<measure number="{n}">{b}</measure>' for n, b in enumerate(body[1:], 1)) + "</part>"
        source = ('<score-partwise><part-list><score-part id="P1"/><score-part id="P2"/></part-list>' + part("P1", ("G", 2), [
            note("D", 5, 6), note("G", 5, 2, third) + note("A", 5, 2, third) + note("B", 5, 2, third) +
            note("G", 5, 12, '<tie type="start"/>'), note("G", 5, 18, '<tie type="stop"/>')]) + part("P2", ("F", 4), [
                "<note><rest/><duration>6</duration></note>", note("G", 2, 18), note("D", 3, 18)]) + "</score-partwise>")
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "a.xml")
            with open(path, "w", encoding="utf-8") as out:
                out.write(source)
            score = files.from_musicxml(path)
            self.assertEqual(score.meters, [(0, 3, 4)])
            self.assertEqual([(e.t // Q, round(e.d / Q, 2)) for e in score.line(0, 0)], [(0, 1), (1, .33), (1, .33), (1, .33), (2, 5)])
            self.assertEqual(score.setup, {"pickup": Q})          # затакт так и остался затактом
            self.assertEqual([(e.t // Q, e.d // Q) for e in score.line(1, 0)], [(1, 3), (4, 3)])
            self.assertEqual(len(score.tuplets), 1)
            for bad in ("<html/>", "не ноты", "<score-partwise/>"):
                with open(path, "w", encoding="utf-8") as out:
                    out.write(bad)
                with self.assertRaises(ValueError):
                    files.from_musicxml(path)

    def test_pdf_and_midi(self):
        score = rich()
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "a.pdf")
            files.pdf(score, path)
            with open(path, "rb") as source:
                self.assertTrue(source.read(5).startswith(b"%PDF"))
            self.assertGreater(os.path.getsize(path), 20000)
        data = files.midi(score)
        self.assertEqual(data[:4], b"MThd")
        self.assertEqual(data.count(b"MTrk"), 3)


class Room(unittest.TestCase):
    def test_live_hall_equals_the_exact_one(self):
        """Свёртка кусками любой длины даёт тот же зал, что и целиком."""
        import numpy as np
        from lovi.analysis.score import piano
        rng = np.random.default_rng(3)
        dry = rng.standard_normal((2, 30000)).astype(np.float32) * .1
        for space in piano.ROOMS:
            hall = sound.Hall(space, True)
            out, a = [], 0
            while a < dry.shape[1]:
                size = int(rng.integers(64, 3000))
                out.append(dry[:, a:a + size] + hall.feed(dry[:, a:a + size]))
                a += size
            exact = piano.room(dry, space, True)
            early = piano.answer(space, True)[:, :512]
            self.assertLess(np.abs(np.concatenate(out, axis=1) - exact).max(), .02 + np.abs(early).sum() * .4, space)

    def test_bigger_room_rings_longer(self):
        import numpy as np
        from lovi.analysis.score import piano
        click = np.zeros((2, 60000), np.float32)
        click[:, 0] = 1
        late = [float(np.square(piano.room(click, space)[:, 30000:]).sum()) for space in piano.ROOMS]
        self.assertEqual(late, sorted(late))


class Fingers(unittest.TestCase):
    def one(self, line, **more):
        return "".join(str(f[0]) for f in hands.fingering([[n] for n in line], **more))

    def test_school_fingering(self):
        up = [60, 62, 64, 65, 67, 69, 71, 72]
        self.assertEqual(self.one(up), "12312345")
        self.assertEqual(self.one(up[::-1]), "54321321")
        self.assertEqual(self.one([n - 12 for n in up], left=True), "54321321")
        self.assertEqual(self.one([60, 64, 67, 72, 76, 79, 84]), "1231235")
        self.assertEqual(hands.fingering([[60, 64, 67], [60, 72]]), [[1, 3, 5], [1, 5]])
        self.assertEqual(hands.fingering([[36, 48]], left=True), [[5, 1]])


class Mouse(screen.Screen):
    def test_clicks_under_octave_line_and_other_clef(self):
        page = self.page
        page.do(lambda: edit.span(page.score, 0, WHOLE, "up8", 0))
        page.do(lambda: edit.set_clef(page.score, 1, 1, "G"))
        for t, staff, line in ((Q, 0, 34), (5 * Q, 1, 34)):
            placed, x = page.layout_.spot(t)
            s, c = page.sheet, page.sheet.corner(placed.page)
            y = placed.y + placed.row.staff(staff) - 2 * placed.row.space        # средняя линейка
            QTest.mouseClick(s, Qt.LeftButton, Qt.NoModifier, QPointF(c.x() + x * s.k, c.y() + y * s.k).toPoint())
        got = {(e.staff, e.t // Q): e.pitches[0].place for e in page.score.events}
        self.assertEqual(got, {(0, 1): 41, (1, 5): 34})             # си на октаву выше; си скрипичного ключа

    def test_sign_buttons_and_delete(self):
        page = self.page
        self.keys("cdefg")
        page.toggle_pen()
        page.picked = {e.id: None for e in page.score.line(0, 0)}
        page.paint_state()
        page.toggle_signs()
        for kind in ("dyn:mf", "cresc", "stacc", "say:авто", "pedal", "say:8va", "repeat2", "say:rit."):
            page.on_sign(kind)
        self.shot("signs_all")
        self.assertEqual({s.kind for s in page.score.spans}, {"cresc", "pedal", "up8"})
        self.assertTrue(all(e.arts == ("stacc",) and e.pitches[0].finger for e in page.score.events))
        page.picked = {}
        name = next(m.name for m in page.score.marks if m.kind == "dynam")
        QTest.mouseClick(page.sheet, Qt.LeftButton, Qt.NoModifier, page.sheet.head_box(name).center().toPoint())
        self.assertEqual(page.chosen, name)
        QTest.keyClick(page, Qt.Key_Delete)
        self.assertFalse([m for m in page.score.marks if m.kind == "dynam"])
        for tab in ("Штрихи", "Рука", "Форма", "Текст"):
            page.signs.tabs.select(tab)
            self.shot("signs_" + tab)

    def test_write_text_on_the_sheet(self):
        page = self.page
        self.keys("c")
        page.caret = 0
        page.picked = {}
        page.on_sign("say:Cm7")
        self.assertFalse(page.entry.isHidden())
        page.entry.setText("f#m7")
        page.title_done()
        page.on_sign("say:♩=")
        page.entry.setText("140")
        page.title_done()
        self.assertEqual(([m.text for m in page.score.marks], page.score.bpm), (["F#m7"], 140))
        page.on_sign("say:Cm7")
        page.entry.setText("чепуха")
        page.title_done()
        self.assertEqual([m.text for m in page.score.marks], ["F#m7"])

    def test_export_and_open(self):
        page = self.page
        self.keys("cdef")
        for kind in ("pdf", "musicxml", "mid"):
            page.write_out(kind, os.path.join(self.home.name, "ноты." + kind))
            self.assertTrue(os.path.getsize(os.path.join(self.home.name, "ноты." + kind)) > 100)
        said = []
        page.say = said.append
        was = content(page.score)
        page.new()
        page.load(os.path.join(self.home.name, "ноты.musicxml"))
        self.assertEqual(content(page.score), was)
        page.write_out("wav", os.path.join(self.home.name, "ноты.wav"))
        for _ in range(2400):
            QTest.qWait(25)
            if not page.busy:
                break
        self.assertTrue(os.path.exists(os.path.join(self.home.name, "ноты.wav")), said)
        self.assertGreater(os.path.getsize(os.path.join(self.home.name, "ноты.wav")), 100_000)


for name in [n for n in dir(screen.Screen) if n.startswith("test_")]:
    if name not in vars(Mouse):
        setattr(Mouse, name, None)

if __name__ == "__main__":
    unittest.main()
