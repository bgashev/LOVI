"""Той ли раскладкой набрано слово. Словари и тройки букв русского, английского и казахского лежат в spell.bin.

Решаем по очереди: настоящее ли слово набрано, настоящее ли получается в другой раскладке, насколько второе чаще первого.
Если словарь не знает ни того ни другого, сравниваем тройки букв. Знаки по краям переводим по клавишам: человек, забывший
переключить язык, жмёт точку там, где она в его языке, и на экране выходит «ghbdtn/»."""
import bisect
import functools
import json
import lzma
import re
import threading
import zlib
from pathlib import Path

from . import lexicon, slang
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
CODE = re.compile(r"#[0-9a-fA-F]{3,8}[.,;]?|`+[.,;]?")           # цвет «#fff» и кавычки кода — не слова
RARE = 21.0                  # столько «стоит» тройка, которой в языке нет
SURE, FAR = 2.4, 14.5        # незнакомое слово: насколько другая раскладка правдоподобнее и насколько она сама похожа на язык
NEED = {1: 9.0, 2: 4.6, 3: 3.6, 4: 3.0}                             # короткое слово обязано быть частым
MORE = {1: 9.0, 2: 1.6, 3: 1.1, 4: .8}                              # и заметно чаще набранного
UNITS = {"шт", "кг", "км", "см", "мм", "кв", "руб", "тг", "тыс", "млн", "ул", "пр", "гг", "вв", "тв", "рф"}
# короткая латиница, которую пишут нарочно: сокращения, единицы, слова из кода. По буквам она слишком похожа на чужую раскладку
LATIN = set("""vs kb mb gb tb kbps mbps fps ms px pt em rem hz khz mhz ghz db kw kg km cm mm ml lf cr crlf vv nb bp tt cj bv itk deps dev devs dtype btw imho lol omg wtf brb afk gg wp ez thx pls plz np idk tbh fyi asap
diy faq cv hr pr pm qa ui ux id ip pc tv dj mc mr mrs dr jr st rd vol feat ft rmx bpm eq fx vst midi wav mp3 rgb cmyk hex dpi ppi psd cdr tmp src lib libs cfg env sql npm pip git svn ssh ftp vpn dns lan wan usb hdmi ssd hdd cpu gpu ram
bios http https html css js ts jsx tsx json xml yaml api sdk ide cli gui url uri vk yt ig fb tg wa""".split())
_data, _lock = {}, threading.Lock()


def data():
    """Словари с диска: доли секунды, один раз за запуск."""
    with _lock:
        if not _data:
            import numpy as np
            raw = Path(__file__).with_name("spell.bin").read_bytes()
            at = 4 + int.from_bytes(raw[:4], "little")
            head, *rows = lzma.decompress(raw[4:at]).decode("utf-8").split("\0")
            made = {"grams": json.loads(head)}
            for lang, (many, count, size) in zip(("ru", "en", "kk"), made["grams"].pop("known")):      # отпечатки остальных слов
                low, high = np.frombuffer(raw, np.uint8, count, at), np.frombuffer(raw, np.uint8, size - count, at + count)
                made["all " + lang] = many, (np.flatnonzero(np.unpackbits(high))[:count] - np.arange(count) << 8 | low).astype(np.uint32)
                at += size
            for lang, body in zip(("ru", "en", "kk"), rows):
                words, last = {}, ""
                for line in body.split("\n")[:-1]:
                    last = last[:ord(line[0]) - 48] + line[1:-1]
                    words[last] = (ord(line[-1]) - 192) / 4
                made[lang] = words
            _data.update(made)
    return _data


KNOWN = 1.4                  # «частота» слова, которое есть в языке, но встречается редко
QUIET = 2.4                  # ниже этого слово редкое: мешать правке может, а сам повод для неё слабый
SLIP = 3.0                   # насколько частое слово своего языка должно быть чаще чужого редкого, чтобы набранное счесть опечаткой в нём
# что бывает после апострофа. «э» на английской клавиатуре это «'», и без этой проверки «флэшку» превращалась в «ak'ire»
TAILS = {"s", "t", "re", "ve", "ll", "d", "m"}
# словечки из переписки: по частоте они до порога не дотягивают, а набранное латиницей ничего не значит
CHAT = {"cgc": "спс", "rhx": "крч", "kjk": "лол", "byaf": "инфа"}


@functools.lru_cache(maxsize=8192)
def real(word, lang):
    """Есть ли такое слово среди миллионов редких форм. Ошибается раз в четыреста, поэтому сверяемся с тройками букв."""
    if not 4 <= len(word) <= 26:
        return False
    many, marks = data()["all " + lang]
    mark = zlib.crc32(word.encode("utf-8")) * many >> 32
    spot = marks.searchsorted(marks.dtype.type(mark))           # тип как у списка, иначе numpy копирует его весь на каждый вопрос
    return bool(spot < len(marks) and marks[spot] == mark) and odd(word, lang) < 15.5


