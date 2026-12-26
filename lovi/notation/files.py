"""Ноты наружу и внутрь: PDF, MusicXML (в том числе сжатый .mxl), MIDI и звук рояля."""
import struct
import xml.etree.ElementTree as ET
import zipfile

import numpy as np

from .. import toolwork
from . import derive, edit, paper, voices
from .model import DRUMS, DYNAMS, JUMPS, PARTS, STRINGS, SUNG, VOICES, Q, WHOLE, Event, Mark, Pitch, Score, Span, Tuplet, at_place
from .mei import SHAPES
from .sound import RATE, Clock, bowed, gain, notes, pedal_moves, swelled

TYPES = {WHOLE: "whole", WHOLE // 2: "half", Q: "quarter", Q // 2: "eighth", Q // 4: "16th", Q // 8: "32nd", Q // 16: "64th"}
ARTIC = {"stacc": "staccato", "ten": "tenuto", "acc": "accent", "marc": "strong-accent"}
ORNAMENT = {"trill": "trill-mark", "mord": "mordent", "prall": "inverted-mordent", "turn": "turn"}
PROGRAM = {"violin1": 40, "violin2": 40, "viola": 41, "cello": 42, "bass": 43, "voice": 53, "voice2": 53, "man": 53, "man2": 53, "soprano": 52, "alto": 52, "tenor": 52,
           "bassvoice": 52, "flute": 73, "guitar": 24, "bassguitar": 33, "drums": 0}


# --- PDF ----------------------------------------------------------------------------------
def _sheets(score, writer, press):
    """Все листы на устройство с постраничной печатью: PDF или принтер."""
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QColor, QPainter
    from ..analysis.score import engrave
    layout = paper.Layout(press or paper.Press(), score)
    p = QPainter()
    if not p.begin(writer):
        raise OSError("файл занят или папка недоступна")
    try:
        k = min(writer.width() / paper.WIDTH, writer.height() / paper.HEIGHT)
        for number in range(layout.pages):
            if number:
                writer.newPage()
            p.save()
            p.setRenderHint(QPainter.Antialiasing)
            p.scale(k, k)
            if number == 0:
                paper.paint_title(p, score, "#000000")
            for placed in layout.rows:
                if placed.page == number:
                    p.save()
                    p.translate(QPointF(placed.x, placed.y))
                    paper.brace(p, placed.row, "#000000")
                    paper.paint_row(p, placed.row, "#000000")
                    p.restore()
            if layout.pages > 1:
                p.setPen(QColor("#666666"))
                engrave._write(p, paper.WIDTH / 2, paper.HEIGHT - 60, f"{number + 1} / {layout.pages}", 28, "middle")
            p.restore()
    finally:
        p.end()


def pdf(score, target, press=None):
    from PySide6.QtCore import QMarginsF
    from PySide6.QtGui import QPageSize, QPdfWriter
    writer = QPdfWriter(target)
    writer.setResolution(600)
    writer.setPageSize(QPageSize(QPageSize.A4))
    writer.setPageMargins(QMarginsF(0, 0, 0, 0))
    writer.setTitle(score.title)
    writer.setCreator("LOVI Studio")
    _sheets(score, writer, press)


def printed(score, printer, press=None):
    """На принтер: поля у нот свои, поэтому печатаем во весь лист."""
    printer.setFullPage(True)
    _sheets(score, printer, press)


def png(score, target, press=None, wide=2480):
    """Листы картинками, 300 точек на дюйм. Листов несколько — к имени добавляется номер. Возвращает файлы."""
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QColor, QImage, QPainter
    from ..analysis.score import engrave
    layout = paper.Layout(press or paper.Press(), score)
    k, made = wide / paper.WIDTH, []
    stem = target[:-4] if target.lower().endswith(".png") else target
    for number in range(layout.pages):
        sheet = QImage(wide, round(paper.HEIGHT * k), QImage.Format_RGB32)
        sheet.fill(QColor("white"))
        p = QPainter(sheet)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.scale(k, k)
        if number == 0:
            paper.paint_title(p, score, "#000000")
        for placed in layout.rows:
            if placed.page == number:
                p.save()
                p.translate(QPointF(placed.x, placed.y))
                paper.brace(p, placed.row, "#000000")
                paper.paint_row(p, placed.row, "#000000")
                p.restore()
        if layout.pages > 1:
            p.setPen(QColor("#666666"))
            engrave._write(p, paper.WIDTH / 2, paper.HEIGHT - 60, f"{number + 1} / {layout.pages}", 28, "middle")
        p.end()
        name = f"{stem} — лист {number + 1}.png" if layout.pages > 1 else stem + ".png"
        if not sheet.save(name):
            raise OSError("папка недоступна")
        made.append(name)
    return made


# --- MIDI ---------------------------------------------------------------------------------
def _length(n):
    out = [n & 127]
    while n > 127:
        n >>= 7
        out.append(n & 127 | 128)
    return bytes(reversed(out))


def midi(score):
    """Со всеми темпами и повторами, ровно как звучит. 480 тиков в четверти, руки по дорожкам."""
    clock, ppq = Clock(score), 480
    beat = 500000 / 1e6                                   # опорный темп 120: секунды переводим точно
    at = lambda second: int(round(second / beat * ppq))
    title = score.title.encode("utf-8")[:100]
    tracks = [[(0, 0, b"\xff\x03" + _length(len(title)) + title), (0, 0, b"\xff\x51\x03" + struct.pack(">I", 500000)[1:])]]
    for staff in [s for s in (0, 1) if s in score.staves]:
        part = Score.parse(score.dump())
        part.events = [e for e in part.events if e.staff == staff]
        track = [(0, 0, bytes((0xC0 | staff, 0)))]
        for begin, seconds, key, loud in notes(part, clock):
            track.append((at(begin), 2, bytes((0x90 | staff, key, max(1, min(127, int(loud * 127)))))))
            track.append((max(at(begin) + 1, at(begin + seconds)), 1, bytes((0x80 | staff, key, 0))))
        tracks.append(track)
    program = PROGRAM
    for staff, rows in bowed(score, clock).items():
        own = score.part(staff)[0]
        drums = own == "drums"                            # ударные в General MIDI живут на десятом канале
        channel = 9 if drums else staff % 15 + (staff % 15 >= 9)
        title = PARTS[own][1].encode("utf-8")
        track = [(0, 0, b"\xff\x03" + _length(len(title)) + title), (0, 0, bytes((0xC0 | channel, program[own])))]
        now = False
        for begin, seconds, key, loud, pluck in rows:
            if pluck != now:                              # щипок в General MIDI — отдельный инструмент
                track.append((at(begin), 1.5, bytes((0xC0 | channel, 45 if pluck else program[own]))))
                now = pluck
            key = DRUMS.get(key, (38, False))[0] if drums else key
            track.append((at(begin), 2, bytes((0x90 | channel, key, max(1, min(127, int(loud * 127)))))))
            track.append((max(at(begin) + 1, at(begin + seconds)), 1, bytes((0x80 | channel, key, 0))))
        tracks.append(track)
    out = b"MThd" + struct.pack(">IHHH", 6, 1, len(tracks), ppq)
    for track in tracks:
        body, last = bytearray(), 0
        for when, _, data in sorted(track, key=lambda e: e[:2]):
            body += _length(when - last) + data
            last = when
        body += b"\x00\xff\x2f\x00"
        out += b"MTrk" + struct.pack(">I", len(body)) + bytes(body)
    return out


# --- звук ---------------------------------------------------------------------------------
def audio(score, progress=lambda *_: None, cancelled=lambda: False, look=None):
    from ..analysis.score import bows, piano
    from ..analysis.score.strings import Part
    look = {**piano.PLAIN, **(look or {})}
    space, clock = look["space"], Clock(score)
    line, bank = piano.touch(notes(score, clock)), piano.available()
    moves = pedal_moves(score, clock)
    everyone = [(score.part(staff), rows, gain(score, score.kind(staff))) for staff, rows in bowed(score, clock).items() if rows]
    band = [(Part(*part), [(a, d, m, v * min(1.4, level) ** .6, p) for a, d, m, v, p in rows]) for part, rows, level in everyone
            if part[0] in STRINGS and level] if bows.ready() else []
    others = [(part, rows, level) for part, rows, level in everyone if part[0] not in STRINGS and level]
    own_level = gain(score, "")
    line = line if own_level else []
    if not line and not band and not others or not bank:
        raise toolwork.Failed("играть нечего" if bank else "звуки рояля не найдены")
    out = np.zeros((2, int((max(n[0] + n[1] for n in [*line, *(n for _, rows in band for n in rows), *(n for _, rows, _ in others for n in rows)]) + 2 + min(4.5, piano.SPACES[space][0] * look["length"] / 100)) * RATE)), np.float32)
    made = {}
    for n, (begin, seconds, key, loud) in enumerate(line):
        if n % 40 == 0:
            if cancelled():
                raise toolwork.Cancelled()
            progress(n / len(line) * (.6 if band else .95))
        name = key, round(seconds, 2), round(loud, 2)
        if name not in made:
            made[name] = piano.tone(key, seconds, loud, bank)
        a = int(begin * RATE)
        stop = min(out.shape[1], a + made[name].shape[1])
        out[:, a:stop] += made[name][:, :stop - a] * own_level
    for part, rows, level in others:
        for begin, seconds, key, loud, _ in rows:
            if cancelled():
                raise toolwork.Cancelled()
            wave = voices.one(part[0], key, 0 if part[0] == "drums" else round(seconds, 1) or .1, round(loud, 1))
            wave = swelled(wave, loud)
            a = int(begin * RATE)
            stop = min(out.shape[1], a + wave.shape[1])
            out[:, a:stop] += wave[:, :stop - a] * level
    for at, up in moves if line else ():
        a, sound = int(at * RATE), piano.press(0, up)[1]
        stop = min(out.shape[1], a + sound.shape[1])
        out[:, a:stop] += sound[:, :max(0, stop - a)] * look["knock"] / 100
    out = piano.room(out, space, bool(moves), look)
    if band:
        def gone():
            if cancelled():
                raise toolwork.Cancelled()
            return False
        wave = bows.render([p for p, _ in band], {p.key: rows for p, rows in band}, out.shape[1], space, gone,
                           lambda v: progress(.6 + v * .35))
        mine, level = piano.loudness(out), piano.loudness(wave)
        out = out + wave * (mine * .8 / level if mine and level else 1)
    out = piano.Polish(look)(out)
    peak = float(np.abs(out).max())
    return out * (.89 / peak) if peak else out


# --- MusicXML наружу ----------------------------------------------------------------------
def _sub(parent, tag, text=None, /, **attributes):
    node = ET.SubElement(parent, tag, {k.rstrip("_").replace("_", "-"): str(v) for k, v in attributes.items()})
    if text is not None:
        node.text = str(text)
    return node


def _pitch(node, p):
    box = _sub(node, "pitch")
    _sub(box, "step", p.step)
    if p.alter:
        _sub(box, "alter", p.alter)
    _sub(box, "octave", p.octave)


def musicxml(score):
    root = ET.Element("score-partwise", version="4.0")
    _sub(_sub(root, "work"), "work-title", score.title)
    if score.credits.get("subtitle"):
        _sub(root, "movement-title", score.credits["subtitle"])
    who = _sub(root, "identification")
    if score.author:
        _sub(who, "creator", score.author, type="composer")
    for key, kind in (("words", "lyricist"), ("arranger", "arranger")):
        if score.credits.get(key):
            _sub(who, "creator", score.credits[key], type=kind)
    if score.credits.get("rights"):
        _sub(who, "rights", score.credits["rights"])
    _sub(_sub(who, "encoding"), "software", "LOVI Studio")
    names = _sub(root, "part-list")
    bowed_here = [k for k, _ in score.parts if k in STRINGS]
    if len(bowed_here) > 1 or bowed_here and len(score.parts) == 1:
        first_bowed = [k for k, _ in score.parts].index(bowed_here[0])
    else:
        first_bowed = -1

    def bracket():
        box = _sub(names, "part-group", type="start", number=1)
        _sub(box, "group-symbol", "bracket")
        _sub(box, "group-barline", "yes")
    single = all(key != "violin2" for key, _ in score.parts)
    for n, (key, count) in enumerate(score.parts):
        if n == first_bowed:
            bracket()
        one = _sub(names, "score-part", id=f"S{n + 1}")
        for tag, line in zip(("part-name", "part-abbreviation"), PARTS[key][1:]):
            _sub(one, tag, line.removesuffix(" I") if single and key == "violin1" else line)
    if first_bowed >= 0:
        _sub(names, "part-group", type="stop", number=1)
    if 0 in score.staves:
        one = _sub(names, "score-part", id="P1")
        _sub(one, "part-name", "Фортепиано")
    for n in range(len(score.parts)):
        _write_part(_sub(root, "part", id=f"S{n + 1}"), score, (2 + n,))
    if 0 in score.staves:
        _write_part(_sub(root, "part", id="P1"), score, (0, 1))
    ET.indent(root)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE score-partwise PUBLIC "-//Recordare//DTD MusicXML 4.0 Partwise//EN" '
            '"http://www.musicxml.org/dtds/partwise.dtd">\n') + ET.tostring(root, encoding="unicode")


