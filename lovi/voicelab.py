"""Обработка голоса и звука для LOVI AI, без Qt: чтение и запись, эффекты FFmpeg, шумодав, паузы, громкость LUFS."""
import math
import os
import subprocess

import numpy as np

RATE = 44100
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def ffmpeg():
    from .engine import ffmpeg_path
    path = ffmpeg_path()
    if not path:
        from .toolwork import Failed
        raise Failed("не найден FFmpeg")
    return path


def read(path):
    """Любой звук или видео → стерео float32 на 44,1 кГц."""
    result = subprocess.run([ffmpeg(), "-v", "error", "-nostdin", "-i", str(path), "-vn", "-map", "0:a:0",
                             "-ac", "2", "-ar", str(RATE), "-f", "f32le", "-"],
                            capture_output=True, creationflags=NO_WINDOW)
    if result.returncode or len(result.stdout) < 8:
        from .toolwork import Failed
        raise Failed("в файле нет звука или он повреждён")
    return np.frombuffer(result.stdout, np.float32).reshape(-1, 2).T.copy()


def run_filter(audio, chain):
    """Пропустить звук через цепочку фильтров FFmpeg. Пустая цепочка — без изменений."""
    if not chain or audio.shape[1] == 0:
        return audio
    result = subprocess.run([ffmpeg(), "-v", "error", "-nostdin", "-f", "f32le", "-ac", "2", "-ar", str(RATE),
                             "-i", "-", "-af", chain + f",aresample={RATE},aformat=sample_fmts=flt:channel_layouts=stereo",
                             "-f", "f32le", "-"], input=np.ascontiguousarray(audio.T, dtype="<f4").tobytes(),
                            capture_output=True, creationflags=NO_WINDOW)
    if result.returncode:
        from .toolwork import Failed
        raise Failed("эффект не сработал: " + result.stderr.decode("utf-8", "replace")[-160:])
    out = np.frombuffer(result.stdout, np.float32)
    return out.reshape(-1, 2).T.copy() if out.size >= 2 else np.zeros((2, 0), np.float32)


FORMATS = {"wav": ["-c:a", "pcm_s24le"], "mp3": ["-c:a", "libmp3lame", "-b:a", "320k"],
           "flac": ["-c:a", "flac"], "m4a": ["-c:a", "aac", "-b:a", "256k"], "ogg": ["-c:a", "libvorbis", "-q:a", "7"]}


def write(audio, path):
    kind = os.path.splitext(path)[1].lower().lstrip(".") or "wav"
    result = subprocess.run([ffmpeg(), "-v", "error", "-y", "-f", "f32le", "-ac", "2", "-ar", str(RATE), "-i", "-",
                             *FORMATS.get(kind, FORMATS["wav"]), str(path)],
                            input=np.ascontiguousarray(audio.T, dtype="<f4").tobytes(), capture_output=True,
                            creationflags=NO_WINDOW)
    if result.returncode:
        from .toolwork import Failed
        raise Failed("не получилось сохранить: " + result.stderr.decode("utf-8", "replace")[-160:])


