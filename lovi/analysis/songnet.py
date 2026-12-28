"""Ноты из настоящих песен нейросетью MuScriptor (Mirelo × Kyutai × IRCAM, 2026).

Rouard, Krause, Roebel, Simon-Gabriel, Défossez. «MuScriptor: An Open Model for Multi-Instrument Music
Transcription», arXiv:2607.08168. Код авторов — MIT, веса — CC BY-NC 4.0 (только некоммерческое
использование); перевод в ONNX — fpp-ableton/muscriptor-onnx. LOVI с авторами не связана.

Слушает микс целиком и называет инструмент каждой ноты: голос, бас, гитары, клавиши, ударные.
Работает кусками по пять секунд; ноты, которые звучат на стыке, передаются следующему куску."""
import numpy as np

from .. import cores, toolwork

BASE = "https://huggingface.co/fpp-ableton/muscriptor-onnx/resolve/main/medium/"
CARD = "https://huggingface.co/MuScriptor/muscriptor-medium"
COND = ("muscriptor-medium-cond.onnx", "cond.onnx", 25121019,
        "27a26d8339ab971558f2402d303a1c9533a310678d34834f9aefe13fb6484c3f")
BODY = ("muscriptor-medium-lm.onnx", "lm-int8.onnx", 315231060,
        "514409bb224d02850b8ce4f14336c58a8c6dc38470417ec7fb29c80951c1c104")
MEGABYTES = 340
AGREED = "muscriptor_terms"         # настройка: человек принял условия авторов
TERMS = ("Модель MuScriptor можно использовать только некоммерчески и только для музыки, на которую у тебя "
         "есть права. Авторы: Mirelo и Kyutai, лицензия CC BY-NC 4.0.")
RATE, SECONDS, FPS = 16000, 5, 100
PIECE = RATE * SECONDS
LONGEST = 2000                      # знаков на кусок: больше бывает только при сбое
# словарь модели по порядку: PAD, EOS, UNK, сдвиги времени, высоты, сила, лига, инструменты, ударные
EOS, SHIFT, PITCH, POWER, TIE, PROGRAM, DRUM, WORDS = 1, 3, 1004, 1132, 1134, 1135, 1265, 1393
VOICE = 52                          # «голос»


def ready():
    return all(toolwork.fetched(name, size) for name, _, size, _ in (COND, BODY))


def fetch(progress=toolwork._never, cancelled=toolwork._never, opener=None):
    total, done = COND[2] + BODY[2], 0
    for name, source, size, sha in (COND, BODY):
        toolwork.download(BASE + source + "?download=true", name, size, sha,
                          lambda v, size=size, done=done: progress((done + v * size) / total), cancelled, opener)
        done += size


class Tracker:
    """Знаки модели → ноты. Правила как у авторов: в начале куска перечислены ноты, которые ещё
    звучат, всё остальное на стыке закрывается."""

    def __init__(self):
        self.open, self.notes = {}, []
        self.begin = self.tick = 0
        self.limit = self.program = self.power = None
        self.prologue, self.broken, self.ties = False, False, set()

    def close(self, key, tick):
        start = self.open.pop(key)
        self.notes.append((start / FPS, max(tick, start + 1) / FPS, key[1], key[0]))

    def close_all(self, tick):
        for key in list(self.open):
            self.close(key, tick)

    def chunk(self, begin, limit):
        if self.prologue:           # прошлый кусок оборвался, не досчитав звучащие ноты
            self.close_all(self.begin)
        self.begin = self.tick = begin
        self.limit, self.program, self.power = limit, None, None
        self.prologue, self.broken, self.ties = True, False, set()

    def feed(self, word):
        if self.prologue:
            if word == TIE:
                self.prologue, self.power = False, None
                for key in [k for k in self.open if k not in self.ties]:
                    self.close(key, self.begin)
            elif SHIFT <= word < PITCH:
                self.prologue, self.broken = False, True
                self.close_all(self.begin)
            elif PROGRAM <= word < DRUM:
                self.program = word - PROGRAM
            elif PITCH <= word < POWER and self.program is not None:
                self.ties.add((self.program, word - PITCH))
            return
        if self.broken:
            return
        if SHIFT < word < PITCH:
            self.tick = self.begin + word - SHIFT
        elif PROGRAM <= word < DRUM:
            self.program = word - PROGRAM
        elif POWER <= word < TIE:
            self.power = word - POWER
        elif PITCH <= word < POWER and self.program is not None and self.power is not None:
            if self.limit is not None and self.tick >= self.limit:
                return
            key = (self.program, word - PITCH)
            if key in self.open:
                self.close(key, self.tick)
            if self.power:
                self.open[key] = self.tick

    def prompt(self):
        """Начало следующего куска: какие ноты ещё звучат."""
        words, before = [], None
        for program, pitch in sorted(self.open):
            if program != before:
                words.append(PROGRAM + program)
                before = program
            words.append(PITCH + pitch)
        return words + [TIE]


