"""Visor: образцы твоей руки, притяжение к кнопкам и настройки под них."""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lovi.visor import custom, gestures, magnet  # noqa: E402


def hand(seed):
    world = np.random.default_rng(seed).normal(0, .03, (21, 3))
    world[0] = 0
    world[9] = (0, -.09, 0)
    return world


def kept(world):
    local, up = custom.shape(world)
    return {"shape": list(local.reshape(-1)), "up": list(up), "dots": [0.0] * 42}


class Hand(unittest.TestCase):
    def test_own_samples(self):
        mine = {"fist": kept(hand(1)), "two": kept(hand(2))}
        self.assertEqual(gestures.learned(hand(1) * 1.3, mine), "fist")       # размер руки не важен
        self.assertEqual(gestures.learned(hand(2), mine), "two")
        self.assertEqual(gestures.learned(hand(7), mine), "")                 # чужая поза: решают общие правила

    def test_brain_falls_back_to_rules(self):
        brain = gestures.Brain({"mine": {}})
        self.assertEqual(brain.pose_of(hand(3)), gestures.pose(hand(3)))
        brain.settings["mine"] = {"open": kept(hand(3))}
        self.assertEqual(brain.pose_of(hand(3)), "open")

    def test_magnet(self):
        button = (50000, (100, 100, 220, 136))
        self.assertEqual(magnet.grip(button, 150, 120), magnet.GRIP)
        self.assertEqual(magnet.grip(button, 400, 120), 1.0)                  # мимо
        self.assertEqual(magnet.grip((50000, (0, 0, 1900, 900)), 5, 5), 1.0)  # огромная область — не цель
        self.assertEqual(magnet.grip((50033, button[1]), 150, 120), 1.0)      # просто панель
        self.assertEqual(magnet.grip(None, 0, 0), 1.0)


if __name__ == "__main__":
    unittest.main()