# --- эффекты ---------------------------------------------------------------------------------------
# ключ: (название, группа, [(параметр, подпись, мин, макс, по умолчанию, единица)])
EFFECTS = {
    "eq": ("Эквалайзер", "Тембр", [("low", "Низы", -15, 15, 0, "дБ"), ("mid", "Середина", -15, 15, 0, "дБ"),
                                   ("high", "Верха", -15, 15, 0, "дБ"), ("air", "Воздух", -12, 12, 0, "дБ")]),
    "highpass": ("Срез низов", "Тембр", [("freq", "Частота", 20, 400, 80, "Гц")]),
    "lowpass": ("Срез верхов", "Тембр", [("freq", "Частота", 1000, 20000, 12000, "Гц")]),
    "comp": ("Компрессор", "Динамика", [("threshold", "Порог", -40, 0, -18, "дБ"), ("ratio", "Сжатие", 1, 20, 4, ":1"),
                                        ("attack", "Атака", 1, 200, 10, "мс"), ("release", "Спад", 20, 1000, 150, "мс"),
                                        ("makeup", "Подъём", 0, 18, 4, "дБ")]),
    "gate": ("Гейт", "Динамика", [("threshold", "Порог", -70, -10, -45, "дБ")]),
    "limit": ("Лимитер", "Динамика", [("ceiling", "Потолок", -6, 0, -1, "дБ")]),
    "reverb": ("Реверб", "Пространство", [("size", "Зал", 10, 100, 50, "%"), ("mix", "Смесь", 0, 100, 25, "%")]),
    "echo": ("Эхо", "Пространство", [("delay", "Задержка", 50, 1500, 350, "мс"), ("feedback", "Повторы", 0, 90, 35, "%"),
                                      ("mix", "Смесь", 0, 100, 30, "%")]),
    "chorus": ("Хорус", "Модуляция", [("depth", "Глубина", 0, 100, 50, "%")]),
    "flanger": ("Флэнжер", "Модуляция", [("depth", "Глубина", 0, 10, 3, "мс")]),
    "phaser": ("Фэйзер", "Модуляция", [("speed", "Скорость", 1, 20, 5, "×0,1 Гц")]),
    "tremolo": ("Тремоло", "Модуляция", [("speed", "Скорость", 1, 20, 6, "Гц"), ("depth", "Глубина", 0, 100, 50, "%")]),
    "drive": ("Перегруз", "Характер", [("amount", "Сила", 0, 100, 30, "%")]),
    "crush": ("Лоу-фай", "Характер", [("bits", "Биты", 2, 16, 8, "бит")]),
    "wide": ("Ширина стерео", "Характер", [("amount", "Ширина", 0, 300, 150, "%")]),
    "pitch": ("Тональность", "Голос", [("semitones", "Полутоны", -12, 12, 0, "пт")]),
    "speed": ("Скорость", "Голос", [("percent", "Темп", 50, 200, 100, "%")]),
    "denoise": ("Убрать шум", "Голос", [("amount", "Сила", 3, 40, 12, "дБ")]),
    "deess": ("Де-эссер", "Голос", [("amount", "Сила", 0, 100, 50, "%")]),
    "loud": ("Громкость по стандарту", "Мастер", [("target", "Цель", -24, -8, -14, "LUFS")]),
}


EQ_BANDS = ((100, 1.0, "low"), (1000, 1.0, "mid"), (5000, 1.0, "high"), (12000, .8, "air"))
EQ_PRESETS = {"Плоско": (0, 0, 0, 0), "Голос": (-3, -1, 3, 2), "Радио": (-4, 3, 4, 2),
              "Тёплый": (3, 1, -2, -2), "Светлый": (-1, 0, 3, 4)}


def eq_response(params, freq):
    """Суммарная АЧХ эквалайзера в дБ на частоте freq: пиковые фильтры с шириной в октавах, как у FFmpeg equalizer."""
    total = 0.0
    for centre, width, key in EQ_BANDS:
        gain = params.get(key, 0.0)
        if abs(gain) < .05:
            continue
        a = 10 ** (gain / 40)
        w0 = 2 * math.pi * centre / RATE
        q = 1 / (2 * math.sinh(math.log(2) / 2 * width * w0 / math.sin(w0)))
        alpha = math.sin(w0) / (2 * q)
        b = [1 + alpha * a, -2 * math.cos(w0), 1 - alpha * a]
        d = [1 + alpha / a, -2 * math.cos(w0), 1 - alpha / a]
        w = 2 * math.pi * freq / RATE
        num = complex(b[0] + b[1] * math.cos(w) + b[2] * math.cos(2 * w), -(b[1] * math.sin(w) + b[2] * math.sin(2 * w)))
        den = complex(d[0] + d[1] * math.cos(w) + d[2] * math.cos(2 * w), -(d[1] * math.sin(w) + d[2] * math.sin(2 * w)))
        total += 20 * math.log10(max(abs(num / den), 1e-9))
    return total


def default_params(kind):
    return {key: default for key, _, _, _, default, _ in EFFECTS[kind][2]}