class Net:
    """Две сети: «слух» (кусок звука → описание) и «письмо» (описание → знаки по одному)."""

    def __init__(self, cond=None, body=None):
        import onnxruntime as ort

        from .. import store
        folder = store.models_dir()

        def make(path):
            options = ort.SessionOptions()
            options.log_severity_level = 3
            options.enable_cpu_mem_arena = False
            options.intra_op_num_threads = cores.calm()
            return ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])
        self.ort = ort
        self.cond, self.body = make(cond or folder / COND[0]), make(body or folder / BODY[0])
        self.layers, self.heads, self.wide, self.first = 24, 16, 1024, 1395

    def value(self, array):
        return self.ort.OrtValue.ortvalue_from_numpy(array)

    def write(self, piece, prompt, emit, cancelled):
        nobody = np.array([[-1]], np.int64)
        prefix = self.value(self.cond.run(None, {"audio": piece[None], "instrument": nobody, "dataset": nobody})[0])
        empty = np.zeros((self.layers, 1, 0, self.heads, 64), np.float32)
        past_k, past_v = self.value(empty), self.value(empty)
        nothing = self.value(np.zeros((1, 0, self.wide), np.float32))
        words = [self.first, *prompt]
        for word in prompt:
            emit(word)
        for step in range(LONGEST):
            if step % 16 == 0 and cancelled():
                raise toolwork.Cancelled()
            # память модели не гоняем через numpy: к концу куска она весит больше ста мегабайт
            odds, past_k, past_v = self.body.run_with_ort_values(
                ["logits", "present_k", "present_v"],
                {"tokens": self.value(np.array([words], np.int64)), "prefix": prefix,
                 "past_k": past_k, "past_v": past_v})
            word = int(odds.numpy().reshape(-1)[:WORDS].argmax())
            if word == EOS:
                return
            emit(word)
            words, prefix = [word], nothing


def resample(audio):
    """(2, N) при 44100 Гц → моно при 16000 Гц."""
    from scipy.signal import resample_poly
    return resample_poly(np.asarray(audio).mean(axis=0), 160, 441).astype(np.float32)


def transcribe(audio, net, progress=lambda _: None, cancelled=lambda: False):
    """[(начало, конец, midi, программа)] — всё, кроме ударных."""
    x = resample(audio)
    count, step, tracker = max(1, -(-len(x) // PIECE)), SECONDS * FPS, Tracker()
    for i in range(count):
        if cancelled():
            raise toolwork.Cancelled()
        piece = x[i * PIECE:(i + 1) * PIECE]
        piece = np.pad(piece, (0, PIECE - len(piece)))
        tracker.chunk(i * step, (i + 1) * step if i + 1 < count else None)
        net.write(piece, tracker.prompt() if i else [], tracker.feed, cancelled)
        progress((i + 1) / count)
    tracker.close_all(int(len(x) / RATE * FPS))
    return sorted(tracker.notes)
