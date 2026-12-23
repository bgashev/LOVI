"""Экран редактора: запись с клавиатуры, микшер, заготовки, MIDI-файл, партии отдельно."""
import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import test_notation_page
from lovi.notation import files, midi_in, take, templates
from lovi.notation.model import Q, Score


class Taking(unittest.TestCase):
    setUp, tearDown = test_notation_page.Screen.setUp, test_notation_page.Screen.tearDown

    def test_record(self):
        page = self.page
        page.open_score(Score(bars=4))
        now = [100.0]
        with mock.patch.object(page.keys, "open", return_value="Клавиатура"), mock.patch.object(page.piano, "play", return_value=True), \
                mock.patch.object(page.piano, "touch_key"), mock.patch("lovi.notation.page.time.monotonic", lambda: now[0]), \
                mock.patch.object(page, "isVisible", return_value=True):
            page.toggle_rec()
            lead = page.taking[0].lead
            beat = 60 / page.score.bpm
            for n, midi in enumerate((60, 64, 67, 48)):
                now[0] = lead + n * beat + .03
                page.key_down(midi, .6)
                now[0] = lead + (n + .9) * beat
                page.key_up(midi)
            page.toggle_rec()
        self.assertIsNone(page.taking)
        self.assertEqual(sorted((e.staff, e.t // Q, e.d // Q, e.pitches[0].midi) for e in page.score.events),
                         [(0, 0, 1, 60), (0, 1, 1, 64), (0, 2, 1, 67), (1, 3, 1, 48)])
        page.undo()
        self.assertFalse(page.score.events)

    def test_early_note_is_the_first_beat(self):
        record = take.Take(0)
        record.press(60, .5, -.1)
        record.release(60, .5)
        record.press(62, .5, -2)
        record.release(62, -1.5)
        self.assertEqual([x[2] for x in record.finish(1)], [60])

    def test_templates_mixer_and_files(self):
        page = self.page
        page.open_score(templates.make("Рок-группа"))
        self.assertEqual((page.band_name(), page.staff), ("Рок-группа", 2))
        for key in ("c", "d"):
            page.letter("cd".index(key), False)
        page.staff, page.caret = 5, 0
        page.letter(4, False)
        self.assertEqual(page.score.kind(page.score.events[-1].staff), "drums")
        page.toggle_mixer()
        page.mix(lambda: page.flip("mute", "voice"))
        self.assertTrue(next(r for r in page.mixer.rows if r[0] == "voice")[3])
        page.mixer.grab()
        with tempfile.TemporaryDirectory() as folder:
            made = page.write_parts(folder)
            self.assertEqual(len(made), 4)
            path = os.path.join(folder, "a.mid")
            with open(path, "wb") as out:
                out.write(files.midi(page.score))
            page.load(path)
            self.assertEqual([k for k, _ in page.score.parts], ["voice", "drums"])
            with open(path, "wb") as out:
                out.write(b"junk")
            page.load(path)                    # битый файл не роняет редактор и не стирает ноты
            self.assertTrue(page.score.events)
        page.change_band(lambda: midi_in.edit.toggle_part(page.score, "flute"))
        self.assertIn("flute", [k for k, _ in page.score.parts])


if __name__ == "__main__":
    unittest.main()
