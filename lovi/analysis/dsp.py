"""Звуковая часть на одном numpy: спектры, удары, громкость, пики, стерео."""
from ..lazynp import np

RATE = 44100
LOW = RATE // 2  # частота для разбора нот и ритма


def halve(mono):
    """44100 → 22050 с отсечкой верха."""
    n = np.arange(-31, 32)
    taps = (np.sinc(n / 2) / 2 * np.hamming(63)).astype(np.float32)
    return np.convolve(mono, taps / taps.sum(), "same")[::2].astype(np.float32)


def frames(x, size, hop, block=512):
    """Куски амплитудного спектра: (кадры, size//2+1). Кадр i стоит на отсчёте i*hop."""
    padded = np.pad(x, (size // 2, size // 2 + hop))
    count = 1 + len(x) // hop
    window = np.hanning(size).astype(np.float32)
    view = np.lib.stride_tricks.sliding_window_view(padded, size)[::hop][:count]
    for i in range(0, count, block):
        yield np.abs(np.fft.rfft(view[i:i + block] * window, axis=1)).astype(np.float32)


def onsets(x, size=1024, hop=256):
    """Сила начала звуков по кадрам: (вся полоса, только низ)."""
    full, low, last = [], [], None
    cut = int(200 * size / LOW) + 1
    for mag in frames(x, size, hop):
        log = np.log1p(20 * mag)
        before = np.vstack([log[:1] if last is None else last, log[:-1]])
        rise = np.maximum(log - before, 0)
        last = log[-1:]
        full.append(rise.mean(axis=1))
        low.append(rise[:, :cut].mean(axis=1))
    out = []
    for env in (np.concatenate(full), np.concatenate(low)):
        kernel = np.ones(33) / 33
        env = np.maximum(env - np.convolve(env, kernel, "same"), 0)
        out.append(env / (env.std() + 1e-9))
    return out[0], out[1]


def _biquad(freqs, b, a):
    z = np.exp(-2j * np.pi * freqs / RATE)
    return (b[0] + b[1] * z + b[2] * z * z) / (a[0] + a[1] * z + a[2] * z * z)


def _k_weight(freqs):
    """|H|² фильтра K из ITU-R BS.1770 для 44100 Гц."""
    def shelf():
        gain, q, f0 = 3.999843853973347, .7071752369554196, 1681.974450955533
        k, vh = np.tan(np.pi * f0 / RATE), 10 ** (gain / 20)
        vb, a0 = vh ** .4996667741545416, 1 + k / q + k * k
        return ([(vh + vb * k / q + k * k) / a0, 2 * (k * k - vh) / a0, (vh - vb * k / q + k * k) / a0],
                [1, 2 * (k * k - 1) / a0, (1 - k / q + k * k) / a0])

    def high():
        q, f0 = .5003270373238773, 38.13547087602444
        k = np.tan(np.pi * f0 / RATE)
        a0 = 1 + k / q + k * k
        return [1, -2, 1], [1, 2 * (k * k - 1) / a0, (1 - k / q + k * k) / a0]

    return np.abs(_biquad(freqs, *shelf()) * _biquad(freqs, *high())) ** 2


def loudness(audio):
    """Интегральная громкость LUFS; None, если тишина."""
    size, hop = int(.4 * RATE), int(.1 * RATE)
    if audio.shape[1] < size:
        audio = np.pad(audio, ((0, 0), (0, size - audio.shape[1])))
    weight = _k_weight(np.fft.rfftfreq(size, 1 / RATE))
    weight[1:-1] *= 2
    power = []
    for start in range(0, audio.shape[1] - size + 1, hop):
        spec = np.fft.rfft(audio[:, start:start + size], axis=1)
        power.append(float((np.abs(spec) ** 2 * weight).sum() / size / size))
    power = np.array(power)
    level = -.691 + 10 * np.log10(power + 1e-12)
    keep = power[level > -70]
    if not len(keep):
        return None
    gate = -.691 + 10 * np.log10(keep.mean()) - 10
    keep = power[(level > -70) & (level > gate)]
    return float(-.691 + 10 * np.log10(keep.mean()))


def true_peak(audio, block=4096):
    """Пик с учётом промежуточных значений (четырёхкратная передискретизация), dBTP."""
    peak = float(np.abs(audio).max())
    if peak <= 0:
        return -120.0
    for channel in audio:
        for start in range(0, len(channel), block):
            piece = channel[max(0, start - 64):start + block + 64]
            if np.abs(piece).max() < peak * .7 or len(piece) < 256:
                continue
            spec = np.fft.rfft(piece)
            up = np.fft.irfft(spec, len(piece) * 4) * 4
            peak = max(peak, float(np.abs(up[128:-128]).max()))
    return float(20 * np.log10(peak))


def clips(audio, limit=.999, run=3):
    """Секунды, где подряд идут отсчёты в потолке (соседние места слиты)."""
    found = []
    for channel in audio:
        hot = np.abs(channel) >= limit
        if not hot.any():
            continue
        together = hot[:-2] & hot[1:-1] & hot[2:] if run == 3 else hot
        found.extend(np.flatnonzero(together) / RATE)
    places = []
    for t in sorted(found):
        if not places or t - places[-1][1] > .25:
            places.append([t, t])
        else:
            places[-1][1] = t
    return [round(float(a), 3) for a, _ in places]


def spectrum(x, bands=32, edges=None, size=4096):
    """Средний спектр по логарифмическим полосам, 0…1."""
    total, count = 0, 0
    for mag in frames(x, size, size):
        total = total + (mag ** 2).sum(axis=0)
        count += len(mag)
    return band_levels(np.sqrt(total / max(count, 1)), LOW, size, bands)


def band_levels(mag, rate, size, bands=32):
    freqs = np.fft.rfftfreq(size, 1 / rate)
    edges = np.geomspace(40, min(rate / 2, 11000), bands + 1)
    out = np.array([mag[(freqs >= a) & (freqs < max(b, a + rate / size))].max(initial=0)
                    for a, b in zip(edges[:-1], edges[1:])])
    db = 20 * np.log10(out + 1e-9)
    return np.clip((db - db.max() + 48) / 48, 0, 1).round(3).tolist()


def stereo(audio):
    """(корреляция каналов, доля боковой составляющей)."""
    left, right = audio[0].astype(np.float64), audio[1].astype(np.float64)
    norm = np.sqrt((left * left).sum() * (right * right).sum())
    corr = float((left * right).sum() / norm) if norm else 1.0
    mid, side = ((left + right) ** 2).sum(), ((left - right) ** 2).sum()
    return round(corr, 2), round(float(side / (mid + side)) if mid + side else 0.0, 2)


def envelope(mono, count=2400):
    step = max(1, len(mono) // count)
    cut = mono[:len(mono) // step * step].reshape(-1, step)
    rms = np.sqrt((cut.astype(np.float64) ** 2).mean(axis=1))
    return ((rms / (rms.max() + 1e-9)) ** .8).round(3).tolist()
