"""Ядро LOVI Grid: книга, листы, ячейки и формулы — без Qt, чтобы проверять тестами.

Формулы как в Excel: =A1+B2*2, =SUM(A1:A10), =ЕСЛИ(A1>0;"да";"нет"), ссылки на другой лист
'Лист 2'!B3. Разделитель аргументов — «;» или «,». Названия функций — английские и русские."""
import datetime
import math
import re
import statistics

ERR_REF, ERR_DIV, ERR_NAME, ERR_VALUE, ERR_CYCLE = "#ССЫЛКА!", "#ДЕЛ/0!", "#ИМЯ?", "#ЗНАЧ!", "#ЦИКЛ!"
ERRORS = (ERR_REF, ERR_DIV, ERR_NAME, ERR_VALUE, ERR_CYCLE, "#Н/Д")


def col_name(index):
    name = ""
    index += 1
    while index:
        index, rest = divmod(index - 1, 26)
        name = chr(65 + rest) + name
    return name


def col_index(name):
    value = 0
    for ch in name.upper():
        value = value * 26 + ord(ch) - 64
    return value - 1


def ref_name(row, col):
    return f"{col_name(col)}{row + 1}"


def parse_ref(text):
    found = re.fullmatch(r"\$?([A-Za-z]{1,3})\$?(\d{1,7})", text.strip())
    if not found:
        return None
    return int(found.group(2)) - 1, col_index(found.group(1))