@functools.lru_cache(maxsize=8192)
def often(word, lang):
    """Как часто слово встречается: 0 — не знаем, 7 — на каждом шагу. Составное не чаще своей самой редкой части."""
    table = data()[lang]
    found = table.get(word)
    if lang == "ru" and word in slang.words():
        return max(found or 0.0, 2.8 if slang.rare(word) else 4.0)       # сленг: в больших словарях его нет
    if lang != "kk" and word in ours(lang):
        return max(found or 0.0, lexicon.HERE)                          # города, имена, бренды, термины
    if found:
        return found
    parts = [q for q in re.split(r"['-]", word) if q]
    if len(parts) > 1 and all(tail in TAILS for piece in word.strip("'").split("-") for tail in piece.split("'")[1:]):
        got = [table.get(q, 0.0) for q in parts]
        return min(got) if all(got) else 0.0
    if lang == "ru" and "ё" in word:
        return table.get(word.replace("ё", "е"), 0.0)
    if lang == "kk" and len(word) > 4:                               # окончаний у казахского слова много: узнаём по основе
        for cut in range(len(word) - 1, 3, -1):
            if word[:cut] in table and odd(word, "kk") < 13.5:
                return 2.6
    return KNOWN if real(word, lang) else 0.0


def ours(lang):
    """Наш словарь: города, имена, бренды, термины."""
    return lexicon.ru() if lang == "ru" else lexicon.en()


def mistyped(word, lang, than):
    """Набрано почти настоящее слово своего языка («htat» → «that»): это опечатка, а не чужая раскладка."""
    low = word.lower()
    if len(low) < 4 or not re.fullmatch("[а-яё]+" if lang == "ru" else "[a-z]+", low):
        return False
    table = data()[lang]
    return any(table.get(made, 0.0) >= max(4.5, than + SLIP) for made in slips(low, lang))


def brand(word):
    """«НщгЕгиу» → «YouTube»: чужие заглавные внутри слова сами не пишутся, но так пишет себя сама марка."""
    core = word.strip(EDGE)
    made = core.translate(TO_EN)
    return word.replace(core, made) if core and made in lexicon.cased() else None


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


def latin(core):
    """Нарочная латиница. «yt» и «vs» в другой раскладке слишком частые слова («не», «мы»): за них решает соседнее слово."""
    low = core.lower().strip("'`-")
    return low in LATIN and often(low.translate(TO_RU), "ru") < 5


def odd_case(word):
    """ПРИвет и iPhone: заглавные внутри слова пишут нарочно, а «пРИВЕТ» — забытый Caps Lock."""
    letters = [c for c in word if c.isalpha()]
    return bool(re.search("[a-zа-яё][A-ZА-ЯЁ]", word)) and not (len(letters) > 2 and letters[0].islower() and all(c.isupper() for c in letters[1:]))


def weigh(word, kazakh=False):
    """(исправленное, насколько уверен) или None. Уверенность от нуля."""
    if not 2 <= len(word) <= 40 or re.search(r"https?:|www\.|\\|//|\w@\w", word) or NAMES.fullmatch(word.strip(".,!?;:()\"'")) or CODE.fullmatch(word):
        return None
    lang = tongue(word)
    digits = bool(re.search(r"\d", word))
    if not lang or digits and not (kazakh and lang == "en") or lang == "kk" and not kazakh:
        return None
    if odd_case(word):
        made = brand(word) if lang == "ru" else None
        return (made, 1.0) if made else None
    core = word.strip(EDGE)
    if lang == "en" and (latin(core) or re.match("--?[A-Za-z]", word)):          # и ключи команд: -v, --help
        return None
    if lang == "ru" and core.lower() in slang.words():
        return None                                                    # «ИИшка», «ща», «пруфы»: так и задумано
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
                if n < 4:
                    need, more = max(need, 5.4), max(more, 3.0)
            if other == "kk":
                need = 0 if n > 3 else 4.5
            if own >= 3 and len(plain(word)) > 2:
                more = max(more, 2.6)                                  # набрано живое слово: «руку» не станет «here»
            sure = min(z - need, z - own - more - min(signs, 1) * 1.4 if own else 9.0)
            rank = z - signs * .35
            weight = data()[other].get(low, 0.0)                       # насколько слово живое в больших текстах
            if other != "kk" and lang != "kk" and weight < QUIET and low not in ours(other):
                if z < QUIET and n < 5 or mistyped(body, lang, weight):
                    continue                                           # редкое слово само правку не вызывает
        else:
            letters = re.sub(r"[^a-zа-яёәғқңөұүһі]", "", body.lower())
            if n < 5 or own or not letters or body[0] in "-<`" or "'" in low or made.isupper() and n < 9:
                continue
            mine, theirs = odd(letters, lang if lang != "kk" else "kk"), odd(low, other)
            sure = min(mine - theirs - SURE - (.9 if made[0].isupper() else .5), FAR - theirs)       # ни там, ни там такого слова нет: нужен запас, а имена ещё строже
            if lang != "kk" and mistyped(body, lang, 1.5):
                continue
            rank = -3 + min(2.0, sure * .3) - signs * .3
        if best is None or rank > best[0]:
            best = rank, before + made + after, sure
    if best and lang == "ru" and re.match("[А-ЯЁ]{2,}[а-яё]", core) and best[0] < 3.4:
        return None                                                    # «СММщик», «ДНКшный»: сокращение с окончанием, а не забытая раскладка
    if best and re.search("[а-яёa-z][А-ЯЁA-Z]", best[1].strip(EDGE)) and not re.search("[а-яёa-z][А-ЯЁA-Z]", core):
        return None                                                    # «,"wdth"» → «бЭцвер"»: заглавная посреди слова сама не появляется
    return (best[1], best[2]) if best else None


def settled(before, word):
    """Перед словом стоит настоящее слово той же раскладки: значит, язык выбран верно и верить догадкам надо меньше."""
    lang = tongue(before) if before else ""
    return bool(lang) and lang == tongue(word) and len(plain(before)) > 2 and native(before, lang) >= 2.4


