"""Чат LOVI AI «из коробки»: лёгкая 2B на всех, 0.8B только при очень малой памяти."""
import sys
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

    def test_removed_models_still_known_to_those_who_have_them(self):
        for key in ("qwen35-9b", "gemma4-12b", "qolda-5b", "tlite-8b"):
            self.assertIn(key, catalog.OLD)
            self.assertIsNotNone(catalog.find(key))


if __name__ == "__main__":
    unittest.main()
