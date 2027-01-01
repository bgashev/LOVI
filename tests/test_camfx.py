"""Эффекты камеры: настройки, обработка кадра и путь «телефон → эффекты → окно и запись»."""
import unittest

from PIL import Image
from PySide6.QtWidgets import QApplication

from lovi.phonecam import effects

app = QApplication.instance() or QApplication([])


def frame():
    return effects.to_image(Image.new("RGB", (640, 360), (180, 150, 120)))


class Settings(unittest.TestCase):
    def test_clean(self):
        got = effects.clean({"skin": 500, "back": "moon", "follow": "yes", "mask": "ears", "tint": True})
        self.assertEqual((got["skin"], got["back"], got["follow"], got["mask"], got["tint"]),
                         (100, "none", False, "ears", 70))
        self.assertFalse(effects.active(effects.clean(None)))


class Frames(unittest.TestCase):
    def test_nothing_chosen_keeps_frame(self):
        image = frame()
        self.assertIs(effects.Effects().apply(image, effects.clean({})), image)

    def test_each_effect_keeps_size(self):
        work = effects.Effects()
        for chosen in ({"skin": 80}, {"young": 80}, {"back": "blur"}, {"back": "studio"}, {"back": "office"},
                       {"back": "sunset"}, {"color": "bw", "tint": 100}, {"light": 80}, {"follow": True},
                       {"mask": "crown"}):
            out = work.apply(frame(), effects.clean(chosen))
            self.assertEqual((out.width(), out.height()), (640, 360), chosen)

    def test_background_is_replaced(self):
        out = effects.Effects().apply(frame(), effects.clean({"back": "studio"}))
        self.assertLess(out.pixelColor(20, 340).lightness(), 60)       # человека в кадре нет: виден тёмный фон


if __name__ == "__main__":
    unittest.main()
