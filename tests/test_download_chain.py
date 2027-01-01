"""«Скачай mp3 и обрежь…» из чата и повтор скачивания при обрыве защищённого соединения."""
import tempfile
import unittest
from pathlib import Path

from lovi import engine
from lovi.llm import skills

LINK = "https://www.youtube.com/watch?v=ujrBG09lcYY "
SSL = "[youtube] x: Unable to download API page: [SSL: INVALID_SESSION_ID] invalid session id (_ssl.c:1032) (caused by SSLError())"


class Words(unittest.TestCase):
    def test_cut_in_words(self):
        for words in ("Скачай это в формате mp3 и обреж с 0:00, до 10 минут и выдай мне mp3 файл готовый",
                      "скачай mp3 и обрежь с начала до 10 минут", "скачай mp3 с 0 до 10 минут", "скачай mp3 с 0:00 до 10:00"):
            (key, args), = skills.understand(LINK + words)
            self.assertEqual((key, args["what"], args.get("cut")), ("download", "audio", [0, 600]), words)

    def test_units(self):
        self.assertEqual(skills._trim_args("с 1 минуты до 2 минут"), {"start": 60, "end": 120})
        self.assertEqual(skills._trim_args("с 5 по 20 сек"), {"start": 5, "end": 20})


class Retry(unittest.TestCase):
    def job(self, fails):
        folder = tempfile.mkdtemp()
        job = engine.Job(LINK.strip(), "mp3", {"folder": folder}, lambda state: None)
        seen = []

        def video(_folder, *a, **k):
            seen.append(job.stable)
            if len(seen) <= fails:
                raise RuntimeError(SSL)
            job.files.append(str(Path(folder) / "a.mp3"))
        job._video = video
        job.cancel.wait = lambda seconds: None
        return job, seen

    def test_second_connection_works(self):
        job, seen = self.job(2)
        self.assertEqual(len(job.run()), 1)
        self.assertEqual(seen, [False, False, True])

    def test_says_it_plainly(self):
        job, seen = self.job(9)
        with self.assertRaises(engine.Failure) as caught:
            job.run()
        self.assertEqual(len(seen), 3)
        self.assertIn("Защищённое соединение", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
