"""Visor: позы руки, щипки и действия мыши. Настоящую мышь и камеру не трогаем."""
import math
import os
import tempfile
import time
import sys
import unittest
from unittest import mock

home = tempfile.mkdtemp()
os.environ.update(HOME=home, XDG_DATA_HOME=home, APPDATA=home, QT_QPA_PLATFORM="offscreen")
import numpy as np
from PySide6.QtGui import QImage
from PIL import Image
from PySide6.QtWidgets import QApplication, QWidget

from lovi.visor import art, custom, enroll, face, gestures, lesson, mouse, owner, tracker, uia, page, watch
from lovi.visor import engine as eng
from lovi.visor.mover import Glide

app = QApplication.instance() or QApplication([])

# кисть в метрах: запястье внизу, пальцы вверх
BASE = {0: (0, 0), 1: (-.03, -.02), 2: (-.05, -.04), 5: (-.03, -.09), 9: (-.008, -.095), 13: (.014, -.09), 17: (.033, -.078)}


def hand(up=(1, 0, 0, 0), thumb="in", pinch=None, at=(.5, .5)):
    """(points в долях кадра, world) для позы: up — какие пальцы выпрямлены, pinch — 8 или 12."""
    world = np.zeros((21, 3))
    for i, (x, y) in BASE.items():
        world[i, :2] = x, y
    for finger, (mcp, pip, dip, tip) in enumerate(((5, 6, 7, 8), (9, 10, 11, 12), (13, 14, 15, 16), (17, 18, 19, 20))):
        x, y = world[mcp, :2]
        if up[finger]:
            chain = ((x, y - .035), (x, y - .06), (x, y - .082))
        else:
            chain = ((x, y - .025), (x, y - .005), (x, y + .02))
        for i, point in zip((pip, dip, tip), chain):
            world[i, :2] = point
    world[3, :2], world[4, :2] = {"in": ((-.035, -.06), (-.02, -.07)), "out": ((-.08, -.055), (-.11, -.07))}[thumb]
    if pinch:
        meet = world[5 if pinch == 8 else 9, :2] + (-.02, -.045)
        world[pinch - 2, :2], world[pinch - 1, :2], world[pinch, :2] = meet + (.012, -.01), meet + (.006, 0), meet
        world[4, :2] = meet + (-.004, .004)
    points = world[:, :2] * 2 + np.array(at) - world[5, :2] * 2
    return points, world


class Poses(unittest.TestCase):
    def test_poses(self):
        self.assertEqual(gestures.pose(hand()[1]), "point")
        self.assertEqual(gestures.pose(hand(thumb="out")[1]), "snipe")
        self.assertEqual(gestures.pose(hand((1, 1, 0, 0))[1]), "two")
        self.assertEqual(gestures.pose(hand((1, 1, 1, 1), "out")[1]), "open")
        self.assertEqual(gestures.pose(hand((0, 0, 0, 0))[1]), "fist")

    def test_pinch(self):
        self.assertLess(gestures.pinches(hand(pinch=8)[1])[0], gestures.PINCH_ON)
        self.assertLess(gestures.pinches(hand(pinch=12)[1])[1], gestures.PINCH_ON)
        self.assertGreater(min(gestures.pinches(hand()[1])), gestures.PINCH_OFF)
        self.assertGreater(min(gestures.pinches(hand((0, 0, 0, 0))[1])), gestures.PINCH_OFF)


