"""Сезонные оформления: сами включаются и выключаются по датам."""
import os
import unittest
from datetime import date
from unittest import mock

from lovi import snow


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


if __name__ == "__main__":
    unittest.main()
