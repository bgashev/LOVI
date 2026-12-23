"""Аппликатура: подбор пальцев для одной руки.

Считается вся линия сразу: дешевле всего те пальцы, при которых рука меньше тянется и реже
перекладывается. Большой палец на чёрной клавише, скачок одним пальцем и подкладывание стоят дороже."""
from itertools import combinations

BLACK = {1, 3, 6, 8, 10}
# удобное расстояние (полутоны) между пальцами: (наименьшее, наибольшее) без напряжения и крайнее
REST = {(1, 2): (1, 5, 9), (1, 3): (3, 7, 11), (1, 4): (5, 9, 13), (1, 5): (7, 11, 15), (2, 3): (1, 3, 5),
        (2, 4): (3, 5, 7), (2, 5): (5, 7, 10), (3, 4): (1, 2, 4), (3, 5): (3, 4, 7), (4, 5): (1, 2, 5)}


def _stretch(low, high, a, b):
    """Цена взять low пальцем a и high пальцем b (a < b) в одном положении руки."""
    least, most, limit = REST[a, b]
    gap = high - low
    if gap > limit:
        return 12 + (gap - limit) * 3
    if gap > most:
        return (gap - most) * 1.3
    if gap < least:
        return (least - gap) * .9
    return 0


def _shape(notes, own):
    """Цена аккорда: растяжка между соседними пальцами и большой палец на чёрной."""
    cost = sum(_stretch(notes[i], notes[i + 1], own[i], own[i + 1]) for i in range(len(notes) - 1))
    if len(notes) > 1:
        cost += .5 * _stretch(notes[0], notes[-1], own[0], own[-1])
        if notes[-1] - notes[0] >= 11 and own[0] == 1 and own[-1] == 5:
            cost -= 2
    for note, finger in zip(notes, own):
        if note % 12 in BLACK:
            cost += 2.2 if finger == 1 else .6 if finger == 5 else 0
        if finger == 4:
            cost += .6 if len(notes) > 2 and finger == own[-1] else .25
        if finger == 5 and len(notes) == 1:
            cost += .2
    return cost


def _move(a, f, b, g):
    """Цена перехода одной ноты a пальцем f в ноту b пальцем g."""
    gap = b - a
    if gap == 0:
        return 0 if f == g else 1.2
    if f == g:
        return 3.4 + abs(gap) * .35
    if (gap > 0) == (g > f):
        lo, hi = (a, b) if gap > 0 else (b, a)
        return _stretch(lo, hi, min(f, g), max(f, g))
    # навстречу: подкладывание большого пальца или перенос через него
    if 1 in (f, g):
        other = g if f == 1 else f
        if other == 5 or abs(gap) > 5:
            return 6 + abs(gap) * .5
        thumb = a if f == 1 else b
        return 1.9 + max(0, abs(gap) - 2) * 1.0 + (.8 if other == 2 else 0) + (1.5 if thumb % 12 in BLACK else 0) + (.4 if other == 4 else 0)
    return 5 + abs(gap) * .6


def _step(one, own, two, new):
    """Переход между группами: по крайним звукам, как рука и движется."""
    if len(one) == 1 and len(two) == 1:
        return _move(one[0], own[0], two[0], new[0])
    edge = lambda a, f, b, g: .5 + abs(b - a) * .12 if f == g and a != b and len(one) > 1 and len(two) > 1 \
        else _move(a, f, b, g)                                # аккорды ведут целой рукой, тем же положением
    cost = .5 * (edge(one[0], own[0], two[0], new[0]) + edge(one[-1], own[-1], two[-1], new[-1]))
    for note, finger in zip(one, own):                        # общий звук лучше оставить тем же пальцем
        if note in two and new[two.index(note)] != finger:
            cost += .8
    return cost


def fingering(line, left=False):
    """line — [[midi…] по возрастанию]. Возвращает [[палец…]] в том же порядке звуков."""
    # левая — зеркало правой: считаем её на перевёрнутой клавиатуре
    flip = lambda notes: [124 - n for n in reversed(notes)] if left else list(notes)
    work = [flip(notes[-5:] if not left else notes[:5]) for notes in line]
    layers = [[(own, _shape(notes, own)) for own in combinations(range(1, 6), len(notes))] if notes else [((), 0.0)]
              for notes in work]
    if not layers:
        return []
    price, back = [[c for _, c in layers[0]]], [[0] * len(layers[0])]
    for n in range(1, len(layers)):
        row, came = [], []
        for own, cost in layers[n]:
            options = [price[-1][k] + (_step(work[n - 1], was, work[n], own) if was and own else 0)
                       for k, (was, _) in enumerate(layers[n - 1])]
            best = min(range(len(options)), key=options.__getitem__)
            row.append(options[best] + cost)
            came.append(best)
        price.append(row)
        back.append(came)
    at, out = min(range(len(price[-1])), key=price[-1].__getitem__), []
    for n in range(len(layers) - 1, -1, -1):
        own = list(layers[n][at][0])
        own = own[::-1] if left else own
        extra = len(line[n]) - len(own)                       # больше пяти звуков: лишние без пальца
        out.append((own + [0] * extra) if left else ([0] * extra + own))
        at = back[n][at]
    return out[::-1]
