"""Речь это или музыка. Нужно одно: предлагать «Расшифровку» только там, где есть что расшифровывать.

У музыки гармония держится: набор нот сейчас и через полсекунды почти один и тот же.
У речи высота тона плывёт непрерывно, и такого сходства нет. Пение с аккомпанементом — музыка."""
import numpy as np

RATE = 11025          # после прореживания 44100 → каждый четвёртый отсчёт
SIZE, HOP = 4096, 1024
HELD = .8             # сходство, при котором гармония «держится»


def is_speech(audio):
    """audio — (2, N) при 44100 Гц. True, только если уверенно не музыка."""
    low = np.asarray(audio, np.float32).mean(axis=0)[::4][:RATE * 240]
    if len(low) < RATE * 3:
        return False
    window = np.hanning(SIZE).astype(np.float32)
    frames = np.lib.stride_tricks.sliding_window_view(low, SIZE)[::HOP] * window
    spectrum = np.abs(np.fft.rfft(frames, axis=1))
    freq = np.fft.rfftfreq(SIZE, 1 / RATE)
    band = (freq > 60) & (freq < 2000)
    kind = np.round(12 * np.log2(freq[band] / 440) + 69).astype(int) % 12
    chroma = np.stack([spectrum[:, band][:, kind == k].sum(axis=1) for k in range(12)], axis=1)
    loud = np.sqrt((frames ** 2).mean(axis=1))
    heard = loud > .05 * np.percentile(loud, 95)
    chroma -= chroma.mean(axis=1, keepdims=True)
    chroma /= np.linalg.norm(chroma, axis=1, keepdims=True) + 1e-9
    step = int(.5 * RATE / HOP)
    both = heard[step:] & heard[:-step]
    if both.sum() < 10:
        return False
    alike = (chroma[step:] * chroma[:-step]).sum(axis=1)[both]
    return bool((alike > HELD).mean() < .2 and np.median(alike) < .45)