def _write_part(part, score, staves):
    """Партия целиком: рояль на двух станах или одна струнная."""
    grand, lead = staves == (0, 1), score.staves[0] in staves or staves == (0, 1)
    starts = score.starts()
    ties = score.ties()
    links = ties, score.leaving(ties)
    slurs = {}
    for n, (a, b) in enumerate(score.slurs):
        slurs.setdefault(a, []).append(("start", n % 6 + 1))
        slurs.setdefault(b, []).append(("stop", n % 6 + 1))
    for one in derive.bars(score, 0, score.bars):
        bar = one.index
        node = _sub(part, "measure", number=bar + 1 - bool(score.early(0)), **({"implicit": "yes"} if score.early(bar) else {}))
        cut = next((k for b, k in score.breaks if b == bar), None)
        if cut and lead:
            _sub(node, "print", **{"new-page" if cut == "page" else "new-system": "yes"})
        signs = {k for b, k in score.repeats if b == bar}
        volta = [v for v in score.voltas if v[0] <= bar <= v[1]]
        if "start" in signs or any(v[0] == bar for v in volta):
            left = _sub(node, "barline", location="left")
            if any(v[0] == bar for v in volta):
                _sub(left, "ending", number=volta[0][2], type="start")
            if "start" in signs:
                _sub(left, "repeat", direction="forward")
        fresh = bar == 0
        key, meter = score.key(bar), score.meter(bar)
        clefs = [s for s in staves if fresh or score.clef(bar, s) != score.clef(bar - 1, s)]
        if fresh or key != score.key(bar - 1) or meter != score.meter(bar - 1) or clefs:
            box = _sub(node, "attributes")
            if fresh:
                _sub(box, "divisions", Q)
            if fresh or key != score.key(bar - 1):
                own = _sub(box, "key")
                _sub(own, "fifths", key[0])
                _sub(own, "mode", "minor" if key[1] else "major")
            if fresh or meter != score.meter(bar - 1):
                own = _sub(box, "time")
                _sub(own, "beats", meter[0])
                _sub(own, "beat-type", meter[1])
            if fresh and grand:
                _sub(box, "staves", 2)
            for s in clefs:
                own = _sub(box, "clef", number=s + 1 if grand else 1)
                sign, line = SHAPES[score.clef(bar, s)]
                _sub(own, "sign", "percussion" if sign == "perc" else sign)
                if sign != "perc":
                    _sub(own, "line", line)
            if fresh and score.drop(staves[0]):
                own = _sub(box, "transpose")
                _sub(own, "chromatic", 0)
                _sub(own, "octave-change", -1)
        _directions(node, score, bar, starts, signs, staves)
        size, wrote = score.size(bar), False
        for staff in staves:
            for voice in range(VOICES):
                items = one.voices[staff, voice]
                if not items:
                    continue
                hush = voice in derive.silent(one.voices, staff)
                if wrote:
                    _sub(_sub(node, "backup"), "duration", size)
                wrote = True
                for n, item in enumerate(items):
                    _note(node, score, bar, starts, items, n, item, staff, voice, slurs, links, hush)
        if signs - {"start"} == {"dbl"} and not any(v[1] == bar for v in volta):
            _sub(_sub(node, "barline", location="right"), "bar-style", "light-light")
        elif signs - {"start"} or any(v[1] == bar for v in volta):
            right = _sub(node, "barline", location="right")
            _sub(right, "bar-style", "light-heavy")
            if any(v[1] == bar for v in volta):
                _sub(right, "ending", number=volta[0][2], type="stop")
            if "end" in signs:
                _sub(right, "repeat", direction="backward")


