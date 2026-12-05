"""Ноты рояля нейросетью Transkun V2 (Yujia Yan, MIT): с нажатиями педали и силой удара.

Веса в ONNX: huggingface.co/TuesdayCrowd/transkun-onnx. Спектр, разбор оценок и сшивка кусков
повторяют оригинал (transkun/ModelTransformer.py), здесь на numpy."""
import math

import numpy as np

from .. import toolwork

_BASE = "https://huggingface.co/TuesdayCrowd/transkun-onnx/resolve/main/"
MAIN = ("transkun.onnx", 53391226, "6d6960ecbce5c3d51051ebc1ebdeec4d3018ea6cfd360fb1ae96359aa7a075a3")
HEADS = ("transkun-heads.onnx", 3422740, "f609f53fbb4df0a2165f941aff1d5a1c1063ba40aaa699365448dca5d9f3544d")
MEGABYTES = round((MAIN[1] + HEADS[1]) / 1e6)

RATE, HOP, WINDOW, MELS = 44100, 1024, 4096, 229
SEGMENT, SHIFT = 16 * RATE, 8                       # кусок в отсчётах и шаг в секундах
STEP = math.ceil(SHIFT * RATE / HOP) * HOP
PAD = (16 - SHIFT) * RATE
LAST = round(SEGMENT / HOP)
SUSTAIN, SOFT = -64, -67
SYMBOLS = [SUSTAIN, SOFT] + list(range(21, 109))
# пять гауссовых окон, подобранных при обучении (ширина и середина до сигмоиды)
_SIGMA = (-1.1706887483596802, -0.8110867142677307, 0.6248952746391296, -0.6810300946235657,
          -1.212547779083252)
_CENTER = (-0.6510074734687805, -0.2153073400259018, -0.031593162566423416, 0.3345024585723877,
           0.9446282386779785)


def ready():
    return all(toolwork.fetched(name, size) for name, size, _ in (MAIN, HEADS))


def fetch(progress=toolwork._never, cancelled=toolwork._never, opener=None):
    total, done = MAIN[1] + HEADS[1], 0
    for name, size, sha in (MAIN, HEADS):
        toolwork.download(_BASE + name + "?download=true", name, size, sha,
                          lambda v, d=done, s=size: progress((d + v * s) / total), cancelled, opener)
        done += size


def windows():
    """(6, 4096): окно Ханна и пять гауссовых."""
    x = np.arange(WINDOW, dtype=np.float64)
    sigmoid = lambda v: 1 / (1 + np.exp(-np.asarray(v)))
    out = [.5 - .5 * np.cos(2 * np.pi * x / WINDOW)]
    for sigma, center in zip(sigmoid(_SIGMA), sigmoid(_CENTER)):
        out.append(np.exp(-.5 * ((x - WINDOW * center) / (sigma * WINDOW / 2)) ** 2))
    return np.array(out, np.float32)


