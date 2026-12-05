"""Картинки, видео и озвучка: команда движка, ход, отмена, скачивание. Движки заменены заглушками."""
import io
import tarfile
import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace

from lovi.llm import media, store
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
        model = media.find("zimage")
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

    def test_speech_is_joined_into_wav(self):
        made = SimpleNamespace(samples=[0.5] * 2205, sample_rate=22050)
        voice = SimpleNamespace(generate=lambda *a, **k: made)
        with tempfile.TemporaryDirectory() as folder:
            target = str(Path(folder) / "a.wav")
            media.speak(store.Store(folder), "irina", "Раз. Два!", 1.0, target,
                        lambda *_: None, lambda: False, load=lambda _: voice)
            with wave.open(target) as sound:
                self.assertEqual(sound.getnframes(), 2205 * 2 + int(22050 * .18))

    def test_long_text_is_split(self):
        parts = media.sentences("слово " * 200)
        self.assertTrue(len(parts) > 1 and max(map(len, parts)) <= 300)

    def test_language_by_letters(self):
        self.assertEqual(media.language("Привет"), "ru")
        self.assertEqual(media.language("Hello"), "en")
        with self.assertRaises(Failed):
            media.language("Сәлем, қала")

    def test_clone_runs_engine_per_chunk_and_joins(self):
        lines = []

        def popen(line, cwd, **_):
            lines.append(line)
            with wave.open(str(Path(cwd) / line[-1]), "wb") as out:
                out.setnchannels(1)
                out.setsampwidth(2)
                out.setframerate(24000)
                out.writeframes(bytes(2000))
            return Fake(b"")

        Fake.wait = lambda self, timeout=None: self.code
        with tempfile.TemporaryDirectory() as folder:
            models = store.Store(folder)
            place = models.place("qwen3tts")
            place.mkdir(parents=True)
            for _, name, _ in media.find("qwen3tts")["parts"]:
                (place / name).write_bytes(b"x")
            target = str(Path(folder) / "out.wav")
            media.speak_clone(models, "qwen3tts", "Слово в слово. " * 40, "sample.mp3", target,
                              lambda *_: None, lambda: False, binary="llama-tts", popen=popen,
                              convert=lambda *_: None)
            with wave.open(target) as sound:
                self.assertEqual(sound.getnframes(),
                                 1000 * len(lines) + int(24000 * .18) * (len(lines) - 1))
        self.assertGreater(len(lines), 1)
        for flag in ("-m", "--mmproj", "--tts-speaker-file", "--tts-lang"):
            self.assertIn(flag, lines[0])
        self.assertEqual(lines[0][lines[0].index("--tts-lang") + 1], "ru")

    def test_voice_archive_is_unpacked(self):
        class Local(store.Store):
            def _fetch(self, url, target, size, digest, done, total, progress, cancelled):
                with tarfile.open(target, "w:bz2") as box:
                    for name in ("v/model.onnx", "v/tokens.txt"):
                        info = tarfile.TarInfo(name)
                        info.size = 3
                        box.addfile(info, io.BytesIO(b"abc"))

        with tempfile.TemporaryDirectory() as folder:
            models = Local(folder)
            path = models.download("irina", lambda *_: None, lambda: False)
            self.assertTrue(path.endswith("model.onnx"))
            self.assertTrue(models.path("irina"))
            self.assertFalse(list(Path(folder).rglob("*.bz2")))

    def test_every_model_is_described(self):
        for kind, items in media.KINDS.items():
            for model in items:
                self.assertEqual(media.kind_of(model["key"]), kind)
                self.assertTrue(model["about"] and model["tip"] and model["rate"])


if __name__ == "__main__":
    unittest.main()
