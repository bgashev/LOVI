"""Что LOVI AI знает о минуте и компьютере: дата верная, личного нет, в разговоре стоит при своей реплике."""
import os
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from lovi.llm import device  # noqa: E402


class Note(unittest.TestCase):
    def test_date_time_and_zone(self):
        moment = time.struct_time((2027, 1, 1, 2, 24, 0, 4, 1, 0, "+05", 5 * 3600))
        with mock.patch.object(device.time, "localtime", lambda _=None: moment):
            self.assertEqual(device.stamp(), "пятница, 1 января 2027, 02:24, UTC+05:00")

    def test_nothing_personal(self):
        note = device.note()
        self.assertIn("Компьютер: ", note)
        self.assertNotIn(os.path.expanduser("~"), note)
        self.assertNotIn(os.sep + "Users", note)

    def test_stays_with_its_question(self):
        from lovi.llm import page
        history = page.spoken([{"role": "user", "content": "какое сегодня число?", "now": "[сейчас 1 января]"},
                               {"role": "assistant", "content": "Первое января"},
                               {"role": "user", "content": "а время?"}])
        self.assertEqual(history[0]["content"], "[сейчас 1 января]\nкакое сегодня число?")
        self.assertEqual(history[2]["content"], "а время?")


if __name__ == "__main__":
    unittest.main()
