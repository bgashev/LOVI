"""Плашка про предупреждение браузера: на каждый шаг есть картинка."""
import unittest

from lovi.phonecam import guide


class PhoneGuide(unittest.TestCase):
    def test_every_step_has_picture(self):
        for steps in guide.STEPS.values():
            self.assertEqual(len(steps), 4)
            for kind, title, note in steps:
                self.assertTrue(hasattr(guide.Shot, "draw_" + kind))
                self.assertTrue(title and note)


if __name__ == "__main__":
    unittest.main()
