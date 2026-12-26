"""Диспетчер: что открыто и что делается, плавное появление и уход, закрытие, черновики и место в шапке."""
import os
import tempfile
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

from lovi import opened, taskdock  # noqa: E402

app = QApplication.instance() or QApplication([])


class Jobs(unittest.TestCase):
    """Дела в фоне без настоящего окна."""

    def setUp(self):
        self.host = QWidget()
        self.host.state = "home"
        self.host.resize(1100, 760)
        self.live, self.outcome, self.cancelled = [], "done", []
        self.dock = taskdock.TaskDock(self.host, lambda: list(self.live))
        self.dock.poll_timer.stop()

    def job(self, share=.3, seen=False):
        return taskdock.Job("a", "Видео", "loader", share, "2 МБ/с", lambda: self.cancelled.append(1), lambda: None, lambda: self.outcome), seen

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
        self.assertTrue(self.dock.strip.isVisibleTo(self.host))
        self.assertIn("в фоне", self.dock.strip.words)
        self.live = []
        self.dock.poll(105.0)
        self.assertEqual(self.dock.rows["a"].state, "done")
        self.assertIn("Готово", self.dock.strip.words)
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

    def test_cross_asks_first_then_cancels(self):
        self.live = [self.job()]
        self.dock.poll(time.monotonic() - 2)
        self.dock.poll()
        self.host.show()
        self.dock.toggle()
        self.dock.frames.stop()
        for turn in (0, 1):
            self.assertEqual(self.cancelled, [])                # первый щелчок только переспрашивает
            self.dock.grow = 1.0
            self.dock.grab()
            cross = next(box for box, action, _ in self.dock.hits if action == "shut")
            if turn:
                self.live, self.outcome = [], "stopped"
            QTest.mouseClick(self.dock, Qt.LeftButton, pos=QPointF(cross.center()).toPoint())
        self.assertEqual(self.cancelled, [1])
        self.assertFalse(self.dock.rows)


class Merge(unittest.TestCase):
    def entry(self, key):
        return taskdock.Entry(key, "tool", "timer", key, "")

    def test_leaving_melts_in_its_place(self):
        rows = taskdock.merge([], [self.entry(k) for k in "abc"], True)
        rows = taskdock.merge(rows, [self.entry(k) for k in "acd"])
        self.assertEqual([r.entry.key for r in rows], ["a", "b", "c", "d"])
        self.assertEqual([r.goal for r in rows], [1, 0, 1, 1])
        self.assertEqual([r.at for r in rows], [1, 1, 1, 0])    # d ещё проступает, b ещё виден
        rows[1].at = .4
        rows = taskdock.merge(rows, [self.entry(k) for k in "abcd"])
        self.assertEqual((rows[1].at, rows[1].goal), (.4, 1))   # передумали: возвращается с того же места
        self.assertEqual(len(taskdock.merge(rows, [], True)), 0)


