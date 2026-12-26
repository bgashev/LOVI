"""Мелодия голоса: какую ноту поют в каждый миг и где она начинается. Без Qt и без сетей.

Общая сеть нот (notenet) слушает всё подряд: на голосе она слышит обертоны, шипение и остатки
барабанов. Голос же одноголосый, поэтому ищем одну линию высоты (YIN + лучший путь) и режем её
на ноты скрытой марковской моделью: вибрато и подъезды остаются внутри ноты, а не дробят её.
Начала слогов на одной высоте подсказывают провалы громкости и атаки, услышанные notenet."""
import numpy as np

RATE, HOP, SIZE = 11025, 110, 1024      # кадр 10 мс, окно 93 мс
FPS = RATE / HOP
LOW, HIGH = 41, 84                      # F2…C6: ниже и выше в песнях не поют
STEP = 5                                # делений на полутон в пути высоты
SHORT = .075                            # с: короче — не нота, а подъезд
SCALE = {False: (0, 2, 4, 5, 7, 9, 11), True: (0, 2, 3, 5, 7, 8, 10, 11)}


def halve(low):
    """22050 → 11025 Гц с мягким срезом."""
    kernel = np.hanning(9)[1:-1]
    smooth = np.convolve(low, kernel / kernel.sum(), "same")
    return smooth[::2].astype(np.float32)


