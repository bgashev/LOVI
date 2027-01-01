"""Оформление кусочка сообщения: жирный, курсив, подчёркнутый, зачёркнутый, спойлер и ударение.

Метки — символы из «частной» области Юникода: их не набрать случайно, а в поле ввода они не видны."""
import re
from functools import lru_cache

KINDS = ("bold", "italic", "under", "strike", "spoil")
OPEN = {kind: chr(0xE000 + 2 * n) for n, kind in enumerate(KINDS)}
SHUT = {kind: chr(0xE001 + 2 * n) for n, kind in enumerate(KINDS)}
OPENS = {mark: kind for kind, mark in OPEN.items()}
SHUTS = {mark: kind for kind, mark in SHUT.items()}
TYPED = re.compile(r"\|\|(.+?)\|\|", re.S)       # набранное руками ||скрытое|| тоже спойлер
MARKS = re.compile("[\ue000-\ue009]")
ACCENT = "\u0301"
VOWELS = "аеёиоуыэюяәіөұүaeiouy"


def parse(words):
    """→ (чистый текст, {вид: [(начало, конец)]}, где в чистом тексте каждый символ исходного)."""
    plain, spans = _parse(words)
    return plain, {kind: list(found) for kind, found in spans.items()}     # копия: вызывающие меняют списки


@lru_cache(maxsize=4096)                 # переписка перечитывается на каждое событие — разбираем один раз
def _parse(words):
    words = TYPED.sub(lambda m: OPEN["spoil"] + m.group(1) + SHUT["spoil"], words)
    plain, starts, spans = [], {}, {kind: [] for kind in KINDS}
    for char in words:
        if char in OPENS:
            starts.setdefault(OPENS[char], len(plain))
        elif char in SHUTS:
            begin = starts.pop(SHUTS[char], None)
            if begin is not None and len(plain) > begin:
                spans[SHUTS[char]].append((begin, len(plain)))
        else:
            plain.append(char)
    return "".join(plain), spans


def build(plain, spans):
    """Обратно в строку с метками."""
    out = []
    for n in range(len(plain) + 1):
        out += [SHUT[kind] for kind in KINDS if any(b == n for _, b in spans.get(kind, ()))]
        out += [OPEN[kind] for kind in KINDS if any(a == n for a, _ in spans.get(kind, ()))]
        if n < len(plain):
            out.append(plain[n])
    return "".join(out)


def merge(ranges):
    found = []
    for a, b in sorted(r for r in ranges if r[1] > r[0]):
        if found and a <= found[-1][1]:
            found[-1] = (found[-1][0], max(found[-1][1], b))
        else:
            found.append((a, b))
    return found


def place(raw, n):
    """Место в строке с метками → место в чистом тексте."""
    return n - len(MARKS.findall(raw[:n]))


def covered(raw, start, end, kind):
    plain, spans = parse(raw)
    a, b = place(raw, start), place(raw, end)
    return b > a and any(x <= a and b <= y for x, y in spans[kind])


def toggle(raw, start, end, kind):
    """Включить или снять оформление с выделенного → (строка, начало, конец) выделения."""
    plain, spans = parse(raw)
    a, b = place(raw, start), place(raw, end)
    if b <= a:
        return raw, start, end
    if any(x <= a and b <= y for x, y in spans[kind]):         # уже есть: вырезаем
        spans[kind] = merge([part for x, y in spans[kind] for part in ((x, min(y, a)), (max(x, b), y))])
    else:
        spans[kind] = merge(spans[kind] + [(a, b)])
    return (build(plain, spans), *_select(plain, spans, a, b))


def stress(raw, start, end):
    """Ударение на выделенную букву (в слове — на гласные из выделенного); повторно снимает."""
    plain, spans = parse(raw)
    a, b = place(raw, start), place(raw, end)
    if b <= a:
        return raw, start, end
    picked = [n for n in range(a, b) if plain[n] != ACCENT]
    wanted = picked if len(picked) == 1 else [n for n in picked if plain[n].lower() in VOWELS]
    if not wanted:
        return raw, start, end
    have = [n for n in wanted if plain[n + 1:n + 2] == ACCENT]
    remove = len(have) == len(wanted)
    for n in sorted(have if remove else [n for n in wanted if n not in have], reverse=True):
        at, step = n + 1, -1 if remove else 1
        plain = plain[:at] + plain[at + 1:] if remove else plain[:at] + ACCENT + plain[at:]
        spans = {kind: [(x + step if x > n else x, y + step if y > n else y) for x, y in found]
                 for kind, found in spans.items()}
        b += step
    return (build(plain, spans), *_select(plain, spans, a, b))


def _select(plain, spans, a, b):
    """Где в новой строке лежит кусок чистого текста [a, b)."""
    head = build(plain, spans)
    seen, start, end = 0, None, len(head)
    for n, char in enumerate(head):
        if MARKS.match(char):
            continue
        if seen == a:
            start = n
        seen += 1
        if seen == b:
            end = n + 1
            break
    return (len(head) if start is None else start), end


def bare(words):
    """Без оформления, но со спойлерами: для тех, у кого версия постарше."""
    plain, spans = parse(words)
    for a, b in reversed(spans["spoil"]):
        plain = plain[:a] + "||" + plain[a:b] + "||" + plain[b:]
    return plain


def styled(words):
    return any(found for kind, found in parse(words)[1].items() if kind != "spoil")


def utf16(text, n):
    """Qt считает позиции в UTF-16: эмодзи занимает две."""
    return len(text[:n].encode("utf-16-le")) // 2