class Tools(unittest.TestCase):
    def setUp(self):
        from lovi import ui
        self.ui = ui
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        for patch in (mock.patch.dict(os.environ, {"LOVI_DATA": folder.name}), mock.patch.object(taskdock, "reduced_motion", lambda: False)):
            patch.start()
            self.addCleanup(patch.stop)
        self.window = ui.Window()
        self.addCleanup(self.window.close)
        self.window.resize(1100, 760)
        self.window.show()
        self.window.open_start()
        self.window.skip_intro()
        self.window.set_section(ui.TOOLS)
        self.box, self.dock = self.window.tools, self.window.taskdock
        self.box.back(False)
        self.spin(.6)
        self.dock.kept.keys = []

    def spin(self, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            app.processEvents()
            time.sleep(.004)

    def visit(self, *keys):
        for key in keys:
            self.box.open(key)
            self.spin(.35)
            self.box.back(False)

    def entry(self, key):
        return next(e for e in self.dock.entries(time.monotonic()) if e.key == ("tool", key))

    def test_opened_appear_and_leave_smoothly(self):
        self.visit("timer", "disk")
        self.window.set_section(self.ui.COMPRESSOR)
        self.spin(.8)
        self.assertEqual(self.dock.kept.keys, ["timer", "disk", "compress"])
        self.assertEqual(self.dock.strip.width(), 2 * taskdock.PAD + taskdock.CHEV + 3 * taskdock.CELL)
        self.dock.toggle()
        self.spin(.5)
        old = self.box.pages["disk"]
        self.dock.shut(self.entry("disk"))
        sizes, tall = [], []
        for _ in range(60):
            self.spin(.01)
            sizes.append(self.dock.strip.width())
            tall.append(round(self.dock.body().height()))
        self.assertEqual((sizes, tall), (sorted(sizes, reverse=True), sorted(tall, reverse=True)))
        self.assertGreater(len(set(sizes)), 5)                  # сужалась, а не прыгнула
        self.assertGreater(len(set(tall)), 5)
        self.assertNotIn("disk", self.box.pages)                # экран разобран, память свободна
        self.box.open("disk")
        self.assertIsNot(self.box.page, old)

    def test_current_closes_and_spare_go_together(self):
        self.visit("timer", "metro")
        self.box.open("disk")
        self.spin(.4)
        self.assertEqual(self.dock.here, ("tool", "disk"))
        self.dock.toggle()
        self.assertEqual({e.key[1] for e in self.dock.spare()}, {"timer", "metro"})
        self.dock.shut_spare()
        self.assertEqual(self.dock.kept.keys, ["disk"])
        self.dock.shut(self.entry("disk"))
        self.assertIsNone(self.box.page)
        self.spin(.8)
        self.assertEqual(self.dock.kept.keys, [])
        self.assertEqual(self.dock.living, [])

    def test_busy_is_asked_and_stopped_before_it_goes(self):
        self.visit("disk")
        page = self.box.pages["disk"]
        page.work.start(lambda progress, cancelled: [time.sleep(.01) for _ in range(500) if not cancelled()])
        entry = self.entry("disk")
        self.assertTrue(entry.busy)
        self.assertNotIn(entry, self.dock.spare())
        self.dock.shut(entry)
        self.assertTrue(page.work.running)                      # пока только спросили
        self.assertEqual(self.dock.ask, entry.key)
        self.dock.shut(self.entry("disk"))
        self.assertNotIn("disk", self.dock.kept.keys)
        self.spin(1.0)
        self.assertNotIn("disk", self.box.pages)

    def test_everything_opens_and_closes_twice(self):
        for _ in range(2):
            for key in ("timer", "metro", "hotkey", "clicker", "widget", "tuner", "touchpad", "vector", "scanner", "lphoto"):
                self.box.open(key)
                self.spin(.12)
                self.assertIn(key, self.dock.kept.keys + [self.dock.kept.current()])
                self.dock.poll()
                self.dock.kept.close(key)
                self.spin(.05)
                self.assertNotIn(key, self.dock.kept.keys)
        self.assertIsNone(self.box.page)

    def test_rows_in_groups_and_window_by_the_row(self):
        """Текущий сверху, остальные под ним; под мышью рядом появляется экран инструмента и сам уходит."""
        self.visit("timer", "metro")
        self.box.open("disk")
        self.spin(.4)
        self.window.setFixedSize(1200, 760)
        self.dock.toggle()
        self.spin(.5)
        self.assertEqual([one.entry.name for one in self.dock.living if one.entry.sort == "title"], ["Сейчас", "Ещё открыто"])
        self.assertEqual(self.dock.living[1].entry.key, ("tool", "disk"))
        self.assertEqual(self.dock.high(self.dock.living[3]), self.dock.high(self.dock.living[1]))     # все строки — одинаковые ленты
        self.assertNotIn("Открыт", [one.entry.note for one in self.dock.living])
        self.dock.look_at(self.entry("timer"))
        self.spin(.8)
        self.assertEqual((self.dock.view[-1][0], self.dock.view_at), (("tool", "timer"), 1.0))
        self.assertFalse(self.dock.frames.isActive())           # приехало и стоит: кадры зря не идут
        self.dock.look_at(self.entry("metro"))
        self.spin(.6)
        self.assertEqual([one[0][1] for one in self.dock.view], ["metro"])
        self.dock.look_at(None)
        self.spin(.5)
        self.assertEqual((self.dock.view, self.dock.view_at), ([], 0.0))

    def test_memory_is_real(self):
        self.assertGreater(opened.memory(), 20 * 2 ** 20)


if __name__ == "__main__":
    unittest.main()
