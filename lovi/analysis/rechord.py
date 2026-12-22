"""Аккорды и ноты решаются вместе: услышанные ноты поправляют аккорды. Без Qt.

Раньше аккорды искала одна нейросеть, ноты другая, и при споре побеждал аккорд. Здесь для каждой
доли взвешиваются обе: какие ноты звучат, что в басу, что говорила нейросеть аккордов и какие
аккорды свои в этой тональности. Проверенное человеком (st == "ok") не меняется."""
import numpy as np

from . import harmony, model

QUIET = .12          # меньше этой доли звучания ноты не судьи: остаётся прежний аккорд
SURE = .10           # отрыв от второго кандидата, с которого аккорд считается уверенным


def _index(value):
    """Номер аккорда в списке harmony.CHORDS; сложное сводится к ближайшему простому."""
    found = model.parse(str(value or "").partition("/")[0])
    if not found:
        return None
    root, quality = found
    kinds = [kind for kind, _ in harmony.KINDS]
    if quality not in kinds:
        quality = "dim" if quality.startswith(("dim", "m7b5")) else \
            "m" if quality.startswith("m") and not quality.startswith("maj") else ""
    return next(i for i, (r, kind, _) in enumerate(harmony.CHORDS) if r == root % 12 and kind == quality)


def weights(edges, heard):
    """(доли × 12 звучание, доли × 12 бас, доли — сколько всего звучит)."""
    count = len(edges) - 1
    full, low = np.zeros((count, 12)), np.zeros((count, 12))
    deep = [[] for _ in range(count)]
    for part, share in (("back", 1.0), ("voice", .45)):       # в мелодии много проходящих нот
        for start, end, midi, power in heard.get(part, []):
            first = max(0, int(np.searchsorted(edges, start, "right")) - 1)
            for i in range(first, count):
                overlap = min(end, edges[i + 1]) - max(start, edges[i])
                if edges[i] >= end:
                    break
                if overlap <= 0:
                    continue
                part_of = overlap / (edges[i + 1] - edges[i])
                # нота, взятая на саму долю, важнее той, что проскочила между
                on_beat = 1.25 if start - edges[i] < .3 * (edges[i + 1] - edges[i]) else .8
                full[i, midi % 12] += part_of * share * on_beat * (.4 + .6 * power)
                if share == 1.0:
                    deep[i].append((midi, part_of))
    for i, notes in enumerate(deep):
        notes = [n for n in notes if n[1] > .15]
        if notes:
            bottom = min(n[0] for n in notes)
            if bottom < 60:
                for midi, part_of in notes:
                    if midi <= bottom + 2:
                        low[i, midi % 12] += part_of
    total = full.sum(axis=1)
    return full, low / (low.sum(axis=1, keepdims=True) + 1e-9), total


def emission(full, low, total, labels, keys, trust=1.0):
    """Оценка каждого аккорда на каждой доле."""
    count, kinds = len(full), len(harmony.CHORDS)
    share = full / (total[:, None] + 1e-9)
    out = np.zeros((count, kinds + 1))
    for c, (root, kind, tones) in enumerate(harmony.CHORDS):
        inside = [(root + t) % 12 for t in tones]
        have = share[:, inside]
        good = have.sum(axis=1)
        missing = (have < .05).sum(axis=1)
        out[:, c] = (good - .9 * (1 - good) - .17 * missing + .3 * low[:, root]
                     + .08 * low[:, inside].sum(axis=1) - harmony.EXTRA[kind])
    loud = np.clip(total / QUIET, 0, 1)[:, None] * trust
    out[:, :kinds] *= loud
    out[:, kinds] = -.2
    for i, (value, st, alt) in enumerate(labels):
        if value is not None:
            out[i, value] += .42 if st == "sure" else .22
            same = harmony.CHORDS[value][0]
            for c, (root, *_rest) in enumerate(harmony.CHORDS):
                if root == same and c != value:
                    out[i, c] += .12
        elif st == "none":
            out[i, kinds] += .35
        for other in alt:
            out[i, other] += .1
        if keys[i] is not None:
            out[i, :kinds] += .14 * KEY_FIT[keys[i]]
    return out


KEY_FIT = np.array([[harmony.fits(key, c) for c in range(len(harmony.CHORDS))] for key in range(24)])


