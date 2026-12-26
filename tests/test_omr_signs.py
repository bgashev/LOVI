"""Сканер нот: знаки по правилам письма. Всё на маленьких придуманных примерах, без чужих страниц."""
import os
import tempfile
import types
import unittest
from fractions import Fraction

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np

from lovi.notation import files
from lovi.omr import words
from lovi.omr.reader import front, net, signs, square, trace
from lovi.omr.reader.vocab import TUPLETS
from lovi.omr.reader.write import Event, _duration, _no_fermata_inside, _number_endings


def page(*staves, sp=10.0):
    """Лист из станов [(верх, система)] и пустых тактов во всю ширину."""
    syms, made, systems = [], [], {}
    for k, (y, system) in enumerate(staves):
        syms.append(front.Sym(i=k, cls="measure", post={}, p=1.0, n=1, box=(0, y, 600, y + 4 * sp), staff=k, bar=0))
        made.append(front.Staff(bars=[k], sp=sp, y0=y, y1=y + 4 * sp, x0=0, x1=600, system=system))
        systems.setdefault(system, []).append(k)
    layout = front.Layout(syms=syms, staves=made, systems=[front.System(staves=s, columns=[[0]] * len(s)) for s in systems.values()],
                          sp=sp, width=600, height=800)
    return types.SimpleNamespace(layout=layout, tok={})


def put(rd, cls, x, y, wide=12, high=10, staff=0, p=1.0, real=1.0, pos=None, sure=1.0):
    s = front.Sym(i=len(rd.layout.syms), cls=cls, post={}, p=p, n=1, box=(x - wide / 2, y - high / 2, x + wide / 2, y + high / 2), staff=staff, bar=0)
    rd.layout.syms.append(s)
    rd.tok[s.i] = {"real": {"p": real}, "cls": {"v": cls, "p": 1.0}}
    if pos is not None:
        rd.tok[s.i]["pos"] = {"v": pos, "p": sure, "det": None}
    return s


def dots(mask, x0, x1, y, step):
    for x in np.arange(x0, x1, step):
        mask[int(y):int(y) + 3, int(x):int(x) + 3] = True


def note(x, typ="16th", dots=0, onset=0.0, sure=1.0, **more):
    beat, frac = np.full(16, .001), np.full(48, .001)
    beat[int(onset)], frac[round((onset - int(onset)) * 48) % 48] = .98, .95
    odds = np.full(len(TUPLETS), .001)
    odds[0] = .99
    return Event(x=x, kind="note", typ=typ, dots=dots, onset=onset, onset_p=1.0, sure=sure, dist={"tup": odds, "beat": beat, "frac": frac}, **more)


class Peaks(unittest.TestCase):
    def test_note_in_the_very_middle_of_a_bar(self):
        obj = np.full((9, 9), -9.0)
        size = np.full((2, 9, 9), np.log(3.0))
        obj[4, 4], obj[5, 4] = 9.0, 8.0                 # рамка такта и головка на соседних клетках
        size[:, 4, 4] = np.log(40.0)
        ys, xs, _ = net.hidden(obj, size, (np.array([4]), np.array([4])))
        self.assertEqual([(int(y), int(x)) for y, x in zip(ys, xs)], [(5, 4)])

    def test_same_sign_is_not_doubled(self):
        obj = np.full((9, 9), -9.0)
        obj[4, 4], obj[5, 4] = 9.0, 8.0
        size = np.full((2, 9, 9), np.log(3.0))
        self.assertEqual(len(net.hidden(obj, size, (np.array([4]), np.array([4])))[0]), 0)


class Systems(unittest.TestCase):
    def test_torn_paper_edge_is_not_ink(self):
        dark = np.zeros((400, 300), bool)
        dark[:, :6] = True
        for y in range(100, 141, 10):
            dark[y, 40:280] = True
        clean = front._unedge(dark)
        self.assertFalse(clean[:, :6].any())
        self.assertTrue(clean[100, 40:280].all())

    def test_staff_reaching_the_edge_stays(self):
        dark = np.zeros((400, 300), bool)
        dark[100:141:10] = True
        dark[100:141, 0] = True
        self.assertTrue((front._unedge(dark) == dark).all())


