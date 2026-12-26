"""Нотный редактор: мышь, клавиши, отмена, черновик, звук."""
import os
import tempfile
from pathlib import Path
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QFontDatabase
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

APP = QApplication.instance() or QApplication([])
from lovi import widgets as _w  # noqa: E402
_w._still = False                 # на серверах анимации выключены

from lovi.notation import model  # noqa: E402
from lovi.notation.model import Q, spell  # noqa: E402


class Host:
    settings = {}


class Box(QWidget):
    def __init__(self):
        super().__init__()
        self.host = Host()

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return mock.MagicMock()


class Screen(unittest.TestCase):
    def setUp(self):
        from lovi.notation import page
        self.home = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        patch = mock.patch.object(page.store, "data_dir", lambda: Path(self.home.name))
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(self.home.cleanup)
        for path in os.listdir("lovi/fonts") if os.path.isdir("lovi/fonts") else ():
            if path.endswith(".ttf"):
                QFontDatabase.addApplicationFont("lovi/fonts/" + path)
        self.box = Box()
        self.box.resize(1220, 820)
        self.page = page.NotesPage(self.box)
        self.page.piano.ping = lambda *a, **k: None
        self.page.setGeometry(0, 0, 1220, 820)
        self.box.show()
        self.page.show()
        self.page.arrange()
        APP.processEvents()

    def tearDown(self):
        self.page.shutdown()
        self.box.close()

    def shot(self, name):
        if os.environ.get("LOVI_SHOTS"):
            for _ in range(30):
                QTest.qWait(8)
            self.page.grab().save(os.path.join(os.environ["LOVI_SHOTS"], name + ".png"))

    def test_numbers_roll_and_sound_has_its_button(self):
        """Темп катится цифрами, у звука своя кнопка, у инструментов в «Составе» значки."""
        page = self.page
        page.toggle_song()
        APP.processEvents()
        roll = page.song.rolls["bpm"]
        now = roll.now
        page.on_song("bpm+")
        self.assertEqual((roll.was, roll.now, roll.up), (now, str(int(now) + 1), True))
        QTest.qWait(90)
        self.assertTrue(0 < roll.t < 1)
        self.shot("notes_roll")
        QTest.qWait(300)
        self.assertEqual(roll.t, 1.0)
        page.on_song("size-")
        self.assertFalse(page.song.rolls["size"].up)
        self.assertTrue(all(callable(row[2]) for row in page.band_entries()))
        page.tone_btn.click()
        self.assertTrue(page.sounds.isVisible() and page.song.isHidden())
        self.shot("notes_tone")
        page.tone_btn.click()
        self.assertTrue(page.sounds.isHidden())

    def test_empty_part_is_composed_with_one_click(self):
        """На пустом стане стоит кнопка: одно нажатие — и партия написана, ещё одно — другой вариант."""
        from lovi.notation import compose, edit
        page = self.page
        page.do(lambda: edit.set_parts(page.score, [("cello", 1)]))
        APP.processEvents()
        self.assertFalse(page.invites)                         # сочинять не под что
        for n, (bass, tune) in enumerate(((48, 76), (45, 72), (41, 69), (43, 71))):
            t = n * 4 * Q
            page.do(lambda: edit.put(page.score, 1, 0, t, 4 * Q, [spell(bass, 0), spell(bass + 7, 0)]))
            page.do(lambda: edit.put(page.score, 0, 0, t, 2 * Q, [spell(tune, 0)]))
            page.do(lambda: edit.put(page.score, 0, 0, t + 2 * Q, 2 * Q, [spell(tune - 2, 0)]))
        self.assertEqual(list(page.invites), [2])
        QTest.qWait(260)
        self.shot("notes_invite")
        page.invites[2].click()
        first = page.notes_of(2)
        self.assertGreater(len(first), 3)
        self.assertEqual(page.invites[2].text(), "Другой вариант")
        QTest.qWait(200)
        self.shot("notes_invite_done")
        page.invites[2].click()
        self.assertNotEqual(page.notes_of(2), first)
        page.undo()
        page.undo()
        self.assertFalse(page.notes_of(2))
        self.assertEqual(page.invites[2].text(), "Сочинить")

    def test_only_one_panel_at_a_time(self):
        """Окошки сменяют друг друга: открыто всегда одно, закрытое тает снимком."""
        page = self.page
        for go, panel in ((page.toggle_look, page.looks), (page.toggle_song, page.song), (page.toggle_sounds, page.sounds),
                          (page.toggle_mixer, page.mixer)):
            go()
            self.assertEqual([x for x in page.panels if not x.isHidden()], [panel])
            QTest.qWait(40)
        QTest.qWait(420)
        self.assertIsNone(page.mixer.graphicsEffect())         # доехало и стало обычным
        page.toggle_mixer()
        self.assertTrue(page.mixer.isHidden())
        page.toggle_look()
        page.escape()
        self.assertTrue(page.looks.isHidden())

    def test_last_chord_is_taken_not_struck(self):
        """Точка пьесы: акцент не прибавляет удара, звуки входят снизу вверх, аккорд посреди пьесы не тронут."""
        from lovi.notation import edit, sound
        score = model.Score(bars=3)
        for t in (0, 2 * 4 * Q):
            chord = edit.put(score, 1, 0, t, 3 * Q, [spell(m, 1) for m in (40, 47, 56, 59, 64)])
            edit.swap(score, chord, edit.moved(chord, arts=("acc",)))
            edit.put(score, 1, 0, t + 3 * Q, Q, [spell(52, 1)]) if not t else None
        rows = sound.notes(score)
        first, last = rows[:5], rows[-5:]
        self.assertLess(max(n[3] for n in last), max(n[3] for n in first) - .1)
        self.assertEqual([n[2] for n in last], [40, 47, 56, 59, 64])
        self.assertTrue(.05 < last[-1][0] - last[0][0] < .12)
        self.assertEqual(first[0][0], first[-1][0])

    def test_flag_of_grace_is_not_a_note(self):
        from types import SimpleNamespace as N
        from lovi.omr.reader.write import _lone_graces
        small = lambda x, typ: N(kind="note", grace="acc", x=x, typ=typ, chord=0, voice=1)
        one, ghost = small(268.4, "eighth"), small(269.7, "16th")
        some = [one, ghost, N(kind="note", grace="none", x=293.0, typ="half", chord=0, voice=1)]
        _lone_graces(some, 11.1)
        self.assertEqual((len(some), some[0].grace), (2, "unacc"))
        some = [small(820.2, "16th"), small(834.1, "16th")]
        _lone_graces(some, 11.1)
        self.assertEqual(len(some), 2)

    def point(self, t, staff, place):
        placed, x = self.page.layout_.spot(t)
        s = self.page.sheet
        c = s.corner(placed.page)
        return QPointF(c.x() + x * s.k, c.y() + (placed.y + placed.row.y_of(staff, place)) * s.k).toPoint()

    def click(self, t, staff, place, mods=Qt.NoModifier):
        QTest.mouseClick(self.page.sheet, Qt.LeftButton, mods, self.point(t, staff, place))

    def keys(self, line):
        for c in line:
            QTest.keyClick(self.page, c)

    def line(self, staff=0, voice=0):
        return [(e.t // (Q // 4), e.d // (Q // 4), [p.midi for p in e.pitches]) for e in self.page.score.line(staff, voice)]

    def test_click_places_notes_exactly(self):
        self.click(0, 0, 35)                # до второй октавы
        self.click(Q, 0, 37)
        self.click(Q, 0, 39)                # тот же миг: аккорд
        self.click(2 * Q, 1, 21)
        self.assertEqual(self.line(), [(0, 4, [72]), (4, 4, [76, 79])])
        self.assertEqual(self.line(1), [(8, 4, [48])])
        self.shot("notes_pen")

    def test_every_place_on_the_staff(self):
        """Клик по любой ступени обоих станов ставит именно её."""
        for staff, places in ((0, range(26, 44)), (1, range(12, 27))):
            for place in places:
                self.page.score.events = []
                self.page.relay()
                self.click(4 * Q, staff, place)
                made = [e for e in self.page.score.events]
                self.assertEqual([(e.staff, e.t, e.pitches[0].place) for e in made], [(staff, 4 * Q, place)])

    def test_letters_octaves_lengths_rests(self):
        self.keys("cdef")
        self.keys("4")
        self.keys("g0a")
        self.assertEqual(self.line(), [(0, 4, [72]), (4, 4, [74]), (8, 4, [76]), (12, 4, [77]), (16, 2, [79]), (20, 2, [81])])
        QTest.keyClick(self.page, Qt.Key_C, Qt.ShiftModifier)
        self.assertEqual(self.line()[-1], (20, 2, [81, 84]))

    def test_undo_redo(self):
        self.keys("cde")
        whole = self.page.score.snapshot()
        for _ in range(3):
            QTest.keyClick(self.page, Qt.Key_Z, Qt.ControlModifier)
        self.assertEqual(self.page.score.events, [])
        for _ in range(3):
            QTest.keyClick(self.page, Qt.Key_Y, Qt.ControlModifier)
        self.assertEqual(self.page.score.snapshot(), whole)

    def test_select_drag_and_arrows(self):
        self.keys("cdef")
        QTest.keyClick(self.page, Qt.Key_Escape)
        self.page.escape() if self.page.pen else None
        self.assertFalse(self.page.pen)
        self.click(Q, 0, 36)
        self.assertEqual(self.page.one()[1].midi, 74)
        self.assertFalse(self.page.card.isHidden())
        self.shot("notes_card")
        QTest.keyClick(self.page, Qt.Key_Up)
        self.assertEqual(self.line()[1][2], [75])
        QTest.keyClick(self.page, Qt.Key_Up, Qt.ControlModifier)
        self.assertEqual(self.line()[1][2], [87])
        QTest.keyClick(self.page, Qt.Key_Down, Qt.ControlModifier)
        # тянем мышью на две ступени вверх
        e = self.page.score.get(next(iter(self.page.picked)))
        a = self.point(e.t, 0, e.pitches[0].place)
        b = self.point(e.t, 0, e.pitches[0].place + 2)
        QTest.mousePress(self.page.sheet, Qt.LeftButton, Qt.NoModifier, a)
        QTest.mouseMove(self.page.sheet, b)
        QTest.mouseRelease(self.page.sheet, Qt.LeftButton, Qt.NoModifier, b)
        self.assertEqual(self.page.one()[1].place, e.pitches[0].place + 2)
        QTest.keyClick(self.page, Qt.Key_Z, Qt.ControlModifier)
        self.assertEqual(self.line()[1][2], [75])

    def test_drag_in_time(self):
        self.keys("c")
        self.page.toggle_pen()
        a, b = self.point(0, 0, 35), self.point(2 * Q, 0, 35)
        QTest.mousePress(self.page.sheet, Qt.LeftButton, Qt.NoModifier, a)
        QTest.mouseMove(self.page.sheet, (a + b) / 2)
        QTest.mouseMove(self.page.sheet, b)
        QTest.mouseRelease(self.page.sheet, Qt.LeftButton, Qt.NoModifier, b)
        self.assertEqual(self.line(), [(8, 4, [72])])

    def test_triplet_voice_tie_slur_copy(self):
        self.keys("4")
        QTest.keyClick(self.page, Qt.Key_3, Qt.ControlModifier)
        self.keys("cde")
        self.assertEqual([(e.t, e.d) for e in self.page.score.line(0, 0)], [(0, Q // 3), (Q // 3, Q // 3), (2 * Q // 3, Q // 3)])
        self.page.set_voice(1)
        self.page.caret = 0
        self.keys("7e")
        self.assertEqual(len(self.page.score.line(0, 1)), 1)
        QTest.keyClick(self.page, Qt.Key_A, Qt.ControlModifier)
        self.page.picked = {e.id: None for e in self.page.score.line(0, 0)}
        self.page.paint_state()
        self.keys("s")
        self.assertEqual(len(self.page.score.slurs), 1)
        QTest.keyClick(self.page, Qt.Key_C, Qt.ControlModifier)
        self.page.picked, self.page.caret, self.page.pen = {}, 4 * Q, True
        QTest.keyClick(self.page, Qt.Key_V, Qt.ControlModifier)
        self.assertEqual(len(self.page.score.tuplets), 2)
        self.assertEqual(len(self.page.score.slurs), 2)
        self.shot("notes_mix")

    def test_russian_layout(self):
        """Клавиша «С» в русской раскладке — та же латинская C."""
        from PySide6.QtGui import QKeyEvent
        event = QKeyEvent(QEvent.KeyPress, 0x0421, Qt.NoModifier, 0, 67, 0, "с")
        self.page.keyPressEvent(event)
        self.assertEqual(self.line(), [(0, 4, [72])])

    def test_draft_survives(self):
        self.keys("cde")
        self.page.keep()
        from lovi.notation import page
        again = page.NotesPage(self.box)
        self.assertEqual(again.score.snapshot()[5:], self.page.score.snapshot()[5:])
        again.shutdown()

    def test_midi_keyboard_makes_chords(self):
        for midi in (60, 64, 67):
            self.page.key_down(midi, .6)
        self.page.held.clear()
        self.page.key_down(62, .6)
        self.assertEqual(self.line(), [(0, 4, [60, 64, 67]), (4, 4, [62])])

    def test_ghost_glides(self):
        goal = self.point(3 * Q, 0, 34)
        self.page.sheet.aim(QPointF(self.point(0, 0, 40)))
        first = QPointF(self.page.sheet.ghost)
        self.page.sheet.aim(QPointF(goal))
        self.page.sheet.glide()
        middle = self.page.sheet.ghost
        self.assertTrue(first.x() < middle.x() < goal.x())      # не прыгает, а едет
        for _ in range(60):
            self.page.sheet.glide()
        self.assertAlmostEqual(self.page.sheet.ghost.x(), goal.x(), delta=1.5)

    def test_song_settings(self):
        self.keys("cdef")
        self.page.toggle_song()
        self.shot("notes_song")
        from lovi.notation import edit
        self.page.do(lambda: edit.set_key(self.page.score, 0, -3, True))
        self.page.do(lambda: edit.set_meter(self.page.score, 0, 3, 4))
        self.assertEqual(self.page.score.meter(0), (3, 4))
        self.assertEqual(self.line(), [(0, 4, [72]), (4, 4, [74]), (8, 4, [76]), (12, 4, [77])])
        self.page.on_song("bars+")
        self.page.on_song("bars-")

    def test_take_from_analysis(self):
        """Ноты из разбора: прежний черновик отложен, курсор на том же месте песни, есть дорога назад."""
        from lovi.analysis.score import arrange
        from test_score import result
        self.keys("cde")
        made = arrange.arrange(result([("Куплет", "A", "Cm Ab Eb Bb")], bpm=100, key="Eb"), 6, flair=4)
        self.page.take(model.from_arranged(made, "Песня", "Группа"), __file__, 5 * Q, 3.0)
        self.assertEqual(self.page.caret, 5 * Q)
        self.assertFalse(self.page.back_song.isHidden())
        self.assertTrue(os.path.exists(os.path.join(self.page.nest, "прошлый черновик.lovinotes")))
        self.assertEqual(len(self.page.score.events), len(made.notes()))
        self.shot("notes_taken")
        self.page.new()
        self.assertTrue(self.page.back_song.isHidden())


if __name__ == "__main__":
    unittest.main()