class Flow(unittest.TestCase):
    def setUp(self):
        self.brain = gestures.Brain({"smooth": 0.0}, (0, 0, 1000, 800))
        self.now = 100.0

    def feed(self, shape, frames=1):
        out = []
        for _ in range(frames):
            self.now += 1 / 30
            out += self.brain.update(shape, self.now, 1 / 30, (500, 400))
        return out

    def wake(self):
        self.feed(hand((1, 1, 1, 1), "out"), 35)
        self.assertTrue(self.brain.awake)

    def test_sleeps_until_palm(self):
        self.assertEqual(self.feed(hand(pinch=8), 10), [])
        self.assertFalse(self.brain.awake)
        self.wake()

    def test_move_click_drag(self):
        self.wake()
        self.feed(hand(), 3)
        moved = self.feed(hand(at=(.6, .5)), 8)
        self.assertGreater(sum(a[1] for a in moved if a[0] == "by"), 50)
        down = self.feed(hand(pinch=8, at=(.6, .5)), 4)
        self.assertEqual([a for a in down if a[0] in ("down", "up")], [("down", "left")])
        dragged = self.feed(hand(pinch=8, at=(.7, .5)), 8)
        self.assertEqual(self.brain.state, "drag")
        self.assertTrue(any(a[0] == "by" and a[1] > 0 for a in dragged))
        self.assertIn(("up", "left"), self.feed(hand(at=(.7, .5)), 2))

    def test_right_click_once(self):
        self.wake()
        out = self.feed(hand((1, 0, 1, 1), pinch=12), 20)
        self.assertEqual(out.count(("click", "right")), 1)

    def test_scroll_up(self):
        self.wake()
        self.feed(hand((1, 1, 0, 0), at=(.5, .6)), 10)
        out = self.feed(hand((1, 1, 0, 0), at=(.5, .4)), 10)
        self.assertTrue(out and all(a[0] == "scroll" and a[2] > 0 for a in out))

    def test_fist_sleeps_and_releases(self):
        self.wake()
        self.feed(hand(pinch=8), 4)
        out = self.feed(None, 15)
        self.assertIn(("up", "left"), out)
        self.feed(hand((0, 0, 0, 0)), 35)
        self.assertFalse(self.brain.awake)

    def test_shush_toggles_once(self):
        self.wake()
        def lips(frames, on):
            out = []
            for _ in range(frames):
                self.now += 1 / 30
                out += self.brain.update(hand(), self.now, 1 / 30, lips=on)
            return out
        self.assertEqual(lips(30, True), [("mute",)])
        self.assertEqual(lips(30, True), [])                   # держит дальше: не переключает
        lips(5, False)
        self.assertEqual(lips(30, True), [("mute",)])          # убрал и поднёс снова

    def test_lips_need_a_finger_across_the_mouth(self):
        points = np.zeros((21, 2))
        points[5], points[6], points[8] = (500, 480), (500, 420), (500, 350)
        mouth = (505.0, 370.0, 200.0, 250.0, 505.0, 330.0)
        self.assertTrue(face.at_lips(points, mouth))
        self.assertFalse(face.at_lips(points, (700.0, 370.0, 200.0, 250.0, 700.0, 330.0)))     # палец в стороне
        self.assertFalse(face.at_lips(points, None))
        points[8] = (640, 470)
        self.assertFalse(face.at_lips(points, mouth))                            # лежит боком

    def test_accidental_hand_does_nothing(self):
        points, world = hand((1, 1, 1, 1), "out")
        for _ in range(40):                      # ладонь у лица не будит
            self.now += 1 / 30
            self.assertEqual(self.brain.update((points, world), self.now, 1 / 30, face=True), [])
        self.assertFalse(self.brain.awake)
        self.wake()
        lying, world = hand(pinch=8)             # кисть лежит боком, как на животе
        lying = np.stack([-(lying[:, 1] - .5), lying[:, 0] - .5], 1) + .5
        for _ in range(10):
            self.now += 1 / 30
            self.assertEqual(self.brain.update((lying, world), self.now, 1 / 30), [])
        self.assertEqual(self.brain.state, "rest")
        for _ in range(10):                      # щипнул у носа
            self.now += 1 / 30
            self.assertEqual(self.brain.update(hand(pinch=8), self.now, 1 / 30, face=True), [])
        self.assertEqual(self.brain.state, "face")

    def test_passing_the_face_does_not_freeze_a_driving_hand(self):
        self.wake()
        for i in range(6):                       # ведёт курсор
            self.feed(hand(at=(.3 + i * .04, .5)))
        moved = []
        for i in range(10):                      # и кисть пролетает перед лицом
            self.now += 1 / 30
            moved += self.brain.update(hand(at=(.54 + i * .02, .5)), self.now, 1 / 30, face=True)
        self.assertGreater(sum(a[1] for a in moved if a[0] == "by"), 50)
        for _ in range(40):                      # остановился у лица: это уже «чешет нос»
            self.now += 1 / 30
            self.brain.update(hand(at=(.72, .5)), self.now, 1 / 30, face=True)
        self.assertEqual(self.brain.state, "face")

    def test_hand_at_the_face(self):
        mouth = (500.0, 400.0, 200.0, 260.0, 500.0, 350.0)
        small = np.zeros((21, 2)) + (480, 330)                  # рука размером с лицо, лежит на нём
        small[0], small[9] = (480, 440), (480, 340)
        self.assertTrue(face.touching(small, mouth))
        near = small.copy()
        near[9] = (480, 200)                                    # крупнее: выставлена к камере
        self.assertFalse(face.touching(near, mouth))
        self.assertFalse(face.touching(small + (400, 0), mouth))

    def test_nose_picking_is_not_shush(self):
        mouth = (500.0, 370.0, 200.0, 250.0, 500.0, 330.0)
        points = np.zeros((21, 2))
        points[5], points[8] = (500, 480), (502, 330)
        self.assertTrue(face.at_lips(points, mouth))
        points[5], points[8] = (580, 450), (522, 325)            # в ноздрю: сбоку и под углом
        self.assertFalse(face.at_lips(points, mouth))

    def test_two_pinches_zoom(self):
        self.wake()
        def both(at):
            points, world = hand(pinch=8, at=(at, .5))
            return points, world
        out = []
        for i in range(30):
            self.now += 1 / 30
            out += self.brain.update(both(.4 - i * .004), self.now, 1 / 30, other=both(.6 + i * .004))
        self.assertGreater(sum(a[1] for a in out if a[0] == "zoom"), 1)
        self.assertFalse([a for a in out if a[0] in ("down", "click", "by")])

    def remote(self, frames, shape, at=(.5, .5), step=0.0):
        out = []
        for i in range(frames):
            self.now += 1 / 30
            out += self.brain.update(hand(*shape, at=(at[0] + i * step, at[1])), self.now, 1 / 30)
        return out

    def test_remote_mode(self):
        self.brain.settings["mode"] = "media"
        self.wake()
        self.remote(8, ((1, 0, 0, 0),))                                   # убрал ладонь после пробуждения
        self.assertEqual(self.remote(30, ((1, 1, 1, 1), "out")), [("media", "play")])
        self.remote(20, ((1, 0, 0, 0),), at=(.3, .5))
        self.brain.remote.__init__()                                       # рука переставлена мгновенно: забыть путь
        self.remote(20, ((1, 0, 0, 0),), at=(.3, .5))
        out = self.remote(9, ((1, 1, 0, 0),), at=(.3, .5), step=.04)
        self.assertEqual(out, [("key", "right")])                          # один взмах: одна перемотка
        self.assertEqual(self.remote(9, ((1, 1, 0, 0),), at=(.62, .5), step=-.04), [])   # возврат не считается

    def test_volume_knob(self):
        remote = gestures.Remote()
        self.assertEqual(remote.volume(0), 0)
        self.assertEqual(remote.volume(17), 2)
        self.assertEqual(remote.volume(-7), -2)
        self.assertEqual(gestures.thumb(hand((0, 0, 0, 0))[1]), "")

    def test_hush_keeps_the_mouse_still(self):
        self.wake()
        self.brain.hush = True
        self.assertEqual(self.feed(hand(pinch=8), 5), [])


class Uia(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "win32", "только Windows")
    def test_windows_names_what_is_under(self):
        automation = uia.Automation()
        try:
            found = automation.under(40, 40)
        finally:
            automation.close()
        print("UI Automation под курсором:", found)     # видно в журнале сборки
        if found is not None:
            kind, (left, top, right, bottom) = found
            self.assertTrue(50000 <= kind <= 50040)
            self.assertTrue(left <= 40 <= right and top <= 40 <= bottom)


class Learning(unittest.TestCase):
    def test_every_step_can_be_passed(self):
        p = lesson.Practice((900, 460))
        def hold(state="move", awake=True, at=None, seconds=1.0):
            for _ in range(int(seconds * 60)):
                p.tick(1 / 60, at or p.at, state, awake)
        self.assertEqual({s[0] for s in lesson.STEPS}, {g[0] for g in art.GESTURES})   # урок на каждый жест
        p.begin(0); hold("sleep", False); self.assertFalse(p.done); hold(); self.assertTrue(p.done)
        p.begin(1)
        for _ in range(3):
            hold(at=p.spot()[:2], seconds=.4)
        self.assertTrue(p.done)
        p.begin(2)
        for _ in range(3):
            p.at = p.spot()[:2]; p.act(("down", "left")); p.act(("up", "left"))
        self.assertTrue(p.done)
        p.begin(3); p.at = (450, 230); p.act(("click", "right")); self.assertTrue(p.done)
        p.begin(4); p.at = tuple(p.file); p.act(("down", "left"))
        hold("drag", at=(300, 100), seconds=.1); p.act(("up", "left")); self.assertFalse(p.done)
        p.at = tuple(p.file); p.act(("down", "left"))
        hold("drag", at=(p.folder().center().x(), p.folder().center().y()), seconds=.1); p.act(("up", "left"))
        self.assertTrue(p.done)
        p.begin(5); hold("scroll"); self.assertFalse(p.done)
        p.act(("scroll", 0.0, -(p.star() - 230))); hold("scroll"); self.assertTrue(p.done)
        p.begin(6); p.act(("zoom", 2)); self.assertFalse(p.done); p.act(("zoom", 3)); self.assertTrue(p.done)
        p.begin(7); hold("move", at=p.spot()[:2]); self.assertFalse(p.done)    # без снайпера не считается
        for _ in range(2):
            hold("snipe", at=p.spot()[:2], seconds=.8)
        self.assertTrue(p.done)
        p.begin(8); p.act(("mute",)); self.assertTrue(p.done)
        p.begin(9); p.act(("custom", "dictate")); self.assertTrue(p.done)
        p.begin(10); hold("rest", True); self.assertFalse(p.done); hold("sleep", False); self.assertTrue(p.done)