def judge(word, kazakh=False, before=""):
    """Исправленное слово или None. «ghbdtn/» → «привет.» before — слово перед ним: в «5 шт» это штуки, а не «in»."""
    if before[-1:].isdigit() and plain(word) in UNITS:
        return None
    found = weigh(word, kazakh)
    return found[0] if found and found[1] >= 0 else None


def caps(word):
    """«пРИВЕТ» → «Привет»: забыли выключить Caps Lock."""
    core = word.strip(EDGE)
    if len(core) >= 4 and core.isalpha() and core[:2].isupper() and core[2:].islower():      # «ПРивет»: Shift отпустили поздно
        low = core.lower()
        if any(made.lower() == low for made in lexicon.cased()) or not any(data()[q].get(low, 0.0) >= 3.5 for q in ("ru", "en", "kk")):   # «ИИшка» не трогаем: сленга в этих словарях нет
            return None
        return word.replace(core, core.capitalize())
    if len(core) < 4 or not core.isalpha() or not core[0].islower() or not core[1:].isupper():
        return None
    low = core.lower()
    least = 3.5 if len(core) == 4 else 2                              # «мРНК» — сокращение, а не забытый Caps Lock
    return word.swapcase() if any(often(low, q) >= least for q in ("ru", "en", "kk")) else None


def half(word):
    """«ghbвет», «приdtn» → «привет»: раскладку переключили посреди слова. Правим, только если из двух половин выходит живое слово."""
    core = word.strip(EDGE)
    if len(core) < 4 or not re.fullmatch(r"[A-Za-z\[\];',.`]+[а-яё]+|[А-ЯЁа-яё]+[a-z\[\];',.`]+", core):
        return None
    ways = [(often(made.lower(), lang), made) for lang, made in (("ru", core.translate(TO_RU)), ("en", core.translate(TO_EN))) if SHAPE[lang].fullmatch(made.lower()) and not odd_case(made)]
    z, made = max(ways, default=(0.0, ""))
    return word.replace(core, made) if z >= 2.5 else None


def mend(made):
    """После смены раскладки в слове могла остаться и опечатка: «ghbdnt» → «привте» → «привет»."""
    core = made.strip(EDGE).lower()
    if len(core) < 5 or not core.isalpha() or often(core, tongue(core) or "ru"):
        return made
    return typo(made) or made


def both_wrong(word, kazakh=False):
    """И раскладка не та, и палец промахнулся: ни здесь, ни там такого слова нет, но одна правка даёт частое."""
    core = word.strip(EDGE)
    lang = tongue(core)
    if len(core) < 5 or lang not in ("en", "ru") or odd_case(core) or NAMES.fullmatch(core) or re.search(r"\d", core) or core.lower() in slang.words():
        return None
    if native(core, lang) or real(core.lower(), lang) or typo(core) or lang == "en" and latin(core):
        return None
    other = core.translate(TO_RU if lang == "en" else TO_EN)
    there = "ru" if lang == "en" else "en"
    if not SHAPE[there].fullmatch(other.lower()):
        return None
    fixed = typo(other)
    if not fixed or often(fixed.lower(), there) < 3.5 or odd(core.lower(), lang) - odd(fixed.lower(), there) < SURE:
        return None
    return word.replace(core, fixed)


def correct(word, kazakh=False, before="", calm=0.0):
    """Всё сразу: раскладка и Caps Lock. (исправленное, выключить ли Caps) или None. calm — сколько уверенности просить сверху."""
    if plain(word) in UNITS:                                           # «шт» само по себе не станет «in»; рядом с чужой раскладкой его починит look_back
        return None
    chat = CHAT.get(plain(word))
    if chat and not calm and not settled(before, word) and word.strip(EDGE)[1:].islower():
        core = word.strip(EDGE)
        return word.replace(core, chat.capitalize() if core[0].isupper() else chat), False
    made = half(word)
    if made:
        return made, False
    calm, known = calm + (.9 if settled(before, word) else 0), plain(word) in LATIN and settled(before, word)
    found = None if known else weigh(word, kazakh)
    if found and found[1] >= calm:
        made = caps(found[0])
        return mend(made or found[0]), bool(made)
    if not calm and not known:
        made = both_wrong(word, kazakh)
        if made:
            return made, False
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
    if lang == "ru" and slang.rare(word) and word.lower() in slang.words() and often(word.lower().translate(TO_EN), "en") >= 6:
        return word.translate(TO_EN)                                   # рядом английская фраза: «ща» здесь это «of»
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


