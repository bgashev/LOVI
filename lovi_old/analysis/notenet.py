"""Ноты из звука нейросетью Basic Pitch (Spotify, Apache-2.0).

Нарезка звука и сборка нот повторяют оригинал (basic_pitch/inference.py и note_creation.py)."""
import numpy as np

from .. import toolwork

NAME = "basic_pitch_nmp.onnx"
URL = "https://huggingface.co/Andremi/audioweb-models/resolve/main/analysis/" + NAME + "?download=true"
SIZE = 230444
SHA = "2c3c1d144bfa61ad236e92e169c13535c880469a12a047d4e73451f2c059a0ec"

RATE, HOP, LENGTH, FRAMES, EDGE, LOWEST = 22050, 256, 22050 * 2 - 256, 172, 15, 21
STEP = LENGTH - 2 * EDGE * HOP
OUTPUTS = ["StatefulPartitionedCall:1", "StatefulPartitionedCall:2"]   # звучание и атаки


def ready():
    return toolwork.fetched(NAME, SIZE)


def fetch(progress=toolwork._never, cancelled=toolwork._never, opener=None):
    toolwork.download(URL, NAME, SIZE, SHA, progress, cancelled, opener)


def activations(low, session, progress=lambda _: None, cancelled=lambda: False):
    """(кадры, 88) звучания и атак для моно при 22050 Гц."""
    x = np.concatenate([np.zeros(EDGE * HOP, np.float32), np.asarray(low, np.float32)])
    frames, onsets = [], []
    for at in range(0, len(x), STEP):
        if cancelled():
            raise toolwork.Cancelled()
        piece = x[at:at + LENGTH]
        piece = np.pad(piece, (0, LENGTH - len(piece)))
        note, onset = session.run(OUTPUTS, {"serving_default_input_2:0": piece[None, :, None]})
        frames.append(note[0][EDGE:-EDGE])
        onsets.append(onset[0][EDGE:-EDGE])
        progress(min(1.0, (at + STEP) / len(x)))
    count = int(len(low) / STEP * (FRAMES - 2 * EDGE))
    return np.concatenate(frames)[:count], np.concatenate(onsets)[:count]


def times(count):
    frame = np.arange(count)
    drift = HOP / RATE * (FRAMES - LENGTH / HOP) + .0018
    return frame * HOP / RATE - drift * (frame // FRAMES)


def notes(frames, onsets, onset_level=.5, frame_level=.3, shortest=11, patience=11):
    """[(кадр начала, кадр конца, midi, сила)] — как output_to_notes_polyphonic."""
    count = len(frames)
    if count < 3:
        return []
    # атаки, которых сеть не отметила, но громкость резко выросла
    diffs = [frames - np.concatenate([np.zeros((n, 88)), frames])[:count] for n in (1, 2)]
    rise = np.maximum(np.min(diffs, axis=0), 0)
    rise[:2] = 0
    if rise.max() > 0:
        onsets = np.maximum(onsets, onsets.max() * rise / rise.max())
    peak = np.zeros(onsets.shape, bool)
    peak[1:-1] = (onsets[1:-1] > onsets[:-2]) & (onsets[1:-1] > onsets[2:])
    rest = np.array(frames, np.float32)
    found = []

    def silence(a, b, key):
        rest[a:b, max(0, key - 1):key + 2] = 0

    starts, keys = np.where(peak & (onsets >= onset_level))
    for start, key in zip(starts[::-1], keys[::-1]):
        if start >= count - 1:
            continue
        i, quiet = start + 1, 0
        while i < count - 1 and quiet < patience:
            quiet = quiet + 1 if rest[i, key] < frame_level else 0
            i += 1
        i -= quiet
        if i - start <= shortest:
            continue
        silence(start, i, key)
        found.append((int(start), int(i), int(key) + LOWEST, float(frames[start:i, key].mean())))
    # долгие ноты без ясной атаки
    while rest.max() > frame_level:
        middle, key = np.unravel_index(int(rest.argmax()), rest.shape)
        rest[middle, key] = 0
        ends = []
        for step in (1, -1):
            i, quiet = middle + step, 0
            while 0 < i < count - 1 and quiet < patience:
                quiet = quiet + 1 if rest[i, key] < frame_level else 0
                silence(i, i + 1, key)
                i += step
            ends.append(i - step * (quiet + 1) if step > 0 else i - step * (quiet + 1))
        end, start = ends[0], max(0, ends[1])
        if end - start <= shortest:
            continue
        found.append((int(start), int(end), int(key) + LOWEST, float(frames[start:end, key].mean())))
    return sorted(found)


def listen(low, session, progress=lambda _: None, cancelled=lambda: False):
    """[[начало с, конец с, midi, сила]] — можно сохранить вместе с разбором."""
    frames, onsets = activations(low, session, progress, cancelled)
    at = times(len(frames) + 1)
    return [[round(float(at[a]), 3), round(float(at[b]), 3), key, round(power, 3)]
            for a, b, key, power in notes(frames, onsets)]
