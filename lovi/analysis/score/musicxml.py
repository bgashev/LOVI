"""Score → MusicXML. Знаки альтерации расставляются по правилам такта."""
import xml.etree.ElementTree as ET
from dataclasses import replace

from . import spelling, tempo
from .arrange import BEAT, name

SHARPS, FLATS = "FCGDAEB", "BEADGCF"
TYPES = {16: ("whole", 0), 12: ("half", 1), 8: ("half", 0), 6: ("quarter", 1), 4: ("quarter", 0),
         3: ("eighth", 1), 2: ("eighth", 0), 1: ("16th", 0)}
KINDS = {"": ("major", ""), "m": ("minor", "m"), "7": ("dominant", "7"), "m7": ("minor-seventh", "m7"),
         "maj7": ("major-seventh", "maj7"), "sus4": ("suspended-fourth", "sus4"),
         "sus2": ("suspended-second", "sus2"), "dim": ("diminished", "dim"), "aug": ("augmented", "+"),
         "6": ("major-sixth", "6"), "m6": ("minor-sixth", "m6"), "m7b5": ("half-diminished", "m7♭5"),
         "dim7": ("diminished-seventh", "dim7"), "add9": ("major", "add9"), "9": ("dominant-ninth", "9"),
         "5": ("power", "5")}
# то же в двенадцатых долях удара; True — триольная
FINE = {48: ("whole", 0), 36: ("half", 1), 24: ("half", 0), 18: ("quarter", 1), 12: ("quarter", 0),
        9: ("eighth", 1), 6: ("eighth", 0), 3: ("16th", 0)}
TRIPLET = {8: ("quarter", 0), 4: ("eighth", 0)}
# удар — четверть с точкой (6/8, 9/8, 12/8): в ней те же двенадцать частей
DOTTED = {48: ("whole", 1), 24: ("half", 1), 12: ("quarter", 1), 8: ("quarter", 0), 6: ("eighth", 1),
          4: ("eighth", 0), 2: ("16th", 0)}
SIGN = {-2: "flat-flat", -1: "flat", 0: "natural", 1: "sharp", 2: "double-sharp"}
PER_LINE = {1: 4, 2: 4, 3: 2, 4: 2, 5: 4, 6: 2}


def sub(parent, tag, value=None, **attrs):
    node = ET.SubElement(parent, tag, {k.replace("_", "-"): str(v) for k, v in attrs.items()})
    if value is not None:
        node.text = str(value)
    return node


def key_alter(signs, step):
    if signs > 0 and step in SHARPS[:signs]:
        return 1
    if signs < 0 and step in FLATS[:-signs]:
        return -1
    return 0


def _harmony(measure_node, chord, at, signs, minor):
    node = sub(measure_node, "harmony")
    step, alter = spelling.root(chord.root, signs, minor)
    root = sub(node, "root")
    sub(root, "root-step", step)
    if alter:
        sub(root, "root-alter", alter)
    kind, label = KINDS[chord.quality]
    sub(node, "kind", kind, text=label)
    if chord.bass is not None:
        low_step, low_alter = chord.bass_spelled(signs, minor)
        bass = sub(node, "bass")
        sub(bass, "bass-step", low_step)
        if low_alter:
            sub(bass, "bass-alter", low_alter)
    if at:
        sub(node, "offset", at)
    sub(node, "staff", 1)


def _words(measure_node, text, placement="above", staff=1, offset=0, **style):
    node = sub(measure_node, "direction", placement=placement)
    sub(sub(node, "direction-type"), "words", text, **style)
    if offset:
        sub(node, "offset", offset)
    sub(node, "staff", staff)