# --- опечатки ---------------------------------------------------------------------
ROWS = {"ru": ("ё1234567890-=", "йцукенгшщзхъ", "фывапролджэ", "ячсмитьбю"), "en": ("`1234567890-=", "qwertyuiop[]", "asdfghjkl;'", "zxcvbnm,.")}
LETTERS = {"ru": "абвгдежзийклмнопрстуфхцчшщъыьэюяё", "en": "abcdefghijklmnopqrstuvwxyz"}
# ошибки, которые делают не пальцы, а привычка: по буквам до верного слова далеко
HABIT = dict(pair.split("=") for pair in """вообщем=в общем|вобщем=в общем|вообще-то=вообще-то|ихний=их|ихние=их|прийдется=придется|прийдётся=придётся|прийти́=прийти|придти=прийти|зделать=сделать|зделал=сделал|зделала=сделала|зделаю=сделаю
сдесь=здесь|здраствуйте=здравствуйте|здравствуте=здравствуйте|пожалуста=пожалуйста|пожалуйсто=пожалуйста|пожайлуста=пожалуйста|извените=извините|извени=извини|спосибо=спасибо|превет=привет|спасиба=спасибо
сегодьня=сегодня|сиводня=сегодня|севодня=сегодня|сечас=сейчас|сейчяс=сейчас|завтро=завтра|вчира=вчера|кагда=когда|тагда=тогда|тоесть=то есть|какбудто=как будто|какбы=как бы|потомучто=потому что|потамучто=потому что
немогу=не могу|незнаю=не знаю|нехочу=не хочу|небыло=не было|небудет=не будет|небуду=не буду|нету=нету|всмысле=в смысле|вкурсе=в курсе|впринципе=в принципе|всеравно=все равно|всёравно=всё равно|наврядли=навряд ли|врятли=вряд ли|врядли=вряд ли
агенство=агентство|агенства=агентства|граммотно=грамотно|рассчет=расчет|рассчёт=расчёт|расчитать=рассчитать|расчитываю=рассчитываю|координально=кардинально|кординально=кардинально|конкурентноспособный=конкурентоспособный|компания=компания
девченка=девчонка|девченки=девчонки|попробывать=попробовать|попробывал=попробовал|учавствовать=участвовать|учавствую=участвую|будующий=будущий|будующем=будущем|следущий=следующий|следующе=следующее|чтото=что-то|ктото=кто-то|гдето=где-то|какойто=какой-то|почемуто=почему-то|когданибудь=когда-нибудь|чтонибудь=что-нибудь|изза=из-за|изпод=из-под
програма=программа|програмы=программы|колличество=количество|адресс=адрес|коментарий=комментарий|коментарии=комментарии|комерческий=коммерческий|рекламма=реклама|росписание=расписание|расспродажа=распродажа|скидачный=скидочный|дизаин=дизайн|дезайн=дизайн|макит=макет|оффициальный=официальный|офицальный=официальный|паралельно=параллельно|приемущество=преимущество|симпотичный=симпатичный|сообшение=сообщение|успеть=успеть
ещо=еще|исчо=еще|зделай=сделай|зделали=сделали|зделано=сделано|вобще=вообще|вапще=вообще|вообщим=в общем|кароче=короче|чтоли=что ли|досвидания=до свидания|досвиданья=до свиданья|будте=будьте|нужон=нужен|пришол=пришел|нашол=нашел|ушол=ушел|знаиш=знаешь|непонимаю=не понимаю|неуверен=не уверен|зарание=заранее|придёться=придется|хочеться=хочется|нравиться мне=нравится мне|симпатично=симпатично|musci=music|taht=that|hte=the|adn=and|yuo=you|сдравствуйте=здравствуйте|здраствуй=здравствуй|извеняюсь=извиняюсь|будующее=будущее|будующие=будущие|прецендент=прецедент|инцедент=инцидент|эсклюзивный=эксклюзивный|експерт=эксперт|нащет=насчет|нащёт=насчёт|помоему=по-моему|подчерк=почерк|ксожалению=к сожалению|врядле=вряд ли|серебрянный=серебряный|учереждение=учреждение|вообщемто=в общем-то|симпатишный=симпатичный|переодически=периодически|прийти=прийти
лутше=лучше|щастье=счастье|щитать=считать|карридор=коридор|брошура=брошюра|парашут=парашют|галлерея=галерея|алюминевый=алюминиевый|аппелляция=апелляция|привелегия=привилегия|беспрецендентный=беспрецедентный|подскользнуться=поскользнуться|подскользнулся=поскользнулся|черезчур=чересчур|через-чур=чересчур|вкрадце=вкратце|вряд-ли=вряд ли|итти=идти|жолтый=желтый|чорный=черный|шопот=шепот|симетрия=симметрия|дермантин=дерматин|юристконсульт=юрисконсульт|компроментировать=компрометировать|по-этому=поэтому|изредко=изредка|досихпор=до сих пор|какрас=как раз|тоже-самое=то же самое|неочень=не очень|нетак=не так|непонял=не понял|непоняла=не поняла|несмогу=не смогу|ненадо=не надо|ненужно=не нужно|несмог=не смог|нибыло=не было|симпотично=симпатично|сонце=солнце|извесный=известный|чуство=чувство|чуствовать=чувствовать|интерестный=интересный|интерестно=интересно|проффесия=профессия|проффесиональный=профессиональный|акуратно=аккуратно|оригенал=оригинал|орегинал=оригинал|презентабильный=презентабельный|растановка=расстановка|кореспондент=корреспондент|коректировка=корректировка|трафарэт=трафарет|аранжеровка=аранжировка|анонсс=анонс|теливизор=телевизор|кампозиция=композиция|копозиция=композиция|адназначно=однозначно|definetly=definitely|wether=whether|lenght=length|heigth=height|widht=width|reciept=receipt|calback=callback
teh=the|accomodate=accommodate|acheive=achieve|arguement=argument|calender=calendar|embarass=embarrass|existance=existence|independant=independent|neccessary=necessary|noticable=noticeable|publically=publicly|succesful=successful|succesfull=successful|tounge=tongue|truely=truly|writting=writing|begining=beginning|belive=believe|foriegn=foreign|occassion=occasion|posession=possession|refered=referred|similer=similar|recieve=receive|recieved=received|definately=definitely|seperate=separate|occured=occurred|untill=until|wich=which|becuase=because|beleive=believe|adress=address|tommorow=tomorrow|tommorrow=tomorrow|alot=a lot|goverment=government|enviroment=environment|occurence=occurrence|thier=their|freind=friend|wierd=weird|dont=don't|doesnt=doesn't|cant=can't|wont=won't|didnt=didn't|isnt=isn't|im=I'm|ive=I've""".replace("\n", "|").split("|"))
HABIT.update(pair.split("=") for pair in """банер=баннер|банера=баннера|банеру=баннеру|банеры=баннеры|банеров=баннеров|банером=баннером|пичать=печать|канешно=конечно|конешно=конечно|ищо=еще|скачят=скачают|жолтая=желтая|жолтые=желтые|чорная=черная|чорные=черные|офицально=официально|координальный=кардинальный|естесственно=естественно|естественый=естественный|исскуство=искусство|искуство=искусство|искуственный=искусственный|впоследствие=впоследствии|в следствие=вследствие|из под тишка=исподтишка|напримерр=например|напрмер=например|кстате=кстати|кстить=кстати|вообщемто=в общем-то|сдесть=здесь|потдержка=поддержка|потдержать=поддержать|подержка=поддержка|расчитан=рассчитан|расчитать=рассчитать|расматривать=рассматривать|расказать=рассказать|расказ=рассказ|росказывать=рассказывать|расчет=расчет|оригенальный=оригинальный|интелект=интеллект|колектив=коллектив|колекция=коллекция|кортинка=картинка|кортинки=картинки|апазиция=оппозиция|апелировать=апеллировать|апетит=аппетит|аккуратный=аккуратный|акуратный=аккуратный|балон=баллон|барьбер=барбер|блогадарю=благодарю|вестибуль=вестибюль|галерея=галерея|граматика=грамматика|граммота=грамота|дистрибьютер=дистрибьютор|жостко=жестко|жосткий=жесткий|каталок=каталог|кантакты=контакты|кантент=контент|капирайтер=копирайтер|лагика=логика|манитор=монитор|офсэт=офсет|палиграфия=полиграфия|трафорет=трафарет|фатограф=фотограф|фатография=фотография|teached=taught|definitly=definitely|definatly=definitely|seperately=separately|tommorow's=tomorrow's|neccesary=necessary|necesary=necessary|occurd=occurred|begginer=beginner|calander=calendar|collegue=colleague|comming=coming|commited=committed|concious=conscious|curiousity=curiosity|dissapear=disappear|dissapoint=disappoint|familar=familiar|finaly=finally|foward=forward|gaurd=guard|happend=happened|immediatly=immediately|knowlege=knowledge|liason=liaison|maintainance=maintenance|millenium=millennium|mispell=misspell|paralel=parallel|persistant=persistent|prefered=preferred|priviledge=privilege|realy=really|remeber=remember|responce=response|rythm=rhythm|sucess=success|suprise=surprise|tendancy=tendency|unfortunatly=unfortunately|wierdly=weirdly|agian=again|becasue=because|abotu=about|woudl=would|shoudl=should|coudl=could|liek=like|jsut=just|knwo=know|waht=what|whcih=which|wiht=with""".split("|"))
HABIT = {a: b for a, b in HABIT.items() if a != b and "\u0301" not in a}


