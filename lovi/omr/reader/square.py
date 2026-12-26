"""Ложные триоли: цифру аппликатуры сеть принимает за триоль, и такт рвётся на осколки.

Проверка простая, арифметикой. Если с триолями голос не ложится в такт, а с обычными длительностями
заполняет его точь-в-точь, значит, лишние триоли убираем. Уверенные триоли не трогаем."""
import math
from fractions import Fraction
from itertools import combinations, product

SURE = .97                  # среднее по группе: выше этого верим сети, а не арифметике
HABIT = {}                  # {длительность: доля триолей} по всему листу: цифру «3» пишут в начале, дальше её подразумевают
FINAL = True                # размер такта уже выбран: можно переставлять ноты
MOST = 8                    # групп в такте, больше не перебираем
SMALL_TYPES = ("eighth", "16th")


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
    """Насколько сеть верит в эту дробь у ноты; None — распределения нет. Сеть видит две-три строки, а привычка листа
    (почти все восьмые здесь триоли) известна только нам."""
    from .vocab import TUPLETS
    odds = (e.dist or {}).get("tup")
    if odds is None or tup not in TUPLETS:
        return None
    own = float(odds[TUPLETS.index(tup)])
    return max(own, min(.45, HABIT.get(e.typ, 0))) if tup == "3/2" and HABIT.get(e.typ, 0) > .25 else own


def habit(rd):
    """Какая доля нот каждой длительности прочитана на листе триолями."""
    count = {}
    for r in rd.tok.values():
        name = r["cls"]["v"]
        if name.startswith("note_") and r["real"]["p"] >= .5 and "tup" in r and r.get("grace", {}).get("v", "none") == "none":
            kind = count.setdefault(name[5:], [0, 0])
            kind[0] += r["tup"]["v"] == "3/2"
            kind[1] += 1
    return {k: a / n for k, (a, n) in count.items() if n >= 20}


def flowing(order, bar, duration):
    """Ровный поток одинаковых нот, которых ровно в полтора раза больше, чем помещается в такт, — это триоли,
    что бы ни думала сеть: двенадцать восьмых на четыре четверти."""
    events = [e for e in order if e.grace == "none"]
    if not bar or len(events) < 6 or len(events) % 3 or any(e.kind != "note" or e.typ != events[0].typ or e.dots for e in events):
        return False
    size = duration(events[0].typ, 0, "none")
    if size > 1 or size * len(events) != bar * Fraction(3, 2):
        return False
    put(events, [("3/2", float(size * n * Fraction(2, 3))) for n in range(len(events))])
    return True


def stream(order, bar, duration):
    """В ровном потоке триолей у нескольких нот есть второй штиль: четверть или половинная верхнего голоса. Сеть отдаёт длинную
    длительность, и голос наезжает сам на себя. Если нот ровно столько, сколько триолей в такте, поток остаётся ровным."""
    events = [e for e in order if e.grace == "none"]
    if not bar or len(events) < 6 or any(e.kind != "note" for e in events) or fits(events, [duration(e.typ, e.dots, e.tup) for e in events], bar):
        return False
    usual = max(SMALL_TYPES, key=lambda t: sum(e.typ == t and not e.dots for e in events))
    alike = [e for e in events if e.typ == usual and not e.dots]
    if len(alike) < .75 * len(events) or len(events) % 3 or duration(usual, 0, "3/2") * len(events) != bar:
        return False
    if sum(e.tup in ("3/2", "6/4") for e in alike) < .6 * len(alike) or any(e.typ not in ("quarter", "half", usual) for e in events):
        return False
    for n, e in enumerate(events):
        e.typ, e.dots, e.tup = usual, 0, "3/2"
        e.onset, e.onset_p = float(n * duration(usual, 0, "3/2")), 1.0
    return True


def fits(events, lengths, bar):
    """Голос идёт встык с начала такта и кончается ровно на тактовой черте."""
    at = Fraction(0)
    for e, d in zip(events, lengths):
        if e.onset is None or abs(Fraction(round(e.onset * 48), 48) - at) > Fraction(1, 96):   # пятые доли в сетку 1/48 не ложатся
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


# --- такт заново: триоли без цифры ---------------------------------------------------------
USUAL = {"3/2", "2/3", "5/4", "6/4", "4/3", "7/4"}
RATIOS = (("3/2", 3, 2), ("6/4", 6, 4), ("5/4", 5, 4), ("7/4", 7, 4))
SMALL = [Fraction(1), Fraction(1, 2), Fraction(1, 4), Fraction(1, 8)]


