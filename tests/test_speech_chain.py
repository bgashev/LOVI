import os
import tempfile
import unittest
from unittest import mock

from lovi import craft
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

    def test_word_gets_the_text_and_the_file_is_the_result(self):
        with tempfile.TemporaryDirectory() as folder:
            sound = os.path.join(folder, "Ролик.mp3")
            open(sound, "wb").write(b"x")
            seen = []

            def word(key, args):
                seen.append((key, args[0], open(args[1], encoding="utf-8").read()))
                with open(args[2], "wb") as file:
                    file.write(b"docx")

            heard = {"paragraphs": [{"text": "Привет из Вашингтона."}]}
            steps = skills.understand(self.ASK)[1:]
            context = {"folder": folder, "settings": {}, "notes": [], "store": None}
            made = {}
            with mock.patch.object(words, "missing", return_value=[]), \
                    mock.patch.object(words, "transcribe", return_value=heard), \
                    mock.patch.object(craft, "supported", return_value=True), \
                    mock.patch.object(craft, "installed", return_value=True), \
                    mock.patch.object(craft, "run", side_effect=word):
                out = skills.run_plan(steps, [sound], [], context, lambda *_: None, lambda: False, made)
            self.assertEqual([os.path.basename(p) for p in out], ["Ролик.docx"])
            self.assertEqual(seen[0][:2], ("wordcraft", "convert"))
            self.assertIn("Привет из Вашингтона.", seen[0][2])


if __name__ == "__main__":
    unittest.main()