def chain_of(fx):
    """Эффект → фильтр FFmpeg."""
    kind, p = fx["kind"], {**default_params(fx["kind"]), **fx.get("params", {})}
    if kind == "eq":
        parts = []
        for freq, width, key in EQ_BANDS:
            if abs(p[key]) > .05:
                parts.append(f"equalizer=f={freq}:t=o:w={width}:g={p[key]:.2f}")
        return ",".join(parts)
    if kind == "highpass":
        return f"highpass=f={p['freq']:.0f}:poles=2"
    if kind == "lowpass":
        return f"lowpass=f={p['freq']:.0f}:poles=2"
    if kind == "comp":
        return (f"acompressor=threshold={10 ** (p['threshold'] / 20):.5f}:ratio={max(1, p['ratio']):.2f}:"
                f"attack={max(.01, p['attack']):.2f}:release={max(.01, p['release']):.2f}:makeup={10 ** (p['makeup'] / 20):.3f}")
    if kind == "gate":
        return f"agate=threshold={10 ** (p['threshold'] / 20):.5f}:ratio=4:attack=5:release=120"
    if kind == "limit":
        return f"alimiter=limit={10 ** (p['ceiling'] / 20):.4f}:level=false"
    if kind == "reverb":
        size, mix = p["size"] / 100, p["mix"] / 100
        delays = "|".join(str(int(d * (.6 + size))) for d in (37, 61, 89, 127, 173))
        decays = "|".join(f"{min(.9, d * (.35 + .5 * size) * mix * 2.2):.3f}" for d in (.6, .5, .42, .33, .25))
        return f"aecho=in_gain=1:out_gain=0.85:delays={delays}:decays={decays}" if mix > 0 else ""
    if kind == "echo":
        wet = p["mix"] / 100 * 1.6
        return (f"aecho=in_gain=1:out_gain=0.85:delays={p['delay']:.0f}|{2 * p['delay']:.0f}:"
                f"decays={min(.9, p['feedback'] / 100 * wet):.3f}|{min(.9, (p['feedback'] / 100) ** 2 * wet):.3f}")
    if kind == "chorus":
        depth = p["depth"] / 100
        return f"chorus=0.9:0.9:50|60:{.3 + .2 * depth:.2f}|{.25 + .2 * depth:.2f}:0.25|0.4:{1 + depth:.1f}|{1.3 + depth:.1f}"
    if kind == "flanger":
        return f"flanger=depth={p['depth']:.1f}"
    if kind == "phaser":
        return f"aphaser=in_gain=0.8:out_gain=1:speed={p['speed'] / 10:.2f}"
    if kind == "tremolo":
        return f"tremolo=f={p['speed']:.1f}:d={max(.01, p['depth'] / 100):.2f}"
    if kind == "drive":
        amount = p["amount"] / 100
        return f"volume={1 + amount * 8:.2f},asoftclip=type=tanh,volume={1 / (1 + amount * 2):.2f}"
    if kind == "crush":
        return f"acrusher=bits={p['bits']:.0f}:mode=log:aa=1"
    if kind == "wide":
        return f"extrastereo=m={p['amount'] / 100:.2f}"
    if kind == "pitch":
        if abs(p["semitones"]) < .01:
            return ""
        ratio = 2 ** (p["semitones"] / 12)
        return f"asetrate={RATE * ratio:.0f},aresample={RATE}," + atempo(1 / ratio)
    if kind == "speed":
        return atempo(p["percent"] / 100) if abs(p["percent"] - 100) > .5 else ""
    if kind == "denoise":
        return f"afftdn=nr={p['amount']:.0f}:nf=-40"
    if kind == "deess":
        return f"deesser=i={p['amount'] / 100:.2f}:m=0.5:f=0.5"
    if kind == "loud":
        return f"loudnorm=I={p['target']:.0f}:TP=-1:LRA=11"
    return ""


def atempo(factor):
    """atempo принимает 0,5…2: большие изменения — цепочкой."""
    parts = []
    while factor > 2.0:
        parts.append("atempo=2.0")
        factor /= 2.0
    while factor < .5:
        parts.append("atempo=0.5")
        factor /= .5
    parts.append(f"atempo={factor:.5f}")
    return ",".join(parts)


def chain(effects):
    return ",".join(c for c in (chain_of(fx) for fx in effects if fx.get("on", True)) if c)


