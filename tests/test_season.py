"""Сезонные оформления: сами включаются и выключаются по датам."""
import os
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from PySide6.QtCore import QRectF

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

    def test_input_field_is_solid(self):
        field = QRectF(100, 500, 760, 100)
        x, y, nx, ny = snow.push_out(field, 32, 400, 495, 12)
        self.assertEqual((x, y, nx, ny), (400, 488, 0, -1))
        self.assertIsNone(snow.push_out(field, 32, 400, 480, 12))


if __name__ == "__main__":
    unittest.main()
