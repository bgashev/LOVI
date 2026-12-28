"""Аккорды нейросетью BTC (jayg996/BTC-ISMIR19, MIT), 170 видов.

Подготовка звука повторяет оригинал: 22050 Гц, constant-Q 144 полосы по 24 на октаву,
шаг 2048, кусками по 10 секунд (108 кадров), логарифм и общая нормировка."""
from ..lazynp import np

from .. import toolwork

NAME = "btc_large_voca.onnx"
URL = "https://huggingface.co/Andremi/audioweb-models/resolve/main/analysis/" + NAME + "?download=true"
SIZE = 6472890
SHA = "3576d3a52628e130252af8b70378dbbd2f678efe27c9dd520930d671055bad2a"

RATE, HOP, BINS, OCTAVE, FMIN, FFT = 22050, 2048, 144, 24, 32.70319566257483, 32768
PIECE, FRAMES = 220500, 108
MEAN, STD = -2.2279878897355596, 1.7191329394436938
# порядок видов внутри каждой ноты и во что он превращается у нас
QUALITIES = ("m", "", "dim", "", "m", "", "m7", "m", "maj7", "7", "dim", "dim", "sus2", "sus4")
CLASSES = 12 * len(QUALITIES) + 2     # в конце «неизвестно» и «нет аккорда»


def ready():
    return toolwork.fetched(NAME, SIZE)


def fetch(progress=toolwork._never, cancelled=toolwork._never, opener=None):
    toolwork.download(URL, NAME, SIZE, SHA, progress, cancelled, opener)


def mapping():
    """(170, состояний + 1): куда складывается вероятность каждого вида нейросети."""
    from . import harmony
    kinds = [kind for kind, _ in harmony.KINDS]
    table = np.zeros((CLASSES, len(harmony.CHORDS) + 1), np.float32)
    for i in range(CLASSES - 2):
        root, quality = divmod(i, len(QUALITIES))
        table[i, root * len(kinds) + kinds.index(QUALITIES[quality])] = 1
    table[CLASSES - 2:, -1] = 1
    return table


def _kernels():
    ratio = (2 ** (2 / OCTAVE) - 1) / (2 ** (2 / OCTAVE) + 1)
    out = np.zeros((BINS, FFT // 2 + 1), np.complex64)
    for k in range(BINS):
        freq = FMIN * 2 ** (k / OCTAVE)
        length = RATE / (freq * ratio)
        n = np.arange(int(-length // 2), int(length // 2))
        window = np.hanning(len(n) + 1)[:-1]
        wave = np.zeros(FFT, np.complex128)
        wave[(n + FFT // 2) % FFT] = (window * np.sqrt(length) / window.sum()
                                      * np.exp(2j * np.pi * freq * n / RATE))
        out[k] = np.conj(np.fft.fft(wave))[:FFT // 2 + 1] / FFT
    return out


def features(low, cancelled=lambda: False):
    """low — моно при 22050 Гц. (кадры, 144) и время каждого кадра в секундах."""
    kernels, spectra, times = _kernels(), [], []
    for start in range(0, len(low), PIECE):
        if cancelled():
            raise toolwork.Cancelled()
        piece = np.pad(np.asarray(low[start:start + PIECE], np.float32), FFT // 2)
        count = 1 + (len(piece) - FFT) // HOP
        frames = np.stack([piece[i * HOP:i * HOP + FFT] for i in range(count)])
        spectra.append(np.abs(np.fft.rfft(frames, axis=1).astype(np.complex64) @ kernels.T))
        times.append((start + np.arange(count) * HOP) / RATE)
    spectra = np.concatenate(spectra)
    return ((np.log(spectra + 1e-6) - MEAN) / STD).astype(np.float32), np.concatenate(times)


def listen(low, session, cancelled=lambda: False):
    """Вероятности наших состояний по кадрам: ((кадры, состояний + 1), времена)."""
    feat, times = features(low, cancelled)
    count = len(feat)
    feat = np.pad(feat, ((0, -count % FRAMES), (0, 0))).reshape(-1, FRAMES, BINS)
    logits = []
    for piece in feat:
        if cancelled():
            raise toolwork.Cancelled()
        logits.append(session.run(None, {"feature": piece[None]})[0][0])
    logits = np.concatenate(logits)[:count]
    odds = np.exp(logits - logits.max(axis=1, keepdims=True))
    odds /= odds.sum(axis=1, keepdims=True)
    return odds.astype(np.float32) @ mapping(), times


def per_beat(odds, times, edges):
    """Средние вероятности на каждой доле."""
    rows = []
    for a, b in zip(edges[:-1], edges[1:]):
        first, last = np.searchsorted(times, [a, b])
        first = min(int(first), len(odds) - 1)
        rows.append(odds[first:max(int(last), first + 1)].mean(axis=0))
    return np.array(rows)


def maker(progress=toolwork._never, cancelled=lambda: False):
    """chords для engine.analyze: докачивает нейросеть при первом разборе.

    None или ошибка — не беда: движок подберёт аккорды по-старому."""
    from . import beatnet
    if not ready():
        try:
            progress(0.0, "Скачиваю нейросеть аккордов, 6 МБ")
            fetch(lambda v: progress(0.0, f"Скачиваю нейросеть аккордов: {v:.0%}"), cancelled)
        except toolwork.Failed:
            return None

    def run(low):
        try:
            return listen(low, beatnet.session(NAME), cancelled)
        except toolwork.Cancelled:
            raise
        except Exception:
            return None

    return run
