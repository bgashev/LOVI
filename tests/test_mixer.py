"""Звук плеера: сколько ни жми паузу, ни щелчков, ни провалов."""
import unittest

import numpy as np

from lovi.viewers.mixer import Mixer

RATE = 48000


def run(actions=(), seconds=6.0, block=1152, drift=1.0, wait=0):
    """Песня — ровный тон. Плеер отдаёт куски, карта забирает по 10 мс. actions: {миг: что сделать}."""
    m, out, t, sent, clock = Mixer(RATE), [], 0, 0, 0.0
    m.hold(True)
    playing, actions = True, dict(actions)
    while t < seconds * RATE:
        for at in [a for a in actions if a * RATE <= t]:
            what = actions.pop(at)
            if what == "clear":
                m.clear()
            else:
                playing = what == "play"
                m.hold(playing)
        if playing and t >= wait:
            clock += 480 * drift
            while sent + block <= clock:
                at = np.arange(sent, sent + block)
                m.feed(np.repeat((.5 * np.sin(at * 2 * np.pi * 220 / RATE)).astype(np.float32)[:, None], 2, 1))
                sent += block
        out.append(m.pull(480))
        t += 480
    return np.concatenate(out)[:, 0], m


def rough(sound):
    """Самый резкий скачок между соседними отсчётами: у чистого тона он маленький."""
    return float(np.abs(np.diff(sound)).max())


CLEAN = .5 * 2 * np.pi * 220 / RATE


class Steady(unittest.TestCase):
    def test_plain(self):
        for block in (480, 1152, 4608):
            sound, _ = run(block=block)
            body = sound[RATE // 2:]
            self.assertLess(rough(sound), CLEAN * 1.8)
            self.assertGreater(np.sqrt((body.reshape(-1, 480) ** 2).mean(1)).min(), .2, block)     # ни одной дыры

    def test_many_pauses(self):
        acts = {1 + n * .13: "play" if n % 2 else "pause" for n in range(40)}
        sound, m = run(acts, 9.0)
        self.assertLess(rough(sound), CLEAN * 2.2)
        tail = sound[int(7 * RATE):]                    # после всех нажатий звук снова сплошной
        self.assertGreater(np.sqrt((tail.reshape(-1, 480) ** 2).mean(1)).min(), .2)
        self.assertLess(m.count / RATE, .3)

    def test_seek_and_drift(self):
        sound, _ = run({2: "clear", 3: "clear", 3.05: "clear"})
        self.assertLess(rough(sound), CLEAN * 2.2)
        for drift in (.998, 1.002):
            sound, m = run(seconds=60, drift=drift)
            self.assertGreater(np.sqrt((sound[RATE:].reshape(-1, 480) ** 2).mean(1)).min(), .2)
            self.assertTrue(.03 < m.count / RATE < .4, m.count / RATE)

    def test_end_plays_out_and_volume_glides(self):
        m = Mixer(RATE)
        m.hold(True)
        m.feed(np.full((3000, 2), .5, np.float32))
        self.assertEqual(float(np.abs(m.pull(480)).max()), 0)            # запаса ещё мало
        m.hold(False, True)
        sound = np.concatenate([m.pull(480) for _ in range(9)])[:, 0]
        self.assertGreater((np.abs(sound) > .4).sum(), 1800)
        self.assertLess(rough(sound), .01)
        self.assertTrue(m.quiet)
        m = Mixer(RATE)
        m.hold(True)
        m.feed(np.full((20000, 2), .5, np.float32))
        m.pull(4800)
        m.goal = 0.0
        sound = m.pull(4800)[:, 0]
        self.assertLess(rough(sound), .01)
        self.assertEqual(float(sound[-1]), 0)


if __name__ == "__main__":
    unittest.main()
