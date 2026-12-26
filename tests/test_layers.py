"""«Слои»: лист проходит весь путь, долетает на своё место, а смахнутый с экрана не мешает."""
import sys
import time
import types
import unittest

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap
from PySide6.QtWidgets import QApplication

from lovi import layers

app = QApplication.instance() or QApplication(sys.argv[:1])


def leaf(stripes=True):
    image = QImage(420, 600, QImage.Format_RGB888)
    image.fill(QColor("white"))
    p = QPainter(image)
    for y in range(60, 540, 60):
        if stripes:
            p.fillRect(30, y, 360, 3, QColor("#222222"))
        for x in range(40, 380, 40):
            p.fillRect(x, y + 14, 14, 14, QColor("#222222"))
    p.fillRect(250, 487, 90, 7, QColor("#3050C8"))
    p.end()
    return types.SimpleNamespace(wide=image, id=1, stamp=1, state="done")


class Way(unittest.TestCase):
    def setUp(self):
        self.landed = []
        self.flow = layers.Flow(self.landed.append, lambda page: QRectF(700, 40, 50, 70))
        self.page = QPixmap(800, 600)

    def run_for(self, seconds, share=lambda page: None):
        seen, end = [], time.time() + 5
        while any(not one["set"] for one in self.flow.line) and time.time() < end:      # снимок готовят в стороне
            time.sleep(.005)
        for n in range(int(seconds * 30)):
            self.flow.step(1 / 30, share, lambda page: page.state == "done")
            if self.flow.now and self.flow.now["split"] and not self.flow.now["split"].ready:
                time.sleep(.01)
            p = QPainter(self.page)
            self.flow.paint(p, QRectF(0, 0, 640, 560), n / 30, (.3, -.2), 1 / 30)
            p.end()
            if self.flow.stage not in seen[-1:]:
                seen.append(self.flow.stage)
        return seen

    def test_whole_way(self):
        shot = leaf().wide
        one = leaf()
        self.flow.take(one, shot, [(.1, .1), (.9, .12), (.88, .9), (.08, .88)])
        self.assertEqual(self.run_for(9), ["fly", "fix", "read", "ok", ""])
        self.assertEqual(self.landed, [one])

    def test_waits_for_real_reading(self):
        one = leaf()
        one.state = "read"
        self.flow.take(one)
        self.run_for(7, lambda page: .4)
        self.assertEqual(self.flow.stage, "read")
        self.assertAlmostEqual(self.flow.now["share"], .4, delta=.02)

    def test_next_one_does_not_wait_long(self):
        a, b = leaf(), leaf()
        a.state = b.state = "read"
        self.flow.take(a)
        self.flow.take(b)
        self.run_for(3.6, lambda page: .1)
        self.assertEqual(self.flow.now["page"], a)
        self.run_for(2.4, lambda page: .1)
        self.assertEqual(self.landed, [a])                      # свет прошёл лист до конца, а не оборвался на десятой части
        self.assertTrue(self.flow.holds(b))

    def test_forget(self):
        one = leaf()
        self.flow.take(one)
        self.run_for(1)
        self.flow.forget(one)
        self.run_for(1)
        self.assertFalse(self.flow.busy or self.landed)

    def test_layers(self):
        split = layers.Split(leaf().wide)
        while not split.ready:
            time.sleep(.01)
        at = lambda image, x, y: image.pixelColor(round(x * image.width() / 420), round(y * image.height() / 600)).alpha()
        self.assertTrue(split.middle)
        self.assertTrue(at(split.lines, 200, 61) > 150 > at(split.lines, 47, 80))        # линейка на своём слое
        self.assertTrue(at(split.ink, 47, 80) > 150 > at(split.ink, 200, 61))            # чернила на своём
        self.assertTrue(at(split.own, 290, 490) > 100 > at(split.ink, 290, 490))         # печать отдельно
        self.assertGreater(len(split.rows), 5)


class Words(unittest.TestCase):
    def test_caption_draws_in_every_state(self):
        line, page = layers.Caption(), QPixmap(600, 100)
        for words, kind, share in (("Снимай", "idle", None), ("Принял", "fly", None), ("Читаю", "read", .37), ("Готово", "ok", None)):
            for n in range(20):
                p = QPainter(page)
                line.paint(p, QPointF(300, 40), n / 30, 1 / 30, words, kind, share, .5)
                p.end()
        self.assertGreater(line.tick, .9)


if __name__ == "__main__":
    unittest.main()
