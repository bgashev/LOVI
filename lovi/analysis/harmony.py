"""Строй, ноты по кадрам, аккорды и тональности."""
import numpy as np

from .dsp import LOW, frames

SIZE, HOP = 8192, 1024
FPS = LOW / HOP
NAMES = ("C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B")
KINDS = (("", (0, 4, 7)), ("m", (0, 3, 7)), ("7", (0, 4, 7, 10)), ("m7", (0, 3, 7, 10)),
         ("maj7", (0, 4, 7, 11)), ("sus4", (0, 5, 7)), ("sus2", (0, 2, 7)), ("dim", (0, 3, 6)))
EXTRA = {"": 0, "m": 0, "7": .035, "m7": .04, "maj7": .045, "sus4": .06, "sus2": .075, "dim": .07}
CHORDS = [(root, kind, tones) for root in range(12) for kind, tones in KINDS]
# профили тональностей Темперли
MAJOR = np.array([5, 2, 3.5, 2, 4.5, 4, 2, 4.5, 2, 3.5, 1.5, 4])
MINOR = np.array([5, 2, 3.5, 4.5, 2, 4, 2, 4.5, 3.5, 2, 1.5, 4])
KEYS = [(t, minor) for minor in (False, True) for t in range(12)]
FREQS = np.fft.rfftfreq(SIZE, 1 / LOW)


def chord_name(i):
    return NAMES[CHORDS[i][0]] + CHORDS[i][1]


def key_name(i):
    return NAMES[KEYS[i][0]] + ("m" if KEYS[i][1] else "")


def peaks(x):
    """По кадрам: (частоты, силы) заметных вершин спектра 55–2000 Гц."""
    lo, hi = int(55 * SIZE / LOW), int(2000 * SIZE / LOW)
    out = []
    for mag in frames(x, SIZE, HOP, 128):
        part = mag[:, lo - 1:hi + 2]
        mid = part[:, 1:-1]
        floor = np.maximum(mid.max(axis=1, keepdims=True) * .06, 1.5)
        top = (mid > part[:, :-2]) & (mid >= part[:, 2:]) & (mid > floor)
        for row, mask in zip(part, top):
            i = np.flatnonzero(mask) + 1
            a, b, c = np.log(row[i - 1] + 1e-9), np.log(row[i] + 1e-9), np.log(row[i + 1] + 1e-9)
            shift = np.clip(.5 * (a - c) / (a - 2 * b + c - 1e-12), -.5, .5)
            out.append(((i + lo - 1 + shift) * LOW / SIZE, row[i]))
    return out


def noisiness(x):
    """По кадрам: плоскостность спектра 100–2000 Гц. Ноты — около 0, шум — около 0.5."""
    lo, hi = int(100 * SIZE / LOW), int(2000 * SIZE / LOW)
    out = []
    for mag in frames(x, SIZE, HOP, 128):
        power = mag[:, lo:hi] ** 2 + 1e-9
        out.append(np.exp(np.log(power).mean(axis=1)) / power.mean(axis=1))
    return np.concatenate(out)


def tuning(found):
    """(частота A4, надёжность 0…1) по отклонению вершин от равномерной темперации."""
    total, weight = 0j, 0.0
    for freqs, mags in found:
        keep = freqs > 150
        cents = 12 * np.log2(freqs[keep] / 440)
        w = np.sqrt(mags[keep])
        total += (w * np.exp(2j * np.pi * cents)).sum()
        weight += w.sum()
    if not weight:
        return 440.0, 0.0
    offset = np.angle(total) / (2 * np.pi)
    return float(440 * 2 ** (offset / 12)), float(np.abs(total) / weight)


def chroma(found, a4):
    """(кадры, 12) — ноты целиком и отдельно бас."""
    full, bass = np.zeros((len(found), 12)), np.zeros((len(found), 12))
    for i, (freqs, mags) in enumerate(found):
        if not len(freqs):
            continue
        pc = np.round(69 + 12 * np.log2(freqs / a4)).astype(int) % 12
        w = mags ** .6
        np.add.at(full[i], pc, w / (1 + (freqs / 900) ** 2))
        low = freqs < 220
        np.add.at(bass[i], pc[low], w[low])
    return full, bass


def sync(values, times):
    """Среднее по кадрам между соседними временами."""
    marks = np.clip((np.asarray(times) * FPS).round().astype(int), 0, len(values) - 1)
    out = []
    for a, b in zip(marks[:-1], marks[1:]):
        pad = (b - a) // 8  # края долей смазаны соседями
        piece = values[a + pad:max(b - pad, a + pad + 1)]
        out.append(np.median(piece, axis=0) if len(piece) > 2 else piece.mean(axis=0))
    return np.array(out)


