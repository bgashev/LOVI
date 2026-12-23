"""Темп (с изменениями), доли и метроритм."""
import numpy as np

from .dsp import LOW, RATE, halve, onsets

HOP = 256
FPS = LOW / HOP
SPAN, STEP = int(8 * FPS), int(2 * FPS)  # окно и шаг местного темпа
LAGS = np.arange(int(FPS * 60 / 220), int(FPS * 60 / 45) + 1)


def _correlate(piece):
    piece = piece - piece.mean()
    size = 1 << int(np.ceil(np.log2(2 * len(piece) + 1)))
    ac = np.fft.irfft(np.abs(np.fft.rfft(piece, size)) ** 2)[:int(LAGS[-1]) * 2 + 2]
    ac = np.pad(ac, (0, max(0, int(LAGS[-1]) * 2 + 2 - len(ac))))
    return ac / (ac[0] + 1e-9)


def tempo(env, forced=None):
    """(общий BPM, второй вариант или None, периоды по кадрам, ясность пульса по кадрам)."""
    padded = np.pad(env, (SPAN // 2, SPAN // 2))
    starts = range(0, len(env), STEP)
    table = np.array([_correlate(padded[s:s + SPAN]) for s in starts])
    comb = table[:, LAGS] + .5 * table[:, LAGS * 2]
    bpm = 60 * FPS / LAGS
    prior = np.exp(-.5 * (np.log2(bpm / 120) / .9) ** 2)
    score = np.maximum(comb, 0).mean(axis=0) * prior
    best = int(score.argmax())
    if forced:  # темп задал человек: ищем только рядом с ним
        best = int(np.abs(bpm - forced).argmin())
    main = LAGS[best]
    other, strength = None, 0
    for ratio in (.5, 2):
        near = np.flatnonzero(np.abs(LAGS - main * ratio) <= max(2, main * ratio * .04))
        if len(near):
            i = near[score[near].argmax()]
            if score[i] > .78 * score[best] and score[i] > strength:
                other, strength = float(bpm[i]), score[i]
    # местный темп: Витерби вокруг общего, скачки стоят дорого
    near = 1.12 if forced else 1.42
    allow = np.flatnonzero((LAGS > main / near) & (LAGS < main * near))
    emit = comb[:, allow] * np.exp(-.5 * (np.log2(LAGS[allow] / main) / .35) ** 2)
    jump = 2.0 * np.abs(np.log2(LAGS[allow][:, None] / LAGS[allow][None, :]))
    total, back = emit[0].copy(), []
    for row in emit[1:]:
        options = total[None, :] - jump
        back.append(options.argmax(axis=1))
        total = options.max(axis=1) + row
    path = [int(total.argmax())]
    for step in reversed(back):
        path.append(int(step[path[-1]]))
    local = LAGS[allow][path[::-1]].astype(float)
    for i, lag in enumerate(local):  # дробный период по вершине параболы
        lag = int(lag)
        a, b, c = table[i, lag - 1:lag + 2]
        if a - 2 * b + c < 0:
            local[i] = lag + np.clip(.5 * (a - c) / (a - 2 * b + c), -.5, .5)
    clear = np.array([table[i, int(round(lag))] for i, lag in enumerate(local)])
    at = np.arange(len(env))
    centers = np.arange(len(local)) * STEP
    return (float(60 * FPS / np.median(local)), other,
            np.interp(at, centers, local), np.interp(at, centers, clear))


def beats(env, period, tightness=90.0):
    """Доли динамическим программированием (Эллис): сильные удары с ровным шагом."""
    n = len(env)
    score, back = env.astype(float).copy(), np.full(n, -1)
    for i in range(n):
        p = period[i]
        lo, hi = max(0, i - int(2 * p)), i - int(p / 2)
        if hi <= lo:
            continue
        options = score[lo:hi] - tightness * np.log((i - np.arange(lo, hi)) / p) ** 2 / 10
        j = int(options.argmax())
        if options[j] > 0:
            score[i] += options[j]
            back[i] = lo + j
    last = max(0, n - int(2 * period[-1]))
    path = [last + int(score[last:].argmax())]
    while back[path[-1]] >= 0:
        path.append(int(back[path[-1]]))
    return np.array(path[::-1])


SHORTEST = 4.0  # секунд: из меньшего куска средний темп не посчитать


def fragment(audio, start, end, near=None):
    """Средний темп выделенного отрывка. audio — (2, N) при 44100 Гц, near — темп всей песни:
    по нему выбираем счёт (обычный, а не вдвое быстрее или медленнее).

    Возвращает {"bpm", "low", "high", "beats"} или None, если ровных ударов не нашлось."""
    piece = audio[:, int(start * RATE):int(end * RATE)].mean(axis=0).astype(np.float32)
    if len(piece) < SHORTEST * RATE or np.abs(piece).max() < 1e-3:
        return None
    env = onsets(halve(piece))[0]
    found, _, period, clear = tempo(env)
    if float(np.median(clear)) < .1:
        return None
    if near:
        while found < near / 1.5:
            found, period = found * 2, period / 2
        while found > near * 1.5:
            found, period = found / 2, period * 2
    times = beats(env, period) / FPS
    gaps = np.diff(times)
    if len(gaps) < 4:
        return None
    gaps = gaps[np.abs(gaps / np.median(gaps) - 1) < .25]  # сбои и паузы не в счёт
    smooth = np.array([np.median(gaps[max(0, i - 2):i + 3]) for i in range(len(gaps))])
    return {"bpm": round(float(60 / gaps.mean()), 1), "low": round(float(60 / np.percentile(smooth, 95)), 1),
            "high": round(float(60 / np.percentile(smooth, 5)), 1), "beats": len(gaps) + 1}


def meter(accent, penalty=2.5, sizes=(4, 3)):
    """accent (по долям) → список (размер, позиция в такте) для каждой доли."""
    states = [(m, p) for m in sizes for p in range(m)]
    a = accent - np.median(accent)
    a = a / (np.abs(a).mean() + 1e-9)

    def gain(state, value):
        m, p = state
        if p == 0:
            return value
        if m == 4 and p == 2:
            return value * .15 - .1
        return -value / (m - 1)

    total = np.array([gain(s, a[0]) - (0 if s[0] == sizes[0] else .3) for s in states])
    back = []
    for value in a[1:]:
        nxt, came = np.full(len(states), -np.inf), np.zeros(len(states), int)
        for i, (m, p) in enumerate(states):
            for j, (pm, pp) in enumerate(states):
                if p == 0 and pp == pm - 1:
                    cost = 0 if pm == m else penalty
                elif p == 0 and len(sizes) == 1:
                    cost = penalty * 3  # неполный такт (сбой сетки) дорог, но возможен
                elif p and pm == m and pp == p - 1:
                    cost = 0
                else:
                    continue
                if total[j] - cost > nxt[i]:
                    nxt[i], came[i] = total[j] - cost, j
        total = nxt + np.array([gain(s, value) for s in states])
        back.append(came)
    path = [int(total.argmax())]
    for came in reversed(back):
        path.append(int(came[path[-1]]))
    return [states[i] for i in path[::-1]]


def even(times, first, last, wide=4, slack=.12):
    """Для каждой доли: идёт ли рядом ровный шаг. Достроенные края (до first и с last) не в счёт."""
    gaps = np.diff(times)
    if not len(gaps):
        return np.zeros(len(times), bool)
    local = np.array([np.median(gaps[max(0, i - wide):i + wide + 1]) for i in range(len(gaps))])
    good = np.abs(gaps / local - 1) < slack
    good = np.append(good, good[-1])
    at = np.arange(len(times))
    return good & (at >= first) & (at < last)


def meter_margin(accent, size):
    """Насколько уверенно в куске акценты повторяются с шагом size, а не с другим."""
    a = accent - accent.mean()

    def strength(m):
        if len(a) < m * 2:
            return 0.0
        return max(a[p::m].mean() for p in range(m)) / (np.abs(a).mean() + 1e-9)

    return strength(size) - strength(7 - size), strength(size)


def song_meter(accent):
    """Один размер на всю песню: 4 или 3, и насколько он выделяется (0 — наугад)."""
    four, three = meter_margin(accent, 4), meter_margin(accent, 3)
    # на 3 переходим только при явном перевесе: в живой музыке 4/4 встречается несравнимо чаще
    size = 3 if three[1] > four[1] * 1.18 and three[0] > .1 else 4
    margin = (three if size == 3 else four)[0]
    return size, float(margin)
