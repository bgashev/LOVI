"""QR для телефона: один мягкий рисунок везде, и камера его читает даже мелким и смазанным."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import numpy as np
import segno
import zxingcpp
from PIL import Image, ImageFilter
from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])
from lovi import softcode


class Reads(unittest.TestCase):
    def test_camera_reads(self):
        for words in ("https://192.168.100.123:54321/AbCdEf_12-xY/", "https://lovi.voob.kz/phone/#" + "Ab3_" * 22):
            matrix = [[bool(v) for v in row] for row in segno.make(words, error="m", micro=False).matrix]
            for side, blur in ((128, 0), (180, .8), (236, 1.4), (472, 3)):
                image = QImage(side + 80, side + 80, QImage.Format_RGB888)
                image.fill(QColor("#171513"))                         # тёмное окно вокруг: поля хватает
                p = QPainter(image)
                softcode.plate(p, QRectF(40, 40, side, side), matrix)
                p.end()
                if os.environ.get("SHOT") and side == 472:
                    image.save(os.environ["SHOT"] + f"code{len(words)}.png")
                data = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.bytesPerLine())[:, :image.width() * 3].reshape(image.height(), image.width(), 3)
                shot = Image.fromarray(data.copy()).filter(ImageFilter.GaussianBlur(blur)).rotate(4, Image.BICUBIC, fillcolor=(23, 21, 19))
                found = zxingcpp.read_barcodes(np.asarray(shot))
                self.assertEqual([f.text for f in found], [words], (side, blur, len(matrix)))


if __name__ == "__main__":
    unittest.main()