def _beams(notes, group, unit=BEAT, compound=False):
    """{номер ноты: begin/continue/end} для восьмых и мельче внутри одной группы долей."""
    out, run = {}, []

    def close():
        if len(run) > 1:
            out[run[0]] = "begin"
            out[run[-1]] = "end"
            for i in run[1:-1]:
                out[i] = "continue"
        run.clear()

    for i, note in enumerate(notes):
        short = note.pitches and (note.length < 8 if compound else
                                  note.length * BEAT <= 3 * unit and not (note.triplet and note.length == 8))
        if run and (not short or note.start // group != notes[run[0]].start // group):
            close()
        if short:
            run.append(i)
    close()
    return out


def _tuplets(notes):
    """{номер ноты: start/stop} — скобки триолей, по одной на удар."""
    out = {}
    for i, note in enumerate(notes):
        if not note.triplet:
            continue
        beat = note.start // 12
        if not any(n.triplet and n.start // 12 == beat for n in notes[:i]):
            out[i] = "start"
        if not any(n.triplet and n.start // 12 == beat for n in notes[i + 1:]):
            out[i] = "stop"
    return out


def _accidentals(lines, signs):
    """{(голос, нота, высота): знак} для одного стана: знак действует до конца такта на все голоса."""
    out, state = {}, {}
    order = sorted((note.start, voice, i) for voice, notes in enumerate(lines) for i, note in enumerate(notes))
    for _, voice, i in order:
        note = lines[voice][i]
        for midi, step, alter in note.pitches:
            spot = (step, spelling.octave(midi, step, alter))
            if state.get(spot, key_alter(signs, step)) != alter and not note.tie_from:
                out[voice, i, midi] = SIGN[alter]
            state[spot] = alter
    return out


def _staff(node, lines, staff, voice, signs, total, unit, compound=False, bar=0):
    """Стан руки: первый голос, а если есть второй — он следом с начала такта."""
    places = [n for n, notes in enumerate(lines) if notes]
    lines = [notes for notes in lines if notes]
    marks = _accidentals(lines, signs)
    for n, notes in enumerate(lines):
        if n:
            sub(sub(node, "backup"), "duration", total)
        shown = {(i, midi): sign for (at, i, midi), sign in marks.items() if at == n}
        stem = ("up", "down")[n] if len(lines) > 1 else ""
        _voice(node, notes, staff, voice + n, shown, total, unit, stem, compound,
               (bar, places[n] * 2 + (staff == 1)))


def _voice(measure_node, notes, staff, voice, shown, total, unit=BEAT, stem="", compound=False, where=(0, 0), called=name):
    four = total == 4 * unit
    beams = _beams(notes, unit * 2 if four and unit == BEAT else unit, unit, compound)
    tuplets = _tuplets(notes)
    for i, note in enumerate(notes):
        kind, dots = (DOTTED if compound else TRIPLET if note.triplet else TYPES if unit == BEAT else FINE)[note.length]
        whole_rest = not note.pitches and note.start == 0 and note.length == total
        for n, (midi, step, alter) in enumerate(note.pitches or [(None, None, None)]):
            node = sub(measure_node, "note", **({"print_object": "no"} if note.hidden else {}),
                       **({"id": called(*where, i, n)} if midi is not None else {}))
            if n:
                sub(node, "chord")
            if midi is None:
                sub(node, "rest", **({"measure": "yes"} if whole_rest else {}))
            else:
                pitch = sub(node, "pitch")
                sub(pitch, "step", step)
                if alter:
                    sub(pitch, "alter", alter)
                sub(pitch, "octave", spelling.octave(midi, step, alter))
            sub(node, "duration", note.length)
            if note.tie_from:
                sub(node, "tie", type="stop")
            if note.tie_to:
                sub(node, "tie", type="start")
            sub(node, "voice", voice)
            if not whole_rest:
                sub(node, "type", kind)
                for _ in range(dots):
                    sub(node, "dot")
                if note.triplet:
                    ratio = sub(node, "time-modification")
                    sub(ratio, "actual-notes", 3)
                    sub(ratio, "normal-notes", 2)
            if midi is not None:
                if (i, midi) in shown:
                    sub(node, "accidental", shown[i, midi])
            if midi is not None and stem and kind != "whole":
                sub(node, "stem", stem)
            sub(node, "staff", staff)
            if n == 0 and i in beams:
                sub(node, "beam", beams[i], number=1)
            marks = []
            if note.tie_from:
                marks.append(("tied", {"type": "stop"}))
            if note.tie_to:
                marks.append(("tied", {"type": "start"}))
            if note.roll and midi is not None and len(note.pitches) > 1:
                marks.append(("arpeggiate", {}))
            if note.fermata and n == 0:
                marks.append(("fermata", {}))
            if n == 0 and i in tuplets:
                marks.append(("tuplet", {"type": tuplets[i]}))
            if marks:
                box = sub(node, "notations")
                for tag, attrs in marks:
                    sub(box, tag, **attrs)


CLEFS = {"G": ("G", 2), "F": ("F", 4), "C3": ("C", 3), "C4": ("C", 4)}


def bowed(bar, spot, index, pitch):
    """Имя ноты струнной партии на листе: b<партия>-<такт>-<место>."""
    return f"b{bar}-{spot}-{index}"


def _section(node, title):
    mark = sub(node, "direction", placement="above")
    sub(sub(mark, "direction-type"), "rehearsal", title)
    sub(mark, "staff", 1)


def _strings(root, part_list, score, breaks, sections):
    """Станы струнных над роялем, каждый в своём ключе."""
    for order, one in enumerate(score.strings):
        code = f"S{order + 1}"
        info = sub(part_list, "score-part", id=code)
        sub(info, "part-name", one.name)
        sub(info, "part-abbreviation", one.short)
        part = sub(root, "part", id=code)
        signs = beats = clef = None
        for index, m in enumerate(score.measures):
            node = sub(part, "measure", number=m.number, **({"implicit": "yes"} if m.pickup else {}))
            if index in breaks:
                sub(node, "print", new_system="yes")
            time = score.size if m.pickup else m.beats
            if index == 0 or m.signs != signs or time != beats or one.clefs[index] != clef:
                box = sub(node, "attributes")
                if index == 0:
                    sub(box, "divisions", score.unit)
                if m.signs != signs:
                    sub(sub(box, "key"), "fifths", m.signs)
                if time != beats:
                    block = sub(box, "time")
                    sub(block, "beats", time)
                    sub(block, "beat-type", 4)
                if one.clefs[index] != clef:
                    sign, line = CLEFS[one.clefs[index]]
                    mark = sub(box, "clef")
                    sub(mark, "sign", sign)
                    sub(mark, "line", line)
                if index == 0 and one.shift:
                    move = sub(box, "transpose")
                    sub(move, "diatonic", 0)
                    sub(move, "chromatic", 0)
                    sub(move, "octave-change", -1)
                signs, beats, clef = m.signs, time, one.clefs[index]
            if order == 0 and index == 0:
                _words(node, f"♩ = {score.bpm}" + ("  swing" if score.swing else ""), font_weight="bold")
            if order == 0 and m.section and sections:
                _section(node, m.section)
            if index in one.words:
                _words(node, one.words[index], "above", 1, font_style="italic")
            if m.dynamic and any(n.pitches for n in one.measures[index]):
                _words(node, m.dynamic, "below", 1, font_style="italic", font_weight="bold")
            notes = one.measures[index]
            if one.shift:
                notes = [replace(n, pitches=[(p[0] + one.shift, *p[1:]) for p in n.pitches]) for n in notes]
            shown = {(i, midi): sign for (_, i, midi), sign in _accidentals([notes], m.signs).items()}
            _voice(node, notes, 1, 1, shown, m.beats * score.unit, score.unit, "", False, (order, index), bowed)
            if index == len(score.measures) - 1:
                sub(sub(node, "barline", location="right"), "bar-style", "light-heavy")


def breaks_of(score, per_line, sections):
    """Такты, с которых начинается новая строка."""
    out, in_line = set(), 0
    for index, m in enumerate(score.measures):
        if index and (in_line >= per_line or (m.section and sections and in_line >= 2)):
            out.add(index)
            in_line = 0
        in_line += 0 if m.pickup else 1
    return out


def write(score, chords=True, sections=True, per_line=0):
    """Строка MusicXML. per_line — тактов в строке (0 — по уровню)."""
    per_line = per_line or PER_LINE[score.level] + (1 if len(score.strings) > 1 else 0) + (len(score.strings) > 3)
    root = ET.Element("score-partwise", version="3.1")
    part_list = sub(root, "part-list")
    breaks = breaks_of(score, per_line, sections)
    if score.strings:
        sub(part_list, "part-group", type="start", number=1)
        sub(part_list[-1], "group-symbol", "bracket")
        sub(part_list[-1], "group-barline", "yes")
        _strings(root, part_list, score, breaks, sections)
        sub(part_list, "part-group", type="stop", number=1)
    info = sub(part_list, "score-part", id="P1")
    sub(info, "part-name", "Фортепиано", **({} if score.strings else {"print_object": "no"}))
    if score.strings:
        sub(info, "part-abbreviation", "Ф-но")
    part = sub(root, "part", id="P1")
    signs = beats = None
    pulse = "♩." if score.compound else "♩"
    for index, m in enumerate(score.measures):
        node = sub(part, "measure", number=m.number, **({"implicit": "yes"} if m.pickup else {}))
        total = m.beats * score.unit
        if index in breaks:
            sub(node, "print", new_system="yes")
        time = score.size if m.pickup else m.beats
        if index == 0 or m.signs != signs or time != beats:
            attributes = sub(node, "attributes")
            if index == 0:
                sub(attributes, "divisions", 8 if score.compound else score.unit)
            if m.signs != signs:
                sub(sub(attributes, "key"), "fifths", m.signs)
            if time != beats:
                block = sub(attributes, "time")
                sub(block, "beats", time * 3 if score.compound else time)
                sub(block, "beat-type", 8 if score.compound else 4)
            if index == 0:
                sub(attributes, "staves", 2)
                for number, (sign, line) in enumerate((("G", 2), ("F", 4)), 1):
                    clef = sub(attributes, "clef", number=number)
                    sub(clef, "sign", sign)
                    sub(clef, "line", line)
            signs, beats = m.signs, time
        if index == 0 and not score.strings:
            _words(node, f"{pulse} = {score.bpm}" + ("  swing" if score.swing else ""), font_weight="bold")
        for beat, kind, value in m.tempo:
            if kind == "tempo" and index:
                _words(node, f"{pulse} = {value}", font_weight="bold", offset=beat * score.unit)
            elif kind != "tempo":
                _words(node, tempo.WORDS[kind], font_style="italic", offset=beat * score.unit)
        if m.section and sections and not score.strings:
            _section(node, m.section)
        if m.dynamic:
            _words(node, m.dynamic, "below", 1, font_style="italic", font_weight="bold")
        if chords:
            for at, chord in m.symbols:
                _harmony(node, chord, at, m.signs, m.minor)
        if index == 0 and score.level == 3:
            _words(node, "педаль менять на каждый аккорд", "below", 2, font_style="italic")
        _staff(node, (m.right, m.right2), 1, 1, m.signs, total, score.unit, score.compound, index)
        sub(sub(node, "backup"), "duration", total)
        _staff(node, (m.left, m.left2), 2, 5, m.signs, total, score.unit, score.compound, index)
        if index == len(score.measures) - 1:
            sub(sub(node, "barline", location="right"), "bar-style", "light-heavy")
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode")