def _direction(node, offset, staff, place):
    box = _sub(node, "direction", placement=place)
    kind = _sub(box, "direction-type")
    if offset:
        _sub(box, "offset", offset)
    _sub(box, "staff", staff + 1 if staff < 2 else 1)
    return box, kind


def _directions(node, score, bar, starts, signs, staves):
    from ..analysis.score import harmony, musicxml as old
    a, b = starts[bar], starts[bar + 1]
    grand = staves == (0, 1)
    grand = grand or staves[0] == score.staves[0] and 0 not in score.staves
    if bar == 0 and grand:
        box, kind = _direction(node, 0, 0, "above")
        own = _sub(kind, "metronome")
        _sub(own, "beat-unit", "quarter")
        _sub(own, "per-minute", score.bpm)
        _sub(box, "sound", tempo=score.bpm)
    for m in score.marks:
        there = m.staff in staves or m.staff == 0 and grand
        if not a <= m.t < b or not there or m.kind == "lyric":
            continue
        if m.kind == "chord":
            chord = harmony.read(m.text)
            if chord:
                fifths, minor = score.key(bar)
                own = _sub(node, "harmony")
                step, alter = old.spelling.root(chord.root, fifths, minor)
                root = _sub(own, "root")
                _sub(root, "root-step", step)
                if alter:
                    _sub(root, "root-alter", alter)
                _sub(own, "kind", {"": "major", "m": "minor", "7": "dominant", "m7": "minor-seventh", "maj7": "major-seventh",
                                   "dim": "diminished", "dim7": "diminished-seventh", "m7b5": "half-diminished",
                                   "aug": "augmented", "sus4": "suspended-fourth", "sus2": "suspended-second",
                                   "6": "major-sixth", "m6": "minor-sixth", "9": "dominant-ninth"}.get(chord.quality, "major"),
                     text=chord.quality)
                if chord.bass is not None:
                    step, alter = chord.bass_spelled(fifths, minor)
                    low = _sub(own, "bass")
                    _sub(low, "bass-step", step)
                    if alter:
                        _sub(low, "bass-alter", alter)
                if m.t > a:
                    _sub(own, "offset", m.t - a)
            continue
        box, kind = _direction(node, m.t - a, m.staff, "below" if m.kind == "dynam" else "above")
        if m.kind == "section":
            _sub(kind, "rehearsal", m.text)
        elif m.kind == "tempo":
            own = _sub(kind, "metronome")
            _sub(own, "beat-unit", "quarter")
            _sub(own, "per-minute", m.text)
            _sub(box, "sound", tempo=m.text)
        elif m.kind == "dynam" and m.text in DYNAMS:
            _sub(_sub(kind, "dynamics"), m.text)
        else:
            _sub(kind, "words", m.text, font_style="italic")
    for number, s in enumerate(score.spans):
        if s.staff not in staves:
            continue
        for t, edge in ((s.t, "start"), (s.end, "stop")):
            if not (a <= t < b if edge == "start" else a < t <= b):
                continue
            box, kind = _direction(node, t - a, s.staff, "above" if s.kind == "up8" else "below")
            if s.kind in ("cresc", "dim"):
                _sub(kind, "wedge", type={"cresc": "crescendo", "dim": "diminuendo"}[s.kind] if edge == "start" else "stop",
                     number=number % 6 + 1)
            elif s.kind == "pedal":
                _sub(kind, "pedal", type=edge, line="yes")
            else:
                _sub(kind, "octave-shift", type="stop" if edge == "stop" else "down" if s.kind == "up8" else "up", size=8)
    for k in signs & set(JUMPS) if grand else ():
        box, kind = _direction(node, 0 if k in ("segno", "coda") else b - a - 1, 0, "above")
        if k in ("segno", "coda"):
            _sub(kind, k)
            _sub(box, "sound", **{k: k})
        else:
            _sub(kind, "words", JUMPS[k])
            _sub(box, "sound", **({"fine": "yes"} if k == "fine" else {"tocoda": "coda"} if k == "tocoda" else {"dacapo": "yes"} if k.startswith("dc") else {"dalsegno": "segno"}))


