import re
import unittest

from lovi.llm import modelhint


class ModelHintTest(unittest.TestCase):
    def test_what_to_advise(self):
        none = lambda key: False
        self.assertFalse(hasattr(modelhint, "pictures"))   # рисования больше нет
        advice = modelhint.code("qwen35-2b", none, 32)
        self.assertEqual([o["key"] for o in advice["options"]], ["qwen35-2b", "qwen35-4b"])
        self.assertIsNone(modelhint.code("qwen35-4b", none, 32))     # сильнее из трёх предлагать нечего
        self.assertIsNone(modelhint.code("qwen35-2b", none, 4))

    def test_code_requests(self):
        self.assertTrue(re.search(modelhint.CODE, "Напиши скрипт для переименования фото", re.I))
        self.assertTrue(re.search(modelhint.CODE, "как это сделать на python", re.I))
        self.assertIsNone(re.search(modelhint.CODE, "напиши сценарий ролика", re.I))


if __name__ == "__main__":
    unittest.main()
