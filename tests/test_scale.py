"""Масштаб программы, перезапуск и закреплённые инструменты под настройками."""
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--no-sandbox")
home = tempfile.mkdtemp()
os.environ["HOME"] = os.environ["LOCALAPPDATA"] = home

from PySide6.QtCore import QCoreApplication, Qt
QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
from PySide6.QtWidgets import QApplication

from lovi import scale

app = QApplication.instance() or QApplication([])


def spin(seconds):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(.005)


class Scale(unittest.TestCase):
    def test_early(self):
        for kept, seen in ((None, None), (100, None), (125, "1.25"), (80, "0.8"), (9000, None), ("ерунда", None)):
            with mock.patch.dict(os.environ, {}, clear=False):
                os.environ.pop("QT_SCALE_FACTOR", None)
                scale.early({scale.KEY: kept})
                self.assertEqual(os.environ.get("QT_SCALE_FACTOR"), seen)

    def test_window_always_fits(self):
        self.assertTrue(scale.fits(150, 100, 1920, 1040))
        self.assertFalse(scale.fits(150, 100, 1366, 728))
        self.assertTrue(scale.fits(100, 150, 900, 480))          # вернуться назад можно всегда

    def test_new_copy_waits(self):
        with mock.patch.object(scale.subprocess, "Popen") as run, mock.patch.dict(os.environ, {"QT_SCALE_FACTOR": "1.25"}):
            scale.relaunch()
        env = run.call_args.kwargs["env"]
        self.assertEqual(env[scale.AFTER], str(os.getpid()))
        self.assertNotIn("QT_SCALE_FACTOR", env)                 # иначе новая копия осталась бы в старом размере
        self.assertTrue(scale.alive(os.getpid()))


class Settings(unittest.TestCase):
    def test_pick_and_dock(self):
        from lovi import ui
        w = ui.Window()
        self.addCleanup(w.close)
        w.resize(1180, 760)
        w.show()
        spin(.3)
        w.sheet.set_open(True)
        self.assertFalse(w.taskdock.allowed())                   # капсула над настройками не висит
        w.sheet.show_page(w.sheet.keys.index("Оформление"))
        spin(.8)
        pick = w.scale_pick
        self.assertTrue(pick.go.isHidden())
        with mock.patch.object(pick, "room", lambda: (2560, 1400)):
            pick.pick.select("125")
            pick.choose(125)
            spin(.4)
            self.assertEqual(w.settings[scale.KEY], 125)
            self.assertFalse(pick.go.isHidden())
            if os.environ.get("SHOT"):
                bar = w.sheet.pages[w.sheet.index] if hasattr(w.sheet, "pages") else None
                pick.parentWidget().grab().save(os.environ["SHOT"] + "scale.png")
                w.grab().save(os.environ["SHOT"] + "theme.png")
        with mock.patch.object(pick, "room", lambda: (1000, 700)):
            pick.choose(150)
            self.assertTrue(pick.go.isHidden())
            self.assertEqual(w.settings[scale.KEY], 125)         # не влезет — не запоминаем
        with mock.patch.object(scale, "relaunch") as again, mock.patch.object(w, "really_quit") as out, \
                mock.patch.object(ui.taskdock, "collect", lambda _: []):
            w.start_again()
        again.assert_called_once()
        out.assert_called_once()


if __name__ == "__main__":
    unittest.main()
