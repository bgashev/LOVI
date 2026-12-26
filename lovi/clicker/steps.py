"""Шаги Clicker: что умеем, как это называется и как хранится на диске."""
import base64
import io
import json
import re
import sys
import uuid

from PIL import Image

from .. import store

# вид: (значок, название, пояснение)
KINDS = {
    "click": ("aim", "Нажать на место", "найдёт по картинке"),
    "double": ("twice", "Двойной клик", "тоже по картинке"),
    "right": ("menu", "Правая кнопка", "меню на месте"),
    "drag": ("drag", "Перетащить", "отсюда сюда"),
    "wheel": ("wheel", "Прокрутить", "вниз или вверх"),
    "text": ("text", "Ввести текст", "слово или абзац"),
    "keys": ("key", "Нажать клавиши", "сочетание"),
    "see": ("look", "Дождаться картинки", "пока появится на экране"),
    "wait": ("clock", "Подождать", "секунды"),
    "rec": ("rec", "Записать", "покажи, а я повторю"),
}
PLACED = ("click", "double", "right", "drag", "see")     # у кого есть место на экране
LIKE = 90            # сходство по умолчанию, %
FILE = "clicker.json"


def new(kind, **more):
    step = {"id": uuid.uuid4().hex[:10], "kind": kind}
    if kind in PLACED:
        step.update(pic="", name="", at=[0, 0], spot=[0, 0], how="pic", like=LIKE, miss="wait")
    if kind == "drag":
        step.update(to=[0, 0])
    if kind == "wheel":
        step.update(lines=-5, at=None)       # at — над каким местом крутили; None — где стоит мышь
    if kind in ("text", "keys"):
        step.update(value="")
    if kind == "wait":
        step.update(seconds=1.0)
    if kind == "rec":
        step.update(steps=[], open=False)
    step.update(more)
    return step


def pack(image):
    """Картинка места в строку: сценарий целиком лежит одним файлом."""
    out = io.BytesIO()
    image.convert("RGB").save(out, "PNG")
    return base64.b64encode(out.getvalue()).decode()


def unpack(line):
    return Image.open(io.BytesIO(base64.b64decode(line))).convert("RGB") if line else None


def sound(line):
    """Похоже ли прочитанное на надпись: слова из букв одной азбуки, а не «okla - 1ло» и не «268»."""
    words = re.findall(r"\w+", line)
    good = [w for w in words if re.fullmatch(r"[A-Za-z]{3,}|[А-Яа-яЁёӘәҒғҚқҢңӨөҰұҮүҺһІі]{2,}", w)]
    return bool(good) and sum(map(len, good)) >= .65 * sum(map(len, words))


def many(count, one, few, lots):
    if count % 10 == 1 and count % 100 != 11:
        return f"{count} {one}"
    return f"{count} {few if 2 <= count % 10 <= 4 and not 12 <= count % 100 <= 14 else lots}"


def title(step):
    kind, name = step["kind"], step.get("name", "")
    if kind == "rec":
        return f"Запись, {many(len(step['steps']), 'действие', 'действия', 'действий')}" if step["steps"] else "Запись"
    if name:
        verb = {"click": "Нажать", "double": "Двойной клик", "right": "Правой кнопкой", "drag": "Перетащить", "see": "Дождаться"}.get(kind)
        return f"{verb} «{name}»" if verb else KINDS[kind][1]
    if kind == "wheel":
        return "Прокрутить вниз" if step["lines"] < 0 else "Прокрутить вверх"
    return KINDS[kind][1]


def seconds(value):
    return f"{value:g}".replace(".", ",") + " с"


WORDS = {"ctrl": "Ctrl", "alt": "Alt", "shift": "Shift", "win": "Win", "enter": "Enter", "tab": "Tab", "esc": "Esc", "space": "Пробел", "backspace": "Backspace", "delete": "Delete",
         "left": "Влево", "right": "Вправо", "up": "Вверх", "down": "Вниз", "pageup": "Page Up", "pagedown": "Page Down", "home": "Home", "end": "End", "insert": "Insert"}
