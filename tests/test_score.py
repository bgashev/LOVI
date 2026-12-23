"""Ноты для фортепиано: гармония, правописание, руки, длительности, гравировка и звук."""
import os
import sys
import unittest
import xml.etree.ElementTree as ET

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from lovi.analysis.score import arrange, harmony, musicxml, piano, spelling


def result(sections=None, bpm=118, key="Eb", size=4):
    plan = sections or [("Вступление", "A", "Cm Ab Eb Bb"), ("Куплет 1", "B", "Cm Ab Eb Bb/D Fm Gm7 Ab Bb"),
                        ("Припев", "C", "Cm7 Ab Ebmaj7 G7 Cm F#dim Bbsus4 Bb"), ("Финал", "D", "Cm Ab Eb Eb")]
    spb, t = 60 / bpm, 0.0
    beats, bars, chords, out = [], [], [], []
    for name, letter, line in plan:
        start = t
        for value in line.split():
            bars.append(t)
            chords.append({"start": t, "end": t + size * spb, "val": value, "st": "sure", "alt": []})
            beats += [t + k * spb for k in range(size)]
            t += size * spb
        out.append([start, t, name, letter])
    return {"duration": t, "beats": beats, "bars": bars, "chords": chords, "sections": out,
            "size": size, "bpm": {"val": str(bpm)}, "parts": [{"start": 0, "end": t, "val": key}]}


class Spelling(unittest.TestCase):
    def test_flats_and_sharps_follow_key(self):
        self.assertEqual(harmony.read("Ab").name(-3, False), "Ab")
        self.assertEqual(harmony.read("Ab").name(0, False), "Ab")     # низкая шестая в до мажоре — не соль-диез
        self.assertEqual(harmony.read("Ab").name(4, False), "G#")     # а в ми мажоре это третья ступень
        self.assertEqual(harmony.read("Abm").name(4, False), "G#m")
        self.assertEqual(harmony.read("Bb").name(-3, False), "Bb")
        self.assertEqual(harmony.read("C#m").name(3, False), "C#m")

    def test_chord_tones(self):
        names = lambda v, signs, minor=False: [spelling.text(*n) for n in harmony.read(v).spelled(signs, minor)]
        self.assertEqual(names("G7", -3), ["G", "B", "D", "F"])
        self.assertEqual(names("E", 0), ["E", "G#", "B"])
        self.assertEqual(names("Cm", -3), ["C", "Eb", "G"])

    def test_key_signature(self):
        self.assertEqual((spelling.fifths(3, False), spelling.fifths(0, True), spelling.fifths(9, True)),
                         (-3, -3, 0))


class Harmony(unittest.TestCase):
    def test_flicker_removed_and_repeats_vote(self):
        r = result([("Куплет 1", "B", "C F G C"), ("Припев", "C", "Am F"),
                    ("Куплет 2", "B", "C F G C"), ("Куплет 3", "B", "C Dm G C")])
        doubtful = r["chords"][-3]
        doubtful.update(st="doubt", alt=["Dm", "F"])
        bars, fixed = harmony.grid(r)
        self.assertEqual([b.chords[0].name(0, False) for b in bars[-4:]], ["C", "F", "G", "C"])
        self.assertGreater(fixed, 0)

    def test_checked_by_human_is_untouched(self):
        r = result([("Куплет 1", "B", "C F G C"), ("Куплет 2", "B", "C F G C"), ("Куплет 3", "B", "C F G C"),
                    ("Куплет 4", "B", "C Dm G C")])
        r["chords"][13]["st"] = "ok"
        bars, _ = harmony.grid(r)
        self.assertEqual(bars[13].chords[0].name(0, False), "Dm")


def sung(r):
    """К разбору — услышанные ноты: голос поёт тоны аккордов по долям, ниже звучит бас."""
    voice, back = [], []
    for i, (a, b) in enumerate(zip(r["beats"], r["beats"][1:])):
        chord = next((c for c in r["chords"] if c["start"] <= a + .01 < c["end"]), None)
        found = harmony.read(chord["val"]) if chord else None
        if found:
            voice.append([a, b - .03, 60 + (found.root + found.tones[i % 3]) % 12, .8])
            if i % 2 == 0:
                back.append([a, b, 36 + found.root % 12, .7])
    r["heard"] = {"voice": voice, "back": back, "ear": 2}
    return r