class Nets(unittest.TestCase):
    def test_empty_frame_and_art(self):
        self.assertIsNone(tracker.Tracker().find(Image.new("RGB", (640, 480))))
        self.assertEqual(len(tracker.anchors()), 2016)
        for key, *_ in art.GESTURES:
            self.assertTrue(art.bones(key)[0])


class Smooth(unittest.TestCase):
    """Курсор идёт ровно, хотя цель приходит ступеньками с частотой камеры."""

    def run_line(self, camera):
        system = mouse.Record((0, 0, 4000, 1000))
        system.at = [0, 500]
        glide = Glide(system)
        now, frame, path = 100.0, 0.0, []
        for i in range(240):                                # две секунды по 120 шагов
            now += 1 / 120
            if now >= frame:
                frame = now + 1 / camera - 1e-6
                glide.push(("to", min(i / 120, 1.0) * 900, 500))
                glide.frame(now)
            glide.tick(now, 1 / 120)
            path.append(glide.x)
        return np.array(path)

    def test_no_steps(self):
        for camera, ripple in ((60, .1), (30, .12), (15, .2)):
            path = self.run_line(camera)
            speed = np.diff(path)[36:100] * 120             # середина ровного движения
            self.assertLess(speed.std() / 900, ripple, camera)
            self.assertLess(path.max(), 910, camera)        # без перелёта
            self.assertAlmostEqual(path[-1], 900, delta=1)

    def test_click_where_seen(self):
        system = mouse.Record()
        system.at = [100, 100]
        glide = Glide(system)
        glide.push(("to", 500, 100))
        glide.frame(1.0)
        glide.tick(1.01, 1 / 120)
        seen = tuple(system.at)
        glide.push(("down", "left"))
        glide.tick(1.02, 1 / 120)
        self.assertLess(abs(system.at[0] - seen[0]), 2)
        self.assertIn(("button", "left", True), system.hands.done)

    def test_yields_to_real_mouse(self):
        system = mouse.Record()
        glide = Glide(system)
        glide.tick(1.0, 1 / 120)
        for i in range(8):                                  # человек ведёт мышь по чуть-чуть
            system.at[0] += 2
            glide.tick(1.0 + i / 120, 1 / 120)
        self.assertTrue(glide.taken)

    def test_scroll_spread(self):
        system = mouse.Record()
        glide = Glide(system)
        glide.push(("scroll", 0.0, 120.0))
        for i in range(60):
            glide.tick(1.0 + i / 120, 1 / 120)
        sent = [a[2] for a in system.hands.done if a[0] == "scroll"]
        self.assertGreater(len(sent), 8)
        self.assertAlmostEqual(sum(sent), 120, delta=2)



class Chin(unittest.TestCase):
    """Чёлка: не дёргается на промахи камеры, точки не накладываются на рисунок жеста."""

    def test_calm_and_clean(self):
        from lovi.visor import notch

        class Engine:
            def settings(self):
                return {"mode": "pad"}
        one = notch.Notch(Engine(), lambda: None)
        one.show_state("move", 10.0)
        one.text_in = 1.0
        one.show_state("lost", 10.1)
        self.assertEqual(one.state, "move")
        one.show_state("move", 10.15)
        one.show_state("lost", 10.2)
        one.show_state("lost", 10.6)
        self.assertEqual(one.state, "lost")
        self.assertEqual(one.dots(.3), 0.0)
        self.assertEqual(one.dots(None), 1.0)
        for state in ("move", "click", "drag", "scroll", "sleep", "wake"):
            one.show_state(state, 11.0)
            one.text_in = 1.0
            for _ in range(5):
                one.step()
                one.grab()

if __name__ == "__main__":
    unittest.main()


# --- функции с лицом ------------------------------------------------------------------------
def person(yaw=0.0, pitch=.5, wide=160, at=320):
    """Лицо с пятью точками: поворот yaw и наклон pitch в долях, как их считает watch.turn."""
    across, down = wide * .4, wide * .4
    eyes = np.array([(at - across / 2, 200.0), (at + across / 2, 200.0)])
    nose = (at + yaw * across, 200 + pitch * down)
    lips = [(at - across / 3, 200 + down), (at + across / 3, 200 + down)]
    return {"box": (at - wide / 2, 130.0, float(wide), wide * 1.2), "marks": np.array([*eyes, nose, *lips]), "score": .9}


def run(look, faces, seconds, start, step=.2, **kwargs):
    events, now = [], start
    while now < start + seconds - 1e-9:
        events += look.update(faces, now, **kwargs)
        now += step
    return events, now


def test_lock_counts_down_and_spares_the_one_who_types():
    look = watch.Watch()
    on = {"lock": True}
    _, now = run(look, [person()], 2, 0.0, settings=on)
    events, now = run(look, [], 19, now, settings=on)
    assert not events and look.countdown is None
    events, now = run(look, [], 6, now, settings=on)
    assert not events and 1 <= look.countdown <= 10
    events, now = run(look, [], 8, now, settings=on)
    assert events == [("lock",)]                    # один раз
    look = watch.Watch()
    _, now = run(look, [person()], 2, 0.0, settings=on)
    events, _ = run(look, [], 60, now, settings=on, idle=3.0)      # печатает: он здесь
    assert not events
    events, _ = run(watch.Watch(), [], 60, 0.0, settings=on)       # камера тебя ещё не видела
    assert not events


def test_onlooker_veils_the_screen_and_a_nod_opens_it():
    look = watch.Watch()
    on = {"blur": True}
    two = [person(), person(wide=80, at=520)]
    events, now = run(look, two, .8, 0.0, settings=on)
    assert not events                                # мелькнул на миг
    events, now = run(look, two, 1.0, now, settings=on)
    assert events == [("veil", True)] and look.veil
    for pitch in (.5, .5, .62, .5, .38, .5, .62, .5):
        events = look.update([person(pitch=pitch), two[1]], now, settings=on)
        now += .1
        if events:
            break
    assert ("yes",) in events and not look.veil
    events, now = run(look, two, 5, now, settings=on)
    assert not events                                # минуту молчит
    look = watch.Watch()
    _, now = run(look, two, 2, 0.0, settings=on)
    events, _ = run(look, [person()], 3, now, settings=on)          # ушёл: открывается само
    assert events == [("veil", False)]
    away = [person(), person(yaw=.8, wide=80, at=520)]              # стоит боком и в экран не смотрит
    events, _ = run(watch.Watch(), away, 4, 0.0, settings=on)
    assert not events