def _written(pitches, score, staff):
    """Как пишется: контрабас — октавой выше, чем звучит."""
    return tuple(edit.moved(p, midi=p.midi + 12) for p in pitches) if score.drop(staff) else pitches


def _note(node, score, bar, starts, items, n, item, staff, voice, slurs, links, hush=False):
    x = item.tuplet
    said = item.event and item.part == 0 and voice == 0 and {t: m.text for t, m in score.words(staff).items()}
    length = item.d * x.den // x.num if x else item.d
    event = item.event
    if item.whole:
        length = score.size(bar)
    if event and item.part == 0:
        for k, p in enumerate(_written(event.grace, score, staff)):
            own = _sub(node, "note")
            _sub(own, "grace", slash="yes")
            if k and "gch" in event.arts:
                _sub(own, "chord")
            _pitch(own, p)
            _sub(own, "voice", (staff if staff < 2 else 0) * 4 + voice + 1)
            _sub(own, "type", "eighth")
            _sub(own, "staff", staff + 1 if staff < 2 else 1)
    for k, p in enumerate(_written(event.pitches, score, staff) if event else (None,)):
        own = _sub(node, "note", **({"print_object": "no"} if hush and p is None else {}))
        if p is None:
            _sub(own, "rest", **({"measure": "yes"} if item.whole else {}))
        else:
            if k:
                _sub(own, "chord")
            if score.kind(staff) == "drums":
                box = _sub(own, "unpitched")
                _sub(box, "display-step", p.step)
                _sub(box, "display-octave", p.octave)
            else:
                _pitch(own, p)
        _sub(own, "duration", length)
        came, leaves = links
        begun = event is not None and (item.part > 0 or event.pitches[k].midi in came.get(event.id, ()))
        goes = event is not None and (item.tied or event.pitches[k].midi in leaves.get(event.id, ()))
        if begun:
            _sub(own, "tie", type="stop")
        if goes:
            _sub(own, "tie", type="start")
        _sub(own, "voice", (staff if staff < 2 else 0) * 4 + voice + 1)
        if not item.whole:
            _sub(own, "type", TYPES[item.base])
            for _ in range(item.dots):
                _sub(own, "dot")
        if x:
            box = _sub(own, "time-modification")
            _sub(box, "actual-notes", x.num)
            _sub(box, "normal-notes", x.den)
        if p is not None and score.kind(staff) == "drums" and DRUMS.get(p.place, (0, False))[1]:
            _sub(own, "notehead", "x")
        _sub(own, "staff", staff + 1 if staff < 2 else 1)
        if item.beam and k == 0:
            before = n and items[n - 1].beam == item.beam
            after = n + 1 < len(items) and items[n + 1].beam == item.beam
            _sub(own, "beam", "continue" if before and after else "end" if before else "begin", number=1)
        marks = ET.Element("notations")
        if begun:
            _sub(marks, "tied", type="stop")
        if goes:
            _sub(marks, "tied", type="start")
        if k == 0:
            if x and (n == 0 or items[n - 1].tuplet is not x):
                _sub(marks, "tuplet", type="start")
            if x and (n + 1 == len(items) or items[n + 1].tuplet is not x):
                _sub(marks, "tuplet", type="stop")
            if event and item.part == 0:
                for kind, number in slurs.get(event.id, ()):
                    _sub(marks, "slur", type=kind, number=number)
        if event and item.part == 0:
            if k == 0:
                arts = [a for a in event.arts if a in ARTIC]
                if arts or "breath" in event.arts:
                    box = _sub(marks, "articulations")
                    for a in arts:
                        _sub(box, ARTIC[a])
                    if "breath" in event.arts:
                        _sub(box, "breath-mark")
                arts = [a for a in event.arts if a in ORNAMENT]
                if arts or "trem" in event.arts:
                    box = _sub(marks, "ornaments")
                    for a in arts:
                        _sub(box, ORNAMENT[a])
                    if "trem" in event.arts:
                        _sub(box, "tremolo", 3, type="single")
                if "ferm" in event.arts:
                    _sub(marks, "fermata")
            if "arp" in event.arts:
                _sub(marks, "arpeggiate")
            if p.finger:
                _sub(_sub(marks, "technical"), "fingering", p.finger)
        if len(marks):
            own.append(marks)
        if said and k == 0 and event.t in said:
            before = [said[t] for t in sorted(said) if t < event.t][-1:]
            text, joined = said[event.t], bool(before and before[0].endswith("-"))
            box = _sub(own, "lyric", number=1)
            _sub(box, "syllabic", ("middle" if joined else "begin") if text.endswith("-") else "end" if joined else "single")
            _sub(box, "text", text.removesuffix("-"))


