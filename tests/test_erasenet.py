"""Сильное удаление: рецепт весов, расписание шагов и сборка без самих весов."""
import json
import os
import sys
import unittest
import zipfile
from pathlib import Path

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PIL import Image, ImageDraw

from lovi.neural import erasenet, inpaint, redraw


class Fake:
    """Сеть-пустышка: шум не угадывает, картинку отдаёт серой."""
    asked = []

    def __init__(self, part):
        self.part = part

    def __call__(self, **feed):
        Fake.asked.append((self.part, {k: v.copy() for k, v in feed.items()}))
        return np.zeros((1, 3, 512, 512) if self.part == "decoder" else (1, 4, 64, 64), np.float32)


class EraseNet(unittest.TestCase):
    def setUp(self):
        Fake.asked = []

    def test_recipe_fits_the_file(self):
        with zipfile.ZipFile(Path(erasenet.__file__).with_name("erase.zip")) as box:
            recipe, layers = json.loads(box.read("unet.json")), json.loads(box.read("lora.json"))
            for name in ("unet.onnx", "unet-cpu.onnx"):
                self.assertIn(b"erase-unet.data", box.read(name))
        self.assertEqual(len(recipe), 686)
        self.assertEqual(len(layers), 278)
        end = 0
        for start, length, name, turned in recipe:
            self.assertGreaterEqual(start, end)
            self.assertFalse(turned)
            end = start + length
        self.assertTrue(set(layers) <= {name[:-len(".weight")] for *_, name, _ in recipe if name.endswith(".weight")})
        self.assertLess(end, erasenet.UNET[2])

    def test_steps(self):
        times = erasenet.moments()
        self.assertEqual((len(times), times[0]), (erasenet.STEPS, 999))
        self.assertEqual(times, sorted(times, reverse=True))
        self.assertAlmostEqual(erasenet.curve()[999], .00466, 4)

    def test_only_the_hole_changes(self):
        picture = Image.fromarray(np.random.default_rng(1).integers(60, 200, (700, 900, 3), np.uint8))
        hole = Image.new("L", picture.size, 0)
        ImageDraw.Draw(hole).ellipse((300, 250, 480, 420), fill=255)
        made = np.asarray(erasenet.erase(picture, hole, nets=Fake), int)
        far = np.asarray(hole.resize(picture.size)) == 0
        far[180:500, 220:560] = False
        self.assertTrue((made[far] == np.asarray(picture, int)[far]).all())
        steps = [feed for part, feed in Fake.asked if part == "unet"]
        self.assertEqual(len(steps), erasenet.STEPS)
        self.assertEqual([float(s["power"][0]) > 0 for s in steps].count(True), erasenet.GUIDED)
        self.assertEqual(steps[0]["latent"].shape, (1, 9, 64, 64))

    def test_limits(self):
        mask = np.zeros((400, 400), bool)
        mask[100:260, 100:225] = True           # 12% кадра
        self.assertTrue(inpaint.too_big(mask))
        self.assertFalse(inpaint.too_big(mask, erasenet.SPOT, erasenet.TOTAL))


if __name__ == "__main__":
    unittest.main()
