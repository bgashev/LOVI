"""«Слушать из зала»: сцене отдаются те же ноты и секунды, певцы узнаются по голосу, страница живая."""
import os
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PySide6.QtWidgets import QApplication, QWidget

from lovi.analysis import hall
from lovi.analysis.score import arrange, piano
from test_styles import SONG
from test_score import result

APP = QApplication.instance() or QApplication([])


def voice(parts, side=0.0):
    """[(секунд, частота или 0)] → дорожка голоса с обертонами."""
    out = []
    for seconds, pitch in parts:
        t = np.arange(int(seconds * piano.RATE)) / piano.RATE
        out.append(sum(np.sin(2 * np.pi * pitch * k * t) / k for k in range(1, 6)) * .2 if pitch else np.zeros(len(t)))
    mono = np.concatenate(out)
    wide = np.random.default_rng(1).normal(0, .1, len(mono)) * side
    return (np.stack([mono + wide, mono - wide], 1).clip(-1, 1) * 20000).astype(np.int16)


class Scene(unittest.TestCase):
    def test_same_notes_same_time(self):
        score = arrange.arrange(result(SONG, bpm=100, key="C"), 6, band="quartet")
        data = hall.scene(score, False, title="Песня")
        events, _ = piano.events(score)
        self.assertEqual(len(data["piano"]), len(events))
        self.assertAlmostEqual(min(n[0] for n in data["piano"]), events[0][0], 2)
        self.assertEqual([b["key"] for b in data["band"]], ["violin1", "violin2", "viola", "cello"])
        self.assertLess(max(n[1] for n in data["piano"]), 60 / 100 * 1.2)        # клавишу держит рука, а не педаль
        self.assertFalse(data["singers"])
        self.assertEqual(hall.scene(arrange.arrange(result(SONG, bpm=100, key="C"), 6), False)["band"], [])

    def test_who_sings(self):
        line = [(1.2, 130), (.8, 0)] * 8
        self.assertEqual([p["woman"] for p in hall.singers(voice(line), 0, 16)], [False])
        self.assertEqual([p["woman"] for p in hall.singers(voice([(1.2, 330), (.8, 0)] * 8), 0, 16)], [True])
        both = hall.singers(voice([(1.2, 120), (.8, 0), (1.2, 390), (.8, 0)] * 5), 0, 20)
        self.assertEqual([p["woman"] for p in both], [False, True])
        low, high = (np.asarray(p["level"]) for p in both)
        self.assertGreater(low[20], .3)              # первую фразу поёт он, вторую она
        self.assertLess(high[20], .05)
        self.assertGreater(high[100], .3)
        self.assertEqual(len(hall.singers(voice(line, side=1.5), 0, 16)), 3)
        # куплет низко, припев высоко — это один человек; а кто именно, можно поправить самому
        wide = voice([(1.2, 110), (.8, 0)] * 6 + [(1.2, 330), (.8, 0)] * 6)
        self.assertEqual(len(hall.singers(wide, 0, 24)), 1)
        self.assertEqual([p["woman"] for p in hall.singers(wide, 0, 24, "duet")], [False, True])
        self.assertEqual([p["woman"] for p in hall.singers(voice([(1.2, 370), (.8, 0)] * 8), 0, 16, "him")], [False])
        self.assertEqual(len(hall.singers(voice(line), 0, 16, "trio")), 3)
        self.assertEqual(hall.singers(np.zeros((44100 * 5, 2), np.int16), 0, 5), [])

    def test_page_opens(self):
        self.assertTrue(hall.ready())
        host = QWidget()
        host.resize(900, 600)
        host.show()
        score = arrange.arrange(result(SONG[:2], bpm=100, key="C"), 6, band="trio")
        said = []
        stage = hall.Hall(host, lambda: (3.0, True))
        stage.asked.connect(said.append)
        stage.failed.connect(said.append)
        stage.open(hall.scene(score, False))
        end = time.time() + 90
        while time.time() < end and not stage.alive and not said:
            APP.processEvents()
            time.sleep(.01)
        if not stage.alive:             # на машине сборки может не быть видеокарты: программа об этом говорит сама
            stage.leave()
            self.assertTrue(said, "сцена молчит")
            self.skipTest("здесь нет WebGL: " + said[0])
        got = []
        stage.view.page().runJavaScript("play.click(); document.title", got.append)
        end = time.time() + 20
        while time.time() < end and "play" not in said:
            APP.processEvents()
            time.sleep(.01)
        self.assertIn("play", said)
        if os.environ.get("LOVI_SHOTS"):
            for _ in range(200):
                APP.processEvents()
                time.sleep(.02)
            stage.view.grab().save(os.path.join(os.environ["LOVI_SHOTS"], "hall-qt.png"))
        stage.leave()
        host.close()


if __name__ == "__main__":
    unittest.main()
