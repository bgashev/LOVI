"""Мелкая работа с текстом без нейросети: ударение, раскладка, регистр, кавычки, транслит, счёт."""
import ast
import operator
import re

ACCENT = "\u0301"
VOWELS = "аеёиоуыэюяәөұүіaeiouy"
EN = "`qwertyuiop[]asdfghjkl;'zxcvbnm,./~QWERTYUIOP{}ASDFGHJKL:\"ZXCVBNM<>?@#$^&|"
RU = "ёйцукенгшщзхъфывапролджэячсмитьбю.ЁЙЦУКЕНГШЩЗХЪФЫВАПРОЛДЖЭЯЧСМИТЬБЮ,\"№;:?/"
LATIN = dict(zip("абвгдезийклмнопрстуфхцыэ", "a b v g d e z i y k l m n o p r s t u f kh ts y e".split()))
LATIN.update({"ё": "yo", "ж": "zh", "ч": "ch", "ш": "sh", "щ": "shch", "ъ": "", "ь": "", "ю": "yu", "я": "ya", "ә": "a", "ғ": "g", "қ": "q", "ң": "n",
              "ө": "o", "ұ": "u", "ү": "u", "һ": "h", "і": "i"})


def accent(text):
    """Что сделать с выделенным: ("add", ""), ("take", чистый текст) или ("no", почему)."""
    bare = text.strip()
    if ACCENT in bare:
        return "take", text.replace(ACCENT, "")
    if len(bare) == 1 and bare.isalpha():
        return "add", ""
    vowels = [n for n, c in enumerate(text) if c.lower() in VOWELS]
    if bare and " " not in bare and len(vowels) == 1:       # в слове одна гласная: гадать не о чем
        return "put", text[:vowels[0] + 1] + ACCENT + text[vowels[0] + 1:]
    return "no", "выдели одну букву, на которую падает ударение"


def swap_layout(text):
    """ghbdtn ↔ привет: куда переводить, решаем по большинству букв."""
    russian = sum("а" <= c.lower() <= "я" or c in "ёЁ" for c in text)
    latin = sum("a" <= c.lower() <= "z" for c in text)
    return text.translate(str.maketrans(RU, EN) if russian > latin else str.maketrans(EN, RU))


def case(text, kind=""):
    """upper, lower, title, sentence; пусто — по кругу, как Shift+F3."""
    if not kind:
        kind = "sentence" if text.isupper() else "upper" if not text.islower() else "title"
        if text.istitle() and len(text.split()) > 1:
            kind = "upper"
    if kind == "sentence":
        return re.sub(r"(^\s*|[.!?…]\s+)(\w)", lambda m: m[1] + m[2].upper(), text.lower())
    if kind == "title":
        return re.sub(r"\w+", lambda m: m[0][0].upper() + m[0][1:].lower(), text)
    return text.upper() if kind == "upper" else text.lower()


def typography(text):
    """«Ёлочки», тире, многоточие, неразрывные пробелы у коротких слов и чисел."""
    text = re.sub(r"\.{3,}", "…", text)
    text = re.sub(r'(^|[\s(\[«])["“”„]', r"\1«", text, flags=re.M)
    text = re.sub(r'["“”]', "»", text)
    text = re.sub(r"(?m)(^|\s)[-–](?=\s)", r"\1—", text)
    text = re.sub(r"(\d)\s*-\s*(\d)", r"\1–\2", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"\s+([,.;:!?…])", r"\1", text)
    return re.sub(r"(?<=\s)([а-яёА-ЯЁ]{1,2}) ", "\\1\u00a0", text)


def oneline(text):
    """Скопированное из PDF: переносы внутри абзаца убираем, абзацы остаются."""
    text = re.sub(r"(\w)[-\u00ad]\n(\w)", r"\1\2", text.replace("\r", ""))
    return "\n\n".join(" ".join(p.split()) for p in re.split(r"\n\s*\n", text) if p.strip())