def templates():
    table = np.zeros((len(CHORDS), 12))
    for i, (root, _, tones) in enumerate(CHORDS):
        for n, tone in enumerate(tones):
            table[i, (root + tone) % 12] = 1.1 if n == 0 else 1.0 if n < 3 else .8
    return table / np.linalg.norm(table, axis=1, keepdims=True)


def chord_scores(full, bass):
    """(участки, аккорды) — насколько каждый аккорд похож на услышанное."""
    unit = full / (np.linalg.norm(full, axis=1, keepdims=True) + 1e-9)
    low = bass / (bass.sum(axis=1, keepdims=True) + 1e-9)
    score = unit @ templates().T
    for i, (root, kind, _) in enumerate(CHORDS):
        score[:, i] += .16 * low[:, root] - EXTRA[kind]
    return score


def key_prior(beat_keys, count_chords, weight=.35):
    """(доли, аккорды+«нет аккорда») — поправка к оценке: аккорды своей тональности чуть
    вероятнее чужих. Доля без тональности (None) поправки не получает."""
    table = np.zeros((len(beat_keys), count_chords + 1))
    cache = {}
    for i, key in enumerate(beat_keys):
        if key is None:
            continue
        if key not in cache:
            cache[key] = np.array([fits(key, c) for c in range(count_chords)])
        table[i, :count_chords] = weight * cache[key]
    return table


def bass_root(bass, count_chords, weight=.6):
    """(доли, аккорды+«нет аккорда») — бонус аккорду, чей корень звучит в басу."""
    low = bass / (bass.sum(axis=1, keepdims=True) + 1e-9)
    table = np.zeros((len(bass), count_chords + 1))
    for c in range(count_chords):
        table[:, c] = weight * low[:, CHORDS[c][0]]
    return table


def tonal(full):
    """Есть ли в участке внятные ноты: 0 — шум, 1 — чистое созвучие."""
    unit = full / (np.linalg.norm(full, axis=1, keepdims=True) + 1e-9)
    top3 = np.sort(unit ** 2, axis=1)[:, -4:].sum(axis=1)
    return np.clip((top3 - .45) / .35, 0, 1) * (full.sum(axis=1) > 1e-6)


def viterbi(emit, cost):
    """emit (T, S), cost[t] — штраф за смену состояния перед шагом t."""
    total, back = emit[0].copy(), []
    for t in range(1, len(emit)):
        best = int(total.argmax())
        switch = total[best] - cost[t]
        stay = total >= switch
        back.append(np.where(stay, np.arange(len(total)), best))
        total = np.where(stay, total, switch) + emit[t]
    path = [int(total.argmax())]
    for step in reversed(back):
        path.append(int(step[path[-1]]))
    return path[::-1]


def key_scores(full):
    """(участки, 24) — корреляция с профилями."""
    x = full - full.mean(axis=1, keepdims=True)
    x /= np.linalg.norm(x, axis=1, keepdims=True) + 1e-9
    table = np.array([np.roll(MINOR if minor else MAJOR, t) for t, minor in KEYS])
    table -= table.mean(axis=1, keepdims=True)
    table /= np.linalg.norm(table, axis=1, keepdims=True)
    return x @ table.T


def fits(key, chord):
    """Насколько аккорд свой в тональности: -0.3…1."""
    tonic, minor = KEYS[key]
    root, kind, tones = CHORDS[chord]
    scale = {0, 2, 3, 5, 7, 8, 10, 11} if minor else {0, 2, 4, 5, 7, 9, 11}
    inside = sum((root + t - tonic) % 12 in scale for t in tones) / len(tones)
    bonus = 0.0
    third = "m" if minor else ""
    if root == tonic and kind.replace("maj7", "").replace("m7", "m") == third:
        bonus = .4
    elif (root - tonic) % 12 == 7 and kind in ("", "7"):
        bonus = .45 if minor else .15  # мажорная доминанта минора — самая верная примета
    return (inside - .75) * 1.2 + bonus


def heads_of(first, phase, period, lead=0):
    """Аккорды, с которых начинается каждый круг. Вставной такт сбивает счёт: подхватываем заново."""
    home, out, at = CHORDS[first[phase]][0], [], phase
    while at < len(first):
        near = [i for i in range(at, min(at + period, len(first)))
                if first[i] is not None and CHORDS[first[i]][0] == home]
        if near:
            at = near[0]
        if at + lead < len(first) and first[at + lead] is not None:
            out.append(first[at + lead])
        at += period
    return out


