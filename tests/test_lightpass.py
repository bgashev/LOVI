"""«Свет»: плитки стоят на месте, быстрые нажатия ничего не ломают."""
import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("LOVI_DATA", tempfile.mkdtemp())

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

APP = QApplication.instance() or QApplication([])

from lovi import toolbox  # noqa: E402


class Host(QWidget):
    settings = {}

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return mock.MagicMock()


class Light(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.object(toolbox, "reduced_motion", lambda: False)
        patch.start()
        self.addCleanup(patch.stop)
        self.host = Host()
        self.host.resize(1050, 760)
        self.box = toolbox.Toolbox(self.host)
        self.box.setGeometry(0, 0, 1050, 760)
        self.host.show()
        self.box.show()
        self.box.enter("video")
        QTest.qWait(900)

    def tearDown(self):
        self.host.close()

    def places(self):
        return [(c.key, c.pos() == c.home) for c in self.box.shown()]

    def test_tiles_never_move(self):
        self.box.enter("audio")
        self.assertTrue(self.box.light.isVisible())
        for _ in range(12):
            QTest.qWait(30)
            self.assertTrue(all(still for _, still in self.places()))
            if os.environ.get("LOVI_SHOTS") and .4 < self.box.light.share < .62:
                self.host.grab().save(os.path.join(os.environ["LOVI_SHOTS"], "light.png"))
        QTest.qWait(400)
        self.assertFalse(self.box.light.isVisible())
        self.assertFalse(any(c.veiled for c in self.box.cards))

    def test_quick_clicks(self):
        for key in ("audio", "photo", "video", "other", "photo", "photo"):
            self.box.enter(key)
            QTest.qWait(40)
        QTest.qWait(700)
        self.assertEqual(self.box.group, "photo")
        self.assertFalse(any(c.veiled for c in self.box.cards))
        inside = next(c[4] for c in toolbox.CATEGORIES if c[0] == "photo")
        self.assertEqual(sorted(c.key for c in self.box.cards if c.isVisible()), sorted(inside))

    def test_leaving_midway(self):
        self.box.enter("audio")
        QTest.qWait(60)
        self.box.home()
        QTest.qWait(700)
        self.assertFalse(self.box.light.isVisible())
        self.assertFalse(any(c.veiled for c in self.box.cards))


if __name__ == "__main__":
    unittest.main()
