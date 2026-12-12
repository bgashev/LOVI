"""Картинки, видео и озвучка: команда движка, ход, отмена, скачивание. Движки заменены заглушками."""
import io
import unittest

from lovi.llm import media
from lovi.toolwork import Cancelled, Failed


class Fake:
    def __init__(self, output, code=0):
        self.stdout, self.code, self.killed = io.BytesIO(output), code, False

    def wait(self):
        return self.code

    def poll(self):
        return self.code

    def kill(self):
        self.killed = True


class Media(unittest.TestCase):
    def test_sizes_keep_shape(self):
        self.assertEqual(media.size_for("1:1", 1024), (1024, 1024))
        self.assertEqual(media.size_for("16:9", 832, 32), (832, 480))
        wide, high = media.size_for("9:16", 1024)
        self.assertTrue(wide < high and wide % 64 == 0)

    def test_command_uses_every_part(self):
        model = media.find("flux2k")
        files = {p.rsplit("/", 1)[-1]: "/m/" + p.rsplit("/", 1)[-1] for _, p, _ in model["parts"]}
        line = media.command("sd-cli", model, files, "кот", "4:5", "out.png", "see.png")
        for flag in ("--diffusion-model", "--vae", "--llm", "--preview-path"):
            self.assertIn(flag, line)
        self.assertEqual(line[line.index("-p") + 1], "кот")

    def test_progress_ignores_loading_bars(self):
        out = b"loading |==| 5/9 - 120MB/s\r |=> | 4/8 - 2.00s/it\r |==| 8/8 - 1.50it/s\n"
        seen = []
        media.run_engine(["sd-cli"], lambda s, c: seen.append((round(s, 2), c)), lambda: False,
                         popen=lambda *a, **k: Fake(out))
        self.assertEqual([c for _, c in seen],
                         ["Загружаю модель", "Рисую: шаг 4 из 8", "Рисую: шаг 8 из 8"])

    def test_failure_and_cancel(self):
        with self.assertRaisesRegex(Failed, "out of memory"):
            media.run_engine(["sd-cli"], lambda *_: None, lambda: False,
                             popen=lambda *a, **k: Fake(b"[ERROR] out of memory\n", 1))
        with self.assertRaises(Cancelled):
            media.run_engine(["sd-cli"], lambda *_: None, lambda: True,
                             popen=lambda *a, **k: Fake(b"", 1))


    def test_every_model_is_described(self):
        for kind, items in media.KINDS.items():
            for model in items:
                self.assertEqual(media.kind_of(model["key"]), kind)
                self.assertTrue(model["about"] and model["tip"] and model["rate"])


if __name__ == "__main__":
    unittest.main()
