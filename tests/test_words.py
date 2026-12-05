import tempfile
import unittest
from pathlib import Path

from lovi.analysis import words
from lovi.llm import store


class WordsTest(unittest.TestCase):
    def test_pieces_join_speech_and_keep_long_pauses_apart(self):
        r = words.RATE
        found = [(1 * r, 3 * r), (int(3.3 * r), 5 * r), (8 * r, 9 * r)]
        joined = words.pieces(found, 10 * r)
        self.assertEqual(len(joined), 2)
        self.assertLessEqual(joined[0][1], joined[1][0])
        long = [(i * 5 * r, (i * 5 + 5) * r) for i in range(10)]
        self.assertTrue(all(b - a <= (words.PIECE + .5) * r for a, b in words.pieces(long, 50 * r)))

    def test_paragraphs_break_on_pause(self):
        got = words.paragraphs([(0, 2, "Привет."), (2.2, 4, "Как дела?"), (7, 8, "Пока."), (9, 9.5, " ")])
        self.assertEqual([p["text"] for p in got], ["Привет. Как дела?", "Пока."])
        self.assertIn("00:00:07,000 --> 00:00:08,000\nПока.", words.srt({"paragraphs": got}))

    def test_language_by_letters(self):
        self.assertEqual(words.language_of("сегодня хорошая погода"), "ru")
        self.assertEqual(words.language_of("бүгін ауа райы өте жақсы"), "kk")
        self.assertEqual(words.language_of("the weather is nice"), "en")

    def test_proofreading_may_not_change_words(self):
        self.assertTrue(words.faithful("ну вот все готово", "Ну вот, всё готово."))
        self.assertTrue(words.faithful("это по прежнему рассписание", "Это по-прежнему расписание."))
        self.assertFalse(words.faithful("мы не поедем", "Мы поедем."))
        self.assertFalse(words.faithful("встреча в 15 часов", "Встреча в 16 часов."))
        self.assertFalse(words.faithful("кот спит", "Кот дремлет."))
        result = {"paragraphs": [{"text": "кот спит"}, {"text": "пес лает"}]}
        answers = iter(["Кот спит.", "Собака лает."])
        got = words.proofread(result, lambda *_: next(answers))
        self.assertEqual([p["text"] for p in got["paragraphs"]], ["Кот спит.", "пес лает"])
        self.assertEqual(got["refused"], 1)

    def test_models_and_downloads(self):
        self.assertEqual(words.needed("auto"), (words.hear.KEY, "stt-ru"))
        files = store.downloads(words.RUSSIAN)
        self.assertEqual([name for _, name, _, _ in files][-1], "silero_vad.onnx")
        self.assertEqual(len(store.downloads(words.SPEECH)), 1)
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(words.missing(store.Store(folder), "ru"), ["stt-ru"])
            path = Path(folder) / "a" / "b.json"
            words.save(path, {"language": "ru", "paragraphs": [{"text": "x"}]})
            self.assertEqual(words.load_saved(path)["language"], "ru")

    def test_chat_asks(self):
        self.assertEqual(words.wanted("Расшифруй это видео")["language"], "auto")
        self.assertEqual(words.wanted("")["brief"], False)
        self.assertTrue(words.wanted("перескажи, о чём запись")["brief"])
        self.assertEqual(words.wanted("переведи в текст, запись на казахском")["language"], "kk")
        self.assertTrue(words.wanted("сделай текст из записи без ошибок")["proof"])
        for other in ("убери голос", "сконвертируй в mp3", "напиши ноты", "сожми видео"):
            self.assertIsNone(words.wanted(other), other)


if __name__ == "__main__":
    unittest.main()