def translit(text):
    def one(c):
        got = LATIN.get(c.lower())
        return c if got is None else got.capitalize() if c.isupper() else got
    return "".join(map(one, text))


SIGNS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.Mod: operator.mod, ast.USub: operator.neg}


def count(text):
    """«1 200 * 3 + 15%» → число строкой, None — это не пример."""
    line = text.strip().rstrip("=").replace("×", "*").replace("÷", "/").replace(":", "/").replace("−", "-").replace(",", ".")
    line = re.sub(r"(?<=\d)[\s\u00a0](?=\d{3}\b)", "", line)
    line = re.sub(r"(.+)([+-])\s*(\d+(?:\.\d+)?)\s*%$", r"(\1)*(1\2\3/100)", line)
    line = re.sub(r"(\d+(?:\.\d+)?)\s*%", r"(\1/100)", line)
    if len(line) > 200 or not re.search(r"\d\s*[-+*/(]", line):
        return None

    def go(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in SIGNS:
            return SIGNS[type(node.op)](go(node.left), go(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in SIGNS:
            return SIGNS[type(node.op)](go(node.operand))
        raise ValueError
    try:
        value = go(ast.parse(line, mode="eval").body)
    except (ValueError, SyntaxError, ZeroDivisionError, OverflowError):
        return None
    return f"{round(value, 4):,.10g}".replace(",", " ").replace(".", ",")


# --- знаки вокруг и замена ---
def wrap(text, before="", after=""):
    """Знаки до и после выделенного; уже стоят — снимаем. Пробелы по краям остаются снаружи."""
    left, right = len(text) - len(text.lstrip()), len(text) - len(text.rstrip())
    body = text[left:len(text) - right]
    done = (before or after) and body.startswith(before) and body.endswith(after) and len(body) > len(before) + len(after)
    body = body[len(before):len(body) - len(after)] if done else before + body + after
    return text[:left] + body + text[len(text) - right:]


def swap(text, find, to, rule=False):
    if not find:
        return text
    if not rule:
        return text.replace(find, to)
    try:
        return re.sub(find, re.sub(r"\$(\d)", r"\\\1", to), text)
    except re.error:
        raise ValueError("правило поиска записано с ошибкой") from None


# --- строки и списки ---
MARK = re.compile(r"^\s*(?:[-—–•*·]|\d{1,3}[.)])\s+")


def rows(text):
    return [line.rstrip() for line in text.replace("\r", "").split("\n")]


def bare(text):
    return [MARK.sub("", line).strip() for line in rows(text) if line.strip()]


def order(line):
    """Сортировка по-человечески: «файл 2» раньше «файл 10», «ё» рядом с «е»."""
    return [(0, int(p), "") if p.isdigit() else (1, 0, p) for p in re.split(r"(\d+)", line.lower().replace("ё", "е")) if p]


def number(text):
    return "\n".join(f"{n}. {line}" for n, line in enumerate(bare(text), 1))


def bullets(text):
    return "\n".join("• " + line for line in bare(text))


def in_line(text):
    return ", ".join(line.rstrip(",;.") for line in bare(text))


def in_column(text):
    return "\n".join(p.strip() for p in re.split(r"[,;]\s+|\s*\n\s*", text) if p.strip())


def unique(text):
    return "\n".join(dict.fromkeys(rows(text)))


# --- достать нужное ---
def dug(pattern, text):
    return "\n".join(dict.fromkeys(m.strip() for m in re.findall(pattern, text)))


def phones(text):
    found = []
    for m in re.findall(r"(?<!\d)(?:\+\d{1,3}|8)[\s(.-]*\d{3}[\s).-]*\d{3}[\s.-]*\d{2}[\s.-]*\d{2}(?!\d)", text):
        d = re.sub(r"\D", "", m)
        d = "7" + d[1:] if len(d) == 11 and d[0] == "8" else d
        found.append(f"+{d[:-10]} {d[-10:-7]} {d[-7:-4]}-{d[-4:-2]}-{d[-2:]}")
    return "\n".join(dict.fromkeys(found))


# --- числа ---
NUMBER = re.compile(r"(?<![\w.,])-?\d{1,3}(?:[ \u00a0]\d{3})+(?:[.,]\d+)?(?!\w)|(?<![\w.,])-?\d+(?:[.,]\d+)?(?!\w)")


def value(text):
    return float(re.sub(r"[ \u00a0]", "", text).replace(",", "."))


def pretty(number_):
    return f"{round(number_, 2):,.12g}".replace(",", "\u00a0").replace(".", ",")


def total(text):
    found = [value(m) for m in NUMBER.findall(text)]
    return pretty(sum(found)) if found else ""


def spaced(text):
    return NUMBER.sub(lambda m: pretty(value(m[0])) if len(re.sub(r"\D", "", m[0].split(",")[0].split(".")[0])) > 4 else m[0], text)


def percent(text, share):
    return NUMBER.sub(lambda m: pretty(value(m[0]) * (1 + share / 100)), text)


ONES = "ноль один два три четыре пять шесть семь восемь девять десять одиннадцать двенадцать тринадцать четырнадцать пятнадцать шестнадцать семнадцать восемнадцать девятнадцать".split()
TENS = "двадцать тридцать сорок пятьдесят шестьдесят семьдесят восемьдесят девяносто".split()
HUNDREDS = "сто двести триста четыреста пятьсот шестьсот семьсот восемьсот девятьсот".split()
RANKS = ((9, "миллиард", "миллиарда", "миллиардов", False), (6, "миллион", "миллиона", "миллионов", False), (3, "тысяча", "тысячи", "тысяч", True))


def plural(n, one, few, many):
    n = abs(n) % 100
    return many if 10 < n < 20 or n % 10 in (0, 5, 6, 7, 8, 9) else one if n % 10 == 1 else few


def triple(n, she=False):
    out = [HUNDREDS[n // 100 - 1]] if n >= 100 else []
    n %= 100
    if n >= 20:
        out.append(TENS[n // 10 - 2])
        n %= 10
    if n:
        out.append({1: "одна", 2: "две"}.get(n, ONES[n]) if she else ONES[n])
    return out


def words(n):
    if not n:
        return ONES[0]
    out = []
    for power, one, few, many, she in RANKS:
        part = n // 10 ** power % 1000
        if part:
            out += triple(part, she) + [plural(part, one, few, many)]
    return " ".join(out + triple(n % 1000))


def spelled(text):
    """Одно число словами: «-12,5» → «минус двенадцать целых пять десятых»."""
    bare_ = re.sub(r"[ \u00a0]", "", text).replace(",", ".")
    whole, _, rest = bare_.lstrip("-").partition(".")
    rest = rest.rstrip("0")
    if len(whole) > 12 or len(rest) > 3:
        return text
    n, out = int(whole), ["минус"] if bare_[0] == "-" else []
    if not rest:
        return " ".join([*out, words(n)])

    def she(k):                                         # «двадцать одна целая», «две десятых»
        return re.sub("два$", "две", re.sub("один$", "одна", words(k)))
    name = ("десят", "сот", "тысячн")[len(rest) - 1]
    return " ".join([*out, she(n), "целая" if plural(n, 1, 2, 3) == 1 else "целых", she(int(rest)), name + ("ая" if plural(int(rest), 1, 2, 3) == 1 else "ых")])


def money(text):
    """Цифры словами: «Итого 125 000» → «Итого сто двадцать пять тысяч». Без валюты, остальной текст на месте."""
    return NUMBER.sub(lambda m: spelled(m[0]), text) if NUMBER.search(text) else ""


# --- чистка ---
LOOKS = str.maketrans("aceopxyABCEHKMOPTXYkm", "асеорхуАВСЕНКМОРТХУкм")


def lookalikes(text):
    """Латинские буквы, спрятавшиеся в русских словах: с ними не находит поиск и врёт проверка."""
    return re.sub(r"\w+", lambda m: m[0].translate(LOOKS) if re.search("[а-яёА-ЯЁ]", m[0]) else m[0], text)


def no_emoji(text):
    text = re.sub("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200D\U000E0020-\U000E007F]", "", text)
    return re.sub(r"[ \t]{2,}", " ", text)


def no_tags(text):
    import html
    text = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>", "\n", text)
    return html.unescape(re.sub(r"<[^<>]+>", "", text)).strip()


def measure(text):
    marks = len(text.replace("\n", ""))
    n = len(re.findall(r"\w+(?:-\w+)*", text))
    return f"{marks} {plural(marks, 'знак', 'знака', 'знаков')} · {n} {plural(n, 'слово', 'слова', 'слов')} · читать {max(1, round(n / 150))} мин"


# --- придумать ---
FISH = ("Хороший дизайн не спорит с содержанием. Он расставляет тишину и акценты так, чтобы нужное нашлось само. Сначала смысл, потом сетка, "
        "потом цвет. Лишнее уходит последним и незаметно. То, что осталось, выглядит простым, хотя простота здесь и есть работа. ")


def fish(size):
    """Русская «рыба» для макета нужной длины, до целого слова."""
    text = (FISH * (int(size) // len(FISH) + 1))[:int(size) + 1]
    return text.rsplit(" ", 1)[0].rstrip(" ,.") + "."


def password(size=16):
    import secrets
    letters = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789-_!@#"
    while True:
        made = "".join(secrets.choice(letters) for _ in range(int(size)))
        if re.search("[a-z]", made) and re.search("[A-Z]", made) and re.search(r"\d", made):
            return made


# ключ → (раздел, название, что делает). По разделам раскрывается список в узле «Изменить на месте»
TOOLS = {
    "layout": ("Правка", "Исправить раскладку", swap_layout), "case": ("Правка", "Регистр по кругу", case),
    "upper": ("Правка", "ВСЕ ЗАГЛАВНЫЕ", str.upper), "lower": ("Правка", "все строчные", str.lower),
    "sentence": ("Правка", "Как в предложении", lambda t: case(t, "sentence")), "title": ("Правка", "Каждое Слово С Заглавной", lambda t: case(t, "title")),
    "typography": ("Правка", "Ёлочки, тире, пробелы", typography), "translit": ("Правка", "В латиницу", translit),
    "oneline": ("Чистка", "Убрать переносы из PDF", oneline), "lookalikes": ("Чистка", "Чужие буквы в словах", lookalikes),
    "noemoji": ("Чистка", "Убрать эмодзи", no_emoji), "notags": ("Чистка", "Убрать HTML", no_tags),
    "spaces": ("Чистка", "Лишние пробелы и пустые строки", lambda t: re.sub(r"\n{3,}", "\n\n", "\n".join(re.sub(r"[ \t\u00a0]+", " ", r).strip() for r in rows(t)))),
    "sort": ("Строки", "По алфавиту", lambda t: "\n".join(sorted((r for r in rows(t) if r.strip()), key=order))),
    "unique": ("Строки", "Без повторов", unique), "number": ("Строки", "Пронумеровать", number), "bullets": ("Строки", "Точки списка", bullets),
    "unlist": ("Строки", "Снять номера и точки", lambda t: "\n".join(bare(t))), "inline": ("Строки", "Столбик в строку", in_line),
    "column": ("Строки", "Строку в столбик", in_column), "flip": ("Строки", "Снизу вверх", lambda t: "\n".join(rows(t)[::-1])),
    "money": ("Числа", "Сумма прописью", money), "spaced": ("Числа", "Разбить на разряды", spaced)}
DIG = {"phones": ("Телефоны", phones), "mails": ("Почты", lambda t: dug(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", t)),
       "links": ("Ссылки", lambda t: dug(r"https?://[^\s<>«»\"']+[^\s<>«»\"'.,;:!?)]", t)), "tags": ("Хэштеги", lambda t: " ".join(dict.fromkeys(re.findall(r"#\w+", t)))),
       "numbers": ("Числа", lambda t: "\n".join(NUMBER.findall(t))), "total": ("Сумму чисел", total)}