def test_turning_away_pauses_only_what_was_playing():
    look, on = watch.Watch(), {"pause": True}
    _, now = run(look, [person()], 2, 0.0, settings=on, playing=lambda: True)
    events, now = run(look, [person(yaw=.7)], 2, now, settings=on, playing=lambda: True)
    assert events == [("pause",)]
    events, now = run(look, [person()], 2, now, settings=on, playing=lambda: False)
    assert events == [("resume",)]
    events, _ = run(look, [person(yaw=.7)], 3, now, settings=on, playing=lambda: False)
    assert not events                                # ничего не играло: клавишу не жмём
    look = watch.Watch()
    _, now = run(look, [person()], 2, 0.0, settings=on, playing=lambda: True)
    events, _ = run(look, [person(yaw=.7)], 2, now, settings={**on, "screens": True}, screens={1}, playing=lambda: True)
    assert ("pause",) not in events                  # смотрит в другой монитор


def test_head_turn_moves_the_cursor_to_the_other_screen():
    look, on = watch.Watch(), {"screens": True}
    _, now = run(look, [person()], 2, 0.0, settings=on, screens={1})
    events, now = run(look, [person(yaw=.5)], 1, now, settings=on, screens={1})
    assert events == [("screen", 1)]
    events, now = run(look, [person()], 1, now, settings=on, screens={1})
    assert events == [("screen", 0)]
    events, _ = run(look, [person(yaw=-.5)], 1, now, settings=on, screens={1})
    assert not events                                # слева монитора нет
    look = watch.Watch()
    _, now = run(look, [person()], 2, 0.0, settings=on, screens={1})
    events, _ = run(look, [person(yaw=.5)], 1, now, settings=on, screens={1}, idle=.2)
    assert not events                                # сам водит мышью


def test_owner_numbers_and_settings():
    crop = owner.fit(owner.PLACES * 2 + 10)
    assert np.allclose(crop, (.5, 0, -5, -5), atol=1e-6)
    one = np.random.default_rng(1).normal(size=128)
    assert owner.like(one, one) > .999 and owner.like(one, -one) < -.999
    mean = owner.average([one, one * 3])
    assert len(mean) == 128 and owner.like(mean, one) > .999

    class Host:
        settings = {"visor": {"owner": [1.0] * 5, "lock": "yes", "blur": True}}
    got = eng.settings_of(Host())
    assert got["owner"] == [] and got["lock"] is False and got["blur"] is True and got["onlyme"] is True


def test_owner_model_opens_and_neighbour_cells_give_one_face():
    picture = Image.new("RGB", (640, 480), (120, 100, 90))
    vector = owner.Numbers().of(picture, person()["marks"])
    assert vector.shape == (128,)
    assert face.overlap((0, 0, 10, 10), (0, 0, 10, 10)) == 1.0 and face.overlap((0, 0, 10, 10), (20, 0, 10, 10)) == 0.0
    assert face.Faces().every(picture) == [] and face.mouth([]) is None
    x, y, wide, high, cx, cy = face.mouth([person()])
    assert cx == 320 and wide == 160


def test_strangers_hands_do_not_drive(monkeypatch):
    engine = eng.Engine(None, mouse.Record())
    engine.brain = gestures.Brain({**eng.settings_of(None), "owner": [1.0] * 128}, (0, 0, 1920, 1080))
    worker = eng.Worker(engine)
    likeness = iter([.05, .05, .05, .9])

    class Numbers:
        def of(self, picture, marks):
            return None
    worker.numbers = Numbers()
    monkeypatch.setattr(eng.owner, "like", lambda *_: next(likeness))
    now = 10.0
    seen = []
    for _ in range(3):
        seen.append(worker.know(None, [person()], now))
        now += 1.1
    assert seen == [None, None, False]               # один сбой чужим не делает
    assert worker.told_face("rest", now)[0] == "stranger"
    assert worker.know(None, [person()], now) is True
    assert worker.told_face("rest", now)[0] == "me"


# --- свои жесты ------------------------------------------------------------------------------
def horns(turn=0.0, noise=0.0, mirror=False):
    """«Коза»: подняты указательный и мизинец. turn — поворот вокруг вертикали, радианы."""
    w = np.zeros((21, 3))
    bases = {5: -.03, 9: -.008, 13: .014, 17: .035}
    for base, x in bases.items():
        for k in range(4):
            if base in (5, 17):
                w[base + k] = (x * (1 + k * .08), -.09 - .028 * k, 0)
            else:
                w[base + k] = (x, [-.09, -.11, -.085, -.065][k], [0, -.02, -.035, -.02][k])
    for k, spot in enumerate([(-.025, -.025, 0), (-.04, -.05, -.01), (-.03, -.07, -.025), (-.012, -.08, -.03)]):
        w[1 + k] = spot
    if mirror:
        w[:, 0] *= -1
        w[:, 2] *= -1
    c, s = math.cos(turn), math.sin(turn)
    w = w @ np.array([[c, 0, -s], [0, 1, 0], [s, 0, c]])
    return w + np.random.default_rng(3).normal(0, noise, w.shape)


def learned(world, action="play", ident="a"):
    record = custom.Record()
    flat = world[:, :2] * 2 + .5
    done, now = None, 10.0
    while done is None and now < 14:
        done = record.add(world, flat, now)
        now += .1
    return {**done, "id": ident, "action": action}


def test_a_custom_pose_is_learned_and_known_again():
    one = learned(horns())
    assert custom.good(one) and not custom.taken(horns())
    for other in (horns(noise=.002), horns(turn=.25), horns(mirror=True)):
        assert custom.closest(other, [one]) is one
    open_hand = horns()
    open_hand[9:17] = horns()[5:9].repeat(2, 0).reshape(8, 3) + (.02, 0, 0)
    assert custom.closest(open_hand, [one]) is None
    record = custom.Record([one])
    assert record.add(horns(), horns()[:, :2], 1.0) is None and "Похоже на твой жест" in record.problem


def test_custom_pose_fires_once_after_half_a_second_and_not_in_sleep():
    one = learned(horns(), "enter")
    brain = gestures.Brain({"custom": [one]}, (0, 0, 1920, 1080))
    points = horns()[:, :2] * 2 + (.5, .75)
    hand = (points, horns())
    now, got = 5.0, []
    for _ in range(12):
        got += brain.update(hand, now, .1)
        now += .1
    assert got == []                                  # спит: своих жестов нет
    brain.awake = True
    for _ in range(20):
        got += brain.update(hand, now, .1)
        now += .1
    assert got == [("custom", "enter")] and brain.state == "custom"
    brain.update(None, now, .1)
    brain.update(None, now + 1, .1)
    for i in range(12):
        got += brain.update(hand, now + 2 + i * .1, .1)
    assert len(got) == 2


def test_custom_actions_become_keys(monkeypatch):
    engine = eng.Engine(None, mouse.Record())
    engine.brain = gestures.Brain(eng.settings_of(None), (0, 0, 1920, 1080))
    ran, sent = [], []
    engine.scenario.disconnect(engine._scenario)
    engine.scenario.connect(ran.append)

    class Mover:
        def apply(self, actions, now):
            sent.extend(actions)
    engine.mover = Mover()
    worker = eng.Worker(engine)
    left = worker.own([("custom", "enter"), ("custom", "next"), ("custom", "desktop"), ("custom", "hot:abc"),
                       ("click", "right")], 1.0)
    assert left == [("click", "right")]
    assert sent == [("key", "enter"), ("media", "next"), ("action", "desktop")] and ran == ["abc"]
    assert worker.told_face("rest", 1.5) == ("did", "Сценарий HotKey")


