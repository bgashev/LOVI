"""Сокращения: «=адрес» на месте становится полным адресом. Одно: {id, key, text, note, on}.

Начинается со знака («=адрес») — разворачивается сразу, как дописал. Из одних букв («спсб») — после пробела, чтобы не
ломать обычные слова. Раскладка не важна: «=flhtc» тоже сработает."""
import json
import os
import re
import uuid

from .. import store
from . import textwork

MOST, LONG = 200, 4000
OPEN = "(«\"“["
IDEAS = (("=адрес", "г. Павлодар, ул. …, дом …", "Полный адрес"), ("=рекв", "ИП …\nИИН …\nБанк …\nСчёт …", "Реквизиты"),
         ("=привет", "Здравствуйте, {ответ}! Спасибо за заявку. Срок 2 рабочих дня, макет пришлю до {курсор}.", "Ответ клиенту"),
         ("=дата", "{дата}", "Сегодняшнее число"), ("=жду", "Макет готов, посмотрите, пожалуйста. Если всё верно, напишите «Согласовано», и отдаю в печать.", "Согласование макета"))


def path():
    return store.data_dir() / "hotkey_short.json"


def tidy(one):
    return {"id": str(one.get("id") or uuid.uuid4().hex[:10]), "key": re.sub(r"\s", "", str(one.get("key", "")))[:24], "text": str(one.get("text", ""))[:LONG],
            "note": str(one.get("note", ""))[:60], "on": bool(one.get("on", True))}


def load():
    try:
        return [tidy(one) for one in json.loads(path().read_text("utf-8")) if isinstance(one, dict)][:MOST]
    except (OSError, ValueError, TypeError):
        return []


def save(all_):
    spare = path().with_suffix(".new")
    spare.write_text(json.dumps(all_, ensure_ascii=False, indent=1), "utf-8")
    os.replace(spare, path())


def signed(key):
    return bool(key) and not key[0].isalnum()


def why_not(one, all_):
    """Почему сокращение не сработает; пусто — всё хорошо."""
    key = one["key"]
    if not key:
        return "Придумай сокращение, например =адрес"
    if len(key) < (2 if signed(key) else 3):
        return "Слишком коротко: будет срабатывать случайно"
    if any(o["id"] != one["id"] and o["key"].lower() == key.lower() for o in all_):
        return "Такое сокращение уже есть"
    if not one["text"]:
        return "Впиши, во что его развернуть"
    return ""


def spellings(word):
    """То, что набрано, и то же самое в другой раскладке. Знак в начале одинаковый в обеих."""
    word = word.lower().lstrip(OPEN)
    head = word[:1] if signed(word) else ""
    return {word, head + textwork.swap_layout(word[len(head):]).lower()}


def match(word, live, done=False):
    """Какое сокращение набрано. done — человек уже нажал пробел."""
    if len(word) < 2:
        return None
    seen = spellings(word)
    for one in live:
        key = one["key"].lower()
        if key in seen and (done or signed(key) and not any(o["key"].lower() != key and o["key"].lower().startswith(key) for o in live)):
            return one
    return None


def typed(word):
    """Сколько букв стереть: скобка или кавычка перед сокращением остаётся."""
    return len(word.lstrip(OPEN))
