"""Замок LOVI: PIN и код восстановления, живое лицо против фото и чужого движения, экран поверх окна.
Настоящую камеру и сеть не трогаем."""
import math
import os
import tempfile
import time
import unittest

home = tempfile.mkdtemp()
os.environ.update(HOME=home, XDG_DATA_HOME=home, APPDATA=home, LOVI_DATA=home, QT_QPA_PLATFORM="offscreen")
import numpy as np
from PIL import Image
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication, QWidget

from lovi.lock import alive, core, liveness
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
             61: (-30, 45, 0), 291: (30, 45, 0), 78: (-27, 45, 0), 308: (27, 45, 0), 13: (0, 45 - gap / 2, -5), 14: (0, 45 + gap / 2, -5),
             10: (0, -90, 8), 152: (0, 90, 8), 1: (0, 12, -36), 4: (0, 8, -34), 5: (0, -4, -28), 195: (0, -14, -22)}
    seen = rotate(spots, yaw, flat)
    points = np.zeros((468, 2))
    for key, at in seen.items():
        points[key] = at
    points[:, 0] += shift
    marks = np.array([(points[33] + points[133]) / 2, (points[362] + points[263]) / 2, points[1], points[61], points[291]])
    return [{"box": (245 + shift, 150, 150, 190), "marks": marks}], points


def play(person, known=ME, seconds=30.0, live=None):
    """person(состояние, секунд с начала) → что видит камера. Возвращает последнее состояние и прошедшее время."""
    check = liveness.Check(ME, [], 0.0)
    state, now = {"stage": "find", "action": ""}, 0.0
    while now < seconds and state["stage"] not in ("done", "failed"):
        now += 1 / 20
        faces, points = person(state, now)
        state = check.update(faces, points, now, lambda marks: known, live and (lambda box: live(now)))
    return state, now


def blinking(state, t, **extra):
    """Живой человек: моргает раз в две секунды."""
    return head(eyes=.1 if t % 2.0 > 1.8 else 1.0, **extra)


def squashed(k, **extra):
    """Фото, наклонённое от камеры: всё сплющено по высоте вместе с веками."""
    faces, points = head(flat=True, **extra)
    points[:, 1] = 240 + (points[:, 1] - 240) * k
    faces[0]["marks"][:, 1] = 240 + (faces[0]["marks"][:, 1] - 240) * k
    return faces, points


class Nets(unittest.TestCase):
    """Сети живого лица открываются и отвечают числом; рамка у края кадра не выходит за него."""

    def test_the_models_load_and_answer(self):
        net = alive.Alive()
        picture = Image.new("RGB", (640, 360), (90, 90, 90))
        for box in ((245, 80, 150, 190), (0, 0, 150, 190), (500, 200, 140, 160), (10, 0, 620, 358)):
            self.assertEqual(alive.cut(np.asarray(picture), box, 4.0).shape, (1, 3, 80, 80))
            score, dim = net.score(picture, box)
            self.assertTrue(0 <= score <= 1)
            self.assertFalse(dim)
        self.assertTrue(net.score(Image.new("RGB", (640, 360)), (245, 80, 150, 190))[1])