FAST = {"16th": Fraction(1, 4), "32nd": Fraction(1, 8), "64th": Fraction(1, 16), "128th": Fraction(1, 32)}
CRAMMED = 25.0              # цена: берём, только когда иначе такт не складывается вовсе


def crammed(events, i, at, bar):
    """Пассаж: 10, 11, 13 мелких нот на долю, где по счёту помещается 8. Цифру над ним печатают не всегда. Подряд
    стоящие одинаковые мелкие ноты берём все разом: [(дробь, конец, длина)]."""
    e = events[i]
    alike = lambda o: o.kind == "note" and o.typ == e.typ and not o.dots
    if e.typ not in FAST or not alike(e) or i and alike(events[i - 1]) or at % Fraction(1, 2):
        return []
    j = i
    while j < len(events) and alike(events[j]):
        j += 1
    many, out = j - i, []
    for span in (Fraction(1, 2), Fraction(1), Fraction(3, 2), Fraction(2), Fraction(3), Fraction(4)):
        normal = span / FAST[e.typ]
        if many >= 5 and many & many - 1 and normal.denominator == 1 and normal < many < 2.2 * normal and at + span <= bar:
            out.append((f"{many}/{normal.numerator}", j, span))
    return out


def heard(e, at):
    """Насколько сеть верит, что нота стоит на этом месте такта (логарифм)."""
    dist = e.dist or {}
    if dist.get("beat") is None or dist.get("frac") is None:
        return 0.0
    beat, frac = int(at), round(float(at - int(at)) * 48)
    if beat >= len(dist["beat"]) or frac >= len(dist["frac"]):
        return -9.0
    return math.log(max(1e-4, float(dist["beat"][beat]))) + math.log(max(1e-4, float(dist["frac"][frac])))


def solve(events, bar, duration):
    """[(дробь, место, …)] для каждой ноты и очки — лучшее разбиение, заполняющее такт; None — его нет."""
    plain = [duration(e.typ, e.dots, "none") for e in events]
    best = {(0, Fraction(0)): (0.0, None)}      # (сколько нот, где мы) → (очки, откуда и как пришли)
    for i in range(len(events)):
        for (n, at), (score, _) in [item for item in best.items() if item[0][0] == i]:
            moves = [("none", i + 1, plain[i])]
            for tup, many, normal in RATIOS:
                for unit in SMALL:
                    whole, span = unit * many, unit * normal
                    if at % span or at + span > bar:
                        continue
                    total, j = Fraction(0), i
                    while j < len(events) and total < whole:
                        total += plain[j]
                        j += 1
                    if total == whole and j - i >= 2 and min(plain[i:j]) <= unit and max(plain[i:j]) <= 2 * min(plain[i:j]) \
                            and (many == 3 or len(set(plain[i:j])) == 1):
                        # триоль, в которую сеть совсем не верит, не выдумываем
                        faith = [max(chance(e, tup) or 0, chance(e, "3/2") or 0 if normal * 3 == many * 2 else 0) for e in events[i:j]]
                        if any(e.dist.get("tup") is None for e in events[i:j]) or sum(faith) / len(faith) > (.2 if many < 6 else .1):
                            moves.append((tup, j, span))
            tight = crammed(events, i, at, bar)
            for tup, j, span in moves + tight:
                if at + span > bar:
                    continue
                where, gain = at, score - (CRAMMED if (tup, j, span) in tight else 0) - (0 if tup == "none" or len(set(plain[i:j])) == 1 else 3)
                for e, d in zip(events[i:j], plain[i:j]):
                    sure = chance(e, tup)
                    gain += math.log(max(1e-3, sure if sure is not None else .1)) + max(-7.0, heard(e, where))
                    where += d if tup == "none" else d * span / sum(plain[i:j])
                key = j, at + span
                if key not in best or gain > best[key][0]:
                    best[key] = gain, (i, at, tup)
    if (len(events), bar) not in best:
        return None
    score, key, out = best[(len(events), bar)][0], (len(events), bar), [None] * len(events)
    while best[key][1] is not None:
        i, at, tup = best[key][1]
        whole, where = sum(plain[i:key[0]]), at
        for n in range(i, key[0]):
            out[n] = tup, float(where)
            where += plain[n] * (key[1] - at) / whole
        key = i, at
    return score, out