class Sheet(unittest.TestCase):
    def test_frame_never_cuts_staves_off(self):
        from PIL import Image

        from lovi.omr import session
        data = np.full((1400, 1000, 3), 255, np.uint8)
        for top in range(120, 1300, 200):
            for n in range(5):
                data[top + 12 * n:top + 12 * n + 2, 80:920] = 0
        image = Image.fromarray(data)
        self.assertTrue(session.cut(image, [(0, .5), (1, .5), (1, 1), (0, 1)]))
        self.assertFalse(session.cut(image, [(.02, .02), (.98, .02), (.98, .98), (.02, .98)]))
        for y in (20, 24, 28, 32, 36, 1340, 1344, 1348, 1352, 1356):       # «линейки» на столе: короткие и с другим промежутком
            data[y:y + 2, 40:360] = 0
        self.assertFalse(session.cut(Image.fromarray(data), [(.02, .05), (.98, .05), (.98, .93), (.02, .93)]))

    def test_blur_is_noticed_before_reading_breaks(self):
        """Мягкий снимок программа теперь замечает сама, чёткий не трогает."""
        from PIL import Image, ImageFilter

        from lovi.omr import paper
        data = np.full((1800, 1270, 3), 235, np.uint8)
        for top in range(120, 1700, 190):
            for n in range(5):
                data[top + 12 * n:top + 12 * n + 2, 80:1190] = 40
            for x in range(120, 1160, 70):
                data[top + 14:top + 25, x:x + 15] = 30
        sharp = Image.fromarray(data)
        self.assertEqual(paper.spots(paper.quality(sharp)[0]), [])
        self.assertTrue(paper.spots(paper.quality(sharp.filter(ImageFilter.GaussianBlur(4)))[0]))

    def test_unread_page_is_never_lost_silently(self):
        """Не прочиталась вторая страница: первое нажатие показывает её, собираем без неё только по второму."""
        import types

        from lovi.omr import desk, session
        good, bad = types.SimpleNamespace(result={"bars": []}), types.SimpleNamespace(result=None)
        gone, said = [], []
        shot = types.SimpleNamespace(pages=[good, bad, good], holes=[], busy=False, resting=False, good=[good, good],
                                     gather=lambda: ("ноты", []), close_link=lambda **_: None)
        shot.lost = session.Session.lost.fget(shot)
        self.assertEqual(shot.lost, [2])
        view = types.SimpleNamespace(session=shot, wish=False, warned=(), picked=None, sorry=said.append, shutdown=lambda: None,
                                     done=types.SimpleNamespace(emit=lambda *a: gone.append(a)))
        cls = next(c for c in vars(desk).values() if isinstance(c, type) and "gather" in vars(c) and c is not desk.Session)
        cls.gather(view)
        self.assertEqual((gone, view.picked), ([], bad))
        self.assertIn("Страница 2", said[0])
        cls.gather(view)
        self.assertEqual(len(gone), 1)


