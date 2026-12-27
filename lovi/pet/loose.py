"""Ответ чужого ИИ → объект, даже если JSON с огрехами: слова вокруг, несколько блоков, лишние или пропущенные
запятые, «умные» кавычки, комментарии, обрыв на полуслове. Ничего не исполняет, только читает."""
import json
import re

DEEP = 40                                       # вложенность глубже — это уже не персонаж
TOKEN = re.compile(r"""
    (?P<skip>\s+|//[^\n]*|/\*.*?(?:\*/|\Z))
   |(?P<str>"[^"\\]*(?:\\.[^"\\]*)*(?:"|\Z)|'[^'\\\n]*(?:\\.[^'\\\n]*)*(?:'|\Z)|[“„«][^”“»\\]*(?:\\.[^”“»\\]*)*(?:[”“»]|\Z))
   |(?P<num>[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?)
   |(?P<word>[^\W\d][\w-]*)
   |(?P<mark>[{}\[\]:,])
   |(?P<junk>.)""", re.S | re.X)
CLOSE = {"str": "\"'”“»"}
WORDS = {"true": True, "false": False, "null": None, "True": True, "False": False, "None": None}


class Deep(ValueError):
    pass


def unquote(word):
    body = word[1:-1] if len(word) > 1 and word[-1] in CLOSE["str"] else word[1:]
    try:
        return json.loads(f'"{body}"', strict=False)
    except (ValueError, RecursionError):
        return body


class Reader:
    """Разбирает один объект, начиная с его «{». cut — текст кончился раньше, чем всё закрылось."""

    def __init__(self, text, start):
        self.tokens, self.open, self.cut, self.end = TOKEN.finditer(text, start), [], False, len(text)
        self.held = None
        self.move()

    def move(self):
        for found in self.tokens:
            if found.lastgroup not in ("skip", "junk"):
                self.held = found.lastgroup, found.group(), found.end()
                return
        self.held = None

    def take(self):
        kind, word, self.end = self.held
        self.move()
        return kind, word

    def value(self):
        kind, word = self.take()
        if word in ("{", "["):
            return self.inside(word)
        if kind == "str":
            if len(word) < 2 or word[-1] not in CLOSE["str"]:
                self.cut = True
            return unquote(word)
        if kind == "num":
            return int(word) if len(word) < 19 and word.lstrip("+-").isdigit() else float(word)
        return WORDS.get(word, word)

    def inside(self, opened):
        closer = "}" if opened == "{" else "]"
        self.open.append(closer)
        if len(self.open) > DEEP:
            raise Deep
        made = {} if opened == "{" else []
        while True:
            if self.held is None:
                self.cut = True
                break
            word = self.held[1]
            if word == closer:
                self.take()
                break
            if word in "}]" and word in self.open:      # забыли закрыть: отдаём скобку тому, чья она
                break
            if word in ",:}]":
                self.take()
                continue
            if opened == "[":
                made.append(self.value())
                continue
            key = self.value()
            if self.held and self.held[1] == ":":
                self.take()
            if self.held and self.held[1] not in ",}]:" and isinstance(key, str):
                made[key] = self.value()
        self.open.pop()
        return made


def objects(text, most=8):
    """Все объекты, что нашлись в тексте: (объект, обрезан ли). Сначала те, что лежат в блоках кода."""
    seen = []
    pieces = [p for p in text.split("```")[1::2] if "{" in p] + [text]
    for piece in pieces[:most]:
        start = piece.find("{")
        while 0 <= start and len(seen) < most:
            reader = Reader(piece, start)
            seen.append((reader.value(), reader.cut))
            start = piece.find("{", reader.end)
    return seen
