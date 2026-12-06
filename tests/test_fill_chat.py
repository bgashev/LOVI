import os
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image  # noqa: E402

from lovi.llm import skills  # noqa: E402


class FillChat(unittest.TestCase):
    def setUp(self):
        self.photo = os.path.join(tempfile.mkdtemp(), "a.png")
        Image.new("RGB", (40, 40), "white").save(self.photo)

    def test_phrases_open_fill(self):
        for text in ("залей область на фото", "открой заливку", "дорисуй фон здесь"):
            steps = skills.understand(text, [self.photo])
            self.assertEqual(steps[0][0], "fill_photo", text)

    def test_no_photo_no_fill(self):
        steps = skills.understand("открой заливку", [])
        self.assertFalse(steps and steps[0][0] == "fill_photo")

    def test_skill_registered(self):
        self.assertIn("fill_photo", list(skills.SKILLS))


if __name__ == "__main__":
    unittest.main()
