"""Доли и такты нейросетью Beat This! small (CPJKU, MIT). Подготовка звука повторяет
оригинал: 22050 Гц, лог-мел 128 полос, 50 кадров в секунду, куски по 30 секунд.
Считается на этом компьютере, нужен только numpy и onnxruntime."""
import numpy as np

from .. import toolwork

NAME = "beat_this_small.onnx"
URL = "https://huggingface.co/Andremi/audioweb-models/resolve/main/analysis/" + NAME + "?download=true"
SIZE = 4915083
SHA = "6d9e1b3ebdb953b0bacf6755e6fa421e04e74709cdbe4abcc6f0e4b432c89f09"

RATE, FFT, HOP, MELS, FPS = 22050, 1024, 441, 128, 50
CHUNK, BORDER = 1500, 6


def ready():
    return toolwork.fetched(NAME, SIZE)


def fetch(progress=toolwork._never, cancelled=toolwork._never, opener=None):
    toolwork.download(URL, NAME, SIZE, SHA, progress, cancelled, opener)


def _bank(lo=30.0, hi=11000.0):
    """Треугольные мел-фильтры по шкале Слейни, без нормировки по площади."""
    log_step = np.log(6.4) / 27

    def to_mel(f):
        return f / (200 / 3) if f < 1000 else 15 + np.log(f / 1000) / log_step

    mels = np.linspace(to_mel(lo), to_mel(hi), MELS + 2)
    points = np.where(mels < 15, mels * (200 / 3), 1000 * np.exp((mels - 15) * log_step))
    slopes = points[None, :] - np.linspace(0, RATE // 2, FFT // 2 + 1)[:, None]
    width = np.diff(points)
    return np.maximum(0, np.minimum(-slopes[:, :-2] / width[:-1],
                                    slopes[:, 2:] / width[1:])).astype(np.float32)


def spectrogram(low):
    """low — моно при 22050 Гц. Возвращает (кадры, 128)."""
    x = np.pad(np.asarray(low, np.float32), FFT // 2, mode="reflect")
    window = (.5 - .5 * np.cos(2 * np.pi * np.arange(FFT) / FFT)).astype(np.float32)
    count, bank, out = 1 + len(low) // HOP, _bank(), []
    for at in range(0, count, 512):
        index = np.arange(at, min(at + 512, count))[:, None] * HOP + np.arange(FFT)
        magnitude = np.abs(np.fft.rfft(x[index] * window, axis=1)) / np.sqrt(FFT)
        out.append(np.log1p(1000 * (magnitude @ bank)))
    return np.concatenate(out).astype(np.float32)


def frames(session, spect, cancelled=lambda: False):
    """Оценки долей и сильных долей по всем кадрам: длинное режется внахлёст."""
    starts = np.arange(-BORDER, len(spect) - BORDER, CHUNK - 2 * BORDER)
    if len(spect) > CHUNK - 2 * BORDER:
        starts[-1] = len(spect) - (CHUNK - BORDER)
    beat, down = np.full(len(spect), -1000.0), np.full(len(spect), -1000.0)
    for start in reversed(starts):      # где куски перекрылись, главнее более ранний
        if cancelled():
            raise toolwork.Cancelled()
        part = spect[max(start, 0):min(start + CHUNK, len(spect))]
        part = np.pad(part, ((max(0, -start), max(0, min(BORDER, start + CHUNK - len(spect)))), (0, 0)))
        found, strong = session.run(None, {"spect": part[None]})
        size = len(found[0]) - 2 * BORDER
        beat[start + BORDER:start + BORDER + size] = found[0][BORDER:-BORDER]
        down[start + BORDER:start + BORDER + size] = strong[0][BORDER:-BORDER]
    return beat, down


def peaks(scores):
    """Вершины выше нуля, не ближе 70 мс друг к другу. Секунды."""
    wide = np.lib.stride_tricks.sliding_window_view(np.pad(scores, 3, constant_values=-1e9), 7)
    found = []
    for frame in np.flatnonzero((scores == wide.max(axis=1)) & (scores > 0)):
        if found and frame - found[-1][-1] <= 1:
            found[-1].append(frame)
        else:
            found.append([frame])
    return np.array([np.mean(group) / FPS for group in found])


def tidy(beats, downs):
    """Ровная сетка из находок сети: (доли, номера сильных долей, долей в такте) или None.

    В тихих местах сеть часто считает вдвое реже и пропускает начало такта: доли
    достраиваются шагом плотных мест, слишком длинные такты делятся."""
    if len(beats) < 8 or len(downs) < 3:
        return None
    base = float(np.percentile(np.diff(beats), 20))
    grid = [float(beats[0])]
    for a, b in zip(beats[:-1], beats[1:]):
        grid += list(np.linspace(a, b, max(1, int(round((b - a) / base))) + 1)[1:])
    grid = np.array(grid)
    at = sorted({int(np.argmin(np.abs(grid - t))) for t in downs})
    lengths, counts = np.unique(np.diff(at), return_counts=True)
    size = int(lengths[counts.argmax()])
    if size not in (2, 3, 4):
        return None
    whole = [at[0]]
    for a, b in zip(at, at[1:]):
        times = int(round((b - a) / size))
        whole += [a + size * k for k in range(1, times)] if times > 1 and (b - a) == size * times else []
        whole.append(b)
    return grid, whole, size


def maker(progress=toolwork._never, cancelled=lambda: False):
    """grid для engine.analyze: докачивает нейросеть при первом разборе.

    None или ошибка — не беда: движок посчитает доли по-старому."""
    if not ready():
        try:
            progress(0.0, "Скачиваю нейросеть ритма, 5 МБ")
            fetch(lambda v: progress(0.0, f"Скачиваю нейросеть ритма: {v:.0%}"), cancelled)
        except toolwork.Failed:
            return None

    def run(low):
        try:
            return grid(low, cancelled=cancelled)
        except toolwork.Cancelled:
            raise
        except Exception:
            return None

    return run


def session(name):
    """Открытая нейросеть из папки моделей."""
    import onnxruntime

    from .. import store
    from ..neural import device

    def options():
        made = onnxruntime.SessionOptions()
        made.log_severity_level = 3
        return made

    return device.Net(store.data_dir() / "models" / name, options)


def grid(low, net=None, cancelled=lambda: False):
    beat, down = frames(net or session(NAME), spectrogram(low), cancelled)
    beats = peaks(beat)
    if not len(beats):
        return None
    downs = peaks(down)
    downs = np.unique([beats[np.argmin(np.abs(beats - t))] for t in downs])
    return tidy(beats, downs)
