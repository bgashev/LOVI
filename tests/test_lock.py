"""Замок LOVI: PIN и код восстановления, живое лицо против фото и чужого движения, экран поверх окна.
Настоящую камеру и сеть не трогаем."""
import math
import os
import random
import tempfile
import time
import unittest

home = tempfile.mkdtemp()
os.environ.update(HOME=home, XDG_DATA_HOME=home, APPDATA=home, LOVI_DATA=home, QT_QPA_PLATFORM="offscreen")
import numpy as np
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication, QWidget

from lovi.lock import core, liveness
from lovi.lock.guard import Guard

app = QApplication.instance() or QApplication([])

ME = [1.0] + [0.0] * 127
OTHER = [0.0, 1.0] + [0.0] * 126


class Core(unittest.TestCase):
    def setUp(self):
        core.remove()

    def test_no_lock_until_a_pin_is_set(self):
        self.assertFalse(core.enabled())
        self.assertTrue(core.check("что угодно"))
        with self.assertRaises(ValueError):
            core.create("12")
        with self.assertRaises(ValueError):
            core.create("12ab")

    def test_pin_is_not_kept_and_checks(self):
        code = core.create("2580", "a@b.c")
        text = core.path().read_text(encoding="utf-8")
        self.assertNotIn("2580\"", text)
        self.assertNotIn(code, text)
        self.assertEqual((core.length(), core.account()), (4, "a@b.c"))
        self.assertFalse(core.check("2581"))
        self.assertTrue(core.check("2580"))
        core.change("135790")
        self.assertTrue(core.check("135790"))
        self.assertFalse(core.check("2580"))

    def test_wrong_pins_bring_a_growing_pause(self):
        core.create("2580")
        for _ in range(4):
            self.assertFalse(core.check("0000", now=1000))
        self.assertEqual(core.wait_left(now=1000), 0)
        core.check("0000", now=1000)
        self.assertEqual(core.wait_left(now=1000), 30)
        self.assertFalse(core.check("2580", now=1010))          # во время паузы и верный не принимается
        core.check("0000", now=1031)
        self.assertEqual(core.wait_left(now=1031), 60)
        self.assertTrue(core.check("2580", now=1100))
        self.assertEqual(core.wait_left(now=1100), 0)

    def test_recovery_code_removes_the_lock(self):
        code = core.create("2580")
        core.change("1111")                                       # код после смены PIN тот же
        self.assertFalse(core.recover("AAAA-BBBB-CCCC"))
        self.assertTrue(core.recover(code.lower().replace("-", " ")))
        self.assertFalse(core.enabled())

    def test_face_is_blocked_after_three_bad_tries(self):
        core.create("2580")
        self.assertFalse(core.face_allowed())                    # лица ещё нет
        core.set_face(ME, [ME])
        for _ in range(3):
            self.assertTrue(core.face_allowed())
            core.face_result(False)
        self.assertFalse(core.face_allowed())
        self.assertTrue(core.check("2580"))                      # PIN возвращает лицо
        self.assertTrue(core.face_allowed())


def rotate(spots, degrees, flat):
    a = math.radians(degrees)
    out = {}
    for key, (x, y, z) in spots.items():
        z = 0 if flat else z
        out[key] = (320 + x * math.cos(a) - z * math.sin(a), 240 + y)
    return out


def head(yaw=0.0, eyes=1.0, mouth=0.0, flat=False, shift=0):
    """(лица, сетка) игрушечной головы: нос ближе к камере. flat — та же голова на листе бумаги."""
    lid, gap = 6 * eyes, 2 + 34 * mouth
    spots = {33: (-60, -30, 0), 133: (-24, -30, 0), 362: (24, -30, 0), 263: (60, -30, 0),
             159: (-42, -30 - lid, 0), 145: (-42, -30 + lid, 0), 386: (42, -30 - lid, 0), 374: (42, -30 + lid, 0),
             61: (-30, 45, 0), 291: (30, 45, 0), 13: (0, 45 - gap / 2, -5), 14: (0, 45 + gap / 2, -5),
             10: (0, -90, 8), 152: (0, 90, 8), 1: (0, 12, -36), 4: (0, 8, -34), 5: (0, -4, -28), 195: (0, -14, -22)}
    seen = rotate(spots, yaw, flat)
    points = np.zeros((468, 2))
    for key, at in seen.items():
        points[key] = at
    points[:, 0] += shift
    marks = np.array([(points[33] + points[133]) / 2, (points[362] + points[263]) / 2, points[1], points[61], points[291]])
    return [{"box": (245 + shift, 150, 150, 190), "marks": marks}], points


ACT = {"left": dict(yaw=-30), "right": dict(yaw=30), "blink": dict(eyes=.1), "mouth": dict(mouth=1.0)}


def play(person, known=ME, seed=1, seconds=40.0):
    """person(состояние, секунд в этом действии) → что видит камера. Возвращает последнее состояние."""
    check = liveness.Check(ME, [], 0.0, random.Random(seed))
    state, now, since, was = {"stage": "find", "action": ""}, 0.0, 0.0, None
    while now < seconds and state["stage"] not in ("done", "failed"):
        now += 1 / 30
        key = (state["stage"], state.get("step"))
        if key != was:
            was, since = key, now
        faces, points = person(state, now - since)
        state = check.update(faces, points, now, lambda marks: known)
    return state, check


def obedient(state, t, **extra):
    """Живой человек: делает, что просят, моргание отпускает."""
    pose = {}
    if state["stage"] == "act" and not (state["action"] == "blink" and t > .6):
        pose = ACT[state["action"]]
    return head(**pose, **extra)