def test_broken_custom_records_are_dropped_from_settings():
    good = learned(horns())

    class Host:
        settings = {"visor": {"custom": [good, {"id": "b"}, 7, {**good, "shape": [1, 2]}]}}
    assert eng.settings_of(Host())["custom"] == [good]


def test_tutorial_comes_by_itself_only_once():
    class Host:
        settings = {}
    assert eng.settings_of(Host())["offered"] is False                        # новый человек: урок покажем
    Host.settings = {"visor": {"speed": .5}}
    assert eng.settings_of(Host())["offered"] is True                         # уже пользуется: не навязываем
    Host.settings = {"visor": {"offered": False, "speed": .5}}
    assert eng.settings_of(Host())["offered"] is False


def test_remember_me_takes_only_the_camera_and_gives_it_back(monkeypatch):
    class Host:
        settings = {}
        def set_option(self, key, value):
            self.settings[key] = value
    one = eng.Engine(Host(), mouse_=mouse.Record())
    asked = []
    monkeypatch.setattr(eng.Worker, "start", lambda self: asked.append(self))
    monkeypatch.setattr(eng.Engine, "start", lambda self: self.run())
    one.remember()
    assert one.on and one.borrowed and one.brain.hush and one.enrolling() == 0
    one._keep({"enrolled": [0.1] * 128, "click": False})
    assert one.host.settings["visor"]["owner"]
    one._give_back()
    assert not one.on and not one.borrowed and one.enrolling() is None
    monkeypatch.setattr(eng.Engine, "start", lambda self: self.broke.emit("Камера не найдена"))
    one.remember()
    assert not one.on and not one.borrowed and one.enrolling() is None


def test_hints_wrap_instead_of_being_cut():
    from PySide6.QtGui import QFontMetricsF
    from lovi.studio import face as font
    metrics = QFontMetricsF(font(12, 600))
    words = "Кулак на секунду: уснуть · Esc или два кулака: выключить"
    assert page.wrapped(words, metrics, 2000) == [words]
    for room in (260, 180):
        lines = page.wrapped(words, metrics, room)
        assert len(lines) > 1 and all(metrics.horizontalAdvance(line) <= room for line in lines)
        assert " ".join(lines).split() == words.replace("·", " ").split()      # ни слова не потерялось