class FormulaError(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


# --- значения ------------------------------------------------------------------------------------
def to_number(value, strict=False):
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        return float(value)
    if value is None or value == "":
        return 0.0
    if isinstance(value, str):
        if value in ERRORS:
            raise FormulaError(value)
        text = value.replace("\u00a0", "").replace(" ", "").replace(",", ".").replace("₸", "").replace("%", "")
        try:
            number = float(text)
            return number / 100 if value.strip().endswith("%") else number
        except ValueError:
            if strict:
                raise FormulaError(ERR_VALUE)
            return 0.0
    if isinstance(value, datetime.date):
        return float((value - datetime.date(1899, 12, 30)).days)
    raise FormulaError(ERR_VALUE)


def literal(raw):
    """Сырой ввод без «=» → число, логика или текст."""
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        return raw
    text = str(raw)
    plain = text.strip()
    if not plain:
        return None
    if plain.upper() in ("ИСТИНА", "TRUE"):
        return True
    if plain.upper() in ("ЛОЖЬ", "FALSE"):
        return False
    number = plain.replace("\u00a0", "").replace(" ", "")
    percent = number.endswith("%")
    number = number.rstrip("%").replace("₸", "")
    if re.fullmatch(r"[-+]?\d+([.,]\d+)?([eE][-+]?\d+)?", number):
        value = float(number.replace(",", "."))
        value = value / 100 if percent else value
        return int(value) if value.is_integer() and not percent and "." not in number and "," not in number \
            and abs(value) < 1e15 else value
    return text


# --- разбор формулы ------------------------------------------------------------------------------
TOKEN = re.compile(r"""
    (?P<ws>\s+)
  | (?P<str>"(?:[^"]|"")*")
  | (?P<ref>(?:(?:'[^']+'|[A-Za-zА-Яа-яЁё_][\wА-Яа-яЁё .]*?)!)?\$?[A-Za-z]{1,3}\$?\d+(?::\$?[A-Za-z]{1,3}\$?\d+)?)
  | (?P<num>\d+(?:[.,]\d+)?(?:[eE][-+]?\d+)?%?)
  | (?P<name>[A-Za-zА-Яа-яЁё_][\wА-Яа-яЁё.]*)
  | (?P<op><>|>=|<=|[-+*/^&=<>(),;:%])
""", re.X)


def tokenize(text):
    tokens, at = [], 0
    while at < len(text):
        match = TOKEN.match(text, at)
        if not match:
            raise FormulaError(ERR_NAME)
        kind = match.lastgroup
        if kind != "ws":
            tokens.append((kind, match.group()))
        at = match.end()
    # «1,5» в аргументах: запятая между числами — это разделитель, если функция с «;» не встречалась
    return tokens


class Parser:
    def __init__(self, tokens):
        self.tokens, self.at = tokens, 0
        self.semicolons = any(t == ("op", ";") for t in tokens)

    def peek(self):
        return self.tokens[self.at] if self.at < len(self.tokens) else (None, None)

    def take(self, value=None):
        token = self.peek()
        if value is not None and token[1] != value:
            raise FormulaError(ERR_NAME)
        self.at += 1
        return token

    def parse(self):
        node = self.compare()
        if self.at != len(self.tokens):
            raise FormulaError(ERR_NAME)
        return node

    def compare(self):
        node = self.concat()
        while self.peek()[1] in ("=", "<>", "<", ">", "<=", ">="):
            op = self.take()[1]
            node = ("bin", op, node, self.concat())
        return node

    def concat(self):
        node = self.additive()
        while self.peek()[1] == "&":
            self.take()
            node = ("bin", "&", node, self.additive())
        return node

    def additive(self):
        node = self.term()
        while self.peek()[1] in ("+", "-"):
            op = self.take()[1]
            node = ("bin", op, node, self.term())
        return node

    def term(self):
        node = self.power()
        while self.peek()[1] in ("*", "/"):
            op = self.take()[1]
            node = ("bin", op, node, self.power())
        return node

    def power(self):
        node = self.unary()
        while self.peek()[1] == "^":
            self.take()
            node = ("bin", "^", node, self.unary())
        return node

    def unary(self):
        if self.peek()[1] in ("-", "+"):
            op = self.take()[1]
            node = self.unary()
            return ("neg", node) if op == "-" else node
        node = self.atom()
        while self.peek()[1] == "%":
            self.take()
            node = ("bin", "/", node, ("num", 100.0))
        return node

    def atom(self):
        kind, value = self.take()
        if kind == "num":
            percent = value.endswith("%")
            number = float(value.rstrip("%").replace(",", "."))
            return ("num", number / 100 if percent else number)
        if kind == "str":
            return ("str", value[1:-1].replace('""', '"'))
        if kind == "ref":
            return ("ref", value)
        if kind == "name":
            upper = value.upper()
            if self.peek()[1] == "(":
                self.take("(")
                args = []
                if self.peek()[1] != ")":
                    while True:
                        args.append(self.compare())
                        sep = self.peek()[1]
                        if sep in (";",) or (sep == "," and not self.semicolons):
                            self.take()
                            continue
                        break
                self.take(")")
                return ("call", upper, args)
            if upper in ("TRUE", "ИСТИНА"):
                return ("bool", True)
            if upper in ("FALSE", "ЛОЖЬ"):
                return ("bool", False)
            raise FormulaError(ERR_NAME)
        if value == "(":
            node = self.compare()
            self.take(")")
            return node
        raise FormulaError(ERR_NAME)


# --- функции -------------------------------------------------------------------------------------
def _flat(values):
    for value in values:
        if isinstance(value, Range):
            yield from value.values()
        elif isinstance(value, list):
            yield from _flat(value)
        else:
            yield value


def _numbers(args):
    found = []
    for value in _flat(args):
        if isinstance(value, str) and value in ERRORS:
            raise FormulaError(value)
        if isinstance(value, bool):
            continue
        if isinstance(value, (int, float)):
            found.append(float(value))
        elif isinstance(value, str):
            try:
                found.append(to_number(value, True))
            except FormulaError:
                pass
    return found


def _criteria(rule):
    """«>5», «<>0», «=текст», «текст», 5 → проверка значения."""
    if isinstance(rule, (int, float)) and not isinstance(rule, bool):
        return lambda v: _same_number(v, rule)
    text = str(rule)
    found = re.match(r"(<>|>=|<=|=|>|<)?(.*)", text, re.S)
    op, rest = found.group(1) or "=", found.group(2)
    try:
        target = float(rest.replace(",", "."))
        numeric = True
    except ValueError:
        target, numeric = rest.lower(), False

    def check(value):
        if numeric:
            try:
                v = to_number(value, True) if value not in (None, "") else None
            except FormulaError:
                return op == "<>"
            if v is None:
                return op == "<>"
        else:
            v = str(value if value is not None else "").lower()
            if "*" in target or "?" in target:
                pattern = "^" + re.escape(target).replace(r"\*", ".*").replace(r"\?", ".") + "$"
                hit = re.match(pattern, v) is not None
                return hit if op == "=" else not hit
        return {"=": v == target, "<>": v != target, ">": v > target, "<": v < target,
                ">=": v >= target, "<=": v <= target}[op]
    return check


def _same_number(value, number):
    try:
        return to_number(value, True) == float(number)
    except FormulaError:
        return False


def _if(args, ev):
    test = ev(args[0])
    return ev(args[1]) if truth(test) else (ev(args[2]) if len(args) > 2 else False)


def _iferror(args, ev):
    try:
        value = ev(args[0])
        if isinstance(value, str) and value in ERRORS:
            raise FormulaError(value)
        return value
    except FormulaError:
        return ev(args[1]) if len(args) > 1 else ""


def truth(value):
    if isinstance(value, str):
        if value in ERRORS:
            raise FormulaError(value)
        return value.upper() in ("ИСТИНА", "TRUE") or (value != "" and _try_number(value) not in (None, 0))
    return bool(value)


def _try_number(value):
    try:
        return to_number(value, True)
    except FormulaError:
        return None


def _vlookup(args):
    key, table, column = args[0], args[1], int(to_number(args[2]))
    exact = len(args) < 4 or not truth(args[3])
    if not isinstance(table, Range):
        raise FormulaError(ERR_VALUE)
    rows = table.rows()
    best = None
    for row in rows:
        first = row[0]
        if exact:
            if _equal(first, key):
                return row[column - 1] if 0 < column <= len(row) else ERR_REF
        else:
            try:
                if to_number(first, True) <= to_number(key, True):
                    best = row
            except FormulaError:
                continue
    if best is not None:
        return best[column - 1]
    return "#Н/Д"


def _equal(a, b):
    na, nb = _try_number(a), _try_number(b)
    if na is not None and nb is not None and not isinstance(a, bool):
        return na == nb
    return str(a if a is not None else "").lower() == str(b if b is not None else "").lower()


def _round(value, digits=0):
    factor = 10 ** int(digits)
    number = to_number(value) * factor
    return math.floor(abs(number) + .5) * (1 if number >= 0 else -1) / factor


def _text(value):
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, bool):
        return "ИСТИНА" if value else "ЛОЖЬ"
    return str(value)


