"""Цветовая студия Cut: Log, .cube, колёса и то, что окно и ролик считают цвет одинаково."""
import os
import subprocess
import tempfile
import unittest

import numpy as np
from test_cut import Screen, app
from PySide6.QtGui import QColor, QImage

from lovi import convert
from lovi.editor import export, grade, studio


class Numbers(unittest.TestCase):
    def test_untouched_is_empty(self):
        self.assertEqual(grade.clean(grade.full({})), {})
        self.assertEqual(grade.clean({"cam": "nope", "wheels": "x"}), {})

    def test_log_grey_lands_at_display_grey(self):
        for cam, code in (("apple", .4883), ("slog3", 420 / 1023), ("vlog", .4233), ("dlog", .3988), ("clog3", .3434)):
            light = float(grade.linear(np.array([code]), cam)[0])
            self.assertAlmostEqual(light, .18, delta=.02, msg=cam)
            out = grade.colours(np.full((1, 3), code), {"cam": cam})[0]
            self.assertTrue((abs(out - .41) < .04).all(), (cam, out))       # серое осталось серым

    def test_cube(self):
        path = os.path.join(tempfile.mkdtemp(), "inv.cube")
        with open(path, "w") as file:
            file.write("TITLE \"x\"\nLUT_3D_SIZE 2\n" + "".join(f"{1 - r} {1 - g} {1 - b}\n" for b in (0, 1) for g in (0, 1) for r in (0, 1)))
        out = grade.through(np.array([[.2, .5, .9]]), path)
        np.testing.assert_allclose(out, [[.8, .5, .1]], atol=1e-6)
        with open(path, "w") as file:
            file.write("LUT_3D_SIZE 4\n0 0 0\n")
        os.utime(path, (1, 1))
        self.assertRaises(ValueError, grade.read_cube, path)

    def test_window_and_film_match(self):
        data = grade.clean({**grade.full({}), "cam": "apple", "temp": 40, "sat": 70})
        image = QImage(64, 64, QImage.Format_RGB32)
        image.fill(QColor(140, 110, 90))
        seen = grade.apply(image, data).pixelColor(5, 5).getRgb()[:3]
        box = tempfile.mkdtemp()
        source, out = os.path.join(box, "a.png"), os.path.join(box, "b.png")
        image.save(source)
        run = subprocess.run([convert.tool(), "-v", "error", "-i", source, "-vf", grade.filters(data) + "format=rgb24", "-frames:v", "1", out], capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        film = QImage(out).pixelColor(5, 5).getRgb()[:3]
        for a, b in zip(seen, film):
            self.assertLess(abs(a - b), 7, (seen, film))

    def test_awkward_temp_folder(self):
        box = os.path.join(tempfile.mkdtemp(), "C: Влад's [кино], 1;2")
        os.makedirs(box)
        old, tempfile.tempdir = tempfile.tempdir, box
        try:
            chain = grade.filters(grade.clean({**grade.full({}), "cam": "slog3"}))
        finally:
            tempfile.tempdir = old
        run = subprocess.run([convert.tool(), "-v", "error", "-f", "lavfi", "-i", "color=gray:s=64x64,format=yuv420p10le,setparams=color_primaries=bt2020:color_trc=bt709:colorspace=bt2020nc",
                              "-vf", chain + "format=yuv420p", "-frames:v", "1", "-f", "null", "-"], capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)

    def test_looks(self):
        for key, _ in grade.LOOKS:
            out = grade.colours(np.array([[.1, .1, .1], [.5, .4, .3], [.9, .9, .9]]), {"lut": key})
            self.assertTrue(np.isfinite(out).all() and out.min() >= 0 and out.max() <= 1, key)
            self.assertTrue((out[0] < out[2]).all(), key)


class Studio(Screen):
    def test_studio(self):
        self.page.show_start(False)
        path = os.path.join(self.home, "кадр.png")
        subprocess.run([convert.tool(), "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=640x360", "-vf", "eq=contrast=.45:saturation=.5", "-frames:v", "1", path], check=True)
        self.page.take([path], ("main", 0.0))
        self.spin(10, lambda: self.page.project.clips)
        for w in (1240, 720):
            self.host.resize(w, 760)
            self.box.resize(w, 760)
            self.page.setGeometry(0, 0, w, 760)
            if not self.page.studio.isVisible():
                self.page.open_studio()
            panel = self.page.studio
            panel.tab = "wheels"
            panel.change("cam", "apple")
            self.spin(.6)
            self.shot(f"grade-{w}")
            panel.tab = "curves"
            panel.update()
            self.spin(.3)
            self.shot(f"curves-{w}")
        clip = self.page.project.clips[0]
        self.assertEqual(clip.grade["cam"], "apple")
        panel.close_studio()
        self.host.resize(1240, 760)
        self.box.resize(1240, 760)
        self.page.setGeometry(0, 0, 1240, 760)
        self.page.ribbon.pick(clip.id)
        self.page.props.open_ = "tone"
        self.page.props.build(clip.id)
        self.spin(.8)
        self.shot("grade-side")
        out = export.render(self.page.project, os.path.join(self.home, "цвет.mp4"))
        self.assertGreater(os.path.getsize(out), 1000)
        self.page.history.undo()
        panel.close_studio()


del Screen

if __name__ == "__main__":
    unittest.main()