def usable(events):
    return 0 < len(events) <= 40 and all(e.kind in ("note", "rest") and e.dist is not None for e in events)


def put(events, answer):
    for e, (tup, onset) in zip(events, answer):
        e.tup, e.onset, e.onset_p = tup, onset, 1.0


def regroup(order, bar, duration):
    """Голос не складывается в такт — собираем его заново. В нотах цифру «3» пишут над первыми
    фигурами, а дальше подразумевают, и сеть на середине строки сбивается. Перебираем разбиения голоса на
    обычные ноты и целые группы (триоли, секстоли…), которые начинаются на своей доле, и берём самое
    правдоподобное из тех, что заполняют такт точь-в-точь."""
    events = [e for e in order if e.grace == "none"]
    if not bar or len(events) < 3 or not usable(events):
        return False
    if fits(events, [duration(e.typ, e.dots, e.tup) for e in events], bar):
        return False
    found = solve(events, bar, duration)
    if found is None:
        return False
    put(events, found[1])
    return True


# --- длительность не та --------------------------------------------------------------------
TYPES = ("whole", "half", "quarter", "eighth", "16th", "32nd", "64th")


def doubt(p, most=9.0):
    """Цена поправки: сеть уверена на 95 % — дешевле, на 99,99 % — почти запрет."""
    return min(most, -math.log(max(1e-6, 1 - p)))


def retype(order, bar, duration):
    """Голос не складывается, но сложится, если у одной ноты другая длительность: лишнее ребро, непонятая точка.
    Меняем только ту, в которой сеть сомневалась, и только когда остальные ноты при этом встают туда, где сеть их
    слышит. Короткий такт чаще значит пропавшую ноту, поэтому к нему строже."""
    events = [e for e in order if e.grace == "none"]
    if not bar or not 3 <= len(events) <= 24 or not usable(events) or any(e.tup == "other" for e in events):
        return False
    if twins(events, bar, duration):
        return True
    total = sum(duration(e.typ, e.dots, "none") for e in events)
    limit = 7.0 if total > bar else 3.2
    found = []
    for e in events:
        if e.typ not in TYPES:
            continue
        k, was = TYPES.index(e.typ), (e.typ, e.dots)
        ways = [(TYPES[k + step], dots) for step in (-1, 1) for dots in {e.dots, 0} if 0 <= k + step < len(TYPES)]
        ways += [(e.typ, 1 - e.dots)] if e.kind == "note" and e.dots < 2 else []
        for typ, dots in ways:
            cost = (doubt(e.sure) if typ != was[0] else 0) + (doubt(e.sure_dots) if dots != was[1] else 0)
            if cost > limit:
                continue
            e.typ, e.dots = typ, dots
            answer = solve(events, bar, duration)
            e.typ, e.dots = was
            if answer:
                found.append((answer[0] - cost, id(e), e, typ, dots, answer[1]))
    if not found:
        return False
    found.sort(key=lambda one: -one[0])
    best = found[0]
    if best[0] < -4.0 * len(events) or len(found) > 1 and best[0] - found[1][0] < .7:
        return False
    best[2].typ, best[2].dots = best[3], best[4]
    put(events, best[5])
    return True


