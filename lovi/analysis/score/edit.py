"""Правка услышанных нот: выше, ниже, короче, длиннее, другая рука, убрать. Без Qt.

Правится не картинка, а сама услышанная нота, поэтому лист, звук, MIDI и аккорды остаются согласны."""
KINDS = ("up", "down", "longer", "shorter", "hand", "drop")


def find(heard, origin):
    part, start, midi = origin
    return next((n for n in heard.get(part, []) if n[0] == start and int(n[2]) == int(midi)), None)


def apply(heard, origin, kind, hand=0, beat=.5, length=None):
    """Изменить ноту в heard на месте. hand — где она сейчас (0 левая, 1 правая), length — сколько секунд
    она занимает на листе. Возвращает новый origin; None — ноты больше нет или менять нечего."""
    note = find(heard, origin)
    if note is None:
        return None
    part, start, midi = origin
    moved = heard.setdefault("hands", {})
    key = f"{start}|{midi}"
    if kind == "drop":
        heard[part].remove(note)
        moved.pop(key, None)
        return None
    if kind in ("up", "down"):
        fresh = int(midi) + (1 if kind == "up" else -1)
        if not 21 <= fresh <= 108 or any(n[0] == start and int(n[2]) == fresh for n in heard[part]):
            return origin
        note[2] = fresh
        moved[f"{start}|{fresh}"] = moved.pop(key, hand)      # высота изменилась, рука та же
        return [part, start, fresh]
    if kind == "hand":
        moved[key] = 1 - hand
        return origin
    now = length if length else note[1] - start
    note[1] = round(start + min(max(now * (2 if kind == "longer" else .5), beat / 4), beat * 16), 3)
    return origin