def melbank(low=30.0, high=8000.0):
    """(2049, 229) — как torchaudio.functional.melscale_fbanks (шкала HTK, без нормировки)."""
    mel = lambda f: 2595.0 * math.log10(1.0 + f / 700.0)
    freqs = np.linspace(0, RATE // 2, WINDOW // 2 + 1, dtype=np.float32)
    points = np.linspace(mel(low), mel(high), MELS + 2, dtype=np.float32)
    points = 700.0 * (10.0 ** (points / 2595.0) - 1.0)
    width = points[1:] - points[:-1]
    slopes = points[None, :] - freqs[:, None]
    return np.maximum(0, np.minimum(-slopes[:, :-2] / width[:-1],
                                    slopes[:, 2:] / width[1:])).astype(np.float32)


def features(piece, wins=None, bank=None):
    """piece — (каналы, отсчёты). Возвращает (1, кадры, 229, 6)."""
    wins = windows() if wins is None else wins
    bank = melbank() if bank is None else bank
    count = math.ceil(piece.shape[1] / HOP) + 1
    right = (count - 1) * HOP + WINDOW // 2 - piece.shape[1]
    x = np.pad(np.asarray(piece, np.float32), ((0, 0), (WINDOW // 2, right)))
    frames = np.stack([np.lib.stride_tricks.sliding_window_view(c, WINDOW)[::HOP][:count] for c in x])
    mean = float(frames.mean(dtype=np.float64))
    spread = math.sqrt(sum(float(np.square(c - np.float32(mean), dtype=np.float64).sum())
                           for c in frames) / (frames.size - 1))
    out = np.zeros((count, MELS, len(wins)), np.float32)
    scale = np.float32(1 / (spread + 1e-8))
    for at in range(0, count, 128):                  # по частям: бережём память
        part = (frames[:, at:at + 128] - np.float32(mean)) * scale
        for k, window in enumerate(wins):
            spectrum = np.fft.rfft(part * window, axis=-1, norm="ortho")
            power = (spectrum.real ** 2 + spectrum.imag ** 2).mean(axis=0).astype(np.float32)
            out[at:at + 128, :, k] = power @ bank
    floor = math.log(1e-5)
    return ((np.log(out + 1e-5) - floor) / -floor).astype(np.float32)[None]


def viterbi(score, forced):
    """score[конец, начало, дорожка] → для каждой дорожки [(начало, конец)] без наложений."""
    length, _, tracks = score.shape
    by_begin = np.ascontiguousarray(score.transpose(1, 0, 2))
    diag = score[np.arange(length), np.arange(length)]          # (кадры, дорожки)
    best = np.zeros((length, tracks), np.float32)
    jump = np.zeros((length, tracks), np.int32)                 # −1 — пропуск кадра
    best[-1] = diag[-1] * (diag[-1] > 0)
    column = np.arange(tracks)
    for at in range(length - 2, -1, -1):
        options = np.concatenate([best[at + 1:at + 2], best[at + 1:] + by_begin[at, at + 1:]])
        pick = options.argmax(axis=0)
        jump[at] = pick - 1
        best[at] = options[pick, column] + diag[at] * (diag[at] > 0)
    found = []
    for track in range(tracks):
        at, out = forced[track], []
        while at < length - 1:
            step = int(jump[at, track])
            if diag[at, track] > 0:
                out.append((at, at))
            if step < 0:
                at += 1
            else:
                end = at + step + 1
                out.append((at, end))
                at = end
        if diag[-1, track] > 0:
            out.append((length - 1, length - 1))
        found.append(out)
    return found


def _bernoulli(logits):
    """Среднее непрерывного распределения Бернулли."""
    p = np.clip(1 / (1 + np.exp(-logits.astype(np.float64))), 1.2e-7, 1 - 1.2e-7)
    near = (p > .499) & (p < .501)
    safe = np.where(near, .4, p)
    far = safe / (2 * safe - 1) + 1 / (np.log1p(-safe) - np.log(safe))
    x = p - .5
    return np.where(near, .5 + (1 / 3 + 16 / 45 * x * x) * x, far)


def segment(piece, forced, main, heads, wins=None, bank=None):
    """Ноты одного куска (время от его начала) и где продолжать каждую дорожку."""
    score, context = main.run(["S", "ctx"], {"featuresBatch": features(piece, wins, bank)})
    length = score.shape[0]
    score = score.reshape(length, length, len(SYMBOLS))
    context = context.reshape(len(SYMBOLS), length, -1)
    paths = viterbi(score, forced)
    spots = [(track, a, b) for track, path in enumerate(paths) for a, b in path]
    if not spots:
        return [], [0] * len(SYMBOLS)
    index = np.array(spots)
    a, b = context[index[:, 0], index[:, 1]], context[index[:, 0], index[:, 2]]
    loud, fine = heads.run(["velLogits", "ofRaw"], {"attr": np.concatenate([a, b, a * b], axis=1)})
    velocity = loud.argmax(axis=1)
    shift = np.clip((_bernoulli(fine[:, :2]) - .5) / .99, -.5, .5)
    present = fine[:, 2:] > 0
    notes, tail, n, frame = [], [], 0, HOP / RATE
    for track, path in enumerate(paths):
        end_before, kept = 0.0, 0
        for first, final in path:
            start = max((first + float(shift[n, 0])) * frame, end_before)
            end = max((final + float(shift[n, 1])) * frame, start + 1e-8)
            end_before = end
            onset = first > 0 or bool(present[n, 0])
            offset = final < LAST or bool(present[n, 1])
            notes.append({"start": start, "end": end, "pitch": SYMBOLS[track],
                          "velocity": int(velocity[n]), "onset": onset, "offset": offset})
            if offset:
                kept = final
            n += 1
        tail.append(kept)
    notes.sort(key=lambda x: (x["start"], x["end"], x["pitch"]))
    return notes, tail


def transcribe(audio, main, heads, progress=lambda _: None, cancelled=lambda: False):
    """audio — (каналы, отсчёты) при 44100 Гц. [{"start", "end", "pitch", "velocity", …}]."""
    x = np.pad(np.asarray(audio, np.float32), ((0, 0), (PAD, PAD)))
    wins, bank = windows(), melbank()
    forced = [PAD // HOP] * len(SYMBOLS)
    kinds = {}
    places = range(0, x.shape[1], STEP)
    for number, at in enumerate(places):
        if cancelled():
            raise toolwork.Cancelled()
        piece = x[:, at:at + SEGMENT]
        if piece.shape[1] < SEGMENT:
            piece = np.pad(piece, ((0, 0), (0, SEGMENT - piece.shape[1])))
        notes, tail = segment(piece, forced, main, heads, wins, bank)
        forced = [max(k - STEP // HOP, 0) for k in tail]
        begin = at / RATE - (16 - SHIFT)
        for note in notes:
            note["start"] = max(note["start"] + begin, 0)
            note["end"] = max(note["end"] + begin, note["start"])
            line = kinds.setdefault(note["pitch"], [])
            if line and note["start"] < line[-1]["end"]:      # та же нота из соседнего куска
                if note["onset"]:
                    line[-1] = note
                else:
                    line[-1]["offset"] = note["offset"]
                    line[-1]["end"] = max(note["end"], line[-1]["end"])
                continue
            if note["onset"]:
                line.append(note)
        progress((number + 1) / len(places))
    found = []
    for line in kinds.values():
        if line:
            line[-1]["offset"] = True
        kept = [n for n in line if n["offset"]]
        for before, after in zip(kept, kept[1:]):
            before["end"] = min(before["end"], after["start"])
        found += [n for n in kept if n["start"] < n["end"]]
    return sorted(found, key=lambda x: (x["start"], x["end"], x["pitch"]))


def sessions():
    """(главная сеть, довесок). Без запаса памяти: иначе расчёт занимает на гигабайт больше."""
    import onnxruntime

    from .. import store
    from ..neural import device

    def options():
        made = onnxruntime.SessionOptions()
        made.log_severity_level = 3
        made.enable_cpu_mem_arena = False
        return made

    return tuple(device.Net(store.data_dir() / "models" / item[0], options) for item in (MAIN, HEADS))


def listen(audio, main, heads, progress=lambda _: None, cancelled=lambda: False):
    """(ноты [[начало с, конец с, midi, сила]], педаль [[начало с, конец с]])."""
    events = transcribe(audio, main, heads, progress, cancelled)
    # сила — в тех же пределах, что у быстрой нейросети: услышанному здесь можно верить
    notes = [[round(e["start"], 3), round(e["end"], 3), e["pitch"],
              round(.35 + .65 * e["velocity"] / 127, 3)] for e in events if e["pitch"] > 0]
    pedal = [[round(e["start"], 3), round(e["end"], 3)] for e in events if e["pitch"] == SUSTAIN]
    return notes, pedal
