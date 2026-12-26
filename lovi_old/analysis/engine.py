"""Весь разбор: файл → словарь с долями, тактами, тональностями, аккордами и пометками.

Пометки: sure — уверенно, doubt — под сомнением (с вариантами и причиной),
none — определить нельзя (с причиной), ok — проверено человеком."""
import numpy as np

from . import chordnet, dsp, harmony, model, rhythm, structure

LONGEST = 15 * 60


class Cancelled(Exception):
    pass


class TooShort(Exception):
    pass


def mark(kind, start, end, val, st="sure", alt=None, why=""):
    return {"kind": kind, "start": round(float(start), 3), "end": round(float(end), 3),
            "val": val, "st": st, "alt": alt or [], "why": why}


def analyze(audio, progress=lambda *_: None, cancelled=lambda: False, forced_bpm=None, backing=None,
            grid=None, chords=None):
    """audio — (2, N) при 44100 Гц. forced_bpm — темп, выбранный человеком вместо найденного.
    backing — тот же трек без вокала: по нему слушаем только гармонию (строй, аккорды,
    тональности, разделы). Темп, доли, такты и размер всегда по оригиналу, чтобы сетка не ехала.
    grid(low) — сетка от нейросети (beatnet): (доли, номера сильных, долей в такте) или None.
    Темп, названный человеком, важнее неё.
    chords(low) — вероятности аккордов от нейросети (chordnet) или None."""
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
    net = None if grid is None or forced_bpm else grid(low)
    if net is None:
        times = rhythm.beats(env, period) / rhythm.FPS
    else:
        times, strong_at, net_size = net
        bpm, other = float(60 / np.median(np.diff(times))), None
    if len(times) < 8:
        raise TooShort("пульс не нашёлся: слишком мало ударов")
    # доли на всю длину: начало и хвост достраиваются тем же шагом
    first, last = np.diff(times[:5]).mean(), np.diff(times[-5:]).mean()
    head = np.arange(times[0] - first, -first * .5, -first)[::-1]
    tail = np.arange(times[-1] + last, duration - last * .4, last)
    times = np.concatenate([np.clip(head, 0, None), times, tail])
    if net is not None:  # номера сильных долей сдвигаются на достроенное начало
        strong_at = [i + len(head) for i in strong_at]
    edges = np.append(times, duration)
    even = None if net is None else rhythm.even(times, len(head), len(times) - len(tail))

    step(.46, "Слушаем строй")
    heard_mix = harmony.peaks(low)
    if backing is None:
        harm, found = low, heard_mix
    else:
        harm = dsp.halve(backing[:, :audio.shape[1]].mean(axis=0).astype(np.float32))
        harm = np.pad(harm, (0, max(0, len(low) - len(harm))))[:len(low)]
        found = harmony.peaks(harm)
    a4, steady = harmony.tuning(found)
    result["a4"] = mark("a4", 0, duration, round(a4, 1), "sure" if steady > .45 else
                        "doubt" if steady > .2 else "none",
                        why="" if steady > .45 else "Высота нот плавает или тональных звуков мало.")
    step(.62, "Разбираем ноты")
    full, bass = harmony.chroma(found, a4 if steady > .2 else 440)
    full, bass = harmony.sync(full, edges), harmony.sync(bass, edges)
    count = len(full)
    flat = harmony.sync(harmony.noisiness(harm)[:, None], edges)[:, 0]
    tone = harmony.tonal(full) * np.clip((.3 - flat) / .15, 0, 1)
    # для сетки тактов — всегда ноты и тональность звука целиком
    if backing is None:
        grid_full, grid_tone = full, tone
    else:
        a4_mix, steady_mix = harmony.tuning(heard_mix)
        grid_full = harmony.sync(harmony.chroma(heard_mix, a4_mix if steady_mix > .2 else 440)[0], edges)
        grid_flat = harmony.sync(harmony.noisiness(low)[:, None], edges)[:, 0]
        grid_tone = harmony.tonal(grid_full) * np.clip((.3 - grid_flat) / .15, 0, 1)
    frame = np.clip((edges[:-1] * rhythm.FPS).astype(int), 0, len(env) - 1)
    pulse = clear[frame]
    if even is not None:         # доли нашла нейросеть: ровность видна по ним самим, а не по силе ударов
        pulse = np.where(even, np.maximum(pulse, .5), np.minimum(pulse, .05))

    step(.72, "Считаем такты и размер")

    def around(series, at):
        a, b = max(0, at - 3), min(len(series), at + 6)
        return float(series[a:b].max(initial=0))

    hit = np.array([around(thump, f) + .35 * around(env, f) for f in frame])
    unit = grid_full / (np.linalg.norm(grid_full, axis=1, keepdims=True) + 1e-9)
    change = np.concatenate([[0], 1 - (unit[1:] * unit[:-1]).sum(axis=1)])
    accent = hit / (hit.std() + 1e-9) + 1.4 * change / (change.std() + 1e-9)
    size, size_margin = rhythm.song_meter(accent[pulse > .12] if (pulse > .12).sum() > 16 else accent)
    if net is None:
        found_grid = rhythm.meter(accent, 3.0, (size,))
        downs = [i for i, (_, p) in enumerate(found_grid) if p == 0]
    else:
        size, size_margin = net_size, 1.0
        first_down, last_down = strong_at[0], strong_at[-1]
        downs = (list(range(first_down % size, first_down, size)) + strong_at
                 + list(range(last_down + size, count, size)))
        downs = [i for i in downs if i < count]
    if not downs or downs[0] > 0:
        downs.insert(0, 0)

    step(.82, "Подбираем аккорды")
    none_id = len(harmony.CHORDS)
    heard_chords = None if chords is None else chords(harm)
    if heard_chords is None:
        score = harmony.chord_scores(full, bass)
        silent = np.where(tone < .12, 2.0, .45)  # состояние «нет аккорда»
        emit = np.column_stack([score, silent])
        strong = set(downs)
        cost = np.array([.1 if i in strong else .3 for i in range(count)])
    else:
        odds = chordnet.per_beat(*heard_chords, edges)
        odds[flat > .3] = np.eye(none_id + 1)[none_id]  # сплошной шум аккордом не называем
        score = odds[:, :none_id]
        emit = np.log(odds + 1e-3)
        # смена на сильной доле дешева, в середине такта дороже, на слабой — совсем редкость
        place, at = np.zeros(count, int), 0
        for i in range(count):
            at = 0 if i in set(downs) else at + 1
            place[i] = at
        cost = np.where(place == 0, .8, np.where(place * 2 == size, 1.8, 3.5))
    if heard_chords is not None:
        emit = emit + harmony.bass_root(bass, none_id)  # корень должен звучать в басу
    path = harmony.viterbi(emit, cost)

    def build(path):
        found, i = [], 0
        while i < count:
            j = i + 1
            while j < count and path[j] == path[i]:
                j += 1
            if heard_chords is None:
                item = _chord(path[i], none_id, score[i:j], tone[i:j], edges[i], edges[j])
            else:
                item = _net_chord(path[i], none_id, score[i:j], edges[i], edges[j])
            if path[i] != none_id:
                _inversion(item, int(path[i]), bass[i:j])
            found.append(item)
            i = j
        return found

    found_chords = build(path)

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
        # вся песня тянет к своей тональности: случайные соседи не должны рвать форму
        whole = harmony.key_scores(full.sum(axis=0)[None, :])[0]
        local += .2 * whole
        raw = harmony.viterbi(local, np.full(len(heard), .9))
        settled, side = structure.settle(raw, local)
        # параллельные делят одни ноты: тонику слышно по месту аккордов, а не по набору нот
        ways = [[(b - bars[i][0], int(path[b])) for b in range(*bars[i])
                 if path[b] != none_id and (b == bars[i][0] or path[b] != path[b - 1])] for i in heard]
        settled, side = structure.tonics(settled, side, ways, local)
        for k, key in enumerate(settled):
            keys[heard[k]] = int(key)
            scores[heard[k]] = local[k]
    else:
        side = []
    # вторая проходка: когда тональность известна, случайные чужие аккорды уступают своим
    if heard_chords is not None and any(k is not None for k in keys):
        beat_keys = [None] * count
        for (a, b), key in zip(bars, keys):
            beat_keys[a:b] = [key] * (b - a)
        again = harmony.viterbi(emit + harmony.key_prior(beat_keys, none_id), cost)
        if again != path:
            path = again
            found_chords = build(path)
    parts, i = [], 0
    while i < len(bars):
        j = i + 1
        while j < len(bars) and keys[j] == keys[i]:
            j += 1
        parts.append(_part(keys[i], scores[i:j], j - i, edges[bars[i][0]], edges[bars[j - 1][1]]))
        i = j

    # отклонения: короткие заходы и побочные доминанты внутри устойчивой тональности
    devs = [{"start": round(float(edges[bars[heard[a]][0]]), 3),
             "end": round(float(edges[bars[heard[b - 1]][1]]), 3),
             "val": harmony.key_name(int(key)), "via": ""} for a, b, key in side]
    spans, at = [], 0
    for i in range(1, count + 1):
        if i == count or path[i] != path[at]:
            spans.append((edges[at], edges[i], None if path[at] == none_id else int(path[at])))
            at = i

    def key_of(t):
        i = int(np.searchsorted(edges[[a for a, _ in bars]], t, "right")) - 1
        return keys[max(0, i)]

    for found_dev in structure.applied(spans, key_of):
        if not any(d["start"] - .1 <= found_dev["start"] < d["end"] for d in devs):
            devs.append(found_dev)
    devs.sort(key=lambda d: d["start"])

    if net is not None and size == 2 and chords is not None:
        # поп и рок почти не пишут на две четверти: это половинки такта на четыре
        joined = structure.pair_bars(bars, path)
        if joined:
            keys = [keys[k] for k, _ in joined]
            bars, size = [bar for _, bar in joined], 4

    step(.96, "Отмечаем сомнения")
    # размер один на песню; «свободно» только там, где пульса нет долго
    alive = [bool(np.median(grid_tone[a:b]) >= .12 or np.median(pulse[a:b]) > .35) for a, b in bars]
    alive = [x and float(np.median(pulse[a:b])) >= .1 for x, (a, b) in zip(alive, bars)]
    i = 0
    while i < len(alive):  # провалы короче четырёх тактов — это всё ещё тот же счёт
        j = i + 1
        while j < len(alive) and alive[j] == alive[i]:
            j += 1
        if not alive[i] and j - i < 4 and any(alive):
            alive[i:j] = [True] * (j - i)
        i = j
    meters, i = [], 0
    name = f"{size}/4"
    while i < len(bars):
        j = i + 1
        while j < len(bars) and alive[j] == alive[i]:
            j += 1
        a, b = edges[bars[i][0]], edges[bars[j - 1][1]]
        if not alive[i]:
            meters.append(mark("meter", a, b, "?", "none", why="Нет ровного пульса: свободное время."))
        elif net is not None:
            for first, last, beats_in in _runs([y - x for x, y in bars[i:j]], size):
                meters.append(mark("meter", edges[bars[i + first][0]], edges[bars[i + last - 1][1]],
                                   f"{beats_in}/4"))
        elif size_margin > .06:
            meters.append(mark("meter", a, b, name))
        else:
            second = "6/8" if size == 3 else "3/4"
            meters.append(mark("meter", a, b, name, "doubt", [name, second],
                               "Сильные доли выделены слабо: размер может быть другим."))
        i = j

    per_bar = np.array([full[a:b].sum(axis=0) for a, b in bars])
    envelope = np.asarray(result["wave"])
    starts = [float(edges[a]) for a, _ in bars] + [duration]
    loud = [float(envelope[int(a / duration * len(envelope)):max(int(b / duration * len(envelope)),
                  int(a / duration * len(envelope)) + 1)].mean()) for a, b in zip(starts, starts[1:])]
    form = structure.sections(starts, per_bar, loud,
                              [0 if k is None else harmony.KEYS[k][0] for k in keys])

    values = 60 / np.diff(edges[:-1])
    smooth = [float(np.median(values[max(0, k - 6):k + 7])) for k in range(len(values))]
    # короткий провал пульса не рвёт график
    weak = np.array([p <= .12 for p in pulse[:len(smooth)]])
    near = np.convolve(weak.astype(float), np.ones(9) / 9, "same")
    result["tempo"] = [[round(float(t), 2), 0 if w > .8 else round(v, 1)]
                       for t, v, w in zip(times[:-1], smooth, near)]
    shown = str(int(round(bpm)))
    if forced_bpm:  # человек сказал сам: показываем его число
        result["bpm"] = mark("bpm", 0, duration, str(int(round(forced_bpm))), "ok")
    elif float(np.median(pulse)) < .12:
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
                  parts=parts, chords=found_chords, meters=meters, devs=devs,
                  sections=[list(x) for x in form], size=size)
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
    root, _, tones = harmony.CHORDS[state]
    other_root, _, other_tones = harmony.CHORDS[second]
    # тот же корень и та же терция: спор лишь о надстройке, трезвучие слышно уверенно
    same_triad = root == other_root and tones[1] == other_tones[1]
    if mean[state] > .6 and tone.mean() > .2 and (margin > .025 or same_triad):
        return mark("chord", start, end, name)
    if root == other_root:
        why = "Корень слышен, а вид аккорда нет: терция звучит слабо."
    elif len({(root + t) % 12 for t in tones} & {(other_root + t) % 12 for t in other_tones}) >= 2:
        why = "Набор нот подходит под оба аккорда."
    else:
        why = "Аккорд звучит неотчётливо: мешают мелодия, ударные или плотный микс."
    return mark("chord", start, end, name, "doubt", [name, alt], why)


