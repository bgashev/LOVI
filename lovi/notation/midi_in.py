"""MIDI → ноты: файл из любой программы или живая игра с клавиатуры. Время садится на сетку, триоли узнаются сами."""
import struct

from . import edit, voices
from .model import LEFT, PARTS, Q, RIGHT, WHOLE, Event, Mark, Score, Tuplet, at_place, spell

SPLIT = 60                   # ниже — левая рука


# --- на сетку --------------------------------------------------------------------------
def quantize(played):
    """[(начало, конец, midi, сила)] в тиках, дробных → [(начало, длина, {midi: сила})], [доли триолями]."""
    beats = {}
    for a, b, midi, loud in played:
        beats.setdefault(int((a + Q / 24) // Q), []).append(a)
    three = set()
    for beat, starts in beats.items():
        inside = [a - beat * Q for a in starts]
        miss = lambda step: sum(abs(x - round(x / step) * step) for x in inside)
        # триоль — только если есть звук на третях, которому на шестнадцатых явно тесно
        if miss(Q / 3) < miss(Q / 4) * .5 and any(Q * .22 < x < Q * .78 and abs(x - Q / 2) > Q * .1 for x in inside):
            three.add(beat)

    def seat(t):
        beat = int((t + Q / 24) // Q)
        step = Q // 3 if beat in three else Q // 4
        return beat * Q + int(round((t - beat * Q) / step)) * step
    out = {}
    for a, b, midi, loud in sorted(played):
        start = max(0, seat(a))
        step = Q // 3 if start // Q in three else Q // 4
        end = max(start + step, seat(b))
        long, exact = b - a, abs((b - a) / step - round((b - a) / step)) < .06
        for nice in (WHOLE, 3 * Q, 2 * Q, Q, Q // 2):              # клавишу отпускают чуть раньше: четверть остаётся четвертью
            if not exact and start // Q not in three and .74 * nice <= long <= 1.1 * nice and start % min(nice, Q) == 0:
                end = start + nice
                break
        out.setdefault((start, end - start), {})[midi] = max(loud, out.get((start, end - start), {}).get(midi, 0))
    return sorted((a, d, some) for (a, d), some in out.items()), sorted(three)


def seated(score, staff, played, at=0, drums=False):
    """Положить сыгранное на стан с места at. Долгие звуки под мелодией уходят во второй голос."""
    rows, three = quantize(played)
    onsets = sorted({a for a, _, _ in rows})
    after = {a: b for a, b in zip(onsets, onsets[1:])}
    chords = {}                                                # (место, голос) → [длина, {midi: сила}]
    busy = 0                                                   # до какого места занят второй голос
    for start in onsets:
        here = [(d, some) for a, d, some in rows if a == start]
        until = after.get(start)
        held = [(d, some) for d, some in here if until is not None and start + d >= until + Q and not drums]
        short = [x for x in here if x not in held]
        if held and busy <= start and start // Q not in three:
            size = max(d for d, _ in held)
            chords[start, 1] = [size, {m: v for _, some in held for m, v in some.items()}]
            busy = start + size
        else:
            short = here
        if short:
            size = max(d for d, _ in short)
            if until is not None:
                size = min(size, until - start)
                if until - start - size <= Q // 4 or drums:    # крошечная дырка перед следующей нотой — это артикуляция
                    size = min(until - start, Q if drums else until - start)
            chords[start, 0] = [size, {m: v for _, some in short for m, v in some.items()}]
    if chords and all(voice for _, voice in chords):           # мелодии не оказалось: всё в первый голос
        chords = {(a, 0): x for (a, _), x in chords.items()}
    if not chords:
        return []
    edit.grow(score, at + max(a + d for (a, _), (d, _) in chords.items()))
    made = []
    tupled = [at + b * Q for b in three if any(a // Q == b and v == 0 for a, v in chords)]
    for (a, voice), (d, some) in sorted(chords.items()):
        t = at + a
        cut = next((x for x in tupled if t < x < t + d), None)
        mine = next((x for x in tupled if x <= t < x + Q), None)
        if voice == 0 and mine is not None:
            d = min(d, mine + Q - t)
        elif voice == 0 and cut is not None:
            d = cut - t
        key = score.key_at(min(t, score.end - 1))
        if drums:
            places = {voices.place_of(m) for m in some}
            pitches = [at_place(p, 0) for p in places]
        else:
            pitches = [spell(m, *key) for m in some if edit.LOW <= m <= edit.HIGH]
        if pitches and d > 0:
            made.append(Event(score.fresh(), t, d, staff, voice, tuple(sorted(pitches, key=lambda p: p.midi)),
                              round(max(some.values()), 2)))
    for voice in (0, 1):
        own = [e for e in made if e.voice == voice]
        if own:
            edit.clear(score, staff, voice, min(e.t for e in own), max(e.end for e in own))
    score.events += made
    score.tuplets += [Tuplet(x, Q, staff, 0) for x in tupled if any(e.voice == 0 and x <= e.t < x + Q for e in made)]
    edit.mend(score)
    edit.tidy(score)
    return made


# --- файл ------------------------------------------------------------------------------
def _tracks(data):
    if data[:4] != b"MThd":
        raise ValueError("это не MIDI")
    size, _, count, division = struct.unpack(">IHHH", data[4:14])
    if division & 0x8000:
        raise ValueError("время записано кадрами видео, такое не читаю")
    at, out = 8 + size, []
    while at + 8 <= len(data) and len(out) < count:
        name, size = data[at:at + 4], struct.unpack(">I", data[at + 4:at + 8])[0]
        if name == b"MTrk":
            out.append(data[at + 8:at + 8 + size])
        at += 8 + size
    return out, division


def _events(body):
    """[(тик, статус, данные)] дорожки."""
    at, now, status = 0, 0, 0

    def number():
        nonlocal at
        value = 0
        while True:
            byte = body[at]
            at += 1
            value = value << 7 | byte & 127
            if byte < 128:
                return value
    try:
        while at < len(body):
            now += number()
            if body[at] & 0x80:
                status = body[at]
                at += 1
            if status == 0xFF:
                kind = body[at]
                at += 1
                size = number()
                yield now, 0xFF00 | kind, body[at:at + size]
                at += size
            elif status in (0xF0, 0xF7):
                at += number()
            else:
                size = 1 if status & 0xF0 in (0xC0, 0xD0) else 2
                yield now, status, body[at:at + size]
                at += size
    except IndexError:                                         # обрезанный файл: берём, что успели
        return


def _part_of(program, channel, taken):
    if channel == 9:
        return "drums"
    for low, high, keys in ((24, 31, ("guitar",)), (32, 39, ("bassguitar",)), (40, 40, ("violin1", "violin2")), (41, 41, ("viola",)),
                            (42, 42, ("cello",)), (43, 43, ("bass",)), (44, 51, ("violin1", "violin2", "viola", "cello")),
                            (52, 54, ("voice", "alto", "tenor", "bassvoice")), (72, 75, ("flute",))):
        if low <= program <= high:
            return next((k for k in keys if k not in taken), keys[-1])
    return ""


def read(path):
    """MIDI-файл → Score."""
    with open(path, "rb") as source:
        tracks, ppq = _tracks(source.read())
    groups, names, tempos, meters, keys, title = {}, {}, [], [], [], ""
    for n, body in enumerate(tracks):
        open_, program = {}, {}
        for t, status, data in _events(body):
            t = t * Q / ppq
            kind, channel = status & 0xF0, status & 0x0F
            if status == 0xFF51 and len(data) == 3:
                tempos.append((t, 6e7 / max(1, int.from_bytes(data, "big"))))
            elif status == 0xFF58 and len(data) >= 2:
                meters.append((t, max(1, data[0]), 2 ** min(5, data[1])))
            elif status == 0xFF59 and len(data) == 2:
                keys.append((t, max(-6, min(6, struct.unpack("b", data[:1])[0])), data[1] == 1))
            elif status == 0xFF03:
                line = data.decode("utf-8", "replace").strip("\0 ")
                names[n] = line
                title = title or (line if n == 0 else "")
            elif status > 0xFF:
                continue
            elif kind == 0xC0 and data:
                program[channel] = data[0]
            elif kind == 0x90 and len(data) == 2 and data[1]:
                open_[channel, data[0]] = t, data[1] / 127
            elif kind in (0x80, 0x90) and len(data) == 2 and (channel, data[0]) in open_:
                a, loud = open_.pop((channel, data[0]))
                groups.setdefault((n, channel, program.get(channel, 0)), []).append((a, max(t, a + Q / 16), data[0], loud))
    if not groups:
        raise ValueError("в файле нет нот")
    out = Score(title=title[:120] or "Без названия", bars=1)
    if tempos:
        out.bpm = max(20, min(300, round(tempos[0][1])))
    out.meters = [(0, *(meters[0][1:] if meters and meters[0][0] < Q and _fair(*meters[0][1:]) else (4, 4)))]
    for t, n, d in meters:
        if t >= Q and _fair(n, d):
            edit.grow(out, int(t))
            bar = out.bar_at(int(t + Q / 8))
            if bar and out.meters[-1][1:] != (n, d):
                out.meters = [m for m in out.meters if m[0] < bar] + [(bar, n, d)]
    out.keys = [(0, 0, False)]
    for t, f, minor in keys:
        edit.grow(out, int(t) + 1)
        bar = out.bar_at(int(t + Q / 8))
        if out.keys[-1][1:] != (f, minor):
            out.keys = [k for k in out.keys if k[0] < bar] + [(bar, f, minor)]
    if len(tempos) < 40:
        last = tempos[0][1] if tempos else 0
        for t, bpm in tempos[1:]:
            if abs(bpm - last) > last * .03:
                out.marks.append(Mark(int(round(t / Q)) * Q, "tempo", str(max(20, min(300, round(bpm))))))
                last = bpm
    parts, grand = {}, []
    for (n, channel, program), played in groups.items():
        key = _part_of(program, channel, parts)
        if key:
            parts.setdefault(key, []).extend(played)
        else:
            grand.append(played)
    out.parts = [(k, 1) for k in PARTS if k in parts]
    if not grand:
        out.setup = {"solo": 1}
    elif len(grand) == 2:                                      # две дорожки рояля — это две руки
        mean = [sum(x[2] for x in g) / len(g) for g in grand]
        high, low = (0, 1) if mean[0] >= mean[1] else (1, 0)
        seated(out, RIGHT, grand[high])
        seated(out, LEFT, grand[low])
    else:
        every = [x for g in grand for x in g]
        for staff, own in hands(every):
            seated(out, staff, own)
    for n, (key, _) in enumerate(out.parts):
        seated(out, 2 + n, parts[key], drums=key == "drums")
    edit.tidy(out)
    return out


def _fair(n, d):
    return 1 <= n <= 24 and d in (1, 2, 4, 8, 16)


def hands(played):
    """Сыгранное одной дорожкой — по рукам: граница ходит за музыкой, а не стоит на «до»."""
    right, left, edge = [], [], SPLIT
    for one in sorted(played):
        near = [x[2] for x in played if abs(x[0] - one[0]) < Q * .06]
        if len(near) > 1 and max(near) - min(near) > 12:       # широкий аккорд: режем в самой большой дырке
            line = sorted(near)
            gap = max(range(len(line) - 1), key=lambda k: line[k + 1] - line[k])
            edge = (line[gap] + line[gap + 1]) / 2 if line[gap + 1] - line[gap] > 5 else SPLIT
        else:
            edge += (SPLIT - edge) * .25
        (right if one[2] >= edge else left).append(one)
    return [(s, x) for s, x in ((RIGHT, right), (LEFT, left)) if x]
