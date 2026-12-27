"""Чат LOVI AI «из коробки»: лёгкая 2B на всех, 0.8B только при очень малой памяти."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lovi.llm import catalog, store  # noqa: E402


class Starter(unittest.TestCase):
    def test_light_one_for_everyone(self):
        for ram in (0, 6, 8, 16, 32, 64):
            self.assertEqual(catalog.starter(ram, store.fit), "qwen35-2b")

    def test_very_small_memory_gets_the_tiny_one(self):
        self.assertEqual(catalog.starter(3, store.fit), "qwen35-08b")

    def test_there_are_exactly_three(self):
        self.assertEqual([m["key"] for m in catalog.models()], ["qwen35-08b", "qwen35-2b", "qwen35-4b"])
        self.assertFalse(set(catalog.LEGACY) & {m["key"] for m in catalog.models()})


class Old(unittest.TestCase):
    """Модели прошлых версий находим, чтобы предложить удалить, но не запускаем и сами не стираем."""

    def setUp(self):
        self.models = store.Store(tempfile.mkdtemp())

    def put(self, key, name="m.gguf", size=10):
        place = self.models.place(key)
        place.mkdir(parents=True)
        (place / name).write_bytes(b"x" * size)
        (place / "model.json").write_text(json.dumps({"files": [[name, size]]}))

    def test_found_but_never_used(self):
        self.put("qwen35-9b")
        self.put("ocr-glm")
        self.put("wan5b", "w.safetensors.part")
        self.put("qwen35-4b")
        self.put("hear-gigaam-v2", "h.onnx")        # распознавание речи остаётся
        self.assertEqual(sorted(key for key, _, _ in self.models.legacy()), ["ocr-glm", "qwen35-9b", "wan5b"])
        self.assertIsNone(self.models.path("qwen35-9b"))
        self.assertIsNotNone(self.models.path("qwen35-4b"))
        self.assertTrue(self.models.place("qwen35-9b").exists())       # ничего не стёрто само

    def test_own_gguf_is_not_used(self):
        own = Path(tempfile.mkdtemp()) / "own.gguf"
        own.write_bytes(b"x")
        self.assertIsNone(self.models.path("file:" + str(own)))
        self.assertTrue(own.exists())

    def test_empty_or_foreign_folder_is_left_alone(self):
        self.models.place("qwen35-9b").mkdir(parents=True)
        place = self.models.place("sd15")
        place.mkdir(parents=True)
        (place / "фото.jpg").write_bytes(b"x")
        self.assertEqual(self.models.legacy(), [])


if __name__ == "__main__":
    unittest.main()