def _sumif(args):
    zone, rule = args[0], _criteria(args[1])
    total = args[2] if len(args) > 2 else zone
    picked = [b for a, b in zip(zone.values(), total.values()) if rule(a)]
    return sum(_numbers(picked))


def _countif(args):
    rule = _criteria(args[1])
    return sum(1 for value in args[0].values() if rule(value))


def _averageif(args):
    zone, rule = args[0], _criteria(args[1])
    total = args[2] if len(args) > 2 else zone
    picked = _numbers([b for a, b in zip(zone.values(), total.values()) if rule(a)])
    if not picked:
        raise FormulaError(ERR_DIV)
    return sum(picked) / len(picked)


def _average(args):
    numbers = _numbers(args)
    if not numbers:
        raise FormulaError(ERR_DIV)
    return sum(numbers) / len(numbers)


def _days(value):
    if isinstance(value, datetime.date):
        return value
    return datetime.date(1899, 12, 30) + datetime.timedelta(days=int(to_number(value)))


FUNCS = {
    "SUM": lambda a: sum(_numbers(a)),
    "AVERAGE": _average,
    "MIN": lambda a: min(_numbers(a), default=0.0),
    "MAX": lambda a: max(_numbers(a), default=0.0),
    "COUNT": lambda a: len(_numbers([v for v in _flat(a) if not isinstance(v, str)])),
    "COUNTA": lambda a: sum(1 for v in _flat(a) if v not in (None, "")),
    "COUNTBLANK": lambda a: sum(1 for v in _flat(a) if v in (None, "")),
    "MEDIAN": lambda a: statistics.median(_numbers(a)) if _numbers(a) else 0.0,
    "PRODUCT": lambda a: math.prod(_numbers(a)) if _numbers(a) else 0.0,
    "ROUND": lambda a: _round(a[0], to_number(a[1]) if len(a) > 1 else 0),
    "ROUNDUP": lambda a: math.ceil(to_number(a[0]) * 10 ** int(to_number(a[1]) if len(a) > 1 else 0)) / 10 ** int(to_number(a[1]) if len(a) > 1 else 0),
    "ROUNDDOWN": lambda a: math.floor(to_number(a[0]) * 10 ** int(to_number(a[1]) if len(a) > 1 else 0)) / 10 ** int(to_number(a[1]) if len(a) > 1 else 0),
    "INT": lambda a: float(math.floor(to_number(a[0]))),
    "ABS": lambda a: abs(to_number(a[0])),
    "SQRT": lambda a: math.sqrt(to_number(a[0])) if to_number(a[0]) >= 0 else ERR_VALUE,
    "POWER": lambda a: to_number(a[0]) ** to_number(a[1]),
    "MOD": lambda a: math.fmod(to_number(a[0]), to_number(a[1])) if to_number(a[1]) else ERR_DIV,
    "PI": lambda a: math.pi,
    "RAND": lambda a: __import__("random").random(),
    "AND": lambda a: all(truth(v) for v in _flat(a)),
    "OR": lambda a: any(truth(v) for v in _flat(a)),
    "NOT": lambda a: not truth(a[0]),
    "LEN": lambda a: float(len(_text(a[0]))),
    "UPPER": lambda a: _text(a[0]).upper(),
    "LOWER": lambda a: _text(a[0]).lower(),
    "PROPER": lambda a: _text(a[0]).title(),
    "TRIM": lambda a: " ".join(_text(a[0]).split()),
    "LEFT": lambda a: _text(a[0])[:int(to_number(a[1])) if len(a) > 1 else 1],
    "RIGHT": lambda a: _text(a[0])[-int(to_number(a[1])):] if len(a) > 1 and int(to_number(a[1])) else _text(a[0])[-1:],
    "MID": lambda a: _text(a[0])[int(to_number(a[1])) - 1:int(to_number(a[1])) - 1 + int(to_number(a[2]))],
    "CONCAT": lambda a: "".join(_text(v) for v in _flat(a)),
    "CONCATENATE": lambda a: "".join(_text(v) for v in _flat(a)),
    "TEXTJOIN": lambda a: _text(a[0]).join(_text(v) for v in _flat(a[2:]) if not (truth(a[1]) and v in (None, ""))),
    "SUBSTITUTE": lambda a: _text(a[0]).replace(_text(a[1]), _text(a[2])),
    "FIND": lambda a: float(_text(a[1]).find(_text(a[0])) + 1) or ERR_VALUE,
    "VALUE": lambda a: to_number(a[0], True),
    "TEXT": lambda a: _text(a[0]),
    "TODAY": lambda a: datetime.date.today(),
    "NOW": lambda a: datetime.datetime.now().strftime("%d.%m.%Y %H:%M"),
    "YEAR": lambda a: float(_days(a[0]).year),
    "MONTH": lambda a: float(_days(a[0]).month),
    "DAY": lambda a: float(_days(a[0]).day),
    "DATE": lambda a: datetime.date(int(to_number(a[0])), int(to_number(a[1])), int(to_number(a[2]))),
    "SUMIF": _sumif, "COUNTIF": _countif, "AVERAGEIF": _averageif,
    "VLOOKUP": _vlookup,
    "ISBLANK": lambda a: a[0] in (None, ""),
    "ISNUMBER": lambda a: isinstance(a[0], (int, float)) and not isinstance(a[0], bool),
}
LAZY = {"IF": _if, "IFERROR": _iferror}
ALIASES = {"СУММ": "SUM", "СРЗНАЧ": "AVERAGE", "МИН": "MIN", "МАКС": "MAX", "СЧЁТ": "COUNT", "СЧЕТ": "COUNT",
           "СЧЁТЗ": "COUNTA", "СЧЕТЗ": "COUNTA", "СЧИТАТЬПУСТОТЫ": "COUNTBLANK", "МЕДИАНА": "MEDIAN",
           "ПРОИЗВЕД": "PRODUCT", "ОКРУГЛ": "ROUND", "ОКРУГЛВВЕРХ": "ROUNDUP", "ОКРУГЛВНИЗ": "ROUNDDOWN",
           "ЦЕЛОЕ": "INT", "КОРЕНЬ": "SQRT", "СТЕПЕНЬ": "POWER", "ОСТАТ": "MOD", "ПИ": "PI", "СЛЧИС": "RAND",
           "И": "AND", "ИЛИ": "OR", "НЕ": "NOT", "ДЛСТР": "LEN", "ПРОПИСН": "UPPER", "СТРОЧН": "LOWER",
           "ПРОПНАЧ": "PROPER", "СЖПРОБЕЛЫ": "TRIM", "ЛЕВСИМВ": "LEFT", "ПРАВСИМВ": "RIGHT", "ПСТР": "MID",
           "СЦЕП": "CONCAT", "СЦЕПИТЬ": "CONCATENATE", "ОБЪЕДИНИТЬ": "TEXTJOIN", "ПОДСТАВИТЬ": "SUBSTITUTE",
           "НАЙТИ": "FIND", "ЗНАЧЕН": "VALUE", "ТЕКСТ": "TEXT", "СЕГОДНЯ": "TODAY", "ТДАТА": "NOW", "ГОД": "YEAR",
           "МЕСЯЦ": "MONTH", "ДЕНЬ": "DAY", "ДАТА": "DATE", "СУММЕСЛИ": "SUMIF", "СЧЁТЕСЛИ": "COUNTIF",
           "СЧЕТЕСЛИ": "COUNTIF", "СРЗНАЧЕСЛИ": "AVERAGEIF", "ВПР": "VLOOKUP", "ЕСЛИ": "IF",
           "ЕСЛИОШИБКА": "IFERROR", "ЕПУСТО": "ISBLANK", "ЕЧИСЛО": "ISNUMBER"}
