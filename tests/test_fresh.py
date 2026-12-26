"""«NEW» на новых инструментах: стоит, пока не открыли, и второй раз не возвращается."""
import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("LOVI_DATA", tempfile.mkdtemp())

from PySide6.QtWidgets import QApplication, QWidget

APP = QApplication.instance() or QApplication([])

from lovi import toolbox  # noqa: E402


class Host(QWidget):
    def __init__(self, settings):
        super().__init__()
        self.settings = settings

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return mock.MagicMock()


class Fresh(unittest.TestCase):
    def fresh(self, box):
        return {card.key for card in box.cards if card.fresh}

    def test_new_until_opened(self):
        settings = {}
        box = toolbox.Toolbox(Host(settings))
        self.assertEqual(self.fresh(box), set(toolbox.FRESH))
        with mock.patch.object(toolbox.appstore, "save_settings") as save:
            box.meet("widget")
            box.meet("widget")
            box.meet("qr")
        self.assertEqual(save.call_count, 1)
        left = set(toolbox.FRESH) - {"widget"}
        self.assertEqual(self.fresh(box), left)
        self.assertEqual(self.fresh(toolbox.Toolbox(Host(settings))), left)

    def test_badge_stays_inside_and_off_the_pin(self):
        box = toolbox.Toolbox(Host({}))
        card = next(c for c in box.cards if c.key == "widget")
        card.resize(230, 66)
        badge = card.fresh_rect()
        self.assertTrue(card.rect().contains(badge.toAlignedRect()))
        self.assertFalse(badge.intersects(card.pin_rect()))
        self.assertTrue(card.rect().contains(card.pin_rect().toAlignedRect()))
        card.grab()


if __name__ == "__main__":
    unittest.main()