# --- MusicXML внутрь ----------------------------------------------------------------------
def _read(path):
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as box:
            names = [n for n in box.namelist() if n.lower().endswith((".xml", ".musicxml")) and not n.startswith("META-INF")]
            if not names or box.getinfo(names[0]).file_size > 60_000_000:
                raise ValueError("внутри нет нот")
            return box.read(names[0])
    with open(path, "rb") as source:
        return source.read()


def from_musicxml(path, lost=None):
    """Фортепианная партия (или первые две партии) из MusicXML. lost — список, куда сложить то, чему в партитуре
    не нашлось места: (такт, стан, ступень, октава)."""
    lost = [] if lost is None else lost
    source = _read(path)
    if b"<!ENTITY" in source:
        raise ValueError("файл с чужими вставками")
    try:
        root = ET.fromstring(source)
    except ET.ParseError:
        raise ValueError("это не MusicXML") from None
    if root.tag != "score-partwise":
        raise ValueError("понимаю только MusicXML по партиям")
    out = Score(bars=1)
    out.title = (root.findtext("work/work-title") or root.findtext("movement-title") or "").strip() or "Без названия"
    made = {c.get("type", "composer"): (c.text or "").strip() for c in reversed(root.findall("identification/creator"))}
    out.author = made.get("composer", "")
    found = {"words": made.get("lyricist") or made.get("poet"), "arranger": made.get("arranger"),
             "rights": (root.findtext("identification/rights") or "").strip(),
             "subtitle": (root.findtext("movement-title") or "").strip() if root.findtext("work/work-title") else ""}
    if root.find("part/measure/note/grace") is None and (first := _short(root)):
        out.setup["pickup"] = first
    out.credits = {k: v[:120] for k, v in found.items() if v and v != out.title}
    parts = root.findall("part")
    if not parts:
        raise ValueError("в файле нет партий")
    names = {p.get("id"): " ".join(filter(None, (p.findtext("part-name"), p.findtext("part-abbreviation"),
                                                 p.findtext("score-instrument/instrument-name"))))
             for p in root.findall("part-list/score-part")}
    double = next((p for p in parts if p.findtext("measure/attributes/staves") == "2"), None)
    band, rest = [], []
    for p in parts:
        if p is double:
            continue
        taken = [k for k, _ in band]
        key = _part_name(names.get(p.get("id"), ""), taken, p)
        if key is None and (double is not None or len(parts) > 2):     # безымянный стан рядом с роялем или в ансамбле: по нему поют или играют
            key = _guess(p, taken)
        band.append((key, p)) if key else rest.append(p)
    band.sort(key=lambda one: list(PARTS).index(one[0]))
    out.parts = [(key, 1) for key, _ in band]
    main = [(double, None)] if double is not None else [(p, n) for n, p in enumerate(rest[:2])]
    if not main and band:                                      # рояля в файле нет: и здесь его не будет
        out.setup["solo"] = 1
    out.keys, out.meters, tempo = [], [], None
    for n, (part, only) in enumerate([*main, *((p, 2 + k) for k, (_, p) in enumerate(band))]):
        tempo = _part(out, part, only, first=not n, lost=lost) or tempo
    used = [p for p, _ in main] + [p for _, p in band]
    for part in (p for p in parts if not any(p is one for one in used)):
        lost += [(bar, -1, *_name(note)) for bar, m in enumerate(part.findall("measure")) for note in m.findall("note") if note.find("pitch") is not None]
    pickup = out.setup.get("pickup")
    if pickup and not 0 < pickup < out.full(0):
        out.setup.pop("pickup")
    out.keys = out.keys or [(0, 0, False)]
    out.meters = out.meters or [(0, 4, 4)]
    if out.keys[0][0]:
        out.keys.insert(0, (0, 0, False))
    _fuse(out)
    if tempo:
        out.bpm = max(20, min(300, int(round(tempo))))
    edit.tidy(out)
    return out


def _short(root):
    """Длина затакта в тиках или 0. Затакт — первый такт с пометкой implicit или короче размера во всех партиях."""
    sizes, full = [], 0
    for part in root.findall("part"):
        bars = part.findall("measure")
        if len(bars) < 2:
            return 0
        one = bars[0]
        divisions, at, long = float(one.findtext("attributes/divisions") or 1), 0, 0
        if one.find("attributes/time/beats") is not None:
            full = sum(int(x) for x in one.findtext("attributes/time/beats").split("+")) * WHOLE // int(one.findtext("attributes/time/beat-type"))
        for node in one:
            if node.tag in ("note", "forward", "backup") and node.find("chord") is None:
                at += _ticks(node, divisions) * (-1 if node.tag == "backup" else 1)
                long = max(long, at)
        sizes.append(long)
    size = max(sizes, default=0)
    return size if 0 < size < full else 0


def _low(part):
    """Скрипичный ключ с восьмёркой внизу: поёт мужчина."""
    return part.findtext("measure/attributes/clef/clef-octave-change") == "-1"


