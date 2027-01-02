"""Вход в Windows по лицу: жесты при записи, картинка плитки и строки помощника (без камеры и Windows)."""
import base64
import time
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import unittest
from unittest import mock

import numpy as np
from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication

from lovi.lock.liveness import LEFT_EYE, RIGHT_EYE
from lovi.signin import gestures, helper, setup

app = QApplication.instance() or QApplication([])


def face(right=.3, left=.3, mouth=.05):
    points = np.zeros((468, 2), np.float32)
    for (a, b, top, low), openness, x in ((RIGHT_EYE, right, 100), (LEFT_EYE, left, 200)):
        points[a], points[b] = (x, 100), (x + 40, 100)
        points[top], points[low] = (x + 20, 100 - 20 * openness), (x + 20, 100 + 20 * openness)
    top, low, a, b = gestures.MOUTH
    points[a], points[b] = (140, 200), (200, 200)
    points[top], points[low] = (170, 200 - 30 * mouth), (170, 200 + 30 * mouth)
    return points


class Steps(unittest.TestCase):
    def play(self, steps, points, times=1):
        for _ in range(times):
            stage = steps.update(points)
        return stage

    def test_blink_then_mouth(self):
        for closed in (face(.05, .05), face(.05, .3)):          # двумя глазами и одним
            steps = gestures.Steps()
            self.play(steps, face(), 10)
            self.assertEqual(self.play(steps, closed), "blink")
            self.assertEqual(self.play(steps, face()), "mouth")
            self.assertEqual(self.play(steps, face(mouth=.6)), "mouth")     # рот сразу открыт — не считается
            self.play(steps, face())
            self.assertEqual(self.play(steps, face(mouth=.6)), "done")


class Eye(QObject):
    seen, broke = Signal(object), Signal(str)
    preview = shot = None

    def verify(self, known, views, strict=None):
        pass

    def stop(self):
        pass


class Helper(unittest.TestCase):
    def watch(self):
        rows = []
        record = {"user": "PC\\Влад", "password": "пар оль", "owner": [0.0], "views": []}
        return helper.Watch(record, Eye(), rows.append, lambda: None), rows

    def wait(self, rows, start):
        """Ответ уходит после короткой анимации финала: ждём его."""
        from PySide6.QtCore import QCoreApplication
        app = QCoreApplication.instance() or QCoreApplication([])
        stop = time.monotonic() + 5
        while not any(r.startswith(start) for r in rows) and time.monotonic() < stop:
            app.processEvents()
            time.sleep(.01)

    def test_tile_size(self):
        image = helper.tile(None, "find", 0)
        self.assertEqual(len(bytes(image.constBits())), helper.SIDE * helper.SIDE * 4)

    def test_password_leaves_only_on_success(self):
        with mock.patch.object(helper.store, "count") as count:
            watch, rows = self.watch()
            watch.seen({"check": {"stage": "act", "hint": "", "reason": ""}})
            self.assertFalse([r for r in rows if r.startswith("OK")])
            watch.seen({"check": {"stage": "done", "hint": "", "reason": ""}})
            self.wait(rows, "OK ")
            ok = [r for r in rows if r.startswith("OK ")][0].split()
            self.assertEqual([base64.b64decode(v).decode() for v in ok[1:]], ["Влад", "PC", "пар оль"])
            count.assert_called_with(False)

    def test_stranger_counts_and_says_no(self):
        with mock.patch.object(helper.store, "count") as count:
            watch, rows = self.watch()
            watch.seen({"check": {"stage": "failed", "hint": "", "reason": "stranger"}})
            self.wait(rows, "NO ")
            self.assertTrue(rows[-1].startswith("NO "))
            self.assertFalse([r for r in rows if r.startswith("OK")])
            count.assert_called_with(True)

    def test_off_file_removes_only_our_keys(self):
        text = setup.off_text()
        self.assertEqual(text.count("[-HKEY_LOCAL_MACHINE"), 2)
        self.assertEqual(text.count(setup.CLSID), 2)


if __name__ == "__main__":
    unittest.main()


def test_lock_settings_open_on_windows(tmp_path, monkeypatch):
    """Раздел «Блокировка» с карточкой входа в Windows строится (ветка только для Windows)."""
    import types

    from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

    from lovi.lock import prefs

    monkeypatch.setenv("LOVI_DATA", str(tmp_path))
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(prefs, "sys", types.SimpleNamespace(platform="win32"))
    window = QWidget()
    page = QWidget()
    section = prefs.Section(window, QVBoxLayout(page))
    assert section.signin is not None and app is not None


def test_easy_blink_without_bulging_eyes():
    def frame(k):
        points = np.zeros((468, 2))
        for a, b, top, low in (gestures.RIGHT_EYE, gestures.LEFT_EYE):
            points[a], points[b] = (0, 0), (36, 0)
            points[top], points[low] = (18, -6 * k), (18, 6 * k)
        return points
    steps = gestures.Steps()
    for k in [1.4] * 3 + [1.0] * 20 + [.65, .7, .97]:
        steps.update(frame(k))
    assert steps.stage == "mouth"


def test_old_copy_on_the_windows_screen_is_noticed(monkeypatch):
    import sys

    from lovi import __version__
    from lovi.signin import store
    monkeypatch.setattr(store, "enabled", lambda: True)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(store, "copy_version", lambda: "")
    assert store.stale()
    monkeypatch.setattr(store, "copy_version", lambda: __version__)
    assert not store.stale()


def test_setup_waits_for_the_answer_even_after_the_process_is_gone(tmp_path):
    import threading
    answer = tmp_path / "result.txt"
    threading.Timer(.3, lambda: answer.write_text("OK", encoding="utf-8")).start()
    assert setup._result(answer, lambda: 0, 10, patience=5, step=.05) == ""
    assert "код 1" in setup._result(tmp_path / "none", lambda: 1, 10, step=.05)
