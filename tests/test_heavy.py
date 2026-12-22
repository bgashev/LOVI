"""«Удалить голос», «Увеличить» и «Убрать фон» считают в отдельном процессе."""
import os
import sys
import tempfile
import time
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest import mock

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

import numpy as np
from PIL import Image

from lovi import heavy, store, toolwork, voice
from lovi.analysis import apart
from lovi.neural import upscaler


def net(path, kind):
    """Крошечные сети вместо настоящих: вход и выход той же формы."""
    from onnx import TensorProto, helper, save
    value = lambda name, shape: helper.make_tensor_value_info(name, TensorProto.FLOAT, shape)
    if kind == "voice":
        nodes = [helper.make_node("Mul", ["x", "half"], ["y"])]
        shape, init = [1, 4, None, None], [helper.make_tensor("half", 1, [1], [.5])]
        out = shape
    elif kind == "mask":
        nodes = [helper.make_node("ReduceMean", ["x"], ["y"], axes=[1], keepdims=1)]
        shape, init, out = [1, 3, 1024, 1024], [], [1, 1, 1024, 1024]
    else:
        nodes = [helper.make_node("Resize", ["x", "", "by"], ["y"], mode="nearest")]
        shape, out = [1, 3, None, None], [1, 3, None, None]
        init = [helper.make_tensor("by", 1, [4], [1, 1, 4, 4])]
    graph = helper.make_graph(nodes, kind, [value("x", shape)], [value("y", out)], init)
    path.parent.mkdir(parents=True, exist_ok=True)
    save(helper.make_model(graph, opset_imports=[helper.make_opsetid("", 13)], ir_version=8), str(path))


@unittest.skipUnless(find_spec("onnx"), "нужен пакет onnx: из него собираются крошечные сети")
class Heavy(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        env = mock.patch.dict(os.environ, LOVI_DATA=temp.name)
        env.start()
        self.addCleanup(env.stop)
        models = store.data_dir() / "models"
        self.assertIn(temp.name, str(models))
        net(models / voice.NAME, "voice")
        net(models / toolwork.model_path().name, "mask")
        net(models / "4xNomos8kSC.onnx", "upscale")
        for target in ("lovi.toolwork.model_ready", "lovi.neural.upscaler.ready",
                       "lovi.voice.ready"):
            patch = mock.patch(target, return_value=True)
            patch.start()
            self.addCleanup(patch.stop)
        self.spawned = 0
        real = apart._spawn

        def spawn(folder):
            self.spawned += 1
            return real(folder)

        patch = mock.patch.object(apart, "_spawn", spawn)
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(self.quiet)

    def quiet(self):
        """Дочерние процессы дотушены, их папки убраны."""
        until = time.monotonic() + 8
        while apart.live and time.monotonic() < until:
            time.sleep(.05)

    def photo(self, name="фото.png", size=(200, 120), alpha=False):
        rng = np.random.default_rng(1)
        image = Image.fromarray(rng.integers(0, 255, (size[1], size[0], 3), np.uint8))
        if alpha:
            image.putalpha(Image.linear_gradient("L").resize(size))
        image.save(self.dir / name)
        return str(self.dir / name)

    def song(self, seconds=8):
        t = np.arange(44100 * seconds) / 44100
        sound = (np.sin(2 * np.pi * 330 * t) * .3).astype(np.float32)
        path = str(self.dir / "песня.wav")
        apart.write_wav(np.stack([sound, sound]), path)
        return path

    def test_voice(self):
        said = []
        made = voice.split(self.song(), str(self.dir), "wav", lambda *a: said.append(a))
        self.assertEqual(self.spawned, 1)
        self.assertEqual([Path(p).name for p in made], ["песня (минус).wav", "песня (голос).wav"]
                         if "минус" in voice.PARTS[0] else [Path(p).name for p in made])
        self.assertTrue(all(os.path.getsize(p) > 100000 for p in made))
        self.assertTrue(any("Считаю" in caption or "Ещё" in caption for _, caption in said))

    def test_voice_cancel_leaves_nothing(self):
        began = time.monotonic()
        stop = lambda: time.monotonic() - began > 1
        with self.assertRaises(toolwork.Cancelled):
            voice.split(self.song(200), str(self.dir), "wav", cancelled=stop)
        self.assertLess(time.monotonic() - began, 2.5)
        for _ in range(100):
            if not apart.live:
                break
            time.sleep(.1)
        time.sleep(.3)
        self.assertFalse(apart.live)
        self.assertEqual(sorted(p.name for p in self.dir.glob("*.wav")), ["песня.wav"])

    def test_upscale_same_as_here(self):
        image = Image.open(self.photo(alpha=True))
        steps, clock = [], []
        there = upscaler.upscale(image, "natural", 2, steps.append, clock=clock)
        self.assertEqual((self.spawned, there.size, there.mode), (1, (400, 240), "RGBA"))
        self.assertGreater(clock[0], 0)
        self.assertEqual(steps[-1], 1)
        with mock.patch.object(apart, "_spawn", side_effect=OSError("нет")):   # не поднялся
            here = upscaler.upscale(image, "natural", 2)
        self.assertTrue(np.array_equal(np.asarray(here), np.asarray(there)))

    def test_cutout(self):
        path, masks = self.photo(), {}
        target = toolwork.cutout(path, str(self.dir), masks=masks)
        self.assertEqual((self.spawned, masks[path].size), (1, (1024, 1024)))
        self.assertEqual(Image.open(target).mode, "RGBA")
        toolwork.cutout(path, str(self.dir), back="white", masks=masks)
        self.assertEqual(self.spawned, 1)       # маска уже есть, второй раз не считаем

    def test_batch_loads_net_once(self):
        paths = [self.photo(f"{n}.png") for n in range(4)]
        bad = self.dir / "битая.png"
        bad.write_bytes(b"no")
        paths.insert(2, str(bad))
        masks, seen = {}, []
        self.assertTrue(toolwork.find_masks(paths, masks, seen.append))
        self.assertEqual((self.spawned, seen), (1, paths))
        self.assertEqual(set(masks), set(paths) - {str(bad)})
        with mock.patch.object(apart, "_spawn", side_effect=OSError("нет")):
            self.assertFalse(toolwork.find_masks(paths, {}, seen.append))

    def test_child_does_not_spawn_again(self):
        with mock.patch.object(apart, "inside", True):
            self.assertFalse(heavy.outside())
            toolwork.raw_mask(Image.open(self.photo()))
        self.assertEqual(self.spawned, 0)


if __name__ == "__main__":
    unittest.main()
