"""Страницы → одна партитура. Каждая страница прочитана отдельно: здесь они встают друг за другом,
партии сводятся к одному составу, а каждый такт помнит, с какого места бумаги он взялся."""
import bisect
import os
import re
import tempfile
from dataclasses import replace

from ..notation import edit, files
from ..notation.model import Q, Score
from .reader import trace


def score_of(xml, lost=None):
    handle, path = tempfile.mkstemp(suffix=".musicxml")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            out.write(xml)
        return files.from_musicxml(path, lost)
    finally:
        os.unlink(path)


def lead(name):
    """Первое значение списка (такт, …), которое действует с начала страницы."""
    first = [x for x in name if x[0] == 0]
    return first[-1][1:] if first else None


def together(pages):
    """pages — [{xml, bars, head, fixes}] по порядку. Возвращает партитуру и по тактам
    [(страница, рамка, уверенность, правки не по листу)]."""
    out, places, tempo = None, [], None
    for number, page in enumerate(pages):
        lost = []
        one = score_of(page["xml"], lost)
        neat(one)
        own = trace.together(page.get("fixes", []) + [trace.fix(bar, staff, "gone", [trace.NOTES[step]], why="третий голос на стане записать некуда")
                                                      for bar, staff, step, _ in lost])
        room = page["bars"][:one.bars]
        room += [(None, 1.0)] * (one.bars - len(room))
        places += [(number, box, sure, [f for f in own if f["bar"] == n]) for n, (box, sure) in enumerate(room)]
        if out is None:
            out = one
            out.setup.pop("pickup", None) if len(one.meters) and one.setup.get("pickup", 0) >= one.full(0) else None
            continue
        add(out, one)
    if out is None:
        out = Score()
    for page in pages:                      # название — с первой страницы, где оно нашлось
        head = page.get("head") or {}
        if head.get("title") and out.title in ("", "Без названия"):
            out.title = head["title"]
        if head.get("author") and not out.author:
            out.author = head["author"]
        if head.get("subtitle") and not out.credits.get("subtitle"):
            out.credits["subtitle"] = head["subtitle"]
    edit.tidy(out)
    out.paceless = not any(re.search(r"<sound[^>]*\btempo=", page["xml"]) for page in pages[:1])      # темп спросим у человека
    return out, [(page, box, min(sure, .4) if odd(out, bar) else sure, own) for bar, (page, box, sure, own) in enumerate(places)]


def neat(score):
    """Голоса такта по порядку: если в верхнем одни паузы, а ноты в нижних, поднимаем их; два голоса, которые идут нота
    в ноту, это аккорды одного. Лишних пауз и встречных штилей на листе не остаётся."""
    marks = score.starts()
    cells, crossing = {}, set()
    for n, e in enumerate(score.events):
        bar = bisect.bisect_right(marks, e.t) - 1
        cells.setdefault((e.staff, bar), {}).setdefault(e.voice, []).append(n)
        if bar + 1 < len(marks) and e.end > marks[bar + 1]:         # нота через черту держит номер голоса в обоих тактах
            crossing |= {(e.staff, b) for b in range(bar, bisect.bisect_left(marks, e.end))}
    gone, busy = set(), {(x.staff, bisect.bisect_right(marks, x.t) - 1) for x in score.tuplets}
    for (staff, bar), voices in cells.items():
        if (staff, bar) in crossing or (staff, bar) in busy or list(voices) == [0]:
            continue
        rhythm = {}
        for v in sorted(voices):
            key = tuple(sorted((score.events[n].t, score.events[n].d) for n in voices[v]))
            rhythm.setdefault(key, []).append(v)
        for same in rhythm.values():
            for extra in same[1:]:
                mine = {score.events[n].t: n for n in voices[same[0]]}
                for n in voices.pop(extra):
                    e, k = score.events[n], mine[score.events[n].t]
                    host = score.events[k]
                    have = {p.midi for p in host.pitches}
                    score.events[k] = edit.moved(host, pitches=tuple(sorted((*host.pitches, *(p for p in e.pitches if p.midi not in have)), key=lambda p: p.midi)),
                                                 arts=tuple(dict.fromkeys((*host.arts, *e.arts))), grace=host.grace or e.grace)
                    gone.add(n)
        high = lambda v: -sum(p.midi for n in voices[v] for p in score.events[n].pitches) / max(1, sum(len(score.events[n].pitches) for n in voices[v]))
        order = sorted(voices, key=high) if len(voices) > 1 and 0 not in voices else sorted(voices)
        for to, v in enumerate(order):
            for n in voices[v]:
                if score.events[n].voice != to:
                    score.events[n] = edit.moved(score.events[n], voice=to)
    if gone:
        score.events = [e for n, e in enumerate(score.events) if n not in gone]


