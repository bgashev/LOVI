"""Тоника готового разбора: до минор или ми-бемоль мажор.

Работает по уже найденным аккордам и разделам, без звука, поэтому правит и старые сохранённые
разборы: их не приходится слушать заново, а правки человека и дорожка без вокала остаются."""
from . import harmony

EDITION = 2          # сменились правила — сохранённые разборы пересмотрят тонику при открытии
FIRM, SURE, LONG = .34, .6, 16


def _home(value):
    """Тоника минора, общая для пары параллельных: Eb и Cm → 0."""
    from .model import parse
    found = parse(value)
    if not found:
        return None
    return found[0] % 12 if found[1].startswith("m") else (found[0] + 9) % 12


def _ways(result, start, end):
    """Аккорды тактов участка и номера тактов, с которых начинаются разделы."""
    from .rechord import _index
    bars = [b for b in result.get("bars") or [] if start - .05 <= b < end - .05]
    heads = [s[0] for s in result.get("sections") or []]
    ways, starts = [], []
    for n, (a, b) in enumerate(zip(bars, bars[1:] + [end])):
        inside, at = [], a + .15 * (b - a)      # у границы такта аккорд может чуть запоздать
        for item in result["chords"]:
            if item["end"] > at and item["start"] < b - .15 * (b - a):
                index = _index(item["val"])
                if index is not None and (not inside or inside[-1][1] != index):
                    inside.append((len(inside), index))
        ways.append(inside)
        if any(abs(h - a) < .3 * (b - a) for h in heads):
            starts.append(n)
    return ways, starts


def settle(result):
    """Поправить на месте выбор между параллельными тональностями. Проверенное человеком не трогаем."""
    if result.get("tonic") == EDITION:
        return result
    result["tonic"] = EDITION
    groups = []
    for part in result["parts"]:
        home = _home(part["val"])
        if groups and home is not None and groups[-1][0] == home:
            groups[-1][1].append(part)
        else:
            groups.append((home, [part]))
    kept = []
    for home, parts in groups:
        kept += parts if home is None or any(p["st"] == "ok" for p in parts) else _group(result, home, parts)
    result["parts"][:] = kept
    return result


def _group(result, home, parts):
    def lean(a, b):
        ways, starts = _ways(result, a, b)
        return harmony.tonic_lean(ways, starts).get(home, 0.0), len(ways)
    if len(parts) > 1:
        each = [lean(p["start"], p["end"]) for p in parts]
        if all(size >= LONG and abs(value) >= SURE for value, size in each):
            return parts
    value, size = lean(parts[0]["start"], parts[-1]["end"])
    if abs(value) < FIRM:
        return parts
    minor, major = harmony.NAMES[home] + "m", harmony.NAMES[(home + 3) % 12]
    name, other = (minor, major) if value > 0 else (major, minor)
    if len(parts) == 1 and parts[0]["val"] == name and parts[0]["st"] == "sure":
        return parts
    part = parts[0]
    part["end"], part["val"] = parts[-1]["end"], name
    if abs(value) >= SURE and size >= 8:
        part["st"], part["alt"], part["why"] = "sure", [], ""
    else:
        part["st"], part["alt"] = "doubt", [name, other]
        part["why"] = "Параллельные тональности: ноты общие, тоника читается неясно."
    part.pop("orig", None)
    return [part]
