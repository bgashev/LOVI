"""След правок: что сеть прочитала на бумаге и что из этого стало в партитуре.

Программа не решает за композитора молча. Правила письма и арифметика такта могут поменять ноту, перекинуть
её в другой голос или не поместить в такт, но каждое такое решение записано здесь, и такт просит сверки.
Сравниваем начало и конец, а не ловим каждую правку по месту: так мимо не пройдёт и та, про которую забыли."""
from collections import Counter
from fractions import Fraction

NOTES = {"C": "до", "D": "ре", "E": "ми", "F": "фа", "G": "соль", "A": "ля", "B": "си"}
LONG = {"breve": "бревис", "whole": "целая", "half": "половинная", "quarter": "четверть", "eighth": "восьмая", "16th": "16-я",
        "32nd": "32-я", "64th": "64-я", "128th": "128-я"}
GROUP = {"3/2": "триоль", "6/4": "секстоль", "5/4": "квинтоль", "7/4": "септоль"}
SIGNS = {"pedal": "педаль", "octave": "октава", "trill": "трель", "dynam": "оттенок", "fermata": "фермата"}
ORDER = ("gone", "cut", "length", "pitch", "grace", "voice", "open", "line", "meter", "sign")      # важное вперёд
FIELDS = ("cls", "pos", "dots", "voice", "tup", "grace")


def hear(rd):
    """Запомнить чтение сети, пока его никто не правил."""
    for r in rd.tok.values():
        if "read" not in r:
            r["read"] = {"real": r["real"]["p"] >= .5, "chord": r.get("chord", 0) > .5,
                         **{k: r[k]["v"] for k in FIELDS if k in r}}
    return rd


def length(typ, dots, tup="none"):
    return " ".join(filter(None, (LONG.get(typ, typ), "с точкой" if dots == 1 else "с двумя точками" if dots else "", GROUP.get(tup, ""))))


def name(e):
    return "пауза" if e.kind != "note" else NOTES[e.step]


def height(step, octave):
    low = {3: "малой", 2: "большой", 1: "контроктавы", 0: "субконтроктавы"}
    return f"{NOTES[step]} " + (f"{octave - 3}-й октавы" if octave > 3 else low.get(octave, "") + (" октавы" if octave > 1 else ""))


def fix(bar, staff, kind, notes=(), was="", now="", why=""):
    return {"bar": int(bar), "staff": int(staff), "kind": kind, "notes": list(notes), "was": was, "now": now, "why": why}


HEAVY = {"gone": 5, "open": 5, "cut": 4, "pitch": 4, "grace": 2, "length": 3}
SHAKY, ASK = .70, 1.5           # ниже этой уверенности такт правда шаткий; с такого веса беспокоим человека


def weight(one):
    """Насколько важна правка. Триоль без цифры, номер голоса, педаль вместо оттенка, размер по тактам — обычное письмо, вопроса не стоят."""
    if one["kind"] == "length" and bare(one["was"]) == bare(one["now"]):
        return 0
    return HEAVY.get(one["kind"], 0)


def bare(words):
    """Длительность без группы: восьмая триоль → восьмая."""
    return " ".join(w for w in words.split() if w not in GROUP.values())


def worry(sure, own):
    """Вес сомнений такта: 0 — спрашивать не о чем."""
    marks = sorted((weight(one) for one in own), reverse=True)
    return (marks[0] + .3 * sum(marks[1:]) if marks else 0) + max(0.0, SHAKY - sure) * 10


def say(one):
    """Правка одной строкой, как её прочтёт человек."""
    many = Counter(one["notes"])
    who = ", ".join(k + (f" ×{n}" if n > 1 else "") for k, n in many.items())
    kind, was, now = one["kind"], one["was"], one["now"]
    if kind == "gone":
        return f"не вошло в такт: {who}" + (f", {was}" if was else "")
    if kind == "cut":
        return f"{who}: укорочено, была {was}, стала {now}"
    if kind == "voice":
        return f"{who}: другой голос"
    if kind == "open":
        return "ритм не сошёлся, осталось пустое место"
    if kind in ("length", "pitch", "grace"):
        return f"{who}: на листе {was}, стало {now}"
    return one["why"] + (f": был {was}, стал {now}" if was and now and was != now else f": {now}" if now else "")


# --- такт ---------------------------------------------------------------------------------
def adds(voices, bar):
    """Сходится ли стан: хотя бы один голос заполняет такт, и никто не вылезает. voices — длины голосов."""
    return bool(bar and voices) and any(n == bar for n in voices) and all(n <= bar for n in voices)


def heard(events, sp, duration):
    """Длины голосов такта ровно так, как их прочитала сеть, без единой поправки."""
    out = {}
    big = [e for e in events if e.read and e.read["grace"] == "none" and e.kind in ("note", "rest")]
    for e in big:
        r = e.read
        if r["chord"] and any(o is not e and o.kind == "note" and not o.read["chord"] and o.read["voice"] == r["voice"]
                              and abs(o.x - e.x) <= 1.5 * sp for o in big):
            continue
        out[r["voice"]] = out.get(r["voice"], Fraction(0)) + duration(r["typ"], r["dots"], r["tup"])
    return list(out.values())


