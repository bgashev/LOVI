"""Той ли раскладкой набрано слово. Словари и тройки букв русского, английского и казахского лежат в spell.bin.

Решаем по очереди: настоящее ли слово набрано, настоящее ли получается в другой раскладке, насколько второе чаще первого.
Если словарь не знает ни того ни другого, сравниваем тройки букв. Знаки по краям переводим по клавишам: человек, забывший
переключить язык, жмёт точку там, где она в его языке, и на экране выходит «ghbdtn/»."""
import functools
import json
import lzma
import re
import threading
from pathlib import Path

from .textwork import EN, RU

KK_KEYS = {"2": "ә", "3": "і", "4": "ң", "5": "ғ", "8": "ү", "9": "ұ", "0": "қ", "-": "ө", "=": "һ", "@": "Ә", "#": "І", "$": "Ң", "%": "Ғ", "*": "Ү", "(": "Ұ", ")": "Қ", "_": "Ө", "+": "Һ"}
SPECIAL = "әіңғүұқөһ"
TO_RU, TO_EN = str.maketrans(EN, RU), str.maketrans(RU, EN)
TO_KK = {**TO_RU, **{ord(k): v for k, v in KK_KEYS.items()}}
FROM_KK = {**TO_EN, **{ord(v): k for k, v in KK_KEYS.items()}}
SHAPE = {"ru": re.compile("[а-яё]+(?:-[а-яё]+)*"), "en": re.compile("[a-z]+(?:['-][a-z]+)*'?"), "kk": re.compile("[а-яёәғқңөұүһі]+(?:-[а-яёәғқңөұүһі]+)*")}
# какой знак человек имел в виду, если набрал слово не той раскладкой: по клавише, на которую он нажал
AFTER = {"en": {"/": ".", "?": ",", "&": "?", "^": ":", "$": ";", "@": '"'}, "ru": {"ю": ".", "б": ",", "ж": ";", "Ж": ":", "э": "'", "Э": '"', ",": "?", '"': '"'}}
BEFORE = {"en": {"@": '"', "#": "№"}, "ru": {"Э": '"', "э": "'"}}
KEEP_AFTER, KEEP_BEFORE = "!)…»”.,:;?\"'", "(«“\"—–-*"
NAMES = re.compile(r"[a-z0-9_-]{2,}(\.[a-z0-9_-]+)*\.(com|ru|kz|org|net|io|dev|app|me|рф|info|biz|gov|edu|tv|ai|uk|de|py|js|ts|css|html?|json|xml|txt|md|pdf|docx?|xlsx?|pptx?|jpe?g|png|gif|svg|webp|ico|psd|cdr|eps|tiff?|raw|exe|msi|bat|cmd|ps1|sh|dll|zip|rar|7z|iso|dmg|apk|mp[34]|wav|flac|ogg|mov|avi|mkv|csv|ini|cfg|log|bak|tmp)", re.I)
RARE = 21.0                  # столько «стоит» тройка, которой в языке нет
SURE, FAR = 1.6, 16.0        # незнакомое слово: насколько другая раскладка правдоподобнее и насколько она сама похожа на язык
NEED = {1: 9.0, 2: 4.6, 3: 3.6, 4: 3.0}                             # короткое слово обязано быть частым
MORE = {1: 9.0, 2: 1.6, 3: 1.1, 4: .8}                              # и заметно чаще набранного
UNITS = {"шт", "кг", "км", "см", "мм", "кв", "руб", "тг", "тыс", "млн", "ул", "пр", "гг", "вв", "тв", "рф"}
_data, _lock = {}, threading.Lock()


def data():
    """Словари с диска: 0.2 секунды, один раз за запуск."""
    with _lock:
        if not _data:
            head, *rows = lzma.decompress(Path(__file__).with_name("spell.bin").read_bytes()).decode("utf-8").split("\0")
            made = {"grams": json.loads(head)}
            for lang, body in zip(("ru", "en", "kk"), rows):
                words, last = {}, ""
                for line in body.split("\n")[:-1]:
                    last = last[:ord(line[0]) - 48] + line[1:-1]
                    words[last] = (ord(line[-1]) - 192) / 4
                made[lang] = words
            _data.update(made)
    return _data


@functools.lru_cache(maxsize=4096)
def often(word, lang):
    """Как часто слово встречается: 0 — не знаем, 7 — на каждом шагу. Составное не чаще своей самой редкой части."""
    table = data()[lang]
    found = table.get(word)
    if found:
        return found
    parts = [q for q in re.split(r"['-]", word) if q]
    if len(parts) > 1:
        got = [table.get(q, 0.0) for q in parts]
        return min(got) if all(got) else 0.0
    if lang == "ru" and "ё" in word:
        return table.get(word.replace("ё", "е"), 0.0)
    if lang == "kk" and len(word) > 4:                               # окончаний у казахского слова много: узнаём по основе
        for cut in range(len(word) - 1, 3, -1):
            if word[:cut] in table and odd(word, "kk") < 13.5:
                return 2.6
    return 0.0


