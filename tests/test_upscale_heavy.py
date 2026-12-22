"""Тяжёлые модели увеличения: плитки для трансформеров и имена слоёв старого ESRGAN."""
import unittest

import numpy as np

from lovi.neural import onnxbuild, upscaler


class Heavy(unittest.TestCase):
    def test_small_picture_gets_whole_tiles(self):
        seen = []

        def run(piece):
            seen.append(piece.shape[2:])
            return piece.repeat(4, 2).repeat(4, 3)

        rgb = (np.arange(50 * 300 * 3) % 251).astype(np.uint8).reshape(50, 300, 3)
        made = upscaler.enlarge(rgb, run, 128, square=True)
        self.assertEqual(made.shape, (200, 1200, 3))
        self.assertEqual(set(seen), {(128, 128)})
        self.assertTrue(np.abs(made[::4, ::4].astype(int) - rgb).max() <= 1)

    def test_eight_times_goes_twice_through_the_net(self):
        from unittest import mock

        from PIL import Image
        seen = []

        def run(piece):
            seen.append(piece.shape[3])
            return piece.repeat(4, 2).repeat(4, 3)

        with mock.patch.object(upscaler, "run_net", lambda key: run):
            made = upscaler.upscale(Image.new("RGB", (40, 30), (9, 8, 7)), "natural", 8)
        self.assertEqual(made.size, (320, 240))
        self.assertEqual(seen, [40, 80])
        self.assertEqual(upscaler.plan((40, 30), 8), [(40, 30), (80, 60)])

    def test_every_model_is_described(self):
        for key, model in upscaler.MODELS.items():
            self.assertEqual(len(model["sha"]), 64, key)
            self.assertTrue(model["url"].startswith(("https://github.com/",
                                                     "https://huggingface.co/")), key)
        self.assertEqual(list(upscaler.MODELS), ["redraw", "natural", "web", "art"])

    def test_old_esrgan_names(self):
        got = {}
        original, onnxbuild.rrdb = onnxbuild.rrdb, lambda weights: got.update(weights)
        try:
            onnxbuild.esrgan({"model.0.weight": 1, "model.1.sub.0.RDB2.conv3.0.bias": 2,
                              "model.1.sub.1.weight": 3, "model.10.bias": 4,
                              "model.1.sub.0.RDB1.conv1.0.weight": 5})
        finally:
            onnxbuild.rrdb = original
        self.assertEqual(got, {"conv_first.weight": 1, "body.0.rdb2.conv3.bias": 2,
                               "conv_body.weight": 3, "conv_last.bias": 4,
                               "body.0.rdb1.conv1.weight": 5})


if __name__ == "__main__":
    unittest.main()
