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

from lovi.omr import edges, paper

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


class Edges(unittest.TestCase):
    def test_sheet_is_found_on_any_desk(self):
        for name, image in CASES.items():
            quad = edges.find(image, paper.find(paper.grey(image, 720)))
            self.assertIsNotNone(quad, name)
            self.assertLess(np.abs(quad - TRUE).max(), .04, name)

    def test_whole_desk_is_not_a_sheet(self):
        flat = Image.fromarray(np.random.default_rng(1).normal(200, 3, (800, 600, 3)).clip(0, 255).astype(np.uint8))
        self.assertIsNone(edges.find(flat, np.array([(0, 0), (.92, 0), (.9, 1), (0, 1)])))

    @unittest.skipUnless(shutil.which("node"), "нет Node")
    def test_phone_sees_the_same(self):
        with open(os.path.join(HERE, "..", "lovi", "omr", "camera.html"), encoding="utf-8") as file:
            source = re.search(r'id="eye">(.*?)</script>', file.read(), re.S)[1].replace('"use strict";', "")
        with tempfile.TemporaryDirectory() as folder:
            sizes = []
            for n, image in enumerate(CASES.values()):
                small = image.resize((180, 240), Image.BOX)
                sizes.append(small.size)
                with open(os.path.join(folder, f"{n}.bin"), "wb") as file:
                    file.write(small.convert("RGBA").tobytes())
            script = os.path.join(folder, "eye.js")
            with open(script, "w", encoding="utf-8") as file:
                file.write(source + f"\nconst fs = require('fs'), path = require('path');console.log(JSON.stringify({json.dumps(sizes)}"
                           ".map(([w, h], i) => { const see = () => look(new Uint8ClampedArray(fs.readFileSync(path.join(__dirname, i + '.bin'))), w, h);"
                           " held = null; see(); return see(); })))")
            made = subprocess.run(["node", script], capture_output=True, encoding="utf-8", timeout=60)
        for name, quad in zip(CASES, json.loads(made.stdout)):
            self.assertIsNotNone(quad, name)
            self.assertLess(np.abs(np.array(quad) - TRUE).max(), .045, name)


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