def twins(events, bar, duration):
    """Две мелкие ноты под одним ребром стоят вплотную, а длительности прочитаны разными: у них она общая. Если разница набегает
    на ноту перед ними, у неё не разглядели вторую точку. «Соль с двумя точками и две тридцатьвторые» — одна такая фигура."""
    sums = lambda: sum((duration(e.typ, e.dots, e.tup) for e in events), Fraction(0))
    for i in range(1, len(events) - 1):
        a, b, long = events[i], events[i + 1], events[i - 1]
        if {a.kind, b.kind, long.kind} != {"note"} or a.typ == b.typ or a.tup != "none" or b.tup != "none" or a.dots or b.dots:
            continue
        if b.typ not in FAST or a.typ not in TYPES or TYPES.index(a.typ) >= TYPES.index(b.typ) or a.stem and b.stem and a.stem != b.stem:
            continue
        gaps = [q.x - p.x for p, q in zip(events, events[1:]) if q.x > p.x]
        if b.x - a.x > .45 * sorted(gaps)[len(gaps) // 2]:
            continue
        was = a.typ, long.dots
        for dots in (was[1], 1, 2):
            a.typ, long.dots = b.typ, dots
            if dots >= was[1] and sums() == bar:
                at = Fraction(0)
                for e in events:
                    e.onset, e.onset_p = float(at), 1.0
                    at += duration(e.typ, e.dots, e.tup)
                return True
        a.typ, long.dots = was
    return False


# --- кому из голосов нота ------------------------------------------------------------------
class Atom:
    """Ноты одного аккорда: одно место, одна длительность."""

    def __init__(self, first):
        self.notes, self.x, self.voice = [first], first.x, first.voice

    def takes(self, e, reach, loose=False):
        root = self.notes[0]
        # loose: у одной ноты аккорда точку не разглядели — длительность у аккорда всё равно общая
        same = e.dots == root.dots or loose and e.voice == root.voice and abs(e.x - self.x) <= .7 * reach
        if (e.chord or root.chord) and e.voice == root.voice:       # сеть сама назвала её нотой аккорда: секунды стоят со сдвигом
            reach *= 3
        return (e.kind == root.kind == "note" and abs(e.x - self.x) <= reach and e.typ == root.typ and same
                and not {e.stem, root.stem} == {"up", "down"} and (e.step, e.octave) != (root.step, root.octave))


def settle(events, bar, sp, duration):
    """Сеть верно видит ноты, но порой отдаёт их не тому голосу: аккорд рвётся пополам, нота одной руки
    уходит в чужой голос, и такт выходит длиннее, чем есть. Если голоса не складываются, ищем самую
    маленькую перестановку, при которой складываются."""
    big = [e for e in events if e.grace == "none"]
    # форшлаг-аккорд: одна нота прочитана мелкой, соседка по тому же месту — нет
    for g in [e for e in events if e.grace != "none" and e.kind == "note"]:
        for e in big:
            if e.kind == "note" and abs(e.x - g.x) < .4 * sp and e.typ == g.typ and \
                    any(o is not e and 0 < o.x - e.x < 3.2 * sp for o in big):
                e.grace, e.voice = g.grace, g.voice
    big = [e for e in events if e.grace == "none"]
    if not bar or len(big) < 3 or not usable(big):
        return False
    names = sorted({e.voice for e in big} | {1, 2})[:2]
    if any(e.voice not in names for e in big):
        return False
    before = build(big, sp, False)
    if judge(before, [a.voice for a in before], names, bar, sp, duration, {}, True):
        return False                                    # голоса и так сходятся
    atoms = build(big, sp, True)
    if len(atoms) > 26:
        return False
    for a in atoms:
        a.notes.sort(key=lambda e: -e.dots)
    now, memory, best = [a.voice for a in atoms], {}, None
    alone = [names[0]] * len(atoms)
    single = judge(atoms, alone, names, bar, sp, duration, memory)
    if not single:
        odd = quarters([a.notes[0] for a in atoms], bar, sp, duration)   # у ноты два штиля: четверть верхнего голоса и восьмая нижнего
        for e in odd:
            e.typ = "eighth"
        single = odd and judge(atoms, alone, names, bar, sp, duration, {})
        for e in odd if not single else ():
            e.typ = "quarter"
    if single:
        best = single
    else:
        several = len(set(now)) > 1
        for many in range((3 if len(atoms) <= 16 else 2) + 1):
            for flips in combinations(range(len(atoms)), many):
                marks = list(now)
                for i in flips:
                    marks[i] = names[1] if marks[i] == names[0] else names[0]
                got = judge(atoms, marks, names, bar, sp, duration, memory, not several)
                if got and (best is None or got[0] - 5 * many > best[0]):
                    best = (got[0] - 5 * many, *got[1:])
    if best is None:
        return False
    _, lines, full = best
    for a in atoms:
        for e in a.notes:
            e.dots = a.notes[0].dots
    for v, line, answer in zip(names, lines, full):
        for i in line:
            for n, e in enumerate(atoms[i].notes):
                e.voice, e.chord = v, n > 0
        if answer and line:
            for i, (tup, onset) in zip(line, answer[1]):
                for e in atoms[i].notes:
                    e.tup, e.onset, e.onset_p = tup, onset, 1.0
    return True


def build(big, sp, across):
    """Ноты в аккорды. across — в один аккорд и те, кого сеть развела по разным голосам."""
    atoms = []
    for e in sorted(big, key=lambda e: e.x):
        home = next((a for a in atoms if (across or a.voice == e.voice) and a.takes(e, .5 * sp, across)), None)
        home.notes.append(e) if home else atoms.append(Atom(e))
    return atoms


def judge(atoms, marks, names, bar, sp, duration, memory, exact=False):
    """(очки, ноты по голосам, разбиения) или None. Хотя бы один голос заполняет такт точно, другой —
    тоже или короче такта (тогда он стоит там, где его слышит сеть). exact — оба точно."""
    roots = [a.notes[0] for a in atoms]

    def voice(line):
        if line not in memory:
            events = [roots[i] for i in line]
            long = sum(duration(e.typ, e.dots, "none") for e in events)
            clash = any(b.x - a.x < .6 * sp for a, b in zip(events, events[1:]))    # на одном месте вдвоём не живут
            memory[line] = None if clash or not bar <= long <= bar * 7 / 4 else solve(events, bar, duration)
        return memory[line]

    lines = [tuple(i for i, m in enumerate(marks) if m == v) for v in names]
    full = [voice(line) if line else None for line in lines]
    if not any(full):
        return None
    score = 0.0
    if all(lines):          # двое на одном стане: верхний голос штилями вверх, нижний — вниз
        score -= sum(4 for line, wrong in zip(lines, ("down", "up")) for i in line if roots[i].stem == wrong)
    for line, found in zip(lines, full):
        if found:
            score += found[0]
        elif line:
            events = [roots[i] for i in line]
            if exact and not apart(roots, line, lines) or not any(e.kind == "note" for e in events) or sum(duration(e.typ, e.dots, "3/2") for e in events) >= bar:
                return None
            score -= 6 + 4 * len(line)
    return score, lines, full


def apart(roots, line, lines):
    """Голос виден по штилям: у его нот все штили в одну сторону, а у нот другого голоса над ними — в другую."""
    from_, stems = min(line), {roots[i].stem for i in line if roots[i].kind == "note"}
    other = {roots[i].stem for one in lines if one != line for i in one
             if roots[i].kind == "note" and roots[i].x >= roots[from_].x - 1e-6 or i + 1 == from_}
    return len(line) > 1 and len(stems) == 1 and "" not in stems and bool(other) and not stems & other and "" not in other


def quarters(roots, bar, sp, duration):
    """Четверти, которые в ровном потоке восьмых стоят на месте восьмой."""
    if len(roots) < 6 or sum(e.typ == "eighth" for e in roots) < .7 * len(roots):
        return []
    gaps = [b.x - a.x for a, b in zip(roots, roots[1:])]
    usual = sorted(gaps)[len(gaps) // 2]
    if max(gaps) > 1.6 * usual or min(gaps) < .5 * usual:
        return []
    return [e for e in roots if e.kind == "note" and e.typ == "quarter" and not e.dots]


def whole(order, bar, duration):
    """Голос уже собран: стоит встык и заполняет такт."""
    events = [e for e in order if e.grace == "none"]
    return bool(bar and events and all(e.kind in ("note", "rest") and e.onset_p >= 1 for e in events)
                and fits(events, [duration(e.typ, e.dots, e.tup) for e in events], bar))


def tidy(order):
    """«3 к 2» и «6 к 4» — одна и та же скорость, но вперемешку они рвут скобку и рёбра. Секстоль
    оставляем там, где шесть мелких нот заполняют свою долю, остальное — обычные триоли."""
    events = [e for e in order if e.grace == "none"]
    for e in events:
        if e.tup == "6/4":
            e.tup = "3/2"
    i = 0
    while i + 6 <= len(events):
        six = events[i:i + 6]
        alone = not any(e.typ == six[0].typ and e.tup == "3/2" for e in (*events[max(0, i - 1):i], *events[i + 6:i + 7]))      # ровно шесть нот на долю
        if six[0].typ in ("16th", "32nd") and all(e.tup == "3/2" and e.typ == six[0].typ and not e.dots for e in six) \
                and six[0].onset is not None and abs(six[0].onset * 2 - round(six[0].onset * 2)) < .02 \
                and (max(chance(e, "6/4") or 0 for e in six) > .15 or alone):
            for e in six:
                e.tup = "6/4"
            i += 6
        else:
            i += 1
