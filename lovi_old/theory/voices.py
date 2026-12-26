"""Голосоведение. plan() подбирает обращения сразу на всю песню, check() проверяет написанное.

Правила обычной школьной гармонии, но с весами: в песенном аккомпанементе параллели внутри
фактуры терпимы, а между мелодией и басом слышны сразу."""
from dataclasses import dataclass

RIGHT, LEFT = 12, 16         # дальше этого рука не берёт без перекладывания


def perfect(a, b):
    """Квинта или октава (унисон) между голосами: 7, 0; иначе None."""
    gap = abs(a - b) % 12
    return gap if gap in (0, 7) else None


def parallel(top, bottom, new_top, new_bottom):
    """Параллельные квинты (7) или октавы (0) при переходе двух голосов; иначе None."""
    one, two = perfect(top, bottom), perfect(new_top, new_bottom)
    if one is None or one != two or top == new_top or bottom == new_bottom:
        return None
    return one if (new_top - top) * (new_bottom - bottom) > 0 else None


def hidden(top, bottom, new_top, new_bottom):
    """Скрытые: оба голоса прыгнули в одну сторону и пришли в квинту или октаву."""
    return perfect(new_top, new_bottom) is not None and parallel(top, bottom, new_top, new_bottom) is None \
        and (new_top - top) * (new_bottom - bottom) > 0 and abs(new_top - top) > 2


def _shapes(classes, low, high):
    """Все тесные расположения аккорда в пределах октавы."""
    out = []
    for turn in range(len(classes)):
        order = sorted(classes, key=lambda c: (c - classes[turn]) % 12)
        for base in range(low, high + 1):
            if base % 12 != order[0]:
                continue
            notes = [base]
            for c in order[1:]:
                notes.append(notes[-1] + ((c - notes[-1]) % 12 or 12))
            if notes[-1] <= high and notes[-1] - notes[0] <= RIGHT:
                out.append(tuple(notes))
    return out


def _alone(notes, bass, item, centre):
    """Цена самого расположения: где лежит и что удвоено."""
    cost = abs(sum(notes) / len(notes) - centre) * .5
    lead = item.get("lead")
    if lead is not None:
        cost += 7 * (sum(n % 12 == lead for n in notes) + (bass % 12 == lead) > 1)
    if notes[-1] % 12 == (item["root"] + item["tones"][1]) % 12:
        cost -= .6               # терция сверху поёт лучше всего
    return cost


def _step(one, bass, two, new_bass, item):
    """Цена перехода между расположениями."""
    size = min(len(one), len(two))
    a, b = one[-size:], two[-size:]
    cost = sum(abs(x - y) for x, y in zip(a, b)) * .8 + abs(one[-1] - two[-1]) * .9
    if parallel(one[-1], bass, two[-1], new_bass) is not None:
        cost += 14               # мелодия и бас: слышно всем
    elif hidden(one[-1], bass, two[-1], new_bass):
        cost += 2
    for x, y in zip(a[:-1], b[:-1]):
        cost += 2.5 * (parallel(x, bass, y, new_bass) is not None)
    for i in range(size):
        for j in range(i):
            cost += 1.5 * (parallel(a[i], a[j], b[i], b[j]) is not None)
    lead, seventh = item.get("lead"), item.get("seventh")
    for x, y in zip(a, b):
        if lead is not None and item.get("resolves") and x % 12 == lead and y - x != 1:
            cost += 6 if x == a[-1] else 2.5
        if seventh is not None and x % 12 == seventh and y - x not in (0, -1, -2):
            cost += 5 if x == a[-1] else 2
    return cost


