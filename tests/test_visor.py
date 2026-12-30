"""Visor: позы руки, щипки и действия мыши. Настоящую мышь и камеру не трогаем."""
import os
import tempfile
import unittest

home = tempfile.mkdtemp()
os.environ.update(HOME=home, XDG_DATA_HOME=home, APPDATA=home, QT_QPA_PLATFORM="offscreen")
import numpy as np
from PIL import Image
from PySide6.QtWidgets import QApplication

from lovi.visor import art, engine, face, gestures, lesson, magnet, mouse, overlay, tracker, page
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
        out = self.feed(hand(pinch=12), 20)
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

    def test_point_mode_maps_zone_to_screen(self):
        self.brain.settings.update(mode="point", zone=[.2, .2, .8, .8], speed=.3)
        self.wake()
        out = self.feed(hand(at=(.8, .8)), 30)
        _, x, y = [a for a in out if a[0] == "to"][-1]
        self.assertGreater(x, 950)
        self.assertGreater(y, 750)

    def test_pad_speed_ignores_zone(self):
        def run(zone):
            self.setUp()
            self.brain.settings.update(mode="pad", zone=zone)
            self.wake()
            self.feed(hand(at=(.5, .5)), 10)
            return sum(a[1] for a in self.feed(hand(at=(.6, .5)), 10) if a[0] == "by")
        small, big = run([.4, .05, .6, .2]), run([.1, .1, .9, .9])
        self.assertGreater(big, 0)
        self.assertAlmostEqual(small, big, delta=1.0)

    def test_frame_drag_stays_visible(self):
        limit, zone = (0, 0, 1, 1), [.3, .4, .7, .8]
        self.assertEqual(page.dragged(zone, "move", .9, -.9, limit), [.6, 0.0, 1.0, .4])
        self.assertEqual(page.dragged(zone, "lt", .9, .9, limit), [.54, .64, .7, .8])
        self.assertEqual(page.dragged(zone, "rb", -.1, .1, limit), [.3, .4, .6, .9])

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

    def test_calibration_hushes_mouse(self):
        self.wake()
        self.brain.hush = True
        self.assertEqual(self.feed(hand(pinch=8), 5), [])


class Magnet(unittest.TestCase):
    button = (500, 400, 600, 440)

    def test_pull(self):
        self.assertEqual(magnet.pull(550, 420, self.button, 0), (0, 0))        # уже на кнопке
        dx, dy = magnet.pull(490, 420, self.button, 0)                         # рядом: тянет внутрь
        self.assertGreater(dx, 8)
        self.assertLessEqual(dx, magnet.MOST)
        self.assertEqual(dy, 0)
        self.assertEqual(magnet.pull(460, 420, self.button, 0), (0, 0))        # далеко
        self.assertEqual(magnet.pull(490, 420, self.button, 900), (0, 0))      # пролетаем мимо
        self.assertEqual(magnet.pull(490, 420, None, 0), (0, 0))

    def test_only_buttons(self):
        self.assertTrue(magnet.fits(50000, self.button))
        self.assertFalse(magnet.fits(50033, self.button))                      # окно
        self.assertFalse(magnet.fits(50000, (0, 0, 1900, 1000)))
        self.assertFalse(magnet.fits(50020, (0, 0, 600, 300)))                 # большой текст
        look = lambda x, y: (50000, self.button) if x > 500 else (50033, (0, 0, 1900, 1000))
        self.assertEqual(magnet.nearest(look, 492, 420), self.button)

    def test_cursor_lands_on_button_and_lets_go(self):
        system = mouse.Record()
        system.at = [400, 420]
        glide = Glide(system)
        near = type("Near", (), {"rect": self.button})()
        glide.magnet = near
        def run(x, start, steps=60):
            for i in range(steps):
                now = start + i / 120
                if not i % 4:
                    glide.push(("to", x, 420))
                    glide.frame(now)
                glide.tick(now, 1 / 120)
        run(492, 1.0, 120)
        self.assertGreater(system.at[0], 505)
        glide.push(("down", "left"))
        run(492, 2.0, 12)
        self.assertGreater(system.at[0], 505)                                 # пока зажата, не сползает
        glide.push(("up", "left"))
        run(300, 3.0, 120)
        self.assertEqual(tuple(system.at), (300, 420))                        # ушли: ни капли сдвига

    @unittest.skipUnless(magnet.AVAILABLE, "только Windows")
    def test_windows_names_what_is_under(self):
        automation = magnet.Automation()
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
        p.begin(9); hold("rest", True); self.assertFalse(p.done); hold("sleep", False); self.assertTrue(p.done)


class Corners(unittest.TestCase):
    def test_nonsense_is_refused(self):
        calibration = overlay.Calibration(engine.Engine(mouse_=mouse.Record()), lambda zone: None)
        calibration.spots = [(.3, .3)]
        self.assertTrue(calibration.wrong((.32, .31)))           # почти там же
        self.assertTrue(calibration.wrong((.7, .6)))             # наискосок
        self.assertEqual(calibration.wrong((.7, .32)), "")
        calibration.spots += [(.7, .32)]
        self.assertTrue(calibration.wrong((.7, .2)))             # вверх вместо вниз
        calibration.spots += [(.7, .66)]
        self.assertEqual(calibration.wrong((.31, .65)), "")
        self.assertTrue(calibration.wrong((.6, .65)))
        calibration.close()

    def test_camera_format(self):
        offered = [(640, 480, 30), (1280, 720, 30), (1920, 1080, 30), (1280, 720, 10), (640, 480, 60)]
        self.assertEqual(min(offered, key=lambda f: engine.best(*f)), (1280, 720, 30))


class Nets(unittest.TestCase):
    def test_empty_frame_and_art(self):
        self.assertIsNone(tracker.Tracker().find(Image.new("RGB", (640, 480))))
        self.assertEqual(len(tracker.anchors()), 2016)
        for key, *_ in art.GESTURES:
            self.assertFalse(art.hand_pixmap(key).isNull())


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