def clarity(x, a4=440.0, chunk=512):
    """(кадры, ступени) — насколько волна повторяется с этой высотой: 1 — чистый тон."""
    grid = np.arange(LOW * STEP, HIGH * STEP + 1) / STEP
    lags = RATE / (a4 * 2 ** ((grid - 69) / 12))
    longest = int(np.ceil(lags.max())) + 2
    padded = np.pad(x, (SIZE // 2, SIZE + longest))
    count = len(x) // HOP
    out, power = np.zeros((count, len(grid)), np.float32), np.zeros(count, np.float32)
    nfft = 2 ** int(np.ceil(np.log2(SIZE + longest + SIZE)))
    left = lags.astype(int)
    part = (lags - left).astype(np.float32)
    for at in range(0, count, chunk):
        starts = np.arange(at, min(at + chunk, count)) * HOP
        rows = padded[starts[:, None] + np.arange(SIZE + longest)]
        head = rows[:, :SIZE]
        cross = np.fft.irfft(np.conj(np.fft.rfft(head, nfft)) * np.fft.rfft(rows, nfft), nfft)[:, :longest]
        total = np.cumsum(np.pad(rows.astype(np.float64) ** 2, ((0, 0), (1, 0))), axis=1)
        energy = total[:, SIZE:SIZE + longest] - total[:, :longest]
        same = energy[:, :1]
        level = 2 * cross / (same + energy + 1e-7)
        out[at:at + len(starts)] = level[:, left] * (1 - part) + level[:, left + 1] * part
        power[at:at + len(starts)] = np.sqrt(same[:, 0] / SIZE)
    return out, power, grid


def line(level, reach=8, jump=.028):
    """Самая вероятная линия высоты: (номер ступени по кадрам). Скачок дальше 1,6 полутона дорог."""
    # периодичность одинакова и октавой ниже: верхней из равных чуть помогаем
    tilt = np.linspace(0, .10, level.shape[1])
    gain = level + tilt
    total, back = gain[0].copy(), []
    n = len(total)
    for row in gain[1:]:
        top = int(total.argmax())
        best, source = np.full(n, total[top] - .55), np.full(n, top)
        for shift in range(-reach, reach + 1):
            a, b = max(0, shift), min(n, n + shift)
            moved = total[a - shift:b - shift] - jump * abs(shift)
            better = moved > best[a:b]
            best[a:b] = np.where(better, moved, best[a:b])
            source[a:b] = np.where(better, np.arange(a - shift, b - shift), source[a:b])
        back.append(source)
        total = best + row
    path = [int(total.argmax())]
    for source in reversed(back):
        path.append(int(source[path[-1]]))
    return np.array(path[::-1])


def smooth(x, width):
    if len(x) < width:
        return x
    pad = np.pad(x, width // 2, "edge")
    return np.median(np.lib.stride_tricks.sliding_window_view(pad, width), axis=1)[:len(x)]


def loudness(x, size=264):
    """Громкость коротким окном (24 мс): длинное окно высоты замазывает провалы между слогами."""
    total = np.cumsum(np.pad(x.astype(np.float64) ** 2, (size // 2 + 1, size)))
    at = np.arange(len(x) // HOP) * HOP
    return np.sqrt(np.maximum(total[at + size] - total[at], 0) / size).astype(np.float32)


def hints(heard, count, grid):
    """Что слышит notenet: прибавка к ступеням, где она тоже слышит ноту. Она путает многое, но
    реже ошибается октавой; периодичность, наоборот, октавы почти не различает."""
    table = np.zeros((count, len(grid)), np.float32)
    for start, end, midi, power in heard:
        a, b = max(0, int(start * FPS) - 2), min(count, int(end * FPS) + 2)
        near = np.abs(grid - midi) <= .8
        if b > a and near.any():
            table[a:b, near] = np.maximum(table[a:b, near], .22 * min(1.0, .35 + power))
    return table


def track(low, a4=440.0, heard=()):
    """(высота в полутонах, поёт ли 0…1, громкость) по кадрам в 10 мс. low — моно 22050 Гц."""
    x = halve(np.asarray(low, np.float32))
    if len(x) < SIZE:
        return np.zeros(0), np.zeros(0), np.zeros(0), np.zeros(0)
    level, power, grid = clarity(x, a4)
    path = line(level + hints(heard, len(level), grid) if len(heard) else level)
    pitch = smooth(grid[path], 5)
    sure = level[np.arange(len(path)), path]
    loud = np.percentile(power, 95) + 1e-9
    voiced = np.clip((sure - .62) / .25, 0, 1) * np.clip((power / loud - .035) / .06, 0, 1)
    fine = loudness(x)[:len(power)]
    return pitch, smooth(voiced, 7), power / loud, fine / (np.percentile(fine, 95) + 1e-9)


def cells(pitch, voiced, tones=None):
    """Какая нота звучит в каждом кадре: midi или 0. tones(кадр) — ступени своей тональности (12 bool).

    Состояния — полутона и «молчит». Держаться ноты дёшево, менять дорого: вибрато в полтона и
    подъезд ноту не рвут."""
    keys = np.arange(LOW, HIGH + 1)
    away = np.abs(pitch[:, None] - keys[None, :])
    cost = np.minimum(away, 1.6) ** 1.5 * 1.15             # дальше полутора тонов уже всё равно
    if tones is not None:
        own = np.array([tones(i) for i in range(len(pitch))])[:, keys % 12]
        cost = cost + np.where(own, 0, .30)
    emit = np.column_stack([-(cost * voiced[:, None] + (1 - voiced[:, None]) * .9), -voiced * .8])
    change = 3.2
    total, back = emit[0].copy(), []
    for row in emit[1:]:
        top = int(total.argmax())
        stay = total >= total[top] - change
        back.append(np.where(stay, np.arange(len(total)), top))
        total = np.where(stay, total, total[top] - change) + row
    path = [int(total.argmax())]
    for source in reversed(back):
        path.append(int(source[path[-1]]))
    path = np.array(path[::-1])
    return np.where(path == len(keys), 0, path + LOW)


def syllables(power, attacks, a, b):
    """Где внутри ноты начался новый слог: провал громкости или атака, услышанная сетью."""
    cuts, piece = [], smooth(power[a:b], 3)
    for i in range(5, len(piece) - 5):
        near = piece[max(0, i - 14):i], piece[i + 1:i + 15]
        if piece[i] == piece[max(0, i - 7):i + 8].min() and piece[i] < .5 * min(near[0].max(), near[1].max()):
            rise = i + int(np.argmax(np.diff(piece[i:i + 9]))) if i + 9 < len(piece) else i
            cuts.append(a + rise)        # слог начинается там, где голос возвращается
    for f in attacks:
        if a + 8 < f < b - 8 and all(abs(f - c) > 10 for c in cuts):
            rise = power[f:f + 6].max() / (power[max(0, f - 5):f + 1].min() + 1e-6)
            if rise > 1.35:
                cuts.append(f)
    out = []
    for c in sorted(cuts):
        if not out or c - out[-1] > 8:
            out.append(c)
    return out


def notes(low, a4=440.0, heard=(), tones=None):
    """[[начало с, конец с, midi, сила]] — мелодия голоса.

    heard — ноты notenet с того же голоса: от них берём только моменты атак.
    tones(секунда) — 12 флагов «своя ступень» или None."""
    pitch, voiced, power, fine = track(low, a4, heard)
    if not len(pitch):
        return []
    found = cells(pitch, voiced, None if tones is None else lambda i: tones(i / FPS))
    attacks = sorted({int(round(n[0] * FPS)) for n in heard if n[3] >= .3})
    out, i = [], 0
    while i < len(found):
        j = i + 1
        while j < len(found) and found[j] == found[i]:
            j += 1
        if found[i]:
            edges = [i, *syllables(fine, attacks, i, j), j]
            for a, b in zip(edges, edges[1:]):
                strength = float(np.clip(voiced[a:b].mean() * (.45 + .55 * min(1, power[a:b].max())), 0, 1))
                out.append([a, b, int(found[i]), strength])
        i = j
    out = quiet(octaves(foreign(tidy(glides(out, pitch)), pitch, tones)), power)
    return [[round(a / FPS, 3), round(b / FPS, 3), midi, round(s, 3)] for a, b, midi, s in out]


def glides(line_, pitch, most=.16):
    """Подъезд — не нота: короткий кусок, где высота всё время едет к соседу, отдаём соседу."""
    out = [list(n) for n in line_]
    i = 0
    while i < len(out):
        a, b, midi, _ = out[i]
        piece = pitch[a:b]
        if b - a <= most * FPS and len(piece) >= 4:
            ride = float(piece[-1] - piece[0])
            rest = float(np.abs(np.diff(piece)).sum()) + 1e-6
            still = float(np.mean(np.abs(piece - np.median(piece)) < .22))
            after = out[i + 1] if i + 1 < len(out) and out[i + 1][0] - b <= 2 else None
            before = out[i - 1] if i and a - out[i - 1][1] <= 2 else None
            if abs(ride) > .55 and abs(ride) > .7 * rest and still < .75:
                if after and (after[2] - midi) * ride > 0 and abs(after[2] - midi) <= 4:
                    after[0] = a
                    out.pop(i)
                    continue
                if before and (midi - before[2]) * ride > 0 and abs(before[2] - midi) <= 4 and not after:
                    before[1] = b
                    out.pop(i)
                    continue
        i += 1
    return out


def foreign(line_, pitch, tones, most=.2):
    """Короткий проскок мимо гаммы рядом со своей нотой — неточная интонация, а не хроматизм."""
    if tones is None:
        return line_
    out = [list(n) for n in line_]
    i = 0
    while i < len(out):
        a, b, midi, _ = out[i]
        if b - a > most * FPS or tones(a / FPS)[midi % 12]:
            i += 1
            continue
        real = float(np.median(pitch[a:b]))
        sides = [n for n in (out[i - 1] if i and a - out[i - 1][1] <= 3 else None,
                             out[i + 1] if i + 1 < len(out) and out[i + 1][0] - b <= 3 else None)
                 if n and abs(n[2] - midi) <= 2]
        if sides:
            best = min(sides, key=lambda n: abs(n[2] - real))
            best[0], best[1] = min(best[0], a), max(best[1], b)
            out.pop(i)
            continue
        own = [m for m in (midi - 1, midi + 1) if tones(a / FPS)[m % 12]]
        if own:
            out[i][2] = min(own, key=lambda m: abs(m - real))
        i += 1
    return out


def octaves(line_, reach=6):
    """Одинокий прыжок ровно туда и обратно через октаву в плотной фразе — ошибка слуха."""
    out = [list(n) for n in line_]
    for i, (a, b, midi, _) in enumerate(line_):
        near = [n[2] for k, n in enumerate(line_) if k != i and abs(k - i) <= reach
                and abs(n[0] - a) < 4 * FPS]
        if len(near) < 4:
            continue
        middle = float(np.median(near))
        for moved in (midi - 12, midi + 12):
            if abs(midi - middle) >= 9 and abs(moved - middle) <= 4 and \
                    sum(abs(n - midi) <= 3 for n in near) == 0:
                out[i][2] = moved
    return out


def quiet(line_, power, share=.24):
    """Тихие призраки в паузах — фон, просочившийся сквозь отделение голоса, а не пение."""
    if len(line_) < 4:
        return line_
    loud = np.array([np.percentile(power[a:b], 80) for a, b, *_ in line_])
    size = np.array([b - a for a, b, *_ in line_])
    out = []
    for i, note in enumerate(line_):
        near = [k for k in range(len(line_)) if abs(line_[k][0] - note[0]) < 8 * FPS]
        order = sorted(near, key=lambda k: loud[k])
        half, total = 0, size[near].sum()
        for k in order:                  # громкость, выше которой поют половину времени вокруг
            half += size[k]
            if half * 2 >= total:
                break
        if loud[i] >= share * max(loud[k], .5 * np.median(loud)):
            out.append(note)
    return out


def tidy(line_):
    """Огрызки: проскок между двумя нотами отдаём соседу, одинокий выкидываем."""
    least = int(SHORT * FPS)
    out = [list(n) for n in line_]
    i = 0
    while i < len(out):
        a, b, midi, _ = out[i]
        if b - a >= least + (3 if out[i][3] < .35 else 0):
            i += 1
            continue
        after = out[i + 1] if i + 1 < len(out) and out[i + 1][0] - b <= 3 else None
        before = out[i - 1] if i and a - out[i - 1][1] <= 3 else None
        if after and abs(after[2] - midi) <= 3:        # подъезд к следующей ноте
            after[0] = a
        elif before and abs(before[2] - midi) <= 3:    # спад с предыдущей
            before[1] = b
        out.pop(i)
    # голос живёт в своих полутора октавах: выбросы за край — чужой звук или ошибка в октаву
    if len(out) >= 12:
        weight = np.repeat([n[2] for n in out], [max(1, (n[1] - n[0]) // 5) for n in out])
        lowest, highest = np.percentile(weight, 2) - 5, np.percentile(weight, 98) + 5
        out = [n for n in out if lowest <= n[2] <= highest]
    return out
