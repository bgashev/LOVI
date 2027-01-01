"""Каждая анимация и каждый переход: в конце кадр стоит как обычный, по дороге выглядит иначе."""
import unittest

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication

from lovi.editor import anim

app = QApplication.instance() or QApplication([])


def source():
    image = QImage(160, 90, QImage.Format_ARGB32_Premultiplied)
    image.fill(QColor("#2E8BC0"))
    p = QPainter(image)
    p.fillRect(20, 10, 60, 50, QColor("#F2B134"))
    p.fillRect(100, 40, 40, 40, QColor("#D8315B"))
    p.end()
    return image


def shot(kind, v):
    out = QImage(160, 90, QImage.Format_ARGB32_Premultiplied)
    out.fill(Qt.black)
    p = QPainter(out)
    anim.draw(p, QRectF(0, 0, 160, 90), QRectF(0, 0, 160, 90), source(), kind, v)
    p.end()
    return out


def differs(a, b):
    """Доля точек, заметно отличающихся друг от друга."""
    spots = [(x, y) for x in range(2, 160, 4) for y in range(2, 90, 4)]
    return sum(abs(a.pixelColor(x, y).lightness() - b.pixelColor(x, y).lightness()) > 24 or abs(a.pixelColor(x, y).hue() - b.pixelColor(x, y).hue()) > 20 for x, y in spots) / len(spots)


class Moves(unittest.TestCase):
    def test_every_kind_arrives_and_moves(self):
        whole = shot("", 1.0)
        for kind in sorted({*anim.KEYS, *(k for k, _ in anim.JOINS if k)}):
            with self.subTest(kind):
                self.assertLess(differs(shot(kind, .995), whole), .12)
                self.assertGreater(max(differs(shot(kind, v), whole) for v in (.15, .3, .5)), .08)

    def test_no_name_repeats(self):
        for rows in (anim.KINDS, anim.JOINS):
            self.assertEqual(len({r[0] for r in rows}), len(rows))
            self.assertEqual(len({r[1] for r in rows}), len(rows))


if __name__ == "__main__":
    unittest.main()
