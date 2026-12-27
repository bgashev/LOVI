"""Модели LOVI AI кроме чатовой: больше не предлагаем никаких, старые только помечены на удаление."""
import unittest

from lovi.llm import catalog, media


class Media(unittest.TestCase):
    def test_nothing_but_chat_models(self):
        self.assertEqual(media.IMAGE, ())
        self.assertEqual(media.KINDS, {})
        for key in ("flux2k", "zimage", "sd15", "ocr-paddle", "ocr-qwen7b", "wan5b"):
            self.assertIsNone(media.find(key))
            self.assertEqual(media.kind_of(key), "")
            self.assertIn(key, catalog.LEGACY)


if __name__ == "__main__":
    unittest.main()
