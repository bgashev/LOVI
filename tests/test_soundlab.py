"""«Аудиоредактор»: куски ленты, музыка под голосом, сведение, сохранение и сам экран."""
import json
import os
import pathlib
import tempfile
import time
import unittest
import wave
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PySide6.QtCore import QEvent, QObject, QPoint, Qt, Signal
from PySide6.QtGui import QKeyEvent
from PySide6.QtMultimedia import QMediaPlayer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from lovi import toolwork
from lovi.soundlab import model
from lovi.soundlab import page as lab

app = QApplication.instance() or QApplication([])
RATE = 44100


def write(folder, name, parts):
    """parts — [(секунд, громкость)]: тон 300 Гц."""
    line = np.concatenate([np.full(int(s * RATE), level) for s, level in parts])
    line = line * np.sin(np.arange(len(line)) * 2 * np.pi * 300 / RATE)
    path = os.path.join(folder, name)
    with wave.open(path, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes((line * 32767).astype("<i2").tobytes())
    return path


def steady(seconds, level):
    """Ровное значение вместо звука: так видно каждую громкость."""
    sound = np.full((int(seconds * RATE), 2), level, np.int16)
    return model.Base(sound, *model.measure(sound))


def tape(*pieces, **more):
    return {**model.blank(), "tape": list(pieces), **more}


class Pieces(unittest.TestCase):
    def test_split_keeps_time_and_fades(self):
        line = [model.piece("a", 1.0, 9.0, fi=2.0, fo=3.0)]
        self.assertEqual(model.split(line, 4.0), 1)
        self.assertEqual([(p["a"], p["b"], p["fi"], p["fo"]) for p in line], [(1.0, 5.0, 2.0, 0.0), (5.0, 9.0, 0.0, 3.0)])
        self.assertNotEqual(line[0]["id"], line[1]["id"])
        self.assertIsNone(model.split(line, 4.0))             # уже стык
        self.assertIsNone(model.split(line, .02))

    def test_cut_and_keep_across_pieces(self):
        line = [model.piece("a", 0.0, 4.0), model.piece("", 0.0, 1.0), model.piece("b", 2.0, 6.0)]
        left = model.cut_out(line, 3.0, 6.0)
        self.assertEqual([(p["src"], p["a"], p["b"]) for p in left], [("a", 0.0, 3.0), ("b", 3.0, 6.0)])
        kept = model.cut_out(line, 3.0, 6.0, keep=True)
        self.assertEqual([(p["src"], p["a"], p["b"]) for p in kept], [("a", 3.0, 4.0), ("", 0.0, 1.0), ("b", 2.0, 3.0)])
        middle = model.cut_out([model.piece("a", 0.0, 9.0)], 3.0, 4.0)
        self.assertEqual(len({p["id"] for p in middle}), 2)
        self.assertEqual(model.cut_out(line, 0.0, 9.0), [])


class Mixing(unittest.TestCase):
    def setUp(self):
        self.bases = {("a", False, 1.0): steady(10, 1000), ("b", False, 1.0): steady(10, 4000)}

    def at(self, line, second):
        n = int(second * RATE)
        return float(line[n:n + 1][0, 0])

    def test_order_gain_silence_and_chunks(self):
        line = model.mix(tape(model.piece("a", 0.0, 2.0), model.piece("", 0.0, 1.0), model.piece("b", 5.0, 7.0, g=.5)), self.bases)
        self.assertEqual(len(line), 5 * RATE)
        self.assertEqual([round(self.at(line, s)) for s in (1, 2.5, 4)], [1000, 0, 2000])
        whole = line[0:len(line)]
        parts = np.concatenate([line[a:a + 7919] for a in range(0, len(line), 7919)])
        self.assertTrue(np.allclose(parts, whole))
        self.assertEqual(len(line[len(line) - 10:len(line) + 90]), 10)

    def test_no_dip_inside_a_whole_piece_but_soft_at_real_cuts(self):
        line = model.mix(tape(model.piece("a", 0.0, 2.0), model.piece("a", 2.0, 4.0)), self.bases)
        self.assertEqual(float(np.min(line[0:4 * RATE - 200])), 1000)             # разрезали и не тронули — звук тот же
        line = model.mix(tape(model.piece("a", 0.0, 2.0), model.piece("a", 3.0, 4.0)), self.bases)
        self.assertLess(self.at(line, 2.0), 50)                                   # настоящий стык не щёлкает

    def test_fades(self):
        line = model.mix(tape(model.piece("a", 0.0, 4.0, fi=2.0, fo=1.0)), self.bases)
        self.assertEqual([round(self.at(line, s), -1) for s in (0, 1, 2.5, 3.5)], [0, 500, 1000, 500])

    def test_music_ducks_under_voice(self):
        sound = np.zeros((10 * RATE, 2), np.int16)
        sound[4 * RATE:6 * RATE] = 9000
        self.bases["v", False, 1.0] = model.Base(sound, *model.measure(sound))
        state = tape(model.piece("v", 0.0, 10.0), music={**model.piece("b", 0.0, 10.0), "at": 0.0})
        line = model.mix(state, self.bases, True)
        self.assertAlmostEqual(self.at(line, 1), 4000, -1)
        self.assertAlmostEqual(self.at(line, 5) - 9000, 1000, -2)                 # −75%
        self.assertLess(self.at(line, 3.98), 2600)                                # тише становится до слова
        self.assertGreater(self.at(line, 9), 3900)
        self.assertAlmostEqual(model.last_word(state, lambda src: self.bases[src, False, 1.0]), 6.0, 1)
        state["ducks"] = False
        self.assertAlmostEqual(self.at(model.mix(state, self.bases, True), 5), 13000, -1)
        self.assertEqual(len(model.mix(state, self.bases)), 10 * RATE)            # в «Ленте» музыки нет
        self.assertAlmostEqual(self.at(model.mix(state, self.bases), 1), 0)

    def test_even_makes_pieces_equally_loud(self):
        t = np.sin(np.arange(4 * RATE) * 2 * np.pi * 300 / RATE)
        for name, level in (("q", .05), ("l", .5)):
            sound = np.repeat((t * level * 32767).astype(np.int16)[:, None], 2, 1)
            self.bases[name, False, 1.0] = model.Base(sound, *model.measure(sound))
        line = model.mix(tape(model.piece("q", 0.0, 4.0), model.piece("l", 0.0, 4.0), even=True), self.bases)
        loud = [float(np.sqrt(np.mean(line[int(a * RATE):int((a + 2) * RATE)] ** 2))) for a in (1, 5)]
        self.assertAlmostEqual(loud[0] / loud[1], 1.0, 1)

    def test_waits_for_sound(self):
        self.assertIsNone(model.mix(tape(model.piece("a", 0.0, 2.0), speed=1.25), self.bases))


class Saving(unittest.TestCase):
    def test_three_formats_speed_and_source_untouched(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            voice, music = write(folder, "Голос.wav", [(1, 0), (4, .5), (1, 0)]), write(folder, "Музыка.wav", [(8, .4)])
            before = pathlib.Path(voice).read_bytes()
            state = tape(model.piece(voice, 0.0, 6.0), music={**model.piece(music, 0.0, 8.0, fo=1.0), "at": 0.0}, speed=1.25, noise=True)
            bases = {key: model.decode(key[0], folder, *key[1:]) for key in model.needs(state, True)}
            for ext in toolwork.SOUND_OUT:
                made = model.export(state, bases, True, lambda s: s, voice, ext, folder)
                self.assertEqual(os.path.basename(made), f"Голос — сведение.{ext}")
                self.assertAlmostEqual(toolwork.media_info(made)["duration"], 6.4, 1)
            self.assertEqual(pathlib.Path(voice).read_bytes(), before)
            made = model.export(tape(model.piece(voice, 1.0, 3.0), mono=True), {(voice, False, 1.0): model.decode(voice, folder)}, False, lambda s: s, voice, "wav", folder)
            self.assertAlmostEqual(toolwork.media_info(made)["duration"], 2.0, 2)
            with wave.open(made) as got:
                self.assertEqual(got.getnchannels(), 1)
            with self.assertRaises(toolwork.Cancelled):
                model.export(state, bases, True, lambda s: s, voice, "wav", folder, cancelled=lambda: True)
            self.assertFalse([n for n in os.listdir(folder) if "tmp" in n and n.endswith(".wav")])


class Deck(QObject):
    """Плеер без звуковой карты: место двигаем сами."""
    mediaStatusChanged = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.line, self.at, self.on = None, 0, False

    def setStems(self, stems, gains, spare=""):
        self.line, self.at = stems["all"], 0

    def play(self):
        self.on = True

    def pause(self):
        self.on = False

    def setPosition(self, ms):
        self.at = ms

    def position(self):
        return self.at

    def shutdown(self):
        pass


class Screen(unittest.TestCase):
    def setUp(self):
        from lovi.ui import Window
        self.folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.folder.cleanup)
        for patch in (mock.patch.dict(os.environ, {"LOVI_DATA": self.folder.name}), mock.patch.object(lab, "StemPlayer", Deck)):
            patch.start()
            self.addCleanup(patch.stop)
        self.window = Window()
        self.addCleanup(self.window.close)
        self.window.resize(1100, 760)
        self.window.show()
        self.window.open_start()
        self.window.tools.open("audio")
        self.page = self.window.tools.page
        self.voice = write(self.folder.name, "Голос.wav", [(1, 0), (6, .5), (1, 0)])
        self.music = write(self.folder.name, "Музыка.wav", [(30, .4)])
        self.page.add([self.voice])
        self.wait(lambda: self.page.loaded() and self.page.bases)
        self.board = self.page.board
        app.processEvents()

    def tearDown(self):
        self.page.shutdown()

    def wait(self, ready, seconds=20):
        end = time.monotonic() + seconds
        while not ready() and time.monotonic() < end:
            app.processEvents()
            time.sleep(.005)
        self.assertTrue(ready())

    def spot(self, second, share=.5, lane=0):
        _, y, h = self.board.lanes()[lane]
        return QPoint(round(self.board.x(second)), round(y + h * share))

    def pull(self, a, b, mods=Qt.NoModifier):
        QTest.mousePress(self.board, Qt.LeftButton, mods, a)
        QTest.mouseMove(self.board, (a + b) / 2)
        QTest.mouseMove(self.board, b)
        QTest.mouseRelease(self.board, Qt.LeftButton, mods, b)

    def key(self, key, text="", mods=Qt.NoModifier):
        self.page.keyPressEvent(QKeyEvent(QEvent.KeyPress, key, mods, text))

    def sizes(self):
        return [round(model.long(p), 1) for p in self.page.state["tape"]]

    def test_click_split_carry_remove_undo(self):
        self.assertEqual(self.page.action(), ("Без изменений", False))
        self.assertTrue(self.page.clean())
        QTest.mouseClick(self.board, Qt.LeftButton, pos=self.spot(3.0))
        self.assertAlmostEqual(self.board.head, 3.0, 1)
        self.key(Qt.Key_S, "s")
        self.assertEqual(self.sizes(), [3.0, 5.0])
        self.assertTrue(self.page.action()[1])
        self.pull(self.spot(1.5), self.spot(7.5))                    # первый кусок уехал в конец
        self.assertEqual(self.sizes(), [5.0, 3.0])
        self.assertEqual(self.board.sel, 1)
        self.key(Qt.Key_Delete)
        self.assertEqual(self.sizes(), [5.0])
        for size in ([5.0, 3.0], [3.0, 5.0], [8.0]):
            self.page.step_back()
            self.assertEqual(self.sizes(), size)
        self.assertFalse(self.page.undo.isEnabled())
        self.page.step_forward()
        self.assertEqual(self.sizes(), [3.0, 5.0])

    def test_range_edges_knobs_and_gain(self):
        self.pull(self.spot(2.0), self.spot(4.0))
        self.assertAlmostEqual(self.board.range[1] - self.board.range[0], 2.0, 1)
        self.page.remove()
        self.assertEqual(self.sizes(), [2.0, 4.0])
        self.assertIsNone(self.board.range)
        self.page.step_back()
        box = self.board.blocks()[0][4]
        self.pull(QPoint(round(box.left() + 3), round(box.center().y() + 60)), self.spot(1.0, .8))
        self.assertAlmostEqual(self.page.state["tape"][0]["a"], 1.0, 1)
        box = self.board.blocks()[0][4]
        knob = self.board.knobs(self.page.state["tape"][0], box)[1].toPoint()
        self.pull(knob, knob - QPoint(round(self.board.scale() * 2), 0))
        self.assertAlmostEqual(self.page.state["tape"][0]["fo"], 2.0, 1)
        y = self.board.gain_y(self.page.state["tape"][0], box)
        self.pull(QPoint(round(box.center().x()), round(y)), QPoint(round(box.center().x()), round(box.bottom() - box.height() / 3)))
        self.assertAlmostEqual(self.page.state["tape"][0]["g"], .5, 1)

    def test_tools_fields_and_silence(self):
        self.page.trim_silence()
        self.assertAlmostEqual(self.page.state["tape"][0]["a"], .95, 1)
        self.board.head = 2.0
        self.page.silence()
        self.assertEqual([p["src"] == "" for p in self.page.state["tape"]], [False, True, False])
        self.page.double()
        self.assertEqual(len(self.sizes()), 4)
        self.board.sel = 0
        self.page.sync()
        self.page.fields["b"].setText("0:01.5")
        self.page.typed("b")
        self.assertAlmostEqual(self.page.state["tape"][0]["b"], 1.5, 2)
        self.pull(self.spot(.2), self.spot(1.0), Qt.ShiftModifier)      # на ленте из кусков выделяют с Shift
        self.page.keep()
        self.assertAlmostEqual(self.board.long, .8, 1)

    def test_playing_follows_edits(self):
        self.board.head = 2.0
        self.page.toggle_play()
        deck = self.page.player
        self.assertTrue(deck.on)
        self.assertEqual(deck.at, 2000)
        deck.at = 5000
        self.page.tick()
        self.assertAlmostEqual(self.board.head, 5.0, 1)
        self.page.toggle("mono")
        self.wait(lambda: deck.line.mono)                            # правка подхватилась на ходу
        self.assertAlmostEqual(deck.at, 5000, -2)
        self.page.slid("speed", 125)
        self.page.commit()
        self.wait(lambda: deck.line.speed == 1.25)
        self.assertAlmostEqual(deck.at, 4000, -2)
        deck.mediaStatusChanged.emit(QMediaPlayer.EndOfMedia)
        self.assertFalse(self.page.on_air)
        self.assertAlmostEqual(self.board.head, 2.0, 1)

    def test_range_stops_and_loops(self):
        self.pull(self.spot(2.0), self.spot(4.0))
        self.page.toggle_play()
        self.page.player.at = 4100
        self.page.tick()
        self.assertFalse(self.page.on_air)
        self.page.looped.set_on(True)
        self.page.toggle_play()
        self.page.player.at = 4100
        self.page.tick()
        self.wait(lambda: abs(self.board.head - 2.0) < .1)
        self.assertTrue(self.page.on_air)

    def test_voice_and_music(self):
        self.page.tabs.buttons[1].click()
        self.assertTrue(self.page.duo)
        self.page.add([self.music])
        self.wait(lambda: self.page.state["music"] and len(self.page.bases) == 2 and not self.page.fit_music)
        self.assertAlmostEqual(self.page.state["music"]["b"], 7 + model.TAIL, 1)     # длинная песня сама кончается с голосом
        self.assertGreater(self.page.state["music"]["fo"], 1)
        self.pull(self.spot(2.0, .5, 0), self.spot(4.0, .5, 0))
        self.assertAlmostEqual(self.page.state["lead"], 2.0, 1)
        self.page.end_with_voice()
        self.assertAlmostEqual(model.long(self.page.state["music"]), 9 + model.TAIL, 1)
        self.page.toggle_duck()
        self.assertFalse(self.page.state["ducks"])
        made = self.page.job()(lambda *_: None, lambda: False)[0]
        self.assertTrue(made.endswith("Голос — сведение.wav"))
        self.assertAlmostEqual(toolwork.media_info(made)["duration"], 9 + model.TAIL, 1)
        self.page.swap()
        self.assertEqual((self.page.state["tape"][0]["src"], self.page.state["music"]["src"]), (self.music, self.voice))
        self.page.clear()
        self.assertFalse(self.page.loaded())

    def test_recording_lands_on_the_tape(self):
        rec = self.page.recorder
        rec.kind, rec.channels, rec.step = "Int16", 1, 2
        rec.path = os.path.join(self.page.takes(), "Голос 1.wav")
        rec.file = wave.open(rec.path, "wb")
        rec.file.setnchannels(1)
        rec.file.setsampwidth(2)
        rec.file.setframerate(RATE)
        sound = (np.sin(np.arange(RATE) / 20) * 9000).astype("<i2").tobytes()
        rec.take(sound[:4001])                                        # половинка отсчёта подождёт следующей порции
        rec.take(sound[4001:])
        self.board.head = 4.0
        rec.stop()
        self.assertEqual(self.sizes(), [4.0, 1.0, 4.0])
        self.assertEqual(self.page.name_of(self.page.state["tape"][1]["src"]), "Запись голоса")
        self.wait(lambda: len(self.page.bases) == 2)

    def test_draft_comes_back(self):
        from lovi.drafts import READ
        self.assertEqual(READ["audio"](self.page)[1], "clean")
        self.board.head = 3.0
        self.page.split()
        self.page.toggle("even")
        path, saved = READ["audio"](self.page)
        saved = json.loads(json.dumps(saved))
        self.assertEqual(path, self.voice)
        self.page.clear()
        self.page.add([path])
        self.wait(self.page.loaded)
        self.page.resume(saved["edit"], saved["duo"])
        self.assertEqual(self.sizes(), [3.0, 5.0])
        self.assertTrue(self.page.state["even"])

    def test_nothing_overlaps(self):
        self.page.add([self.music])
        self.wait(lambda: len(self.page.bases) == 2)
        for duo in (0, 1):
            self.page.tabs.buttons[duo].click()
            for size in ((900, 640), (1100, 760), (1500, 900)):
                self.page.resize(*size)
                self.page.arrange()
                seen = [w for w in (*self.page.parts(), self.page.go_btn, self.page.dest, self.page.another) if not w.isHidden()]
                for n, one in enumerate(seen):
                    self.assertTrue(self.page.rect().adjusted(-8, -8, 8, 8).contains(one.geometry()), (size, one))
                    for two in seen[n + 1:]:
                        cross = one.geometry().adjusted(6, 6, -6, -6) & two.geometry().adjusted(6, 6, -6, -6)
                        self.assertTrue(cross.isEmpty(), (size, one, two))


if __name__ == "__main__":
    unittest.main()