# --- готовые обработки голоса ----------------------------------------------------------------------
PRESETS = {
    "clean": ("Чистый голос", [("highpass", {"freq": 90}), ("denoise", {"amount": 10}), ("deess", {"amount": 40}),
                               ("eq", {"low": -2, "mid": 1, "high": 3, "air": 2}),
                               ("comp", {"threshold": -20, "ratio": 3, "makeup": 4})]),
    "podcast": ("Подкаст", [("highpass", {"freq": 80}), ("denoise", {"amount": 12}),
                            ("eq", {"low": 2, "mid": -1, "high": 2, "air": 1}),
                            ("comp", {"threshold": -24, "ratio": 4, "makeup": 6}), ("deess", {"amount": 50}),
                            ("limit", {"ceiling": -1})]),
    "radio": ("Радиоэфир", [("highpass", {"freq": 100}), ("eq", {"low": 3, "mid": 2, "high": 4, "air": 2}),
                            ("comp", {"threshold": -26, "ratio": 6, "makeup": 8}), ("limit", {"ceiling": -1})]),
    "phone": ("Телефон", [("highpass", {"freq": 350}), ("lowpass", {"freq": 3400}), ("drive", {"amount": 15})]),
    "robot": ("Робот", [("pitch", {"semitones": -3}), ("crush", {"bits": 6}), ("flanger", {"depth": 6})]),
    "hall": ("Концертный зал", [("reverb", {"size": 90, "mix": 35})]),
    "chip": ("Бурундук", [("pitch", {"semitones": 7})]),
    "deep": ("Глубокий голос", [("pitch", {"semitones": -4}), ("eq", {"low": 3})]),
}


# --- проект -----------------------------------------------------------------------------------------
COLOURS = ("#FF5C39", "#6B5CFF", "#2F9E6E", "#F2A13C", "#2F6FD6", "#B04CB5", "#E2557E", "#3BA7B5")


def seconds_text(value, fine=True):
    value = max(0.0, value)
    minutes, rest = divmod(value, 60)
    return f"{int(minutes)}:{rest:06.3f}".replace(".", ",") if fine else f"{int(minutes)}:{int(rest):02d}"


def _biquads(rate=RATE):
    """Фильтры K-взвешивания по BS.1770: полка около 1,7 кГц и высокочастотный срез."""
    k = math.tan(math.pi * 1681.974450955533 / rate)
    vh, q = 10 ** (3.999843853973347 / 20), 0.7071752369554196
    vb = vh ** 0.4996667741545416
    a0 = 1 + k / q + k * k
    shelf = ([(vh + vb * k / q + k * k) / a0, 2 * (k * k - vh) / a0, (vh - vb * k / q + k * k) / a0],
             [1.0, 2 * (k * k - 1) / a0, (1 - k / q + k * k) / a0])
    k = math.tan(math.pi * 38.13547087602444 / rate)
    q = 0.5003270373238773
    d = 1 + k / q + k * k
    high = ([1.0, -2.0, 1.0], [1.0, 2 * (k * k - 1) / d, (1 - k / q + k * k) / d])
    return shelf, high


def loud_blocks(audio):
    """Энергия K-взвешенного звука по блокам в 100 мс (сумма каналов): из неё считаются и «сейчас», и общая громкость."""
    from scipy.signal import lfilter
    if audio.shape[1] < RATE // 10:
        return np.zeros(0, np.float64)
    shelf, high = _biquads()
    weighted = lfilter(*high, lfilter(*shelf, audio.astype(np.float64), axis=1), axis=1)
    step = RATE // 10
    count = weighted.shape[1] // step
    squares = (weighted[:, :count * step] ** 2).reshape(weighted.shape[0], count, step).mean(axis=2)
    return squares.sum(axis=0)


def lufs_of(energy):
    return -0.691 + 10 * math.log10(max(energy, 1e-12))


def loud_now(blocks, second):
    """Кратковременная громкость (окно 400 мс, оканчивается в данный момент); None, пока звука нет."""
    if blocks is None or not len(blocks):
        return None
    end = int(second * 10) + 1
    window = blocks[max(0, end - 4):end]
    if not len(window):
        return None
    value = lufs_of(float(window.mean()))
    return value if value > -70 else None