NAMES = sorted(set(FUNCS) | set(LAZY))


class Range:
    def __init__(self, book, sheet, top, left, bottom, right, stack):
        self.book, self.sheet = book, sheet
        self.top, self.left, self.bottom, self.right = min(top, bottom), min(left, right), max(top, bottom), max(left, right)
        self.stack = stack

    def rows(self):
        bottom = min(self.bottom, self.sheet.last_row())
        right = min(self.right, self.sheet.last_col())
        return [[self.book.value(self.sheet, r, c, self.stack) for c in range(self.left, right + 1)]
                for r in range(self.top, bottom + 1)]

    def values(self):
        bottom = min(self.bottom, self.sheet.last_row())
        right = min(self.right, self.sheet.last_col())
        return [self.book.value(self.sheet, r, c, self.stack)
                for r in range(self.top, bottom + 1) for c in range(self.left, right + 1)]


# --- книга ---------------------------------------------------------------------------------------
class Sheet:
    def __init__(self, name):
        self.name = name
        self.cells = {}       # (строка, столбец) -> сырой ввод (строка или число)
        self.styles = {}      # (строка, столбец) -> dict
        self.widths, self.heights = {}, {}
        self.spans = []       # (строка, столбец, строк, столбцов)
        self.freeze = (0, 0)
        self.hidden = set()   # скрытые фильтром строки

    def last_row(self):
        return max((r for r, _ in self.cells), default=-1)

    def last_col(self):
        return max((c for _, c in self.cells), default=-1)

    def raw(self, row, col):
        return self.cells.get((row, col), "")

    def style(self, row, col):
        return self.styles.get((row, col), {})