def _guess(part, taken):
    """Чем может быть партия без понятного имени: есть слова — голос, нет — струнная по ключу."""
    if part.find("measure/note/unpitched") is not None:
        ways = ("drums",)
    elif part.find("measure/note/lyric") is not None or _low(part):
        ways = ("man", "man2") if _low(part) else ("bassvoice",) if part.findtext("measure/attributes/clef/sign") == "F" else ("voice", "voice2", "soprano", "alto")
    else:
        ways = {"C": ("viola",), "F": ("cello", "bass")}.get(part.findtext("measure/attributes/clef/sign"), ("violin1", "violin2", "flute"))
    return next((k for k in ways if k not in taken), None)


def _part_name(name, taken, part=None):
    """Имя партии из файла → ключ партии или None."""
    line = name.lower()
    has = lambda *words: any(w in line for w in words)
    if part is not None and (part.find("measure/note/unpitched") is not None or has("drum", "percussion", "ударн", "барабан")):
        key = "drums"
    elif has("bass guitar", "electric bass", "e-bass", "бас-гитара", "бас гитара"):
        key = "bassguitar"
    elif has("guitar", "гитар"):
        key = "guitar"
    elif has("flute", "флейт"):
        key = "flute"
    elif has("soprano", "сопрано"):
        key = "soprano"
    elif has("tenor", "тенор") and not has("sax"):
        key = "tenor"
    elif has("voice", "vocal", "голос", "вокал", "solo"):
        key = next((k for k in (("man", "man2") if part is not None and _low(part) else ("voice", "voice2")) if k not in taken), "voice")
    elif has("альты", "alto ", "choir alto") and not has("sax", "clef"):
        key = "alto"
    elif has("басы", "bass voice", "baritone"):
        key = "bassvoice"
    else:
        return _bowed_name(name, taken)
    return None if key in taken else key


def _bowed_name(name, taken):
    """Имя партии из файла → струнная партия или None."""
    name = name.lower()
    has = lambda *words: any(w in name for w in words)
    if has("guitar", "гитар", "electric", "bass drum", "voice", "голос", "clarinet", "кларнет", "sax", "flute", "флейт", "trombone"):
        return None
    if has("contrabass", "double bass", "контрабас", "kontrabass", "string bass", "кб."):
        key = "bass"
    elif has("cello", "виолонч", "влч"):
        key = "cello"
    elif has("viola", "альт", "bratsche"):
        key = "viola"
    elif has("violin", "скрип", "geige", "скр."):
        key = "violin2" if has(" ii", "violin 2", "violins 2", "вторые", "скрипка 2") or "violin1" in taken else "violin1"
    else:
        return None
    return None if key in taken else key


def _part(out, part, only, first, lost):
    divisions, start, tempo = 1, 0, None
    waiting, slurs, open_spans, tuplets, clefs = {}, {}, {}, {}, {0: "G", 1: "F"}
    measures = part.findall("measure")
    if first:
        out.bars = len(measures)
    voices = {}
    for bar, measure in enumerate(measures):
        at, last, longest, said, exact = start, start, start, [], float(start)
        for node in measure:
            if node.tag == "attributes":
                divisions = float(node.findtext("divisions") or divisions)
                if first and node.find("key/fifths") is not None:
                    key = (max(-6, min(6, int(node.findtext("key/fifths")))), node.findtext("key/mode") == "minor")
                    if not out.keys or out.keys[-1][1:] != key:
                        out.keys.append((bar, *key))
                if first and node.find("time/beats") is not None:
                    beats = sum(int(x) for x in node.findtext("time/beats").split("+"))
                    meter = (beats, int(node.findtext("time/beat-type")))
                    if not out.meters or out.meters[-1][1:] != meter:
                        out.meters.append((bar, *meter))
                for clef in node.findall("clef"):
                    staff = only if only is not None else int(clef.get("number", 1)) - 1
                    sign = clef.findtext("sign")
                    sign = {"C": f"C{clef.findtext('line') or 3}", "percussion": "P"}.get(sign, sign)
                    # ключ посреди такта мы не ставим: во второй половине он уже для следующего
                    here = bar + (at - start > .55 * score_size(out, bar) and bar + 1 < len(measures))
                    if sign in SHAPES and staff in out.staves and out_clef(out, here, staff) != sign:
                        out.clefs.append((here, staff, sign))
            elif node.tag == "print" and first and bar and "yes" in (node.get("new-system"), node.get("new-page")):
                out.breaks.append((bar, "page" if node.get("new-page") == "yes" else "line"))
            elif node.tag == "backup":
                exact -= _long(node, divisions)
                at = round(exact)
            elif node.tag == "forward":
                exact += _long(node, divisions)
                at = round(exact)
            elif node.tag == "barline":
                repeat, ending = node.find("repeat"), node.find("ending")
                if first and repeat is not None:
                    out.repeats.append((bar, "start" if repeat.get("direction") == "forward" else "end"))
                elif first and node.findtext("bar-style") == "light-light" and node.get("location", "right") == "right":
                    out.repeats.append((bar, "dbl"))
                if first and ending is not None:
                    digits = "".join(c for c in (ending.get("number") or "").split(",")[0] if c.isdigit())
                    number = int(digits or 1)
                    if ending.get("type") == "start":
                        waiting["volta"] = (bar, number)
                    elif "volta" in waiting:
                        a, number = waiting.pop("volta")
                        out.voltas.append((a, bar, number))
            elif node.tag == "harmony" and node.find("root/root-step") is not None:
                out.marks.append(Mark(at + _offset(node, divisions), "chord", _chord(node)))
            elif node.tag == "direction":
                ends = any(x.get("type") == "stop" for x in node.findall("direction-type/*"))
                said.append((at + _offset(node, divisions), not ends, node))
            elif node.tag == "note":
                staff = only if only is not None else int(node.findtext("staff") or 1) - 1
                if node.find("grace") is not None:
                    if node.find("pitch") is not None:
                        own = waiting.setdefault("grace", {}).setdefault((staff, node.findtext("voice") or "1"), [bar, [], 0])
                        own[1].append(_height(node))
                        own[2] += node.find("chord") is not None
                    continue
                chord = node.find("chord") is not None
                if not chord:                                  # считаем точно: 13 нот вместо 8 в целые тики не ложатся
                    exact += _long(node, divisions)
                    last, at = at, round(exact)
                    longest = max(longest, at)
                d = at - last
                if staff not in out.staves or d <= 0 or node.find("cue") is not None:
                    if node.find("pitch") is not None and node.find("cue") is None:
                        lost.append((bar, staff, *_name(node)))
                    continue
                name = (staff, node.findtext("voice") or "1")
                order = voices.setdefault(staff, [])
                if name not in order:
                    order.append(name)
                voice = min(VOICES - 1, order.index(name))
                if node.find("pitch") is not None or node.find("unpitched") is not None:
                    if not _put(out, node, last, d, staff, voice, chord, waiting, slurs, bar) and node.find("pitch") is not None:
                        lost.append((bar, staff, *_name(node)))
                if not chord:
                    _group(out, node, last, d, staff, voice, tuplets)
        # знаки по времени, а не по порядку в файле: педаль берут у одной руки, а снимают у другой
        for t, _, node in sorted(said, key=lambda one: one[:2]):
            tempo = _heard(out, node, t, bar, only, open_spans, first) or tempo
        full = score_size(out, 0)
        if bar == 0 and not out.setup.get("pickup") and 0 < longest - start < full and len(measures) > 1:      # затакт: сдвигаем к концу первого такта
            by, mine = full - (longest - start), lambda staff: only is None or staff == only
            out.events = [edit.moved(e, t=e.t + by) if mine(e.staff) else e for e in out.events]
            out.tuplets = [edit.moved(x, t=x.t + by) if mine(x.staff) else x for x in out.tuplets]
            if first:
                out.marks = [edit.moved(m, t=m.t + by) for m in out.marks]
        start += out.setup.get("pickup") if bar == 0 and out.setup.get("pickup") else score_size(out, bar)
    move = 12 * int(part.findtext("measure/attributes/transpose/octave-change") or 0)
    if move and only is not None:                              # пишется не там, где звучит: держим то, что звучит
        put = lambda line: tuple(edit.moved(p, midi=p.midi + move) for p in line)
        out.events = [edit.moved(e, pitches=put(e.pitches), grace=put(e.grace), held=tuple(m + move for m in e.held)) if e.staff == only else e for e in out.events]
    return tempo


