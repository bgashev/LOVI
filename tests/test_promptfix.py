import unittest

from lovi.llm import promptfix


class Server:
    def __init__(self, answer):
        self.answer, self.history = answer, None

    def chat(self, history, think, on_piece, cancelled, temperature=.7):
        self.history = history
        for part in self.answer:
            on_piece("", part)


class Fix(unittest.TestCase):
    def test_image_prompt_is_cleaned(self):
        server = Server(['Prompt: "A fluffy orange cat in a hat, ', 'soft window light, 85mm photo"'])
        text = promptfix.adapt(server, "image", "кот в шляпе", lambda: False)
        self.assertTrue(text.startswith("A fluffy orange cat"))
        self.assertNotIn('"', text[:3])
        self.assertIn("Russian", server.history[0]["content"])
        self.assertEqual(server.history[1]["content"], "кот в шляпе")

    def test_music_keeps_lyrics(self):
        server = Server(["lo-fi, calm, 80 BPM, piano, soft vocals"])
        text = promptfix.adapt(server, "music", "спокойная песня\nСлова:\nла-ла-ла", lambda: False)
        self.assertTrue(text.startswith("lo-fi"))
        self.assertTrue(text.endswith("Слова:\nла-ла-ла"))
        self.assertEqual(server.history[1]["content"], "спокойная песня")

    def test_bad_answers_fall_back(self):
        for answer in ("", "I'm sorry, I can't help with that request at all.", "ok"):
            self.assertEqual(promptfix.adapt(Server([answer]), "image", "кот", lambda: False), "")

    def test_toggle(self):
        self.assertTrue(promptfix.enabled({}))
        self.assertFalse(promptfix.enabled({"adapt_prompt": False}))


if __name__ == "__main__":
    unittest.main()