@functools.lru_cache(maxsize=2)
def near(lang):
    """Соседние клавиши каждой буквы."""
    at = {c: (x + y * .45, y) for y, row in enumerate(ROWS[lang]) for x, c in enumerate(row)}
    return {a: {b for b, (u, v) in at.items() if b != a and abs(u - x) < 1.2 and abs(v - y) <= 1} for a, (x, y) in at.items()}


VOWELS = {"ru": "аеёиоуыэюя", "en": ""}      # в английском это правило чаще ошибалось
CONFUSED = 1.1               # цена чужой гласной: «дургается», «харошо»


PAIRS = {"ru": {a + b for one, two in zip("бвгджз", "пфктшс") for a, b in ((one, two), (two, one))}, "en": set()}
# безударные гласные, которые пишут на слух: «мошына», «кампаненты»
HEARD = {"о": "а", "а": "о", "е": "и", "и": "еы", "ы": "и", "я": "е", "э": "е"}


def alike(a, b, lang):
    """Буквы, которые путают на слух."""
    return a in VOWELS[lang] and b in VOWELS[lang] or a + b in PAIRS[lang]


def swapped(low, made, lang):
    """Отличаются одной такой буквой."""
    if len(low) != len(made):
        return False
    off = [(a, b) for a, b in zip(low, made) if a != b]
    return len(off) == 1 and alike(*off[0], lang)


def two_heard(low):
    """Две безударные гласные на слух сразу. Только длинное слово и только если подходящее слово одно."""
    if len(low) < 6:
        return None
    least = 4.0 if len(low) == 6 else 3.0
    table, found = data()["ru"], set()
    at = [i for i in range(1, len(low)) if low[i] in HEARD]
    for n, i in enumerate(at):
        for j in at[n + 1:]:
            for a in HEARD[low[i]]:
                for b in HEARD[low[j]]:
                    made = low[:i] + a + low[i + 1:j] + b + low[j + 1:]
                    if table.get(made, 0.0) >= least:
                        found.add(made)
    return found.pop() if len(found) == 1 else None