def _key(value):
    found = model.parse(value)
    return None if not found else (found[0] % 12) + (12 if found[1].startswith("m") else 0)


def rebuild(result, heard, trust=1.0):
    """Новый список аккордов по разбору и нотам. Сам разбор не меняется.
    trust — насколько верить нотам: быстрая сеть на плотном миксе часто ошибается."""
    before = result.get("chords_ear") or result["chords"]
    now = {id(c): c for c in result["chords"]}
    edges = np.array([*result["beats"], result["duration"]], float)
    count = len(edges) - 1
    if count < 4 or not (heard.get("back") or heard.get("voice")):
        return result["chords"]
    bars = [float(b) for b in result["bars"]]
    middle = (edges[:-1] + edges[1:]) / 2

    def cover(items, t):
        return next((x for x in items if x["start"] <= t < x["end"]), None)
    labels, keys = [], []
    for t in middle:
        item, part = cover(before, t), cover(result["parts"], t)
        labels.append((_index(item["val"]) if item else None, item["st"] if item else "none",
                       [x for x in map(_index, (item or {}).get("alt", [])) if x is not None]))
        keys.append(_key(part["val"]) if part else None)
    full, low, total = weights(edges, heard)
    emit = emission(full, low, total, labels, keys, trust)
    kinds = len(harmony.CHORDS)
    checked = [c for c in now.values() if c["st"] == "ok"]
    starts = {int(np.argmin(np.abs(edges[:-1] - b))) for b in bars}
    place, at, cost = [], 0, []
    for i in range(count):
        at = 0 if i in starts else at + 1
        place.append(at)
    size = int(result.get("size") or 4)
    for p in place:
        cost.append(.3 if p == 0 else .55 if p * 2 == size else .95)
    path = harmony.viterbi(emit, cost)
    out, i = [], 0
    while i < count:
        done = cover(checked, middle[i])
        if done:
            if not out or out[-1] is not done:
                out.append(done)
            i += 1
            continue
        j = i + 1
        while j < count and path[j] == path[i] and not cover(checked, middle[j]):
            j += 1
        out.append(_item(path[i], emit[i:j], low[i:j], edges[i], edges[j], kinds, cover(before, middle[i])))
        i = j
    return out


def _item(state, emit, low, start, end, kinds, old):
    start, end = round(float(start), 3), round(float(end), 3)
    if state == kinds:
        return {"kind": "chord", "start": start, "end": end, "val": (old or {}).get("val", "?")
                if (old or {}).get("st") == "none" else "?", "st": "none", "alt": [],
                "why": "Здесь нет внятного созвучия."}
    name, root = harmony.chord_name(state), harmony.CHORDS[state][0]
    mean = emit.mean(axis=0)[:kinds]
    order = np.argsort(-mean)
    # соседи с тем же корнем (C и C7) — это не сомнение, а подробность
    rival = next((int(c) for c in order if harmony.CHORDS[c][0] != root), int(order[-1]))
    bottom = low.mean(axis=0)
    deep = int(bottom.argmax())
    inside = {(root + t) % 12 for t in harmony.CHORDS[state][2]}
    slash = f"/{harmony.NAMES[deep]}" if deep != root and deep in inside and bottom[deep] > .6 else ""
    clear = float(mean[state] - mean[rival]) >= SURE
    return {"kind": "chord", "start": start, "end": end, "val": name + slash, "st": "sure" if clear else "doubt",
            "alt": [] if clear else [name + slash, harmony.chord_name(rival)],
            "why": "" if clear else "Ноты подходят к обоим этим аккордам."}


def apply(result, heard, trust=1.0):
    """Поправить аккорды в разборе. Исходные остаются в chords_ear: второй заход с другими
    нотами начинает с них, а не с уже поправленных. Возвращает, сколько долей изменилось."""
    fresh = rebuild(result, heard, trust)
    if fresh is result["chords"]:
        return 0

    def at(items, t):
        return next((_index(c["val"]) for c in items if c["start"] <= t < c["end"]), None)
    beats = result["beats"]
    changed = sum(at(result["chords"], t + .02) != at(fresh, t + .02) for t in beats)
    result.setdefault("chords_ear", [dict(c) for c in result["chords"]])
    result["chords"] = fresh
    model.prepare(result)
    return changed
