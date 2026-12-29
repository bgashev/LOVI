"""Проверка версии: мигнувшая сеть не считается «нет связи», а длинный ответ помещается в две строки."""
import os
import socket
import ssl
import tempfile
import unittest
import urllib.error
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("LOVI_DATA", tempfile.mkdtemp())

from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])

from lovi import appupdate, freshcard, typeface  # noqa: E402

typeface.load()

ERRORS = [urllib.error.URLError(ssl.SSLCertVerificationError("x")),
          urllib.error.URLError(socket.gaierror(11001, "getaddrinfo failed")), urllib.error.URLError(TimeoutError()),
          urllib.error.URLError(OSError("Tunnel connection failed: 403")), ConnectionResetError(), ConnectionRefusedError(),
          urllib.error.HTTPError("u", 503, "x", {}, None), PermissionError()]


class Retry(unittest.TestCase):
    def test_one_blink_is_not_a_failure(self):
        direct = mock.Mock()
        direct.open.return_value = "ответ"
        with mock.patch.object(appupdate.time, "sleep"), \
                mock.patch.object(appupdate.urllib.request, "urlopen", side_effect=urllib.error.URLError("blink")), \
                mock.patch.object(appupdate.urllib.request, "build_opener", return_value=direct):
            self.assertEqual(appupdate._open("https://github.com/"), "ответ")

    def test_server_answer_is_not_repeated(self):
        answer = urllib.error.HTTPError("u", 404, "x", {}, None)
        with mock.patch.object(appupdate.urllib.request, "urlopen", side_effect=answer) as opened:
            self.assertRaises(urllib.error.HTTPError, appupdate._open, "https://github.com/")
        self.assertEqual(opened.call_count, 1)

    def test_dead_network_still_says_why(self):
        direct = mock.Mock()
        direct.open.side_effect = urllib.error.URLError(TimeoutError())
        with mock.patch.object(appupdate.time, "sleep"), \
                mock.patch.object(appupdate.urllib.request, "urlopen", side_effect=urllib.error.URLError(TimeoutError())) as opened, \
                mock.patch.object(appupdate.urllib.request, "build_opener", return_value=direct):
            with self.assertRaises(urllib.error.URLError) as caught:
                appupdate._open("https://github.com/")
        self.assertEqual(opened.call_count + direct.open.call_count, appupdate.TRIES)
        self.assertIn("нет ответа", appupdate.reason(caught.exception))


class Card(unittest.TestCase):
    def test_every_answer_fits_in_two_rows(self):
        card = freshcard.VersionCard("3.165")
        for error in ERRORS:
            for head in ("", "Не удалось скачать. ", "Не удалось обновить. "):
                text = head + appupdate.reason(error)
                rows = card.rows(text)
                self.assertLessEqual(len(rows), 2, text)
                self.assertNotIn("…", "".join(rows), text)

    def test_card_grows_only_for_two_rows(self):
        card = freshcard.VersionCard("3.165")
        card.show()
        card.say("Проверяю…", busy=True)
        card.rest()
        self.assertEqual(card.height(), freshcard.LOW)
        card.say(appupdate.reason(ERRORS[1]))
        card.rest()
        self.assertEqual(card.height(), freshcard.LOW + freshcard.LINE)
        card.say("3.165: самая свежая")
        card.rest()
        self.assertEqual(card.height(), freshcard.LOW)
        card.close()


if __name__ == "__main__":
    unittest.main()