class Book:
    def __init__(self):
        self.sheets = [Sheet("Лист 1")]
        self.cache = {}

    def sheet_named(self, name):
        name = name.strip("'")
        for sheet in self.sheets:
            if sheet.name.lower() == name.lower():
                return sheet
        return None

    def touch(self):
        self.cache = {}

    def set(self, sheet, row, col, raw):
        if raw in ("", None):
            sheet.cells.pop((row, col), None)
        else:
            sheet.cells[(row, col)] = raw
        self.touch()

    def value(self, sheet, row, col, stack=None):
        key = (id(sheet), row, col)
        if key in self.cache:
            return self.cache[key]
        raw = sheet.cells.get((row, col))
        if not (isinstance(raw, str) and raw.startswith("=") and len(raw) > 1):
            value = literal(raw)
            self.cache[key] = value
            return value
        stack = stack or set()
        if key in stack:
            return ERR_CYCLE
        stack = stack | {key}
        try:
            value = self.evaluate(sheet, raw[1:], stack)
            if isinstance(value, Range):
                values = value.values()
                value = values[0] if values else None
            if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
                value = ERR_DIV
        except FormulaError as problem:
            value = problem.code
        except ZeroDivisionError:
            value = ERR_DIV
        except RecursionError:
            value = ERR_CYCLE
        except (ValueError, TypeError, IndexError, OverflowError, AttributeError):
            value = ERR_VALUE
        self.cache[key] = value
        return value

    def evaluate(self, sheet, text, stack=frozenset()):
        tree = Parser(tokenize(text)).parse()
        return self._ev(sheet, tree, stack)

    def _ref(self, sheet, text, stack):
        where = sheet
        if "!" in text:
            name, text = text.rsplit("!", 1)
            where = self.sheet_named(name)
            if where is None:
                raise FormulaError(ERR_REF)
        if ":" in text:
            a, b = text.split(":")
            first, second = parse_ref(a), parse_ref(b)
            if first is None or second is None:
                raise FormulaError(ERR_REF)
            return Range(self, where, first[0], first[1], second[0], second[1], stack)
        spot = parse_ref(text)
        if spot is None:
            raise FormulaError(ERR_REF)
        return self.value(where, spot[0], spot[1], stack)

    def _ev(self, sheet, node, stack):
        kind = node[0]
        if kind in ("num", "str", "bool"):
            return node[1]
        if kind == "ref":
            return self._ref(sheet, node[1], stack)
        ev = lambda sub: self._scalar(self._ev(sheet, sub, stack))
        if kind == "neg":
            return -to_number(ev(node[1]), True)
        if kind == "bin":
            op = node[1]
            left, right = ev(node[2]), ev(node[3])
            for side in (left, right):
                if isinstance(side, str) and side in ERRORS:
                    raise FormulaError(side)
            if op == "&":
                return _text(left) + _text(right)
            if op in ("=", "<>", "<", ">", "<=", ">="):
                a, b = _try_number(left), _try_number(right)
                if a is None or b is None or isinstance(left, str) and not left.strip() and op in ("=", "<>"):
                    a, b = str(left if left is not None else "").lower(), str(right if right is not None else "").lower()
                return {"=": a == b, "<>": a != b, "<": a < b, ">": a > b, "<=": a <= b, ">=": a >= b}[op]
            a, b = to_number(left, True), to_number(right, True)
            if op == "+":
                return a + b
            if op == "-":
                return a - b
            if op == "*":
                return a * b
            if op == "/":
                if b == 0:
                    raise FormulaError(ERR_DIV)
                return a / b
            if op == "^":
                return a ** b
        if kind == "call":
            name = ALIASES.get(node[1], node[1])
            if name in LAZY:
                return LAZY[name](node[2], ev)
            if name not in FUNCS:
                raise FormulaError(ERR_NAME)
            args = [self._ev(sheet, sub, stack) for sub in node[2]]
            result = FUNCS[name](args)
            if isinstance(result, str) and result in ERRORS:
                raise FormulaError(result)
            return result
        raise FormulaError(ERR_NAME)

    def _scalar(self, value):
        if isinstance(value, Range):
            values = value.values()
            return values[0] if values else None
        return value


