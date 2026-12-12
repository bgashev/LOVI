"""Экран «Анализ звука»: счёт долей, плашка данных, дорожки голоса и размера."""
import os
import sys
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from PySide6.QtWidgets import QApplication

from lovi.analysis import deck, lanes, pulse

APP = QApplication.instance() or QApplication([])


def song():
    chords = [{"start": 2.0 * i, "end": 2.0 * i + 2, "val": v, "st": "sure", "alt": [], "kind": "chord"}
              for i, v in enumerate(("C", "Am", "F", "G"))]
    return {"duration": 8.0, "beats": [.5 * i for i in range(16)], "bars": [0.0, 2.0, 4.0, 6.0],
            "chords": chords, "sections": [[0.0, 4.0, "Куплет 1", "A"], [4.0, 8.0, "Куплет 2", "A"]],
            "size": 4, "bpm": {"val": "120", "st": "sure", "alt": []}, "a4": {"val": "440.0", "st": "sure"},
            "parts": [{"start": 0, "end": 8.0, "val": "C", "st": "sure", "alt": [], "kind": "part"}],
            "meters": [{"start": 0, "end": 6.0, "val": "4/4", "st": "sure", "alt": [], "kind": "meter"},
                       {"start": 6.0, "end": 8.0, "val": "3/4", "st": "sure", "alt": [], "kind": "meter"}],
            "tempo": [[float(i), 120.0] for i in range(8)], "wave": [.5] * 64, "clips": [],
            "peak": -3.0, "lufs": -14.0, "devs": [], "spectrum": [.5] * 16, "sung": [.0, .4]}


class Screen(unittest.TestCase):
    def test_beat_number(self):
        r = song()
        self.assertEqual(deck.beat_number(r, 0.0), (1, 4))
        self.assertEqual(deck.beat_number(r, 1.0), (3, 4))
        self.assertEqual(deck.beat_number(r, 2.1)[0], 1)

    def test_stats_shows_meter_change(self):
        stats = lanes.Stats()
        stats.result = song()
        tiles = stats.tiles()
        self.assertEqual(len(tiles), 5)
        self.assertIn("4/4 → 3/4", tiles[0][1])
        stats.resize(900, stats.HIGH)
        stats.grab()

    def test_lanes_draw_voice_and_repeats(self):
        line = lanes.Timeline()
        line.resize(1000, 400)
        line.show_result(song())
        self.assertGreater(line.rows()["voice"][1], 0)
        self.assertTrue(line.grab().width() > 0)
        quiet = song()
        quiet.pop("sung")
        line.show_result(quiet)
        self.assertEqual(line.rows()["voice"][1], 0)

    def test_now_card_paints(self):
        now = deck.Now()
        now.resize(700, now.HIGH)
        now.show_result(song())
        now.follow(2.6)
        self.assertEqual(now.index, 1)
        now.grab()

    def test_metronome_clicks_only_on_new_beat(self):
        with tempfile.TemporaryDirectory() as folder:
            click = pulse.Metronome(folder, None)
            played = []
            click.sounds = [type("S", (), {"play": lambda self, n="strong": played.append(n)})(),
                            type("S", (), {"play": lambda self, n="weak": played.append(n)})()]
            beats = [.5 * i for i in range(8)]
            click.follow(0.0, beats, 1)       # выключен: тишина
            self.assertEqual(played, [])
            click.on = True
            click.reset(0.0, beats)
            click.follow(.1, beats, 1)
            click.follow(.55, beats, 2)
            click.follow(.6, beats, 2)
            self.assertEqual(len(played), 1)


if __name__ == "__main__":
    unittest.main()
