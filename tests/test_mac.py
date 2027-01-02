"""Mac: слушатель клавиш, сторож раскладки и состав сборки. Последний класс идёт только на настоящем Mac (сборка в CI)."""
import os
import re
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from lovi import mackeys
from lovi.hotkey import guard, system

app = QApplication.instance() or QApplication([])
ROOT = Path(__file__).resolve().parent.parent
US = dict(zip((5, 4, 11, 2, 17, 45), "ghbdtn"))
RU = dict(zip((5, 4, 11, 2, 17, 45), "привет"))


class Keys:
    """Поддельная клавиатура Mac: экран — строка."""

    def __init__(self):
        self.lang, self.screen, self.secret, self.app = "en", "", False, ("заметки", "com.apple.notes")

    def down(self, vk):
        return False

    def held(self):
        return False, False

    def front(self):
        return 10

    def program(self, window):
        return self.app[0]

    def bundle(self, window):
        return self.app[1]

    def playing(self):
        return False

    def of(self, lang):
        return None if lang == "kk" else lang

    def current(self):
        return self.lang

    def switch(self, lang):
        self.lang = lang

    def sign(self, vk, scan, shift, caps, layout=None):
        return " " if scan == 49 else (RU if (layout or self.lang) == "ru" else US).get(scan)

    def erase(self, count):
        self.screen = self.screen[:-count]

    def put(self, words):
        self.screen += words

    def tap(self, vk, with_=()):
        pass


