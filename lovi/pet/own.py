"""Свои персонажи: разобрать ответ ИИ, сохранить на диск, добавить к остальным."""
import json
import re
import uuid

from .. import store
from . import body, kin, signs

FILE = "heroes.json"
MOST, HEAVY = 24, 400_000


def read(words):
    """Ответ ИИ → чистое описание. Обёртка, пояснения и запятые в конце не мешают."""
    if len(words) > HEAVY:
        raise kin.Bad("Ответ слишком большой")
    words = words.translate({0x201c: '"', 0x201d: '"', 0xfeff: None, 0xa0: " "})
    start, end = words.find("{"), words.rfind("}")
    if start < 0 or end < start:
        raise kin.Bad("Это не похоже на персонажа: нужен ответ ИИ целиком, от { до }")
    words = words[start:end + 1]
    for attempt in (words, re.sub(r",(\s*[}\]])", r"\1", re.sub(r"(?m)^\s*//.*$|(?<=[,\[{\]}])\s*//.*$", "", words))):
        try:
            return kin.check(json.loads(attempt))
        except json.JSONDecodeError:
            continue
        except RecursionError:
            raise kin.Bad("Ответ устроен слишком сложно") from None
    raise kin.Bad("Ответ обрезан или с ошибкой. Попроси ИИ прислать его ещё раз целиком")


def looks_like(words):
    """Похоже на ответ с персонажем: по буферу обмена решаем, подсветить ли кнопку."""
    return 400 < len(words) <= HEAVY and all(f'"{k}"' in words for k in ("parts", "acts", "colors"))


def path():
    return store.data_dir() / FILE


def mine():
    return body.HEROES[body.READY:]


def load():
    """Прочитать с диска. Испорченного пропускаем, остальные живут."""
    try:
        kept = json.loads(path().read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        kept = []
    found = []
    for one in kept if isinstance(kept, list) else []:
        try:
            key = str(one["key"])
            if key.startswith("own-") and key not in [h.key for h in found]:
                found.append(kin.hero(key, kin.check(one["data"])))
        except (kin.Bad, KeyError, TypeError, AttributeError, RecursionError):
            continue
    body.HEROES[body.READY:] = found[:MOST]
    for one in mine():
        signs.hang(one)


def save():
    rows = [{"key": h.key, "data": {k: v for k, v in h.data.items() if not k.startswith("_")}} for h in mine()]
    part = path().with_suffix(".part")
    part.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    part.replace(path())


def put(data, key=""):
    """Новый или исправленный. Отдаёт его имя-ключ."""
    key = key or "own-" + uuid.uuid4().hex[:8]
    made = kin.hero(key, data)
    place = next((n for n, h in enumerate(body.HEROES) if h.key == key), None)
    if place is not None:
        body.HEROES[place] = made
    else:
        if len(mine()) >= MOST:
            raise kin.Bad(f"Своих уже {MOST}. Удали кого-нибудь")
        body.HEROES.append(made)
    signs.hang(made)
    save()
    return key


def drop(key):
    body.HEROES[body.READY:] = [h for h in mine() if h.key != key]
    save()


load()
