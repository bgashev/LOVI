"""Диктовка: GigaAM Multilingual-v2 (русский, казахский, английский) считает сам компьютер.

Распознавание и признаки повторяют multi_client.py из пакета
ai-babai/gigaam-multilingual-v2-onnx (лицензия MIT, веса GigaAM: Copyright (c) Giga).
Модель читает фразу целиком (до 30 секунд), поэтому «живой» текст получается так: открытую
фразу перечитываем по кругу, а на паузе закрываем её и начинаем следующую."""
import json
import threading
from pathlib import Path

from ..lazynp import np

from ..toolwork import Failed

KEY = "hear-gigaam-v2"
REPO = "ai-babai/gigaam-multilingual-v2-onnx"
FILES = ("manifest.json", "config.json", "multilingual_v2_rnnt_mel.npz",
         "multilingual_v2_rnnt_e2e_tokenizer.model", "multilingual_v2_rnnt_raw_tokenizer.model",
         "multilingual_v2_rnnt_advance.onnx", "multilingual_v2_rnnt_encoder.int4.onnx")
MODEL = {"key": KEY, "repo": REPO, "name": "Распознавание речи",
         "parts": [(REPO, "int4/" + name, 0) for name in FILES]}
SIZE = "520 МБ"
RATE = 16000
LONGEST = 26 * RATE   # дольше фразу не копим
PAUSE = .7            # секунд тишины — фраза закончена
QUIET = .008          # тише этого (RMS) голоса нет; подстраивается под шум микрофона
SOFT = 12 * RATE      # открытую фразу дольше этого режем по ближайшей паузе: так прочтение не тормозит


def find(key):
    return MODEL if key == KEY else None


class Recognizer:
    def __init__(self, folder):
        try:
            import onnxruntime as ort
            import sentencepiece as spm
        except ImportError as error:
            raise Failed("не хватает компонента распознавания речи") from error
        folder = Path(folder)
        try:
            manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
            config = json.loads((folder / "config.json").read_text(encoding="utf-8"))["cfg"]
            prefix = manifest["model_name"]
            self.heads = manifest["head_order"]
            self.pre = config["preprocessor"]
            language = config["language_conditioning"]
            self.slots = {code: i for i, code in enumerate(["auto", *language["languages"]])}
            self.num_slots = language["num_slots"]
            with np.load(folder / f"{prefix}_mel.npz") as mel:
                self.window, self.bank = mel["window"], mel["filterbank"]
            self.head = "e2e" if "e2e" in self.heads else self.heads[0]  # со знаками препинания
            self.words = spm.SentencePieceProcessor(
                model_file=str(folder / f"{prefix}_{self.head}_tokenizer.model"))
            options = ort.SessionOptions()
            options.intra_op_num_threads = 3
            options.add_session_config_entry("session.intra_op.allow_spinning", "0")

            def session(name):
                return ort.InferenceSession(str(folder / name), sess_options=options,
                                            providers=["CPUExecutionProvider"])

            self.encoder = session(f"{prefix}_encoder.int4.onnx")
            self.advance = session(f"{prefix}_advance.onnx")
            self.inputs = self.encoder.get_inputs()
        except Exception as error:
            raise Failed("модель распознавания не открылась, скачай её ещё раз") from error

    def __call__(self, audio):
        length = self.pre["win_length"]
        if audio.size < max(length, RATE * 3 // 10):   # короче трети секунды ловить нечего
            return ""
        frames = np.lib.stride_tricks.sliding_window_view(audio, length)[
            ::self.pre["hop_length"]]
        spectrum = np.fft.rfft(frames * self.window, n=self.pre["n_fft"])
        power = spectrum.real ** 2 + spectrum.imag ** 2
        mel = np.log(np.clip(power @ self.bank, 1e-9, 1e9)).T[None, :, :]
        kinds = [np.float16 if i.type == "tensor(float16)" else np.float32 for i in self.inputs]
        language = np.zeros((1, self.num_slots), dtype=kinds[2])
        language[0, self.slots["auto"]] = 1
        values = (mel.astype(kinds[0]), np.array([mel.shape[-1]], dtype=np.int64), language)
        lengths, projected = self.encoder.run(
            None, {node.name: value for node, value in zip(self.inputs, values)})
        (tokens,) = self.advance.run(None, {"projected": projected, "lengths": lengths})
        row = tokens.transpose(1, 2, 0)[:, 0, :][self.heads.index(self.head)]
        return self.words.decode(row[row >= 0].tolist()).strip()


def loudness(audio, step=RATE // 20):
    """RMS по отрезкам в 50 мс."""
    count = audio.size // step
    if not count:
        return np.zeros(0)
    return np.sqrt(np.mean(audio[:count * step].reshape(count, step) ** 2, axis=1))


def threshold(levels):
    """Порог тишины по самому микрофону: у тихого он ниже, у шумного выше."""
    if len(levels) < 20:
        return QUIET
    floor = float(np.percentile(levels, 15))
    return float(np.clip(floor * 3, QUIET * .5, QUIET * 2.5))


def shared(a, b):
    """Сколько слов в начале совпадает: их уже можно не считать черновыми."""
    count = 0
    for x, y in zip(a, b):
        if x != y:
            break
        count += 1
    return count


class Dictation:
    """Звук копится из окна, фразы закрываются здесь. step() зовёт фоновый поток."""

    def __init__(self, recognize):
        self.recognize = recognize
        self.lock = threading.Lock()
        self.audio = np.zeros(0, np.float32)
        self.done = []   # слова закрытых фраз
        self.last = []   # прошлое прочтение открытой фразы

    def feed(self, chunk):
        with self.lock:
            self.audio = np.concatenate((self.audio, chunk.astype(np.float32)))

    def _drop(self, count):
        with self.lock:
            self.audio = self.audio[count:]
        self.last = []

    def step(self, final=False):
        """(твёрдые слова, черновые слова)."""
        while True:
            with self.lock:
                audio = self.audio[:LONGEST]
                more = self.audio.size > LONGEST
            levels = loudness(audio)
            quiet = threshold(levels)
            voiced = np.nonzero(levels > quiet)[0]
            if not voiced.size:  # одна тишина: модели её не показываем, чтобы не выдумывала
                if audio.size > RATE:
                    self._drop(audio.size - RATE // 2)
                return list(self.done), []
            quiet_tail = (len(levels) - 1 - voiced[-1]) / 20
            close = final or more or audio.size >= LONGEST or quiet_tail >= PAUSE
            if not close and audio.size < RATE // 2:
                return list(self.done), []
            if not close and audio.size >= SOFT:   # длинная фраза: режем по последней паузе
                half = min(60, len(levels) // 2)   # режем не раньше чем через 3 секунды
                dips = np.nonzero(levels[half:] <= quiet * 1.5)[0]
                if dips.size:
                    cut = (half + int(dips[-1]) + 1) * (RATE // 20)
                    self.done += self.recognize(audio[:cut]).split()
                    self._drop(cut)
                    continue
            words = self.recognize(audio).split()
            if close:
                self.done += words
                self._drop(audio.size)
                if more:
                    continue
                return list(self.done), []
            firm = shared(self.last, words)
            self.last = words
            return self.done + words[:firm], words[firm:]
