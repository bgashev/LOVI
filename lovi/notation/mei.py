"""Строка нот → MEI для Verovio. Имена: n<событие>_<кусок>_<звук> — головка, r<такт>_<стан><голос>_<место> — пауза."""
from xml.sax.saxutils import quoteattr

from .model import DRUMS, JUMPS, MARKS, PARTS, STRINGS, RIGHT, TAB, TUNING, VOICES, WHOLE, key_alter, moved
from .derive import bars as notate, silent
from .tempi import pace_of

ACCID = {-2: "ff", -1: "f", 0: "n", 1: "s", 2: "x"}
ARTIC = {"stacc": "stacc", "ten": "ten", "acc": "acc", "marc": "marc"}
CONTROL = {"ferm": '<fermata {at}/>', "trill": '<trill {at}/>', "mord": '<mordent form="lower" {at}/>',
           "prall": '<mordent form="upper" {at}/>', "turn": '<turn {at}/>', "arp": '<arpeg {at}/>', "breath": '<breath {at} place="above"/>'}
SHAPES = {"G": ("G", 2), "F": ("F", 4), "C3": ("C", 3), "C4": ("C", 4), "P": ("perc", 3)}


def head(event, part, k):
    return f"n{event.id}_{part}_{k}"


def score_shift(score, staff, t):
    """На сколько октав выше звучит, чем написано: под пунктиром 8va — на одну."""
    return next((1 if s.kind == "up8" else -1 for s in score.spans
                 if s.staff == staff and s.kind in ("up8", "down8") and s.t <= t < s.end), 0) - score.drop(staff) // 7


def _signature(fifths):
    return f"{abs(fifths)}{'f' if fifths < 0 else 's'}" if fifths else "0"


def _attributes(item):
    return f' dur="{WHOLE // item.base}"' + (f' dots="{item.dots}"' if item.dots else "")


def fretted(score, staff):
    """{id события: [(струна, лад)]}: рука держится рядом с прошлым местом, открытые струны можно всегда."""
    tuning, hand, out = TUNING[score.kind(staff)], 0, {}
    for event in score.line(staff, 0):
        wanted, best = sorted((p.midi for p in event.pitches), reverse=True)[:len(tuning)], None
        for low in range(0, 16):
            free, made = list(range(len(tuning))), []
            for midi in wanted:
                fits = [s for s in free if midi == tuning[s] or max(1, low) <= midi - tuning[s] <= max(1, low) + 3]
                if not fits:
                    break
                string = min(fits, key=lambda s: (midi - tuning[s] or 99, s)) if len(wanted) == 1 else fits[0]
                free = [s for s in free if s > string]
                made.append((string, midi - tuning[string]))
            else:
                pressed = [fret for _, fret in made if fret]
                spot = min(pressed, default=hand)
                cost = abs(spot - hand) * .5 + max(pressed, default=0) * .5
                if best is None or cost < best[0]:
                    best = cost, spot, made
        if best is None:                                      # так не зажать: каждую ноту — где получится
            free, made = list(range(len(tuning))), []
            for midi in wanted:
                string = next((s for s in free if 0 <= midi - tuning[s] <= 22), None)
                if string is not None:
                    free.remove(string)
                    made.append((string, midi - tuning[string]))
            best = 0, hand, made
        hand = best[1]
        if best[2]:
            out[event.id] = best[2]
    return out