def odd(score, bar):
    """Ритм вышел рваным: осколки короче тридцать второй вне форшлагов. Человеку такой такт надо показать."""
    a, b = score.starts()[bar:bar + 2]
    return any(e.d < Q // 8 for e in score.events if a <= e.t < b)


def staff_map(out, one):
    """Стан страницы → стан партитуры. Новую партию, которой раньше не было, добавляем в состав."""
    table = {0: 0, 1: 1}
    have = [key for key, _ in out.parts]
    for n, (key, count) in enumerate(one.parts):
        if key not in have:
            out.parts.append((key, count))
            have.append(key)
        table[2 + n] = 2 + have.index(key)
    if out.setup.get("solo") and not one.setup.get("solo"):
        out.setup.pop("solo")               # рояль вступил позже
    return table


def add(out, one):
    one.setup.pop("pickup", None)           # неполный такт в начале листа — продолжение прошлого
    table = staff_map(out, one)
    bars, shift = out.bars, out.end
    # знаки при ключе и размер, если на листе они те же, не повторяем
    key, meter = out.key(bars - 1), out.meter(bars - 1)
    for b, *rest in one.keys:
        if b or tuple(rest) != key:
            out.keys = [k for k in out.keys if k[0] != b + bars] + [(b + bars, *rest)]
    for b, *rest in one.meters:
        if b or tuple(rest) != meter:
            out.meters = [m for m in out.meters if m[0] != b + bars] + [(b + bars, *rest)]
    clefs = {staff: out.clef(bars - 1, staff) for staff in out.staves}
    fresh = [(b, table[s], c) for b, s, c in one.clefs]
    for own in one.staves:
        staff = table[own]
        now = one.clef(0, own)
        if clefs.get(staff, now) != now and not any(b == 0 and s == staff for b, s, _ in fresh):
            fresh.append((0, staff, now))
    out.clefs += [(b + bars, s, c) for b, s, c in fresh if b or clefs.get(s) != c]
    out.bars += one.bars
    ids = {}
    for e in one.events:
        ids[e.id] = out.fresh()
        out.events.append(replace(e, id=ids[e.id], t=e.t + shift, staff=table[e.staff]))
    out.tuplets += [replace(x, t=x.t + shift, staff=table[x.staff]) for x in one.tuplets]
    out.slurs += [(ids[a], ids[b]) for a, b in one.slurs if a in ids and b in ids]
    out.marks += [replace(m, t=m.t + shift, staff=table.get(m.staff, m.staff)) for m in one.marks if m.kind != "tempo" or m.t]
    out.spans += [replace(s, t=s.t + shift, end=s.end + shift, staff=table.get(s.staff, s.staff)) for s in one.spans]
    out.repeats += [(b + bars, kind) for b, kind in one.repeats]
    out.voltas += [(a + bars, b + bars, n) for a, b, n in one.voltas]
    for name in ("keys", "meters", "clefs", "marks", "spans", "repeats"):
        getattr(out, name).sort(key=lambda x: (x.t if hasattr(x, "t") else x[0]))
