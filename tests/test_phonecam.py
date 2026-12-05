import json
import os
import ssl
import struct
import tempfile
import time
import unittest
import urllib.request

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from lovi.phonecam import audio, cert, server  # noqa: E402


def masked(data, opcode):
    mask = b"\x11\x22\x33\x44"
    size = len(data)
    head = bytes((0x80 | opcode,))
    head += bytes((0x80 | size,)) if size < 126 else bytes((0x80 | 126,)) + struct.pack("!H", size)
    return head + mask + server.unmask(data, mask)


class PhoneCamTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.got = []
        self.hub = server.Hub(video=lambda d: self.got.append(("v", d)),
                              audio=lambda d, r: self.got.append(("a", d, r)),
                              certificate=cert.ensure(self.folder.name, "127.0.0.1"))
        self.context = ssl.create_default_context(
            cafile=os.path.join(self.folder.name, "phonecam-127.0.0.1.crt"))

    def tearDown(self):
        self.hub.stop()
        self.folder.cleanup()

    def post(self, path, body):
        return urllib.request.urlopen(urllib.request.Request(self.hub.url + path, data=body),
                                      context=self.context, timeout=5).read()

    def test_post_path_with_approval(self):
        self.assertIn("https://", self.hub.url)
        page = urllib.request.urlopen(self.hub.url, context=self.context, timeout=5).read()
        self.assertIn("LOVI Камера", page.decode())
        said = json.loads(self.post("say?id=me", json.dumps({"t": "hello", "touch": True}).encode()))
        self.assertEqual(said[0]["t"], "wait")
        with self.assertRaises(urllib.error.HTTPError):  # без разрешения кадр не берём
            self.post("up?id=me", b"\x01\xff\xd8abc")
        self.hub.answer(True)
        said = json.loads(self.post("say?id=me", json.dumps({"t": "rate", "v": 44100}).encode()))
        self.assertEqual(said[0]["t"], "ok")
        self.post("say?id=me", json.dumps({"t": "rate", "v": 44100}).encode())
        self.post("up?id=me", b"\x01\xff\xd8abc")
        self.post("up?id=me", b"\x02\x01\x00\x02\x00")
        self.assertEqual(self.got, [("v", b"\xff\xd8abc"), ("a", b"\x01\x00\x02\x00", 44100)])

    def test_websocket_path(self):
        import socket
        raw = socket.create_connection(("127.0.0.1", self.hub.port), timeout=5)
        with self.context.wrap_socket(raw, server_hostname="127.0.0.1") as link:
            link.sendall((f"GET /{self.hub.token}/ws?id=me HTTP/1.1\r\nHost: x\r\nUpgrade: websocket"
                          "\r\nConnection: Upgrade\r\nSec-WebSocket-Key: a2V5\r\n\r\n").encode())
            reader = link.makefile("rb")
            while reader.readline() != b"\r\n":
                pass

            def answer():
                size = reader.read(2)[1] & 0x7F
                if size == 126:
                    size = struct.unpack("!H", reader.read(2))[0]
                return json.loads(reader.read(size))

            link.sendall(masked(json.dumps({"t": "hello", "id": "me"}).encode(), 1))
            link.sendall(masked(json.dumps({"t": "ping"}).encode(), 1))
            self.assertEqual(answer()["t"], "wait")
            self.hub.answer(True)
            link.sendall(masked(b"\x01\xff\xd8" + bytes(5000), 2))
            kinds = [answer()["t"] for _ in range(3)]
            self.assertIn("ok", kinds)
            end = time.monotonic() + 3
            while not self.got and time.monotonic() < end:
                time.sleep(.01)
            self.assertEqual(len(self.got[0][1]), 5002)

    def test_settings_and_sound(self):
        got = server.clean_settings({"res": "4k", "fps": "60", "quality": 99, "noise": 1})
        self.assertEqual((got["res"], got["fps"], got["quality"], got["noise"]), ("720", "60", 6, True))
        data, level = audio.shape(struct.pack("<2h", 20000, -100), 3.0, 2)
        self.assertEqual(struct.unpack("<4h", data), (32767, 32767, -300, -300))
        self.assertAlmostEqual(level, 1.0, places=2)
        self.assertEqual(audio.cable([("1", "Динамики"), ("2", "CABLE Input (VB-Audio)")]), "2")


if __name__ == "__main__":
    unittest.main()
