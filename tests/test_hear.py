"""Диктовка: закрытие фраз по паузе, «твёрдые» слова и перевод звука микрофона в 16 кГц."""
import unittest

import numpy as np

from lovi.llm import ears, hear


def voice(seconds):
    return (.1 * np.sin(np.arange(int(hear.RATE * seconds)) / 5)).astype(np.float32)


class Phrases(unittest.TestCase):
    def test_draft_becomes_firm_and_closes_on_pause(self):
        talk = hear.Dictation(lambda audio: "раз два три")
        talk.feed(voice(1))
        self.assertEqual(talk.step(), ([], ["раз", "два", "три"]))
        talk.feed(voice(1))
        self.assertEqual(talk.step(), (["раз", "два", "три"], []))
        talk.feed(np.zeros(hear.RATE, np.float32))
        self.assertEqual(talk.step(), (["раз", "два", "три"], []))
        self.assertEqual(talk.audio.size, 0)

    def test_silence_never_reaches_model(self):
        talk = hear.Dictation(lambda audio: self.fail("тишину не распознаём"))
        talk.feed(np.zeros(hear.RATE * 5, np.float32))
        self.assertEqual(talk.step(final=True), ([], []))

    def test_long_speech_is_cut(self):
        sizes = []
        talk = hear.Dictation(lambda audio: sizes.append(audio.size) or "слово")
        talk.feed(voice(60))
        firm, _ = talk.step(final=True)
        self.assertEqual(len(firm), 3)
        self.assertLessEqual(max(sizes), hear.LONGEST)

    def test_microphone_format(self):
        raw = (np.ones(4800 * 2, np.int16) * 16384).tobytes()  # 0,1 с, 48 кГц, стерео
        out = ears.mono16k(raw, "Int16", 2, 48000)
        self.assertEqual(out.size, 1600)
        self.assertAlmostEqual(float(out.mean()), .5, places=3)


if __name__ == "__main__":
    unittest.main()
