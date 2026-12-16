"""«Текст с экрана» умом LOVI AI: выбор пути, «глаз» модели, чистка ответа."""
import os
import tempfile
import unittest
from unittest import mock

from lovi.llm import catalog, engine, store
from lovi.screentext import smart


class FakeModels:
    def __init__(self, have):
        self.have = have

    def path(self, key):
        return self.have.get(key)


class Plan(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.model = os.path.join(self.dir, "Qwen3.5-9B-Q4_K_M.gguf")
        open(self.model, "w").close()
        patcher = mock.patch.object(engine, "server_path", lambda: "/x/llama-server")
        patcher.start()
        self.addCleanup(patcher.stop)

    def eyes(self, name="mmproj-Qwen3.5-9B-BF16.gguf"):
        path = os.path.join(self.dir, name)
        open(path, "w").close()
        return path

    def test_smart_when_model_and_eyes_are_there(self):
        eyes = self.eyes()
        way = smart.plan({"llm_model": "qwen35-9b"}, FakeModels({"qwen35-9b": self.model}))
        self.assertEqual(way, ("smart", "qwen35-9b", self.model, eyes))

    def test_no_model_reads_fast_with_hint(self):
        way = smart.plan({}, FakeModels({}))
        self.assertEqual(way[:2], ("fast", "model"))
        self.assertIn("скачаешь LOVI AI", smart.hint(way[1]))

    def test_model_without_eyes_offers_download(self):
        way = smart.plan({"llm_model": "qwen35-9b"}, FakeModels({"qwen35-9b": self.model}))
        self.assertEqual(way[:3], ("fast", "eyes", "qwen35-9b"))
        self.assertIn("0,9 ГБ", smart.hint("eyes", "qwen35-9b"))

    def test_half_downloaded_eyes_do_not_count(self):
        self.eyes("mmproj-Qwen3.5-9B-BF16.gguf.part")
        self.assertEqual(engine.eyes_beside(self.model), "")

    def test_switched_off_and_no_engine(self):
        self.assertEqual(smart.plan({"screentext_smart": False})[:2], ("fast", "off"))
        with mock.patch.object(engine, "server_path", lambda: None):
            self.assertEqual(smart.plan({}, FakeModels({}))[:2], ("fast", "engine"))
        self.assertEqual(smart.hint("off"), "")

    def test_blind_choice_falls_back_to_seeing_model(self):
        eyes = self.eyes()
        way = smart.plan({"llm_model": "r1-8b"},
                         FakeModels({"r1-8b": "/other/r1.gguf", "qwen35-9b": self.model}))
        self.assertEqual(way, ("smart", "qwen35-9b", self.model, eyes))


class Clean(unittest.TestCase):
    def test_fences_and_symbol_lines_go(self):
        raw = "```text\nMPC-HC x64\n★ ✦ •\n\n\n\nПриложение\n```"
        self.assertEqual(smart.clean(raw), "MPC-HC x64\n\nПриложение")

    def test_no_text_answers_become_empty(self):
        for raw in ("No text.", "There is no readable text", "Текста нет", ""):
            self.assertEqual(smart.clean(raw), "", raw)

    def test_real_text_is_kept_as_is(self):
        raw = "Сәлем, әлем!\nЦена | 2 500 ₸"
        self.assertEqual(smart.clean(raw), raw)


class Picture(unittest.TestCase):
    def test_small_crop_grows_and_huge_shrinks(self):
        from PIL import Image
        small = Image.open(__import__("io").BytesIO(smart.picture_bytes(Image.new("RGB", (300, 60)))))
        self.assertEqual(small.size, (900, 180))
        huge = Image.open(__import__("io").BytesIO(smart.picture_bytes(Image.new("RGB", (5120, 1440)))))
        self.assertEqual(max(huge.size), 2048)


class Eyes(unittest.TestCase):
    TREE = [{"type": "file", "path": "Qwen3.5-9B-Q4_K_M.gguf", "lfs": {"size": 5, "oid": "a"}},
            {"type": "file", "path": "mmproj-Qwen3.5-9B-BF16.gguf", "lfs": {"size": 9, "oid": "b"}},
            {"type": "file", "path": "mmproj-Qwen3.5-9B-Q8_0.gguf", "lfs": {"size": 4, "oid": "c"}}]

    def test_lightest_good_eyes_are_picked(self):
        self.assertEqual(store.pick_eyes(self.TREE), ("mmproj-Qwen3.5-9B-Q8_0.gguf", 4, "c"))
        self.assertIsNone(store.pick_eyes(self.TREE[:1]))

    def test_chat_model_downloads_with_eyes_last(self):
        with mock.patch.object(store, "remote_tree", lambda repo: self.TREE):
            files = store.remote_files(catalog.find("qwen35-9b"))
            self.assertEqual([f[0] for f in files],
                             ["Qwen3.5-9B-Q4_K_M.gguf", "mmproj-Qwen3.5-9B-Q8_0.gguf"])
            blind = store.remote_files({**catalog.find("qwen35-9b"), "key": "r1-8b"})
            self.assertEqual(len(blind), 1)

    def test_weights_include_eyes(self):
        self.assertEqual(catalog.find("qwen35-9b")["gb"], 6.5)
        self.assertEqual(catalog.find("qwen35-4b")["gb"], 3.4)


class Start(unittest.TestCase):
    def test_auto_eyes_and_fallback_without_them(self):
        folder = tempfile.mkdtemp()
        model = os.path.join(folder, "m.gguf")
        eyes = os.path.join(folder, "mmproj-m.gguf")
        open(model, "w").close()
        open(eyes, "w").close()
        server, calls = engine.Server(), []

        def fake(model_path, progress, cancelled, mmproj, gentle=False):
            calls.append(mmproj)
            if mmproj == eyes:
                raise engine.Failed("bad eyes")

        server._start = fake
        server.start(model, lambda *_: None, lambda: False)
        server.start(model, lambda *_: None, lambda: False)
        self.assertEqual(calls, [eyes, "", ""])   # битый «глаз» пробуем один раз
        server.start(model, lambda *_: None, lambda: False, mmproj="x")
        self.assertEqual(calls[-1], "x")          # явный «глаз» (модели OCR) как раньше

    def test_busy_chat_is_not_interrupted(self):
        server = engine.Server()
        server.wire = object()
        with self.assertRaises(smart.Busy):
            smart.read(None, "m", "e", server, lambda *_: None, lambda: False)


if __name__ == "__main__":
    unittest.main()
