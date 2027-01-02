"""Словарь названий: распознавание слышит «Вуб» и «Супабейс», а в ролике должно быть VOOB и Supabase.

Строка словаря — правильное написание; после «=» можно перечислить, как его слышит программа:
    Playwright = плейрат, плейврайт"""
import difflib
import re

EDGES = ".,!?…:;–—«»\"'()"
TABLE = str.maketrans({"а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e", "ж": "zh", "з": "z", "и": "i", "й": "i",
                       "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f",
                       "х": "h", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sch", "ъ": "", "ы": "i", "ь": "", "э": "e", "ю": "u", "я": "a"})
DEAF = {"b": "p", "v": "f", "g": "k", "d": "t", "z": "s"}


def key(word):
    """Как слово звучит: латиницей и без разницы в написании."""
    text = re.sub(r"[^a-zа-яё0-9]", "", word.lower())
    latin = not re.search("[а-яё]", text)
    if latin:
        for a, b in (("ph", "f"), ("gh", ""), ("ck", "k"), ("oo", "u"), ("ee", "i"), ("au", "o"), ("q", "k"), ("w", "v"), ("y", "i")):
            text = text.replace(a, b)
        text = re.sub(r"c(?=[eiy])", "s", text).replace("ch", "\0").replace("c", "k").replace("\0", "ch")
        text = re.sub(r"(?<=[^aeiou])e$|(?<=[aeiou][^aeiou])e$", "", text) if len(text) > 3 else text
    text = re.sub(r"(.)\1+", r"\1", text.translate(TABLE))
    return text[:-1] + DEAF[text[-1]] if text and text[-1] in DEAF else text


def _bones(sound):
    return "".join(DEAF.get(c, c) for c in sound if c not in "aeiou")


def parse(text):
    """[(правильно, {звучания}, {как слышит})] из текста словаря."""
    out = []
    for line in text.replace(";", "\n").split("\n"):
        right, _, heard = line.partition("=")
        right = right.strip()
        if right:
            extra = [h.strip() for h in heard.split(",") if h.strip()]
            out.append((right, {key(right), key(right.replace(" ", ""))} - {""}, {key(h) for h in extra} - {""}))
    return out


def _stem(word):
    """Русское слово без падежного окончания: «вуба», «коре» → «вуб», «кор»."""
    low = word.lower()
    if re.fullmatch("[а-яё-]+", low):
        for end in ("ом", "ой", "ов", "а", "е", "у", "ы", "и"):
            if low.endswith(end) and len(low) - len(end) >= 3:
                return low[:-len(end)]
    return ""


def find(word, terms, pair=False):
    """Правильное написание для расслышанного слова или None."""
    sound = key(word)
    if len(sound) < 3:
        return None
    for right, sounds, heard in terms:
        if sound in heard or sound in sounds:
            return right
    stem = _stem(word)
    for right, sounds, _ in terms:
        for want in sounds:
            if stem and not pair and (key(stem) == want or len(want) > 3 and want[-1] in "aeiou" and key(stem + "о")[:-1] == want[:-1]):
                return right
            if min(len(want), len(sound)) >= 4 and want[0] == sound[0]:
                close = difflib.SequenceMatcher(None, sound, want).ratio()
                if close >= (.86 if pair else .8) or not pair and close >= .75 and _bones(sound) == _bones(want):
                    return right
    return None


def _put(token, right):
    old = token.strip(EDGES)
    if not old:
        return token
    head = token[:token.index(old)]
    return head + right + token[len(head) + len(old):]


def apply(words, text):
    """Исправить названия в [[слово, начало, конец]]. Возвращает новый список и число замен.
    «Клод Код» и «Cloud Flur» слышатся двумя словами: пару склеиваем в одно."""
    terms = parse(text)
    if not terms:
        return words, 0
    out, count, n = [], 0, 0
    while n < len(words):
        word, a, b = words[n]
        if n + 1 < len(words) and word[-1:] not in EDGES:
            follow = words[n + 1]
            right = find(word.strip(EDGES) + follow[0].strip(EDGES), [t for t in terms if len(min(t[1], key=len, default="")) >= 6], True)
            if right and follow[1] - b < .4 and not find(word.strip(EDGES), terms):
                tail = follow[0][len(follow[0].rstrip(EDGES)):]
                out.append([right + tail, a, follow[2]])
                count, n = count + 1, n + 2
                continue
        right = find(word.strip(EDGES), terms)
        if right and word.strip(EDGES) != right:
            word, count = _put(word, right), count + 1
        out.append([word, a, b])
        n += 1
    return out, count
