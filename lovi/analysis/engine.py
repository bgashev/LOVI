"""Весь разбор: файл → словарь с долями, тактами, тональностями, аккордами и пометками.

Пометки: sure — уверенно, doubt — под сомнением (с вариантами и причиной),
none — определить нельзя (с причиной), ok — проверено человеком."""
import numpy as np

from . import dsp, harmony, rhythm

LONGEST = 15 * 60


class Cancelled(Exception):
    pass


class TooShort(Exception):
    pass


def mark(kind, start, end, val, st="sure", alt=None, why=""):
    return {"kind": kind, "start": round(float(start), 3), "end": round(float(end), 3),
            "val": val, "st": st, "alt": alt or [], "why": why}


def analyze(audio, progress=lambda *_: None, cancelled=lambda: False, forced_bpm=None):
    """audio — (2, N) при 44100 Гц. forced_bpm — темп, выбранный человеком вместо найденного."""
    def step(share, text):
        if cancelled():
            raise Cancelled()
        progress(share, text)

    audio = audio[:, :LONGEST * dsp.RATE]
    duration = audio.shape[1] / dsp.RATE
    if duration < 8:
        raise TooShort("нужно хотя бы 8 секунд звука")
    mono = audio.mean(axis=0).astype(np.float32)
    if np.abs(mono).max() < 1e-3:
        raise TooShort("в файле тишина")
    step(.04, "Меряем громкость и стерео")
    corr, width = dsp.stereo(audio)
    lufs = dsp.loudness(audio)
    result = {"duration": round(duration, 3), "lufs": None if lufs is None else round(lufs, 1),
              "peak": round(dsp.true_peak(audio), 1), "clips": dsp.clips(audio),
              "corr": corr, "width": width, "wave": dsp.envelope(mono)}
    low = dsp.halve(mono)
    result["spectrum"] = dsp.spectrum(low)

    step(.18, "Ищем пульс")
    env, thump = dsp.onsets(low)
    bpm, other, period, clear = rhythm.tempo(env, forced_bpm)
    step(.34, "Расставляем доли")
    marks = rhythm.beats(env, period)
    times = marks / rhythm.FPS
    if len(times) < 8:
        raise TooShort("пульс не нашёлся: слишком мало ударов")
    # доли на всю длину: начало и хвост достраиваются тем же шагом
    first, last = np.diff(times[:5]).mean(), np.diff(times[-5:]).mean()
    head = np.arange(times[0] - first, -first * .5, -first)[::-1]
    tail = np.arange(times[-1] + last, duration - last * .4, last)
    times = np.concatenate([np.clip(head, 0, None), times, tail])
    edges = np.append(times, duration)

    step(.46, "Слушаем строй")
    found = harmony.peaks(low)
    a4, steady = harmony.tuning(found)
    result["a4"] = mark("a4", 0, duration, round(a4, 1), "sure" if steady > .45 else
                        "doubt" if steady > .2 else "none",
                        why="" if steady > .45 else "Высота нот плавает или тональных звуков мало.")
    step(.62, "Разбираем ноты")
    full, bass = harmony.chroma(found, a4 if steady > .2 else 440)
    full, bass = harmony.sync(full, edges), harmony.sync(bass, edges)
    count = len(full)
    flat = harmony.sync(harmony.noisiness(low)[:, None], edges)[:, 0]
    tone = harmony.tonal(full) * np.clip((.3 - flat) / .15, 0, 1)
    frame = np.clip((edges[:-1] * rhythm.FPS).astype(int), 0, len(env) - 1)
    pulse = clear[frame]

    step(.72, "Считаем такты и размер")

    def around(series, at):
        a, b = max(0, at - 3), min(len(series), at + 6)
        return float(series[a:b].max(initial=0))

    hit = np.array([around(thump, f) + .35 * around(env, f) for f in frame])
    unit = full / (np.linalg.norm(full, axis=1, keepdims=True) + 1e-9)
    change = np.concatenate([[0], 1 - (unit[1:] * unit[:-1]).sum(axis=1)])
    accent = hit / (hit.std() + 1e-9) + 1.4 * change / (change.std() + 1e-9)
    grid = rhythm.meter(accent)
    downs = [i for i, (_, p) in enumerate(grid) if p == 0]
    if not downs or downs[0] > 0:
        downs.insert(0, 0)

    step(.82, "Подбираем аккорды")
    score = harmony.chord_scores(full, bass)
    silent = np.where(tone < .12, 2.0, .45)  # состояние «нет аккорда»
    emit = np.column_stack([score, silent])
    cost = np.array([.07 if i in set(downs) else .2 for i in range(count)])
    path = harmony.viterbi(emit, cost)
    chords, i = [], 0
    none_id = len(harmony.CHORDS)
    while i < count:
        j = i + 1
        while j < count and path[j] == path[i]:
            j += 1
        chords.append(_chord(path[i], none_id, score[i:j], tone[i:j], edges[i], edges[j]))
        i = j

    step(.9, "Определяем тональности")
    bars = [(a, b) for a, b in zip(downs, downs[1:] + [count]) if b > a]
    heard = [i for i, (a, b) in enumerate(bars) if np.median(tone[a:b]) >= .12]
    keys = [None] * len(bars)
    scores = np.zeros((len(bars), 24))
    if heard:
        spread = np.array([full[bars[i][0]:bars[i][1]].sum(axis=0) for i in heard])
        wide = np.array([spread[max(0, k - 2):k + 3].sum(axis=0) for k in range(len(heard))])
        local = harmony.key_scores(wide) * .6 + harmony.key_scores(spread) * .25
        for k, i in enumerate(heard):
            a, b = bars[i]
            used = [c for c in path[a:b] if c != none_id]
            for key in range(24):
                local[k, key] += .55 * np.mean([harmony.fits(key, c) for c in used]) if used else 0
        if used_first := [c for c in path[bars[heard[0]][0]:bars[heard[0]][1]] if c != none_id]:
            # с чего музыка начинается, то чаще всего и тоника
            local[0] += [.4 * max(0, harmony.fits(key, used_first[0])) for key in range(24)]
        for k, key in enumerate(harmony.viterbi(local, np.full(len(heard), .45))):
            keys[heard[k]] = key
            scores[heard[k]] = local[k]
    parts, i = [], 0
    while i < len(bars):
        j = i + 1
        while j < len(bars) and keys[j] == keys[i]:
            j += 1
        parts.append(_part(keys[i], scores[i:j], j - i, edges[bars[i][0]], edges[bars[j - 1][1]]))
        i = j

    step(.96, "Отмечаем сомнения")
    meters, i = [], 0
    sizes = [grid[a][0] if np.median(tone[a:b]) >= .12 or np.median(pulse[a:b]) > .35 else 0
             for a, b in bars]
    while i < len(bars):
        j = i + 1
        while j < len(bars) and sizes[j] == sizes[i]:
            j += 1
        a, b = bars[i][0], bars[j - 1][1]
        meters.append(_meter(sizes[i], accent[a:b], pulse[a:b], edges[a], edges[b]))
        i = j

    values = 60 / np.diff(edges[:-1])
    smooth = [float(np.median(values[max(0, k - 2):k + 3])) for k in range(len(values))]
    result["tempo"] = [[round(float(t), 2), round(v, 1) if p > .12 else 0]
                       for t, v, p in zip(times[:-1], smooth, pulse)]
    shown = str(int(round(bpm)))
    if forced_bpm:  # человек сказал сам: показываем его число
        result["bpm"] = mark("bpm", 0, duration, str(int(round(forced_bpm))), "ok")
    elif float(np.median(clear)) < .12:
        result["bpm"] = mark("bpm", 0, duration, shown, "none",
                             why="Ровного пульса нет: темп посчитать не из чего.")
    elif other:
        result["bpm"] = mark("bpm", 0, duration, shown, "doubt", [shown, str(int(round(other)))],
                             "Возможен двойной или половинный счёт.")
    else:
        spread = np.std([v for _, v in result["tempo"] if v]) / bpm if bpm else 0
        result["bpm"] = mark("bpm", 0, duration, shown, "sure",
                             why="Темп меняется по ходу: смотри график." if spread > .05 else "")
    result.update(beats=[round(float(t), 3) for t in edges[:-1]],
                  bars=[round(float(edges[a]), 3) for a, _ in bars],
                  parts=parts, chords=chords, meters=meters)
    progress(1.0, "Готово")
    return result


