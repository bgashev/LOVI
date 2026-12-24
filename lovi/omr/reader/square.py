"""Ложные триоли: цифру аппликатуры сеть принимает за триоль, и такт рвётся на осколки.

Проверка простая, арифметикой. Если с триолями голос не ложится в такт, а с обычными длительностями
заполняет его точь-в-точь, значит, лишние триоли убираем. Уверенные триоли не трогаем."""
from fractions import Fraction
from itertools import product

SURE = .97                  # среднее по группе: выше этого верим сети, а не арифметике
MOST = 8                    # групп в такте, больше не перебираем


def runs(events):
    """Соседние ноты с одной и той же дробью — одна группа."""
    out, last = [], "none"
    for i, e in enumerate(events):
        if e.tup in ("none", "other"):
            last = "none"
            continue
        if e.tup == last:
            out[-1].append(i)
        else:
            out.append([i])
        last = e.tup
    return out


def chance(e, tup):
    """Насколько сеть верит в эту дробь у ноты; None — распределения нет."""
    from .vocab import TUPLETS
    odds = (e.dist or {}).get("tup")
    return None if odds is None or tup not in TUPLETS else float(odds[TUPLETS.index(tup)])


def fits(events, lengths, bar):
    """Голос идёт встык с начала такта и кончается ровно на тактовой черте."""
    at = Fraction(0)
    for e, d in zip(events, lengths):
        if e.onset is None or Fraction(round(e.onset * 48), 48) != at:
            return False
        at += d
    return at == bar


def straighten(order, bar, duration):
    """order — голос такта после разбора ритма. Правит дроби и места нот; True, если что-то поменял."""
    events = [e for e in order if e.grace == "none"]
    if not bar or not events or any(e.kind not in ("note", "rest") or e.tup == "other" for e in events):
        return False
    groups = runs(events)
    if not groups or len(groups) > MOST:
        return False
    now = [duration(e.typ, e.dots, e.tup) for e in events]
    if fits(events, now, bar):
        return False
    plain = [duration(e.typ, e.dots, "none") for e in events]
    belief = []
    for group in groups:
        odds = [p for p in (chance(events[i], events[i].tup) for i in group) if p is not None]
        belief.append(sum(odds) / len(odds) if odds else 0.0)
    best = None
    for drop in product((False, True), repeat=len(groups)):
        if not any(drop) or any(d and b >= SURE for d, b in zip(drop, belief)):
            continue
        lengths = list(now)
        for group, gone in zip(groups, drop):
            if gone:
                for i in group:
                    lengths[i] = plain[i]
        if sum(lengths) != bar:
            continue
        # остаться должны целые триоли, а выбросить лучше те, в которые сеть верит меньше
        if any(not gone and sum(now[i] for i in group).denominator % 3 == 0 for group, gone in zip(groups, drop)):
            continue
        cost = sum(b for d, b in zip(drop, belief) if d)
        if best is None or cost < best[0]:
            best = cost, drop, lengths
    if best is None:
        return False
    _, drop, lengths = best
    for group, gone in zip(groups, drop):
        if gone:
            for i in group:
                events[i].tup = "none"
    at = Fraction(0)
    for e, d in zip(events, lengths):
        e.onset, e.onset_p = float(at), 1.0
        at += d
    return True
