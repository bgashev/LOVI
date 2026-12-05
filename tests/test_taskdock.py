"""Островок задач: появление, «Готово», отмена, задачи открытого экрана не показываются."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

from lovi import taskdock  # noqa: E402


class Dock(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.host = QWidget()
        self.host.state = "home"
        self.host.resize(1100, 760)
        self.live, self.outcome, self.cancelled = [], "done", []
        self.dock = taskdock.TaskDock(self.host, lambda: list(self.live))
        self.dock.poll_timer.stop()

    def job(self, share=.3, seen=False):
        return (taskdock.Job("a", "Видео", "loader", share, "2 МБ/с",
                             lambda: self.cancelled.append(1), lambda: None,
                             lambda: self.outcome), seen)

    def test_short_job_stays_quiet(self):
        self.live = [self.job()]
        self.dock.poll(100.0)
        self.assertFalse(self.dock.visible_rows(100.1))
        self.live = []
        self.dock.poll(100.4)
        self.assertFalse(self.dock.rows)

    def test_long_job_then_done(self):
        self.live = [self.job()]
        self.dock.poll(100.0)
        self.dock.poll(101.0)
        self.assertTrue(self.dock.isVisibleTo(self.host))
        self.assertIn("в фоне", self.dock.toast)
        self.live = []
        self.dock.poll(105.0)
        self.assertEqual(self.dock.rows["a"].state, "done")
        self.assertIn("Готово", self.dock.toast)
        self.dock.poll(105.0 + taskdock.LINGER + 1)
        self.assertFalse(self.dock.rows)

    def test_stopped_job_disappears(self):
        self.outcome = "stopped"
        self.live = [self.job()]
        self.dock.poll(100.0)
        self.dock.poll(101.0)
        self.live = []
        self.dock.poll(102.0)
        self.assertFalse(self.dock.rows)

    def test_open_screen_hides_its_task(self):
        self.live = [self.job(seen=True)]
        self.dock.poll(100.0)
        self.dock.poll(102.0)
        self.assertFalse(self.dock.visible_rows(102.0))

    def test_click_opens_and_cross_cancels(self):
        self.live = [self.job()]
        now = __import__("time").monotonic() - 2
        self.dock.poll(now)
        self.dock.poll()
        self.host.show()
        QTest.mouseClick(self.dock, Qt.LeftButton, pos=self.dock.body().center().toPoint())
        self.assertTrue(self.dock.opened)
        self.dock.grow = 1.0
        self.dock.place()
        self.dock.grab()
        cross = next(box for box, action, _ in self.dock.hits if action == "stop")
        self.live = []
        self.outcome = "stopped"
        QTest.mouseClick(self.dock, Qt.LeftButton, pos=QPointF(cross.center()).toPoint())
        self.assertEqual(self.cancelled, [1])
        self.assertFalse(self.dock.rows)


if __name__ == "__main__":
    unittest.main()
