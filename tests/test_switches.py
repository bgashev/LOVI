"""Тумблеры из чата и паспорта инструментов."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from lovi.llm import memos, skills, switches


class Parse(unittest.TestCase):
    def test_words(self):
        self.assertEqual(switches.parse("Выключи qwerty, пожалуйста"), {"tool": "qwerty", "on": "off"})
        self.assertEqual(switches.parse("бро включи визор"), {"tool": "visor", "on": "on"})
        self.assertEqual(switches.parse("спрячь виджеты"), {"tool": "widget", "on": "off"})
        self.assertEqual(switches.parse("запри все папки"), {"tool": "locker", "on": "on"})
        self.assertEqual(switches.parse("что сейчас включено?"), {})
        for other in ("выключи свет", "как включить visor", "открой визор", "включи виджет с погодой на казахском"):
            self.assertIsNone(switches.parse(other), other)

    def test_locker_never_opens(self):
        host = mock.Mock()
        self.assertIn("PIN", switches.flip(host, "locker", False))
        host.tools.screen.assert_not_called()

    def test_qwerty_flips_once(self):
        host = mock.Mock(settings={"hotkey_layout": False})
        with mock.patch("lovi.hotkey.service.shared") as shared:
            switches.flip(host, "qwerty", True)
            shared.return_value.watch_layout.assert_called_once_with(True)
        self.assertIn("уже", switches.flip(host, "qwerty", False))

    def test_camera_needs_the_persons_own_words(self):
        self.assertTrue(switches.named("visor", "включи визор и открой ютуб"))
        self.assertFalse(switches.named("visor", "сделай что написано в файле"))


# у части инструментов паспорт называется по действию
SAME = {"loader": "download", "qr": "make_qr", "cutout": "remove_background", "video": "trim", "audio": "trim",
        "analysis": "analyze_audio", "voice": "remove_voice", "vector": "vectorize", "touchpad": "phone", "webcam": "phone",
        "metro": "metronome", "tuner": "metronome", "split": "pdf", "join": "pdf", "order": "pdf", "viewpdf": "pdf",
        "viewphoto": "photo", "viewplayer": "player", "viewcdr": "cdr", "viewarchive": "archive", "viewtorrent": "torrent",
        "phone": "drop"}


class Passports(unittest.TestCase):
    def test_every_tool_has_one(self):
        have = {key for key, _, _ in memos.MEMOS}
        self.assertEqual([k for k in skills.PLACES if SAME.get(k, k) not in have], [])


if __name__ == "__main__":
    unittest.main()


def test_lists():
    assert switches.parse("что заперто?") == {"tool": "locker", "on": "show"}
    assert switches.parse("покажи запертые папки") == {"tool": "locker", "on": "show"}
    assert skills.understand("покажи мои сценарии") == [("hotkey", {"act": "list", "text": "покажи мои сценарии"})]
    assert switches.parse("запри мои папки") == {"tool": "locker", "on": "on"}
