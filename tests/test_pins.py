"""Шторка выбора нижних кнопок."""
import sys
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

from lovi import pinsheet  # noqa: E402
from lovi.island import SHORT, Island  # noqa: E402
from lovi.toolbox import SECTIONS, TOOLS  # noqa: E402


class Pins(unittest.TestCase):
    def test_every_tool_has_one_place(self):
        keys = [k for _, group in pinsheet.GROUPS for k in group]
        self.assertEqual(len(keys), len(set(keys)))
        want = {t[0] for t in (*SECTIONS, *TOOLS)}
        self.assertEqual(set(keys), want - {"dock"} if sys.platform == "darwin" else want)       # на Mac нашего Dock нет
        self.assertTrue(set(keys) <= set(SHORT))
        self.assertTrue(all(len(group) <= 7 for _, group in pinsheet.GROUPS))

class Drag(unittest.TestCase):
    def test_pins_swap_while_choosing(self):
        app = QApplication.instance() or QApplication([])
        host = QWidget()
        host.resize(900, 640)
        island = Island(host)
        island.place(900, 640, 1.0)
        seen = []
        island.reordered.connect(seen.append)
        island.set_editing(True)
        island.spread.snap(1)
        island.fit()
        start = island.item_rect(0).center()
        end = QPointF(island.item_rect(2).right(), start.y())
        QTest.mousePress(island, Qt.LeftButton, Qt.NoModifier, start.toPoint())
        island.carry(end.x())
        QTest.mouseRelease(island, Qt.LeftButton, Qt.NoModifier, end.toPoint())
        self.assertEqual(seen, [["convert", "compress", "loader"]])
        self.assertIsNone(island.drag)
        island.set_editing(False)
        self.assertFalse(island.movable(0))  # вне выбора клик остаётся кликом
        app.processEvents()


if __name__ == "__main__":
    unittest.main()
