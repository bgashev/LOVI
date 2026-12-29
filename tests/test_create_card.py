"""Плашка «Создать»: отзывается на мышь и замирает, спрятанная не тратит ни кадра, слова помещаются."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QRectF, Qt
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

    def test_answers_the_mouse_and_stops(self):
        self.on = True
        self.one.step(.05, True)
        self.assertTrue(self.one.busy())
        self.on = False
        for _ in range(100):
            self.one.step(.05, False)
        self.assertFalse(self.one.busy())
        self.assertEqual(self.one.hot, 0.0)

    def test_hidden_is_free(self):
        self.one.run(True)
        self.one.tick()
        self.assertEqual(self.one.timer.interval(), create.AWAY)      # окна не видно
        self.one.run(False)
        self.assertFalse(self.one.timer.isActive())

    def test_words_fit(self):
        for kind, (title, note) in create.WORDS.items():
            room = create.WIDE - 16 - 36 - 12 - 10
            self.assertLess(QFontMetricsF(face(15, 800)).horizontalAdvance(title), room, kind)
            self.assertLess(QFontMetricsF(face(11.5, 600)).horizontalAdvance(note), room, kind)

    def test_draws_both(self):
        box = QRectF(0, 0, create.WIDE, create.HIGH)
        for kind in create.WORDS:
            for hot in (0, .5, 1):
                shot = QImage(300, 100, QImage.Format_ARGB32_Premultiplied)
                shot.fill(Qt.transparent)
                p = QPainter(shot)
                create.draw(p, box, kind, hot)
                p.end()
                self.assertGreater(shot.pixelColor(int(box.center().x()), 6).alpha(), 250)


class Assembly(unittest.TestCase):
    def test_parts_fly_in_and_change_into_the_next_widget(self):
        from lovi.widget import assembly
        start, clock, rows = assembly.pose(0), assembly.pose(assembly.HOLD - .1), assembly.pose(2 * assembly.HOLD - .1)
        self.assertNotEqual(start[3], clock[3])                     # в начале детали ещё не на местах
        self.assertEqual((start[1], clock[1], clock[0], rows[0]), (0.0, 1.0, "14:28", ""))
        for n in range(40):
            label, shown, high, parts = assembly.pose(n * .37)
            self.assertEqual(len(parts), 5)
            self.assertTrue(120 < high < 200 and 0 <= shown <= 1)


if __name__ == "__main__":
    unittest.main()
