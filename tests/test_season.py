"""Сезонные оформления: сами включаются и выключаются по датам."""
import math
import os
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from PySide6.QtCore import QPointF, QRectF

from lovi import snow, snowman, store


class Winter(unittest.TestCase):
    def test_window_is_inclusive_and_crosses_new_year(self):
        with mock.patch.dict(os.environ, {"LOVI_SEASON": ""}):
            for day, on in ((date(2026, 11, 30), False), (date(2026, 12, 1), True), (date(2026, 12, 31), True),
                            (date(2027, 1, 1), True), (date(2027, 2, 15), True), (date(2027, 2, 16), False),
                            (date(2027, 7, 1), False)):
                self.assertEqual(snow.season("winter", day), on, day)

    def test_garland_hangs_over_new_year_only_inside_winter(self):
        with mock.patch.dict(os.environ, {"LOVI_SEASON": ""}):
            for day, on in ((date(2026, 12, 29), False), (date(2026, 12, 30), True), (date(2027, 1, 3), True),
                            (date(2027, 1, 4), False)):
                self.assertEqual(snow.season("garland", day), on, day)
                if on:
                    self.assertTrue(snow.season("winter", day), day)


class Snowman(unittest.TestCase):
    def test_he_first_then_she_dressed_and_remembered(self):
        man = snowman.Man.build([18, 14, 11], .3)
        low, mid, head = man.r
        self.assertTrue(low > mid > head)
        man.offer(760)
        bucket = next(p for p in man.parts if p["kind"] == "bucket")
        self.assertFalse(man.attach(bucket, man.centres()[0]))       # ведро — только на голову
        self.assertTrue(man.attach(bucket, man.centres()[2]))
        nose = next(p for p in man.parts if p["kind"] == "carrot")
        self.assertTrue(man.attach(nose, man.centres()[0]))          # морковка — куда угодно
        her = snowman.Man.build([17, 13, 10], .6, girl=True)
        her.offer(760)
        self.assertEqual(her.parts[0]["kind"], "muffs")
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(store, "data_dir", return_value=Path(folder)):
            snowman.save([man, her])
            again = snowman.load()
            self.assertEqual([(m.r, m.parts, m.girl) for m in again], [(m.r, m.parts, m.girl) for m in (man, her)])
            store._write(snowman.FILE, {"r": [21, 16, 12], "at": .5, "parts": []})     # файл из 3.167
            self.assertEqual([(m.girl, m.floor) for m in snowman.load()], [(False, "field")])
            snowman.save([])
            self.assertEqual(snowman.load(), [])

    def test_holding_hands_never_grows_a_third_arm(self):
        man = snowman.Man.build([18, 14, 11], .3)
        man.offer(760)
        sticks = [p for p in man.parts if p["kind"] == "stick"]
        for part, x in zip(sticks, (-1, -1)):                        # обе ветки слева
            self.assertTrue(man.attach(part, man.centres()[1] + QPointF(x * man.r[1] * .8, 0)))
        right = man.shown(1)                                          # пара справа: одна в руке, вторая слева
        self.assertEqual(len(right), 1)
        self.assertLess(math.cos(right[0][1]["angle"]), 0)
        left = man.shown(-1)                                          # пара слева: вторая переехала направо
        self.assertEqual(len(left), 1)
        self.assertGreater(math.cos(left[0][1]["angle"]), 0)
        self.assertGreater(left[0][1]["dx"], 0)
        self.assertEqual([real for real, _ in man.shown(0)], sticks)  # расцепились — как воткнули
        self.assertLess(math.cos(sticks[0]["angle"]), 0)
        seen = left[0][1]
        tip = man.anchor(seen) + QPointF(math.cos(seen["angle"]), math.sin(seen["angle"])) * 15
        self.assertIs(man.part_at(tip, -1), left[0][0])               # берётся там, где нарисована

    def test_one_nose_and_two_arms(self):
        man, other = snowman.Man.build([18, 14, 11], .3), snowman.Man.build([17, 13, 10], .6)
        for each in (man, other):
            each.offer(760)
        spare = [p for p in other.parts if p["kind"] in ("carrot", "stick")]
        for part in [p for p in man.parts if p["kind"] in ("carrot", "stick")]:
            self.assertTrue(man.attach(part, man.centres()[1]))
        for part in spare:                                            # чужие запасные уже не воткнуть
            self.assertFalse(man.attach(part, man.centres()[1]))
        man.parts += [dict(p, on=1) for p in spare]                   # старое сохранение с лишним
        saved = snowman.read(man.data())
        kinds = [p["kind"] for p in saved.parts if p["on"] is not None]
        self.assertEqual((kinds.count("carrot"), kinds.count("stick")), (1, 2))

    def test_input_field_is_solid(self):
        field = QRectF(100, 500, 760, 100)
        x, y, nx, ny = snow.push_out(field, 32, 400, 495, 12)
        self.assertEqual((x, y, nx, ny), (400, 488, 0, -1))
        self.assertIsNone(snow.push_out(field, 32, 400, 480, 12))


class Balls(unittest.TestCase):
    def drift(self):
        from PySide6.QtWidgets import QApplication, QWidget

        class Dock(QWidget):
            radius = 32

        self.app = QApplication.instance() or QApplication([])
        self.win = QWidget()
        self.win.resize(900, 420)
        dock = Dock(self.win)
        dock.setGeometry(70, 260, 760, 120)
        with mock.patch.dict(os.environ, {"LOVI_SEASON": "1"}), mock.patch.object(snowman, "load", return_value=[]):
            drift = snow.Drift(self.win, dock, self.win)
            self.win.show()
            drift.place()
        return drift

    def test_two_stacks_and_the_spare_ball_pops(self):
        with mock.patch.dict(os.environ, {"LOVI_SEASON": "1"}):
            drift = self.drift()
            drift.rest(200, 14, 0)
            drift.rest(360, 14, 0)
            for x in (200, 360):                                  # по шару на каждый: 2 и 2, без телепорта
                target = drift.stack_target(QPointF(x, snow.HEAD - 34), 12)
                drift.put_on(target[1], 12, 0)
            self.assertEqual([len(t["balls"]) for t in drift.towers], [2, 2])
            self.assertEqual([round(t["at"] * drift.wide()) for t in drift.towers], [200, 360])
            drift.towers.clear()
            drift.rest(150, 14, 0)
            self.assertIsNone(drift.stack_spot(QPointF(150, snow.HEAD - 80), 12))   # издалека не магнитится
            for x in (300, 450, 600):
                drift.rest(x, 12, 0)
            self.assertEqual((len(drift.resting), len(drift.popping)), (snow.LYING, 1))


if __name__ == "__main__":
    unittest.main()