def slips(word, lang):
    """Куда ведёт одна промашка пальца: {слово: цена}. Дешевле всего поменять местами две буквы или задеть соседнюю клавишу."""
    out, by, n = {}, near(lang), len(word)

    def put(made, price, spot):
        price += .8 if spot == 0 else 0                              # в первой букве ошибаются редко
        if made != word and price < out.get(made, 9):
            out[made] = price
    for i in range(n):
        a, b, rest = word[:i], word[i], word[i + 1:]
        side = set(word[max(0, i - 1):i] + word[i + 1:i + 2])
        put(a + rest, .7 if b in side else .85 if by.get(b, set()) & side else 1.25, i)                   # лишняя буква
        if i + 1 < n:
            put(a + word[i + 1] + b + word[i + 2:], .6, i)
        for c in LETTERS[lang]:
            sound = CONFUSED if alike(b, c, lang) else 1.5     # гласную или пару «звонкая — глухая» путают чаще прочих букв
            put(a + c + rest, .8 if c in by.get(b, ()) else sound, i)
    for i in range(1, n + 1):
        for c in LETTERS[lang]:
            put(word[:i] + c + word[i:], .7 if c == word[i - 1] or word[i:i + 1] == c else 1.05, i)        # пропущенная
    return out


@functools.lru_cache(maxsize=1)
def shaky():
    """Редкие «слова», которых нет в настоящих словарях (tools/layout/shaky.py)."""
    try:
        return frozenset(lzma.decompress(Path(__file__).with_name("shaky.bin").read_bytes()).decode("utf-8").split("\n"))
    except (OSError, lzma.LZMAError):
        return frozenset()


def twice(word, lang):
    """Две промашки в длинном слове: вторая — только перестановка или лишняя буква, а ответ частый и единственный."""
    if len(word) < 6:
        return None
    table, found = data()[lang], set()
    for one in slips(word, lang):
        for i in range(len(one)):
            for made in (one[:i] + one[i + 1:], one[:i] + one[i + 1:i + 2] + one[i:i + 1] + one[i + 2:]):
                if made != word and table.get(made, 0.0) >= 4.5 and made[0] == word[0]:
                    found.add(made)
    ranked = sorted(found, key=lambda w: -table[w])[:2]
    return ranked[0] if ranked and (len(ranked) == 1 or table[ranked[0]] - table[ranked[1]] >= 1.5) else None


# короткие слова, которые можно отлепить: служебные и самые частые. Прочие двухбуквенные куски почти всегда часть слова
GLUE = {"ru": set("не на по за из от до но да то мы вы он ты же ли бы уж ещё еще как так что это где там тут вот все всё уже или для без под над при про чтобы".split()),
        "en": set("the and for you are not but can was this that with from your have".split())}


def unglued(low, lang):
    """Пропущенный пробел: «приветкак» → «привет как». Только когда обе половины частые и разрез один-единственный."""
    if len(low) < 7:
        return None
    table, glue, found = data()[lang], GLUE[lang], []
    for i in range(2, len(low) - 1):
        a, b = low[:i], low[i:]
        if all(part in glue or len(part) >= 4 and often(part, lang) >= (4.0 if len(part) == 4 else 3.0) and part in table for part in (a, b)) and not (a in glue and b in glue):
            found.append((min(table.get(a, 0.0), table.get(b, 0.0)), f"{a} {b}"))
    found.sort(reverse=True)
    return found[0][1] if found and (len(found) == 1 or found[0][0] - found[1][0] >= .8) else None


def dropped(low, made):
    """Пропущена одна буква внутри или в конце: самая частая ошибка быстрой печати, верим ей охотнее."""
    return len(made) == len(low) + 1 and made[0] == low[0]


@functools.lru_cache(maxsize=1)
def stems():
    """Частые русские слова по алфавиту: по их началам редкий падеж отличается от случайного совпадения отпечатков."""
    mine = {w for w in (*ours("ru"), *slang.words()) if len(w) >= 6}       # наши слова во всех падежах: «нейросетями», «дедлайнов»
    return sorted(mine.union(w for w, z in data()["ru"].items() if z >= 2.0 and len(w) >= 6))


def rooted(stem):
    """Есть ли частое слово с таким началом. Список ссылается на слова словаря: памяти это почти не стоит."""
    words = stems()
    at = bisect.bisect_left(words, stem)
    return len(stem) >= 5 and at < len(words) and words[at].startswith(stem)


def mixed_up(low, made):
    """Две соседние буквы местами или буква нажата дважды: явный промах пальца."""
    if made[:1] != low[:1]:
        return False
    if len(made) == len(low):
        off = [i for i, (a, b) in enumerate(zip(low, made)) if a != b]
        return len(off) == 2 and off[1] == off[0] + 1 and low[off[0]] == made[off[1]] and low[off[1]] == made[off[0]]
    return len(made) == len(low) - 1 and any(low[i] == low[i - 1] and low[:i] + low[i + 1:] == made for i in range(1, len(low)))


def rare_form(low):
    """«билбордми» → «билбордами»: такой падеж редок и в частых словах его нет. Берём, только если вариант один."""
    if len(low) < 7:
        return None
    found = {m for m in slips(low, "ru") if (dropped(low, m) or mixed_up(low, m)) and (real(m, "ru") and rooted(m[:-3]) or m in ours("ru") or m in slang.words())}
    return found.pop() if len(found) == 1 else None


def nudged(low):
    """«жоработай» → «доработай»: задета соседняя клавиша в редкой форме, которой нет в частых словах. Только если вариант один."""
    if len(low) < 7 or often(low, "ru") or real(low, "ru"):
        return None
    by, found = near("ru"), set()
    for i, typed in enumerate(low):
        for key in by.get(typed, ()):
            made = low[:i] + key + low[i + 1:]
            if key in LETTERS["ru"] and (real(made, "ru") or often(made, "ru") >= 1.0) and rooted(made[:max(5, len(made) - 3)]):
                found.add(made.replace("ё", "е"))
    return found.pop() if len(found) == 1 else None