def test_stuck_key_stops_counting_and_new_one_still_does(monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(mouse.time, "monotonic", lambda: clock[0])
    down = [0x5B]

    class Keys(mouse.Record):
        def keys(self):
            return down
    system = Keys()
    assert system.typing() is True
    clock[0] += mouse.STUCK + 1
    assert system.typing() is False                  # «нажата» всё это время: залипла
    down.append(0x41)
    assert system.typing() is True                   # настоящая клавиша считается
    assert not set(mouse.WIN_KEYS) & set(range(0xC3, 0xDB))      # геймпад не клавиатура


def test_remote_never_yields_to_mouse_or_keys():
    class Keys(mouse.Record):
        def typing(self):
            return True

    class Tracker:
        def find(self, picture):
            return None

        def second(self, picture, found, search):
            return None

    class Mover:
        def __init__(self):
            self.halted = 0

        def take(self):
            return True

        def halt(self, actions=()):
            self.halted += 1

        def apply(self, actions, now):
            pass

        def target(self):
            return 0, 0
    for mode, state in (("media", "lost"), ("pad", "pause")):
        engine = eng.Engine(None, Keys())
        engine.brain = gestures.Brain({**eng.settings_of(None), "mode": mode, "eyes": False}, (0, 0, 1920, 1080))
        engine.brain.awake, engine.brain.seen = True, time.monotonic()
        engine.mover = Mover()
        shots = []
        engine.seen.connect(shots.append)
        image = QImage(320, 180, QImage.Format_RGB888)
        image.fill(0)
        eng.Worker(engine).step(Tracker(), image)
        assert shots[-1]["state"] == state, mode
        assert shots[-1]["skin"] is None
    assert shots[-1]["note"] == "Ты двинул мышь"


def test_face_mesh_opens_and_draws_nothing_without_a_face():
    from lovi.visor import facemesh
    net = facemesh.Mesh()
    picture = Image.new("RGB", (640, 480), (120, 100, 90))
    assert net.follow(picture, []) is None
    assert net.follow(picture, [person()]) is None          # сеть сама говорит, что лица тут нет
    assert len(facemesh.EDGES) == 1322 and max(max(pair) for pair in facemesh.EDGES) == 467


def two_hands(brain, main, other, start=10.0, frames=30):
    """Гоняет пару рук так же, как поток камеры: кто командует, решает Duo. Возвращает (действия, смены)."""
    duo, out, swaps = gestures.Duo(), [], 0
    hands = [main, other]
    for i in range(frames):
        now = start + i / 15
        first, second = (h(i) if callable(h) else h for h in hands)
        if duo.choose(first, second, brain, now):
            hands.reverse()
            swaps += 1
            out += brain.switch(duo.trail[0])
            first, second = second, first
        out += brain.update(first, now, 1 / 15, other=second)
    return out, swaps


def remote_brain():
    brain = gestures.Brain({"mode": "media"}, (0, 0, 1920, 1080))
    brain.awake = True
    return brain


PHONE = hand((0, 0, 0, 0), "out", at=(.2, .7))          # держит что-то: не жест


def test_busy_second_hand_does_not_block_a_gesture():
    for gesture, want in ((hand((1, 1, 1, 1), "out", at=(.7, .5)), ("media", "play")),
                          (hand((0, 0, 0, 0), "out", at=(.7, .5)), None)):
        if want is None:                                  # большой палец вверх
            points, world = hand((0, 0, 0, 0), at=(.7, .5))
            world[2, :2], world[3, :2], world[4, :2] = (-.05, -.05), (-.055, -.11), (-.06, -.16)
            assert gestures.thumb(world) == "up"
            gesture, want = (points, world), ("like",)
        for idle in (PHONE, hand(at=(.2, .5)), hand(pinch=8, at=(.2, .6))):
            out, _ = two_hands(remote_brain(), idle, gesture)
            assert want in out, (want, out)


def test_swipe_of_the_other_hand_counts_from_its_start():
    wave = lambda i: hand((1, 1, 0, 0), at=(.55 + min(max(i - 6, 0), 5) * .08, .5))
    out, swaps = two_hands(remote_brain(), PHONE, wave)
    assert out == [("key", "right")] and swaps == 1


def test_idle_hand_does_not_take_over_a_running_gesture():
    palm = hand((1, 1, 1, 1), "out", at=(.3, .5))
    for idle in (PHONE, hand(pinch=8, at=(.7, .6)), hand(at=(.7, .5))):
        out, swaps = two_hands(remote_brain(), palm, idle)
        assert out == [("media", "play")] and swaps == 0


def test_phone_pinch_does_not_turn_a_click_into_zoom():
    brain = gestures.Brain(None, (0, 0, 1920, 1080))
    brain.awake = True
    held = hand(pinch=8, at=(.2, .7))
    out, now = [], 10.0
    for i in range(45):                                   # телефон в левой давно, правая щипает позже
        now += 1 / 30
        out += brain.update(hand(pinch=8 if i > 38 else None, at=(.6, .5)), now, 1 / 30, other=held)
    assert ("down", "left") in out and not [a for a in out if a[0] == "zoom"]
    assert brain.zoom is None


def head(yaw=0.0, pitch=0.0, wide=160):
    """Лицо, повёрнутое носом на yaw (вбок) и pitch (вниз) в долях расстояния между глазами."""
    marks = np.array([(290, 220), (350, 220), (320 + 60 * yaw, 220 + 70 * (.55 + pitch)), (300, 290), (340, 290)], float)
    return {"box": (240, 170, wide, wide * 1.2), "marks": marks, "score": .9}


def record(numbers, path, start=10.0):
    """Прогоняет повороты головы, возвращает (последнее состояние, запись)."""
    made, now, state = enroll.Enrollment(start), start, None
    for face_ in path:
        now += .1
        state = made.update([face_] if face_ else [], now, numbers)
        if state["stage"] in ("done", "failed"):
            break
    return state, made


def test_head_circle_records_views_from_every_side():
    base = np.zeros(128)
    base[0] = 1

    def numbers(marks):                                   # с поворотом числа чуть другие
        nose = marks[2] - (320, 220 + 70 * .55)
        vector = base.copy()
        vector[1], vector[2] = nose[0] / 40, nose[1] / 40
        return vector
    circle = [head(.3 * math.cos(a), .2 * math.sin(a)) for a in np.linspace(0, 4 * math.pi, 120)]
    state, made = record(numbers, [head()] * 20 + circle)
    assert state["stage"] == "done" and all(state["lit"]) and state["share"] == 100
    assert len(state["views"]) == 4 and len(state["owner"]) == 128
    left = head(-.3)
    seen = numbers(left["marks"])
    assert max(owner.like(seen, v) for v in state["views"]) > owner.like(seen, state["owner"]) + .05    # образцы помогают


def test_head_circle_needs_real_turns_and_the_same_person():
    other = lambda marks: np.eye(128)[5 if max(abs(marks[2][0] - 320), abs(marks[2][1] - 258.5)) > 3 else 0]
    circle = [head(.3 * math.cos(a), .2 * math.sin(a)) for a in np.linspace(0, 4 * math.pi, 120)]
    state, made = record(other, [head()] * 20 + circle)
    assert state["stage"] != "done" and not any(made.sides.values())        # чужое лицо в образцы не идёт
    state, _ = record(lambda m: np.eye(128)[0], [head()] * 400)
    assert state["stage"] == "failed"                                       # голову не крутят: не засчитано
    state, made = record(lambda m: np.eye(128)[0], [head(wide=40)] * 30 + [None] * 5)
    assert made.count() == 0 and state["hint"] == "lost"


def test_views_are_stored_and_forgotten():
    good = [0.1] * 128

    class Host:
        settings = {"visor": {"owner": good, "views": [good, [1, 2], "x", good]}}

        def set_option(self, key, value):
            self.settings[key] = value
    assert eng.settings_of(Host())["views"] == [good, good]
    one = eng.Engine(Host(), mouse_=mouse.Record())
    one.forget()
    assert Host.settings["visor"]["views"] == [] and Host.settings["visor"]["owner"] == []


def test_face_window_asks_for_the_camera_and_closes_clean(monkeypatch):
    from lovi.visor import faceid

    class Host:
        settings = {}

        def set_option(self, key, value):
            self.settings[key] = value
    one = eng.Engine(Host(), mouse_=mouse.Record())
    monkeypatch.setattr(eng.Worker, "start", lambda self: None)
    monkeypatch.setattr(eng.Engine, "start", lambda self: self.run())
    closed = []
    window = faceid.FaceID(None, one, lambda: closed.append(1))
    assert one.on and one.borrowed and one.brain.hush
    window.resize(900, 600)
    lit = [True] * 20 + [False] * 28
    window.seen({"enroll": {"stage": "turn", "hint": "", "look": (0.0, 1.0), "box": (240, 170, 160, 190),
                            "lit": lit, "share": 55, "front": 1.0},
                 "image": QImage(640, 480, QImage.Format_RGB888), "skin": None})
    for _ in range(5):
        window.tick()
    assert window.share == 55 and window.missing() is not None
    assert not QWidget.grab(window).isNull()
    window.quit()
    assert closed == [1] and not one.on and not one.borrowed and one.enrolling() is None


def clicks_of(brain, frames, start=10.0, step=1 / 15):
    out, now = [], start
    for one in frames:
        now += step
        out += brain.update(one, now, step)
    return [a for a in out if a[0] in ("down", "click", "key")]


def awake_brain(mode="pad"):
    brain = gestures.Brain({"mode": mode}, (0, 0, 1920, 1080))
    brain.awake = True
    return brain


def test_thumb_resting_on_a_folded_finger_is_not_a_right_click():
    resting = hand(pinch=12)                               # указывает, большой лежит на поджатом среднем
    assert gestures.pinches(resting[1])[1] < gestures.PINCH_ON
    assert clicks_of(awake_brain(), [hand()] * 8 + [resting] * 30) == []
    meant = hand((1, 0, 1, 1), pinch=12)
    assert clicks_of(awake_brain(), [hand((1, 1, 1, 1), "out")] * 8 + [meant] * 10) == [("click", "right")]


def test_no_clicks_while_the_hand_flies_or_right_after_scrolling():
    flying = [hand(pinch=8, at=(.2 + .09 * i, .5)) for i in range(7)]
    assert clicks_of(awake_brain(), [hand(at=(.2, .5))] * 4 + flying) == []
    two, pinch = hand((1, 1, 0, 0)), hand(pinch=8)
    assert clicks_of(awake_brain(), [two] * 10 + [pinch] * 4) == []
    assert clicks_of(awake_brain(), [two] * 10 + [hand()] * 6 + [pinch] * 4) == [("down", "left")]


def test_lowering_the_hand_is_not_a_swipe():
    lowered = [hand((0, 0, 0, 0), "out", at=(.5, .45 + .09 * i)) for i in range(6)]
    assert clicks_of(awake_brain("media"), [lowered[0]] * 8 + lowered) == []
    palm = [hand((1, 1, 1, 1), "out", at=(.5, .6 + .09 * i)) for i in range(5)]    # уводит ладонь вниз из кадра
    assert clicks_of(awake_brain("media"), [palm[0]] * 4 + palm) == []


def test_notch_head_follows_nods_and_tilts():
    from lovi.visor import facemesh
    solid = np.zeros((468, 3))
    solid[234], solid[454], solid[10], solid[152] = (-50, 0, 0), (50, 0, 0), (0, -60, 0), (0, 60, 0)
    assert max(map(abs, facemesh.pose(solid))) < 1e-6

    def turned(axis, angle):
        c, s = math.cos(angle), math.sin(angle)
        x, y, z = solid.T
        if axis == "nod":                   # вниз: лоб к камере (z меньше), подбородок от камеры
            return np.stack((x, y * c - z * s, y * s + z * c), 1)
        if axis == "turn":
            return np.stack((x * c - z * s, y, x * s + z * c), 1)
        return np.stack((x * c - y * s, x * s + y * c, z), 1)
    yaw, pitch, roll = facemesh.pose(turned("turn", .4))
    assert abs(yaw - .4) < .01 and abs(pitch) < .01
    yaw, pitch, roll = facemesh.pose(turned("nod", .3))
    assert abs(pitch - .3) < .01 and abs(yaw) < .01
    assert abs(facemesh.pose(turned("tilt", .25))[2] - .25) < .01


def quiet_notch():
    from lovi.visor import notch

    class Engine:
        def settings(self):
            return {"mode": "pad"}
    return notch.Notch(Engine(), lambda: None)


def frame(state, points=None, other=None, head=(0.0, 0.0, 0.0)):
    return {"state": state, "points": points, "other": other, "face": head, "right": .9, "pose": "none", "progress": 0.0,
            "awake": True, "since": 0.0, "long": 1.0, "note": ""}


def test_notch_stays_calm_while_a_hand_fiddles_with_the_face():
    one, now = quiet_notch(), 10.0
    one.show_state("move", now)
    one.text_in = 1.0
    seen = []
    for i in range(20):                       # чешет глаз: камера то видит руку (и вторую), то нет
        now += .07
        points = hand()[0] if i % 3 else None
        other = hand(at=(.2, .5))[0] if i % 5 == 1 else None
        one.take(frame("face" if i % 4 else "rest", points, other, head=(.9, .9, .5) if i else (0.0, 0.0, 0.0)), now)
        seen.append((one.goal is not None, one.goal2 is not None, one.state))
    assert not any(second for _, second, _ in seen)                 # вторая рука так и не выскочила
    shown = [has for has, _, _ in seen]
    assert sum(a != b for a, b in zip(shown, shown[1:])) <= 2       # рука не мигает
    assert len({state for _, _, state in seen}) <= 2


def test_notch_shows_a_real_hand_and_keeps_it_through_a_blink():
    one, now = quiet_notch(), 10.0
    for i in range(8):
        now += .07
        one.take(frame("move", hand()[0]), now)
    assert one.goal is not None and one.side == 1.0
    now += .5
    one.take(frame("lost"), now)
    assert one.goal is not None                                     # пропала на миг: стоит на месте
    now += .6
    one.take(frame("lost"), now)
    assert one.goal is None


def test_hand_at_the_face_stays_ignored_for_a_moment():
    brain = awake_brain()
    brain.update(hand(), 10.0, .07, face=True)
    assert brain.state == "face"
    for i in range(5):                                              # на кадр-другой «отошла»: всё ещё у лица
        assert brain.update(hand(pinch=8), 10.07 + i * .07, .07) == []
    assert brain.state == "face"


def frame_pair():
    """Две «буквы Г» по диагонали, как рамка фотографа."""
    one, two = hand(thumb="out", at=(.62, .35)), hand(thumb="out", at=(.34, .66))
    return (one[0], one[1]), (two[0], two[1])


def learned_two(action="shot"):
    one, other = frame_pair()
    record = custom.Record()
    done, now = None, 10.0
    while done is None and now < 14:
        done = record.add(one[1], one[0], now, other)
        now += .1
    assert record.hands == 2
    return {**done, "id": "frame", "action": action}


def test_a_two_hand_gesture_is_learned_even_from_builtin_poses():
    one, other = frame_pair()
    assert custom.taken(one[1])                                  # каждая рука по отдельности занята самим Visor
    kept = learned_two()
    assert custom.good(kept) and custom.two(kept)
    assert custom.closest(one[1], [kept]) is None                # одной рукой не срабатывает
    assert custom.closest_two((one, other), [kept]) is kept
    assert custom.closest_two((other, one), [kept]) is kept      # порядок рук не важен
    near = hand(thumb="out", at=(.62, .8))
    assert custom.closest_two(((near[0], near[1]), other), [kept]) is None       # расставлены иначе
    fist_ = hand((0, 0, 0, 0))
    assert custom.closest_two(((fist_[0], fist_[1]), other), [kept]) is None
    assert custom.taken(fist_[1], fist_[1]) and custom.taken(hand(pinch=8)[1], hand(pinch=8)[1])


def test_recording_two_hands_survives_a_blink_of_the_second():
    one, other = frame_pair()
    record = custom.Record()
    now, done = 10.0, None
    for i in range(40):
        done = record.add(one[1], one[0], now, None if i == 8 else other)
        now += .1
        if done:
            break
    assert done and "other" in done and i < 22


def test_two_hand_gesture_fires_once_and_the_cursor_stays():
    kept = learned_two("shot")
    brain = gestures.Brain({"custom": [kept]}, (0, 0, 1920, 1080))
    brain.awake = True
    one, other = frame_pair()
    now, got = 5.0, []
    for i in range(24):
        got += brain.update(one, now, .05, other=None if i == 10 else other)
        now += .05
    assert got == [("custom", "shot")] and brain.state == "custom"


def test_slow_hand_is_precise_and_a_flick_flies():
    def travel(step, frames=30):
        brain = gestures.Brain({"smooth": .55, "speed": .45}, (0, 0, 1920, 1080))
        brain.awake = True
        out, x, now = [], .3, 5.0
        for i in range(frames):
            out += brain.update(hand(at=(x, .5)), now, 1 / 30)
            x += step
            now += 1 / 30
        return sum(a[1] for a in out if a[0] == "by") / (step * (frames - 1))
    creep, usual, flick = travel(.001), travel(.012), travel(.05, 10)
    assert creep < .3 * usual and flick > 1.6 * usual         # точки экрана на долю кадра
    assert creep * .001 < 2                                   # еле-еле: не больше пары точек за кадр


def test_screenshot_actions_reach_the_system():
    from lovi.touchpad import inject
    for name in ("shot", "snip"):
        assert all(key in inject.KEYS for keys in inject.ACTIONS[name] for key in keys)
    engine = eng.Engine(None, mouse.Record())
    engine.brain = gestures.Brain(eng.settings_of(None), (0, 0, 1920, 1080))
    asked = []
    engine.capture.connect(asked.append)
    worker = eng.Worker(engine)
    assert worker.own([("custom", "shot")], 1.0) == [] and asked == ["shot"]
    assert custom.title("snip") == "Снимок области"


def test_a_raised_finger_works_right_by_the_face():
    def run(shapes, face="beside", moving=0.0):
        brain = gestures.Brain({"smooth": 0.0}, (0, 0, 1920, 1080))
        brain.awake = True
        out, now = [], 5.0
        for i, shape in enumerate(shapes):
            out += brain.update(shape(i), now, 1 / 30, (500, 400), face=face)
            now += 1 / 30
        return brain, out

    def point(i, step=.004):
        return hand(at=(.5 + max(i - 15, 0) * step, .5))

    brain, out = run([point] * 30)                              # показал и чуть повёл
    assert brain.state == "move" and any(a[0] == "by" for a in out)
    brain, out = run([point] * 30 + [lambda i: hand(pinch=8, at=(.55, .5))] * 6)
    assert ("down", "left") in out                              # и щёлкает тут же

    brain, out = run([point] * 30, face=True)                   # палец на самом лице: трёт глаз
    assert brain.state == "face" and not out
    brain, out = run([lambda i: hand(at=(.5 + i % 2 * .08, .5))] * 30)     # мелькает, не замирая
    assert brain.state == "face" and not out

    def bent(i):
        points, world = hand()
        world, points = world.copy(), points.copy()
        world[7, :2], world[8, :2] = world[6, :2] + (.018, -.012), world[6, :2] + (.03, .004)     # крючком
        return points, world
    brain, out = run([bent] * 30)
    assert brain.state == "face" and not out
    brain, out = run([point] * 20 + [bent] * 10)                # согнул палец — снова не слушаем
    assert brain.state == "face"


def test_the_eye_and_the_cheek_are_told_apart():
    mouth = (100, 100, 100, 120, 150, 130)                      # лицо: середина (150, 130), 100×120
    points = np.zeros((21, 2))
    points[8] = (150, 120)
    assert face.covers(points, mouth, [8])
    points[8] = (195, 120)
    assert not face.covers(points, mouth, [8]) and not face.covers(points, None, [8])


def test_the_face_mesh_runs_on_its_own_and_lets_go():
    seen = []
    loop = eng.FaceLoop(lambda: seen)
    loop.start()
    try:
        image = QImage(1280, 720, QImage.Format_RGB888)
        image.fill(0)
        loop.give(image)
        for _ in range(200):
            if loop.mesh is not None and loop.frame is None:
                break
            time.sleep(.02)
        assert loop.mesh is not None and loop.out is None and loop.is_alive() and not loop.over
        loop.drop()
    finally:
        loop.stop()
        loop.join(2)
    assert not loop.is_alive()


class Comfort(unittest.TestCase):
    """Управление в воздухе: щипок не уводит курсор, перетаскивание не срывается, «позвони» — диктовка."""

    def setUp(self):
        self.brain = gestures.Brain({"smooth": 0.0}, (0, 0, 1000, 800))
        self.now = 100.0
        self.feed(hand((1, 1, 1, 1), "out"), 35)
        self.feed(hand(), 6)

    def feed(self, shape, frames=1, cursor=(500, 400)):
        out = []
        for _ in range(frames):
            self.now += 1 / 30
            out += self.brain.update(shape, self.now, 1 / 30, cursor)
        return out

    def test_pinch_brings_the_cursor_back(self):
        out = self.feed(hand(pinch=8), 3, cursor=(512, 405))
        self.assertEqual([a[0] for a in out if a[0] in ("snap", "down")], ["snap", "down"])
        self.assertEqual(next(a for a in out if a[0] == "snap")[1:], (500.0, 400.0))

    def test_one_bad_frame_does_not_drop_the_drag(self):
        self.feed(hand(pinch=8), 3)
        self.assertNotIn(("up", "left"), self.feed(hand(), 1) + self.feed(hand(pinch=8), 3))
        self.assertIn(("up", "left"), self.feed(hand(), 2))

    def test_call_me_starts_dictation_once(self):
        shape = hand((0, 0, 0, 1), "out")
        self.assertEqual(gestures.pose(shape[1]), "call")
        self.assertEqual(self.feed(shape, 60), [("custom", "dictate")])

    def test_own_pinch_level(self):
        self.assertIsNone(gestures.pinch_level([.2] * 5))
        self.assertAlmostEqual(gestures.pinch_level([.2] * 30), .36)
        self.brain.settings["pinch"] = .2
        self.assertAlmostEqual(self.brain.off, .35)


def test_video_window_turns_on_the_remote():
    from lovi.visor import window
    assert window.watching("Клип - YouTube - Google Chrome", "chrome")
    assert window.watching("", "vlc")
    assert not window.watching("YouTube - Google Chrome", "chrome")
    assert not window.watching("Макет.psd", "photoshop")


def test_new_dim_room_is_noticed():
    class Lamp:
        lit, dim = 0.0, ""
    eng.Worker.light(Lamp, Image.new("RGB", (640, 360), (10, 10, 10)), [], 5.0)
    assert Lamp.dim.startswith("Темно")


class Drop(unittest.TestCase):
    """Капля вместо стрелки: прячем только пока рука ведёт курсор и всегда возвращаем."""

    def test_arrow_hidden_only_while_driving(self):
        from lovi.visor import overlay, pointer
        app = QApplication.instance() or QApplication([])
        calls = []
        with mock.patch.object(pointer, "hide", lambda: calls.append("hide")), mock.patch.object(pointer, "restore", lambda force=False: calls.append("back")):
            ring = overlay.Ring()
            for state, want in (("move", "hide"), ("click", "hide"), ("wake", "back"), ("drag", "hide"), ("rest", "back")):
                ring.follow(state, 0.0)
                self.assertEqual(calls[-1], want, state)
                ring.grab()
            ring.close()
            app.processEvents()


def test_program_sets_override_common():
    from lovi.visor import custom

    def gesture(ident, shift, app=""):
        return {"id": ident, "action": "play", "shape": [shift * (i % 7) / 7 for i in range(63)], "up": [0, 1],
                "dots": [0] * 42, **({"app": app} if app else {})}
    common, mine, other = gesture("a", .1), gesture("b", .1, "chrome"), gesture("c", 3.0)
    kept = [common, mine, other]
    assert [g["id"] for g in custom.active(kept, "")] == ["a", "c"]
    assert [g["id"] for g in custom.active(kept, "chrome")] == ["b", "c"]
    assert custom.apps(kept) == ["chrome"]
    many = [gesture(str(i), i, "chrome") for i in range(9)] + [common]
    assert len(custom.trim(many)) == custom.LIMIT + 1


def test_top_speed_reaches_far_but_aiming_stays_exact():
    from lovi.visor import gestures as g

    slow, cruise = g.CREEP, g.CRUISE
    assert g.speed_gain(1.0, slow) == g.speed_gain(1.0, slow) == (.6 + 1.4) * g.pace_gain(slow)   # прицел прежний
    assert g.speed_gain(.45, cruise) == .6 + 1.4 * .45                                            # обычная настройка прежняя
    assert abs(g.speed_gain(1.0, cruise) - 4.5) < 1e-9
    assert g.leap(1 / 30) == g.LEAP and g.leap(1 / 7) == .4                                       # взмах при редких кадрах не теряется