class Trace(unittest.TestCase):
    """Ни одна поправка не проходит молча."""

    @staticmethod
    def read(e, **was):
        e.read = {"typ": e.typ, "dots": e.dots, "tup": e.tup, "voice": e.voice, "grace": e.grace, "chord": e.chord,
                  "step": e.step, "octave": e.octave, "pos": 0, "place": 0, **was}
        e.dur = _duration(e.typ, e.dots, e.tup)
        return e

    def look(self, events, voices=None, before=None):
        kept = voices or {1: events}
        return trace.bar(0, 0, {"read": events, "voices": kept, "sp": 10.0}, before or {}, _duration, Fraction(4))

    def test_untouched_bar_is_silent(self):
        notes = [self.read(note(x, "quarter")) for x in (0, 50, 100, 150)]
        self.assertEqual(self.look(notes), ([], (True, True)))

    def test_changed_length_and_lost_note_are_told(self):
        notes = [self.read(note(x, "quarter")) for x in (0, 50, 100, 150, 200)]
        notes[0].read["typ"] = "eighth"
        fixes, (clean, fits) = self.look(notes, {1: notes[:4]})
        self.assertEqual({one["kind"] for one in fixes}, {"gone", "length"})
        self.assertEqual((clean, fits), (False, True))
        said = " / ".join(trace.say(one) for one in trace.together(fixes))
        self.assertIn("на листе восьмая, стало четверть", said)
        self.assertTrue(said.startswith("не вошло в такт: до, четверть"))

    def test_renumbered_voice_is_not_a_change_but_a_moved_note_is(self):
        notes = [self.read(note(x, "quarter", voice=2), voice=1) for x in (0, 50, 100, 150)]
        self.assertEqual(self.look(notes, {2: notes})[0], [])
        notes[3].read["voice"] = 2
        self.assertEqual([one["kind"] for one in self.look(notes, {2: notes})[0]], ["voice"])


    def test_silent_voice_does_not_push_notes_out(self):
        """Пауза на весь такт у молчащего голоса, прочитанная среди нот поющего."""
        from lovi.omr.reader.write import _chop, _voices
        notes = [note(20 * k, "eighth", onset=k / 2) for k in range(8)]
        made = _voices([*notes[:4], Event(x=70, kind="mrest"), *notes[4:]], 10.0, bar_len=Fraction(4))
        kept = [e for evs in made.values() for e in _chop(evs, Fraction(4)) if e.kind == "note"]
        self.assertEqual(len(kept), 8)
        self.assertEqual(sorted(len([e for e in evs if e.kind == "mrest"]) for evs in made.values()), [0, 1])

    def test_little_staff_beside_the_line_is_not_music_of_the_bar(self):
        rd = page((200, 0))
        small = [put(rd, "note_32nd", 100 + 12 * k, 130, wide=9, high=8, pos=-2) for k in range(4)]
        big = put(rd, "note_quarter", 300, 130, wide=13, high=10, pos=18)       # настоящая высокая нота
        signs.mend(rd)
        self.assertTrue(all(rd.tok[s.i].get("inset") for s in small))
        self.assertGreaterEqual(rd.tok[big.i]["real"]["p"], .5)

    def test_head_under_the_middle_of_a_beam_keeps_its_size(self):
        kinds = np.full(14, net.CLASSES.index("note_16th"))
        boxes = np.array([[20 * k, 0, 20 * k + 12, 10] for k in range(14)], float)
        boxes[5] = [80, -2, 132, 14]
        net.Detector.fitted(np.arange(14), boxes, kinds)
        self.assertEqual([boxes[5][0], boxes[5][2]], [100, 112])


class Clef(unittest.TestCase):
    """Какой ключ действует в начале такта."""

    def state(self, *signs_, said="bass", before="G2"):
        from lovi.omr.reader import write
        rd = page((200, 0))
        rd.tok[0] = {"real": {"p": 1.0}, "cls": {"v": "measure", "p": 1.0}, "key": {"v": 0}, "time": {"v": None}, "clef": {"v": said}}
        for cls, x in signs_:
            put(rd, cls, x, 220)
        return write._bar_state(rd, 0, 0, {"key": 0, "time": "4/4", "clef": before})["clef"]

    def test_second_clef_right_after_the_first_wins(self):
        self.assertEqual(self.state(("clef_F4", 20), ("clef_G2", 60), ("note_eighth", 120), said="F4"), "G2")

    def test_clef_inside_the_bar_does_not_reach_back(self):
        self.assertEqual(self.state(("note_eighth", 60), ("clef_F4", 120), ("note_eighth", 200), said="F4"), "G2")
        self.assertEqual(self.state(("clef_G2", 20), ("note_eighth", 60), ("clef_F4", 120), ("note_eighth", 200), said="F4"), "G2")

    def test_plain_bar_keeps_what_was_read(self):
        self.assertEqual(self.state(("note_eighth", 60), said="F4"), "F4")