# --- показ ---------------------------------------------------------------------------------------
FORMATS = {"auto": "Общий", "num": "Число 0,00", "int": "Целое", "money": "Деньги ₸", "pct": "Процент",
           "date": "Дата", "text": "Текст"}


def shown(value, fmt="auto", decimals=None):
    """Как показать значение в ячейке."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "ИСТИНА" if value else "ЛОЖЬ"
    if isinstance(value, datetime.datetime):
        return value.strftime("%d.%m.%Y %H:%M")
    if isinstance(value, datetime.date):
        return value.strftime("%d.%m.%Y")
    if isinstance(value, (int, float)):
        number = float(value)
        if fmt == "date":
            try:
                return _days(number).strftime("%d.%m.%Y")
            except (OverflowError, ValueError):
                return "#####"
        if fmt == "pct":
            return _group(number * 100, 0 if decimals is None else decimals) + " %"
        if fmt == "money":
            return _group(number, 2 if decimals is None else decimals) + " ₸"
        if fmt == "num":
            return _group(number, 2 if decimals is None else decimals)
        if fmt == "int":
            return _group(number, 0)
        if decimals is not None:
            return _group(number, decimals)
        if number.is_integer() and abs(number) < 1e15:
            return str(int(number))
        text = f"{number:.10g}"
        return text.replace(".", ",")
    return str(value)


def _group(number, decimals):
    text = f"{abs(number):,.{int(decimals)}f}".replace(",", "\u00a0").replace(".", ",")
    return ("-" if number < 0 and float(text.replace("\u00a0", "").replace(",", ".")) else "") + text


def series(values, count):
    """Продолжить ряд: 1,2,3 → 4,5…; «Пн» → «Вт»…; текст с числом → «Пункт 4»…"""
    days = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]
    months = ["Январь", "Февраль", "Март", "Апрель", "Май", "Июнь", "Июль", "Август", "Сентябрь", "Октябрь",
              "Ноябрь", "Декабрь"]
    if not values:
        return []
    numbers = [literal(v) for v in values]
    if all(isinstance(n, (int, float)) and not isinstance(n, bool) for n in numbers):
        step = (numbers[-1] - numbers[-2]) if len(numbers) > 1 else 1
        last = numbers[-1]
        made = []
        for i in range(count):
            last = last + step
            made.append(int(last) if float(last).is_integer() else round(last, 10))
        return made
    for names in (days, months):
        if str(values[-1]) in names:
            start = names.index(str(values[-1]))
            return [names[(start + i + 1) % len(names)] for i in range(count)]
    found = re.search(r"(\d+)(?!.*\d)", str(values[-1]))
    if found:
        number = int(found.group(1))
        return [str(values[-1])[:found.start()] + str(number + i + 1) + str(values[-1])[found.end():]
                for i in range(count)]
    return [values[i % len(values)] for i in range(count)]
