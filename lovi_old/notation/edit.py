"""Правки партитуры. Каждая функция меняет Score на месте и оставляет его верным:
голоса не накладываются сами на себя, за концом пьесы появляются новые такты."""
from .model import LEFT, PARTS, Q, RIGHT, VOICES, WHOLE, Mark, Pitch, Span, Tuplet, Event, at_place, moved, spell
from ..analysis.score import spelling

LOW, HIGH = 21, 108          # клавиатура рояля


def swap(score, old, new):
    score.events[score.events.index(old)] = new
    return new


def tidy(score):
    """Лиги без своих нот, пустые многоли и метки за концом — вон."""
    known = {e.id for e in score.events}
    score.slurs = [s for s in score.slurs if s[0] in known and s[1] in known]
    end = score.end
    score.marks = [m for m in score.marks if m.t < end]
    score.spans = [s if s.end <= end else moved(s, end=end) for s in score.spans if s.t < min(s.end, end)]
    last = score.bars
    score.repeats = [r for r in score.repeats if r[0] < last]
    score.voltas = [(a, min(b, last - 1), n) for a, b, n in score.voltas if a < last]
    score.clefs = [c for c in score.clefs if c[0] < last]
    score.breaks = [b for b in score.breaks if 0 < b[0] < last]


def grow(score, t):
    """Тактов хватает до t."""
    while score.end < t:
        score.bars += 1


def set_parts(score, parts):
    """Состав струнных: [(партия, число)] сверху вниз. Ноты оставшихся партий едут за своим станом, лишних — уходят."""
    old = {key: 2 + n for n, (key, _) in enumerate(score.parts)}
    way = {RIGHT: RIGHT, LEFT: LEFT, **{old[key]: 2 + n for n, (key, _) in enumerate(parts) if key in old}}
    for name in ("events", "tuplets", "marks", "spans"):
        setattr(score, name, [moved(x, staff=way[x.staff]) for x in getattr(score, name) if x.staff in way])
    score.clefs = sorted((b, way[s], c) for b, s, c in score.clefs if s in way)
    score.parts = [tuple(p) for p in parts]
    if not parts:
        score.setup = {k: v for k, v in score.setup.items() if k not in ("solo", "tabs")}
    tidy(score)


def set_piano(score, on):
    """Рояль в составе или нет. Без него должен остаться хоть кто-то."""
    if not on and not score.parts:
        return
    score.setup = {**{k: v for k, v in score.setup.items() if k != "solo"}, **({} if on else {"solo": 1})}
    if not on:
        for name in ("events", "tuplets", "spans"):
            setattr(score, name, [x for x in getattr(score, name) if x.staff > 1])
        score.marks = [m for m in score.marks if m.staff > 1 or m.kind != "lyric"]
        score.clefs = [c for c in score.clefs if c[1] > 1]
    tidy(score)


def toggle_part(score, key):
    """Инструмент в состав или из состава."""
    parts = [p for p in score.parts if p[0] != key]
    if len(parts) == len(score.parts):
        parts.append((key, 1))
    set_parts(score, sorted(parts, key=lambda p: list(PARTS).index(p[0])))


def extract(score, staves):
    """Отдельная партия: свои ноты и всё общее (темп, разделы, повторы)."""
    out = type(score).parse(score.dump())
    keep = [score.part(s) for s in staves if s > 1]
    grand = [s for s in staves if s < 2]
    for name in ("events", "tuplets"):
        setattr(out, name, [x for x in getattr(out, name) if x.staff in staves])
    common = ("section", "tempo", "chord", "words")
    out.marks = [m for m in out.marks if m.staff in staves or m.staff == 0 and m.kind in common + ("dynam",)]
    out.spans = [s for s in out.spans if s.staff in staves or s.staff == 0 and s.kind in ("cresc", "dim")]
    out.clefs = [c for c in out.clefs if c[1] in staves]
    way = {s: 2 + n for n, s in enumerate(x for x in staves if x > 1)}
    for name in ("events", "tuplets", "marks", "spans"):
        setattr(out, name, [moved(x, staff=way.get(x.staff, x.staff)) for x in getattr(out, name)])
    out.clefs = [(b, way.get(s, s), c) for b, s, c in out.clefs]
    out.parts, out.breaks = keep, []
    out.setup = {k: v for k, v in out.setup.items() if k in ("pickup", "tabs", "size")}
    if not grand:
        out.setup["solo"] = 1
    tidy(out)
    return out