class Third(unittest.TestCase):
    def test_extra_voice_finds_a_place_or_is_reported(self):
        from lovi.omr import join
        body = "".join(f"<note><pitch><step>{step}</step><octave>4</octave></pitch><duration>{long}</duration><voice>{n}</voice><staff>1</staff></note>"
                       f"<backup><duration>{long}</duration></backup>" for n, (step, long) in enumerate(zip("CDEFGA", (8, 6, 4, 3, 2, 1)), 1))
        head = "<attributes><divisions>2</divisions><time><beats>4</beats><beat-type>4</beat-type></time><staves>2</staves></attributes>"
        xml = ('<score-partwise><part-list><score-part id="P1"><part-name>Piano</part-name></score-part></part-list><part id="P1">'
               f'<measure number="1">{head}{body}</measure></part></score-partwise>')
        lost = []
        score = join.score_of(xml, lost)
        self.assertEqual(sum(len(e.pitches) for e in score.events) + len(lost), 6)      # ни одна не пропала молча
        self.assertTrue(lost)
        page = {"xml": xml, "bars": [((0, 0, 1, 1), .99)], "head": {}}
        self.assertEqual(join.together([page])[1][0][3][0]["kind"], "gone")


class Signs(unittest.TestCase):
    def test_wild_height_returns_to_its_place(self):
        rd = page((100, 0))
        for x, pos in ((50, 2), (90, 0), (130, -2)):
            put(rd, "note_quarter", x, 120 - 5 * pos, pos=pos)
        wild = put(rd, "note_quarter", 170, 145, pos=24, sure=.4)
        far = put(rd, "note_quarter", 210, 70, pos=10, sure=.99)
        signs.heights(rd)
        self.assertEqual(rd.tok[wild.i]["pos"]["v"], -5)
        self.assertEqual(rd.tok[far.i]["pos"]["v"], 10)     # добавочные линейки сверху — на своём месте

    def test_star_read_as_sf_is_a_pedal(self):
        rd = page((100, 0), (200, 0), (400, 1), (500, 1))
        put(rd, "pedal", 60, 270, 32, 18, staff=1)
        star = put(rd, "dynam_sf", 160, 272, 14, 14, staff=2, p=.3, real=.6)
        loud = put(rd, "dynam_sf", 160, 172, 14, 14, staff=0, p=.3, real=.6)
        signs.pedals(rd)
        self.assertEqual((signs.cls(rd, star), star.staff), ("pedal", 1))
        self.assertEqual(signs.cls(rd, loud), "dynam_sf")

    def test_octave_lasts_while_the_dots_go(self):
        rd, mask = page((100, 0), (200, 0)), np.zeros((800, 600), bool)
        mask[52:70, 38:50] = True                           # «8»
        dots(mask, 56, 300, 60, 7)
        mask[58:66, 150:172] = True                         # лига легла на точки
        for x in (80, 200, 280, 400):
            put(rd, "note_quarter", x, 95, pos=5)
        signs.octaves(rd, mask)
        line = [s for s in rd.layout.syms if s.cls == "octave_8a"]
        self.assertEqual(len(line), 1)
        self.assertEqual(line[0].staff, 0)
        self.assertTrue(280 < line[0].box[2] < 320)

    def test_specks_are_not_an_octave(self):
        rd, mask = page((100, 0)), np.zeros((800, 600), bool)
        random = np.random.default_rng(3)
        for x in range(50, 300, 8):
            y = 60 + int(random.integers(-4, 5))
            mask[y:y + 3, x + int(random.integers(-3, 4)):][:, :3] = True
        put(rd, "note_quarter", 100, 95, pos=5)
        signs.octaves(rd, mask)
        self.assertFalse([s for s in rd.layout.syms if s.cls.startswith("octave")])