def _chord(state, none_id, score, tone, start, end):
    mean = score.mean(axis=0)
    if state == none_id or tone.mean() < .12:
        return mark("chord", start, end, "?", "none",
                    why="Нет внятных звуков с устойчивой высотой: шум, ударные или тишина.")
    order = [int(i) for i in np.argsort(mean)[::-1] if i != state]
    second = order[0]
    margin = mean[state] - mean[second]
    name, alt = harmony.chord_name(state), harmony.chord_name(second)
    if margin > .03 and mean[state] > .72 and tone.mean() > .3:
        return mark("chord", start, end, name)
    if harmony.CHORDS[state][0] == harmony.CHORDS[second][0]:
        why = "Корень слышен, а вид аккорда нет: терция или септима звучит слабо."
    elif len({(harmony.CHORDS[state][0] + t) % 12 for t in harmony.CHORDS[state][2]}
             & {(harmony.CHORDS[second][0] + t) % 12 for t in harmony.CHORDS[second][2]}) >= 2:
        why = "Набор нот подходит под оба аккорда."
    else:
        why = "Аккорд звучит неотчётливо: мешают мелодия, ударные или плотный микс."
    return mark("chord", start, end, name, "doubt", [name, alt], why)


def _part(key, scores, length, start, end):
    if key is None:
        return mark("part", start, end, "?", "none",
                    why="Здесь нет гармонии, по которой можно судить о тональности.")
    mean = scores.mean(axis=0)
    second = int([i for i in np.argsort(mean)[::-1] if i != key][0])
    name, alt = harmony.key_name(key), harmony.key_name(second)
    close = mean[key] - mean[second] < .12
    if harmony.relative(key, second):
        close = mean[key] - mean[second] < .22  # у параллельных общие ноты, спрос строже
    if not close and length >= 4:
        return mark("part", start, end, name)
    if length < 4:
        why = "Кусок слишком короткий: это может быть отклонение, а не модуляция."
    elif harmony.relative(key, second):
        why = "Параллельные тональности: ноты общие, тоника читается неясно."
    else:
        why = "Две тональности объясняют этот кусок почти одинаково."
    return mark("part", start, end, name, "doubt", [name, alt], why)


def _meter(size, accent, pulse, start, end):
    name = f"{size}/4"
    if not size or float(np.median(pulse)) < .1:
        return mark("meter", start, end, "?", "none", why="Нет ровного пульса: свободное время.")
    margin, strength = rhythm.meter_margin(accent, size)
    if margin > .12 and strength > .35 and len(accent) >= size * 3:
        return mark("meter", start, end, name)
    other = "6/8" if size == 3 else "3/4"
    return mark("meter", start, end, name, "doubt", [name, other],
                "Сильные доли выделены слабо: размер может быть другим.")
