import hashlib
import http.server
import json
import os
import sys
import tempfile
import threading
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from lovi.llm import catalog, engine, fetch, store  # noqa: E402
from lovi.toolwork import Cancelled, Failed  # noqa: E402

BODY = os.urandom(3_000_000)


class Repo(http.server.BaseHTTPRequestHandler):
    """Мини-хранилище: список файлов и отдача с докачкой."""
    ranges = []

    def log_message(self, *_):
        pass

    def do_GET(self):
        if self.path.startswith("/api/"):
            data = json.dumps([{"type": "file", "path": "m-Q4_K_M.gguf", "size": len(BODY),
                                "lfs": {"size": len(BODY),
                                        "oid": hashlib.sha256(BODY).hexdigest()}}]).encode()
            self.send_response(200)
        else:
            start = int((self.headers.get("Range") or "bytes=0-")[6:-1])
            Repo.ranges.append(start)
            data = BODY[start:]
            self.send_response(206 if start else 200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class Llm(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = folder.name

    def test_catalog(self):
        keys = [m["key"] for m in catalog.models()]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertTrue(all(m["repo"].count("/") == 1 and m["gb"] > 0 for m in catalog.models()))

    def test_pick(self):
        def tree(*names):
            return [{"type": "file", "path": n, "size": 5} for n in names]

        got = store.pick(tree("mmproj-x-Q4_0.gguf", "mtp-x-Q4_0.gguf", "x-it-Q8_0.gguf",
                              "x-it-Q4_0.gguf", "README.md"), "Q4_0")
        self.assertEqual([f[0] for f in got], ["x-it-Q4_0.gguf"])
        got = store.pick(tree("a-Q4_K_M-00002-of-00002.gguf", "a-Q4_K_M-00001-of-00002.gguf"),
                         "Q4_K_M")
        self.assertEqual([f[0][-19:-14] for f in got], ["00001", "00002"])
        self.assertEqual(store.pick(tree("b-q8_0.gguf"), "MXFP4")[0][0], "b-q8_0.gguf")
        self.assertEqual(store.pick(tree("b.safetensors"), "Q4_0"), [])

    def test_download_resume_and_checksum(self):
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Repo)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        old, store.HOST = store.HOST, f"http://127.0.0.1:{server.server_port}"
        self.addCleanup(setattr, store, "HOST", old)
        models = store.Store(self.root)
        calls = []

        def stop_after_first():
            calls.append(1)
            return len(calls) > 1

        with self.assertRaises(Cancelled):
            models.download("qwen35-2b", lambda *_: None, stop_after_first)
        self.assertGreater(models.partial("qwen35-2b"), 0)
        self.assertIsNone(models.path("qwen35-2b"))
        Repo.ranges.clear()
        path = models.download("qwen35-2b", lambda *_: None, lambda: False)
        self.assertEqual(Path(path).read_bytes(), BODY)
        self.assertGreater(Repo.ranges[0], 0)  # докачал, а не начал заново
        models.remove("qwen35-2b")
        self.assertIsNone(models.path("qwen35-2b"))
        # испорченный кусок на диске не проходит проверку и качается заново сам
        models.place("qwen35-2b").mkdir(parents=True)
        Path(models.place("qwen35-2b"), "m-Q4_K_M.gguf.part").write_bytes(b"0" * 100)
        with mock.patch("time.sleep", lambda _: None):
            path = models.download("qwen35-2b", lambda *_: None, lambda: False)
        self.assertEqual(Path(path).read_bytes(), BODY)

    def test_parallel_download_resumes(self):
        class Ranged(Repo):
            def do_GET(self):
                first, _, last = (self.headers.get("Range") or "bytes=0-")[6:].partition("-")
                data = BODY[int(first):int(last) + 1 if last else len(BODY)]
                self.send_response(206)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Ranged)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        url = f"http://127.0.0.1:{server.server_port}/f"
        old, fetch.PIECE = fetch.PIECE, 100_000
        self.addCleanup(setattr, fetch, "PIECE", old)
        part = Path(self.root, "f.part")
        part.write_bytes(BODY[:123_456])  # остаток прошлой однопоточной закачки

        def open_range(a, b):
            return store._open(url, a, end=b)

        calls = []

        def stop_soon():
            calls.append(1)
            return len(calls) > 1

        try:
            fetch.parallel(open_range, part, len(BODY), lambda *_: None, stop_soon)
        except Cancelled:
            pass
        self.assertGreaterEqual(fetch.kept(part), 123_456)
        self.assertTrue(fetch.parallel(open_range, part, len(BODY), lambda *_: None,
                                       lambda: False))
        self.assertEqual(part.read_bytes(), BODY)

    def test_trim_and_fit(self):
        messages = [{"role": "system", "content": "s"}] + [
            {"role": r, "content": "x" * 100} for r in ("user", "assistant", "user")]
        got = engine.trim(messages, 220)
        self.assertEqual([m["role"] for m in got], ["system", "user"])
        self.assertEqual(len(engine.trim(messages, 10 ** 6)), 4)
        self.assertEqual((store.fit(2.7, 16), store.fit(5.6, 12), store.fit(20, 8)),
                         ("ok", "tight", "no"))

    def test_no_engine(self):
        old = engine.server_path
        engine.server_path = lambda: None
        self.addCleanup(setattr, engine, "server_path", old)
        with self.assertRaises(Failed):
            engine.Server().start("x.gguf", lambda *_: None, lambda: False)



class CodeInAnswer(unittest.TestCase):
    def test_long_line_wraps_inside_plate(self):
        """Длинная строка кода переносится: за правым краем ничего не прячется."""
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        from lovi.llm.page import Markdown
        view = Markdown("fg")
        view.resize(420, 300)
        view.show()
        app.processEvents()
        view.set("Вот:\n\n```html\n<div class=\"sub-text\">" + "очень длинная строка " * 12 + "</div>\n\n<p>два</p>\n```\n\nКонец.")
        self.assertEqual(len(view.codes), 1)
        block = view.document().findBlockByNumber(view.codes[0][0])
        self.assertGreater(block.layout().lineCount(), 2)
        self.assertLessEqual(max(block.layout().lineAt(n).naturalTextWidth() for n in range(block.layout().lineCount())), 420)
        self.assertLessEqual(view.document().idealWidth(), 424)
        view.close()


if __name__ == "__main__":
    unittest.main()
