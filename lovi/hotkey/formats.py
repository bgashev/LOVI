"""«Сделай жирным» везде одинаково. Узел смотрит, в какой программе человек, и делает так, как принято там:
свои клавиши программы, значки разметки (WhatsApp) или, где оформления нет вовсе, особые знаки Unicode."""
import re

from . import system, textwork
from .system import Trouble

KINDS = (("bold", "Жирный"), ("italic", "Курсив"), ("under", "Подчеркнуть"), ("strike", "Зачеркнуть"), ("super", "Верхний индекс, м²"), ("sub", "Нижний индекс, H₂O"),
         ("mono", "Моноширинный"), ("spoiler", "Спойлер"), ("quote", "Цитата"), ("mark", "Выделить маркером"), ("bigger", "Крупнее"), ("smaller", "Мельче"),
         ("left", "По левому краю"), ("middle", "По центру"), ("right", "По правому краю"), ("list", "Список с точками"), ("clear", "Снять оформление"))
WORD = {"bold": "ctrl+b", "italic": "ctrl+i", "under": "ctrl+u", "super": "ctrl+shift+plus", "sub": "ctrl+plus", "left": "ctrl+l", "middle": "ctrl+e",
        "right": "ctrl+r", "list": "ctrl+shift+l", "clear": "ctrl+space"}
# чего нет среди клавиш Word (или язык меню мешает), делаем через саму программу
INSIDE = {"strike": "$f=$a.Selection.Font; $f.StrikeThrough = 9999998", "mark": "$r=$a.Selection.Range; $r.HighlightColorIndex = $(if ($r.HighlightColorIndex -eq 7) {0} else {7})",
          "bigger": "$a.Selection.Font.Grow()", "smaller": "$a.Selection.Font.Shrink()"}
# программа (часть имени) → клавиши. «*_» — чем обернуть текст
APPS = (
    ("winword", WORD), ("outlook", {**WORD, "list": "ctrl+shift+l"}),
    ("excel", {"bold": "ctrl+b", "italic": "ctrl+i", "under": "ctrl+u", "strike": "ctrl+5"}),
    ("powerpnt", {"bold": "ctrl+b", "italic": "ctrl+i", "under": "ctrl+u", "super": "ctrl+shift+plus", "sub": "ctrl+plus", "left": "ctrl+l", "middle": "ctrl+e",
                  "right": "ctrl+r", "bigger": "ctrl+shift+period", "smaller": "ctrl+shift+comma", "clear": "ctrl+space"}),
    ("telegram", {"bold": "ctrl+b", "italic": "ctrl+i", "under": "ctrl+u", "strike": "ctrl+shift+x", "mono": "ctrl+shift+m", "spoiler": "ctrl+shift+p",
                  "quote": "ctrl+shift+period", "clear": "ctrl+shift+n"}),
    ("whatsapp", {"bold": "*_", "italic": "__", "strike": "~_", "mono": "```_"}),
    ("discord", {"bold": "ctrl+b", "italic": "ctrl+i", "under": "ctrl+u", "strike": "~~_", "mono": "`_", "spoiler": "||_"}),
    ("slack", {"bold": "ctrl+b", "italic": "ctrl+i", "strike": "ctrl+shift+x", "mono": "ctrl+shift+c", "quote": "ctrl+shift+9", "list": "ctrl+shift+8"}),
    ("notion", {"bold": "ctrl+b", "italic": "ctrl+i", "under": "ctrl+u", "strike": "ctrl+shift+s", "mono": "ctrl+e"}),
    ("obsidian", {"bold": "ctrl+b", "italic": "ctrl+i", "strike": "~~_", "mark": "==_", "mono": "`_"}),
    ("photoshop", {"bold": "ctrl+shift+b", "italic": "ctrl+shift+i", "under": "ctrl+shift+u", "strike": "ctrl+shift+slash", "bigger": "ctrl+shift+period",
                   "smaller": "ctrl+shift+comma", "left": "ctrl+shift+l", "middle": "ctrl+shift+c", "right": "ctrl+shift+r"}),
    ("coreldr", {"bold": "ctrl+b", "italic": "ctrl+i", "under": "ctrl+u", "left": "ctrl+l", "middle": "ctrl+e", "right": "ctrl+r"}),
    ("wordpad", {"bold": "ctrl+b", "italic": "ctrl+i", "under": "ctrl+u", "left": "ctrl+l", "middle": "ctrl+e", "right": "ctrl+r"}),
    ("microsoft word", WORD), ("microsoft powerpoint", {"bold": "ctrl+b", "italic": "ctrl+i", "under": "ctrl+u", "left": "ctrl+l", "middle": "ctrl+e", "right": "ctrl+r"}))
