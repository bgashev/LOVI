"""LOVI AI наготове: фоновый прогрев, выгрузка, слабый ПК только читает файл заранее."""
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, QObject  # noqa: E402

from lovi.llm import engine, ready  # noqa: E402

APP = QCoreApplication.instance() or QCoreApplication([])


class Host(QObject):
    """Главное окно для Keeper: родитель в Qt должен быть настоящим объектом Qt."""

    def __init__(self, settings=None, page=None):
        super().__init__()
        self.settings = settings if settings is not None else {}
        self.page = page

    def llm_page(self):
        return self.page


class Rules(unittest.TestCase):
    def test_holds_only_on_big_memory(self):
        self.assertTrue(ready.holds(15.8, 5.6))      # «16 ГБ» система показывает чуть меньше
        self.assertTrue(ready.holds(32, 5.6))
        self.assertFalse(ready.holds(8, 2.7))        # слабый ПК: только кэш
        self.assertFalse(ready.holds(16, 14.6))      # модель на всю память не держим

    def test_note_says_what_happens(self):
        self.assertIn("16 ГБ", ready.note(8))
        self.assertIn("полчаса", ready.note(32))


class Prime(unittest.TestCase):
    """Наставления читаются заранее, один раз за запуск, и не мешают настоящему вопросу."""

    def test_reads_once_and_gives_way(self):
        import http.server
        import json
        seen, hold = [], threading.Event()

        class Engine(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                seen.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                hold.wait(3)
                try:
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b"{}")
                except OSError:
                    pass

            def log_message(self, *_):
                pass
        web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Engine)
        threading.Thread(target=web.serve_forever, daemon=True).start()
        server = engine.Server()
        server.port, server.key, server.slow = web.server_address[1], "k", False
        server.process, server.opening = mock.Mock(pid=7), ready.opening
        hold.set()
        self.assertTrue(server.prime())
        self.assertFalse(server.prime())                                  # второй раз незачем
        from lovi.llm import page, skills
        first = seen[0]["messages"][0]["content"]
        self.assertEqual(first, "\n\n".join((page.SYSTEM, skills.BRIEF, page.TABLES)))      # слово в слово с настоящим разговором
        self.assertEqual(ready.opening(False, 32768), "\n\n".join((page.SYSTEM, skills.ABOUT, page.TABLES)))
        self.assertEqual((len(seen), seen[0]["max_tokens"]), (1, 1))
        hold.clear()
        server.process, got = mock.Mock(pid=8), []
        work = threading.Thread(target=lambda: got.append(server.prime()))
        work.start()
        end = time.monotonic() + 3
        while len(seen) < 2 and time.monotonic() < end:
            time.sleep(.01)
        server.abort()                                                    # пришёл настоящий вопрос
        work.join(8)                                                      # Windows ждёт, пока ответит сама та сторона
        self.assertEqual(got, [False])
        self.assertIsNone(server.wire)
        server.process, server.slow = mock.Mock(pid=9), True
        self.assertFalse(server.prime(gentle=True))                       # слабый ПК тихим прогревом не мучаем
        hold.set()
        web.shutdown()


class Room(unittest.TestCase):
    def test_prompts_leave_room_for_talk(self):
        """Где полные подсказки не помещаются, выжимка с подходящими действиями оставляет место разговору."""
        import json

        from lovi.llm import page, persona, route, skills
        self.assertTrue(ready.tight(16384))
        self.assertTrue(ready.tight(24576))
        self.assertFalse(ready.tight(32768))
        tools = [skills.SKILLS[k].schema() for k in route.kit("слишком тихо", ["a.mp3"], most=12)] + [skills.OPEN.schema()]
        used = engine.tokens("\n\n".join((persona.PERSONA, skills.BRIEF, skills.IN_CHAT, page.TABLES))) \
            + engine.tokens(json.dumps(tools, ensure_ascii=False))
        self.assertGreater(16384 - engine.ANSWER - used, 4000)


class Warm(unittest.TestCase):
    def test_gentle_warm_then_person_waits_same_load(self):
        """Человек пишет, пока идёт фоновый прогрев: ответ ждёт его, второй загрузки нет."""
        server, starts, gate = engine.Server(), [], threading.Event()

        def fake_start(model, progress, cancelled, mmproj="", gentle=False):
            starts.append(gentle)
            gate.wait(2)
            server.model = model

        with mock.patch.object(server, "start", side_effect=fake_start):
            server.warm("m.gguf", gentle=True)
            time.sleep(.05)
            self.assertTrue(server.gentle and server.warming())
            server.warm("m.gguf")              # печатает вопрос — новая загрузка не стартует
            self.assertFalse(server.gentle)    # но она больше не фоновая
            gate.set()
            server.await_warm("m.gguf", lambda *_: None, lambda: False)
        self.assertEqual(starts, [True])
        self.assertEqual(server.model, "m.gguf")

    def test_uses_sees_model_being_warmed(self):
        server, gate = engine.Server(), threading.Event()
        with mock.patch.object(server, "start", side_effect=lambda *a, **k: gate.wait(2)):
            server.warm("/models/qwen/a.gguf", gentle=True)
            self.assertTrue(server.uses("/models/qwen"))
            self.assertFalse(server.uses("/models/gemma"))
            gate.set()
            server.heat[1].join(2)

    def test_shared_is_one(self):
        self.assertIs(engine.shared(), engine.shared())


