import os
import tempfile
import unittest
import zipfile
from unittest import mock

from lovi.analysis import words
from lovi.llm import skills

URL = "https://youtu.be/2bGgjyX6044"


class SpeechChainTest(unittest.TestCase):
    ASK = f"Скачай из этого видео текст: {URL} Потом этот текст помести в LOVI Word и выдай мне файл"

    def test_three_steps(self):
        self.assertEqual([key for key, _ in skills.understand(self.ASK)],
                         ["download", "transcribe", "lovi_word"])
        self.assertEqual([key for key, _ in skills.understand("расшифруй и положи в LOVI Word", ["a.mp3"])],
                         ["transcribe", "lovi_word"])
        self.assertEqual([key for key, _ in skills.understand(f"скачай {URL}")], ["download"])

    def test_word_step_makes_the_document_itself(self):
        """LOVI Word пока в разработке: шаг собирает DOCX сам, и файл — итог цепочки."""
        with tempfile.TemporaryDirectory() as folder:
            sound = os.path.join(folder, "Ролик.mp3")
            open(sound, "wb").write(b"x")
            heard = {"paragraphs": [{"text": "Привет из Вашингтона."}]}
            steps = skills.understand(self.ASK)[1:]
            context = {"folder": folder, "settings": {}, "notes": [], "store": None}
            made, said = {}, []
            with mock.patch.object(words, "missing", return_value=[]), \
                    mock.patch.object(words, "transcribe", return_value=heard):
                out = skills.run_plan(steps, [sound], [], context, lambda *a: said.append(a), lambda: False, made)
            self.assertEqual([os.path.basename(p) for p in out], ["Ролик.docx"])
            with zipfile.ZipFile(out[0]) as packed:
                self.assertIn("Привет из Вашингтона.", packed.read("word/document.xml").decode("utf-8"))

    def test_other_documents_say_honestly(self):
        from lovi import toolwork
        from lovi.llm import actions
        with tempfile.TemporaryDirectory() as folder:
            table = os.path.join(folder, "Список.xlsx")
            open(table, "wb").write(b"x")
            with self.assertRaises(toolwork.Failed) as caught:
                actions.doc_convert([table], {"format": "csv"}, lambda *_: None, lambda: False, {"folder": folder})
            self.assertIn("не открылась", str(caught.exception))   # битая таблица: честно, без падения
            note = os.path.join(folder, "Заметка.md")
            open(note, "w", encoding="utf-8").write("# Заметка\n\nТекст.")
            out = actions.doc_convert([note], {"format": "docx"}, lambda *_: None, lambda: False, {"folder": folder})
            self.assertTrue(out[0].endswith(".docx") and os.path.getsize(out[0]))

if __name__ == "__main__":
    unittest.main()