def _net_chord(state, none_id, score, start, end):
    """Метка по уверенности нейросети: сумма видов с тем же корнем и той же терцией."""
    if state == none_id:
        return mark("chord", start, end, "?", "none",
                    why="Нейросеть не слышит здесь аккорда: тишина, шум или одни ударные.")
    mean = score.mean(axis=0)
    root, _, tones = harmony.CHORDS[state]
    family = [i for i, (r, _, t) in enumerate(harmony.CHORDS) if r == root and t[1] == tones[1]]
    name = harmony.chord_name(state)
    if mean[family].sum() >= .55:
        return mark("chord", start, end, name)
    mean = mean.copy()
    mean[state] = -1
    alt = harmony.chord_name(int(mean.argmax()))
    return mark("chord", start, end, name, "doubt", [name, alt],
                "Нейросеть колеблется между этими аккордами.")


def _inversion(item, state, bass):
    """Если внизу уверенно звучит не корень, а другой тон аккорда: C/E, G/B."""
    low = bass.sum(axis=0)
    total = float(low.sum())
    if total <= 0:
        return
    root, _, tones = harmony.CHORDS[state]
    top = int(low.argmax())
    if (top != root and (top - root) % 12 in tones and low[top] / total > .5
            and low[root] / total < .15):
        item["val"] += "/" + harmony.NAMES[top]
        item["alt"] = [item["val"], *item["alt"][1:]] if item["alt"] else []


def _runs(lengths, size, least=4):
    """[(с какого такта, по какой, долей в такте)]. Размер меняется, только если новый держится
    хотя бы четыре такта: затакт и вставной такт в 2/4 размер песни не меняют."""
    out, i = [], 0
    while i < len(lengths):
        j = i + 1
        while j < len(lengths) and lengths[j] == lengths[i]:
            j += 1
        beats_in = lengths[i] if j - i >= least else out[-1][2] if out else size
        if out and out[-1][2] == beats_in:
            out[-1] = (out[-1][0], j, beats_in)
        else:
            out.append((i, j, beats_in))
        i = j
    return out


def _part(key, scores, length, start, end):
    if key is None:
        return mark("part", start, end, "?", "none",
                    why="Здесь нет гармонии, по которой можно судить о тональности.")
    mean = scores.mean(axis=0)
    second = int([i for i in np.argsort(mean)[::-1] if i != key][0])
    name, alt = harmony.key_name(key), harmony.key_name(second)
    close = mean[key] - mean[second] < .07
    if harmony.relative(key, second):
        close = mean[key] - mean[second] < .16  # у параллельных общие ноты, спрос строже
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
