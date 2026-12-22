"""Загрузка нейросетей: докачка, обрывы, место на диске, один файл — одна загрузка."""
import hashlib
import http.server
import os
import tempfile
import threading
import unittest
from collections import namedtuple
from unittest import mock

from lovi import modelload, toolwork
from lovi.neural import redraw

DATA = os.urandom(3_000_000)
SHA = hashlib.sha256(DATA).hexdigest()


class Server(http.server.BaseHTTPRequestHandler):
    drop, ranges, asked, code = 0, True, [], 0      # drop: рвать связь через столько байт

    def do_GET(self):
        Server.asked.append(self.headers.get("Range"))
        if self.code:
            return self.send_error(self.code)
        start = int((self.headers.get("Range") or "bytes=0-")[6:].rstrip("-")) if self.ranges else 0
        self.send_response(206 if start else 200)
        if start:
            self.send_header("Content-Range", f"bytes {start}-{len(DATA) - 1}/{len(DATA)}")
        self.send_header("Content-Length", str(len(DATA) - start))
        self.end_headers()
        body = DATA[start:]
        self.wfile.write(body[:Server.drop] if Server.drop else body)
        self.close_connection = True

    def log_message(self, *_):
        pass


class Load(unittest.TestCase):
    def setUp(self):
        Server.drop, Server.ranges, Server.asked, Server.code = 0, True, [], 0
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Server)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.url = f"http://127.0.0.1:{self.server.server_port}/net"
        self.temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.temp.cleanup)
        for patch in (mock.patch.dict(os.environ, {"LOVI_DATA": self.temp.name, "NO_PROXY": "*", "no_proxy": "*"}),
                      mock.patch.object(modelload, "_sleep", lambda s, stop: None)):
            patch.start()
            self.addCleanup(patch.stop)
        self.file = modelload.folder() / "net.onnx"
        self.part = modelload.folder() / "net.onnx.part"

    def load(self, **more):
        toolwork.download(self.url, "net.onnx", len(DATA), SHA, **more)

    def test_broken_link_goes_on_from_the_same_byte(self):
        Server.drop = 800_000
        self.load()
        self.assertEqual(self.file.read_bytes(), DATA)
        self.assertEqual(Server.asked, [None, "bytes=800000-", "bytes=1600000-", "bytes=2400000-"])
        self.assertFalse(self.part.exists())

    def test_cancel_keeps_and_next_time_continues(self):
        seen = []
        with self.assertRaises(toolwork.Cancelled):
            self.load(progress=seen.append, cancelled=lambda: bool(seen) and seen[-1] > .5)
        had = self.part.stat().st_size
        self.assertGreater(had, len(DATA) * .5)
        self.assertEqual(modelload.kept("net.onnx", len(DATA)), had)
        self.load()
        self.assertEqual(Server.asked[-1], f"bytes={had}-")
        self.assertEqual(self.file.read_bytes(), DATA)

    def test_server_without_ranges_starts_over(self):
        modelload.folder().mkdir(parents=True)
        self.part.write_bytes(DATA[:1000])
        Server.ranges = False
        self.load()
        self.assertEqual(self.file.read_bytes(), DATA)

    def test_spoiled_start_is_thrown_away(self):
        modelload.folder().mkdir(parents=True)
        self.part.write_bytes(b"x" * 1000)
        with self.assertRaises(toolwork.Failed):
            self.load()
        self.assertFalse(self.part.exists())
        self.load()
        self.assertEqual(self.file.read_bytes(), DATA)

    def test_no_internet_keeps_what_was_loaded(self):
        modelload.folder().mkdir(parents=True)
        self.part.write_bytes(DATA[:1000])
        Server.code = 503
        with self.assertRaises(toolwork.Failed) as caught:
            self.load()
        self.assertIn("сохранено", str(caught.exception))
        self.assertEqual(self.part.stat().st_size, 1000)
        Server.code, Server.asked = 404, []
        with self.assertRaises(toolwork.Failed):
            self.load()
        self.assertEqual(len(Server.asked), 1)      # «нет такого файла» не повторяем

    def test_little_room_is_told_before_loading(self):
        disk = namedtuple("disk", "total used free")(10, 0, 100 << 20)
        with mock.patch.object(modelload.shutil, "disk_usage", lambda _: disk):
            with self.assertRaises(toolwork.Failed) as caught:
                self.load()
            self.assertIn("мало места", str(caught.exception))
            self.assertEqual(Server.asked, [])
            with mock.patch.object(redraw, "agreed", lambda: True), self.assertRaises(toolwork.Failed) as caught:
                redraw.prepare()
            self.assertIn("4,8 ГБ", str(caught.exception))

    def test_two_at_once_load_one_file(self):
        threads = [threading.Thread(target=self.load) for _ in range(4)]
        [t.start() for t in threads]
        [t.join(20) for t in threads]
        self.assertEqual(self.file.read_bytes(), DATA)
        self.assertEqual(len(Server.asked), 1)


if __name__ == "__main__":
    unittest.main()