class MacGuardTest(unittest.TestCase):
    def setUp(self):
        for name, value in (("MAC", True), ("WINDOWS", False)):
            patch = mock.patch.object(system, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.keys = Keys()
        self.guard = guard.Guard(board=self.keys)
        self.guard.secure = lambda: self.keys.secret

    def type(self, word):
        """Набрать по номерам клавиш Mac, как это делает перехват; вернуть, придержали ли пробел."""
        for number in word:
            vk = mackeys.vk_of(number)
            if not self.guard.heard(vk, number):
                self.keys.screen += self.keys.sign(vk, number, False, False) or ""
        held = self.guard.heard(mackeys.vk_of(49), 49)
        while not self.guard.jobs.empty():
            job = self.guard.jobs.get()
            getattr(self.guard, "do_" + job[0])(*job[1:])
        return held

    def test_layout_is_fixed(self):
        self.assertTrue(self.type((5, 4, 11, 2, 17, 45)))
        self.assertEqual((self.keys.screen, self.keys.lang), ("привет ", "ru"))

    def test_password_and_terminal_are_left_alone(self):
        for secret, program in ((True, ("safari", "com.apple.safari")), (False, ("терминал", "com.apple.terminal"))):
            self.keys.secret, self.keys.app, self.keys.screen, self.keys.lang = secret, program, "", "en"
            self.guard.window = None
            self.type((5, 4, 11, 2, 17, 45))
            self.assertEqual(self.keys.screen, "ghbdtn ")

    def test_numbers_of_keys(self):
        self.assertEqual([mackeys.vk_of(n) for n in (49, 36, 51, 56)], [0x20, 0x0D, 0x08, 0xA0])
        for number in (0, 12, 49, 51, 57):
            self.assertEqual(mackeys.code_of(mackeys.vk_of(number)), number)
        self.assertTrue(mackeys.pressed(56, mackeys.SHIFT | 0x02))
        self.assertFalse(mackeys.pressed(56, mackeys.SHIFT | 0x04))       # держат правый, отпустили левый


class MacHelpersTest(unittest.TestCase):
    def test_record_hotkeys(self):
        from lovi.screenrec import system as rec
        listeners, fired = [], []
        with mock.patch.object(rec, "MAC", True), mock.patch.object(mackeys, "trusted", return_value=True), \
                mock.patch.object(mackeys.keyboard, "Listener", lambda **kw: listeners.append(kw) or mock.Mock()):
            keys = rec.Hotkeys()
            keys.record.connect(lambda: fired.append("rec"))
            keys.pause.connect(lambda: fired.append("pause"))
            self.assertTrue(keys.start())
            press, release = listeners[0]["on_press"], listeners[0]["on_release"]
            r, p_ = mackeys.KeyCode(15, "r"), mackeys.KeyCode(35, "p")
            press(r)                                        # без модификаторов это просто буква
            release(r)
            press(mackeys.Key.ctrl)
            press(mackeys.Key.shift)
            press(r)
            press(r)                                        # повтор зажатой клавиши
            press(p_)
            self.assertEqual(fired, ["rec", "pause"])
            keys.stop()

    def test_magnet_knows_mac_buttons(self):
        from lovi import macwin
        from lovi.visor import magnet
        with mock.patch.object(macwin, "under", return_value=("AXButton", (0, 0, 80, 30))):
            self.assertEqual(magnet.grip(magnet._Mac().under(10, 10), 10, 10), magnet.GRIP)
        with mock.patch.object(macwin, "under", return_value=("AXGroup", (0, 0, 80, 30))):
            self.assertEqual(magnet.grip(magnet._Mac().under(10, 10), 10, 10), 1.0)


    def test_record_one_window(self):
        from PySide6.QtCore import QRect
        from lovi.screenrec import page
        screen = mock.Mock(**{"geometry.return_value": QRect(0, 0, 1440, 900), "devicePixelRatio.return_value": 2.0})
        fake = mock.Mock(mode="window", window_item=(7, "Safari"), screen_index=0, mac_screens=[3], mics=None, fps=30, cursor_on=True,
                         mic_on=False, system_sound=False)
        fake.screen_now.return_value, fake.screens.return_value = screen, [screen]
        fake.mac_window = lambda keep=0.0: page.RecordPage.mac_window(fake, keep)
        with mock.patch.object(page.system, "MAC", True), mock.patch.object(page.system, "WINDOWS", False), \
                mock.patch.object(page, "physical", return_value=(0, 0, 2880, 1800)), \
                mock.patch.object(page.system, "window_rect", return_value=(100, 50, 800, 600)):
            options = page.RecordPage.capture_options(fake)
        self.assertEqual((options["rect"], options["screen"]), ((200, 100, 1600, 1200), 3))


class BuildTest(unittest.TestCase):
    def test_every_model_goes_into_both_builds(self):
        """Модель, которую читает код, обязана быть в сборке Mac: так потерялся person.onnx."""
        mac = (ROOT / "installer" / "build_mac.sh").read_text("utf-8")
        used = set()
        for source in (ROOT / "lovi").rglob("*.py"):
            if source.name == "selftest.py":         # там пути чужих модулей
                continue
            for name in re.findall(r'with_name\("([\w.-]+\.(?:onnx|bin|zip))"\)', source.read_text("utf-8")):
                used.add((source.parent.relative_to(ROOT) / name).as_posix())
        used.discard("lovi/scan/crisp.onnx")        # нигде не вызывается и в сборку Windows тоже не входит
        self.assertIn("lovi/phonecam/person.onnx", used)
        self.assertEqual([f for f in sorted(used) if f not in mac], [])


@unittest.skipUnless(sys.platform == "darwin", "нужен настоящий Mac")
class RealMacTest(unittest.TestCase):
    def test_system_calls_answer(self):
        board = mackeys.Board()
        self.assertIn(board.sign(0x1000, 0, False, False), ("a", "ф"))
        self.assertIsNotNone(board.of("en"))
        self.assertIn(board.current(), ("en", "ru", "kk", ""))
        self.assertIsInstance(board.held(), tuple)
        self.assertIsInstance(board.program(board.front()), str)
        self.assertIsInstance(mackeys.secure_input(), bool)

    def test_listeners_do_not_crash_without_permission(self):
        for one in (mackeys.keyboard.Listener(on_press=print), mackeys.mouse.Listener(on_click=print)):
            one.start()
            one.stop()

    def test_windows_and_sound_answer(self):
        from lovi import macwin
        self.assertIsInstance(macwin.windows(), list)
        self.assertIsInstance(macwin.programs(), list)
        self.assertEqual(len(macwin.front()), 2)
        macwin.under(10, 10)
        self.assertIsInstance(macwin.sounding(), bool)

    def test_layouts_from_another_thread(self):
        import threading
        board, got = mackeys.Board(), []
        worker = threading.Thread(target=lambda: got.append(board.current()))
        worker.start()
        end = time.monotonic() + 3
        while worker.is_alive() and time.monotonic() < end:
            app.processEvents()
        self.assertEqual(len(got), 1)


if __name__ == "__main__":
    unittest.main()
