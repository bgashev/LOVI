"""Запуск движка: падение видеодрайвера не должно оставлять LOVI AI без модели."""
import os
import stat
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from lovi.llm import engine
from lovi.toolwork import Failed

# движок понарошку: «видеокарта» роняет его, пока драйвер не выключен
FAKE = """#!{python}
import http.server, os, signal, sys
with open(os.environ["FAKE_LOG"], "a") as log:
    log.write(os.environ.get("VK_LOADER_DRIVERS_DISABLE", "-") + " " + " ".join(sys.argv[1:]) + "\\n")
print("loading model", flush=True)
mode = os.environ["FAKE_MODE"]
if mode == "memory":
    print("error: failed to allocate buffer", flush=True)
    sys.exit(1)
if mode == "compact" and "--cache-type-k" in sys.argv:
    print("error: V cache quantization requires flash_attn", flush=True)
    sys.exit(1)
if mode == "dead" or (mode == "driver" and os.environ.get("VK_LOADER_DRIVERS_DISABLE") != "*"):
    os.kill(os.getpid(), signal.SIGSEGV)
class Ok(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
    def log_message(self, *_):
        pass
http.server.HTTPServer(("127.0.0.1", int(sys.argv[sys.argv.index("--port") + 1])), Ok).serve_forever()
"""


@unittest.skipIf(os.name == "nt", "ненастоящий движок — скрипт для Linux и macOS")
class Start(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.binary = os.path.join(self.folder.name, "llama-server")
        with open(self.binary, "w", encoding="utf-8") as file:
            file.write(FAKE.format(python=sys.executable))
        os.chmod(self.binary, os.stat(self.binary).st_mode | stat.S_IEXEC)
        self.calls = os.path.join(self.folder.name, "calls")
        self.model = os.path.join(self.folder.name, "m.gguf")
        open(self.model, "wb").close()

    def run_in(self, mode):
        env = {"LOVI_DATA": self.folder.name, "LOVI_LLAMA": self.binary, "FAKE_LOG": self.calls, "FAKE_MODE": mode}
        with mock.patch.dict(os.environ, env):
            server = engine.Server()
            self.addCleanup(server.stop)
            open(self.calls, "w").close()
            try:
                server.start(self.model, lambda *_: None, lambda: False)
                return server, ""
            except Failed as error:
                return server, str(error)
            finally:
                with open(self.calls) as file:
                    self.lines = file.read().splitlines()

    def test_driver_crash_falls_back_to_processor(self):
        server, error = self.run_in("driver")
        self.assertEqual(error, "")
        self.assertTrue(server.alive)
        self.assertEqual(len(self.lines), 3)        # карта, она же без сжатой памяти, потом процессор
        self.assertNotIn("--cache-type-k", self.lines[1])
        self.assertTrue(self.lines[2].startswith("*") and "--device none" in self.lines[2])
        self.assertTrue(server.compact)             # упал драйвер, а не сжатие: оно остаётся
        server.stop()
        self.run_in("driver")[0].stop()
        self.assertEqual(len(self.lines), 1)        # второй раз с падения не начинаем
        with open(os.path.join(self.folder.name, "llm-server.log"), encoding="utf-8") as file:
            self.assertIn("=== card, код 0xFFFFFFF5", file.read())

    def test_engine_without_compact_memory_still_starts(self):
        server, error = self.run_in("compact")
        self.assertEqual(error, "")
        self.assertFalse(server.compact)
        self.assertEqual(len(self.lines), 2)
        self.assertNotIn("--device", self.lines[1])      # остаёмся на видеокарте
        self.assertIn("--cache-ram 768", self.lines[1])

    def test_new_driver_gets_the_card_back(self):
        self.run_in("driver")[0].stop()
        with mock.patch.object(engine, "machine", lambda: "другой драйвер"):
            self.run_in("fine")[0].stop()
        self.assertEqual(len(self.lines), 1)
        self.assertNotIn("--device", self.lines[0])

    def test_silent_crash_does_not_blame_the_model(self):
        _, error = self.run_in("dead")
        self.assertIn("код 0xFFFFFFF5", error)
        self.assertIn("качать заново не нужно", error)
        self.assertNotIn("памяти", error)

    def test_memory_is_named_only_when_engine_says_so(self):
        _, error = self.run_in("memory")
        self.assertIn("Не хватило памяти", error)
        self.assertEqual(engine.code_text(3221225477), "0xC0000005")
        self.assertFalse(os.path.exists(os.path.join(self.folder.name, "llm-way.json")))


if __name__ == "__main__":
    unittest.main()
