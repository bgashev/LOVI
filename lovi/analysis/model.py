"""Что с разбором делает человек: правит, подтверждает, выгружает. Без Qt."""
import copy
import hashlib
import json
import os
import struct

from . import structure, tonic
from ..theory import meaning
from .harmony import KEYS, NAMES

LISTS = ("parts", "chords", "meters")
STATES = {"sure": "уверенно", "doubt": "под сомнением", "none": "не определить", "ok": "проверено мной"}
FLATS = {"Db": "C#", "D#": "Eb", "Gb": "F#", "G#": "Ab", "A#": "Bb", "H": "B"}
VERSION = 3


def parse(text):
    """«Am7» → (9, "m7"); None, если это не нота."""
    text = (text or "").strip()
    text = text[:1].upper() + text[1:]
    for size in (2, 1):
        root = FLATS.get(text[:size], text[:size])
        if root in NAMES:
            return NAMES.index(root), text[size:]
    return None


def valid(kind, text):
    if kind == "bpm":
        return text.isdigit() and 30 <= int(text) <= 300
    if kind == "meter":
        top, _, bottom = text.partition("/")
        return top.isdigit() and bottom in ("2", "4", "8") and 1 <= int(top) <= 15
    found = parse(text)
    if not found:
        return False
    if kind == "part":
        return found[1] in ("", "m")
    return len(found[1]) <= 8


def tidy(kind, text):
    text = text.strip()
    return text if kind in ("bpm", "meter") else text[:1].upper() + text[1:]


def minor(quality):
    return quality.startswith("m") and not quality.startswith("maj")


def key_title(value):
    found = parse(value)
    return value.rstrip("m") + (" минор" if minor(found[1]) else " мажор") if found else "неясно"


def part_at(result, t):
    return next((p for p in result["parts"] if p["start"] <= t < p["end"]), result["parts"][-1])


def sense(result, chord):
    """Смысл аккорда в его тональности (theory.meaning.Meaning) или None."""
    own = parse(chord["val"])
    key = parse(part_at(result, (chord["start"] + chord["end"]) / 2)["val"])
    if not own or not key:
        return None
    items = result["chords"]
    at = next((n for n, c in enumerate(items) if c is chord), None)
    after = parse(items[at + 1]["val"]) if at is not None and at + 1 < len(items) else None
    quality = own[1].partition("/")[0]
    if quality not in meaning.SHAPES:
        quality = "m" if minor(quality) else ""
    return meaning.explain(own[0] % 12, quality, meaning.Key(key[0] % 12, minor(key[1])),
                           after[0] % 12 if after else None)


def degree(result, chord):
    """(ступень римскими, функция T/S/D) или ("", "")."""
    found = sense(result, chord)
    return (found.roman, found.function) if found else ("", "")


def degree_in(chord, key_value):
    """Ступень аккорда в тональности, если он там свой; иначе ""."""
    own, key = parse(chord), parse(key_value)
    if not own or not key:
        return ""
    low = minor(key[1])
    scale = (0, 2, 3, 5, 7, 8, 10, 11) if low else (0, 2, 4, 5, 7, 9, 11)
    step = (own[0] - key[0]) % 12
    tones = (0, 3, 7) if minor(own[1]) else (0, 3, 6) if own[1].startswith("dim") else (0, 4, 7)
    if any((step + t) % 12 not in scale for t in tones):
        return ""
    roman = ("I", "♭II", "II", "III", "III", "IV", "♯IV", "V", "VI", "VI", "VII", "VII")[step]
    return roman.lower() if minor(own[1]) or own[1].startswith("dim") else roman


def changes(result):
    """Модуляции: [{"at", "from", "to", "step", "how", "part"}]; тишина между ними не мешает."""
    out, last = [], None
    for part in result["parts"]:
        if not parse(part["val"]):
            continue
        if last and last["val"] != part["val"]:
            before = [c for c in result["chords"] if c["start"] < part["start"] - .01]
            chord = before[-1]["val"].split("/")[0] if before else ""
            info = structure.describe(last["val"], part["val"], chord, parse, degree_in)
            out.append({"at": part["start"], "from": last["val"], "to": part["val"],
                        "part": part, **info})
        last = part
    return out


def modulations(result):
    return [(c["part"], f"{key_title(c['from'])} → {key_title(c['to'])} · {c['step']} · {c['how']}")
            for c in changes(result)]