@functools.lru_cache(maxsize=4096)
def odd(word, lang):
    """Насколько слово чужое для языка: средняя «цена» тройки букв."""
    table, line = data()["grams"][lang], f"^{word}$"
    return sum(table.get(line[i:i + 3], RARE) for i in range(len(line) - 2)) / max(1, len(line) - 2)


def native(word, lang):
    """Насколько набранное похоже на настоящее слово своего языка. «yes,but» — два настоящих слова."""
    low = word.lower().strip("!?.,:;()\"'«»…-–—")
    if not low or lang == "en" and re.search(r"[\[\]{}<>`~;:]", low + (word[-1:] if word[-1:] in "`~<>" else "")):
        return 0.0
    parts = [q for q in re.split(r"[^a-zа-яёәғқңөұүһі'-]+", low) if q]
    got = [often(q, lang) for q in parts]
    if not got or not all(got):
        return 0.0
    loose = lang == "en" and (word[0] in ";',." or word[-1] in ";'") or len(got) > 1        # с таких знаков английское слово не начинается
    return max(.1, min(got) - (1.6 if loose else 0))


def cuts(word, side, lang):
    """Варианты, где кончается слово и начинаются знаки: [(слово, знаки как надо)]."""
    out, table, keep = [], (AFTER if side > 0 else BEFORE)[lang], KEEP_AFTER if side > 0 else KEEP_BEFORE
    signs = ""
    out.append((word, ""))
    for _ in range(4):
        if len(word) < 2:
            break
        c = word[-1] if side > 0 else word[0]
        if c not in table and c not in keep:
            break
        word = word[:-1] if side > 0 else word[1:]
        c = table.get(c, c)
        signs = c + signs if side > 0 else signs + c
        out.append((word, signs))
    return out


def options(word, lang, kazakh=False):
    """Во что превращается слово в другой раскладке: [(слово, язык, слева, справа, лишних знаков)]."""
    ways = [("en", TO_EN)] if lang == "ru" else [("ru", TO_RU)]
    if kazakh:
        ways = [("en", FROM_KK)] if lang in ("ru", "kk") else [*ways, ("kk", TO_KK)]
    for left, before in cuts(word, -1, "en" if lang == "en" else "ru"):
        for body, after in cuts(left, 1, "en" if lang == "en" else "ru"):
            for other, table in ways:
                made = body.translate(table)
                if SHAPE[other].fullmatch(made.lower()):
                    # «xfcnm.» — это «частью», а не «часть.»: точка на английской раскладке стоит на букве «ю»
                    odd_ones = sum(c in ",.;:" for c in left[len(body):]) if lang == "en" else 0
                    yield made, other, before, after, len(before) + len(after) + 3 * odd_ones, body


def tongue(word):
    """Какой раскладкой набрано: en, ru, kk или пусто, если понять нельзя."""
    low = word.lower()
    latin, special = bool(re.search("[a-z]", low)), any(c in SPECIAL for c in low)
    russian = bool(re.search("[а-яё]", low))
    if latin == (russian or special):
        return "en" if not latin and re.fullmatch(r"""[\[\];',.`{}:"<>~]{1,6}""", word) else ""
    return "en" if latin else "kk" if special else "ru"


def odd_case(word):
    """ПРИвет и iPhone: заглавные внутри слова пишут нарочно, а «пРИВЕТ» — забытый Caps Lock."""
    letters = [c for c in word if c.isalpha()]
    return bool(re.search("[a-zа-яё][A-ZА-ЯЁ]", word)) and not (letters and letters[0].islower() and all(c.isupper() for c in letters[1:]))


