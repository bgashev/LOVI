"""Строка нот → MEI для Verovio. Имена: n<событие>_<кусок>_<звук> — головка, r<такт>_<стан><голос>_<место> — пауза."""
from xml.sax.saxutils import quoteattr

from .model import Q, WHOLE, key_alter
from .derive import bars as notate

ACCID = {-2: "ff", -1: "f", 0: "n", 1: "s", 2: "x"}
DYNAMS = {"ppp", "pp", "p", "mp", "mf", "f", "ff", "fff", "sf", "sfz", "fp"}


def head(event, part, k):
    return f"n{event.id}_{part}_{k}"


def _signature(fifths):
    return f"{abs(fifths)}{'f' if fifths < 0 else 's'}" if fifths else "0"


def _attributes(item):
    return f' dur="{WHOLE // item.base}"' + (f' dots="{item.dots}"' if item.dots else "")


class Writer:
    def __init__(self, score, first, last):
        self.score, self.first, self.last = score, first, last
        self.starts = score.starts()
        self.names = {}          # id события → [имена его кусков в этой строке]
        self.open = []           # лиги, уходящие за строку: (имя головки, вверх ли)
        self.enter = []          # лиги, пришедшие из прошлой строки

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
                if key[0] != was[0] or meter != old:
                    body.append("<scoreDef" + (f' keysig="{_signature(key[0])}"' if key[0] != was[0] else "") +
                                (f' meter.count="{meter[0]}" meter.unit="{meter[1]}"' if meter != old else "") + "/>")
            body.append(self.measure(one))
        controls = self.slurs(notated)
        if controls:                 # лиги держим в последнем такте: концы находятся по именам
            body[-1] = body[-1].replace("</measure>", controls + "</measure>")
        return ('<?xml version="1.0" encoding="UTF-8"?><mei xmlns="http://www.music-encoding.org/ns/mei" meiversion="5.1">'
                '<music><body><mdiv><score><scoreDef keysig="%s" meter.count="%d" meter.unit="%d"%s>'
                '<staffGrp bar.thru="true"><grpSym symbol="brace"/><staffDef n="1" lines="5" clef.shape="G" clef.line="2"/>'
                '<staffDef n="2" lines="5" clef.shape="F" clef.line="4"/></staffGrp></scoreDef><section>%s'
                '</section></score></mdiv></body></music></mei>') % (
                    _signature(fifths), n, d, "" if fresh else ' meter.visible="false"', "".join(body))

    def measure(self, one):
        score, bar = self.score, one.index
        fifths, _ = score.key(bar)
        right = ' right="end"' if bar == score.bars - 1 else ""
        out = [f'<measure n="{bar + 1}" xml:id="b{bar}"{right}>']
        for staff in (0, 1):
            signs = self.accidentals(one, staff, fifths)
            second = bool(one.voices[staff, 1])
            layers = []
            for voice in (0, 1):
                items = one.voices[staff, voice]
                if items:
                    layers.append(f'<layer n="{voice + 1}">' + self.layer(items, bar, staff, voice, signs, second) + "</layer>")
            out.append(f'<staff n="{staff + 1}">' + "".join(layers) + "</staff>")
        out.append(self.marks(bar))
        out.append("</measure>")
        return "".join(out)

    def accidentals(self, one, staff, fifths):
        """Знаки такта: {(имя события, кусок, звук): показывать ли}. Голоса делят одни и те же знаки."""
        state, out = {}, {}
        items = sorted((i for v in (0, 1) for i in one.voices[staff, v] if i.event), key=lambda i: i.t)
        for item in items:
            carried = item.part > 0 or item.event.t < self.starts[one.index]
            for k, p in enumerate(item.event.pitches):
                known = state.get(p.place, key_alter(p.step, fifths))
                out[item.event.id, item.part, k] = p.alter != known and not carried
                if not carried:
                    state[p.place] = p.alter
        return out

    def layer(self, items, bar, staff, voice, signs, second):
        out, group, tuplet = [], 0, None
        stem = f' stem.dir="{"down" if voice else "up"}"' if second else ""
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
            if item.tuplet is not None and tuplet is None:
                tuplet = item.tuplet
                flat = all(i.beam for i in items if i.tuplet is tuplet)
                out.append(f'<tuplet num="{tuplet.num}" numbase="{tuplet.den}" num.visible="true" '
                           f'bracket.visible="{"false" if flat else "true"}">')
            if item.beam and item.beam != group:
                group = item.beam
                out.append("<beam>")
            out.append(self.item(item, bar, staff, voice, signs, stem))
        if group:
            out.append("</beam>")
        if tuplet is not None:
            out.append("</tuplet>")
        return "".join(out)

    def item(self, item, bar, staff, voice, signs, stem):
        if item.event is None:
            name = f'xml:id="r{bar}_{staff}{voice}_{item.t}"'
            return f"<mRest {name}/>" if item.whole else f"<rest {name}{_attributes(item)}/>"
        event = item.event
        names = [head(event, item.part, k) for k in range(len(event.pitches))]
        self.names.setdefault(event.id, []).append(names)
        begun = item.part > 0 and names and len(self.names[event.id]) > 1
        tie = ("m" if item.tied else "t") if begun else "i" if item.tied else ""
        notes = []
        for k, p in enumerate(event.pitches):
            shown = signs[event.id, item.part, k]
            accid = f' accid="{ACCID[p.alter]}"' if shown else f' accid.ges="{ACCID[p.alter]}"' if p.alter else ""
            own = "" if len(event.pitches) > 1 else _attributes(item) + stem
            notes.append(f'<note xml:id="{names[k]}" pname="{p.step.lower()}" oct="{p.octave}"{own}{accid}'
                         + (f' tie="{tie}"' if tie else "") + "/>")
        if len(notes) == 1:
            return notes[0]
        return f'<chord xml:id="c{event.id}_{item.part}"{_attributes(item)}{stem}>' + "".join(notes) + "</chord>"

    def marks(self, bar):
        a, b = self.starts[bar], self.starts[bar + 1]
        unit = WHOLE // self.score.meter(bar)[1]
        out = []
        if bar == 0:
            out.append(f'<tempo tstamp="1" staff="1" place="above">♩ = {self.score.bpm}</tempo>')
        for m in self.score.marks:
            if not a <= m.t < b:
                continue
            at = f'tstamp="{1 + (m.t - a) / unit:.4f}" staff="{m.staff + 1}"'
            words = quoteattr(m.text)[1:-1]
            if m.kind == "chord":
                out.append(f'<harm {at} place="above">{words}</harm>')
            elif m.kind == "section":
                out.append(f'<reh {at} place="above">{words}</reh>')
            elif m.kind == "dynam":
                place = "below"
                out.append(f'<dynam {at} place="{place}">{words}</dynam>')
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
        edge, start = self.starts[self.last], self.starts[self.first]
        for id, parts in here.items():
            event = self.score.get(id)
            if event.end > edge:
                self.open += [(name, "tie", event.staff) for name in parts[-1]]
            if event.t < start:
                self.enter += [(name, "tie", event.staff) for name in parts[0]]
        return "".join(out)