class Rhythm(unittest.TestCase):
    def test_wrong_length_is_mended_only_when_doubted(self):
        def bar(sure):
            return [note(0, "16th", 1, 0.0, sure), note(30, "16th", 0, .75), note(60, "quarter", 0, 1.0)]
        line = bar(.95)
        self.assertTrue(square.retype(line, 2, _duration))
        self.assertEqual((line[0].typ, line[0].dots), ("eighth", 1))
        self.assertFalse(square.retype(bar(.9999), 2, _duration))    # пропавшую ноту длительностью не прячем

    def test_three_with_an_arc_is_not_a_fermata(self):
        line = [note(n * 20, "eighth", marks=["fermata"] if n else []) for n in range(3)]
        for e, mark in zip(line, ("start", "", "stop")):
            e.tup, e.tuplet_mark = "3/2", mark
        _no_fermata_inside(line)
        self.assertEqual([e.marks for e in line], [[], [], ["fermata"]])

    def test_unread_ending_gets_its_number(self):
        bars = [{"staves": [{"marks": {"endings": ends}}]} for ends in ([("1", 0)], [(None, 0)], [], [], [], [], [], [(None, 0)])]
        _number_endings([bars])
        self.assertEqual([b["staves"][0]["marks"]["endings"][0][0] for b in bars if b["staves"][0]["marks"]["endings"]], ["1", "2", "1"])


class Words(unittest.TestCase):
    def test_terms_survive_bad_reading(self):
        self.assertEqual(words.direction("poco rif."), "poco rit.")
        self.assertEqual(words.direction("aceel,"), "accel.")
        self.assertEqual(words.direction("Molto vivace"), "Molto vivace")
        self.assertIsNone(words.direction("CHERRY ALLEY"))
        self.assertIsNone(words.direction("gence from the books of the other pupils"))

    def test_syllables(self):
        got = words.syllables([("slow-Iy", 0, 70), ("ba", 100, 120), ("-", 130, 134), ("by!", 150, 180)])
        self.assertEqual([(t, k) for t, _, k in got], [("slow", "begin"), ("ly", "end"), ("ba", "begin"), ("by!", "end")])

    def test_melisma_keeps_the_order(self):
        parts = [("Я", 10, "single"), ("пой", 100, "begin"), ("ду", 160, "end")]
        got = words.settle(parts, [12, 40, 70, 98, 161], 30)
        self.assertEqual({n: one[0] for n, one in got.items()}, {0: "Я", 3: "пой", 4: "ду"})


class Score(unittest.TestCase):
    def opened(self, bars, extra=""):
        note_ = "<note><pitch><step>{}</step><octave>{}</octave></pitch><duration>4</duration><voice>{}</voice><type>whole</type><staff>{}</staff></note>"
        attrs = "<attributes><divisions>1</divisions><time><beats>4</beats><beat-type>4</beat-type></time>{}</attributes>"
        piano = "".join(f"<measure number='{n + 1}'>{attrs.format('<staves>2</staves>') if not n else ''}{note_.format('C', 5, 1, 1)}{more}<backup><duration>4</duration></backup>"
                        f"<direction><direction-type><pedal type='start'/></direction-type><staff>2</staff></direction>{note_.format('C', 3, 5, 2)}</measure>"
                        for n, more in enumerate(bars))
        text = (f"<score-partwise><part-list><score-part id='P1'><part-name>Voice</part-name></score-part><score-part id='P2'><part-name>Part 2</part-name></score-part></part-list>"
                f"<part id='P1'><measure number='1'>{attrs.format('')}{note_.format('E', 5, 1, 1)}</measure></part><part id='P2'>{piano}</part></score-partwise>")
        with tempfile.NamedTemporaryFile("w", suffix=".musicxml", delete=False, encoding="utf-8") as out:
            out.write(text)
        self.addCleanup(os.unlink, out.name)
        return files.from_musicxml(out.name)

    def test_voice_pedal_and_odd_ending(self):
        lift = "<direction><direction-type><pedal type='stop'/></direction-type><staff>2</staff></direction>"
        volta = "<barline location='left'><ending number='x' type='start'/></barline><barline location='right'><ending number='x' type='stop'/></barline>"
        score = self.opened([lift, volta])
        self.assertEqual([key for key, _ in score.parts], ["voice"])
        self.assertEqual(len([s for s in score.spans if s.kind == "pedal"]), 1)     # снята у правой руки, взята у левой
        self.assertEqual([v[2] for v in score.voltas], [1])


if __name__ == "__main__":
    unittest.main()