def movers(events):
    """Ноты, которые сменили голос. Голоса, поменявшиеся номерами целиком, не в счёт: на бумаге номеров нет."""
    pairs = Counter((e.read["voice"], e.voice) for e in events)
    home, taken = {}, set()
    for (old, new), _ in pairs.most_common():
        if old not in home and new not in taken:
            home[old] = new
            taken.add(new)
    out = [e for e in events if home.get(e.read["voice"]) != e.voice]
    gone = {id(e) for e in out}
    stems = {}
    for e in events:
        if id(e) not in gone and e.stem:
            stems.setdefault(e.voice, set()).add(e.stem)
    # штиль на бумаге смотрит туда же, куда у нового голоса, а у другого голоса — в обратную сторону: это чтение, а не подгонка
    seen = lambda e: e.stem and stems.get(e.voice) == {e.stem} and any(v != e.voice and e.stem not in s for v, s in stems.items())
    return [e for e in out if not seen(e)]


def bar(m_i, staff, st, before, duration, size, may_short=False):
    """Правки одного такта одного стана. before — длительности до обрезки по черте: {id ноты: (длительность, точки)}."""
    out, events = [], [e for e in st["read"] if e.read and not e.copied and e.kind in ("note", "rest")]
    kept = {id(e) for evs in st["voices"].values() for e in evs}
    stay = [e for e in events if id(e) in kept]
    for e in events:
        r = e.read
        was, now = length(r["typ"], r["dots"], r["tup"]), length(e.typ, e.dots, e.tup)
        if id(e) not in kept:
            out.append(fix(m_i, staff, "gone", [name(e)], was, "", "за тактовой чертой не осталось места"))
            continue
        if e.kind == "note" and r["pos"] != r["place"]:
            out.append(fix(m_i, staff, "pitch", [NOTES[e.step]], height(r["step"], r["octave"]), height(e.step, e.octave), "высота взята по месту головки на стане"))
        if r["grace"] != e.grace and "none" in (r["grace"], e.grace):
            out.append(fix(m_i, staff, "grace", [name(e)], *(("форшлаг", now) if e.grace == "none" else (was, "форшлаг")), "мелкая нота рядом с такой же"))
            continue
        if e.grace != "none":
            continue
        if before.get(id(e), (e.typ, e.dots)) != (e.typ, e.dots):
            out.append(fix(m_i, staff, "cut", [name(e)], was, now, "нота длиннее, чем осталось места в такте"))
        elif (r["typ"], r["dots"]) != (e.typ, e.dots) or GROUP.get(r["tup"]) != GROUP.get(e.tup) and {r["tup"], e.tup} != {"3/2", "6/4"}:
            out.append(fix(m_i, staff, "length", [name(e)], was, now, "иначе такт не складывался"))
    moved = movers([e for e in stay if e.kind == "note" and e.grace == "none"])
    out += [fix(m_i, staff, "voice", [name(e)], str(e.read["voice"]), str(e.voice), "иначе голоса не складывались") for e in moved]
    full = [sum((e.dur for e in evs if e.kind != "gap" and not e.chord and e.grace == "none"), Fraction(0)) if not any(e.kind == "mrest" for e in evs) else size
            for evs in st["voices"].values() if evs]
    fits = adds(full, size)
    if events and not fits and not may_short:
        out.append(fix(m_i, staff, "open", why="ритм не сошёлся"))
    return out, (adds(heard(st["read"], st["sp"], duration), size), fits) if events else None


def together(fixes):
    """Одинаковые правки соседних нот — одной строкой."""
    out = {}
    for one in fixes:
        key = tuple(one[k] for k in ("bar", "staff", "kind", "was", "now", "why"))
        if key in out:
            out[key]["notes"] += one["notes"]
        else:
            out[key] = {**one, "notes": list(one["notes"])}
    return sorted(out.values(), key=lambda one: (one["bar"], ORDER.index(one["kind"]), one["staff"]))


# --- лист ---------------------------------------------------------------------------------
def signs(rd, where):
    """Знаки, которые поправили или добавили сами. where(стан, такт) → номер такта по порядку."""
    L, out = rd.layout, []
    if not any("read" in r for r in rd.tok.values()):
        return out
    for s in L.syms:
        r = rd.tok.get(s.i)
        if r is None or s.staff < 0 or where(s.staff, s.bar) is None:
            continue
        name, old, on = r["cls"]["v"], r.get("read"), r["real"]["p"] >= .5
        if name.partition("_")[0] in ("note", "rest") or old and old["real"] == on and old["cls"] == name:
            continue
        if not on and not (old and old["real"]):
            continue
        what = lambda c: SIGNS.get(c.partition("_")[0], c)
        if not on and any(o.staff == s.staff and "read" not in rd.tok.get(o.i, {"read": 1}) and o.cls.partition("_")[0] == name.partition("_")[0]
                          and o.box[0] - 3 * L.sp < s.box[2] and s.box[0] < o.box[2] + 3 * L.sp for o in L.syms):
            continue                    # знак заменён своей же уточнённой копией
        why = "знак убран, на листе не подтвердился" if not on else "знак дописан по следам на листе" if old is None else "знак понят иначе"
        out.append(fix(where(s.staff, s.bar), s.staff, "sign", was=what(old["cls"]) if old else "", now=what(name), why=why))
    return out
