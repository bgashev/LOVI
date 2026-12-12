"""Чат LOVI AI «из коробки»: одна модель на всех, меньшая только при очень малой памяти."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lovi.llm import catalog, store  # noqa: E402


class Starter(unittest.TestCase):
    def test_one_model_for_everyone_with_enough_memory(self):
        for ram in (16, 24, 32, 64):
            self.assertEqual(catalog.starter(ram, store.fit), "qwen35-9b")

    def test_weak_pc_gets_the_small_one_and_unknown_memory_keeps_the_main(self):
        self.assertEqual(catalog.starter(8, store.fit), "qwen35-4b")
        self.assertEqual(catalog.starter(0, store.fit), "qwen35-9b")

    def test_both_exist_in_the_catalog(self):
        self.assertTrue(catalog.find(catalog.DEFAULT) and catalog.find(catalog.SMALL))


if __name__ == "__main__":
    unittest.main()