def price(typed, word, limit):
    """Во сколько обходится «напечатать это вместо того»: перестановка, не та буква, лишняя, пропущенная. Больше limit — дальше не считаем."""
    by = near("ru")
    older, last = None, [1.05 * j for j in range(len(word) + 1)]
    for i, a in enumerate(typed, 1):
        row = [1.25 * i]
        for j, b in enumerate(word, 1):
            cost = last[j - 1] if a == b else last[j - 1] + (.8 if a in by.get(b, ()) else CONFUSED if alike(a, b, "ru") else 1.5)
            cost = min(cost, last[j] + (.8 if i > 1 and (a == typed[i - 2] or a in by.get(typed[i - 2], ())) else 1.25), row[j - 1] + 1.05)
            if older and j > 1 and a == word[j - 2] and typed[i - 2] == b:
                cost = min(cost, older[j - 2] + .6)
            row.append(cost)
        if min(row) > limit:
            return limit + 1
        older, last = last, row
    return last[-1]


def two_slips(low):
    """Две разные опечатки в длинном слове («фтроник» → «вторник»). Только если начало узнаётся и ответ явно один."""
    if len(low) < 7:
        return None
    words, table = stems(), data()["ru"]
    # начало то же, или в нём перепутаны «звонкая — глухая» и безударная гласная
    first = [low[0], *(pair[1] for pair in PAIRS["ru"] if pair[0] == low[0])]
    heads = {a + b for a in first for b in (low[1], *HEARD.get(low[1], ""))}
    found = []
    for head in heads:
        at = bisect.bisect_left(words, head)
        while at < len(words) and words[at].startswith(head):
            made = words[at]
            at += 1
            if abs(len(made) - len(low)) > 2:
                continue
            weight = table.get(made) or often(made, "ru")
            if weight < 3.0:
                continue
            cost = price(low, made, 2.3)
            if cost <= 2.3:
                found.append((weight - cost * 1.7, made.replace("ё", "е"), made))
    if not found:
        return None
    found.sort(reverse=True)
    score, plainly, made = found[0]
    rivals = [s for s, other, _ in found[1:] if other != plainly]
    return made if score >= .2 and (not rivals or score - rivals[0] >= 1.0) else None


def reflexive(low):
    """«дергаеться» → «дергается»: лишний мягкий знак там, где такого слова нет, а без него есть."""
    if len(low) < 7 or not low.endswith(("еться", "ёться", "ються", "уться", "иться", "яться", "аться")) or often(low, "ru"):
        return None
    made = low[:-3] + "ся"
    return made if often(made, "ru") >= 2.0 else None


def soft_end(low):
    """«можеь» → «можешь», «сделаь» → «сделать»: мягкий знак после гласной не бывает, значит, перед ним пропущена буква."""
    if len(low) < 4 or not low.endswith("ь") or low[-2] not in VOWELS["ru"]:
        return None
    made = low[:-1] + ("шь" if low[-2] in "еи" else "ть")
    return made if often(made, "ru") >= 2.0 else None


IMPERSONAL = {"что", "всё", "все", "ничего", "уже", "ещё", "еще", "не", "было", "будет"}
PERSON = {"я", "он", "ты", "кто", "сам"}


def unfinished(low, before):
    """«ещё не доделао» → «доделано»: выпала «н», а по словам перед этим видно, что речь не о человеке."""
    words = {w.strip(EDGE).lower() for w in before[-4:]}
    if len(low) < 5 or not low.endswith(("ао", "яо")) or not words & IMPERSONAL or words & PERSON:
        return None
    made = low[:-1] + "но"
    return made if often(made, "ru") and not often(low, "ru") else None