def prepare(result):
    """Запомнить, как было найдено: к этому можно вернуться. Старым разборам заодно поправить тонику."""
    tonic.settle(result)
    for item in markers(result):
        item.setdefault("orig", {k: copy.copy(item[k]) for k in ("start", "end", "val", "st")})
    return result


def markers(result):
    return [result["bpm"], result["a4"]] + [m for name in LISTS for m in result[name]]


def issues(result):
    found = [m for name in LISTS for m in result[name] if m["st"] in ("doubt", "none")]
    return sorted(found, key=lambda m: (m["start"], m["end"]))


def listing(result, item):
    return next((result[name] for name in LISTS if any(m is item for m in result[name])), None)


def move(result, item, t):
    """Передвинуть начало участка (к ближайшей доле) вместе с концом соседа слева."""
    items = listing(result, item)
    i = next((n for n, m in enumerate(items or []) if m is item), 0)
    if not i:
        return False
    marks = [b for b in result["beats"] if items[i - 1]["start"] < b < item["end"]]
    if not marks:
        return False
    t = min(marks, key=lambda b: abs(b - t))
    if t == item["start"]:
        return False
    item["start"] = items[i - 1]["end"] = t
    return True


def nudge(result, item, direction):
    beats = result["beats"]
    side = [b for b in beats if (b - item["start"]) * direction > .01]
    return bool(side) and move(result, item, min(side, key=lambda b: abs(b - item["start"])))


def edit(item, value):
    item["val"], item["st"] = tidy(item["kind"], value), "ok"


def revert(result, item):
    orig = item["orig"]
    if item["start"] != orig["start"]:
        move(result, item, orig["start"])
    item["val"], item["st"] = orig["val"], orig["st"]


def stamp(t):
    return f"{int(t // 60)}:{t % 60:04.1f}"


def report(result, name):
    lines = [f"LOVI Studio · Анализ звука", f"{name} · {stamp(result['duration'])}", ""]
    bpm, a4 = result["bpm"], result["a4"]
    lufs = "тишина" if result["lufs"] is None else f"{result['lufs']} LUFS"
    lines += [f"Темп {bpm['val']} BPM [{STATES[bpm['st']]}]",
              f"Строй A4 {a4['val']} Гц [{STATES[a4['st']]}]",
              f"Громкость {lufs} · true peak {result['peak']} dBTP · клиппинг: "
              + (", ".join(stamp(t) for t in result["clips"][:20]) or "нет"),
              f"Стерео: корреляция {result['corr']}", "", "ТОНАЛЬНОСТИ"]
    lines += [f"{stamp(p['start'])}–{stamp(p['end'])}  {key_title(p['val'])} [{STATES[p['st']]}]"
              for p in result["parts"]]
    lines += ["", "МОДУЛЯЦИИ"]
    lines += [f"{stamp(p['start'])}  {text}" for p, text in modulations(result)] or ["нет"]
    lines += ["", "ОТКЛОНЕНИЯ (тональность не меняется)"]
    lines += [f"{stamp(d['start'])}  в {key_title(d['val'])}" + (f" ({d['via']})" if d["via"] else "")
              for d in result.get("devs", [])] or ["нет"]
    lines += ["", "РАЗДЕЛЫ (по повторам, названия приблизительные)"]
    lines += [f"{stamp(a)}–{stamp(b)}  {name}" for a, b, name, _ in result.get("sections", [])] or ["—"]
    lines += ["", "РАЗМЕР"]
    lines += [f"{stamp(m['start'])}  {m['val']} [{STATES[m['st']]}]" for m in result["meters"]]
    lines += ["", "АККОРДЫ"]
    for c in result["chords"]:
        roman, function = degree(result, c)
        flag = " ?" if c["st"] == "doubt" else " ✓" if c["st"] == "ok" else ""
        lines.append(f"{stamp(c['start'])}  {c['val']}{flag}" + (f"  {roman} · {function}" if roman else ""))
    lines += ["", "СТОИТ ПРОВЕРИТЬ"]
    lines += [f"{stamp(m['start'])}  {m['val']}: {m['why']}" for m in issues(result)] or ["нечего"]
    return "\n".join(lines) + "\n"


def _length(n):
    out = [n & 127]
    while n > 127:
        n >>= 7
        out.append(n & 127 | 128)
    return bytes(out[::-1])


