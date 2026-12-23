"""Что человек зовёт формой: отклонения, модуляции «из → в», разделы по повторам."""
import numpy as np

from . import harmony

SHORT_KEY = 8  # тактов: заход в другую тональность короче этого не считается модуляцией
INTERVALS = {1: "малая секунда вверх", 2: "большая секунда вверх", 3: "малая терция вверх",
             4: "большая терция вверх", 5: "кварта вверх", 6: "тритон", 7: "квинта вверх",
             8: "малая терция… вниз на большую", 9: "малая терция вниз", 10: "большая секунда вниз",
             11: "малая секунда вниз", 0: "та же тоника"}
INTERVALS[8] = "большая терция вниз"
SIGNS = {0: 0, 7: 1, 2: 2, 9: 3, 4: 4, 11: 5, 6: 6, 1: -5, 8: -4, 3: -3, 10: -2, 5: -1}


def settle(path, scores, shortest=SHORT_KEY):
    """Тональности по тактам → устойчивые участки; короткие заходы отдаются соседу.

    Возвращает (новый путь, [(от, до, тональность захода)])."""
    path, side = list(path), []
    while True:
        runs, i = [], 0
        while i < len(path):
            j = i + 1
            while j < len(path) and path[j] == path[i]:
                j += 1
            runs.append((i, j))
            i = j
        if len(runs) < 2:
            return path, side
        # края трека короче: вступление и финал имеют право на свою тональность от 4 тактов
        need = [shortest if 0 < n < len(runs) - 1 else shortest // 2 for n in range(len(runs))]
        bad = [(b - a, n) for n, (a, b) in enumerate(runs) if b - a < need[n]]
        if not bad:
            return path, side
        _, n = min(bad)
        a, b = runs[n]
        around = [path[runs[m][0]] for m in (n - 1, n + 1) if 0 <= m < len(runs)]
        winner = max(around, key=lambda key: scores[a:b, key].sum())
        if winner != path[a]:
            side.append((a, b, path[a]))
        path[a:b] = [winner] * (b - a)


def tonics(path, side, ways, scores, firm=.34, long=16):
    """Минор или его параллельный мажор — по местам аккордов (harmony.tonic_lean).

    path — тональности по тактам, ways — аккорды тактов, scores правится на месте, чтобы
    уверенность пометки шла за решением. Соседние параллельные участки сперва сливаются:
    граница между ними по нотам случайна. Остаются двумя, только если оба длинные и каждый
    уверенно тянет в свою сторону."""
    path = list(path)

    def home(key):       # тоника минора, общая для пары
        tonic, minor = harmony.KEYS[key]
        return tonic if minor else (tonic + 9) % 12

    def lean(a, b):
        return harmony.tonic_lean(ways[a:b]).get(home(path[a]), 0.0)
    runs, i = [], 0
    while i < len(path):
        j = i + 1
        while j < len(path) and path[j] == path[i]:
            j += 1
        if runs and home(path[runs[-1][0]]) == home(path[i]):
            a = runs[-1][0]
            one, two = lean(a, i), lean(i, j)
            if min(i - a, j - i) >= long and one * two < 0 and min(abs(one), abs(two)) >= .6:
                runs.append((i, j))
            else:
                runs[-1] = (a, j)
        else:
            runs.append((i, j))
        i = j
    for a, b in runs:
        value, tonic = lean(a, b), home(path[a])
        minor, major = harmony.KEYS.index((tonic, True)), harmony.KEYS.index(((tonic + 3) % 12, False))
        if abs(value) < firm:            # не слышно: решает набор нот, как раньше
            key = minor if scores[a:b, minor].sum() > scores[a:b, major].sum() else major
        else:
            key, other = (minor, major) if value > 0 else (major, minor)
            scores[a:b, key] = np.maximum(scores[a:b, key], scores[a:b, other] + .32 * abs(value))
        path[a:b] = [key] * (b - a)
    # «отклонение» в параллельную той же пары — не событие
    return path, [(a, b, k) for a, b, k in side if home(k) != home(path[a])]


def applied(chords, key_of):
    """Побочные доминанты: чужой мажор разрешился квинтой вниз → отклонение.

    chords — [(начало, конец, номер аккорда или None)], key_of(t) — номер тональности."""
    out = []
    for (a, _, first), (_, end, second) in zip(chords, chords[1:]):
        key = key_of(a)
        if first is None or second is None or key is None:
            continue
        root, kind, tones = harmony.CHORDS[first]
        target, quality, _ = harmony.CHORDS[second]
        tonic, minor = harmony.KEYS[key]
        scale = {0, 2, 3, 5, 7, 8, 10, 11} if minor else {0, 2, 4, 5, 7, 9, 11}
        if kind not in ("", "7") or (root - target) % 12 != 7 or target == tonic:
            continue
        if all((root + t - tonic) % 12 in scale for t in tones) or (target - tonic) % 12 not in scale:
            continue
        name = harmony.NAMES[target] + ("m" if quality.startswith("m") and quality != "maj7" else "")
        out.append({"start": round(float(a), 3), "end": round(float(end), 3), "val": name,
                    "via": f"{harmony.chord_name(first)} → {harmony.chord_name(second)}"})
    return out


def describe(before, after, chord_before, parse, degree_in):
    """Как из одной тональности попали в другую: интервал, знаки, общий аккорд."""
    a, b = parse(before), parse(after)
    if not a or not b:
        return {"step": "", "how": ""}
    low_a, low_b = a[1].startswith("m"), b[1].startswith("m")
    gap = (b[0] - a[0]) % 12
    if gap == 0 and low_a != low_b:
        step = "одноимённая: " + ("в минор" if low_b else "в мажор")
    elif low_a != low_b and gap == (3 if low_a else 9):
        step = "параллельная тональность"
    else:
        step = INTERVALS[gap]
    sa = SIGNS[(a[0] + 3) % 12 if low_a else a[0]]
    sb = SIGNS[(b[0] + 3) % 12 if low_b else b[0]]
    if sa != sb:
        step += f" · знаки: {_signs(sa)} → {_signs(sb)}"
    how = "прямая, без общего аккорда"
    if chord_before:
        one, two = degree_in(chord_before, before), degree_in(chord_before, after)
        if one and two:
            how = f"через общий аккорд {chord_before} ({one} → {two})"
    return {"step": step, "how": how}


def _signs(n):
    return "без знаков" if not n else f"{abs(n)}{'♯' if n > 0 else '♭'}"


def pair_bars(bars, path):
    """Такты на две четверти — попарно в такты на четыре. bars — [(доля, доля)], path — аккорд каждой доли.

    Пары начинаются там, где чаще меняется гармония; лишний такт (затакт, вставка) остаётся один.
    Возвращает [(номер прежнего такта, (доля, доля))] или None, если почти все такты другие."""
    if sum(b - a == 2 for a, b in bars) < .8 * len(bars) or len(bars) < 8:
        return None
    fresh = [a == 0 or path[a] != path[a - 1] for a, _ in bars]
    best, back = [0.0], [0]
    for i in range(1, len(bars) + 1):
        ways = [(best[i - 1] - 3, 1)]
        if i > 1 and bars[i - 1][1] - bars[i - 2][0] == 4:
            ways.append((best[i - 2] + fresh[i - 2] - .5 * fresh[i - 1], 2))
        value, step = max(ways)
        best.append(value)
        back.append(step)
    out, i = [], len(bars)
    while i > 0:
        out.append((i - back[i], (bars[i - back[i]][0], bars[i - 1][1])))
        i -= back[i]
    return out[::-1]


def sections(bars, features, loud, tonics=None):
    """Разделы по повторам. bars — начала тактов (с концом трека последним),
    features — (такты, 12) ноты по тактам, loud — громкость тактов.

    Возвращает [(начало, конец, имя, буква)]."""
    n = len(features)
    if n < 8:
        return [(bars[0], bars[-1], "Весь трек", "A")]
    if tonics is not None:  # припев тоном выше — тот же припев
        features = np.array([np.roll(row, -t) for row, t in zip(features, tonics)])
    unit = features / (np.linalg.norm(features, axis=1, keepdims=True) + 1e-9)
    loud = np.asarray(loud, float)
    level = loud / (loud.max() + 1e-9)
    # блоки по 4 такта; сдвиг сетки выбираем там, где на швах всё меняется заметнее
    change = np.concatenate([[0], 1 - (unit[1:] * unit[:-1]).sum(axis=1)
                             + 2 * np.abs(np.diff(level))])
    def split(shift):
        cuts = sorted({0, *range(shift or 4, n, 4), n})
        return [(a, b) for a, b in zip(cuts, cuts[1:])]

    def close(one, two):
        (a, b), (c, d) = one, two
        size = min(b - a, d - c)
        pair = (unit[a:a + size] * unit[c:c + size]).sum(axis=1)
        # повтор совпадает во всех тактах, а не только в среднем
        return float(pair.mean() * .6 + np.sort(pair)[:2].mean() * .4) - .5 * abs(
            float(level[a:b].mean() - level[c:d].mean()))

    def echo(shift):
        """Сколько блоков повторяется при таком сдвиге, и насколько заметны швы."""
        parts = [p for p in split(shift) if p[1] - p[0] == 4 and level[p[0]:p[1]].mean() > .15]
        twins = sum(any(i != j and close(p, q) > .84 for j, q in enumerate(parts)) for i, p in enumerate(parts))
        seams = change[shift::4].mean() if len(change[shift::4]) else 0
        return twins / max(1, len(parts)) + 1.5 * seams

    blocks = split(max(range(4), key=echo))

    def alike(i, j):
        return close(blocks[i], blocks[j])

    ids, heads = [], []
    for i in range(len(blocks)):
        best = max(range(len(heads)), key=lambda k: alike(i, heads[k]), default=None)
        if best is not None and alike(i, heads[best]) > .84:
            ids.append(best)
        else:
            heads.append(i)
            ids.append(len(heads) - 1)
    # что всегда идёт друг за другом — один раздел (куплет из двух половин)
    seq = [[(k,), a, b] for k, (a, b) in zip(ids, blocks)]
    while True:
        pairs = {}
        for i in range(len(seq) - 1):
            key = (seq[i][0], seq[i + 1][0])
            jump = abs(float(level[seq[i][1]:seq[i][2]].mean() - level[seq[i + 1][1]:seq[i + 1][2]].mean()))
            # через перепад громкости не склеиваем: это граница куплета и припева
            if seq[i][0] != seq[i + 1][0] and jump < .12 and seq[i + 1][2] - seq[i][1] <= 16:
                pairs.setdefault(key, []).append(i)
        best = max(pairs, key=lambda k: len(pairs[k]), default=None)
        if best is None or len(pairs[best]) < 2:
            break
        for i in reversed(pairs[best]):
            if i + 1 < len(seq) and (seq[i][0], seq[i + 1][0]) == best:
                seq[i:i + 2] = [[best[0] + best[1], seq[i][1], seq[i + 1][2]]]
    total = {}
    for key, _, _ in seq:
        total[key] = total.get(key, 0) + 1
    runs = []  # [от, до, буква]
    for key, a, b in seq:
        lone = total[key] == 1
        if runs and (runs[-1][2] == key or lone and runs[-1][3] and b - runs[-1][0] <= 16
                     and runs[-1][0] > 0):
            runs[-1][1] = b
        else:
            runs.append([a, b, key, lone])
    runs = [r[:3] for r in runs]
    count, energy = {}, {}
    for a, b, letter in runs:
        count[letter] = count.get(letter, 0) + 1
        energy.setdefault(letter, []).append(float(level[a:b].mean()))
    repeated = [k for k in count if count[k] > 1]
    chorus = max(repeated, key=lambda k: np.mean(energy[k]), default=None)
    # длинная часть, за которой всякий раз идёт короткая громкая, — это сам припев, а не подводка
    total = {k: max(b - a for a, b, x in runs if x == k) for k in count}
    before = next((k for k in repeated if k != chorus and total[k] >= 12 and total[k] > total[chorus]
                   and all(i + 1 < len(runs) and runs[i + 1][2] == chorus
                           for i, run in enumerate(runs) if run[2] == k)), None) if chorus is not None else None
    chorus = chorus if before is None else before
    verse = next((k for a, b, k in runs if k in repeated and k != chorus), None)
    # что стоит между припевами и не повторяется: до последнего припева — куплет, а бридж один,
    # и он после второго припева
    spots = [i for i, run in enumerate(runs) if run[2] == chorus] if chorus is not None else []
    bridge = next((i for i, run in enumerate(runs) if len(spots) > 1 and i > spots[1] and count[run[2]] == 1
                   and i < len(runs) - 1), None)
    names, used, order = [], {}, {}
    for pos, (a, b, letter) in enumerate(runs):
        order.setdefault(letter, "ABCDEFGHIJKL"[min(len(order), 11)])
        if letter == chorus:
            name = "Припев"
        elif letter == verse:
            name = "Куплет"
        elif pos == 0 and count[letter] == 1 and (level[a:b].mean() < .75 or b - a <= 10 and len(runs) > 3):
            name = "Вступление"
        elif pos == len(runs) - 1 and count[letter] == 1:
            name = "Финал"
        elif pos == bridge:
            name = "Бридж"
        elif spots and count[letter] == 1:
            name = "Куплет" if pos < spots[-1] else "Проигрыш"
        elif chorus is not None and letter != verse and count[letter] > 1 and all(
                i + 1 < len(runs) and runs[i + 1][2] == chorus
                for i, run in enumerate(runs) if run[2] == letter):
            name = "Предприпев"
        else:
            name = "Часть " + order[letter]
        names.append((name, order[letter]))
    # куплет из разных половин — один раздел; своя буква, чтобы не равнять его с коротким
    whole = []
    for (a, b, _), (name, letter) in zip(runs, names):
        if whole and name == "Куплет" == whole[-1][2] and b - whole[-1][0] <= 24:
            whole[-1][1], whole[-1][3] = b, f"K{len(whole)}"
        else:
            whole.append([a, b, name, letter])
    out = []
    for a, b, name, letter in whole:
        used[name] = used.get(name, 0) + 1
        number = used[name]
        full = f"{name} {number}" if sum(w[2] == name for w in whole) > 1 else name
        out.append((round(float(bars[a]), 3), round(float(bars[b]), 3), full, letter))
    return out
