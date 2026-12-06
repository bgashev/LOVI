import os
import tempfile
import unittest

from PIL import Image

from lovi.llm import skills


class PhotoWords(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.src = os.path.join(self.tmp, "a.jpg")
        Image.new("RGB", (60, 40), (60, 160, 70)).save(self.src)

    def test_phrases_route_to_skills(self):
        step = skills.understand("сделай фото теплее и подними тени", [self.src])[0]
        self.assertEqual(step[0], "photo_adjust")
        self.assertGreater(step[1]["te"], 0)
        self.assertGreater(step[1]["sh"], 0)
        step = skills.understand("сделай зелень сочнее", [self.src])[0]
        self.assertEqual((step[0], step[1]["band"]), ("photo_adjust", 3))
        step = skills.understand("наложи фильтр как в кино", [self.src])[0]
        self.assertEqual(step, ("photo_filter", {"filter": "наложи фильтр как в кино"}))

    def test_fill_and_questions_untouched(self):
        self.assertEqual(skills.understand("убери человека с фото", [self.src])[0][0] in
                         ("erase_object", "fill_photo"), True)
        self.assertEqual(skills.understand("как сделать теплее?", [self.src]), [])

    def test_adjust_runs_and_changes_picture(self):
        out = skills.photo_adjust([self.src], {"band": 3, "band_hue": 100, "te": 20},
                                  lambda *a: None, lambda: False, {"folder": self.tmp})
        self.assertTrue(os.path.isfile(out[0]))
        self.assertNotEqual(Image.open(out[0]).convert("RGB").getpixel((5, 5)), (60, 160, 70))

    def test_nothing_to_adjust(self):
        with self.assertRaises(Exception):
            skills.photo_adjust([self.src], {}, lambda *a: None, lambda: False, {"folder": self.tmp})

    def test_filter_by_description(self):
        self.assertIsNotNone(skills._filter_for("киношный вечер"))
        self.assertIsNone(skills._filter_for("абракадабра"))