def midi(result):
    """MIDI-файл: карта темпа по долям, размеры, тональности и маркеры. Время в DAW совпадает."""
    ppq = 480
    beats = list(result["beats"]) + [result["duration"]]
    if beats[0] > .02:
        beats.insert(0, 0.0)

    def tick(t):
        for i in range(len(beats) - 1):
            if t < beats[i + 1] or i == len(beats) - 2:
                return max(0, round((i + (t - beats[i]) / (beats[i + 1] - beats[i])) * ppq))
        return 0

    events = []

    def meta(at, kind, data, order):
        events.append((at, order, bytes([255, kind]) + _length(len(data)) + data))

    for i, (a, b) in enumerate(zip(beats, beats[1:])):
        meta(i * ppq, 0x51, min(0xFFFFFF, max(1, round((b - a) * 1e6))).to_bytes(3, "big"), 0)
    for m in result["meters"]:
        if "/" in m["val"]:
            top, bottom = (int(v) for v in m["val"].split("/"))
            meta(tick(m["start"]), 0x58, bytes([top, bottom.bit_length() - 1, 24, 8]), 1)
    sharps = {0: 0, 7: 1, 2: 2, 9: 3, 4: 4, 11: 5, 6: 6, 1: -5, 8: -4, 3: -3, 10: -2, 5: -1}
    for p in result["parts"]:
        found = parse(p["val"])
        if found:
            low = minor(found[1])
            count = sharps[(found[0] + 3) % 12 if low else found[0]]
            meta(tick(p["start"]), 0x59, struct.pack("bB", count, int(low)), 2)
        text = f"== {p['val']}" + (" ?" if p["st"] == "doubt" else "")
        meta(tick(p["start"]), 0x06, text.encode(), 3)
    for c in result["chords"]:
        text = c["val"] + (" ?" if c["st"] == "doubt" else "")
        meta(tick(c["start"]), 0x06, text.encode(), 4)
    body, last = bytearray(), 0
    for at, _, data in sorted(events, key=lambda e: e[:2]):
        body += _length(at - last) + data
        last = at
    body += b"\x00\xff\x2f\x00"
    return b"MThd" + struct.pack(">IHHH", 6, 0, 1, ppq) + b"MTrk" + struct.pack(">I", len(body)) + bytes(body)


def session(folder, path):
    """Где лежит сохранённый разбор этого файла (по пути, весу и времени)."""
    info = os.stat(path)
    key = f"{os.path.abspath(path)}|{info.st_size}|{int(info.st_mtime)}|{VERSION}"
    return os.path.join(folder, hashlib.sha1(key.encode()).hexdigest()[:20] + ".json")


def save(target, result):
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target + ".tmp", "w", encoding="utf-8") as out:
        json.dump(result, out, ensure_ascii=False)
    os.replace(target + ".tmp", target)


def load(target):
    try:
        with open(target, encoding="utf-8") as source:
            result = json.load(source)
        return result if all(name in result for name in LISTS + ("bpm", "a4", "beats")) else None
    except (OSError, ValueError):
        return None


def sheet(result, name):
    """Лист аккордов: разделы, по четыре такта в строке, модуляции отдельной строкой."""
    bars = list(result["bars"]) + [result["duration"]]
    lines = [f"{name}", f"{result['bpm']['val']} BPM · {result.get('size', 4)}/4", ""]
    moves = changes(result)
    for a, b, title, _ in result.get("sections", []) or [(0, result["duration"], "Весь трек", "A")]:
        lines.append(f"[{title}]  {key_title(part_at(result, a + .1)['val'])}")
        cells = []
        for start, end in zip(bars, bars[1:]):
            if not a - .2 <= start < b - .2:
                continue
            for move in moves:
                if start - .2 <= move["at"] < end - .2:
                    cells.append(f"→ {key_title(move['to'])} ({move['step'].split(' · ')[0]})")
            inside = []
            for c in result["chords"]:
                # аккорд входит в такт, если занимает в нём заметную часть
                if min(end, c["end"]) - max(start, c["start"]) > (end - start) * .2:
                    inside.append(c["val"] + ("?" if c["st"] == "doubt" else ""))
            cells.append("| " + "  ".join(inside or ["%"]))
        row = []
        for cell in cells:
            if cell.startswith("→"):
                if row:
                    lines.append("  ".join(row) + " |")
                    row = []
                lines.append(cell)
                continue
            row.append(f"{cell:<12}")
            if len(row) == 4:
                lines.append("".join(row) + "|")
                row = []
        if row:
            lines.append("".join(row) + "|")
        lines.append("")
    return "\n".join(lines)
