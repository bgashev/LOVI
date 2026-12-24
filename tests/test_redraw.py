"""«Дорисовать» (HYPIR): сборка весов, плитки без швов, условия авторов, новые действия чата."""
import json
import os
import struct
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PIL import Image

from lovi import toolwork
from lovi.llm import forms, skills
from lovi.neural import redraw, upscaler


class Same:
    """Сеть-заглушка: сжимает и разворачивает без потерь смысла (яркость трёх каналов)."""

    def __init__(self, part):
        self.part = part

    def __call__(self, x):
        assert x.shape[2:] == ((512, 512) if self.part == "encoder" else (64, 64)), x.shape
        if self.part == "encoder":
            small = x.reshape(1, 3, 64, 8, 64, 8).mean((3, 5))
            return np.concatenate([small, small[:, :1]], 1)
        return x if self.part == "unet" else x[:, :3].repeat(8, 2).repeat(8, 3)


class Redraw(unittest.TestCase):
    def test_tiles_join_without_seams(self):
        for size, factor in (((150, 90), 2), ((300, 170), 4), ((40, 30), 2)):
            across = np.linspace(20, 220, size[0])[None, :, None].repeat(size[1], 0).repeat(3, 2)
            image = Image.fromarray(across.astype(np.uint8))
            seen = []
            made = redraw.upscale(image, factor, seen.append, nets=Same)
            self.assertEqual(made.size, (size[0] * factor, size[1] * factor))
            ideal = np.asarray(image.resize(made.size, Image.BICUBIC)).astype(int)
            self.assertLess(np.abs(np.asarray(made).astype(int) - ideal).max(), 14)
            self.assertAlmostEqual(seen[-1], 1.0)
            self.assertEqual(seen, sorted(seen))

    def test_weights_are_laid_as_graph_wants(self):
        with tempfile.TemporaryDirectory() as folder:
            weight = np.arange(6, dtype=np.float16).reshape(2, 3)
            head = json.dumps({"a.weight": {"dtype": "F16", "shape": [2, 3], "data_offsets": [0, 12]}}).encode()
            path = Path(folder) / "x.safetensors"
            path.write_bytes(struct.pack("<Q", len(head)) + head + weight.tobytes())
            source = redraw.Tensors(path)
            target = Path(folder) / "x.data"
            list(redraw.lay([[0, 12, "a.weight", 0], [64, 12, "a.weight", 1]], source.get, target))
            source.close()
            raw = target.read_bytes()
            self.assertEqual(raw[:12], weight.tobytes())
            self.assertEqual(raw[64:], weight.T.tobytes())

    def test_correction_for_convolutions(self):
        down, up = np.ones((2, 3, 3, 3), np.float32), np.full((4, 2, 1, 1), .5, np.float32)
        self.assertTrue((redraw.merge(np.zeros((4, 3, 3, 3), np.float16), down, up) == 1).all())

    def test_box_has_everything(self):
        with zipfile.ZipFile(Path(redraw.__file__).with_name("redraw.zip")) as box:
            names = set(box.namelist())
            self.assertEqual(names, {part + tail for part in redraw.PARTS for tail in (".onnx", "-cpu.onnx", ".json")})
            for part in redraw.PARTS:
                recipe = json.loads(box.read(part + ".json"))
                ends = [start + size for start, size, *_ in recipe]
                self.assertTrue(all(a <= b[0] for a, b in zip(ends, recipe[1:])))

    def test_no_download_before_consent(self):
        with mock.patch.object(redraw, "ready", lambda: False), mock.patch.object(redraw, "agreed", lambda: False), \
                mock.patch.object(toolwork, "download") as load:
            with self.assertRaises(toolwork.Failed):
                upscaler.prepare("redraw")
        load.assert_not_called()

    def test_broken_card_falls_back_to_processor(self):
        opened = []

        class Fake(redraw.Net):
            def open(self, gpu):
                opened.append(gpu)
                self.session, self.gpu = object(), gpu

            def run(self, feed):
                return np.full(3, np.nan if self.gpu else 1.0, np.float32)

        with mock.patch.object(redraw.device, "enabled", lambda: True), \
                mock.patch.object(redraw.device, "provider", lambda: ("X", "X")):
            try:
                self.assertTrue((Fake("unet")(np.zeros(3)) == 1).all())
                self.assertEqual(opened, [True, False])
            finally:
                redraw.Net.broken = False


class Chat(unittest.TestCase):
    def first(self, words, path):
        return (skills.understand(words, [path]) or [("", {})])[0]

    def test_upscale_words(self):
        self.assertEqual(self.first("увеличь в 4 раза и дорисуй детали", "/a.jpg"), ("upscale", {"factor": 4, "model": "redraw"}))
        self.assertEqual(self.first("увеличь в 2 раза", "/a.jpg"), ("upscale", {"factor": 2}))
        rows = forms._upscale({}, ["/a.jpg"])["rows"][0]
        self.assertIn("redraw", json.dumps(rows, ensure_ascii=False, default=str))

    def test_voice_words(self):
        self.assertEqual(self.first("сделай голос как по радио", "/a.mp3"), ("voice_style", {"style": "radio"}))
        self.assertEqual(self.first("подними тональность на 2 полутона", "/a.mp3"), ("voice_style", {"semitones": 2.0}))
        self.assertEqual(self.first("опусти на 3 полутона", "/a.mp3"), ("voice_style", {"semitones": -3.0}))
        self.assertNotEqual(self.first("определи тональность", "/a.mp3")[0], "voice_style")
        self.assertNotEqual(self.first("отправь на телефон", "/a.mp3")[0], "voice_style")
        self.assertEqual(self.first("убери голос", "/a.mp3")[0], "remove_voice")

    def test_pdf_words(self):
        self.assertEqual(self.first("поставь водяной знак «Черновик»", "/a.pdf"), ("pdf_marks", {"watermark": "ЧЕРНОВИК"}))
        self.assertEqual(self.first("добавь номера страниц", "/a.pdf"), ("pdf_marks", {"numbers": True}))
        self.assertEqual(self.first("удали страницы 2, 4", "/a.pdf")[0], "pdf_pages")

    def test_voice_and_pdf_really_work(self):
        import pikepdf
        from PySide6.QtWidgets import QApplication

        from lovi import voicelab as core
        keep = QApplication.instance() or QApplication([])      # noqa: F841
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            t = np.arange(core.RATE * 2) / core.RATE
            song = os.path.join(folder, "тон.wav")
            core.write(np.stack([np.sin(2 * np.pi * 440 * t) * .3] * 2).astype(np.float32), song)
            out, = skills.voice_style([song], {"semitones": 12}, lambda *_: None, lambda: False, {"folder": folder})
            sound = core.read(out)[0]
            peak = np.abs(np.fft.rfft(sound[:core.RATE])).argmax()
            self.assertAlmostEqual(peak, 880, delta=12)
            self.assertAlmostEqual(len(sound) / core.RATE, 2, delta=.2)
            page = os.path.join(folder, "a.pdf")
            document = pikepdf.new()
            for _ in range(3):
                document.add_blank_page()
            document.save(page)
            done, = skills.SKILLS["pdf_marks"].run([page], {"numbers": True, "watermark": "Копия"},
                                                   lambda *_: None, lambda: False, {"folder": folder})
            with pikepdf.open(done) as made:
                self.assertEqual(len(made.pages), 3)
            self.assertGreater(os.path.getsize(done), os.path.getsize(page) + 500)


if __name__ == "__main__":
    unittest.main()