class Liveness(unittest.TestCase):
    def test_the_owner_gets_in_by_looking_and_blinking(self):
        state, took = play(blinking)
        self.assertEqual(state["stage"], "done", state)
        self.assertLess(took, 2.6)

    def test_weak_lids_count_when_the_picture_of_the_eyes_changes(self):
        def run(eyes, gloss):
            check = liveness.Check(ME, [], 0.0)
            state, now = {"stage": "find"}, 0.0
            while now < 20 and state["stage"] not in ("done", "failed"):
                now += 1 / 20
                shut = now % 3.0 > 2.0                  # прикрыл на секунду
                faces, points = head(eyes=eyes if shut else 1.0)
                state = check.update(faces, points, now, lambda marks: ME, None, gloss if shut else .30)
            return state["stage"]
        self.assertEqual(run(.72, .12), "done")         # сетка недожала веки, но зрачков не видно
        self.assertEqual(run(1.0, .12), "failed")       # веки на месте: одной картинки мало
        self.assertEqual(run(.1, .30), "done")          # сетка увидела сама

    def test_a_still_picture_never_passes(self):
        state, _ = play(lambda s, t: head())
        self.assertEqual((state["stage"], state["reason"]), ("failed", "slow"))

    def test_a_tilted_or_waved_photo_does_not_blink(self):
        for k in (.5, .7):
            state, _ = play(lambda s, t: squashed(1.0 if t % 2.0 < 1.6 else k))
            self.assertNotEqual(state["stage"], "done", (k, state))
        state, _ = play(lambda s, t: head(flat=True, shift=int(20 * np.sin(t * 3))))
        self.assertNotEqual(state["stage"], "done", state)

    def test_a_turned_sheet_of_paper_is_called_a_photo(self):
        state, _ = play(lambda s, t: head(flat=True, yaw=0 if t < 1 else 30))
        self.assertEqual(state["stage"], "failed", state)

    def test_a_stranger_and_a_swap_fail(self):
        state, _ = play(blinking, known=OTHER)
        self.assertEqual((state["stage"], state["reason"]), ("failed", "stranger"))
        state, _ = play(lambda s, t: blinking(s, t, shift=200 if s["stage"] == "act" else 0))
        self.assertEqual((state["stage"], state["reason"]), ("failed", "jump"))

    def test_a_video_on_a_screen_does_not_pass_even_blinking(self):
        state, took = play(blinking, live=lambda t: (.01, False))
        self.assertEqual((state["stage"], state["reason"]), ("failed", "screen"))
        self.assertLess(took, 4)

    def test_the_live_owner_is_not_slowed_down_by_the_screen_check(self):
        state, took = play(blinking, live=lambda t: (.95, False))
        self.assertEqual(state["stage"], "done", state)
        self.assertLess(took, 2.6)
        state, _ = play(blinking, live=lambda t: (.05 if .4 < t < .7 else .8, False))      # пара плохих кадров
        self.assertEqual(state["stage"], "done", state)

    def test_darkness_is_named_instead_of_a_screen(self):
        state, _ = play(blinking, live=lambda t: (.05, True))
        self.assertEqual((state["stage"], state["reason"]), ("failed", "dark"))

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
        extra.raise_()                                            # как переключатель в шапке: поднял себя сам
        order = [w for w in host.children() if isinstance(w, QWidget)]
        self.assertGreater(order.index(guard.screen), order.index(extra))   # и тут же накрыт, без мигания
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


def test_guard_locks_after_sleep(tmp_path, monkeypatch):
    """Компьютер спал: замок встаёт сам, а с выключенной настройкой нет."""
    from PySide6.QtWidgets import QApplication, QWidget

    from lovi.lock import core, guard

    monkeypatch.setenv("LOVI_DATA", str(tmp_path))
    app = QApplication.instance() or QApplication([])
    window = QWidget()
    window.recording = lambda: False
    watcher = guard.Guard(window)
    locked = []
    monkeypatch.setattr(watcher, "lock", lambda: locked.append(1))
    monkeypatch.setattr(core, "enabled", lambda: True)
    options = {"system": True, "idle": 0, "tray": True}
    monkeypatch.setattr(core, "option", options.get)
    watcher._rested()
    assert not locked
    watcher.seen -= guard.ASLEEP + 5
    watcher._rested()
    assert locked == [1]
    options["system"] = False
    watcher.seen -= guard.ASLEEP + 5
    watcher._rested()
    assert locked == [1] and app is not None


def scene(tasks, video=None):
    """Живой человек делает то, что просят; video(t) — ролик, которому всё равно, что просят."""
    check = liveness.Check(ME, [], 0.0, tasks)
    state, now, since, action = {"stage": "find", "action": ""}, 0.0, 0.0, ""
    while now < 30 and state["stage"] not in ("done", "failed"):
        now += 1 / 20
        if state["action"] != action:
            action, since = state["action"], now
        if video:
            faces, points = video(now)
        elif action == "blink" or not action:
            faces, points = blinking(state, now)
        else:
            late = now - since > .4
            faces, points = head(yaw={"left": -30, "right": 30}.get(action, 0) if late else 0,
                                 mouth=1.0 if late and action == "mouth" else 0)
        state = check.update(faces, points, now, lambda marks: ME)
    return state, now


def test_owner_passes_random_tasks():
    for tasks in (["left", "mouth"], ["mouth", "right"], ["right", "left"]):
        state, took = scene(list(tasks))
        assert state["stage"] == "done", (tasks, state)
        assert took < 9, took


def test_video_with_every_move_is_refused():
    def video(t):                       # моргает, потом сам крутит головой и открывает рот по кругу
        if t < 2.5:
            return blinking(None, t)
        step = int((t - 2.5) / .8) % 6
        return head(yaw={1: 30, 3: -30}.get(step, 0), mouth=1.0 if step == 5 else 0)

    for tasks in (["left", "mouth"], ["mouth", "right"]):
        state, _ = scene(list(tasks), video)
        assert (state["stage"], state["reason"]) == ("failed", "wrong"), state


def test_random_tasks_differ():
    seen = {tuple(liveness.Check(ME, [], 0.0, "random").tasks) for _ in range(200)}
    assert len(seen) == 6 and all(a != b for a, b in seen)