def plan(items, low=58, high=79, centre=66):
    """items — [{"root", "tones", "bass" (midi), "lead", "seventh", "resolves", "floor"}] по порядку.

    lead — класс вводного тона, если он в аккорде; resolves — дальше тоника; floor — ниже нельзя.
    Возвращает [ноты правой руки]: дешевле всего для всей последовательности, а не для одного шага."""
    layers = []
    for item in items:
        tones = item["tones"][:4]
        if len(item["tones"]) > 4:
            tones = [t for t in item["tones"] if t != 7][:4]     # квинта самая лишняя
        classes = [(item["root"] + t) % 12 for t in dict.fromkeys(t % 12 for t in tones)]
        floor = max(low, item.get("floor", low))
        shapes = _shapes(classes, floor, max(high, floor + 19)) or _shapes(classes, floor, floor + 26)
        middle = max(centre, floor + 6)
        layers.append([(s, _alone(s, item["bass"], item, middle)) for s in shapes])
    if not layers:
        return []
    price = [[cost for _, cost in layers[0]]]
    back = [[0] * len(layers[0])]
    for n in range(1, len(layers)):
        row, came = [], []
        for shape, own in layers[n]:
            best = min(range(len(layers[n - 1])), key=lambda k: price[-1][k] + _step(
                layers[n - 1][k][0], items[n - 1]["bass"], shape, items[n]["bass"], items[n - 1]))
            row.append(own + price[-1][best] + _step(
                layers[n - 1][best][0], items[n - 1]["bass"], shape, items[n]["bass"], items[n - 1]))
            came.append(best)
        price.append(row)
        back.append(came)
    at = min(range(len(price[-1])), key=price[-1].__getitem__)
    out = []
    for n in range(len(layers) - 1, -1, -1):
        out.append(list(layers[n][at][0]))
        at = back[n][at]
    return out[::-1]


# --- проверка написанного -----------------------------------------------------------------
@dataclass(frozen=True)
class Issue:
    bar: int                 # номер такта с нуля
    at: float                # место в такте, доли
    kind: str                # parallel, leading, seventh, span, clash, mud
    text: str
    hard: bool = True        # ошибка; иначе совет


def check(events, changes, bar_of, beat_of):
    """Проверить фортепианную фактуру.

    events  — [(начало, конец, рука 0 правая / 1 левая, [midi], арпеджиато)] по времени;
    changes — [(начало, {"lead", "seventh", "resolves"})] смены гармонии;
    bar_of, beat_of — перевод времени в номер такта и долю."""
    found = []
    hands = [[e for e in events if e[2] == h and e[3]] for h in (0, 1)]

    def note(t, kind, text, hard=True):
        found.append(Issue(bar_of(t), beat_of(t), kind, text, hard))

    def at(hand, t):
        return next((e for e in hands[hand] if e[0] <= t < e[1]), None)

    def before(hand, t):
        return next((e for e in reversed(hands[hand]) if e[0] < t), None)

    for n in range(1, len(changes)):
        t, was = changes[n][0], changes[n - 1]
        top, low = at(0, t), at(1, t)
        old, old_low = before(0, t), at(1, was[0])
        if not (top and low and old and old_low) or old[0] < was[0] and old[1] < was[0]:
            continue
        a, b, c, d = max(old[3]), min(old_low[3]), max(top[3]), min(low[3])
        if top[0] == t:
            kind = parallel(a, b, c, d)
            if kind is not None:
                note(t, "parallel", "Параллельные квинты между мелодией и басом" if kind else
                     "Параллельные октавы между мелодией и басом")
            facts = was[1]
            if facts.get("lead") is not None and facts.get("resolves") and a % 12 == facts["lead"] and c - a != 1:
                note(t, "leading", "Вводный тон наверху должен уйти на полтона вверх, в тонику", False)
            if facts.get("seventh") is not None and a % 12 == facts["seventh"] and c - a not in (0, -1, -2):
                note(t, "seventh", "Септима наверху должна опуститься на ступень", False)
    for start, end, hand, pitches, rolled in events:
        if not pitches:
            continue
        wide = max(pitches) - min(pitches)
        if wide > (LEFT if hand else 14) and not rolled:
            note(start, "span", f"Широко для одной руки: {wide} полутонов")
        low = sorted(pitches)
        if any(x < 41 and y - x < 7 for x, y in zip(low, low[1:])):
            note(start, "mud", "Тесно внизу: в большой октаве так гудит", False)
    right = 0
    for start, end, _, pitches, _ in hands[1]:
        while right < len(hands[0]) and hands[0][right][1] <= start:
            right += 1
        k = right
        while k < len(hands[0]) and hands[0][k][0] < end:
            if min(hands[0][k][3]) <= max(pitches):
                note(max(start, hands[0][k][0]), "clash", "Руки сталкиваются")
                break
            k += 1
    return sorted(found, key=lambda i: (i.bar, i.at))