def circle_start(first, period):
    """Такт, с которого пошёл круг. Лишний такт перед кругом (вступление, затакт) — не опора."""
    known = [i for i, c in enumerate(first) if c is not None]
    roots = [None if c is None else CHORDS[c][0] for c in first]
    same = [a is not None and a == b for a, b in zip(roots, roots[period:])]
    best, run = (0, known[0]), 0
    for i, hit in enumerate([*same, False]):
        if hit:
            run += 1
            continue
        if run > best[0]:
            best = (run, i - run)
        run = 0
    anchor = best[1]                    # здесь круг точно идёт ровно: по нему и сверяем начало
    circle = roots[anchor:anchor + period]
    for i in known:
        if i >= anchor:
            break
        hits = [roots[i + k] == circle[(i + k - anchor) % period] for k in range(period)]
        held = roots[i] == roots[i + 1] != circle[(i + 1 - anchor) % period]
        if hits[0] and sum(hits) >= .75 * period and not held:
            return i
    return anchor


def tonic_lean(bars, starts=()):
    """Что тоника в паре параллельных: +1 — минор, -1 — мажор, 0 — не понять.

    bars — [(доля такта, номер аккорда)…] по тактам, по порядку; пустой такт — []. Ноты у
    параллельных тональностей общие, поэтому профиль нот тут слеп: Cm–Ab–Eb–Bb он зовёт
    ми-бемоль мажором. starts — номера тактов, с которых начинаются разделы. Человек слышит тонику по местам: с чего начинается круг аккордов,
    чем начата и кончена песня, что стоит после доминанты.
    Возвращает {номер минорной тональности: перевес}."""
    first = [bar[0][1] if bar else None for bar in bars]
    chain = [c for bar in bars for _, c in bar]
    chain = [c for i, c in enumerate(chain) if not i or c != chain[i - 1]]
    if len(chain) < 3:
        return {}

    def is_triad(chord, root, minor):
        r, kind, _ = CHORDS[chord]
        return r == root and (kind in ("m", "m7") if minor else kind in ("", "maj7", "7"))

    # круг ищем и по тактам, и по самой цепочке аккордов: если такты съехали или темп взят вдвое
    # медленнее, такт начинается с чего попало, а порядок аккордов остаётся верным
    period, phase, circle, best = 0, 0, first, 0.0
    for line, sizes in ((chain, (2, 3, 4, 6, 8)), (first, (2, 4, 8))):
        for size in sizes:
            pairs = [(a, b) for a, b in zip(line, line[size:]) if a is not None and b is not None]
            if len(pairs) < 2 * size or len({CHORDS[c][0] for c in line if c is not None}) < 2:
                continue
            match = float(np.mean([CHORDS[a][0] == CHORDS[b][0] for a, b in pairs]))
            if match >= .6 and match > best + .05:
                period, circle, best = size, line, match
    if period:
        phase = circle_start(circle, period)
    out = {}
    for tonic in range(12):
        major = (tonic + 3) % 12
        votes = []          # (вес, +1 минор / -1 мажор)

        def vote(weight, chord):
            if chord is None:
                return
            if is_triad(chord, tonic, True):
                votes.append((weight, 1))
            elif is_triad(chord, major, False):
                votes.append((weight, -1))
        lead, share = 0, 1.0
        if period and CHORDS[circle[phase]][0] not in (tonic, major) and phase + 1 < len(circle):
            lead, share = 1, .6          # круг открыт затактом (Bb | Cm Ab Eb): опора — следующий такт
        vote(2.0 * share, circle[phase + lead] if period else chain[0])
        vote(.6 if period else 2.0, chain[-1])   # песня на круге часто просто затухает
        if period:                       # каждый оборот начинается с опоры
            heads = heads_of(circle, phase, period, lead)
            for chord in heads:
                vote(3.0 * share / len(heads), chord)
        openings = [first[i] for i in starts if i < len(first) and first[i] is not None]
        for chord in openings:           # раздел тоже чаще начинают с опоры
            vote(2.0 / len(openings), chord)
        links = list(zip(chain, chain[1:]))
        strong = [(a, b) for a, b in links if (CHORDS[a][0] - CHORDS[b][0]) % 12 == 7
                  and CHORDS[a][1] in ("", "7")]
        for a, b in strong:              # мажорная доминанта и её разрешение
            if CHORDS[a][0] == (tonic + 7) % 12 and is_triad(b, tonic, True):
                votes.append((6.0 / max(len(links) / 8, 1), 1))
            elif CHORDS[a][0] == (tonic + 10) % 12 and is_triad(b, major, False):
                votes.append((3.0 / max(len(links) / 8, 1), -1))
        total = sum(w for w, _ in votes)
        if total:
            out[tonic] = sum(w * s for w, s in votes) / max(total, 3.0)
    return out


def relative(a, b):
    (ta, ma), (tb, mb) = KEYS[a], KEYS[b]
    return ma != mb and (tb - ta) % 12 == (3 if ma else 9)
