"""Экран нот: «Партитура», «Клавиши», правка нот. Пьеса — начало сонаты Моцарта K. 545."""
import copy
import json
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)

import numpy as np
from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from lovi import store
from lovi.analysis import model
from lovi.analysis.score import arrange, edit, piano
from lovi.analysis.score.timing import Timing, Track

APP = QApplication.instance() or QApplication([])


def sonata():
    with open(os.path.join(ROOT, "tests", "data", "k545.json"), encoding="utf-8") as file:
        d = json.load(file)
    end, beats = d["dur"], d["beats"]
    chords = [{"start": a, "end": b, "val": v, "st": st, "alt": alt, "kind": "chord"}
              for v, st, a, b, alt in d["chords"]]
    return {"duration": end, "beats": beats, "bars": beats[::4], "chords": chords, "size": 4,
            "sections": [[0.0, end, "Весь трек", "A"]], "bpm": {"val": "124", "st": "sure", "alt": [], "kind": "bpm",
                                                               "start": 0, "end": end},
            "a4": {"val": "440.4", "st": "sure", "alt": [], "kind": "a4", "start": 0, "end": end},
            "parts": [{"start": 0, "end": end, "val": "C", "st": "sure", "alt": [], "kind": "part"}],
            "meters": [], "tempo": [[float(i), 124.0] for i in range(24)], "wave": d["wave"], "clips": [],
            "peak": -1.0, "lufs": -14.3, "devs": [], "spectrum": [.5] * 16,
            "heard": {"voice": [], "back": d["heard"]}}


def spin(until, seconds=60):
    end = time.time() + seconds
    while time.time() < end and not until():
        APP.processEvents()
        time.sleep(.01)
    return until()


class Time(unittest.TestCase):
    def test_track_there_and_back(self):
        for swing in (False, True):
            track = Track([1.0, 1.5, 2.2, 2.6], swing)
            for q in (0, .3, .5, 1.25, 1.9, 2.7):
                self.assertAlmostEqual(track.beat(track.time(q)), q, 6)
            self.assertLess(track.beat(.2), 0)
            self.assertGreater(track.beat(9), 3)

    def test_sheet_keeps_to_the_recording(self):
        result = sonata()
        score = arrange.arrange(result, 4, full=True, live=True)
        timing = Timing(score)
        for n, beat in enumerate(result["beats"][:-1]):
            self.assertAlmostEqual(timing.record.time(n), beat, 2)
        played = {round(at, 2) for at, *_ in piano.events(score)[0]}
        close = sum(any(abs(timing.piano.time(n[0]) - at) < .03 for at in played) for n in timing.notes)
        self.assertEqual(close, len(timing.notes))      # подсветка совпадает со звуком рояля

    def test_every_note_has_its_heard_one(self):
        result = sonata()
        score = arrange.arrange(result, 4, full=True, live=True)
        heard = {(n[0], n[2]) for n in result["heard"]["back"]}
        self.assertTrue(score.origins)
        for part, start, midi in score.origins.values():
            self.assertIn((start, midi), heard)