if sys.platform == "darwin":
    WORDS.update(ctrl="Command", win="Control", alt="Option")


def caps(combo):
    """«ctrl+shift+s» → как написано на клавишах."""
    return [WORDS.get(one, one.upper()) for one in combo.split("+") if one]


def under(step):
    kind = step["kind"]
    if kind == "text":
        return step["value"].replace("\n", " ") or "текст не задан"
    if kind == "keys":
        return ", ".join(" + ".join(caps(one)) for one in step["value"].splitlines()) or "сочетание не задано"
    if kind == "wait":
        return seconds(step["seconds"])
    if kind == "wheel":
        return many(abs(step["lines"]), "строка", "строки", "строк")
    if kind == "rec":
        return ("нажми, чтобы свернуть" if step["open"] else "нажми, чтобы раскрыть") if step["steps"] else "ещё не записано"
    if not step["pic"] and step["how"] == "pic":
        return "место не выбрано"
    if step["how"] == "xy":
        return f"по точке {step['at'][0]} × {step['at'][1]}"
    # обычное не повторяем в каждой строке: пишем только то, что человек настроил сам
    own = [f"сходство {step['like']}%"] * (step["like"] != LIKE) + {"skip": ["не найду, пропущу"], "stop": ["не найду, остановлюсь"]}.get(step["miss"], [])
    return ", ".join(own) if own and kind != "see" else "жду до 30 секунд" if kind == "see" else "найду по картинке"


def ready(step):
    """Чего не хватает шагу, чтобы его выполнить; пустая строка — всё на месте."""
    kind = step["kind"]
    if kind in PLACED and step["how"] == "pic" and not step["pic"] or kind in PLACED and step["how"] == "xy" and step["at"] == [0, 0]:
        return "место не выбрано"
    if kind == "drag" and step["to"] == [0, 0]:
        return "не выбрано, куда тащить"
    if kind == "text" and not step["value"]:
        return "текст не задан"
    if kind == "keys" and not step["value"]:
        return "сочетание не задано"
    if kind == "rec" and not step["steps"]:
        return "запись пустая"
    return ""


def flat(steps):
    """[(номер шага в списке, номер внутри записи или None, шаг)] — в том порядке, как играть."""
    out = []
    for n, step in enumerate(steps):
        if step["kind"] == "rec":
            out += [(n, k, one) for k, one in enumerate(step["steps"])]
        else:
            out.append((n, None, step))
    return out


# --- на диске ---------------------------------------------------------------------------
def load():
    """[{id, name, times, steps}] — все сценарии. Битый файл не роняет инструмент."""
    try:
        body = json.loads((store.data_dir() / FILE).read_text(encoding="utf-8"))
        made = [clean(one) for one in body["all"]]
        return [one for one in made if one]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def clean(one):
    try:
        steps = [mended(s) for s in one["steps"] if s.get("kind") in KINDS]
        return {"id": str(one["id"]), "name": str(one["name"])[:80], "times": max(0, min(9999, int(one.get("times", 1)))), "steps": steps}
    except (KeyError, TypeError, ValueError, AttributeError):
        return None


def mended(step):
    whole = new(step["kind"])
    whole.update({k: v for k, v in step.items() if k in whole})
    if whole.get("name") and not sound(whole["name"]):         # прежние версии сохраняли и недочитанное: «okla - 1ло»
        whole["name"] = ""
    if whole["kind"] == "rec":
        whole["steps"] = [mended(s) for s in whole["steps"] if s.get("kind") in KINDS and s.get("kind") != "rec"]
    return whole


def save(everything):
    path = store.data_dir() / FILE
    part = path.with_suffix(".part")
    part.write_text(json.dumps({"all": everything}, ensure_ascii=False), encoding="utf-8")
    part.replace(path)
