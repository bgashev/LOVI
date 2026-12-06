import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from lovi.llm import media, store
from lovi.toolwork import Failed


class Swallower:
    """Модель, которая проглатывает хвост длинной фразы."""
    def __init__(self):
        self.said = []

    def generate(self, text, sid=0, speed=1.0):
        self.said.append(text)
        keep = len(text) if len(text) < 40 else 10
        class Out:
            sample_rate = 22050
            samples = np.ones(int(22050 * keep / 15), np.float32) * .1
        return Out()


class Voice(unittest.TestCase):
    def test_speakable_drops_markup_links_emoji(self):
        text = media.speakable("# Привет **мир** 😀 https://x.kz/a `код`")
        self.assertNotIn("**", text)
        self.assertNotIn("http", text)
        self.assertNotIn("😀", text)
        self.assertIn("мир", text)

    def test_short_chunks_and_split_on_swallow(self):
        voice = Swallower()
        long = "это длинная фраза которую модель обрезает на середине слова и молчит дальше"
        out = media.say(voice, long, 0, 1.0)
        self.assertGreater(len(voice.said), 1)   # режем и говорим по кускам
        self.assertTrue(out)

    def test_sentences_limit(self):
        for part in media.sentences("слово " * 200):
            self.assertLessEqual(len(part), 160)


class Reconnect(unittest.TestCase):
    def test_lost_connection_is_retried(self):
        folder = Path(tempfile.mkdtemp())
        s = store.Store(folder)
        calls = []

        def once(*args):
            calls.append(1)
            if len(calls) < 3:
                raise Failed("связь оборвалась. Нажми «Продолжить»")
            return "ok"

        with mock.patch.object(s, "_fetch_once", once), mock.patch("time.sleep", lambda _: None):
            notes = []
            self.assertEqual(s._fetch("u", folder / "a", 1, "", 0, 1,
                                      lambda share, text: notes.append(text), lambda: False), "ok")
        self.assertEqual(len(calls), 3)
        self.assertTrue(any("Связь оборвалась" in n for n in notes))

    def test_other_errors_are_not_retried(self):
        s = store.Store(Path(tempfile.mkdtemp()))
        with mock.patch.object(s, "_fetch_once", side_effect=Failed("файл повреждён")) as once:
            with self.assertRaises(Failed):
                s._fetch("u", Path("a"), 1, "", 0, 1, lambda *_: None, lambda: False)
        self.assertEqual(once.call_count, 1)


if __name__ == "__main__":
    unittest.main()