class Edit(unittest.TestCase):
    def setUp(self):
        self.heard = {"voice": [], "back": [[1.0, 1.5, 60, .7], [1.0, 1.5, 64, .7]]}

    def test_kinds(self):
        up = edit.apply(self.heard, ["back", 1.0, 60], "up", 0)
        self.assertEqual(up, ["back", 1.0, 61])
        self.assertEqual(self.heard["hands"], {"1.0|61": 0})        # рука осталась прежней
        self.assertEqual(edit.apply(self.heard, up, "hand", 0), up)
        self.assertEqual(self.heard["hands"], {"1.0|61": 1})
        edit.apply(self.heard, up, "longer", 1, .5, .5)
        self.assertEqual(self.heard["back"][0][1], 2.0)
        self.assertIsNone(edit.apply(self.heard, up, "drop"))
        self.assertEqual((len(self.heard["back"]), self.heard["hands"]), (1, {}))

    def test_never_lands_on_a_neighbour(self):
        self.heard["back"][1][2] = 61
        self.assertEqual(edit.apply(self.heard, ["back", 1.0, 60], "up", 0), ["back", 1.0, 60])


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
        from lovi.analysis.page import AnalysisPage
        self.kept = {"notes_level": 4, "notes_full": True}
        self.folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        for name, new in (("load_settings", lambda: dict(self.kept)),
                          ("save_settings", lambda s: (self.kept.clear(), self.kept.update(s)))):
            patch = mock.patch.object(store, name, new)
            patch.start()
            self.addCleanup(patch.stop)
        self.box = Box()
        self.box.resize(1280, 800)
        self.page = AnalysisPage(self.box)
        self.page.home = self.folder.name
        self.page.setGeometry(0, 0, 1280, 800)
        self.box.show()
        self.page.show()
        self.page.path = os.path.join(self.folder.name, "Моцарт - Соната K. 545.wav")
        with open(self.page.path, "wb") as file:
            file.write(b"0" * 64)
        self.page.show_result(np.zeros((2, 44100), np.float32), sonata())
        self.page.show_state()
        self.page.score.level = 4      # редактор услышанных нот: из меню убран, код пока жив
        self.page.open_notes()
        self.view = self.page.score
        self.assertTrue(spin(lambda: 4 in self.view.made and self.page.beam.isHidden()))

    def tearDown(self):
        self.page.shutdown()
        self.page.close()
        self.folder.cleanup()

    def shot(self, name):
        if os.environ.get("LOVI_SHOTS"):
            APP.processEvents()
            self.page.grab().save(os.path.join(os.environ["LOVI_SHOTS"], name + ".png"))

    def note(self, midi=72):
        return next(n for n in self.view.timing().notes if n[2] == midi)

    def click(self, name):
        box = self.view.sheets.note_rect(name)
        QTest.mouseClick(self.view.sheets, Qt.LeftButton, pos=box.center().toPoint())

    def test_views_and_place(self):
        view = self.view
        self.assertEqual(self.page.views.key(), "sheet")
        self.assertFalse(view.scroll.isHidden())
        view.seek(5.0)
        spin(lambda: False, .6)
        self.shot("sheet")
        number, x, box, index = view.sheets.route.place(view.sheets.q)
        self.assertEqual(index, 2)
        self.assertTrue(box.left() <= x <= box.right())
        self.page.views.select("keys")
        self.assertEqual(self.kept["notes_view"], "keys")
        self.assertTrue(view.scroll.isHidden() and not view.fall.isHidden())
        spin(lambda: False, .3)
        self.shot("keys")
        self.page.views.select("desk")
        self.assertTrue(view.isHidden())
        self.assertAlmostEqual(self.page.lanes.position, 5.0, 2)
        self.shot("desk")
        self.page.views.select("sheet")
        self.assertFalse(view.isHidden())

    def test_edit_undo_and_save(self):
        view = self.view
        note = self.note()
        self.click(note[4][0])
        self.assertFalse(view.card.isHidden())
        self.assertTrue(view.card.can)
        self.shot("card")
        before = copy.deepcopy(self.page.result["heard"])
        view.edit("up")
        self.assertTrue(spin(lambda: not view.busy))
        self.assertIn((note[0], 73), {(n[0], n[2]) for n in view.timing().notes})
        self.assertFalse(view.card.isHidden())          # карточка вернулась к той же ноте
        saved = model.load(self.page.session_file("voice"))
        self.assertNotEqual(saved["heard"], before)
        view.undo()
        self.assertTrue(spin(lambda: not view.busy))
        self.assertEqual(self.page.result["heard"]["back"], before["back"])
        self.assertFalse(view.steps)

    def test_move_to_other_hand_and_drop(self):
        view = self.view
        note = self.note()
        self.click(note[4][0])
        view.edit("hand")
        self.assertTrue(spin(lambda: not view.busy))
        moved = next(n for n in view.timing().notes if n[0] == note[0] and n[2] == note[2])
        self.assertEqual(moved[3], 1 - note[3])
        count = len(view.timing().notes)
        view.edit("drop")
        self.assertTrue(spin(lambda: not view.busy))
        self.assertEqual(len(view.timing().notes), count - 1)
        self.assertTrue(view.card.isHidden())

    def test_loop_hands_and_chord(self):
        view = self.view
        self.assertTrue(spin(lambda: view.play_btn.isEnabled()))
        view.toggle_loop()
        self.assertAlmostEqual(view.loop[1] - view.loop[0], 7.8, 0)
        view.toggle_hand(0)
        view.toggle_hand(1)
        self.assertEqual(view.fall.hands, [True, False])   # обе руки разом не молчат
        view.toggle_how()
        self.shot("how")
        self.assertTrue(view.escape())
        chord = self.page.result["chords"][2]
        self.page.open_chord(chord)
        self.assertTrue(view.isHidden())
        self.assertIs(self.page.selected, chord)

    def test_other_levels_only_show_notes(self):
        view = self.view
        view.levels.select("5")
        self.assertTrue(spin(lambda: 5 in view.made))
        spin(lambda: False, .1)
        self.click(view.timing().notes[3][4][0])
        self.assertFalse(view.card.can)
        self.shot("level5")

    def test_style_row(self):
        view = self.view
        view.levels.select("6")
        self.assertTrue(spin(lambda: 6 in view.made))
        view.toggle_how()
        self.assertTrue(view.rect().contains(view.how_card.geometry()))
        view.style_row.select("jazz")
        self.assertTrue(spin(lambda: 6 in view.made))
        self.assertTrue(view.made[6]["score"].swing)
        self.assertEqual(self.kept["notes_style"], "jazz")
        view.toggle_how()
        spin(lambda: False, .6)
        self.shot("styles")
        view.how_card.hide()
        view.levels.select("5")              # у «Аккордов» стиля нет
        self.assertTrue(spin(lambda: 5 in view.made))
        view.toggle_how()
        self.assertTrue(view.style_row.isHidden())

    def test_strings_and_faders(self):
        view = self.view
        view.levels.select("6")
        self.assertTrue(spin(lambda: 6 in view.made and view.play_btn.isEnabled(), 90))
        view.toggle_how()
        view.band_row.select("quartet")
        self.assertTrue(spin(lambda: 6 in view.made and len(view.made[6]["score"].strings) == 4))
        self.assertTrue(view.how_card.isVisible())          # состав можно выбирать дальше
        view.seats.shift("cello", 1)
        self.assertTrue(spin(lambda: 6 in view.made and sum(p.count for p in view.made[6]["score"].strings) == 5))
        self.assertEqual(self.kept["notes_band"]["cello"], 2)
        spin(lambda: False, .4)
        self.shot("band")
        self.assertTrue(spin(lambda: view.play_btn.isEnabled(), 90))
        ready = view.sounds[view.key]
        self.assertEqual(set(ready["stems"]), {"piano", "strings"})
        view.toggle_mix()
        self.assertEqual([i.title for _, i in view.mix_card.rows], ["Рояль", "Струнные"])
        view.choosing = False
        view.how_card.hide()
        self.shot("mix")
        view.faders["strings"].setValue(40)
        self.assertEqual(self.kept["notes_mix"]["strings"], 40)
        self.assertLess(view.gains(ready)["strings"], ready["unit"]["strings"] * .3)

    def test_layers_animation_while_listening(self):
        """«По записи» слушает долго: на сцене «Расслоение», а когда ноты готовы, его нет."""
        import threading
        view, go = self.page.score, threading.Event()

        def slow(audio, net, minus, progress, cancelled, known=None):
            progress(.3, "Убираю вокал")
            go.wait(20)
            return {"voice": [], "back": [[0.0, 1.0, 60, .9]]}

        view.choose(5)
        spin(lambda: 5 in view.made)
        view.result.pop("heard", None)
        view.made.pop(4, None)
        view.how["net"] = "fast"
        with mock.patch("lovi.analysis.scoreview.listen", slow):
            view.choose(4)
            spin(lambda: view.layers.caption == "Убираю вокал")
            self.assertFalse(view.layers.isHidden())
            self.assertFalse(view.note.isVisible())
            self.assertEqual(view.layers.geometry(), view.scroll.geometry())
            view.layers.near = .3
            view.layers.grab()
            go.set()
            spin(lambda: 4 in view.made)
        self.assertTrue(view.layers.isHidden())

    def test_minus_switch_keeps_working(self):
        self.page.versions["clean"] = model.prepare(sonata())
        self.page.switch("clean")
        self.assertTrue(spin(lambda: 4 in self.view.made))
        self.assertIs(self.view.result, self.page.versions["clean"])


if __name__ == "__main__":
    unittest.main()
