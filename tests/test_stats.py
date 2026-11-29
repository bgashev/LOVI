import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lovi import stats  # noqa: E402


class Stats(unittest.TestCase):
    def setUp(self):
        folder = tempfile.mkdtemp()
        patch = mock.patch.dict(os.environ, {"LOVI_DATA": folder})
        patch.start()
        self.addCleanup(patch.stop)
        stats._state = None
        self.addCleanup(setattr, stats, "_state", None)
        self.sent = []

    def post(self, body):
        self.sent.append(body)
        return True

    def test_sends_counters_once(self):
        stats.track("launch")
        stats.track("download.video", 2)
        stats.track("https://example.com/secret")
        stats.track("")
        stats.flush(self.post)
        self.assertEqual(self.sent[0]["events"], {"launch": 1, "download.video": 2})
        self.assertEqual(set(self.sent[0]), {"id", "os", "os_version", "arch", "version", "lang",
                                             "events"})
        stats.flush(self.post)  # сегодня уже отмечались и копить нечего
        self.assertEqual(len(self.sent), 1)

    def test_failure_keeps_counters(self):
        stats.track("launch")
        stats.flush(lambda body: False)
        stats._state = None
        stats.flush(self.post)
        self.assertEqual(self.sent[0]["events"], {"launch": 1})

    def test_switching_off_forgets(self):
        stats.track("launch")
        old = stats.short_id()
        stats.set_enabled(False)
        stats.track("launch")
        stats.flush(lambda body: False)
        stats.flush(self.post)
        self.assertEqual(len(self.sent), 1)
        self.assertTrue(self.sent[0]["forget"])
        self.assertTrue(self.sent[0]["id"].startswith(old))
        stats.set_enabled(True)
        self.assertNotEqual(stats.short_id(), old)

    def test_silent_outside_installed_program(self):
        self.assertFalse(stats.allowed())

    def test_kind_by_extension(self):
        self.assertEqual([stats.kind_of([x]) for x in ("a.PDF", "b.mp3", "c.mkv", "d.webp")],
                         ["pdf", "audio", "video", "image"])


if __name__ == "__main__":
    unittest.main()
