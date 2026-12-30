"""Visor: позы руки, щипки и действия мыши. Настоящую мышь и камеру не трогаем."""
import os
import tempfile
import unittest

home = tempfile.mkdtemp()
os.environ.update(HOME=home, XDG_DATA_HOME=home, APPDATA=home, QT_QPA_PLATFORM="offscreen")
import numpy as np
from PIL import Image
from PySide6.QtWidgets import QApplication

from lovi.visor import art, gestures, mouse, tracker, page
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

    def test_calibration_hushes_mouse(self):
        self.wake()
        self.brain.hush = True
        self.assertEqual(self.feed(hand(pinch=8), 5), [])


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
