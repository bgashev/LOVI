"""«С голосом»: рояль ложится под голос по часам записи, а без голоса режим честно отказывается."""
import unittest
from unittest import mock

import numpy as np

import test_notes_screen as screen
from lovi.analysis import backing
from lovi.analysis.score import arrange, piano
from test_score import result

RATE = 44100


class Mix(unittest.TestCase):
    def test_piano_starts_where_the_song_does(self):
        data = result([("Куплет", "A", "C G Am F")], bpm=100, key="C")
        late = 1.5
        for name in ("beats", "bars"):
            data[name] = [t + late for t in data[name]]
        for item in data["chords"] + data["parts"]:
            item["start"] += late
            item["end"] += late
        data["sections"] = [[a + late, b + late, *rest] for a, b, *rest in data["sections"]]
        score = arrange.arrange(data, 6)
        t = np.arange(int(14 * RATE)) / RATE
        voice = np.stack([np.sin(2 * np.pi * 330 * t)] * 2).astype(np.float32) * .2
        voice[:, :int(3 * RATE)] = 0
        out = piano.with_voice(score, voice)
        self.assertEqual(out.shape, voice.shape)
        self.assertLess(np.abs(out[:, :int((late - .05) * RATE)]).max(), 1e-3)
        self.assertGreater(np.abs(out[:, int(late * RATE):int((late + .3) * RATE)]).max(), .02)
        self.assertLessEqual(np.abs(out).max(), .9)


class Switch(screen.Screen):
    def go(self, sung):
        view, page = self.view, self.page
        view.choose(6)
        self.assertTrue(screen.spin(lambda: 6 in view.made and view.play_btn.isEnabled()))
        t = np.arange(int(24 * RATE)) / RATE
        page.audio = np.stack([np.sin(2 * np.pi * 220 * t)] * 2).astype(np.float32) * .3
        with mock.patch.object(backing, "make", lambda mix, *_: mix * (.2 if sung else 1)):
            view.listen.select("song")
            screen.spin(lambda: view.play_btn.isEnabled() and view.key and view.key[0] == ("song" if sung else "piano"))
        return view

    def test_voice_and_piano(self):
        view = self.go(True)
        self.assertEqual(view.source, "song")
        self.assertTrue(view.play_btn.isEnabled())
        self.assertIn(view.key, view.sounds)
        self.shot("song")

    def test_no_voice_goes_back_to_piano(self):
        self.assertEqual(self.go(False).source, "piano")


for name in [n for n in dir(screen.Screen) if n.startswith("test_")]:
    setattr(Switch, name, None)      # проверки самого экрана живут в своём файле

if __name__ == "__main__":
    unittest.main()
