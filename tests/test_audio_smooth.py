import time
import unittest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest
from tests.test_audiolab import Page as Base, spin


class Smooth(Base):
    def test_loop_clears(self):
        p = self.page
        p.loop, p.looping = (1.0, 2.0), True
        p.deselect()
        self.assertIsNone(p.loop)
        p.loop, p.looping = (1.0, 2.0), True
        QTest.mouseClick(p.timeline, Qt.LeftButton, Qt.NoModifier, QPointF(600, 30).toPoint())
        self.assertIsNone(p.loop)
        p.loop, p.looping = (1.0, 2.0), True
        QTest.mouseClick(p.timeline, Qt.LeftButton, Qt.NoModifier, QPointF(600, 300).toPoint())
        self.assertIsNone(p.loop)

    def test_baked_cache(self):
        line = self.page.timeline
        line.grab()
        self.assertTrue(line.baked)
        n = len(line.baked)
        line.grab()
        self.assertEqual(len(line.baked), n)

    def test_playhead_clock(self):
        p = self.page
        p.anchor(1.0)
        a = time.perf_counter()
        spin(.05)
        self.assertLess(time.perf_counter() - a, 1)


if __name__ == "__main__":
    unittest.main()


class Marks(Base):
    def test_marker_flow(self):
        p = self.page
        p.playhead = 1.5
        p.add_marker()
        p.add_marker()                       # дубль на том же месте не создаётся
        self.assertEqual(len(p.project.markers), 1)
        p.playhead = 0.0
        p.jump_marker(1)
        self.assertAlmostEqual(p.playhead, 1.5, 2)
        p.undo()
        self.assertEqual(len(p.project.markers), 0)
        p.redo()
        p.timeline.grab()