def typo(word, kazakh=False, calm=0.0, start=False, before=()):
    """Слово с одной опечаткой → верное. None — слово настоящее, незнакомое или вариантов несколько.
    start — слово стоит в начале предложения: там заглавная ничего не говорит об имени."""
    core = word.strip(EDGE)
    low = core.lower()
    lang = "ru" if re.fullmatch("[а-яё]+", low) else "en" if re.fullmatch("[a-z]+", low) else ""
    if not lang or not (core == low or core == low.capitalize()):
        return None
    made = HABIT.get(low)
    if made is None and lang == "ru":
        made = reflexive(low) or soft_end(low) or unfinished(low, before)
    if made is None:
        doubt = core == low and low in shaky()            # есть в частотах, но ни в одном словаре: часто это сама опечатка
        known = often(low, lang) or lang == "ru" and (low in data()["kk"] or real(low, "kk"))
        if not 4 <= len(low) <= 24 or not doubt and known:
            return None
        guess = lang == "ru" and often(low, "kk")          # «карт|ника»: похоже на казахское только началом
        if re.search(r"(.)\1\1", low):                                # «даааа» пишут нарочно
            return None
        table, mine = data()[lang], ours(lang)
        ranked = sorted(((often(w, lang) - price * 1.7, w, price) for w, price in slips(low, lang).items() if w in table or len(w) > 5 and (w in mine or lang == "ru" and w in slang.words())), reverse=True)[:6]
        if ranked and lang == "ru":                        # «дергается» и «дёргается» — одно слово, а не два соперника
            best = ranked[0][1]
            plainly = best.replace("ё", "е")
            twin = [w for _, w, _ in ranked if w != best and w.replace("ё", "е") == plainly]
            if twin:                                       # ошиблись как раз там, где «ё»: значит, её и хотели
                dotted = next((w for w in [best, *twin] if any(a != b and b == "ё" for a, b in zip(low, w))), best)
                ranked = [(ranked[0][0], dotted, ranked[0][2]), *[r for r in ranked[1:] if r[1].replace("ё", "е") != plainly]]
        extra = calm + (1.2 if core != low and not start else 0)         # с большой буквы посреди фразы чаще имя, чем ошибка
        # одна промашка в частое слово важнее разреза; без такой — это два слова без пробела
        if core == low and not (doubt or guess or calm) and not (ranked and often(ranked[0][1], lang) >= 3.5):
            made = unglued(low, lang)
            if made:
                spot = word.index(core)
                return word[:spot] + made + word[spot + len(core):]
        both = two_heard(low) if lang == "ru" and not (doubt or guess or extra) else None
        if both and (not ranked or ranked[0][2] > CONFUSED):               # одна похожая на промах пальца правка важнее
            ranked = [(9.0, both, 0.0)]
        need = {4: 3.1, 5: 2.3, 6: 1.6}.get(len(low), 1.1) + extra
        if ranked and dropped(low, ranked[0][1]):
            need = {4: 3.1, 5: 2.0, 6: 1.2}.get(len(low), .6) + extra
        elif ranked and len(low) >= 9 and mixed_up(low, ranked[0][1]):            # в длинном слове такую промашку ни с чем не спутать
            need = .6 + extra
        elif ranked and swapped(low, ranked[0][1], lang):
            need = {4: 3.1, 5: 2.0, 6: 1.2}.get(len(low), .5) + extra
        if not ranked:
            made = twice(low, lang) if not doubt and not guess and core == low and not calm else None
            if made is None and not (doubt or extra) and lang == "ru":
                made = nudged(low) or (None if guess else rare_form(low) or two_slips(low))
            if made is None:
                return None
        else:
            score, made, price = ranked[0]
            # переставленные буквы — самая явная промашка: соперник послабее ей не помеха
            gap = .1 if price <= .6 and len(ranked) > 1 and ranked[1][2] >= .85 else .55
            if dropped(low, made) and len(ranked) > 1 and ranked[1][1] == low[:-1]:
                gap = 0.0                                  # «работет»: это «работает», а не «работе» с лишней буквой
            if score < need or len(ranked) > 1 and score - ranked[1][0] < gap:
                made = nudged(low) if lang == "ru" and not (doubt or extra) else None
                if made is None:
                    return None
                guess, price = False, .8      # «жо…» похоже на казахское только началом, а русское слово в одной клавише
            if guess and not (price <= .6 and often(made, lang) >= 4.0):      # тут верим только переставленным буквам
                return None
            if doubt and often(made, lang) - often(low, lang) < 2.0:      # редкое имя не меняем на чуть более частое
                return None
    made = HABIT.get(made, made)                      # догадка не должна вести в частую ошибку («здраствуйте»)
    if core != low:
        made = made[0].upper() + made[1:]
    spot = word.index(core)
    return word[:spot] + made + word[spot + len(core):]


def flip(words, kazakh=False):
    """Тот же ряд клавиш в другой раскладке, буква в букву: человек просит сам, поэтому не гадаем."""
    latin, other = len(re.findall("[A-Za-z]", words)), len(re.findall("[А-Яа-яЁёӘәІіҢңҒғҮүҰұҚқӨөҺһ]", words))
    if other > latin:
        return words.translate(FROM_KK if any(c in SPECIAL for c in words.lower()) else TO_EN)
    if kazakh and not re.search(r"\d\d", words):
        kk, ru = words.translate(TO_KK), words.translate(TO_RU)
        if kk != ru and all(often(plain(w), "kk") for w in kk.split() if plain(w)) and not all(often(plain(w), "ru") for w in ru.split() if plain(w)):
            return kk
    return words.translate(TO_RU)


def stranger(word):
    """Слово, которого нет ни в одном словаре: имя, бренд, термин. Отдаёт его для запоминания или пусто."""
    low = plain(word)
    if not 3 <= len(low) <= 24 or not re.fullmatch(r"[^\W\d_]+(?:-[^\W\d_]+)?", low):
        return ""
    return "" if any(often(low, q) for q in (("en",) if re.search("[a-z]", low) else ("ru", "kk"))) else low


# --- что можно запоминать в белый список ----------------------------------------
def mashed(word):
    """«фыва», «asdf»: пальцы прошлись по ряду подряд."""
    low = plain(word)
    at = {c: (y, x) for rows in ROWS.values() for y, row in enumerate(rows) for x, c in enumerate(row)}
    return len(low) >= 4 and all(a in at and b in at and at[a][0] == at[b][0] and abs(at[a][1] - at[b][1]) == 1 for a, b in zip(low, low[1:]))


@functools.lru_cache(maxsize=1024)
def junk(word):
    """Почему это не слово, а мусор: опечатка или набор клавиш наугад. Пусто — похоже на настоящее имя или термин."""
    low = stranger(word)
    if not low:
        return ""
    if mashed(low):
        return "случайный набор клавиш"
    made = typo(low)
    return f"опечатка в «{made}»" if made else ""


def worth(word):
    """Стоит ли запоминать самому. Строже, чем junk: в одной промашке от частого слова — значит, скорее опечатка."""
    low = stranger(word)
    if not low or junk(low) or not re.search("[aeiouyаеёиоуыэюяәіөүұ]", low) or re.fullmatch(r"(.{2,4}?)\1+.?", low):
        return ""
    lang = "ru" if re.fullmatch("[а-яё]+", low) else "en" if re.fullmatch("[a-z]+", low) else ""
    if lang and len(low) >= 4 and any(data()[lang].get(made, 0.0) >= 4.0 for made in slips(low, lang)):
        return ""
    return low
