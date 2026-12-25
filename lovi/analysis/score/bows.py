"""Звук струнных: живые записи смычков (VSCO 2 Community Edition, CC0), сведение на numpy.

У каждой ноты записаны тихий и громкий смычок. Они сливаются по огибающей, поэтому крещендо меняет
тембр, а не только громкость. Партия рассажена по сцене: у каждого пульта своё место, своя задержка
до левого и правого уха, свой крошечный разнобой в строе и во вступлении. Отсюда объём и живое стерео.
Готовые куски нот хранятся в памяти, поэтому длинная песня сводится за секунды."""
import json
from pathlib import Path

import numpy as np

from . import piano
from .strings import ORDER

RATE = piano.RATE
FOLDER = Path(__file__).resolve().parents[2] / "strings"
BANKS = {"violin1": "violins", "violin2": "violins", "viola": "violas", "cello": "cellos", "bass": "bass"}
# рассадка: угол от середины сцены (-1 слева … 1 справа) и глубина (сколько зала слышно)
SEATS = {"violin1": (-.62, .30), "violin2": (-.26, .42), "viola": (.24, .46), "cello": (.56, .34), "bass": (.80, .5)}
WIDE = {"violin1": .20, "violin2": .16, "viola": .16, "cello": .14, "bass": .06}       # на сколько расходится группа
LEVEL = {"violin1": 1.0, "violin2": .78, "viola": .85, "cello": 1.0, "bass": .95}
SLUR, ATTACK, RELEASE = .075, .06, .22       # с: переход между нотами, начало смычка, снятие
_index, _raw, _tuned = {}, {}, {}
KEEP = 420                                   # сколько подтянутых нот держать в памяти


def index():
    if not _index:
        _index.update(json.loads((FOLDER / "index.json").read_text(encoding="utf-8")))
    return _index


def ready():
    return (FOLDER / "index.json").exists()


def _source(name):
    if name not in _raw:
        _raw[name] = decode(FOLDER / name)
    return _raw[name]


