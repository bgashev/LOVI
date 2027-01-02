"""Эффекты видеокарты в Cut, безопасные зоны и ожидание музыки. Где видеокарты нет, проверяем, что всё обходится без неё."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QCoreApplication, QRectF, Qt

QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])
from lovi.editor import anim, fx, zones
from lovi.editor.model import Clip

BOX = QRectF(0, 0, 192, 108)


def plain(colour):
    image = QImage(192, 108, QImage.Format_ARGB32_Premultiplied)
    image.fill(QColor(colour))
    p = QPainter(image)
    p.fillRect(40, 20, 60, 50, QColor("#F2B134"))
    p.end()
    return image


def near(a, b):
    spots = [(x, y) for x in range(4, 188, 12) for y in range(4, 104, 12)]
    return sum(max(abs(p - q) for p, q in zip(a.pixelColor(*s).getRgb(), b.pixelColor(*s).getRgb())) < 40 for s in spots) / len(spots)


class Table(unittest.TestCase):
    def test_every_effect_is_described(self):
        groups = {"inn", *(g for g, _ in fx.GROUPS), *(g for g, _ in fx.STYLES)}
        for key, (group, name, gone, seconds, still, shutter, times, shader) in fx.SET.items():
            with self.subTest(key):
                self.assertIn(group, groups)
                self.assertTrue(name and "vec3 fx(vec2 u,float p)" in shader)
                self.assertTrue(.3 <= seconds <= 3 and 0 < still < 1 and times >= 1 and shutter >= 0)
                self.assertEqual(bool(gone), group == "inn")
        names = [row[1] for row in fx.SET.values() if row[0].startswith("s_")]
        self.assertEqual(len(names), len(set(names)))
        self.assertGreaterEqual(len(names), 30)


class Card(unittest.TestCase):
    def setUp(self):
        if not fx.build("gl_whip"):
            self.skipTest("нет видеокарты")

    def test_all_shaders_build(self):
        self.assertEqual([key for key in fx.SET if not fx.build(key)], [])

    def test_joins_go_from_old_to_new(self):
        old, new = plain("#205080"), plain("#803050")
        for group, _ in fx.GROUPS:
            for key, _ in fx.joins(group):
                with self.subTest(key):
                    for p, like in ((0.0, old), (1.0, new)):        # начало и конец: без рывка на стыке
                        out = old.copy()
                        q = QPainter(out)
                        self.assertTrue(fx.draw(q, BOX, key, p, lambda s: s.drawImage(BOX, new), old))
                        q.end()
                        self.assertGreater(near(out, like), .9)

    def test_entrances_start_empty_and_end_whole(self):
        ground, clip = plain("#606060"), plain("#803050")
        for key, _, _ in fx.kinds():
            with self.subTest(key):
                out = ground.copy()
                q = QPainter(out)
                self.assertTrue(fx.draw(q, BOX, key, 1.0, lambda s: s.drawImage(BOX, clip)))
                q.end()
                self.assertGreater(near(out, clip), .85)

    def test_style_keeps_holes(self):
        image = plain("#803050")
        p = QPainter(image)
        p.setCompositionMode(QPainter.CompositionMode_Clear)
        p.fillRect(120, 0, 72, 108, Qt.black)
        p.end()
        done = fx.look(image, "s_winter", 1.0)
        self.assertEqual((done.size(), done.pixelColor(160, 50).alpha(), done.pixelColor(10, 50).alpha()), (image.size(), 0, 255))
        self.assertIs(fx.look(image, "s_winter", 1.0, 0.0), image)


class Without(unittest.TestCase):
    def test_no_card_is_not_the_end(self):
        """Видеокарты нет: переход растворяется, стиль оставляет кадр как есть."""
        was, fx._broken = fx._broken, True
        self.addCleanup(setattr, fx, "_broken", was)
        old, new = plain("#205080"), plain("#803050")
        clip = Clip(id=1, path="", kind="image", track="main", start=0, dur=2, src=0, length=2, join="gl_portal", fx="s_love")
        out = old.copy()
        p = QPainter(out)
        anim.enter(p, BOX, BOX, new, clip, 1.0, 1.0, .5, .25, before=old)
        p.end()
        middle = out.pixelColor(150, 90)
        self.assertTrue(QColor("#205080").red() < middle.red() < QColor("#803050").red())


class Zones(unittest.TestCase):
    def test_choice_survives_rubbish(self):
        self.assertEqual(zones.clean(None), zones.DEFAULT)
        self.assertEqual(zones.clean({"app": "x", "power": 900}), {"app": "insta", "power": 100})

    def test_each_app_is_drawn_and_power_fades(self):
        box, seen = QRectF(0, 0, 270, 480), []
        for app_, _, _ in zones.APPS:
            self.assertTrue(box.contains(zones.safe(box, app_)))
            for power in (1.0, .2):
                image = QImage(270, 480, QImage.Format_ARGB32_Premultiplied)
                image.fill(QColor("#806040"))
                p = QPainter(image)
                zones.paint(p, box, (1080, 1920), app_, power)
                p.end()
                seen.append(sum(abs(image.pixelColor(x, y).lightness() - QColor("#806040").lightness()) for x in range(0, 270, 3) for y in range(0, 480, 3)))
            self.assertGreater(seen[-2], seen[-1] * 2)
        self.assertEqual(len(set(seen)), len(seen))


if __name__ == "__main__":
    unittest.main()
