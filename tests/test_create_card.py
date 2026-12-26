"""Плашка «Создать»: в покое мерцает редко, под мышью рисует, спрятанная не тратит ни кадра."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QRectF
from PySide6.QtGui import QFontMetricsF, QImage, QPainter
from PySide6.QtWidgets import QApplication, QWidget

APP = QApplication.instance() or QApplication([])
from lovi.studio import face
from lovi.widget import create


class Card(unittest.TestCase):
    def setUp(self):
        self.host, self.on = QWidget(), False
        self.host.resize(400, 300)
        self.one = create.Sketch(self.host, lambda: QRectF(0, 0, 356, 262), lambda: self.on)

    def test_finishes_and_stops(self):
        self.one.step(.5, True)
        self.assertTrue(self.one.busy())
        for _ in range(200):
            self.one.step(.05, False)
        self.assertFalse(self.one.busy())                      # увели мышь: дорисовала и замерла на готовой вещи
        self.assertEqual((self.one.turn, self.one.t, self.one.hot), (1, 0.0, 0.0))

    def test_hidden_is_free(self):
        self.one.run(True)
        self.one.tick()
        self.assertEqual(self.one.timer.interval(), create.AWAY)      # окна не видно
        self.one.run(False)
        self.assertFalse(self.one.timer.isActive())

    def test_words_fit(self):
        for wide in (142, 152, 192):                           # самые узкие плашки персонажей
            room = wide - 14 - 2 * min(16, (wide - 14) / 9) - 9
            self.assertLess(max(QFontMetricsF(face(17, 800)).horizontalAdvance("Создать"), QFontMetricsF(face(13, 700)).horizontalAdvance("персонажа")), room - 12)

    def test_draws_every_thing(self):
        for kind, box in (("widget", QRectF(0, 0, 294, 262)), ("pet", QRectF(0, 0, 142, 178))):
            for n in range(3):
                for t in (0, .25, .5, .9):
                    shot = QImage(300, 270, QImage.Format_ARGB32_Premultiplied)
                    shot.fill(0)
                    p = QPainter(shot)
                    create.draw(p, box, kind, .5, n, t, 3.0)
                    self.assertEqual(p.opacity(), 1.0)
                    p.end()
                    self.assertGreater(shot.pixelColor(int(box.center().x()), int(box.bottom()) - 12).alpha(), 250)


if __name__ == "__main__":
    unittest.main()
