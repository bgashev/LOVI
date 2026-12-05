import re
import unittest

from lovi.llm import modelhint


class ModelHintTest(unittest.TestCase):
    def test_what_to_advise(self):
        none = lambda key: False
        got = modelhint.pictures("image", none, 16)
        self.assertEqual(len(got["options"]), 3)
        self.assertFalse(got["options"][0]["have"])
        self.assertEqual(modelhint.kazakh(none)["options"][0]["key"], "issai")
        advice = modelhint.code("qwen35-4b", none, 32)
        self.assertEqual([o["key"] for o in advice["options"]], ["qwen35-4b", "qwen35-9b"])
        self.assertIsNone(modelhint.code("qwen35-9b", none, 32))
        self.assertIsNone(modelhint.code("qwen35-4b", none, 6))

    def test_code_requests(self):
        self.assertTrue(re.search(modelhint.CODE, "Напиши скрипт для переименования фото", re.I))
        self.assertTrue(re.search(modelhint.CODE, "как это сделать на python", re.I))
        self.assertIsNone(re.search(modelhint.CODE, "напиши сценарий ролика", re.I))


if __name__ == "__main__":
    unittest.main()
