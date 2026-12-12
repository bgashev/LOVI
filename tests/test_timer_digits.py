import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from lovi.timer import dial  # noqa: E402

APP = QApplication.instance() or QApplication([])


class Digits(unittest.TestCase):
    def view(self):
        v = dial.TimerView(None)
        v.resize(1040, 560)
        return v

    def test_nudge_changes_minutes_and_hours(self):
        v = self.view()
        v.timer.set_minutes(45)
        v.nudge(60)
        self.assertEqual(v.timer.minutes, 105)
        v.nudge(-5)
        self.assertEqual(v.timer.minutes, 100)
        v.nudge(-600)
        self.assertEqual(v.timer.minutes, 1)

    def test_limit_five_hours(self):
        v = self.view()
        v.timer.set_minutes(290)
        v.nudge(60)
        self.assertEqual(v.timer.minutes, 300)

    def test_draws_without_error(self):
        v = self.view()
        v.grab()
        v.timer.set_when("after")
        v.grab()

    def test_arrows_exist_only_when_editable(self):
        v = self.view()
        v.timer.set_when("in")
        v.grab()
        self.assertGreaterEqual(len(v.hits), 6)


if __name__ == "__main__":
    unittest.main()
