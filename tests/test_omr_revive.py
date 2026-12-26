"""Испорченный лист: сеть отделяет печать от карандаша и пятен, а хорошие листы не трогает никто."""
import unittest
from types import SimpleNamespace
from unittest import mock

import numpy as np
from PIL import Image, ImageDraw

from lovi import toolwork
from lovi.omr import reading, revive, session


def result(sure, name):
    return {"bars": [((0, 0, 1, 1), sure)] * 4, "name": name}


class Revive(unittest.TestCase):
    def sheet(self):
        clean = Image.new("RGB", (1200, 1600), (238, 226, 200))
        draw = ImageDraw.Draw(clean)
        for top in range(200, 1500, 220):
            for line in range(5):
                draw.line((100, top + line * 16, 1100, top + line * 16), (30, 28, 30), 2)
            for x in range(200, 1050, 90):
                draw.ellipse((x, top + 24, x + 22, top + 41), (25, 25, 28))
        return clean

    def test_print_stays_and_pencil_goes(self):
        page = self.sheet()
        draw = ImageDraw.Draw(page, "RGBA")
        draw.line((150, 150, 1000, 1450), (90, 90, 160, 120), 7)                 # росчерк синей ручкой через весь лист
        made = revive.print_of(page)
        self.assertEqual(max(made.size), revive.LONG)
        k, data = made.width / 1200, np.asarray(made)
        at = lambda x, y: int(data[int(y * k) - 1:int(y * k) + 2, int(x * k) - 1:int(x * k) + 2].min())
        self.assertLess(at(211, 232), 110)                                       # головка ноты на месте
        self.assertGreater(int(data[int(180 * k), int(168 * k):int(174 * k)].min()), 120)          # а росчерк между станами пропал
        self.assertIsNone(revive.print_of(page, lambda: True))

    def test_only_doubtful_pages_are_read_twice(self):
        page = SimpleNamespace(clean="как есть", flat=self.sheet())

        def read(first, second):
            asked = []

            def fake(image, *_):
                asked.append(image)
                got = first if image == "как есть" else second
                if isinstance(got, Exception):
                    raise got
                return got
            with mock.patch.object(reading, "page", fake), mock.patch.object(revive, "print_of", lambda *_: "печать"):
                return session.Session.decipher(page, lambda *_: None, lambda: False)["name"], len(asked)
        self.assertEqual(read(result(.97, "лист"), None), ("лист", 1))
        self.assertEqual(read(result(.50, "лист"), result(.72, "печать")), ("печать", 2))
        self.assertEqual(read(result(.73, "лист"), result(.68, "печать")), ("лист", 2))
        self.assertEqual(read(toolwork.Failed("нот нет"), result(.6, "печать")), ("печать", 2))
        self.assertEqual(read(result(.50, "лист"), RuntimeError()), ("лист", 2))
        with self.assertRaises(toolwork.Failed):
            read(toolwork.Failed("нот нет"), toolwork.Failed("и тут нет"))


if __name__ == "__main__":
    unittest.main()
