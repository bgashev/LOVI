"""«Обрезать звук»: обработка и пульт."""
import os
import subprocess
import tempfile
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from lovi import convert, toolwork  # noqa: E402


def tone(folder, name="s.wav"):
    """1 с тишины, 6 с тона, 1 с тишины."""
    path = os.path.join(folder, name)
    subprocess.run([convert.tool(), "-y", "-v", "error", "-f", "lavfi", "-i",
                    "sine=f=440:d=6:r=44100", "-af", "adelay=1000:all=1,apad=pad_dur=1", "-ac",
                    "2", path], check=True)
    return path


def edit(**change):
    return dict(toolwork.EDIT, a=0.0, b=8.0) | change


class Processing(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.folder = self.temp.name
        self.path = tone(self.folder)

    def tearDown(self):
        self.temp.cleanup()

    def length(self, path):
        return toolwork.media_info(path)["duration"]

    def save(self, out="wav", **change):
        return toolwork.export_edit(self.path, edit(**change), out, self.folder)

    def test_keep_cut_speed(self):
        self.assertAlmostEqual(self.length(self.save(a=2.0, b=5.0)), 3.0, 1)
        self.assertAlmostEqual(self.length(self.save(a=2.0, b=5.0, cut=True)), 5.0, 1)
        self.assertAlmostEqual(self.length(self.save(speed=1.25)), 6.4, 0)

    def test_everything_at_once(self):
        for out in toolwork.SOUND_OUT:
            made = self.save(out, a=1.0, b=7.0, fi=2.0, fo=3.0, vol=1.5, norm=True, mono=True,
                             speed=.8)
            info = toolwork.media_info(made)
            self.assertAlmostEqual(info["duration"], 7.5, 0)
            self.assertRegex(info["audio"][0], "mono|1 channels")
            self.assertTrue(made.endswith(out))
            self.assertNotIn("192000", info["audio"][0])

    def test_fade_is_quiet_at_the_start(self):
        made = self.save(a=1.0, b=7.0, fi=3.0)
        peaks = toolwork.waveform(made, 6.0, 60, absolute=True)
        self.assertLess(max(peaks[:3]), max(peaks[-20:]) * .2)

    def test_fades_fit_the_piece(self):
        self.assertEqual(toolwork.edit_fades(4.0, edit(fi=10.0, fo=10.0)), (4.0, 0.0))
        self.assertEqual(toolwork.edit_fades(60.0, edit(fi=12.0, fo=3.0)), (10.0, 3.0))

    def test_silence_at_the_edges(self):
        peaks = toolwork.waveform(self.path, 8.0, 160, absolute=True)
        a, b = toolwork.quiet_edges(peaks, 8.0, 0.0, 8.0)
        self.assertAlmostEqual(a, .95, 1)
        self.assertAlmostEqual(b, 7.05, 1)
        self.assertEqual(toolwork.quiet_edges([0.0] * 10, 8.0, 0.0, 8.0), (0.0, 8.0))

    def test_nothing_left(self):
        with self.assertRaises(toolwork.Failed):
            self.save(cut=True)

    def test_preview(self):
        info = toolwork.media_info(self.path)
        target = os.path.join(self.folder, "p.wav")
        toolwork.preview_edit(self.path, info, edit(a=2.0, b=4.0, cut=True, fi=1.0), target)
        self.assertAlmostEqual(self.length(target), 6.0, 1)


class Panel(unittest.TestCase):
    def test_edit_undo_and_save(self):
        from PySide6.QtWidgets import QApplication
        from lovi.toolbox import full_page
        from lovi.ui import Window
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as folder:
            os.environ["LOVI_DATA"] = folder
            window = Window()
            window.resize(900, 640)
            window.show()
            page = window.tools.screen("audio")
            self.assertIsInstance(page, full_page("audio"))
            window.tools.open("audio")
            page.add([tone(folder)])
            until = time.monotonic() + 20
            while (not page.loaded() or not page.wave.peaks) and time.monotonic() < until:
                app.processEvents()
            self.assertEqual(page.action(), ("Пока без изменений", False))
            page.trim_silence()
            self.assertGreater(page.wave.edit["a"], .8)
            page.slid("fi", 99)
            page.commit()
            self.assertAlmostEqual(page.wave.edit["fi"], toolwork.edit_length(
                page.wave.length, page.wave.edit), 1)
            page.mode.select("cut")
            self.assertTrue(page.wave.edit["cut"])
            page.step_back()
            self.assertFalse(page.wave.edit["cut"])
            page.step_back()
            page.step_back()
            self.assertEqual(page.wave.edit["a"], 0.0)
            self.assertFalse(page.undo.isEnabled())
            page.step_forward()
            self.assertGreater(page.wave.edit["a"], .8)
            self.assertTrue(page.action()[1])
            page.format.select("mp3")
            made = page.job()(lambda *_: None, lambda: False)
            self.assertTrue(os.path.getsize(made[0]))
            window.close()


if __name__ == "__main__":
    unittest.main()