class Keep(unittest.TestCase):
    def setUp(self):
        self.server = engine.Server()
        patch = mock.patch.object(engine, "shared", return_value=self.server)
        patch.start()
        self.addCleanup(patch.stop)
        # уборка брошенного движка идёт в своём потоке и на миг занимает замок: выгрузка тогда откладывается
        tidy = mock.patch.object(self.server, "tidy")
        tidy.start()
        self.addCleanup(tidy.stop)

    def keeper(self, ram, settings=None):
        settings = {ready.KEY: True} if settings is None else settings     # «держать готовым» включено
        with mock.patch.object(ready.store, "memory_gb", return_value=ram):
            made = ready.Keeper(Host(settings))
        from PySide6.QtGui import QCursor
        made.born, made.spot = float("-inf"), QCursor.pos()      # программа открыта давно, мышь стоит
        return made

    def test_launch_belongs_to_the_person(self):
        keeper = self.keeper(32)
        keeper.born = time.monotonic()
        with mock.patch.object(keeper, "model", return_value="m.gguf"), \
                mock.patch.object(ready, "file_gb", return_value=5.6), \
                mock.patch.object(self.server, "warm") as warm:
            keeper.prepare()
            warm.assert_not_called()            # окно только открылось: загрузка подождёт
            self.assertTrue(keeper.soon.isActive())
            keeper.born = float("-inf")
            keeper.spot = None
            keeper.prepare()
            warm.assert_not_called()            # человек водит мышью
            keeper.prepare()
        warm.assert_called_once()

    def test_does_not_listen_to_every_event(self):
        """Фильтр на всю программу гонит через Python каждое событие: окна открывались втрое дольше."""
        self.assertIs(ready.Keeper.eventFilter, ready.QObject.eventFilter)

    def test_strong_pc_warms_quietly(self):
        keeper = self.keeper(32)
        with mock.patch.object(keeper, "model", return_value="m.gguf"), \
                mock.patch.object(ready, "file_gb", return_value=5.6), \
                mock.patch.object(self.server, "warm") as warm:
            keeper.prepare()
        warm.assert_called_once_with("m.gguf", gentle=True)

    def test_switch_off_does_nothing(self):
        keeper = self.keeper(32, {ready.KEY: False})
        with mock.patch.object(keeper, "model", return_value="m.gguf"), \
                mock.patch.object(self.server, "warm") as warm:
            keeper.prepare()
        warm.assert_not_called()

    def test_weak_pc_only_reads_file(self):
        keeper = self.keeper(8)
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "m.gguf")
            with open(path, "wb") as out:
                out.write(os.urandom(3 << 20))
            with mock.patch.object(keeper, "model", return_value=path), \
                    mock.patch.object(ready, "file_gb", return_value=2.7), \
                    mock.patch.object(self.server, "warm") as warm:
                keeper.prepare()
                for _ in range(100):
                    if path in keeper.read_at:
                        break
                    time.sleep(.02)
            warm.assert_not_called()
            self.assertIn(path, keeper.read_at)

    def test_prefetch_reads_whole_file_and_stops(self):
        with tempfile.NamedTemporaryFile(delete=False) as out:
            out.write(b"x" * (5 << 20))
        try:
            self.assertEqual(engine.prefetch(out.name, lambda: False, chunk=1 << 20, pause=0), 5 << 20)
            self.assertEqual(engine.prefetch(out.name, lambda: True), 0)
        finally:
            os.unlink(out.name)

    def test_off_by_default_nothing_is_loaded_in_background(self):
        keeper = self.keeper(32, {})
        self.assertFalse(keeper.on())
        with mock.patch.object(keeper, "model", return_value="m.gguf"), \
                mock.patch.object(self.server, "warm") as warm, mock.patch.object(keeper, "read_ahead") as read:
            keeper.prepare()
        warm.assert_not_called()
        read.assert_not_called()

    def test_two_minutes_after_any_tool_used_the_model(self):
        """HotKey, «Текст с экрана» и офис берут тот же движок мимо окна чата."""
        keeper = self.keeper(32, {})
        with mock.patch.object(type(self.server), "alive", new_callable=mock.PropertyMock, return_value=True):
            worker = threading.Thread(target=self.server.used)
            worker.start()
            worker.join()
            end = time.monotonic() + 3
            while not keeper.sleep.isActive() and time.monotonic() < end:
                APP.processEvents()
        self.assertTrue(keeper.sleep.isActive())
        self.assertEqual(keeper.sleep.interval(), 120_000)

    def test_hidden_window_lets_the_model_go_at_once(self):
        keeper = self.keeper(32, {})
        with mock.patch.object(type(self.server), "alive", new_callable=mock.PropertyMock, return_value=True), \
                mock.patch.object(self.server, "stop") as stop:
            keeper.away()
            end = time.monotonic() + 3
            while not stop.called and time.monotonic() < end:
                time.sleep(.01)
        stop.assert_called_once()

    def test_hidden_window_waits_for_the_answer(self):
        keeper = self.keeper(32, {})
        self.server.wire = object()           # модель сейчас отвечает
        with mock.patch.object(type(self.server), "alive", new_callable=mock.PropertyMock, return_value=True), \
                mock.patch.object(self.server, "stop") as stop:
            keeper.away()
            time.sleep(.2)
        stop.assert_not_called()
        self.assertTrue(keeper.sleep.isActive())
        self.server.wire = None

    def test_half_hour_without_chat(self):
        keeper = self.keeper(32)
        with mock.patch.object(type(self.server), "alive", new_callable=mock.PropertyMock,
                               return_value=True), \
                mock.patch.object(ready, "file_gb", return_value=5.6):
            self.server.model = "m.gguf"
            keeper.touch()
        self.assertEqual(keeper.sleep.interval(), ready.SLEEP * 1000)


if __name__ == "__main__":
    unittest.main()
