"""Увеличение: плитки складываются без швов, писатель ONNX даёт рабочую модель."""
import unittest

import numpy as np

from lovi.neural import onnxbuild, upscaler


class Tiles(unittest.TestCase):
    def test_cover_whole_side(self):
        for length in (1, 50, 160, 161, 500, 1237):
            starts = upscaler.tiles(length, min(160, length))
            self.assertEqual(starts[0], 0)
            self.assertEqual(starts[-1] + min(160, length), length)
            for a, b in zip(starts, starts[1:]):
                self.assertGreaterEqual(a + 160 - b, upscaler.OVERLAP * 2 - 1)

    def test_no_seams(self):
        rgb = np.random.default_rng(1).integers(0, 256, (150, 233, 3), dtype=np.uint8)

        def nearest(piece):
            return piece.repeat(4, axis=2).repeat(4, axis=3)

        made = upscaler.enlarge(rgb, nearest, 64)
        np.testing.assert_array_equal(made, rgb.repeat(4, axis=0).repeat(4, axis=1))


class Writer(unittest.TestCase):
    def test_compact_runs(self):
        import onnxruntime
        rng = np.random.default_rng(2)

        def conv(ins, outs):
            return {"weight": (rng.standard_normal((outs, ins, 3, 3)) * .01).astype(np.float32),
                    "bias": np.zeros(outs, np.float32)}

        weights = {}
        for i, (ins, outs) in {0: (3, 8), 2: (8, 8), 4: (8, 48)}.items():
            for name, value in conv(ins, outs).items():
                weights[f"body.{i}.{name}"] = value
        for i in (1, 3):
            weights[f"body.{i}.weight"] = np.full(8, .25, np.float32)
        net = onnxruntime.InferenceSession(onnxbuild.compact(weights),
                                           providers=["CPUExecutionProvider"])
        out = net.run(None, {"image": np.full((1, 3, 5, 7), .5, np.float32)})[0]
        self.assertEqual(out.shape, (1, 3, 20, 28))
        self.assertLess(float(np.abs(out - .5).mean()), .2)

    def test_foreign_code_is_refused(self):
        import io
        import pickle
        import zipfile
        import tempfile
        import os
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("x/data.pkl", pickle.dumps(os.system))
        path = os.path.join(tempfile.mkdtemp(), "bad.pth")
        with open(path, "wb") as file:
            file.write(buffer.getvalue())
        with self.assertRaises(pickle.UnpicklingError):
            onnxbuild.read_pth(path)


if __name__ == "__main__":
    unittest.main()