def weigh(word, kazakh=False):
    """(исправленное, насколько уверен) или None. Уверенность от нуля."""
    if not 2 <= len(word) <= 40 or re.search(r"https?:|www\.|\\|//|\w@\w", word) or NAMES.fullmatch(word.strip(".,!?;:()\"'")):
        return None
    lang = tongue(word)
    digits = bool(re.search(r"\d", word))
    if not lang or digits and not (kazakh and lang == "en") or odd_case(word) or lang == "kk" and not kazakh:
        return None
    own = max(native(word, lang), native(word, "kk") if lang == "ru" and kazakh else 0.0)
    if lang == "ru" and not own and kazakh is False and often(word.lower().strip("!?.,:;()\"«»"), "kk"):
        own = 2.0                                                      # казахское слово русскими буквами: не трогаем
    best = None
    for made, other, before, after, signs, body in options(word, lang, kazakh):
        low, n = made.lower(), sum(c.isalpha() for c in made)
        if other != "kk" and re.search(r"\d", body) or n < 2:
            continue
        z = often(low, other)
        if z:
            if other == "kk" and not any(c in SPECIAL for c in low) and often(low, "ru"):
                continue                                               # такое же есть в русском: пусть будет русским
            need, more = NEED.get(n, 0), MORE.get(n, .6)
            if made.isupper() and n < 6:                               # DVD, CSS: заглавное короткое — чаще сокращение
                need, more = max(need, 4.4), max(more, 2.4)
            if other == "kk":
                need = 0 if n > 3 else 4.5
            if own >= 3 and len(plain(word)) > 2:
                more = max(more, 2.6)                                  # набрано живое слово: «руку» не станет «here»
            sure = min(z - need, z - own - more - min(signs, 1) * 1.4 if own else 9.0)
            rank = z - signs * .35
        else:
            letters = re.sub(r"[^a-zа-яёәғқңөұүһі]", "", body.lower())
            if n < 5 or own or not letters or body[0] in "-<`" or "'" in low:
                continue
            mine, theirs = odd(letters, lang if lang != "kk" else "kk"), odd(low, other)
            sure = min(mine - theirs - SURE, FAR - theirs)
            rank = -3 + min(2.0, sure * .3) - signs * .3
        if best is None or rank > best[0]:
            best = rank, before + made + after, sure
    return (best[1], best[2]) if best else None


def judge(word, kazakh=False, before=""):
    """Исправленное слово или None. «ghbdtn/» → «привет.» before — слово перед ним: в «5 шт» это штуки, а не «in»."""
    if before[-1:].isdigit() and plain(word) in UNITS:
        return None
    found = weigh(word, kazakh)
    return found[0] if found and found[1] >= 0 else None


def caps(word):
    """«пРИВЕТ» → «Привет»: забыли выключить Caps Lock."""
    core = word.strip(EDGE)
    if len(core) < 4 or not core.isalpha() or not core[0].islower() or not core[1:].isupper():
        return None
    low = core.lower()
    return word.swapcase() if any(often(low, q) >= 2 for q in ("ru", "en", "kk")) else None


def correct(word, kazakh=False, before="", calm=0.0):
    """Всё сразу: раскладка и Caps Lock. (исправленное, выключить ли Caps) или None. calm — сколько уверенности просить сверху."""
    if before[-1:].isdigit() and plain(word) in UNITS:
        return None
    found = weigh(word, kazakh)
    if found and found[1] >= calm:
        made = caps(found[0])
        return made or found[0], bool(made)
    made = caps(word)
    return (made, True) if made else None


ALONE = {"en": dict(zip("zdbcrefjZDBCREFJ", "явискуаоЯВИСКУАО")), "ru": {"ф": "a", "ш": "i", "Ф": "A", "Ш": "I"}}


def lean(word, kazakh=False):
    """Само по себе слово не убедило, но соседнее оказалось из другой раскладки. Правим, если своим языком оно не звучит уверенно."""
    lang = tongue(word)
    if not lang:
        return None
    if len(word) == 1:
        return ALONE["en" if lang == "en" else "ru"].get(word)
    if NAMES.fullmatch(word) or odd_case(word):
        return None
    own = native(word, lang)
    found = weigh(word, kazakh)
    if found is None:
        return None
    clean = re.sub(r"[^\w'-]", "", found[0]).lower()
    z = max(often(clean, q) for q in ("ru", "en", "kk"))
    if z and z >= own - .4 and own < 5.6:
        return found[0]
    return found[0] if not own and found[1] > -2.2 else None


def look_back(trail, word, white=(), kazakh=False):
    """Слова прямо перед исправленным, которые тоже набраны не той раскладкой: [(было, стало)], от дальнего к ближнему."""
    lang, out, wait = tongue(word), [], []
    for was in reversed(trail):
        if not re.search(r"[^\W\d_]", was) and tongue(was) == "":       # числа и тире одинаковы везде: пройдём мимо, если дальше есть что чинить
            wait.insert(0, (was, was))
            continue
        same = tongue(was) == lang or {tongue(was), lang} == {"ru", "kk"}
        made = None if plain(was) in white or not same else judge(was, kazakh) or lean(was, kazakh)
        if not made:
            break
        out = [(was, made), *wait, *out]
        wait = []
    return out


EDGE = " .,!?…:;()\"«»"


def plain(word):
    """Слово для белого списка: без знаков по краям и без разницы в буквах."""
    return word.strip(EDGE).lower()