def score_size(out, bar):
    n, d = next(((n, d) for b, n, d in reversed(out.meters) if b <= bar), (4, 4))
    return n * WHOLE // d


def out_clef(out, bar, staff):
    return next((c for b, s, c in reversed(sorted(out.clefs)) if s == staff and b <= bar), out.first_clef(staff))


def _long(node, divisions):
    return float(node.findtext("duration") or 0) / divisions * Q


def _ticks(node, divisions):
    return int(round(_long(node, divisions)))


def _offset(node, divisions):
    return max(0, int(round(float(node.findtext("offset") or 0) / divisions * Q)))


def _height(node):
    if node.find("unpitched") is not None:
        step, octave = node.findtext("unpitched/display-step") or "C", int(node.findtext("unpitched/display-octave") or 5)
        return at_place(octave * 7 + "CDEFGAB".index(step), 0)
    step = node.findtext("pitch/step")
    alter = int(float(node.findtext("pitch/alter") or 0))
    octave = int(node.findtext("pitch/octave"))
    finger = node.findtext("notations/technical/fingering") or ""
    midi = (octave + 1) * 12 + {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}[step] + alter
    return Pitch(midi, step, max(-2, min(2, alter)), int(finger) if finger.isdigit() and int(finger) < 6 else 0)


def _name(node):
    return node.findtext("pitch/step"), int(node.findtext("pitch/octave") or 4)


def _small(waiting, staff, voice, bar):
    """Форшлаги этой ноты: своего голоса, а с прошлого такта — любого голоса того же стана. Мелкие ноты после трели
    стоят перед самой чертой и принадлежат первой ноте следующего такта, но никак не другой руке."""
    ready = waiting.get("grace", {})
    lane = (staff, voice) if (staff, voice) in ready else next((k for k, (was, *_) in ready.items() if k[0] == staff and was < bar), None)
    if not lane:
        return (), ()
    _, small, joined = ready.pop(lane)
    if len(small) > 1 and joined == len(small) - 1:            # все на одном штиле: форшлаг-аккорд
        return tuple(sorted(small, key=lambda p: p.midi)), ("gch",)
    return tuple(small), ()


def _fuse(out):
    """Лига, под которой ничего не меняется, — это просто длинная нота."""
    ties, gone, last = out.ties(), {}, {}
    line = []
    for e in sorted(out.events, key=lambda e: (e.staff, e.voice, e.t)):
        before = last.get((e.staff, e.voice))
        same = before is not None and before.end == e.t and {p.midi for p in before.pitches} == {p.midi for p in e.pitches} == ties.get(e.id)
        if same:
            gone[e.id] = before.id
            line[-1] = before = edit.moved(before, d=before.d + e.d, arts=tuple(dict.fromkeys(before.arts + e.arts)))
        else:
            line.append(edit.moved(e, held=tuple(sorted(ties.get(e.id, ())))))
        last[e.staff, e.voice] = line[-1]
    out.events = sorted(line, key=lambda e: (e.t, e.staff, e.voice))
    out.slurs = [(gone.get(a, a), gone.get(b, b)) for a, b in out.slurs if gone.get(a, a) != gone.get(b, b)]


