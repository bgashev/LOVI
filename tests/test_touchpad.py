import base64
import json
import os
import socket
import struct
import sys
import time
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from lovi.touchpad import inject, server  # noqa: E402

LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class Phone:
    def __init__(self, hub, origin=None):
        self.sock = socket.create_connection(("127.0.0.1", hub.port), 5)
        key = base64.b64encode(os.urandom(16)).decode()
        host = f"127.0.0.1:{hub.port}"
        self.sock.sendall((f"GET /{hub.token}/ws HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\n"
                           f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
                           f"Origin: {origin or 'http://' + host}\r\n\r\n").encode())
        self.file = self.sock.makefile("rb")
        self.status = self.file.readline()
        while self.file.readline() not in (b"\r\n", b""):
            pass

    def send(self, value):
        data = json.dumps(value).encode()
        mask = os.urandom(4)
        head = bytes([0x81, 0x80 | len(data)]) if len(data) < 126 else \
            bytes([0x81, 0xFE]) + struct.pack("!H", len(data))
        self.sock.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def read(self):
        first, size = self.file.read(2)
        if size == 126:
            size = struct.unpack("!H", self.file.read(2))[0]
        return json.loads(self.file.read(size))

    def close(self):
        self.file.close()
        self.sock.close()


def wait(check):
    until = time.monotonic() + 5
    while not check() and time.monotonic() < until:
        time.sleep(.02)
    return check()


class TouchPad(unittest.TestCase):
    def setUp(self):
        self.mouse = inject.Record()
        self.hub = server.Hub(self.mouse)
        self.addCleanup(self.hub.stop)

    def test_page_and_secrets(self):
        with LOCAL.open(self.hub.url) as answer:
            self.assertIn("TouchPad", answer.read().decode())
        with self.assertRaises(urllib.error.HTTPError):
            LOCAL.open(f"http://127.0.0.1:{self.hub.port}/wrong/")
        phone = Phone(self.hub, origin="http://evil.example")
        self.assertIn(b"403", phone.status)
        phone.close()

    def test_nothing_before_approval_then_gestures(self):
        phone = Phone(self.hub)
        self.addCleanup(phone.close)
        phone.send({"t": "hello", "id": "abc"})
        self.assertEqual(phone.read()["t"], "wait")
        phone.send({"t": "c", "b": "left"})
        time.sleep(.2)
        self.assertEqual(self.mouse.done, [])
        self.hub.answer(True)
        self.assertEqual(phone.read()["t"], "ok")
        for message in ({"t": "m", "x": 3.6, "y": -2}, {"t": "m", "x": 0.6, "y": 0},
                        {"t": "c", "b": "right", "n": 1}, {"t": "b", "b": "left", "d": True},
                        {"t": "s", "x": 0, "y": 5}, {"t": "text", "v": "привет"},
                        {"t": "m", "x": "NaN"}, {"t": "a", "a": "rm -rf"},
                        {"t": "set", "settings": {"speed": 99, "pinch": False, "evil": 1}}):
            phone.send(message)
        self.assertTrue(wait(lambda: self.hub.changed))
        self.assertEqual(self.mouse.done, [
            ("move", 3, -2), ("move", 1, 0), ("button", "right", True), ("button", "right", False),
            ("button", "left", True), ("scroll", 0, 5), ("text", "привет")])
        self.assertEqual((self.hub.settings["speed"], self.hub.settings["pinch"]), (4.0, False))
        self.assertNotIn("evil", self.hub.settings)
        phone.close()  # пропал с зажатой кнопкой — отпускаем
        self.assertTrue(wait(lambda: ("button", "left", False) in self.mouse.done))

    def test_reject(self):
        phone = Phone(self.hub)
        self.addCleanup(phone.close)
        phone.send({"t": "hello", "id": "x"})
        phone.read()
        self.hub.answer(False)
        self.assertEqual(phone.read()["t"], "no")
        self.assertIsNone(self.hub.active)

class Smooth(unittest.TestCase):
    def test_big_move_goes_in_small_steps_and_loses_nothing(self):
        done = []
        glide = server.Glide(lambda x, y: done.append((x, y)))
        self.addCleanup(glide.close)
        glide.push(60, -30)
        self.assertTrue(done, "первый шаг — сразу, без ожидания")
        self.assertTrue(wait(lambda: abs(sum(x for x, _ in done) - 60) < 1e-6))
        self.assertAlmostEqual(sum(y for _, y in done), -30)
        self.assertGreater(len(done), 3)

    def test_click_waits_for_cursor(self):
        done = []
        glide = server.Glide(lambda x, y: done.append(x))
        self.addCleanup(glide.close)
        glide.push(100, 0)
        glide.flush()
        self.assertAlmostEqual(sum(done), 100)


if __name__ == "__main__":
    unittest.main()
