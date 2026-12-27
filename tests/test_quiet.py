"""Автообновление: что мешает тихой установке, как запускается установщик и когда окно молчит."""
import os
import sys
import tempfile
import unittest
from unittest import mock

home = tempfile.mkdtemp()
os.environ.update(HOME=home, XDG_DATA_HOME=home, APPDATA=home, LOVI_DATA=os.path.join(home, "data"),
                  QT_QPA_PLATFORM="offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QCoreApplication, Qt

QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])

from lovi import appupdate, quiet, widgets
from lovi.ui import Window

widgets._still = True
NEW = {"version": "99.0", "url": "u", "sum": "s"}


class Quiet(unittest.TestCase):
    def setUp(self):
        self.on = mock.patch.object(appupdate, "enabled", return_value=True)
        self.on.start()
        self.addCleanup(self.on.stop)
        here = mock.patch.object(quiet, "able", return_value=True)     # на Mac из исходников подменять нечего
        here.start()
        self.addCleanup(here.stop)

    def test_off_by_default_and_tried_once(self):
        self.assertFalse(quiet.may_try({}, "99.0"))
        self.assertTrue(quiet.may_try({quiet.KEY: True}, "99.0"))
        self.assertFalse(quiet.may_try({quiet.KEY: True, quiet.TRIED: quiet.pair("99.0")}, "99.0"))

    def test_installer_arguments(self):
        with mock.patch.object(appupdate, "MAC", False), mock.patch("subprocess.Popen") as run:
            appupdate.install("S.exe")
            appupdate.install("S.exe", "tray")
            appupdate.install("S.exe", "")
        usual, tray, none = [call.args[0] for call in run.call_args_list]
        self.assertIn("/SILENT", usual)
        self.assertIn("/VERYSILENT", tray)
        self.assertIn("/RELAUNCH=tray", tray)
        self.assertNotIn("/SILENT", tray)
        self.assertIn("/NORUN=1", none)

    def test_window_silent_and_waits_for_work(self):
        with mock.patch.object(Window, "check_release"):
            window = Window()
        window.settings[quiet.KEY] = True
        window.settings[quiet.TRIED] = ""
        with mock.patch.object(Window, "fetch_update") as fetch:
            window.on_release(NEW, False, "")
        fetch.assert_called_once()
        self.assertTrue(window.hushed())
        self.assertTrue(window.update_line.isHidden())
        self.assertFalse(quiet.busy(window))
        window.compressor.state = "work"
        self.assertTrue(quiet.busy(window))
        window.compressor.state = "setup"
        # скачано, окно спрятано, дел нет, человек ушёл: закрываемся и ставим в трей
        setup = os.path.join(home, "LOVI-Setup.exe")
        open(setup, "w").close()
        window.stage, window.setup_path, window.tray = "ready", setup, mock.Mock()
        with mock.patch.object(Window, "really_quit") as leave, mock.patch.object(quiet, "away", return_value=False):
            window.quiet_tick()
            leave.assert_not_called()
        with mock.patch.object(Window, "really_quit") as leave, mock.patch.object(quiet, "away", return_value=True):
            window.quiet_tick()
            leave.assert_called_once()
        self.assertEqual(window.after_quit, (setup, "tray"))
        self.assertTrue(window.no_light)
        self.assertFalse(window.hushed())       # не вышло бы: в другой раз уже по кнопке, на виду

    def test_light_process_leaves_to_install(self):
        life = mock.Mock(leaving=False, after=None)
        life.host.settings = {quiet.KEY: True}
        life.host.hotkey = None
        light = quiet.Light.__new__(quiet.Light)
        light.life, light.found, light.working = life, ("99.0", "S.exe"), False
        with mock.patch.object(quiet, "away", return_value=False):
            light.tick()
        life.leave.assert_not_called()
        with mock.patch.object(quiet, "away", return_value=True):
            light.tick()
        life.leave.assert_called_once_with(handover=False)
        self.assertEqual(life.after, ("S.exe", "light"))

    def test_quit_installs_downloaded(self):
        with mock.patch.object(Window, "check_release"):
            window = Window()
        window.settings.update({quiet.KEY: True, quiet.TRIED: ""})
        setup = os.path.join(home, "LOVI-Setup.exe")
        open(setup, "w").close()
        with mock.patch.object(Window, "fetch_update"):
            window.on_release(NEW, False, "")
        window.stage, window.setup_path = "ready", setup
        window.quitting = True
        window.close()
        self.assertEqual(window.after_quit, (setup, ""))

    def test_asked_by_hand_is_visible(self):
        with mock.patch.object(Window, "check_release"):
            window = Window()
        window.settings[quiet.KEY] = True
        window.settings[quiet.TRIED] = ""
        window.on_release(NEW, True, "")
        self.assertFalse(window.hushed())


if __name__ == "__main__":
    unittest.main()
