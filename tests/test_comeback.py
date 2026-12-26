"""Файл держат над значком LOVI в панели задач: окно выходит вперёд, но только тогда."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication, QWidget

from lovi import comeback

app = QApplication.instance() or QApplication([])


class Hand:
    """Мышь и панель задач понарошку: панель ниже 1000, наша кнопка от 200 до 250."""
    def __init__(self):
        self.down, self.x, self.y = False, 500, 500

    pressed = lambda self: self.down
    hand = lambda self: (self.x, self.y)
    on_tray = lambda self, x, y: y > 1000
    ours = lambda self, x, y, title: 200 <= x <= 250


class Over(unittest.TestCase):
    def setUp(self):
        self.window, self.hand, self.told, self.now, self.state = QWidget(), Hand(), [], 0.0, {}
        self.window.setWindowTitle("LOVI Studio")
        self.one = comeback.Comeback(self.window, self.hand)
        self.one.wanted.connect(lambda: self.told.append(1))

    def go(self, seconds, **more):
        self.hand.__dict__.update(more)
        end = self.now + seconds
        while self.now < end:
            self.now += self.one.look(self.state, self.now)

    def test_file_held_over_our_button(self):
        self.go(.3, down=True)
        self.go(.2, x=220, y=1040)
        self.assertFalse(self.told)                    # ещё едет мимо
        self.go(2)
        self.assertEqual(len(self.told), 1)            # один раз, сколько ни держи
        self.assertTrue(self.window.isVisible())
        self.go(.3, down=False)
        self.go(.3, down=True, x=500, y=500)
        self.go(1, x=220, y=1040)
        self.assertEqual(len(self.told), 2)

    def test_other_ways_do_nothing(self):
        self.go(1, down=True, x=220, y=1040)           # нажали на саму кнопку
        self.go(.2, down=False)
        self.go(.2, down=True, x=500, y=500)
        self.go(2, x=600, y=1040)                      # над чужой кнопкой
        self.go(.2, down=False)
        self.go(2, x=220, y=1040)                      # просто навели мышь
        self.assertFalse(self.told)

    def test_from_neighbour_to_ours(self):
        self.go(.2, down=True)
        self.go(1, x=600, y=1040)
        self.go(1, x=220)
        self.assertEqual(len(self.told), 1)


if __name__ == "__main__":
    unittest.main()
