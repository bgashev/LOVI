"""Пакет B: память чата, повтор при переполнении, обрыв старого ответа, итог старой работы."""
import json
import os
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from lovi.llm import engine  # noqa: E402
from lovi.toolwork import Failed  # noqa: E402

APP = QApplication.instance() or QApplication([])
DONE = [b'data: {"choices":[{"delta":{"content":"ok"}}]}\n', b"data: [DONE]\n"]


class Memory(unittest.TestCase):
    def test_short_chat_with_big_prompt_fits(self):
        """Длинные подсказки и пара реплик с расшифровкой видео больше не «не помещаются»."""
        system = {"role": "system", "content": "правила " * 1000}
        video = {"role": "user", "content": "расшифровка видео " * 900}
        chat = [system, video, {"role": "assistant", "content": "понял"},
                {"role": "user", "content": "кратко?"}]
        got = engine.fit(chat, 16384 - engine.ANSWER)
        self.assertEqual(len(got), 4)
        tiny = engine.fit(chat, 3000)
        self.assertEqual([m["role"] for m in tiny], ["system", "user"])
        self.assertEqual(tiny[-1]["content"], "кратко?")

    def test_huge_last_message_is_cut_in_the_middle(self):
        chat = [{"role": "user", "content": "начало " + "слово " * 20000 + " конец"}]
        got = engine.fit(chat, 2000)[0]["content"]
        self.assertTrue(got.startswith("начало") and got.endswith("конец"))
        self.assertLess(engine.tokens(got), 2300)

    def test_pictures_count(self):
        part = [{"type": "text", "text": "что тут"}, {"type": "image_url", "image_url": {}}]
        self.assertGreater(engine.weight(part), engine.IMAGE)


class Requests(unittest.TestCase):
    def test_overflow_is_retried_smaller(self):
        server, sizes = engine.Server(), []
        error = json.dumps({"error": {"type": "exceed_context_size_error", "message": "x",
                                      "n_prompt_tokens": 20000, "n_ctx": 16384}})

        def post(body):
            sizes.append(sum(engine.weight(m["content"]) for m in body["messages"]))
            return (400, [], error) if len(sizes) == 1 else (200, DONE, "")

        chat = [{"role": "user", "content": "старое " * 3000},
                {"role": "assistant", "content": "да"}, {"role": "user", "content": "ещё"}]
        with mock.patch.object(engine.Server, "_post", side_effect=post):
            text, _ = server.chat(chat, False, lambda *_: None, lambda: False)
        self.assertEqual(text, "ok")
        self.assertLess(sizes[1], sizes[0])

    def test_other_errors_are_said_plainly(self):
        with mock.patch.object(engine.Server, "_post", return_value=(500, [], '{"error":{"message":"boom"}}')):
            with self.assertRaises(Failed) as caught:
                engine.Server().chat([{"role": "user", "content": "а"}], False,
                                     lambda *_: None, lambda: False)
        self.assertIn("boom", str(caught.exception))

    def test_new_request_cuts_the_old_one(self):
        server = engine.Server()
        old = mock.Mock()
        server.wire = old
        server.abort()
        old.close.assert_called()
        self.assertIsNone(server.wire)


class StaleWork(unittest.TestCase):
    def test_old_job_does_not_finish_the_new_one(self):
        from lovi.toolbox import Work
        work, got = Work(), []
        work.finished.connect(lambda result, error, stopped: got.append(result))
        gate = threading.Event()
        work.start(lambda progress, cancelled: (gate.wait(2), "старый")[1])
        work.start(lambda progress, cancelled: "новый")
        gate.set()
        end = time.monotonic() + 3
        while time.monotonic() < end and len(got) < 1:
            APP.processEvents()
            time.sleep(.02)
        time.sleep(.2)
        APP.processEvents()
        self.assertEqual(got, ["новый"])


if __name__ == "__main__":
    unittest.main()


class EdgeLight(unittest.TestCase):
    """LOVI Drop «Свет края»: линия у края идёт за файлом и съезжает к точке, кольцо у точки."""

    def test_follows_and_grabs(self):
        from unittest import mock
        from PySide6.QtCore import QPoint, QRect
        from lovi import dropgoo
        light = dropgoo.Goo()
        area, point = QRect(0, 0, 1440, 900), QPoint(1439, 450)
        with mock.patch.object(dropgoo.QCursor, "pos", return_value=QPoint(900, 200)):
            light.start(area, point)
            for _ in range(60):
                light.last -= .016
                light.step()
        self.assertEqual(light.geometry(), QRect(1440 - dropgoo.DEPTH, 0, dropgoo.DEPTH, 900))
        self.assertLess(light.pull, .05)
        self.assertAlmostEqual(light.along, 200, delta=5)
        with mock.patch.object(dropgoo.QCursor, "pos", return_value=QPoint(1330, 460)):
            for _ in range(80):
                light.last -= .016
                light.step()
        self.assertGreater(light.pull, .5)
        self.assertGreater(light.along, 430)
        self.assertFalse(light.grab().isNull())
        light.swallow()
        light.hide()