BROWSERS = ("chrome", "msedge", "firefox", "opera", "browser", "brave", "vivaldi", "arc")
GOOGLE = {"bold": "ctrl+b", "italic": "ctrl+i", "under": "ctrl+u", "strike": "alt+shift+5", "super": "ctrl+period", "sub": "ctrl+comma", "left": "ctrl+shift+l",
          "middle": "ctrl+shift+e", "right": "ctrl+shift+r", "bigger": "ctrl+shift+period", "smaller": "ctrl+shift+comma", "list": "ctrl+shift+8", "clear": "ctrl+backslash"}
SITES = ((r"google (docs|документы|slides|презентац)|google құжат", GOOGLE), (r"gmail", {**GOOGLE, "strike": "alt+shift+5"}),
         (r"telegram", dict(APPS[4][1])), (r"whatsapp", dict(APPS[5][1])), (r"notion", dict(APPS[8][1])), (r"discord", dict(APPS[6][1])), (r"slack", dict(APPS[7][1])))
SUPER = str.maketrans("0123456789+-=()ni", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱ")
SUB = str.maketrans("0123456789+-=()", "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎")


def letters(text, upper, lower, digit=None):
    """Латиница и цифры особыми знаками; кириллицы среди них в Unicode нет."""
    def one(c):
        if "A" <= c <= "Z":
            return chr(upper + ord(c) - 65)
        if "a" <= c <= "z":
            return chr(lower + ord(c) - 97)
        return chr(digit + ord(c) - 48) if digit and "0" <= c <= "9" else c
    return "".join(map(one, text))


def over(text, sign):
    """Черта сквозь буквы или под ними: знак после каждой буквы. Уже есть — снимаем."""
    return text.replace(sign, "") if sign in text else "".join(c + sign if c not in "\n\r" else c for c in text)


def signs(kind, text):
    """Оформление там, где его не бывает: Instagram, Блокнот, имена файлов. None — так нельзя."""
    if kind == "strike":
        return over(text, "\u0336")
    if kind == "under":
        return over(text, "\u0332")
    if kind in ("super", "sub"):
        table = SUPER if kind == "super" else SUB
        made = re.sub(r"(?<=[A-Za-zА-Яа-я)])\d+", lambda m: m[0].translate(table), text) if re.search(r"[A-Za-zА-Яа-я)]\d", text) else text.translate(table)
        return made if made != text else None
    if kind == "list":
        return textwork.bullets(text)
    if kind == "quote":
        return "\n".join("> " + line for line in text.split("\n"))
    if kind == "clear":
        return re.sub("[\u0336\u0332]", "", text)
    if kind in ("bold", "italic", "mono") and not re.search("[а-яёА-ЯЁ]", text):
        return letters(text, *{"bold": (0x1D5D4, 0x1D5EE, 0x1D7EC), "italic": (0x1D608, 0x1D622), "mono": (0x1D670, 0x1D68A, 0x1D7F6)}[kind])
    return None


def way(kind, program, title):
    """Как это делают здесь: ("keys", клавиши), ("wrap", знаки), ("word", команда) или ("signs", "")."""
    table = next((t for name, t in APPS if name in program), None)
    if table is None and any(b in program for b in BROWSERS):
        table = next((t for pattern, t in SITES if re.search(pattern, title.lower())), None)
        if table is None:                   # незнакомый сайт: Ctrl+B понимают почти все редакторы, остальное — нет
            table = {"bold": "ctrl+b", "italic": "ctrl+i", "under": "ctrl+u"} if not re.search(r"instagram|threads|tiktok", title.lower()) else {}
    if ("winword" in program or program == "microsoft word") and kind in INSIDE:
        return "word", INSIDE[kind]
    got = (table or {}).get(kind)
    if got:
        return ("wrap", got[:-1]) if got.endswith("_") else ("keys", got)
    return "signs", ""


NAMES = dict(KINDS)


def run(ctx, args):
    kind = args.get("how", "bold")
    how, what = way(kind, ctx.program, ctx.title)
    if how == "word" and system.MAC:
        if kind != "strike":
            raise Trouble(f"«{NAMES[kind]}» в Word на Mac включается только на его панели")
        how, what = "keys", "ctrl+shift+x"
    if how == "keys":
        system.hands_off()
        system.press(what)
        return ctx.touched()
    if how == "word":
        ctx.touched()
        code, _ = system.powershell("$a=[Runtime.InteropServices.Marshal]::GetActiveObject('Word.Application'); " + what)
        if code:
            raise Trouble("Word не ответил: щёлкни в документе и попробуй ещё раз")
        return None
    text = ctx.selection()
    if how == "wrap":
        return ctx.replace(textwork.wrap(text, what, what))
    if "coreldr" in ctx.program:
        raise Trouble(f"«{NAMES[kind]}» в CorelDRAW включается только на его панели")
    made = signs(kind, text)
    if made is None:
        raise Trouble("в этой программе нет оформления текста, а у русских букв нет жирных и наклонных двойников" if kind in ("bold", "italic", "mono")
                      else f"«{NAMES[kind]}» здесь не поддерживается")
    return ctx.replace(made)
