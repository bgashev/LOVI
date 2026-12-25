"""Данные для своих виджетов: сама страница в сеть не ходит, просит программу. Без Qt.

Отдаём только чтение (GET) по https с адресов, которые прямо написаны в коде виджета и показаны человеку.
Ни кук, ни доступа к домашней сети, ни больших файлов."""
import ipaddress
import json
import re
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

LIMIT = 1_000_000          # байт ответа
FRESH = 60                 # с: повторный вопрос отвечаем из памяти
OFTEN = 40                 # запросов в минуту на все виджеты
KEEP = 20_000              # знаков памяти у одного виджета
_cache, _times, _gate = {}, [], threading.Lock()
LIVE = re.compile(r"погод|ощущается|температур|осадк|weather|курс\w* (?:валют|доллар|евро|тенге)|валют|биткоин|bitcoin|крипт|котиров|акци[ий]\b|новост|пробк", re.I)


class Refused(Exception):
    """Адрес или ответ не годится; текст покажем виджету."""


def hosts(code):
    """Адреса, к которым виджет обращается через программу."""
    if "lovi.get" not in code:
        return []
    found = re.findall(r"https://([a-z0-9](?:[a-z0-9.-]*[a-z0-9])?\.[a-z]{2,})(?=[/:?\"'`]|$)", code, re.I)
    return sorted({h.lower() for h in found} - {"www.w3.org"})[:6]


def invents(code, idea=""):
    """Виджет про живые данные, а брать их неоткуда: значит, числа выдуманы."""
    seen = re.sub(r"<style.*?</style>", " ", code, flags=re.I | re.S) + " " + idea
    return bool(LIVE.search(seen)) and not hosts(code)


def check(url, allowed):
    parts = urllib.parse.urlsplit(url)
    name = (parts.hostname or "").lower()
    if parts.scheme != "https" or parts.username or parts.port not in (None, 443):
        raise Refused("Можно только https")
    if name not in allowed:
        raise Refused(f"Адреса {name} нет в коде виджета")
    try:
        found = {item[4][0] for item in socket.getaddrinfo(name, 443, type=socket.SOCK_STREAM)}
    except OSError:
        raise Refused("Нет связи") from None
    if any(not ipaddress.ip_address(a.split("%")[0]).is_global for a in found):
        raise Refused("В домашнюю сеть виджетам нельзя")


class Same(urllib.request.HTTPRedirectHandler):
    """Переадресация — только туда же, куда разрешено."""

    def __init__(self, allowed):
        self.allowed = allowed

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check(newurl, self.allowed)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def tidy(url):
    """Кириллица в адресе (город) — в проценты."""
    parts = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit(parts._replace(path=urllib.parse.quote(parts.path, safe="/%:@,;=+$!*'()~"),
                                                  query=urllib.parse.quote(parts.query, safe="=&%:@,;+$!*'()/?~[]"), fragment=""))


def get(url, allowed, opener=None):
    """Текст ответа. Ошибка — Refused с понятными словами."""
    url = tidy(str(url)[:2000])
    now = time.monotonic()
    with _gate:
        kept = _cache.get(url)
        if kept and now - kept[0] < FRESH:
            return kept[1]
        _times[:] = [t for t in _times if now - t < 60]
        if len(_times) >= OFTEN:
            raise Refused("Слишком частые запросы, подожди минуту")
        _times.append(now)
    check(url, allowed)
    if opener is None:
        from ..appupdate import certificates
        opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=certificates()), Same(allowed)).open
    try:
        with opener(urllib.request.Request(url, headers={"User-Agent": "LOVI-Studio widget", "Accept": "application/json, text/*;q=.9"}), timeout=15) as answer:
            body = answer.read(LIMIT + 1)
    except Refused:
        raise
    except urllib.error.HTTPError as error:
        raise Refused(f"Сервис ответил {error.code}") from None
    except (OSError, ValueError):
        raise Refused("Нет связи") from None
    if len(body) > LIMIT:
        raise Refused("Ответ слишком большой")
    words = body.decode("utf-8", "replace")
    with _gate:
        _cache[url] = time.monotonic(), words
        while len(_cache) > 60:
            _cache.pop(next(iter(_cache)))
    return words


def clean(kept):
    """Память виджета: любой JSON, но небольшой. None — не годится."""
    try:
        line = json.dumps(kept, ensure_ascii=False)
    except (TypeError, ValueError):
        return None
    return json.loads(line) if len(line) <= KEEP else None