def set_pickup(score, ticks):
    """Затакт длиной ticks (0 — без него). Музыка остаётся на месте, такты перечерчиваются."""
    end = score.end
    score.setup = {**{k: v for k, v in score.setup.items() if k != "pickup"},
                   **({"pickup": ticks} if 0 < ticks < score.full(0) else {})}
    grow(score, end)
    mend(score)
    tidy(score)


def set_setup(score, **changes):
    """Кегль, тактов в строке, громкости… None или 0 — как по умолчанию."""
    score.setup = {k: v for k, v in {**score.setup, **changes}.items() if v}


def part_break(score, bar, kind):
    """Перенос перед тактом: строка → страница; такой же — снять."""
    if not 0 < bar < score.bars:
        return
    same = (bar, kind) in score.breaks
    score.breaks = sorted([b for b in score.breaks if b[0] != bar] + ([] if same else [(bar, kind)]))


def clear(score, staff, voice, a, b, keep=None):
    """Освободить [a, b): начавшееся раньше укорачивается, начавшееся внутри убирается."""
    out = []
    for e in score.events:
        if e is keep or e.staff != staff or e.voice != voice or e.end <= a or e.t >= b:
            out.append(e)
        elif e.t < a:
            out.append(moved(e, d=a - e.t))
    score.events = out
    # многоль, задетая не целиком, теряет смысл: её остаток убираем вместе с ней
    for x in [x for x in score.tuplets if x.staff == staff and x.voice == voice and x.t < b and x.end > a]:
        inside = x.t <= a and b <= x.end and (a - x.t) * x.num % x.d == 0 or x.t == a and x.end == b
        if not inside:
            score.tuplets.remove(x)
            score.events = [e for e in score.events if e is keep or not (
                e.staff == staff and e.voice == voice and x.t <= e.t < x.end)]


def put(score, staff, voice, t, d, pitches, loud=0.0):
    """Поставить ноту или аккорд поверх того, что было."""
    grow(score, t + d)
    clear(score, staff, voice, t, t + d)
    event = Event(score.fresh(), t, d, staff, voice, tuple(sorted(pitches, key=lambda p: p.midi)), loud)
    score.events.append(event)
    tidy(score)
    return event


def join(score, event, pitch):
    """Добавить звук в аккорд."""
    if any(p.midi == pitch.midi for p in event.pitches):
        return event
    return swap(score, event, moved(event, pitches=tuple(sorted((*event.pitches, pitch), key=lambda p: p.midi))))


def remove(score, picked):
    """picked — {id: {midi…} или None — всё событие}."""
    out = []
    for e in score.events:
        if e.id not in picked:
            out.append(e)
            continue
        some = picked[e.id]
        left = tuple(p for p in e.pitches if some is not None and p.midi not in some)
        if left:
            out.append(moved(e, pitches=left))
    score.events = out
    tidy(score)