def decode(path):
    import subprocess

    from ... import engine, toolwork
    done = subprocess.run([engine.ffmpeg_path(), "-v", "error", "-nostdin", "-i", str(path), "-ac", "2", "-ar", str(RATE),
                           "-f", "s16le", "-"], capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if done.returncode or len(done.stdout) < 800:
        raise toolwork.Failed("не читаются звуки струнных")
    return np.frombuffer(done.stdout, np.int16).reshape(-1, 2).T.copy()


def tuned(bank, midi, layer, spare=0, cents=0):
    """Нота целиком (2, N), подтянутая по высоте: (звук, секунда, где смычок уже говорит)."""
    key = bank, midi, layer, spare, cents
    if key not in _tuned:
        items = [i for i in index()[bank] if i["layer"] == layer] or index()[bank]
        near = sorted({i["midi"] for i in items}, key=lambda m: (abs(m - midi), m))
        # второй пульт берёт соседнюю запись: два одинаковых звука слились бы в один
        pitch = near[min(spare, len(near) - 1)] if abs(near[min(spare, len(near) - 1)] - midi) <= 4 else near[0]
        same = [i for i in items if i["midi"] == pitch]
        item = same[spare % len(same)]
        source = _source(item["file"])
        ratio = 2 ** ((midi - pitch - item["cents"] / 100 + cents / 100) / 12)
        length = int((source.shape[1] - 2) / ratio)
        where = np.arange(length, dtype=np.float64) * ratio
        at = where.astype(np.int64)
        part = (where - at).astype(np.float32)
        out = source[:, at] * (1 - part) + source[:, at + 1] * part
        while len(_tuned) >= KEEP:
            _tuned.pop(next(iter(_tuned)))
        _tuned[key] = (out * (item.get("gain", 1) / 32768)).astype(np.float32), item["attack"] / ratio
    return _tuned[key]


def shape(n, level, first, last):
    """Огибающая длинной ноты: лёгкая волна дыхания, без ровной органной полки."""
    x = np.linspace(0, 1, n, dtype=np.float32)
    wave = .88 + .17 * np.maximum(0, np.sin(np.pi * np.minimum(x * 1.05, 1))) ** .8
    return wave * level


def bow(bank, midi, seconds, loud, legato, spare, cents, rng):
    """Одна нота смычком (2, N) вместе с хвостом. legato — предыдущая нота перетекает в эту."""
    tail = RELEASE
    need = int((seconds + tail) * RATE)
    quiet, bite = tuned(bank, midi, 0, spare, cents)
    strong, bite2 = tuned(bank, midi, 1, spare, cents)
    # под лигой начинаем там, где струна уже звучит; с новым смычком — чуть раньше, со штрихом
    skip = max(0.0, bite - (.0 if legato else .09)) if seconds < 1.2 or legato else max(0.0, bite - .16)
    skip2 = max(0.0, bite2 - (bite - skip))
    out = np.zeros((2, need), np.float32)
    level = shape(need, 1.0, not legato, True)
    # доля громкого смычка: следует силе и волне ноты
    force = np.clip((loud * level - .34) / .42, 0, 1) ** 1.1
    for wave, start, share in ((quiet, skip, np.sqrt(1 - force)), (strong, skip2, np.sqrt(force))):
        if not share.any():
            continue
        at, begin, overlap = 0, int(start * RATE), int(.35 * RATE)
        while at < need:                    # запись кончилась — смычок меняет направление, переход незаметен
            size = min(need - at, wave.shape[1] - begin - int(.25 * RATE))
            if size <= overlap:
                break
            piece = wave[:, begin:begin + size] * share[at:at + size]
            if at:
                piece[:, :overlap] *= np.sqrt(np.linspace(0, 1, overlap, dtype=np.float32))
            more = at + size < need
            if more:
                piece[:, -overlap:] *= np.sqrt(np.linspace(1, 0, overlap, dtype=np.float32))
            out[:, at:at + size] += piece
            if not more:
                break
            at += size - overlap
            begin = int((max(bite, bite2) + .25) * RATE)
    fade = min(need // 2, int((SLUR if legato else ATTACK if loud < .6 else .03) * RATE))
    out[:, :fade] *= np.sin(np.linspace(0, np.pi / 2, fade, dtype=np.float32))
    end = min(need, int(tail * RATE))
    out[:, -end:] *= np.maximum(0, np.cos(np.linspace(0, np.pi / 2, end, dtype=np.float32))) ** 1.6
    return out * (level * (.35 + .9 * loud) ** 1.7)


def snap(bank, midi, loud, spare, cents):
    """Щипок: запись как есть, до затухания."""
    wave, _ = tuned(bank + "_pizz", midi, 0, spare, cents)
    out = wave * ((.35 + .9 * loud) ** 1.7 * 2.1)
    return out


def seat(audio, pan):
    """Посадить на место: сила и крошечная задержка до дальнего уха, верх в дальнем ухе чуть глуше."""
    angle = (pan + 1) * np.pi / 4
    late = int(abs(pan) * .00062 * RATE)
    middle, side = (audio[0] + audio[1]) * .5, (audio[0] - audio[1]) * .5
    left, right = (middle + side * .55) * np.cos(angle) * 1.414, (middle - side * .55) * np.sin(angle) * 1.414
    far = right if pan < 0 else left
    if late:
        far[late:] = far[:-late].copy()
        far[:late] = 0
    soft = abs(pan) * .35
    far[1:] = far[1:] * (1 - soft) + far[:-1] * soft
    return np.stack([left, right])


def desks(count):
    """[(запасная запись, строй в центах, опоздание с, место внутри группы -1…1)] — сколько слоёв звучит.

    Группа в записи уже из нескольких музыкантов; большой состав — это два-три слоя с разнобоем."""
    if count <= 3:
        return [(0, 0, 0.0, 0.0)]
    if count <= 5:
        return [(0, -3, 0.0, -.7), (1, 4, .011, .7)]
    return [(0, -4, 0.0, -1.0), (1, 5, .013, .1), (0, 8, .021, 1.0)]


def track(key, count, notes, length, stop=lambda: False):
    """Одна партия на своих местах, (2, length), без зала."""
    out = np.zeros((2, length), np.float32)
    angle, _ = SEATS[key]
    bank = BANKS[key]
    solo = key.startswith("violin") and count <= 2
    layers = [(0, 0, 0.0, 0.0)] if count == 1 else [(0, -2, 0.0, -.8), (1, 3, .009, .8)] if solo else desks(count)
    gain = LEVEL[key] * (.8 if count == 1 else .92 if count == 2 else 1.0 + .05 * min(5, count - 3)) / len(layers) ** .55
    for number, (spare, cents, late, place) in enumerate(layers):
        rng = np.random.default_rng(1000 * ORDER.index(key) + number)
        line = np.zeros((2, length), np.float32)
        for n, (at, seconds, midi, loud, pluck) in enumerate(notes):
            if n % 24 == 0 and stop():
                return out
            if pluck:
                piece = snap(bank, midi, loud, spare, cents)
                begin = at + late + rng.uniform(-.004, .006)
            else:
                before = notes[n - 1] if n else None
                legato = bool(before) and not before[4] and at - before[0] - before[1] < .03 and before[2] != midi
                piece = bow("solo" if solo else bank, midi, seconds, loud, legato, spare, cents, rng)
                begin = at + late - (.03 if legato else .05) + rng.uniform(-.006, .008)
            if hasattr(loud, "grow"):           # вилка под длинной нотой: звук растёт или тает внутри неё
                way = np.clip(np.arange(piece.shape[1]) / (loud.size * RATE), 0, 1)
                piece = piece * (loud.grow ** way).astype(np.float32)
            a = max(0, int(begin * RATE))
            size = min(piece.shape[1], length - a)
            if size > 0:
                line[:, a:a + size] += piece[:, :size]
        out += seat(line, float(np.clip(angle + place * WIDE[key], -1, 1))) * gain
    return out


def one(key, count, midi, seconds, loud, pluck=False, legato=False):
    """Отдельная нота группы на своём месте (2, N): для редактора, где ноты звучат по одной."""
    bank, angle = BANKS[key], SEATS[key][0]
    solo = key.startswith("violin") and count <= 2
    layers = [(0, 0, 0.0, 0.0)] if count == 1 else [(0, -2, 0.0, -.8), (1, 3, .009, .8)] if solo else desks(count)
    out = np.zeros((2, 1), np.float32)
    for number, (spare, cents, late, place) in enumerate(layers):
        piece = snap(bank, midi, loud, spare, cents) if pluck else \
            bow("solo" if solo else bank, midi, seconds, loud, legato, spare, cents, None)
        piece = seat(np.pad(piece, ((0, 0), (int(late * RATE), 0))), float(np.clip(angle + place * WIDE[key], -1, 1)))
        wide = np.zeros((2, max(out.shape[1], piece.shape[1])), np.float32)
        wide[:, :out.shape[1]] += out
        wide[:, :piece.shape[1]] += piece
        out = wide
    return out * (LEVEL[key] * .62 / len(layers) ** .55)


def render(parts, played, length, space=piano.DEFAULT, stop=lambda: False, progress=lambda *_: None):
    """Весь ансамбль в помещении: (2, length). Дальние пульты слышно больше через зал."""
    near, far = np.zeros((2, length), np.float32), np.zeros((2, length), np.float32)
    for n, part in enumerate(parts):
        line = track(part.key, part.count, played[part.key], length, stop)
        depth = SEATS[part.key][1]
        near += line * (1 - depth * .45)
        far += line * depth
        progress((n + 1) / len(parts))
    tail = piano.answer(space, False)
    out = near + _wet(far + near * .55, tail) * 1.25
    return out


def _wet(audio, tail):
    """Только отклик зала, без прямого звука."""
    out = np.zeros_like(audio)
    block = 1 << 17
    size = 1 << int(np.ceil(np.log2(block + tail.shape[1])))
    from scipy import fft
    spectrum = fft.rfft(tail, size, workers=2)
    for a in range(0, audio.shape[1], block):
        piece = audio[:, a:a + block]
        wave = fft.irfft(fft.rfft(piece, size, workers=2) * spectrum, size, workers=2)
        stop = min(out.shape[1], a + piece.shape[1] + tail.shape[1])
        out[:, a:stop] += wave[:, :stop - a].astype(np.float32)
    return out
