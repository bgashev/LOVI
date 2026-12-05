import os
import struct
import tempfile
import time
import unittest
from unittest import mock

import numpy as np
from PySide6.QtWidgets import QApplication

from lovi import voice
from lovi.analysis.score import piano
from lovi.llm import notesjob, skills


def song(pitches=((48, 60, 64, 67), (45, 57, 60, 64), (41, 53, 57, 60), (43, 55, 59, 62)), beat=.6):
    """Несколько аккордов настоящими звуками рояля программы."""
    bank = piano.available()
    out = np.zeros((2, int(voice.RATE * (beat * 32 + 3))), np.float32)
    for n in range(32):
        chord = pitches[(n // 4) % len(pitches)]
        for pitch in chord if n % 4 == 0 else chord[1:]:
            piece = piano.tone(pitch, beat, .8 if n % 4 == 0 else .55, bank)
            at = int(n * beat * voice.RATE)
            stop = min(out.shape[1], at + piece.shape[1])
            out[:, at:stop] += piece[:, :stop - at]
    return out / np.abs(out).max() * .8


class Words(unittest.TestCase):
    def test_what_is_asked(self):
        self.assertEqual(notesjob.asked("сделай ноты по этой записи")["task"], "notes")
        self.assertEqual(notesjob.asked("сделай простые ноты")["level"], 1)
        self.assertEqual(notesjob.asked("напиши аккорды")["task"], "chords")
        self.assertEqual(notesjob.asked("определи тональность")["task"], "info")
        self.assertIsNone(notesjob.asked("как читать ноты?"))
        self.assertIsNone(notesjob.asked("убери голос"))
        self.assertIsNone(notesjob.asked("сожми видео"))

    def test_steps(self):
        pick = notesjob.asked("ноты")
        self.assertEqual(notesjob.next_step("task", pick), "level")
        self.assertEqual(notesjob.next_step("level", pick), "net")
        self.assertEqual(notesjob.next_step("net", pick), "full")
        self.assertEqual(notesjob.next_step("full", pick), "")
        self.assertEqual(notesjob.next_step("level", dict(pick, level=2)), "")
        self.assertEqual(notesjob.next_step("task", dict(pick, task="chords")), "")


class Sound(unittest.TestCase):
    def test_piano_guess(self):
        self.assertTrue(notesjob.looks_like_piano(song()))
        rate = voice.RATE
        time = np.arange(rate * 20) / rate
        pad = .4 * np.sin(2 * np.pi * 330 * time + 3 * np.sin(2 * np.pi * 5 * time))
        pad *= .6 + .4 * np.sin(2 * np.pi * .3 * time)
        self.assertFalse(notesjob.looks_like_piano(np.stack([pad, pad]).astype(np.float32)))
        noise = np.random.default_rng(1).standard_normal(rate * 20) * .2
        noise *= np.exp(-((time * 2) % 1) * 6)
        self.assertFalse(notesjob.looks_like_piano(np.stack([noise, noise]).astype(np.float32)))
        self.assertFalse(notesjob.looks_like_piano(np.zeros((2, rate * 10), np.float32)))


class Shift(unittest.TestCase):
    def test_everything_moves(self):
        result = {"chords": [{"val": "Am7/E", "alt": ["C", "?"]}, {"val": "?"}],
                  "parts": [{"val": "Am"}], "devs": [],
                  "heard": {"voice": [[0, 1, 60, 1]], "back": []}}
        out = notesjob.transpose(result, -2)
        self.assertEqual(out["chords"][0]["val"], "Gm7/D")
        self.assertEqual(out["chords"][0]["alt"], ["Bb", "?"])
        self.assertEqual(out["chords"][1]["val"], "?")
        self.assertEqual(out["parts"][0]["val"], "Gm")
        self.assertEqual(out["heard"]["voice"][0][2], 58)
        self.assertEqual(result["chords"][0]["val"], "Am7/E")


@unittest.skipUnless(piano.available(), "нет звуков рояля")
class Work(unittest.TestCase):
    def test_notes_from_a_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "вальс.wav")
            voice.write_audio(song(), path, "wav")
            home = os.path.join(folder, "analysis")
            pick = dict(notesjob.asked("ноты"), level=2)
            data = notesjob.work(path, home, pick)
            self.assertTrue(data["score"].measures)
            info = notesjob.summary(data["result"])
            self.assertRegex(info["bpm"], r"^\d+$")
            self.assertTrue(info["sections"])
            made = notesjob.midi(data["score"])
            self.assertEqual(made[:4], b"MThd")
            self.assertEqual(struct.unpack(">I", made[18:22])[0], len(made) - 22)
            self.assertIn("темп", notesjob.told(pick, info, "вальс.wav"))
            # второй раз разбор берётся готовым
            with mock.patch.object(notesjob.engine, "analyze", side_effect=AssertionError):
                lower = notesjob.work(path, home, dict(pick, shift=-2))
            self.assertNotEqual(notesjob.summary(lower["result"])["key"], info["key"])
            wav = notesjob.sound(data["score"], os.path.join(home, "chat"))
            self.assertGreater(os.path.getsize(wav), 10000)
            chord = notesjob.chord_wave("Am", os.path.join(home, "chat"))
            self.assertGreater(os.path.getsize(chord), 10000)


@unittest.skipUnless(piano.available(), "нет звуков рояля")
class Chat(unittest.TestCase):
    """Весь путь плашками в окне разговора, без модели."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def wait(self, ready, seconds=90):
        until = time.monotonic() + seconds
        while not ready() and time.monotonic() < until:
            self.app.processEvents()
            time.sleep(.02)
        self.assertTrue(ready())

    def card(self, chat):
        return chat.feed.itemAt(chat.feed.count() - 1).widget().card

    def test_from_words_to_sheet_and_back(self):
        from lovi import store as appstore
        from lovi.ui import Window
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        with mock.patch.dict(os.environ, {"LOVI_DATA": folder.name}):
            path = os.path.join(folder.name, "вальс.wav")
            voice.write_audio(song(), path, "wav")
            window = Window()
            self.addCleanup(window.close)
            window.settings["folder"] = folder.name
            window.tools.open("llm")
            chat = window.tools.page
            with mock.patch.object(appstore, "_write"):
                chat.chat = chat.fresh_chat()
                chat.add([path])
                chat.input.setPlainText("сделай ноты по этой записи")
                chat.send()
                last = lambda: chat.chat["messages"][-1].get("media") or {}
                self.assertEqual((last()["kind"], last()["step"]), ("notes", "task"))
                self.wait(lambda: last()["pick"]["piano"] is not None)
                self.assertIn("соло рояля", self.card(chat).form["sub"])
                count = len(chat.chat["messages"])
                self.card(chat).choose("notes")
                self.wait(lambda: last().get("step") == "level")
                # отвеченная плашка ушла, разговор не растёт лесенкой
                self.assertEqual(len(chat.chat["messages"]), count)
                self.card(chat).choose("2")
                self.wait(lambda: not chat.task and last().get("step") == "result")
                made = last()
                for name in ("pdf", "midi", "wav", "png"):
                    self.assertTrue(os.path.isfile(made["out"][name]), name)
                self.assertEqual(chat.earlier_files(), [path])
                chat.show_chat()
                self.card(chat).followed.emit("chords")
                self.wait(lambda: not chat.task and last().get("step") == "result"
                          and last() is not made)
                self.assertEqual(last()["pick"]["task"], "chords")
                self.assertTrue(os.path.isfile(last()["out"]["txt"]))
                self.card(chat).followed.emit("down")
                self.wait(lambda: not chat.task and last().get("pick", {}).get("shift") == -2
                          and last().get("step") == "result")


if __name__ == "__main__":
    unittest.main()