class Writer:
    def __init__(self, score, first, last):
        self.score, self.first, self.last = score, first, last
        self.starts = score.starts()
        self.names = {}          # id события → [имена его кусков в этой строке]
        self.open = []           # лиги, уходящие за строку: (имя головки, вверх ли)
        self.enter = []          # лиги, пришедшие из прошлой строки
        self.clefs = {}          # (такт, стан) → новый ключ
        self.controls = []       # знаки у нот: пишутся в свой такт
        self.ties = score.ties()                              # {id: звуки, пришедшие лигой}
        self.goes = score.leaving(self.ties)                  # {id: звуки, что тянутся дальше}
        self.frets = {}
        for staff in score.staves:
            if TAB + staff in score.rows:
                self.frets.update(fretted(score, staff))

    def write(self):
        score = self.score
        fifths, _ = score.key(self.first)
        n, d = score.meter(self.first)
        fresh = self.first == 0 or score.meter(self.first - 1) != (n, d)
        notated = notate(score, self.first, self.last)
        body = []
        for one in notated:
            bar = one.index
            if bar > self.first:
                key, was = score.key(bar), score.key(bar - 1)
                meter, old = score.meter(bar), score.meter(bar - 1)
                for staff in score.staves:
                    shape = score.clef(bar, staff)
                    if shape != score.clef(bar - 1, staff):
                        self.clefs[bar, staff] = shape
                if key[0] != was[0] or meter != old:
                    body.append("<scoreDef" + (f' keysig="{_signature(key[0])}"' if key[0] != was[0] else "") +
                                (f' meter.count="{meter[0]}" meter.unit="{meter[1]}"' if meter != old else "") + "/>")
            text = self.measure(one)
            for a, b, number in score.voltas:
                if max(a, self.first) == bar <= b:                 # вольта начинается здесь или пришла с прошлой строки
                    text = f'<ending n="{number}">' + text
            for a, b, number in score.voltas:
                if min(b, self.last - 1) == bar and a <= bar:
                    text += "</ending>"
            body.append(text)
        controls = self.slurs(notated)
        if controls:                 # лиги держим в последнем такте: концы находятся по именам
            tail = body[-1].rindex("</measure>")
            body[-1] = body[-1][:tail] + controls + body[-1][tail:]
        return ('<?xml version="1.0" encoding="UTF-8"?><mei xmlns="http://www.music-encoding.org/ns/mei" meiversion="5.1">'
                '<music><body><mdiv><score><scoreDef keysig="%s" meter.count="%d" meter.unit="%d"%s>'
                '%s</scoreDef><section>%s</section></score></mdiv></body></music></mei>') % (
                    _signature(fifths), n, d, "" if fresh else ' meter.visible="false"', self.group(), "".join(body))

    def no(self, staff):
        """Каким по счёту сверху идёт стан."""
        return self.score.rows.index(staff) + 1 if staff in self.score.rows else 1

    def top(self, staff):
        """Темп, раздел и надписи рояля пишутся над верхним станом всей строки."""
        return 1 if staff == 0 else self.no(staff)

    def group(self):
        score = self.score

        def lines(staff, name=""):
            shape, line = SHAPES[score.clef(self.first, staff)]
            where = "" if shape == "perc" else f' clef.line="{line}"'
            return (f'<staffDef n="{self.no(staff)}" lines="5" clef.shape="{shape}"{where}>'
                    + (f"<label>{name}</label>" if name else "") + "</staffDef>")

        def label(key):
            line = PARTS[key][2]
            return line.removesuffix(" I") if key == "violin1" and only else line

        def tab(staff):
            strings = TUNING[score.kind(staff)]
            tune = "".join(f'<course n="{n + 1}" pname="{"ccddeffggaab"[m % 12]}" oct="{m // 12 - 1}"/>' for n, m in enumerate(strings))
            return (f'<staffDef n="{self.no(TAB + staff)}" lines="{len(strings)}" notationtype="tab.guitar">'
                    f'<tuning>{tune}</tuning></staffDef>')

        def own(staff):
            key = score.kind(staff)
            return lines(staff, label(key)) + (tab(staff) if TAB + staff in score.rows else "")
        grand = '<staffGrp bar.thru="true"><grpSym symbol="brace"/>%s</staffGrp>' % (lines(0) + lines(1))
        if not score.parts:
            return grand
        only = not any(key == "violin2" for key, _ in score.parts)
        bowed = [2 + k for k, (key, _) in enumerate(score.parts) if key in STRINGS]
        others = [2 + k for k, (key, _) in enumerate(score.parts) if key not in STRINGS]
        out = "".join(f'<staffGrp bar.thru="true">{own(s)}</staffGrp>' if TAB + s in score.rows else own(s) for s in others)
        if bowed:
            out += ('<staffGrp bar.thru="true"><grpSym symbol="bracket"/>' + "".join(map(own, bowed)) + "</staffGrp>")
        if RIGHT in score.staves:
            out += grand.replace('"brace"/>', '"brace"/><label>Ф-но</label>')
        return f"<staffGrp>{out}</staffGrp>"

    def measure(self, one):
        score, bar = self.score, one.index
        fifths, _ = score.key(bar)
        signs = {kind for b, kind in score.repeats if b == bar}
        right = ' right="rptend"' if "end" in signs else ' right="end"' if bar == score.bars - 1 or "fine" in signs else ""
        left = ' left="rptstart"' if "start" in signs else ""
        if not right and "dbl" in signs:
            right = ' right="dbl"'
        self.lyrics = {s: score.words(s) for s in score.staves}
        self.controls = []
        short = ' metcon="false"' if score.early(bar) else ""
        out = [f'<measure n="{bar + 1}"{short} xml:id="b{bar}"{left}{right}>']
        for staff in score.staves:
            signs = self.accidentals(one, staff, fifths)
            second = any(one.voices[staff, v] for v in range(1, VOICES))
            layers = []
            self.quiet = silent(one.voices, staff)
            for voice in range(VOICES):
                items = one.voices[staff, voice]
                if items:
                    new = self.clefs.get((bar, staff)) if voice == 0 else None
                    sign = f'<clef shape="{SHAPES[new][0]}" line="{SHAPES[new][1]}"/>' if new else ""
                    layers.append(f'<layer n="{voice + 1}">' + sign + self.layer(items, bar, staff, voice, signs, second) + "</layer>")
            out.append(f'<staff n="{self.no(staff)}">' + "".join(layers) + "</staff>")
            if TAB + staff in score.rows:
                out.append(f'<staff n="{self.no(TAB + staff)}"><layer n="1">' + self.tabs(one.voices[staff, 0], staff, bar) + "</layer></staff>")
        out.append(self.marks(bar))
        out += self.controls
        out.append("</measure>")
        return "".join(out)

    def accidentals(self, one, staff, fifths):
        """Знаки такта: {(имя события, кусок, звук): показывать ли}. Голоса делят одни и те же знаки."""
        state, out = {}, {}
        items = sorted((i for v in range(VOICES) for i in one.voices[staff, v] if i.event), key=lambda i: i.t)
        for item in items:
            carried = item.part > 0 or item.event.t < self.starts[one.index]
            if item.part % 10 == 0 and not carried:           # форшлаг тоже меняет знаки такта
                for k, p in enumerate(item.event.grace):
                    out[item.event.id, "g", k] = p.alter != state.get(p.place, key_alter(p.step, fifths))
                    state[p.place] = p.alter
            for k, p in enumerate(item.event.pitches):
                if self.score.kind(staff) == "drums":
                    out[item.event.id, item.part, k] = False
                    continue
                known, held = state.get(p.place, key_alter(p.step, fifths)), carried or p.midi in self.ties.get(item.event.id, ())
                out[item.event.id, item.part, k] = p.alter != known and not held
                if not held:
                    state[p.place] = p.alter
        return out

    def layer(self, items, bar, staff, voice, signs, second):
        out, group, tuplet = [], 0, None
        stem = f' stem.dir="{"down" if voice % 2 else "up"}"' if second else ""
        for n, item in enumerate(items):
            if tuplet is not None and item.tuplet is not tuplet:
                if group:
                    out.append("</beam>")
                    group = 0
                out.append("</tuplet>")
                tuplet = None
            if group and item.beam != group:
                out.append("</beam>")
                group = 0
            small, own = self.item(item, bar, staff, voice, signs, stem)
            if small and (item.tuplet is None or tuplet is None) and item.beam != group:
                out.append(small)                             # форшлаг стоит до ребра: иначе он повиснет на чужом
                small = ""
            if item.tuplet is not None and tuplet is None:
                tuplet = item.tuplet
                flat = all(i.beam for i in items if i.tuplet is tuplet)
                out.append(f'<tuplet num="{tuplet.num}" numbase="{tuplet.den}" num.visible="true" '
                           f'bracket.visible="{"false" if flat else "true"}">')
            if item.beam and item.beam != group:
                group = item.beam
                out.append("<beam>")
            out.append(small + own)
        if group:
            out.append("</beam>")
        if tuplet is not None:
            out.append("</tuplet>")
        return "".join(out)

    def item(self, item, bar, staff, voice, signs, stem):
        if item.event is None:
            name = f'xml:id="r{bar}_{staff}{voice}_{item.t}"'
            if voice in self.quiet:
                return "", "<mSpace/>" if item.whole else f"<space{_attributes(item)}/>"
            return "", f"<mRest {name}/>" if item.whole else f"<rest {name}{_attributes(item)}/>"
        event = item.event
        names = [head(event, item.part, k) for k in range(len(event.pitches))]
        self.names.setdefault(event.id, []).append(names)
        opening = item.part % 10 == 0 and event.t >= self.starts[bar]
        inside = "".join(f'<artic artic="{ARTIC[a]}"/>' for a in event.arts if a in ARTIC) if opening else ""
        if opening:
            at = f'startid="#{names[-1]}" staff="{self.no(staff)}"'
            self.controls += [CONTROL[a].format(at=at) for a in event.arts if a in CONTROL and (a != "arp" or len(names) > 1)]
            for k, p in enumerate(event.pitches):
                if p.finger:
                    place = "below" if staff == 1 or voice else "above"
                    self.controls.append(f'<fing startid="#{names[k]}" staff="{self.no(staff)}" place="{place}">{p.finger}</fing>')
        verse = self.lyrics.get(staff, {}).get(event.t) if opening and voice == 0 else None
        if verse:
            text = quoteattr(verse.text.removesuffix("-"))[1:-1]
            inside += f'<verse xml:id="{verse.name}" n="1"><syl{self.link(verse, staff)}>{text}</syl></verse>'
        lift = score_shift(self.score, staff, event.t)
        begun = item.part > 0 and names and len(self.names[event.id]) > 1
        came, leaves = self.ties.get(event.id, ()), () if item.tied else self.goes.get(event.id, ())

        def tie(p):
            a, b = begun or item.part == 0 and p.midi in came, item.tied or p.midi in leaves
            return "m" if a and b else "t" if a else "i" if b else ""
        shake = ' stem.mod="3slash"' if "trem" in event.arts else ""
        notes = []
        for k, p in enumerate(event.pitches):
            shown = signs[event.id, item.part, k]
            if self.score.kind(staff) == "drums":
                p = moved(p, alter=0)
                look = ' head.shape="x"' if DRUMS.get(p.place, (0, False))[1] else ""
            else:
                look = ""
            accid = f' accid="{ACCID[p.alter]}"' if shown else f' accid.ges="{ACCID[p.alter]}"' if p.alter else ""
            own = ("" if len(event.pitches) > 1 else _attributes(item) + stem + shake) + look
            notes.append(f'<note xml:id="{names[k]}" pname="{p.step.lower()}" oct="{p.octave - lift}"{own}{accid}'
                         + (f' tie="{tie(p)}"' if tie(p) else "") + (f">{inside}</note>" if inside and len(event.pitches) == 1 else "/>"))
        small = ""
        if opening and event.grace:
            shown = lambda k, p: f' accid="{ACCID[p.alter]}"' if signs.get((event.id, "g", k)) else f' accid.ges="{ACCID[p.alter]}"' if p.alter else ""
            many = len(event.grace) > 1 and "gch" not in event.arts      # один или аккорд перечёркнут, несколько подряд — под своим ребром
            look = 'grace="acc" dur="16" stem.dir="up"' if many else 'grace="unacc" dur="8" stem.dir="up" stem.mod="1slash"'
            small = "".join(f'<note xml:id="g{event.id}_{k}" {look} pname="{p.step.lower()}" oct="{p.octave - lift}"{shown(k, p)}/>' for k, p in enumerate(event.grace))
            if len(event.grace) > 1 and not many:
                small = f'<chord xml:id="gc{event.id}" {look}>' + small.replace(f" {look}", "") + "</chord>"
            if many:
                small = f"<graceGrp><beam>{small}</beam></graceGrp>"
        if len(notes) == 1:
            return small, notes[0]
        return small, f'<chord xml:id="c{event.id}_{item.part}"{_attributes(item)}{stem}{shake}>' + inside + "".join(notes) + "</chord>"

    def tabs(self, items, staff, bar):
        """Те же ноты цифрами на струнах."""
        out = []
        for n, item in enumerate(items):
            size = _attributes(item)
            if item.whole:
                out.append(f'<mSpace xml:id="s{bar}_{staff}"/>')
                continue
            frets = self.frets.get(item.event.id) if item.event and item.part == 0 else None
            if not frets:
                out.append(f'<space xml:id="s{bar}_{staff}_{n}"{size}/>')
                continue
            inside = "".join(f'<note xml:id="f{item.event.id}_{string}" tab.course="{string + 1}" tab.fret="{fret}"/>' for string, fret in frets)
            out.append(f'<tabGrp xml:id="f{item.event.id}"{size}>{inside}</tabGrp>')
        return "".join(out)

    def link(self, verse, staff):
        """Место слога в слове: по нему между слогами встаёт чёрточка."""
        before = [m.text for t, m in self.lyrics[staff].items() if t < verse.t][-1:]
        joined, goes = bool(before and before[0].endswith("-")), verse.text.endswith("-")
        return (' wordpos="%s" con="d"' % ("m" if joined else "i")) if goes else ' wordpos="t"' if joined else ""

    def marks(self, bar):
        a, b = self.starts[bar], self.starts[bar + 1]
        unit = WHOLE // self.score.meter(bar)[1]
        out = []
        beat = lambda t: f"{1 + (t - a) / unit:.4f}"
        if bar == 0:
            out.append(f'<tempo xml:id="m-bpm-0-0" tstamp="1" staff="1" place="above">♩ = {self.score.bpm}</tempo>')
        for kind in [k for b, k in self.score.repeats if b == bar and k in JUMPS]:
            at = f'xml:id="m-jump-{bar}-0" staff="1" place="above"'
            if kind in MARKS:
                out.append(f'<repeatMark {at} tstamp="1" func="{kind}"/>')
            else:
                out.append(f'<dir {at} tstamp="{beat(b - unit)}">{JUMPS[kind]}</dir>')
        edge, start = self.starts[self.last], self.starts[self.first]
        for s in self.score.spans:
            t, end = max(s.t, start), min(s.end, edge)        # на стыке строк знак продолжается на следующей
            if not (a <= t < b and end > t):
                continue
            last = min(self.score.bar_at(end - 1), self.last - 1)
            size = WHOLE // self.score.meter(last)[1]
            finish = f"{last - bar}m+{1 + (end - self.starts[last]) / size - (.35 if s.kind in ('cresc', 'dim') else .06):.4f}"
            name = f'xml:id="{s.name}"'
            if s.kind in ("cresc", "dim"):
                out.append(f'<hairpin {name} form="{"cres" if s.kind == "cresc" else "dim"}" tstamp="{beat(t)}" tstamp2="{finish}" '
                           f'staff="{self.no(s.staff)}" place="below"/>')
            elif s.kind in ("up8", "down8"):
                out.append(f'<octave {name} dis="8" dis.place="{"above" if s.kind == "up8" else "below"}" tstamp="{beat(t)}" '
                           f'tstamp2="{finish}" staff="{self.no(s.staff)}"/>')
        for s in self.score.spans:
            if s.kind != "pedal":
                continue
            again = any(o.kind == "pedal" and o.end == s.t for o in self.score.spans)
            name = f'xml:id="{s.name}"'
            if a <= s.t < b:                                  # подмена: галочка вместо «сняли и взяли»
                form = "bounce" if again and s.t > start else "down"
                out.append(f'<pedal {name} dir="{form}" form="line" tstamp="{beat(s.t)}" staff="{self.no(1)}" place="below"/>')
            elif s.t < start < s.end and bar == self.first:
                out.append(f'<pedal {name} dir="down" form="line" tstamp="1" staff="{self.no(1)}" place="below"/>')
            if a < min(s.end, edge) <= b and s.t < min(s.end, edge) and not (
                    min(s.end, edge) < edge and any(o.kind == "pedal" and o.t == s.end for o in self.score.spans)):
                out.append(f'<pedal dir="up" form="line" tstamp="{beat(min(s.end, edge)) if s.end < b else f"{1 + (b - a) / unit - .05:.4f}"}" staff="{self.no(1)}" place="below"/>')
        for m in self.score.marks:
            if not a <= m.t < b:
                continue
            at = f'xml:id="{m.name}" tstamp="{1 + (m.t - a) / unit:.4f}" staff="{self.top(m.staff) if m.kind in ('section', 'tempo', 'words') else self.no(m.staff)}"'
            words = quoteattr(m.text)[1:-1]
            if m.kind == "chord":
                out.append(f'<harm {at} place="above">{words}</harm>')
            elif m.kind == "section":
                out.append(f'<reh {at} place="above">{words}</reh>')
            elif m.kind == "dynam":
                place = "below"
                out.append(f'<dynam {at} place="{place}">{words}</dynam>')
            elif m.kind == "tempo" and any(o.kind == "words" and o.t == m.t and str(pace_of(o.text)) == m.text for o in self.score.marks):
                continue                    # темп взят из слова, оно уже стоит на листе: числа там нет
            elif m.kind == "tempo":
                out.append(f'<tempo {at} place="above">♩ = {words}</tempo>')
            elif m.kind == "words":
                out.append(f'<dir {at} place="above">{words}</dir>')
        return "".join(out)

    def slurs(self, notated):
        """Лиги целиком внутри строки пишет Verovio, половинки на стыке строк рисует лист."""
        out = []
        here = self.names
        for a, b in self.score.slurs:
            one, two = self.score.get(a), self.score.get(b)
            if a in here and b in here:
                first, last = here[a][0], here[b][-1]
                out.append(f'<slur startid="#{first[-1]}" endid="#{last[-1]}"/>')
            elif a in here and two:
                self.open.append((here[a][0][-1], "slur", one.staff))
            elif b in here and one:
                self.enter.append((here[b][-1][-1], "slur", two.staff))
            elif one and two and one.t < self.starts[self.first] and two.t >= self.starts[self.last]:
                self.open.append((None, "slur", one.staff))
        for id, parts in here.items():
            event = self.score.get(id)
            if event and event.grace and event.t >= self.starts[self.first] and self.score.kind(event.staff) != "drums":
                small = max(range(len(event.grace)), key=lambda k: -event.grace[k].midi) if "gch" in event.arts else 0
                out.append(f'<slur startid="#g{id}_{small}" endid="#{parts[0][0]}" curvedir="below"/>')      # форшлаг всегда слигован со своей нотой
            if "gliss" in event.arts:
                after = next((e for e in self.score.line(event.staff, event.voice) if e.t >= event.end), None)
                if after and after.id in here:
                    out.append(f'<gliss startid="#{parts[-1][-1]}" endid="#{here[after.id][0][-1]}" lform="wavy"/>')
        edge, start = self.starts[self.last], self.starts[self.first]
        for id, parts in here.items():
            event = self.score.get(id)
            leaves = self.goes.get(id, ()) if event.end == edge else ()
            came = self.ties.get(id, ()) if event.t == start else ()
            self.open += [(name, "tie", event.staff) for name, p in zip(parts[-1], event.pitches) if event.end > edge or p.midi in leaves]
            self.enter += [(name, "tie", event.staff) for name, p in zip(parts[0], event.pitches) if event.t < start or p.midi in came]
        return "".join(out)