class Liveness(unittest.TestCase):
    def test_a_live_owner_passes_every_order(self):
        for seed in range(30):
            state, check = play(obedient, seed=seed)
            self.assertEqual(state["stage"], "done", (seed, check.steps, state))
            self.assertEqual(len(set(check.steps)), 3)
            self.assertTrue({"left", "right"} & set(check.steps))

    def test_a_still_picture_never_passes(self):
        state, _ = play(lambda s, t: head())
        self.assertEqual((state["stage"], state["reason"]), ("failed", "slow"))

    def test_a_turned_sheet_of_paper_is_not_a_turned_head(self):
        for seed in range(30):
            state, check = play(lambda s, t, **k: obedient(s, t, flat=True), seed=seed)
            self.assertEqual(state["stage"], "failed", (seed, check.steps, state))

    def test_paper_bent_until_the_turn_counts_is_called_a_photo(self):
        def bent(state, t):
            faces, points = head(flat=True)
            way = {"left": -1, "right": 1}.get(state["action"], 0)
            faces[0]["marks"][2][0] += 30 * way           # «поворот» по пяти точкам есть, глубины в сетке нет
            if state["action"] in ("blink", "mouth") and t < .6:
                return head(**ACT[state["action"]], flat=True)
            return faces, points
        state, _ = play(bent)
        self.assertEqual((state["stage"], state["reason"]), ("failed", "flat"))

    def test_a_recording_that_does_something_else_fails(self):
        def recording(state, t):
            if state["stage"] == "act":
                other = {"left": "right", "right": "left", "blink": "left", "mouth": "right"}[state["action"]]
                return head(**ACT[other])
            return head()
        for seed in range(12):
            state, _ = play(recording, seed=seed)
            self.assertEqual((state["stage"], state["reason"]), ("failed", "wrong"), seed)

    def test_a_stranger_and_a_swap_fail(self):
        state, _ = play(obedient, known=OTHER)
        self.assertEqual((state["stage"], state["reason"]), ("failed", "stranger"))

        def swapped(state, t):
            return obedient(state, t, shift=200 if state["stage"] == "act" else 0)
        state, _ = play(swapped)
        self.assertEqual((state["stage"], state["reason"]), ("failed", "jump"))

    def test_face_leaving_the_frame_fails(self):
        state, _ = play(lambda s, t: ([], None) if s["stage"] == "act" else head())
        self.assertEqual((state["stage"], state["reason"]), ("failed", "lost"))


class Host(QWidget):
    """Окно программы в том объёме, что нужен сторожу."""

    def __init__(self):
        super().__init__()
        self.intro = self.gate = None
        self.viewers, self.grips, self.state = {}, [], "home"
        self.drops, self.update_line = QWidget(self), QWidget(self)
        self.sheet = type("Sheet", (), {"opened": False})()
        self.tools = type("Tools", (), {"pages": {}})()
        self.focused = 0
        self.resize(900, 640)

    def recording(self):
        return False

    def focus_main(self):
        self.focused += 1

    def toggle_max(self):
        pass


def wait(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(.01)


def until(ready, limit=20.0):
    """Ждём по делу, а не по часам: на занятой машине сборки таймеры опаздывают."""
    end = time.monotonic() + limit
    while time.monotonic() < end and not ready():
        app.processEvents()
        time.sleep(.01)
    return ready()


class Screen(unittest.TestCase):
    def setUp(self):
        core.remove()

    def test_lock_covers_the_window_and_only_the_pin_opens(self):
        host = Host()
        host.show()
        guard = Guard(host)
        guard.lock()
        self.assertFalse(guard.locked())                          # без PIN запирать нечем
        core.create("2580")
        extra = QWidget(host)
        guard.lock()
        extra.show()
        extra.raise_()                                            # что-то всплыло поверх
        wait(.4)
        order = [w for w in host.children() if isinstance(w, QWidget)]
        self.assertGreater(order.index(guard.screen), order.index(extra))
        override = QKeyEvent(QEvent.ShortcutOverride, Qt.Key_Escape, Qt.NoModifier)
        override.ignore()
        self.assertTrue(app.sendEvent(guard.screen.pad, override))
        for digit in "1111":
            guard.screen.pad.press(digit)
        pad = guard.screen.pad
        self.assertTrue(until(lambda: pad.tone == "bad"))
        self.assertTrue(until(lambda: not pad.tone and not pad.pin))      # точки опустели, можно снова
        self.assertTrue(guard.locked())
        for digit in "2580":
            app.sendEvent(guard.screen.pad, QKeyEvent(QEvent.KeyPress, Qt.Key_0 + int(digit), Qt.NoModifier, digit))
        self.assertTrue(until(lambda: not guard.locked()), (pad.pin, pad.tone, guard.screen and guard.screen.leaving))
        self.assertEqual(host.focused, 1)

    def test_recovery_from_the_lock_screen(self):
        host = Host()
        host.show()
        opened = []
        host.skip_intro = lambda: None
        host.open_settings = lambda: opened.append(1)
        host.sheet = type("Sheet", (), {"opened": False, "keys": ["Блокировка"], "show_page": lambda self, i: None})()
        host.lock_prefs = type("Prefs", (), {"refresh": lambda self: None, "say": lambda self, w: None})()
        code = core.create("2580")
        guard = Guard(host)
        guard.lock()
        guard.screen.show_reset()
        guard.screen.panel.code.input.setText(code)
        guard.screen.panel.submit()
        until(lambda: not guard.locked())
        self.assertEqual((guard.locked(), core.enabled(), opened), (False, False, [1]))


if __name__ == "__main__":
    unittest.main()
