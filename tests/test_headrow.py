"""Шапка: соседи расступаются плавно и не наезжают друг на друга в конце пути."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

from lovi import headrow  # noqa: E402


class HeadRowTest(unittest.TestCase):
    def test_neighbours_give_way_and_close_up(self):
        app = QApplication.instance() or QApplication([])
        window = QWidget()
        window.resize(600, 100)
        a, b, c = (QWidget(window) for _ in range(3))
        for item in (a, b, c):
            item.setFixedSize(34, 34)
        row = headrow.HeadRow(window)
        for item, gap in ((a, 0), (b, 6), (c, 8)):
            row.add(item, gap)
        row.place(500)
        row.want(a, True)
        row.want(c, True)      # окно ещё не показано: всё встаёт сразу
        window.show()
        self.assertEqual((a.x(), c.x()), (466, 424))
        still, headrow.reduced_motion = headrow.reduced_motion, lambda: False
        try:
            for on, end in ((True, 384), (False, 424)):
                row.want(b, on)
                seen = []
                while row.timer.isActive():
                    app.processEvents()
                    seen.append(c.x())
                self.assertEqual(c.x(), end)
                self.assertGreater(len(set(seen)), 4)          # ехал, а не прыгнул
                self.assertEqual(seen, sorted(seen, reverse=on))
                self.assertEqual(b.isHidden(), not on)
                if on:
                    self.assertEqual(b.x(), 426)
                    self.assertFalse(row.slots[b].fade.isEnabled())
        finally:
            headrow.reduced_motion = still


if __name__ == "__main__":
    unittest.main()
