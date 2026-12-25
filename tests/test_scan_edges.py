"""Белый лист на светлом столе, шапка без наслоений, вопрос при выходе."""
import json
import os
import re
import shutil
import subprocess
import tempfile
import types
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from lovi.omr import leaf

HERE = os.path.dirname(os.path.abspath(__file__))
QUAD = [(200, 180), (1010, 210), (1060, 1420), (150, 1400)]


def desk(colour, page, size=(1200, 1600)):
    """Лист с тенью на столе такого цвета, свет падает сбоку."""
    image, shade = Image.new("RGB", size, colour), Image.new("L", size, 0)
    ImageDraw.Draw(shade).polygon([(x + 16, y + 14) for x, y in QUAD], fill=90)
    image.paste((0, 0, 0), mask=shade.filter(ImageFilter.GaussianBlur(9)))
    pen = ImageDraw.Draw(image)
    pen.polygon(QUAD, fill=page)
    for n in range(24):
        pen.line((300, 420 + n * 34, 880, 430 + n * 34), fill=(70, 70, 74), width=5)
    data = np.asarray(image, np.float32) + np.random.default_rng(3).normal(0, 3, (size[1], size[0], 3))
    return Image.fromarray((data * np.linspace(.8, 1.04, size[0])[None, :, None]).clip(0, 255).astype(np.uint8))


CASES = {"светлый стол": desk((222, 214, 190), (212, 218, 226)), "дерево": desk((205, 170, 125), (222, 222, 224)),
         "тёмный": desk((42, 40, 38), (222, 222, 224))}
TRUE = np.array(QUAD) / [1200, 1600]


def on_phone(images):
    """Кадры → углы так, как их видит скрипт eye страницы камеры."""
    with open(leaf.HOME / "camera.html", "rb") as file:
        source = re.search(r'id="eye">(.*?)</script>', leaf.embed(file.read()).decode(), re.S)[1].replace('"use strict";', "")
    raw, sizes = b"", []
    for image in images:
        wide, high, left, top = leaf.place(image.size)
        room = Image.new("RGB", (leaf.WIDE, leaf.HIGH), (114, 114, 114))
        room.paste(image.convert("RGB").resize((wide, high), Image.BOX), (left, top))
        raw += room.convert("RGBA").tobytes()
        sizes.append((wide, high, left, top))
    with tempfile.TemporaryDirectory() as folder:
        with open(os.path.join(folder, "all.bin"), "wb") as file:
            file.write(raw)
        script = os.path.join(folder, "eye.js")
        with open(script, "w", encoding="utf-8") as file:
            file.write(source + "\nmind = wakeMind(Uint8Array.from(Buffer.from(LEAF, 'base64')));"
                       "const all = require('fs').readFileSync(require('path').join(__dirname, 'all.bin')), step = WIDE * HIGH * 4, out = [];"
                       "for (let i = 0; i < all.length; i += step) out.push(look(all.subarray(i, i + step))); console.log(JSON.stringify(out));")
        made = subprocess.run(["node", script], capture_output=True, encoding="utf-8", timeout=120)
    return [None if q is None else [((x + .5 - l) / w, (y + .5 - t) / h) for x, y in q] for q, (w, h, l, t) in zip(json.loads(made.stdout), sizes)]


class Edges(unittest.TestCase):
    def test_sheet_is_found_on_any_desk(self):
        for name, image in CASES.items():
            quad = leaf.find(image)
            self.assertIsNotNone(quad, name)
            self.assertLess(np.abs(quad - TRUE).max(), .012, name)

    def test_lying_frame(self):
        quad = leaf.look(CASES["дерево"].transpose(Image.ROTATE_90))["quad"]
        self.assertIsNotNone(quad)
        turned = leaf.order(np.stack([TRUE[:, 1], 1 - TRUE[:, 0]], 1))
        self.assertLess(np.abs(quad - turned).max(), .02)

    def test_whole_desk_is_not_a_sheet(self):
        flat = Image.fromarray(np.random.default_rng(1).normal(200, 3, (800, 600, 3)).clip(0, 255).astype(np.uint8))
        self.assertIsNone(leaf.find(flat))

    @unittest.skipUnless(shutil.which("node"), "нет Node")
    def test_phone_sees_the_same(self):
        """Программа для телефона и сеть компьютера отвечают одинаково."""
        made = on_phone(list(CASES.values()))
        for (name, image), quad in zip(CASES.items(), made):
            self.assertIsNotNone(quad, name)
            self.assertLess(np.abs(np.array(quad) - leaf.look(image)["quad"]).max(), .002, name)


class Shell(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_empty_head_moves_the_window(self):
        from lovi.scan.desk import Desk
        with mock.patch.dict(os.environ, {"LOVI_DATA": tempfile.mkdtemp()}):
            canvas = Desk(None)
            self.addCleanup(canvas.session.close)
            canvas.resize(1100, 780)
            for y, mine in ((20, False), (300, True)):
                at = QPointF(550, y)
                event = QMouseEvent(QEvent.MouseButtonPress, at, at, Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
                event.accept()
                canvas.mousePressEvent(event)
                self.assertEqual(event.isAccepted(), mine)

    def test_leaving_shows_what_is_running(self):
        from lovi import leaving
        jobs = [(types.SimpleNamespace(key=n, name=f"Файл {n}", icon="convert", share=.4, info="2 из 5"), False) for n in range(2)]
        gone = []
        window = leaving.Leaving(lambda: list(jobs), lambda: gone.append(1))
        window.ask()
        self.assertIn("2 дела", window.note())
        window.grab()
        jobs.clear()
        window.poll()
        self.assertEqual(window.head(), "Всё доделано")
        window.out()
        self.assertEqual(gone, [1])


if __name__ == "__main__":
    unittest.main()
