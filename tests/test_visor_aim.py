"""Visor: замер задержки, наведение головой, сеть поз по твоей руке. Без камеры и видеокарты."""
import os
import tempfile
import unittest

home = tempfile.mkdtemp()
os.environ.update(HOME=home, XDG_DATA_HOME=home, APPDATA=home, LOVI_DATA=home, QT_QPA_PLATFORM="offscreen")
import numpy as np

from lovi.visor import gestures, headaim, latency, posenet
from test_visor import hand

SCREEN = (0, 0, 1920, 1080)


class Latency(unittest.TestCase):
    def test_flash_measures_delay(self):
        probe, t = latency.Probe(0.0), 0.0
        flashes = []                                    # когда экран стал белым
        white = False
        while not probe.done and t < 30:
            now = probe.tick(t)
            if now and not white:
                flashes.append(t)
            white = now
            lit = white and t - flashes[-1] >= .12      # камера видит вспышку через 120 мс
            probe.seen(t, 140 if lit else 100 + (int(t * 30) % 2))
            t += 1 / 30
        self.assertTrue(probe.done)
        self.assertAlmostEqual(probe.result(), .12, delta=.04)

    def test_unseen_flash_gives_nothing(self):
        probe, t = latency.Probe(0.0), 0.0
        while not probe.done and t < 40:
            probe.tick(t)
            probe.seen(t, 100)
            t += 1 / 30
        self.assertIsNone(probe.result())

    def test_cursor_lag_and_report(self):
        soft, stiff = latency.cursor_lag(28, 30), latency.cursor_lag(46, 30)
        self.assertGreater(soft, stiff)
        self.assertLess(soft, .2)
        rows, advice = latency.report(.15, .005, .04, .03, 30, 28, False)
        self.assertEqual(dict(rows)["Всего"], "≈ 225 мс")
        self.assertIn("камера", advice)
        rows, advice = latency.report(None, .005, .04, .03, 30, 28, True)
        self.assertTrue(dict(rows)["Всего"].startswith("больше"))


class Head(unittest.TestCase):
    def run_head(self, poses, level=(0, 0)):
        aim, out, t = headaim.HeadAim(), [], 100.0
        for pose in poses:
            move = aim.update(pose, level, SCREEN, t)
            if move:
                out.append(move)
            t += 1 / 30
        return out

    def test_turn_jumps_once(self):
        moves = self.run_head([(0, 0)] * 20 + [(.25, 0)] * 40)
        self.assertEqual(len(moves), 1)
        self.assertGreater(moves[0][1], 1500)
        self.assertAlmostEqual(moves[0][2], 540, delta=30)

    def test_small_shake_does_nothing(self):
        self.assertEqual(self.run_head([(0, 0), (.03, .02), (-.02, 0)] * 30), [])

    def test_camera_habit_does_not_move(self):
        aim, t, level = headaim.HeadAim(), 100.0, (0.0, 0.0)
        for i in range(200):                             # голова стоит, а «обычное» положение плывёт
            self.assertIsNone(aim.update((.1, 0), (i / 1500, 0), SCREEN, t + i / 30))


def poses():
    return {"open": hand((1, 1, 1, 1), "out")[1], "fist": hand((0, 0, 0, 0))[1],
            "point": hand((1, 0, 0, 0))[1], "two": hand((1, 1, 0, 0))[1]}


def frames(world, seed, count=30, noise=.002):
    rnd = np.random.default_rng(seed)
    return [posenet.features(world + rnd.normal(0, noise, world.shape)) for _ in range(count)]


class Net(unittest.TestCase):
    def test_learns_and_survives_disk(self):
        data = posenet.train({name: frames(world, i) for i, (name, world) in enumerate(poses().items())})
        posenet.save(data)
        model = posenet.load()
        rnd = np.random.default_rng(99)
        for name, world in poses().items():
            right = sum(model.guess(world + rnd.normal(0, .002, world.shape)) == name for _ in range(20))
            self.assertGreaterEqual(right, 18, name)

    def test_unknown_shape_is_not_guessed(self):
        model = posenet.Model(posenet.train({name: frames(world, i) for i, (name, world) in enumerate(poses().items())}))
        self.assertEqual(model.guess(hand((0, 1, 1, 1))[1]), "")

    def test_too_little_data(self):
        self.assertIsNone(posenet.train({"open": frames(poses()["open"], 1)}))

    def test_brain_uses_net_but_pinch_stays_with_rules(self):
        class Says:
            def __init__(self, word):
                self.word = word

            def guess(self, world):
                return self.word
        world = poses()["point"]
        brain = gestures.Brain({"model": Says("two")})
        self.assertEqual(brain.pose_of(world), "two")
        brain.settings["model"] = Says("pinch")
        self.assertEqual(brain.pose_of(world), "point")
        brain.settings["model"] = Says("idle")
        self.assertEqual(brain.pose_of(world), "other")
        brain.settings["smart"] = False
        self.assertEqual(brain.pose_of(world), "point")

    def test_tuning_the_hand_trains_the_net(self):
        from lovi.visor import engine as eng
        engine = eng.Engine()
        engine.on, engine.brain = True, gestures.Brain(eng.settings_of(None))
        self.assertTrue(engine.measure_hand())
        shown = {**poses(), "pinch": hand((1, 0, 0, 0), "out", pinch=8)[1], "idle": hand((0, 1, 1, 1))[1]}
        rnd = np.random.default_rng(3)
        while engine.measure_till:
            name, start = engine.steps[0], engine.measure_till - eng.STEP_TIME
            points = hand()[0]
            for i in range(30):
                engine.collect(shown[name] + rnd.normal(0, .002, (21, 3)), points, start + eng.STEP_SKIP + i * .05)
            engine.collect(shown[name], points, engine.measure_till)
        self.assertIn("idle", engine.brain.settings["model"].labels)
        self.assertNotIn("idle", engine.settings().get("mine", {}))
        self.assertEqual(engine.brain.pose_of(shown["idle"]), "other")
        self.assertEqual(engine.brain.pose_of(shown["fist"]), "fist")
        engine.on = False


if __name__ == "__main__":
    unittest.main()