class CardEdges(unittest.TestCase):
    """Карточки LOVI AI не вылезают за свои края: лента фильтров проявки целиком в карточке."""

    def test_develop_strip_fits(self):
        import tempfile
        from PIL import Image
        from PySide6.QtWidgets import QWidget
        from lovi.llm import cards
        picture = os.path.join(tempfile.mkdtemp(), "a.jpg")
        Image.new("RGB", (64, 48), "red").save(picture)
        card = cards.build("develop", {"files": [picture]}, mock.MagicMock())
        card.show()
        QApplication.processEvents()
        for child in card.findChildren(QWidget):
            if child.isVisibleTo(card):
                left = child.mapTo(card, child.rect().topLeft()).x()
                self.assertLessEqual(left + child.width(), card.width(), type(child).__name__)
        card.close()


class DownloadQueue(unittest.TestCase):
    """Несколько моделей подряд: вторая встаёт в очередь и начинается сама, когда первая скачалась."""

    def test_second_waits_then_starts(self):
        from types import SimpleNamespace
        from lovi.llm import page as chat
        started = []
        work = SimpleNamespace(running=False, share=0.0)

        def start(job):
            started.append(job)
            work.running = True
        work.start = start
        fake = SimpleNamespace(work=work, queue=[], loading="", panel=mock.MagicMock(), sync=lambda: None)
        fake.models = SimpleNamespace(download=lambda *a: None)
        fake.begin_download = lambda key: chat.LlmPage.begin_download(fake, key)
        fake.begin_download("a")
        fake.begin_download("b")
        fake.begin_download("b")
        self.assertEqual((fake.loading, fake.queue, len(started)), ("a", ["b"], 1))
        work.running = False
        with mock.patch.object(chat.QTimer, "singleShot", lambda _t, _o, call: call()):
            following = fake.queue.pop(0)
            chat.QTimer.singleShot(0, fake, lambda: fake.begin_download(following))
        self.assertEqual((fake.loading, fake.queue, len(started)), ("b", [], 2))


class ScreenText(unittest.TestCase):
    """«Текст на экране»: подписи папок на рабочем столе (слова Влада) находятся и читаются."""
    PICTURE = Path(__file__).with_name("data") / "ocr_desktop.png"

    def test_spots_find_every_label(self):
        from PIL import Image
        from lovi.screentext import engine
        session = engine.spotter()
        if session is None:
            self.skipTest("нет onnxruntime")
        lines = engine.spots(Image.open(self.PICTURE).convert("RGB"), session)
        self.assertEqual([len(row) for row in lines], [6])

    def test_reads_his_words(self):
        from PIL import Image
        from lovi.screentext import engine
        best = os.environ.get("LOVI_TESSDATA_BEST")
        if not best or engine.spotter() is None:
            self.skipTest("нет точных языков Tesseract (LOVI_TESSDATA_BEST)")
        with mock.patch.object(engine, "folder", return_value=Path(best)):
            text = engine.read(Image.open(self.PICTURE).convert("RGB"), engine.chosen({}))
        self.assertEqual(text.split(), ["FAQ", "PRO", "WEB", "Магазина", "Достижения", "Игры"])

    def test_languages_in_steady_order(self):
        from lovi.screentext import engine
        self.assertEqual(engine.chosen({"screentext_langs": ["kaz", "eng", "rus"]}), ["rus", "eng", "kaz"])


class ScreenTextKey(unittest.TestCase):
    """Своё сочетание для «Текста на экране»: запись из нажатия и разбор для Windows."""

    def test_record_and_parse(self):
        from PySide6.QtCore import Qt
        from lovi.screentext import service
        combo = service.from_qt(Qt.Key_O, Qt.ControlModifier | Qt.ShiftModifier)
        self.assertEqual(combo, "custom:ctrl+shift:O")
        self.assertEqual(service.custom(combo), ("Ctrl + Shift + O", (0x11, 0x10), ord("O")))
        self.assertEqual(service.custom(service.from_qt(Qt.Key_F7, Qt.NoModifier))[2], 0x76)
        self.assertIsNone(service.from_qt(Qt.Key_O, Qt.NoModifier))   # одна буква мешала бы печатать
        self.assertEqual(service.from_qt(Qt.Key_O, Qt.MetaModifier, mac=True), "custom:ctrl:O")
        key = service.Hotkey()
        key.choose(combo)
        self.assertEqual((key.combo, key.table[combo][2]), (combo, ord("O")))
