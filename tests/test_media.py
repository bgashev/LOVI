"""Модели LOVI AI кроме чатовой: рисования больше нет, остались модели распознавания текста."""
import unittest

from lovi.llm import media


class Media(unittest.TestCase):
    def test_no_drawing_models(self):
        self.assertEqual(media.IMAGE, ())
        self.assertEqual(media.KINDS, {})
        self.assertEqual(set(media.RETIRED), {"flux2k", "zimage", "sd15"})
        self.assertIsNone(media.find("flux2k"))
        self.assertEqual(media.kind_of("flux2k"), "")

    def test_ocr_models_described(self):
        for model in media.OCR:
            self.assertTrue(media.is_ocr(model["key"]))
            self.assertTrue(model["about"] and model["tip"] and model["rate"])


if __name__ == "__main__":
    unittest.main()