def _put(out, node, t, d, staff, voice, chord, waiting, slurs, bar=0):
    """Нота на своё место; False — места ей не нашлось."""
    pitch = _height(node)
    ties = {x.get("type") for x in node.findall("tie")}
    held = (pitch.midi,) * ("stop" in ties)
    if chord:
        there = next((e for e in reversed(out.events) if e.staff == staff and e.voice == voice and e.t == t), None)
        if there:
            if any(p.midi == pitch.midi for p in there.pitches):
                return True
            edit.swap(out, there, edit.moved(there, pitches=tuple(sorted((*there.pitches, pitch), key=lambda p: p.midi)), held=there.held + held))
            return True
    busy = [e for e in out.events[-80:] if e.staff == staff and e.t < t + d and e.end > t]
    if any(e.voice == voice for e in busy):                   # третий голос: пробуем туда, где его ноты никому не мешают
        same = next((e for e in busy if e.t == t and e.d == d), None)
        if same:
            if all(p.midi != pitch.midi for p in same.pitches):
                edit.swap(out, same, edit.moved(same, pitches=tuple(sorted((*same.pitches, pitch), key=lambda p: p.midi)), held=same.held + held))
            return True
        free = [v for v in range(VOICES) if all(e.voice != v for e in busy)]
        if not free or node.find("notations/tuplet") is not None or node.find("time-modification") is not None:
            return False
        voice = free[0]
    arts = []
    marks = node.find("notations")
    if marks is not None:
        known = {v: k for k, v in {**ARTIC, **ORNAMENT}.items()}
        arts = [known[x.tag] for box in ("articulations", "ornaments") for x in marks.findall(box + "/*") if x.tag in known]
        arts += ["breath"] * (marks.find("articulations/breath-mark") is not None) + ["trem"] * (marks.find("ornaments/tremolo") is not None)
        arts += ["ferm"] * (marks.find("fermata") is not None) + ["arp"] * (marks.find("arpeggiate") is not None)
    small, joined = _small(waiting, staff, node.findtext("voice") or "1", bar)
    event = Event(out.fresh(), t, d, staff, voice, (pitch,), 0.0, tuple(dict.fromkeys((*arts, *joined))), small, held)
    out.events.append(event)
    word = node.find("lyric")
    if word is not None and (staff == out.sung or out.kind(staff) in SUNG) and voice == 0 and (word.findtext("text") or "").strip():
        out.marks.append(Mark(t, "lyric", word.findtext("text").strip()[:23] + ("-" if word.findtext("syllabic") in ("begin", "middle") else ""), staff))
    for s in marks.findall("slur") if marks is not None else ():
        name = (staff, s.get("number", "1"))
        if s.get("type") == "start":
            slurs[name] = event.id
        elif s.get("type") == "stop" and name in slurs:
            first = slurs.pop(name)
            if first != event.id:
                out.slurs.append((first, event.id))
    return True


def _group(out, node, t, d, staff, voice, tuplets):
    """Многоль: где началась и где кончилась. Пометки начала и конца бывают не у всех программ."""
    lane, marks = (staff, voice), node.find("notations")
    change = node.find("time-modification")
    if change is not None:
        num, den = int(change.findtext("actual-notes")), int(change.findtext("normal-notes"))
        group = tuplets.setdefault(lane, [t, 0, num, den])
        if group[2:] != [num, den]:
            tuplets.pop(lane)
            return
        kind = {x.get("type") for x in marks.findall("tuplet")} if marks is not None else set()
        if "start" in kind:
            group[0] = t
        span = t + d - group[0]
        base = span * num // den
        simple = any(base == den * (WHOLE >> k) * num // den or span == den * (WHOLE >> k) for k in range(7))
        if "stop" in kind or not kind and simple and span >= den * d * num // den * den // num:
            if "stop" in kind or simple:
                out.tuplets.append(Tuplet(group[0], span, staff, voice, num, den))
                tuplets.pop(lane)
    else:
        tuplets.pop(lane, None)


def _chord(node):
    step, alter = node.findtext("root/root-step"), int(float(node.findtext("root/root-alter") or 0))
    kind = node.find("kind")
    names = {"major": "", "minor": "m", "dominant": "7", "minor-seventh": "m7", "major-seventh": "maj7", "diminished": "dim",
             "diminished-seventh": "dim7", "half-diminished": "m7b5", "augmented": "aug", "suspended-fourth": "sus4",
             "suspended-second": "sus2", "major-sixth": "6", "minor-sixth": "m6", "dominant-ninth": "9"}
    out = step + "#" * max(0, alter) + "b" * max(0, -alter) + names.get((kind.text or "").strip() if kind is not None else "", "")
    if node.find("bass/bass-step") is not None:
        alter = int(float(node.findtext("bass/bass-alter") or 0))
        out += "/" + node.findtext("bass/bass-step") + "#" * max(0, alter) + "b" * max(0, -alter)
    return out


def _say(out, mark, first):
    """Знак на листе один раз: в партитуре темп и разделы повторены у каждой партии."""
    if (first or mark.kind != "section") and mark not in out.marks:
        out.marks.append(mark)


def _heard(out, node, t, bar, only, open_spans, first):
    staff = only if only is not None else int(node.findtext("staff") or 1) - 1
    tempo = node.find("sound").get("tempo") if node.find("sound") is not None else None
    for box in node.findall("direction-type"):
        for x in box:
            if x.tag == "dynamics" and len(x) and x[0].tag in DYNAMS:
                _say(out, Mark(t, "dynam", x[0].tag, staff if staff > 1 else 0), first)
            elif x.tag == "rehearsal" and x.text:
                _say(out, Mark(t, "section", x.text.strip()), first)
            elif x.tag == "words" and (x.text or "").strip():
                line = x.text.strip()
                jump = next((k for k, v in JUMPS.items() if v.lower() == line.lower()), None)
                if jump and first:
                    out.repeats.append((bar, jump))
                elif not jump:
                    soft = line.lower().startswith(("cresc", "dim", "decresc"))
                    _say(out, Mark(t, "dynam" if soft else "words", line, staff if staff > 1 else 0), first)
            elif x.tag in ("segno", "coda") and first:
                out.repeats.append((bar, x.tag))
            elif x.tag == "metronome":
                value = (x.findtext("per-minute") or "").strip()
                tempo = tempo or (value if value.replace(".", "").isdigit() else None)
            elif x.tag in ("wedge", "pedal", "octave-shift"):
                kind, name = x.get("type"), (x.tag, staff, x.get("number", "1"))
                if name in open_spans and kind in ("stop", "change", "crescendo", "diminuendo", "up", "down"):
                    a, own = open_spans.pop(name)
                    if t > a:
                        out.spans.append(Span(a, t, own, staff if staff > 1 else 1 if own == "pedal" else 0 if own in ("cresc", "dim") else staff))
                own = {"crescendo": "cresc", "diminuendo": "dim", "start": "pedal", "change": "pedal", "down": "up8", "up": "down8"}.get(kind)
                if own and not (x.tag == "octave-shift" and x.get("size", "8") != "8"):
                    open_spans[name] = (t, own)
    if tempo:
        value = float(tempo)
        if t == 0 and first:
            return value
        if first:
            out.marks.append(Mark(t, "tempo", str(int(round(value)))))
    return None