def resize(score, event, d):
    """Новая длина; что мешает справа, уступает."""
    d = max(Q // 16, d)
    grow(score, event.t + d)
    if d > event.d:
        clear(score, event.staff, event.voice, event.end, event.t + d, keep=event)
    return swap(score, event, moved(event, d=d))


def pitch_to(score, event, old, new):
    """Заменить звук old (midi) на Pitch new; None, если нельзя."""
    if not LOW <= new.midi <= HIGH or any(p.midi == new.midi and p.midi != old for p in event.pitches):
        return None
    rest = [p for p in event.pitches if p.midi != old]
    return swap(score, event, moved(event, pitches=tuple(sorted((*rest, new), key=lambda p: p.midi))))


def stepped(score, event, pitch, steps):
    """Звук на steps ступеней выше по ладу."""
    if score.kind(event.staff) == "drums":
        return at_place(pitch.place + steps, 0)
    return at_place(pitch.place + steps, None, score.key_at(event.t)[0])


def half(score, event, pitch, n):
    """Звук на n полутонов выше: вверх пишем диезами, вниз бемолями, свои ноты лада — как в ключе."""
    if score.kind(event.staff) == "drums":                    # у барабанов нет полутонов: шаг — другой барабан
        return at_place(pitch.place + (n if abs(n) < 12 else n // 12 * 7), 0)
    fifths, minor = score.key_at(event.t)
    midi = pitch.midi + n
    if n % 12 == 0:
        return Pitch(midi, pitch.step, pitch.alter)
    for place in range(pitch.place - 1, pitch.place + 2):
        own = at_place(place, None, fifths)
        if own.midi == midi:
            return own
    for step, natural in zip(spelling.LETTERS, spelling.NATURAL):
        if natural == midi % 12:
            return Pitch(midi, step, 0)
    side = 1 if n > 0 else -1
    natural = (midi - side) % 12
    return Pitch(midi, spelling.LETTERS[spelling.NATURAL.index(natural)], side)


def respell(pitch):
    """Та же клавиша другим именем: до-диез ↔ ре-бемоль."""
    at = spelling.LETTERS.index(pitch.step)
    for way in (1, -1) if pitch.alter >= 0 else (-1, 1):
        letter = (at + way) % 7
        alter = (pitch.midi - spelling.NATURAL[letter] + 6) % 12 - 6
        if abs(alter) <= 1:
            return Pitch(pitch.midi, spelling.LETTERS[letter], alter)
    return pitch


def sharpen(score, event, midi, alter):
    """Поставить знак alter на ту же линейку."""
    pitch = next(p for p in event.pitches if p.midi == midi)
    return pitch_to(score, event, midi, Pitch(pitch.midi - pitch.alter + alter, pitch.step, alter))


def shift(score, event, t, staff=None, voice=None):
    """Перенести событие в другое место, руку или голос."""
    staff, voice = event.staff if staff is None else staff, event.voice if voice is None else voice
    t = max(0, t)
    grow(score, t + event.d)
    score.events.remove(event)
    clear(score, staff, voice, t, t + event.d)
    new = moved(event, t=t, staff=staff, voice=voice)
    score.events.append(new)
    return new


def across(score, event, midi, staff):
    """Один звук аккорда — в другую руку (к тому, что там уже стоит в этот миг)."""
    pitch = next(p for p in event.pitches if p.midi == midi)
    remove(score, {event.id: {midi}})
    there = next((e for e in score.events if e.staff == staff and e.voice == event.voice and e.t == event.t), None)
    if there:
        return join(score, there, pitch)
    return put(score, staff, event.voice, event.t, event.d, [pitch], event.loud)


def tuplet(score, staff, voice, t, d, num=3, den=2):
    """Разбить [t, t + d) на num равных; ноты, что там начинались, садятся на новые места.
    None, если отрезок выходит за такт или задевает другую многоль."""
    if t + d > score.starts()[score.bar_at(t) + 1] or any(
            x.staff == staff and x.voice == voice and x.t < t + d and x.end > t for x in score.tuplets):
        return None
    was = [e for e in score.line(staff, voice) if t <= e.t < t + d]
    clear(score, staff, voice, t, t + d)
    score.tuplets.append(Tuplet(t, d, staff, voice, num, den))
    made = [moved(e, t=t + k * d // num, d=d // num) for k, e in enumerate(was[:num])]
    score.events += made
    tidy(score)
    return made


def untuplet(score, x):
    """Убрать многоль: ноты остаются обычными, сколько влезет."""
    was = [e for e in score.line(x.staff, x.voice) if x.t <= e.t < x.end]
    score.tuplets.remove(x)
    for e in was:
        score.events.remove(e)
    size = x.d // x.den
    out = [moved(e, t=x.t + k * size, d=size) for k, e in enumerate(was[:x.den])]
    score.events += out
    tidy(score)
    return out


def mend(score):
    """Многоли, через которые теперь проходит тактовая черта, становятся обычными нотами."""
    for x in list(score.tuplets):
        if x.end > score.starts()[score.bar_at(x.t) + 1]:
            untuplet(score, x)


def slur(score, ids):
    """Лига от первой до последней из выбранных; уже есть такая — снять."""
    events = sorted((e for e in score.events if e.id in ids), key=lambda e: (e.t, e.staff))
    if len(events) < 2:
        return False
    first = events[0]
    last = [e for e in events if e.staff == first.staff and e.voice == first.voice][-1]
    if last is first:
        return False
    pair = (first.id, last.id)
    if pair in score.slurs:
        score.slurs.remove(pair)
    else:
        score.slurs.append(pair)
    return True


def tie(score, event):
    """Связать с такими же звуками следующего события: два становятся одним, если одинаковы."""
    after = next((e for e in score.line(event.staff, event.voice) if e.t == event.end), None)
    if not after or {p.midi for p in after.pitches} != {p.midi for p in event.pitches}:
        return None
    score.events.remove(after)
    score.slurs = [tuple(event.id if x == after.id else x for x in s) for s in score.slurs]
    out = swap(score, event, moved(event, d=event.d + after.d))
    score.slurs = [s for s in score.slurs if s[0] != s[1]]
    tidy(score)
    return out


def transpose(score, picked, semitones):
    """Выбранное (или всё, если picked пуст) на semitones. Вся пьеса меняет и знаки при ключе."""
    everything = not picked
    before = {e.id: score.key_at(e.t) for e in score.events}
    if everything:
        score.keys = [(bar, spelling.fifths((spelling.pc(*spelling.TONICS[f]) + semitones - (3 if m else 0)) % 12, m), m)
                      for bar, f, m in score.keys]
    out = []
    for e in score.events:
        if (everything or e.id in picked) and score.kind(e.staff) != "drums":
            fifths, minor = score.key_at(e.t) if everything else before[e.id]
            high = [spell(p.midi + semitones, fifths, minor) for p in e.pitches]
            if min(p.midi for p in high) >= LOW and max(p.midi for p in high) <= HIGH:
                e = moved(e, pitches=tuple(high))
        out.append(e)
    score.events = out
    if everything:
        from ..analysis.score import harmony
        marks = []
        for m in score.marks:
            chord = harmony.read(m.text) if m.kind == "chord" else None
            if chord:
                fifths, minor = score.key_at(m.t)
                new = harmony.Chord((chord.root + semitones) % 12, chord.quality,
                                    None if chord.bass is None else (chord.bass + semitones) % 12)
                m = Mark(m.t, m.kind, new.name(fifths, minor), m.staff)
            marks.append(m)
        score.marks = marks


# --- такты ---
def _slide(score, t, by):
    """Всё, что начинается с t, сдвинуть на by тиков."""
    go = lambda x: moved(x, t=x.t + by) if x.t >= t else x
    score.events = [go(e) for e in score.events]
    score.tuplets = [go(x) for x in score.tuplets]
    score.marks = [go(m) for m in score.marks]
    score.spans = [moved(s, t=s.t + by if s.t >= t else s.t, end=s.end + by if s.end > t else s.end) for s in score.spans]


def insert_bars(score, bar, count=1):
    """Пустые такты перед bar (bar == bars — в конец)."""
    bar = max(bar, 1) if score.setup.get("pickup") else bar        # перед затактом ничего не бывает
    t, size = score.starts()[bar], score.size(min(bar, score.bars - 1))
    score.events = [moved(e, d=t - e.t) if e.t < t < e.end else e for e in score.events]
    _slide(score, t, size * count)
    score.keys = [(b + count if b >= bar and b else b, *rest) for b, *rest in score.keys]
    score.meters = [(b + count if b >= bar and b else b, *rest) for b, *rest in score.meters]
    score.repeats = [(b + count if b >= bar else b, kind) for b, kind in score.repeats]
    score.voltas = [(a + count if a >= bar else a, b + count if b >= bar else b, n) for a, b, n in score.voltas]
    score.clefs = [(b + count if b >= bar else b, s, c) for b, s, c in score.clefs]
    score.breaks = [(b + count if b >= bar else b, kind) for b, kind in score.breaks]
    score.bars += count


def delete_bars(score, first, last):
    """Вырезать такты first…last включительно; хотя бы один остаётся."""
    starts = score.starts()
    a, b = starts[first], starts[last + 1]
    count = last - first + 1
    if count >= score.bars:
        score.events, score.tuplets, score.marks, score.spans, score.slurs = [], [], [], [], []
        score.repeats, score.voltas, score.clefs, score.breaks = [], [], [], []
        score.setup = {k: v for k, v in score.setup.items() if k != "pickup"}
        score.bars = 1
        return
    key, meter = score.key(min(last + 1, score.bars - 1)), score.meter(min(last + 1, score.bars - 1))
    for staff in score.staves:
        for voice in range(VOICES):
            clear(score, staff, voice, a, b)
    score.tuplets = [x for x in score.tuplets if not a <= x.t < b]
    score.marks = [m for m in score.marks if not a <= m.t < b]
    score.spans = [s for s in (moved(s, t=b if a <= s.t < b else s.t, end=a if a < s.end <= b else s.end) for s in score.spans)
                   if s.t < s.end]
    gone = lambda x: first <= x <= last
    back = lambda x: x - count if x > last else x
    score.repeats = [(back(x), kind) for x, kind in score.repeats if not gone(x)]
    score.clefs = [(back(x), s, c) for x, s, c in score.clefs if not gone(x)]
    score.breaks = [(back(x), kind) for x, kind in score.breaks if not gone(x)]
    score.voltas = [(back(x) if not gone(x) else first, back(y) if not gone(y) else first - 1, n)
                    for x, y, n in score.voltas if not (gone(x) and gone(y))]
    _slide(score, b, a - b)
    if first == 0:
        score.setup = {k: v for k, v in score.setup.items() if k != "pickup"}
    for name, own in (("keys", key), ("meters", meter)):
        kept = [x for x in getattr(score, name) if x[0] < first] + [(first, *own)] + \
            [(x[0] - count, *x[1:]) for x in getattr(score, name) if x[0] > last + 1]
        out = []
        for x in kept:
            if not out or out[-1][1:] != x[1:]:
                out.append(x)
        setattr(score, name, out)
    score.bars -= count
    tidy(score)


def set_key(score, bar, fifths, minor):
    """Тональность с такта bar. Ноты звучат как звучали, меняется только запись."""
    score.keys = sorted([k for k in score.keys if k[0] != bar] + [(bar, fifths, minor)])
    until = next((k[0] for k in score.keys if k[0] > bar), score.bars)
    starts = score.starts()
    score.events = [moved(e, pitches=tuple(spell(p.midi, fifths, minor) for p in e.pitches))
                    if starts[bar] <= e.t < starts[until] else e for e in score.events]


def set_meter(score, bar, n, d):
    """Размер с такта bar: музыка остаётся на месте, такты перечерчиваются."""
    end = max([score.end, *(e.end for e in score.events)])
    if bar == 0 and score.setup.get("pickup", 0) >= n * WHOLE // d:
        score.setup = {k: v for k, v in score.setup.items() if k != "pickup"}
    score.meters = sorted([m for m in score.meters if m[0] < bar] + [(bar, n, d)])
    score.bars = max(bar + 1, 1)
    grow(score, end)
    mend(score)
    tidy(score)


# --- буфер ---
def copy(score, ids):
    """Выбранное → кусок: [(сдвиг, событие)], многоли, длина."""
    events = [e for e in score.events if e.id in ids]
    if not events:
        return None
    first = min(e.t for e in events)
    lanes = {(e.staff, e.voice) for e in events}
    last = max(e.end for e in events)
    tuplets = [x for x in score.tuplets if (x.staff, x.voice) in lanes and first <= x.t and x.end <= max(last, x.t + 1)]
    return {"events": [moved(e, t=e.t - first) for e in events], "length": last - first,
            "tuplets": [moved(x, t=x.t - first) for x in tuplets],
            "slurs": [s for s in score.slurs if set(s) <= {e.id for e in events}]}


def paste(score, piece, t, staff=None):
    """Вставить кусок с места t. staff — куда, если кусок с одного стана. Возвращает новые id."""
    staves = {e.staff for e in piece["events"]}
    move = staff - next(iter(staves)) if staff is not None and len(staves) == 1 else 0
    here = score.staves                    # струнную партию могли убрать, пока кусок лежал в буфере
    piece = {**piece, "events": [e for e in piece["events"] if e.staff + move in here],
             "tuplets": [x for x in piece["tuplets"] if x.staff + move in here]}
    grow(score, t + piece["length"])
    for lane in {(e.staff, e.voice) for e in piece["events"]}:
        clear(score, lane[0] + move, lane[1], t, t + piece["length"])
    score.tuplets += [moved(x, t=x.t + t, staff=x.staff + move) for x in piece["tuplets"]]
    names = {}
    for e in piece["events"]:
        new = moved(e, id=score.fresh(), t=e.t + t, staff=e.staff + move)
        names[e.id] = new.id
        score.events.append(new)
    score.slurs += [(names[a], names[b]) for a, b in piece["slurs"] if a in names and b in names]
    mend(score)
    tidy(score)
    return list(names.values())


def grid(d):
    """Шаг, по которому садится нота длиной d."""
    return min(Q, d if d in (WHOLE >> k for k in range(7)) else d // 3)


# --- знаки -------------------------------------------------------------------------------
def art(score, ids, name):
    """Штрих всем выбранным; если он уже у всех — снять."""
    events = [e for e in score.events if e.id in ids]
    has = bool(events) and all(name in e.arts for e in events)
    rivals = {"stacc": ("ten",), "ten": ("stacc",), "acc": ("marc",), "marc": ("acc",),
              "trill": ("mord", "prall", "turn"), "mord": ("trill", "prall", "turn"),
              "prall": ("trill", "mord", "turn"), "turn": ("trill", "mord", "prall")}.get(name, ())
    if name in ("stacc", "ten"):
        rivals = ()                                           # стаккато с тенуто — это портато, так пишут
    for e in events:
        if name == "arp" and len(e.pitches) < 2:
            continue
        left = tuple(a for a in e.arts if a != name and (has or a not in rivals))
        swap(score, e, moved(e, arts=left if has else (*left, name)))


def grace(score, ids):
    """Форшлаг: сверху → снизу → убрать."""
    for e in [e for e in score.events if e.id in ids]:
        fifths, _ = score.key_at(e.t)
        top = e.pitches[-1]
        above, below = at_place(top.place + 1, None, fifths), at_place(top.place - 1, None, fifths)
        now = (above,) if not e.grace else (below,) if e.grace[0].midi > top.midi else ()
        swap(score, e, moved(e, grace=now))


def finger(score, picked, number):
    """Палец выбранным звукам; 0 — убрать."""
    for id, some in picked.items():
        e = score.get(id)
        if e:
            swap(score, e, moved(e, pitches=tuple(moved(p, finger=number) if some is None or p.midi in some else p
                                                  for p in e.pitches)))


def fingers(score, ids=None):
    """Подобрать аппликатуру выбранному или всей пьесе."""
    from ..theory import hands
    for staff in (RIGHT, LEFT):
        line = [e for e in score.line(staff, 0) if ids is None or e.id in ids]
        found = hands.fingering([[p.midi for p in e.pitches] for e in line], left=staff == LEFT)
        for e, own in zip(line, found):
            swap(score, e, moved(e, pitches=tuple(moved(p, finger=f) for p, f in zip(e.pitches, own))))


def mark(score, t, kind, text, staff=0):
    """Надпись в точке: заменяет прежнюю того же вида, а такая же — снимается."""
    old = next((m for m in score.marks if m.t == t and m.kind == kind and m.staff == staff), None)
    if old:
        score.marks.remove(old)
    if text and not (old and old.text == text):
        score.marks.append(Mark(t, kind, text, staff))
        score.marks.sort(key=lambda m: m.t)


def syllables(line):
    """«Спи, мо-я ра-дость» → ["Спи,", "мо-", "я", "ра-", "дость"]; «_» — пропустить ноту."""
    out = []
    for word in line.replace("–", "-").split():
        parts = [x for x in word.split("-") if x]
        out += [x + "-" for x in parts[:-1]] + ([parts[-1] + ("-" if word.endswith("-") else "")] if parts else [])
    return out


def sung(score, staff=None):
    """Где начинаются ноты, под которыми стоят слова: первый голос вокальной партии или верхнего стана."""
    return sorted(e.t for e in score.events if e.staff == (score.sung if staff is None else staff) and e.voice == 0)


def sing(score, t, line, staff=None):
    """Разложить строку слов по нотам, начиная с t: по слогу на ноту. Возвращает, сколько слогов не поместилось."""
    staff = score.sung if staff is None else staff
    mine = {id(m) for m in score.words(staff).values()}
    places, said = [x for x in sung(score, staff) if x >= t], syllables(line)
    if not said:
        score.marks = [m for m in score.marks if id(m) not in mine or m.t != t]
        return 0
    taken = dict(zip(places, said))
    score.marks = [m for m in score.marks if id(m) not in mine or m.t not in taken]
    score.marks += [Mark(at, "lyric", text[:24], staff) for at, text in taken.items() if text.strip("-") != "_"]
    score.marks.sort(key=lambda m: m.t)
    return max(0, len(said) - len(places))


def sung_line(score, t, staff=None):
    """Слова с этого места до конца фразы (до ноты без слога) одной строкой — чтобы поправить их разом."""
    here, out = {at: m.text for at, m in score.words(staff).items()}, []
    for at in sung(score, staff):
        if at < t:
            continue
        if at not in here:
            break
        out.append(here[at])
    return " ".join(out).replace("- ", "-")


def span(score, t, end, kind, staff=0):
    """Знак от и до: такой же снимается, похожие на этом месте уступают."""
    same = Span(t, end, kind, staff)
    if same in score.spans:
        score.spans.remove(same)
        return
    rivals = {"cresc": ("cresc", "dim"), "dim": ("cresc", "dim"), "pedal": ("pedal",)}.get(kind, ("up8", "down8"))
    out = []
    for s in score.spans:
        if s.kind not in rivals or s.staff != staff or s.end <= t or s.t >= end:
            out.append(s)
        elif s.t < t:
            out.append(moved(s, end=t))
        elif s.end > end:
            out.append(moved(s, t=end))
    score.spans = sorted([*out, same], key=lambda s: s.t)


def unmark(score, name):
    """Убрать знак по имени с листа."""
    score.marks = [m for m in score.marks if m.name != name]
    score.spans = [s for s in score.spans if s.name != name]


def sign(score, bar, kind):
    """Реприза или переход в такте: поставить или снять."""
    pair = (bar, kind)
    if pair in score.repeats:
        score.repeats.remove(pair)
        return
    if kind not in ("start", "end"):                          # переход в такте один
        score.repeats = [r for r in score.repeats if r[0] != bar or r[1] in ("start", "end", "dbl")] if kind != "dbl" else score.repeats
    score.repeats = sorted([*score.repeats, pair])


def volta(score, first, last, number):
    same = (first, last, number)
    there = same in score.voltas
    score.voltas = [v for v in score.voltas if v[1] < first or v[0] > last]
    if not there:
        score.voltas = sorted([*score.voltas, same])
        if number == 1 and (last, "end") not in score.repeats:
            sign(score, last, "end")                          # первая вольта без репризы не имеет смысла


def set_clef(score, bar, staff, shape):
    """Ключ с такта bar до следующей смены."""
    score.clefs = [c for c in score.clefs if (c[0], c[1]) != (bar, staff)]
    if score.clef(bar, staff) != shape:
        score.clefs = sorted([*score.clefs, (bar, staff, shape)])
    # смены, которые теперь ничего не меняют, лишние
    kept, now = [], {s: score.first_clef(s) for s in score.staves}
    for b, s, c in sorted(score.clefs):
        if now.get(s, c) != c:
            kept.append((b, s, c))
            now[s] = c
    score.clefs = kept
