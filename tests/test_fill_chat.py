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


class PendulumSwing(unittest.TestCase):
    def test_swing_alternates_sides(self):
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication([])
        from lovi.metro.view import MetroView
        v = MetroView(False)
        v.player.position = lambda: (0, 0, 0, 0.0)
        first = v.swing()
        v.player.position = lambda: (1, 0, 0, 0.0)
        second = v.swing()
        self.assertGreater(first, 0.4)
        self.assertLess(second, -0.4)
        v.player.position = lambda: (0, 0, 0, 60 / v.engine.bpm)
        self.assertLess(v.swing(), -0.4)   # к следующей доле — на другой стороне

    def test_weight_drag_changes_bpm(self):
        from PySide6.QtCore import QPointF
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication([])
        from lovi.metro.view import MetroView
        v = MetroView(False)
        v.player.position = lambda: None
        v.pull(QPointF(100, 200), QPointF(100, 400), 200)    # высоко — медленнее
        slow = v.engine.bpm
        v.pull(QPointF(100, 350), QPointF(100, 400), 200)    # низко — быстрее
        self.assertLess(slow, v.engine.bpm)