def test_learns_only_a_similar_look_and_camera_must_be_real(tmp_path, monkeypatch):
    from lovi.lock import camera

    monkeypatch.setenv("LOVI_DATA", str(tmp_path))
    core.create("2580")
    core.set_face(ME, [ME])
    glasses = [.36, .933] + [0.0] * 126
    assert not core.learn([OTHER, OTHER])               # чужой, а PIN потом ввёл хозяин
    assert not core.learn([glasses])                    # одного кадра мало
    assert core.learn([glasses, glasses])
    assert len(core.face()[1]) == 2
    core.set_face(ME, [ME])                             # записался заново — выученное забыто
    assert len(core.face()[1]) == 1
    for name in ("OBS Virtual Camera", "LOVI Camera", "ManyCam", "DroidCam Source"):
        assert not camera.real(name), name
    for name in ("Integrated Camera", "HP TrueVision HD", "Logitech HD Pro Webcam C920", "FaceTime HD Camera"):
        assert camera.real(name), name


def test_intruders_are_kept_and_wiped(tmp_path, monkeypatch):
    from PySide6.QtGui import QImage

    from lovi.lock import intruders

    monkeypatch.setenv("LOVI_DATA", str(tmp_path))
    shot = QImage(640, 360, QImage.Format_RGB888)
    shot.fill(0x336699)
    for i in range(intruders.KEEP + 3):
        intruders.add(shot, "stranger", now=1000 + i)
    intruders.add(None, "pin", now=5000)
    found = intruders.entries()
    assert len(found) == intruders.KEEP and found[0][1:] == ("pin", None) and found[1][2].width() == 320
    intruders.clear()
    assert not intruders.entries()


def test_ring_fills_by_thirds():
    seen = []
    check = liveness.Check(ME, [], 0.0, ["left", "mouth"])
    state, now, since, action = {"stage": "find", "action": ""}, 0.0, 0.0, ""
    while now < 30 and state["stage"] not in ("done", "failed"):
        now += 1 / 20
        if state["action"] != action:
            action, since = state["action"], now
        late = now - since > .4
        if action in ("left", "mouth"):
            faces, points = head(yaw=-30 if late and action == "left" else 0, mouth=1.0 if late and action == "mouth" else 0)
        else:
            faces, points = blinking(state, now) if action != "straight" else head()
        state = check.update(faces, points, now, lambda marks: ME)
        if state.get("progress") is not None and state["progress"] not in seen:
            seen.append(state["progress"])
    assert state["stage"] == "done" and [round(v, 2) for v in seen] == [0, .33, .67, 1.0], seen


def test_natural_half_blink_after_wide_eyes_is_enough():
    def person(state, t):
        if state["stage"] != "act":
            return head(eyes=1.35 if t < .3 else 1.0)       # сначала вытаращился
        return head(eyes=.65 if t % 2.0 > 1.8 else 1.0)
    state, _ = play(person)
    assert state["stage"] == "done", state


def test_wink_counts():
    def person(state, t):
        faces, points = head()
        if state["stage"] == "act" and t % 2.0 > 1.7:
            points[159, 1], points[145, 1] = -31, -29
        return faces, points
    state, _ = play(person)
    assert state["stage"] == "done", state


def test_shaking_mesh_on_a_photo_is_not_a_blink():
    rng = np.random.default_rng(1)
    for _ in range(5):
        def person(state, t):
            faces, points = head(flat=True)
            return faces, points + rng.normal(0, .6, points.shape)
        state, _ = play(person)
        assert state["stage"] != "done", state


def test_eye_net_helps_when_the_mesh_barely_moves():
    def run(shut_eyes):
        check = liveness.Check(ME, [], 0.0)
        state, now = {"stage": "find"}, 0.0
        while now < 20 and state["stage"] not in ("done", "failed"):
            now += 1 / 20
            shut = now % 3.0 > 2.5
            faces, points = head(eyes=shut_eyes if shut else 1.0)
            state = check.update(faces, points, now, lambda marks: ME, None, None, (0.02, 0.02) if shut else (1.0, 1.0))
        return state["stage"]
    assert run(.78) == "done"           # сетка недожала, но сеть видит закрытые глаза
    assert run(1.0) == "failed"         # веки на месте: одной сети мало (подсунутая картинка)


def test_eye_net_answers_for_both_eyes():
    from PIL import Image, ImageDraw

    from lovi.lock import eyes
    points = np.zeros((468, 2))
    points[33], points[133], points[362], points[263] = (40, 50), (90, 50), (130, 50), (180, 50)
    got = eyes.Eyes().open(Image.new("RGB", (220, 100), (190, 150, 130)), points)
    assert len(got) == 2 and all(0 <= v <= 1 for v in got)
