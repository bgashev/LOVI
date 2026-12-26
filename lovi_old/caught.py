"""«Уже ловили»: память о скачанном. Переживает очистку «Улова»."""
import os
import re
import time
from urllib.parse import parse_qsl, urlencode, urlparse

from . import engine, store

NAME = "caught.json"
LIMIT = 3000  # роликов и постов
MONTHS = ("янв", "фев", "мар", "апр", "мая", "июн",
          "июл", "авг", "сен", "окт", "ноя", "дек")
# хвосты, которые добавляет кнопка «Поделиться»: файл от них не меняется
TRACKING = {"si", "feature", "igsh", "igshid", "img_index", "is_from_webapp", "sender_device",
            "fbclid", "ref", "ref_src", "s", "t", "pp", "share_id", "_r", "_t"}


def media_key(url) -> str:
    """Одинаковый для разных ссылок на одно и то же."""
    parsed = urlparse(url)
    platform = engine.platform_of(url)
    host = (parsed.hostname or "").lower()
    path = parsed.path.rstrip("/")
    query = dict(parse_qsl(parsed.query))
    if platform == "YouTube":
        found = re.match(r"/(?:shorts|live|embed)/([\w-]{6,})", path)
        ident = (path[1:] if host.endswith("youtu.be") else
                 found[1] if found else query.get("v") if path == "/watch" else "")
        if ident:
            return f"youtube:{ident}"
    if platform == "Instagram":
        found = re.search(r"/(?:p|reel|reels|tv)/([\w-]+)", path)
        if found:
            return f"instagram:{found[1]}"
    if platform == "TikTok":
        found = re.search(r"/(?:video|photo)/(\d+)", path)
        if found:
            return f"tiktok:{found[1]}"
    if platform in ("X",):
        found = re.search(r"/status/(\d+)", path)
        if found:
            return f"x:{found[1]}"
    rest = sorted((k, v) for k, v in query.items()
                  if k not in TRACKING and not k.startswith("utm_"))
    host = host.removeprefix("www.").removeprefix("m.")
    return host + path + ("?" + urlencode(rest) if rest else "")


def _alive(entry):
    return [f for f in entry.get("files") or [] if os.path.isfile(f)]


def remember(url, key, label, files, at=0.0) -> None:
    if not url or not files:
        return
    memory = store._read(NAME, {})
    ident = media_key(url)
    entries = [e for e in memory.pop(ident, []) if e.get("key") != key]
    entries.insert(0, {"key": key, "label": label, "files": [str(f) for f in files],
                       "at": at or time.time()})
    memory[ident] = entries  # свежее — в конце
    for old in list(memory)[:-LIMIT]:
        del memory[old]
    try:
        store._write(NAME, memory)
    except OSError:
        pass


def find(url) -> list:
    """Что по этой ссылке уже лежит на диске: свежее первым."""
    entries = store._read(NAME, {}).get(media_key(url)) or []
    found = [dict(e, files=_alive(e)) for e in entries if isinstance(e, dict) and _alive(e)]
    return sorted(found, key=lambda e: e.get("at") or 0, reverse=True)


def seed(records) -> None:
    """Первый запуск: переносим то, что уже есть в «Улове»."""
    if (store.data_dir() / NAME).exists():
        return
    for record in reversed(list(records)):
        if record.get("status") == "done" and not record.get("playlist"):
            remember(record.get("url"), record.get("key") or record.get("quality"),
                     record.get("label"), record.get("files"), record.get("at"))


def when(at, now=None) -> str:
    then, today = time.localtime(at), time.localtime(now)
    days = (time.mktime(today[:3] + (12, 0, 0, 0, 0, -1))
            - time.mktime(then[:3] + (12, 0, 0, 0, 0, -1))) / 86400
    if round(days) == 0:
        return "сегодня"
    if round(days) == 1:
        return "вчера"
    year = "" if then.tm_year == today.tm_year else f" {then.tm_year}"
    return f"{then.tm_mday} {MONTHS[then.tm_mon - 1]}{year}"
