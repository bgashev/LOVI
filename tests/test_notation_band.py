"""Нотный редактор: другие инструменты, затакт, кода, голоса 3–4, вёрстка, партии отдельно, MIDI внутрь, микшер."""
import os
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PySide6.QtWidgets import QApplication

from lovi.notation import derive, edit, files, mei, midi_in, paper, sound, templates, voices
from lovi.notation.model import PARTS, Q, TAB, WHOLE, Pitch, Score, at_place

app = QApplication.instance() or QApplication([])


def there_and_back(score):
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "a.musicxml")
        with open(path, "w", encoding="utf-8") as out:
            out.write(files.musicxml(score))
        return files.from_musicxml(path)


def content(score):
    return sorted((score.kind(e.staff) or str(e.staff), e.voice, e.t, e.d, tuple(p.midi for p in e.pitches), tuple(sorted(e.arts))) for e in score.events)


class Band(unittest.TestCase):
    def test_every_template_is_drawn(self):
        for name, parts, _ in templates.READY:
            score = templates.make(name)
            for staff in score.staves:
                base = score.base(staff, 0) + 4
                edit.put(score, staff, 0, 0, Q, [at_place(base, 0)])
                edit.put(score, staff, 0, Q, Q // 2, [at_place(base + 1, 0)])
            layout = paper.Layout(paper.Press(), score)
            row = layout.rows[0].row
            self.assertEqual(len(row.edges), len(score.rows), name)
            for e in score.events:
                self.assertIsNotNone(layout.head(f"n{e.id}_0_0"), (name, e))
                self.assertEqual(row.near_staff(row.heads[f"n{e.id}_0_0"].center().y()), e.staff, name)
            self.assertEqual(content(Score.parse(score.dump())), content(score))

    def test_musicxml_with_instruments(self):
        score = templates.make("Рок-группа")
        edit.put(score, 2, 0, 0, Q, [at_place(35)])
        edit.put(score, 3, 0, 0, Q, [Pitch(52, "E"), Pitch(59, "B")])
        edit.put(score, 4, 0, 0, WHOLE, [Pitch(28, "E")])
        for t, places in ((0, (31, 39)), (Q, (35, 39))):
            edit.put(score, 5, 0, t, Q, [at_place(p, 0) for p in places])
        edit.put(score, 5, 2, 0, Q, [at_place(40, 0)])
        edit.sing(score, 0, "Hey")
        again = there_and_back(score)
        self.assertEqual([k for k, _ in again.parts], ["voice", "guitar", "bassguitar", "drums"])
        self.assertEqual(content(again)[:3], content(score)[:3])
        self.assertNotIn(0, again.staves)
        self.assertEqual([(m.text, m.staff) for m in again.marks if m.kind == "lyric"], [("Hey", 2)])

    def test_tabs(self):
        score = templates.make("Гитара с табами")
        one = edit.put(score, 2, 0, 0, Q, [Pitch(m, *n) for m, n in ((40, ("E",)), (47, ("B",)), (52, ("E",)))])
        two = edit.put(score, 2, 0, Q, Q, [Pitch(67, "G")])
        found = mei.fretted(score, 2)
        self.assertEqual(found[one.id], [(3, 2), (4, 2), (5, 0)])
        self.assertEqual(found[two.id], [(0, 3)])
        row = paper.Press().row(score, 0, 2)
        self.assertEqual(row.order, (2, TAB + 2))
        self.assertEqual({t[4] for t in row.texts} & {"0", "2", "3"}, {"0", "2", "3"})

    def test_piano_leaves_and_parts_come_out(self):
        score = templates.make("Скрипка и рояль")
        edit.put(score, 0, 0, 0, Q, [at_place(35)])
        edit.put(score, 2, 0, 0, Q, [at_place(37)])
        edit.mark(score, 0, "section", "A")
        own = edit.extract(score, [2])
        self.assertEqual((own.staves, len(own.events), own.marks[0].text), ([2], 1, "A"))
        self.assertEqual(paper.Press().row(own, 0, 2).order, (2,))
        grand = edit.extract(score, [0, 1])
        self.assertEqual((grand.staves, len(grand.events)), ([0, 1], 1))
        edit.set_piano(score, False)
        self.assertEqual((score.staves, len(score.events)), ([2], 1))
        edit.set_parts(score, [])
        self.assertEqual(score.staves, [0, 1])

    def test_sounds(self):
        for key in PARTS:
            if key in ("violin1", "violin2", "viola", "cello", "bass"):
                continue
            wave = voices.one(key, 35 if key == "drums" else 57, 0 if key == "drums" else .5, .6)
            self.assertEqual(wave.shape[0], 2)
            self.assertTrue(np.isfinite(wave).all())
            self.assertTrue(.03 < np.abs(wave).max() < 1.6, (key, np.abs(wave).max()))

    def test_guitar_is_in_tune(self):
        for midi in (40, 52, 64, 76):
            wave = voices.one("guitar", midi, 1.5, .5)[0][8000:8000 + 65536]
            line = np.abs(np.fft.rfft(wave * np.hanning(len(wave)), 1 << 19))
            goal = 440 * 2 ** ((midi - 69) / 12)
            step = sound.RATE / (1 << 19)
            a, b = int(goal * .94 / step), int(goal * 1.06 / step)
            heard = (a + int(np.argmax(line[a:b]))) * step
            self.assertLess(abs(1200 * np.log2(heard / goal)), 12, midi)


class Form(unittest.TestCase):
    def test_pickup(self):
        score = Score(bars=3)
        for n in range(9):
            edit.put(score, 0, 0, n * Q, Q, [at_place(35)])
        edit.set_pickup(score, Q)
        self.assertEqual(score.starts()[:3], [0, Q, Q + WHOLE])
        self.assertEqual(len([e for e in score.events]), 9)
        items = derive.bar(score, 0, 0, 0)
        self.assertEqual([(i.t, i.base) for i in items], [(0, Q)])
        strong = [round(t, 3) for t, on in sound.Clock(score).beats() if on]
        self.assertEqual(strong[0], round(60 / score.bpm, 3))
        again = there_and_back(score)
        self.assertEqual((again.setup.get("pickup"), content(again)), (Q, content(score)))
        self.assertIsNotNone(paper.Layout(paper.Press(), score).head(f"n{score.events[0].id}_0_0"))
        edit.set_meter(score, 0, 3, 4)
        self.assertEqual(score.starts()[1:3], [Q, 4 * Q])
        edit.insert_bars(score, 0)
        self.assertEqual(score.size(0), Q)

    def test_coda(self):
        score = Score(bars=6)
        for bar, kind in ((1, "tocoda"), (3, "dccoda"), (4, "coda")):
            edit.sign(score, bar, kind)
        self.assertEqual(sound.order(score), [0, 1, 2, 3, 0, 1, 4, 5])
        paper.Press().row(score, 0, 6)
        self.assertEqual(sorted(there_and_back(score).repeats), sorted(score.repeats))

    def test_breaks_and_size(self):
        score = Score(bars=8)
        edit.part_break(score, 3, "line")
        edit.part_break(score, 5, "page")
        layout = paper.Layout(paper.Press(), score)
        self.assertEqual([(p.row.first, p.page) for p in layout.rows], [(0, 0), (3, 0), (5, 1)])
        self.assertEqual(there_and_back(score).breaks, score.breaks)
        edit.part_break(score, 5, "page")
        edit.set_setup(score, row=2)
        self.assertEqual([p.row.first for p in paper.Layout(paper.Press(), score).rows], [0, 2, 3, 5, 7])
        high = lambda: paper.Press().row(score, 0, 2).height
        was = high()
        edit.set_setup(score, size=80)
        self.assertLess(high(), was * .9)

    def test_four_voices(self):
        score = Score(bars=1)
        for voice, place in enumerate((39, 30, 35, 33)):
            edit.put(score, 0, voice, 0, WHOLE >> voice, [at_place(place)])
        row = paper.Press().row(score, 0, 1)
        self.assertEqual(sum(n.startswith("n") for n in row.heads), 4)
        self.assertEqual(content(there_and_back(score)), content(score))

    def test_new_strokes(self):
        score = Score(bars=2)
        first = edit.put(score, 0, 0, 0, 2 * Q, [at_place(35)])
        edit.put(score, 0, 0, 2 * Q, Q, [at_place(42)])
        plain = sound.notes(score)
        for art, check in (("trem", lambda got: len(got) > len(plain) + 6), ("gliss", lambda got: len(got) > len(plain) + 3),
                           ("breath", lambda got: got[0][1] < plain[0][1])):
            edit.art(score, {first.id}, art)
            self.assertTrue(check(sound.notes(score)), art)
            paper.Press().row(score, 0, 2)
            if art != "gliss":
                self.assertEqual(content(there_and_back(score)), content(score))
            edit.art(score, {first.id}, art)


class MidiIn(unittest.TestCase):
    def test_file_there_and_back(self):
        score = Score(bars=2, bpm=100)
        for n, d in enumerate((Q, Q // 2, Q // 2, 2 * Q)):
            edit.put(score, 0, 0, (0, Q, Q + Q // 2, 2 * Q)[n], d, [at_place(35 + n)])
        edit.put(score, 1, 0, 0, WHOLE, [at_place(21), at_place(25)])
        edit.tuplet(score, 0, 0, WHOLE, Q)
        for k in range(3):
            x = score.tuplets[0]
            score.events.append(edit.Event(score.fresh(), x.t + k * Q // 3, Q // 3, 0, 0, (at_place(36 + k),)))
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "a.mid")
            with open(path, "wb") as out:
                out.write(files.midi(score))
            again = midi_in.read(path)
        self.assertEqual(again.bpm, 120)          # наш файл пишет время секундами при 120
        self.assertEqual(len(again.events), len(score.events))

    def test_grid(self):
        near = lambda beat: beat * Q + 40
        rows, three = midi_in.quantize([(near(0), near(1), 60, .5), (near(1), near(1.33), 62, .5), (near(1.33), near(1.66), 64, .5),
                                        (near(1.67), near(2), 65, .5), (near(2.25), near(2.5), 67, .5)])
        self.assertEqual([a for a, _, _ in rows], [0, Q, Q + Q // 3, Q + 2 * Q // 3, 2 * Q + Q // 4])
        self.assertEqual(three, [1])

    def test_long_bass_goes_to_second_voice(self):
        score = Score(bars=1)
        midi_in.seated(score, 0, [(0, WHOLE, 60, .5)] + [(n * Q, (n + 1) * Q, 72 + n, .5) for n in range(4)])
        self.assertEqual([(e.voice, e.t // Q, e.d // Q) for e in sorted(score.events, key=lambda e: (e.voice, e.t))],
                         [(0, 0, 1), (0, 1, 1), (0, 2, 1), (0, 3, 1), (1, 0, 4)])

    def test_broken(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "a.mid")
            for bad in (b"", b"MThd", b"MThd\0\0\0\6\0\1\0\1\1\xe0", b"nope"):
                with open(path, "wb") as out:
                    out.write(bad)
                with self.assertRaises((ValueError, Exception)):
                    midi_in.read(path)


class Mix(unittest.TestCase):
    def test_gain(self):
        score = templates.make("Скрипка и рояль")
        self.assertEqual(sound.gain(score, ""), 1)
        edit.set_setup(score, mix={"": .5}, mute=["violin1"])
        self.assertEqual((sound.gain(score, ""), sound.gain(score, "violin1")), (.5, 0))
        edit.set_setup(score, mute=None, alone=["violin1"])
        self.assertEqual((sound.gain(score, ""), sound.gain(score, "violin1")), (0, 1))
        self.assertEqual(Score.parse(score.dump()).setup, score.setup)


if __name__ == "__main__":
    unittest.main()