class Arrangement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scores = {}
        for level in arrange.LEVELS:
            cls.scores[level] = arrange.arrange(sung(result()), level)

    def test_measures_are_full(self):
        for level, score in self.scores.items():
            for m in score.measures:
                for hand in (m.right, m.left):
                    self.assertEqual(sum(n.length for n in hand), m.beats * 4, (level, m.number))
                    self.assertEqual([n.start for n in hand],
                                     list(np.cumsum([0] + [n.length for n in hand[:-1]])))

    def test_hands_are_playable_and_do_not_cross(self):
        for level, score in self.scores.items():
            for m in score.measures:
                for hand in (m.right, m.left):
                    for note in hand:
                        if note.pitches and not note.roll:
                            highs = [p[0] for p in note.pitches]
                            self.assertLessEqual(max(highs) - min(highs), 12, (level, m.number))
                low = [p[0] for n in m.left for p in n.pitches]
                high = [p[0] for n in m.right for p in n.pitches]
                if low and high:
                    self.assertLessEqual(max(low), max(high))
                    self.assertGreaterEqual(min(high), 55)
                    self.assertGreaterEqual(min(low), 36)

    def test_spelling_matches_pitch(self):
        for score in self.scores.values():
            for m in score.measures:
                for note in m.right + m.left:
                    for midi, step, alter in note.pitches:
                        self.assertEqual(spelling.pc(step, alter), midi % 12)

    def test_three_kinds(self):
        self.assertEqual(list(arrange.LEVELS.values()), ["Легко", "Как в песне", "Аккорды"])
        self.assertEqual([arrange.level_of(v) for v in (1, 2, 3, 4, 5, None, "x", 9)], [1, 4, 4, 4, 5, 4, 4, 4])

    def test_easy_is_one_line_with_eighths_and_bass(self):
        for m in self.scores[1].measures:
            for n in m.right + m.left:
                self.assertLessEqual(len(n.pitches), 1)
                self.assertEqual(n.start % 2, 0)
        tune = [n.pitches[0][0] % 12 for m in self.scores[1].measures for n in m.right if n.pitches and not n.tie_from]
        heard = [n[2] % 12 for n in sung(result())["heard"]["voice"]]
        self.assertEqual(tune[:8], heard[:8])

    def test_low_voice_is_written_above_left_hand(self):
        from lovi.analysis.score import record
        line = [(i, i + 1, 50 + i % 5, .9) for i in range(20)]
        self.assertGreaterEqual(min(n[2] for n in record.comfortable(line)), 60)

    def test_every_tempo_and_meter(self):
        for size, bpm in ((3, 60), (4, 190), (2, 120), (6, 90)):
            for level in arrange.LEVELS:
                score = arrange.arrange(sung(result(bpm=bpm, size=size)), level)
                for m in score.measures:
                    self.assertEqual(sum(n.length for n in m.right), m.beats * 4)
                ET.fromstring(musicxml.write(score).split("\n", 1)[1])

    def test_pieces(self):
        for total in (8, 12, 16, 24):
            for start in range(total):
                for length in range(1, total - start + 1):
                    parts = arrange.pieces(start, length, total)
                    self.assertEqual(sum(p[1] for p in parts), length, (start, length, total))


class Sound(unittest.TestCase):
    def test_piano_renders_in_time(self):
        score = arrange.arrange(result([("Куплет", "A", "C G Am F")], bpm=120, key="C"), 5)
        audio, starts = piano.render(score)
        self.assertEqual(starts[:3], [0.0, 2.0, 4.0])
        self.assertLess(np.abs(audio).max(), .9)
        loud = np.sqrt((audio[:, :piano.RATE * 8] ** 2).mean())
        self.assertGreater(loud, .01)


class Engraving(unittest.TestCase):
    def test_noteheads_are_drawn(self):
        """В Verovio 6.5 поменялось устройство значков, и ноты остались без головок."""
        from lovi.analysis.score import engrave
        page = engrave.layout(musicxml.write(arrange.arrange(result(), 1)), engrave.Options())[0]
        root = ET.fromstring(page.svg)
        heads = [g for g in root.iter() if g.get("class") == "notehead"]
        self.assertTrue(heads)
        self.assertTrue(all(any(x.tag.endswith("path") for x in g.iter()) for g in heads))

    def test_pages_and_pdf(self):
        try:
            import verovio  # noqa: F401
        except ImportError:
            self.skipTest("нет verovio")
        import tempfile
        from PySide6.QtWidgets import QApplication
        from lovi.analysis.score import engrave
        QApplication.instance() or QApplication([])
        score = arrange.arrange(result(), 5)
        options = engrave.Options(title="Проверка")
        pages = engrave.layout(musicxml.write(score), options)
        self.assertEqual(sum(len(p.measures) for p in pages), len(score.measures))
        words = " ".join(t[4] for p in pages for t in p.texts)
        self.assertIn("Припев", words)
        self.assertIn("Ab", words)
        self.assertFalse([c for c in words if 0xE000 <= ord(c) <= 0xF8FF], "значки без шрифта")
        for page in pages:
            for _, box in page.measures:
                self.assertTrue(0 <= box.left() < box.right() <= page.width)
                self.assertTrue(0 <= box.top() < box.bottom() <= page.height)
        with tempfile.TemporaryDirectory() as folder:
            target = os.path.join(folder, "a.pdf")
            engrave.pdf(target, [(pages, options)])
            with open(target, "rb") as file:
                self.assertEqual(file.read(4), b"%PDF")

    def test_layout_in_both_threads(self):
        """Партитура раскладывается в фоне, а PDF — в главном потоке: работать должны оба."""
        import threading
        from PySide6.QtWidgets import QApplication
        from lovi.analysis.score import engrave
        QApplication.instance() or QApplication([])
        xml = musicxml.write(arrange.arrange(result(), 1))
        got = [len(engrave.layout(xml, engrave.Options()))]
        worker = threading.Thread(target=lambda: got.append(len(engrave.layout(xml, engrave.Options()))))
        worker.start()
        worker.join()
        self.assertEqual(len(got), 2)
        self.assertEqual(got[0], got[1])

    def test_fonts_from_cyrillic_folder(self):
        """Русское имя пользователя на Windows не должно ломать ноты."""
        import shutil
        import tempfile
        import verovio
        from lovi.analysis.score import engrave
        folder = tempfile.mkdtemp(prefix="lovi-test-")
        data = os.path.join(folder, "Пользователь Влад", "data")
        shutil.copytree(os.path.join(os.path.dirname(verovio.__file__), "data"), data)
        try:
            kit = engrave._toolkit(data)
            self.assertTrue(kit.loadData(musicxml.write(arrange.arrange(result(), 1))))
            self.assertIn("<svg", kit.renderToSVG(1))
        finally:
            shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
