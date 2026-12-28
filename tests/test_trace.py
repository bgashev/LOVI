"""Персонаж из картинки: обводка похожа на оригинал и проходит проверку описания."""
import os
import tempfile
import unittest

home = tempfile.mkdtemp()
os.environ.update(HOME=home, XDG_DATA_HOME=home, APPDATA=home, LOVI_DATA=os.path.join(home, "data"), QT_QPA_PLATFORM="offscreen")

import numpy as np
from PIL import Image, ImageDraw
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])
from lovi import toolwork
from lovi.pet import kin, trace


def drawing():
    image = Image.new("RGB", (600, 800), "white")
    d = ImageDraw.Draw(image)
    d.ellipse((150, 60, 450, 360), fill="#6BBF59", outline="#1E2A1E", width=10)
    for x in (240, 360):
        d.ellipse((x - 30, 170, x + 30, 230), fill="#1E2A1E")
    d.rectangle((270, 350, 330, 400), fill="#6BBF59")
    d.rounded_rectangle((180, 390, 420, 720), 60, fill="#E5484D", outline="#1E2A1E", width=10)
    d.rectangle((180, 540, 420, 580), fill="#FFD43B")
    path = os.path.join(home, "hero.png")
    image.save(path)
    return path


class Trace(unittest.TestCase):
    def test_looks_like_the_picture(self):
        path = drawing()
        data = kin.check(trace.from_picture(path))
        self.assertTrue(data["free"] and data["traced"])
        self.assertEqual(len(data["acts"]), 5)
        self.assertIn("head", [p["id"] for p in data["parts"]])          # шея нашлась: голова кивает сама
        self.assertEqual(kin.flaws(data), [])
        again = kin.check({k: v for k, v in data.items() if not k.startswith("_")})   # так он читается с диска
        self.assertEqual(trace.size(again)[:2], trace.size(data)[:2])
        source = trace.cut(toolwork.load_picture(path, 1600)[0])
        k = min(trace.TALL / source.height, trace.WIDE / source.width) * 8
        wide, high = round(source.width * k), round(source.height * k)
        want = np.asarray(source.resize((wide, high), Image.LANCZOS)).astype(float)
        made = QImage(wide, high, QImage.Format_RGBA8888)
        made.fill(0)
        p = QPainter(made)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.translate(wide / 2, high)
        p.scale(8, 8)
        for part in data["parts"]:
            for shape in part["draw"]:
                p.setBrush(QColor(shape["fill"]))
                p.drawPath(kin.outline(shape))
        p.end()
        got = np.frombuffer(made.constBits(), np.uint8).reshape(high, wide, 4).astype(float)
        a, b = want[..., 3] > 127, got[..., 3] > 127
        self.assertGreater((a & b).sum() / (a | b).sum(), .95)          # силуэт
        self.assertGreater((np.abs(want[..., :3] - got[..., :3]).max(axis=2)[a & b] < 40).mean(), .93)   # цвета на месте

    def test_nothing_to_find(self):
        path = os.path.join(home, "empty.png")
        Image.new("RGB", (200, 200), "white").save(path)
        with self.assertRaises(toolwork.Failed):
            trace.from_picture(path)


if __name__ == "__main__":
    unittest.main()