def loud_total(blocks):
    """Интегральная громкость с двойным порогом (-70 LUFS и -10 относительно)."""
    if blocks is None or len(blocks) < 4:
        return None
    windows = np.convolve(blocks, np.ones(4) / 4, mode="valid")
    loud = -0.691 + 10 * np.log10(np.maximum(windows, 1e-12))
    kept = windows[loud > -70]
    if not len(kept):
        return None
    relative = lufs_of(float(kept.mean())) - 10
    kept = windows[loud > max(-70, relative)]
    return lufs_of(float(kept.mean())) if len(kept) else None


def denoise(audio, strength=.6):
    """Шумодав по спектру: шум оцениваем по самым тихим кадрам и вычитаем его из каждого кадра, не трогая громкое."""
    from scipy.signal import istft, stft
    if audio.shape[1] < 4096:
        return audio
    out = np.empty_like(audio)
    for ch in range(audio.shape[0]):
        _, _, spec = stft(audio[ch], RATE, nperseg=2048, noverlap=1536)
        mag = np.abs(spec)
        frames = mag.mean(axis=0)
        quiet = frames <= np.quantile(frames, .15)
        noise = mag[:, quiet].mean(axis=1, keepdims=True) if quiet.any() else mag.min(axis=1, keepdims=True)
        gain = np.clip(1 - (1 + 2 * strength) * noise / np.maximum(mag, 1e-9), 0.08, 1.0)
        # сглаживание во времени, чтобы не было «булькающего» шума
        kernel = np.ones(3) / 3
        gain = np.apply_along_axis(lambda row: np.convolve(row, kernel, mode="same"), 1, gain)
        _, cleaned = istft(spec * gain, RATE, nperseg=2048, noverlap=1536)
        cleaned = cleaned[:audio.shape[1]]
        out[ch, :cleaned.size] = cleaned
        out[ch, cleaned.size:] = 0
    return out.astype(np.float32)


def cut_pauses(audio, spans, fade=.02):
    """Склеить куски со звуком вплотную; на стыках короткие плавные края, чтобы не щёлкало."""
    pieces = []
    for a, b in spans:
        piece = audio[:, int(a * RATE):int(b * RATE)].copy()
        n = min(int(fade * RATE), piece.shape[1] // 3)
        if n > 0:
            piece[:, :n] *= np.linspace(0, 1, n, dtype=np.float32)
            piece[:, -n:] *= np.linspace(1, 0, n, dtype=np.float32)
        pieces.append(piece)
    return np.concatenate(pieces, axis=1) if pieces else audio


def to_loudness(audio, target=-14.0, ceiling=-1.0):
    """Выровнять до целевых LUFS; пик не выше ceiling дБ (грубая защита от перегруза). Возвращает (звук, было LUFS)."""
    now = loud_total(loud_blocks(audio))
    if now is None:
        return audio, None
    gain = 10 ** ((target - now) / 20)
    peak = float(np.abs(audio).max())
    if peak > 0:
        gain = min(gain, 10 ** (ceiling / 20) / peak)
    return (audio * gain).astype(np.float32), now


def speech_spans(audio, threshold_db=-42.0, pause=.4, pad=.08):
    """Куски со звуком: [(начало, конец)] в секундах. Пауза короче pause не режется, вокруг речи остаётся pad."""
    mono = np.abs(audio).max(axis=0) if audio.size else np.zeros(0)
    window = RATE // 50
    count = len(mono) // window
    if count == 0:
        return []
    level = mono[:count * window].reshape(count, window).max(axis=1)
    loud = level > 10 ** (threshold_db / 20)
    spans, start = [], None
    for i, on in enumerate(loud):
        if on and start is None:
            start = i
        elif not on and start is not None:
            spans.append([start, i])
            start = None
    if start is not None:
        spans.append([start, count])
    merged = []
    for a, b in spans:
        if merged and (a - merged[-1][1]) * .02 < pause:
            merged[-1][1] = b
        else:
            merged.append([a, b])
    total = len(mono) / RATE
    return [(max(0.0, a * .02 - pad), min(total, b * .02 + pad)) for a, b in merged]
