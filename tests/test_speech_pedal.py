"""Речь отличается от музыки, а педаль меняет длину звука по ступеням."""
import unittest

import numpy as np

from lovi.analysis import speech
from lovi.analysis.score import arrange, piano
from test_score import result

RATE = 44100


class SpeechOrMusic(unittest.TestCase):
    def test_held_chord_is_music(self):
        t = np.arange(RATE * 8) / RATE
        tone = sum(np.sin(2 * np.pi * f * t) for f in (220.0, 261.6, 329.6)) / 3
        self.assertFalse(speech.is_speech(np.stack([tone, tone]).astype(np.float32)))

    def test_gliding_voice_is_speech(self):
        t = np.arange(RATE * 12) / RATE
        pitch = 180 * 2 ** (np.sin(2 * np.pi * .73 * t) + .6 * np.sin(2 * np.pi * 1.9 * t))
        phase = 2 * np.pi * np.cumsum(pitch) / RATE
        tone = (np.sin(phase) + .5 * np.sin(2 * phase)) * (np.sin(2 * np.pi * 2.3 * t) > -.5)
        self.assertTrue(speech.is_speech(np.stack([tone, tone]).astype(np.float32)))


class Pedal(unittest.TestCase):
    def test_each_step_holds_longer_or_equal(self):
        # один прозрачный куплет звучит долгими нотами, педали там добавить нечего: берём песню с припевом
        data = result([("Куплет", "A", "C G Am F"), ("Припев", "B", "F G C Am"), ("Куплет", "A", "C G Am F")], bpm=100, key="C")
        total = []
        for depth in (0, 1, 2, 3):
            score = arrange.arrange(data, 6, pedal=depth)
            self.assertEqual(score.hall, depth)
            total.append(sum(n[1] for n in piano.events(score)[0]))
        self.assertLess(total[0], total[1])
        self.assertLess(total[1], total[2])
        self.assertLess(total[2], total[3])

    def test_clean_at_every_change(self):
        """Как у пианиста: на смене гармонии старый аккорд снят."""
        score = arrange.arrange(result([("Куплет", "A", "C G Am F")], bpm=100, key="C"), 6, pedal=3)
        notes, starts = piano.events(score)
        for at, seconds, *_ in notes[:-8]:          # последний аккорд под ферматой
            bar_end = min(s for s in starts if s > at + .05)
            self.assertLessEqual(at + seconds, bar_end + .02)


if __name__ == "__main__":
    unittest.main()
