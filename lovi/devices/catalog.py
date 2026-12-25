"""Каталог поручений. Всё умещается в строку текста: файлы между компьютерами через сервер не ходят.

Новое поручение — одна строка в GIVE и, если нужно, ветка в plan(). На экране, в поле и в LOVI AI оно
появится само."""
import os
import re

LIMIT = 8000     # знаков в одном поручении


class Give:
    def __init__(self, key, icon, title, hint, *steps):
        self.key, self.icon, self.title, self.hint, self.steps = key, icon, title, hint, steps


GIVE = {g.key: g for g in (
    Give("vid", "video", "Видео", "Ссылка на видео", {"do": "download", "what": "video"}),
    Give("snd", "note", "Звук", "Ссылка, возьму только звук", {"do": "download", "what": "audio"}),
    Give("min", "nomic", "Минус", "Ссылка на песню, уберу голос", {"do": "download", "what": "audio"}, {"do": "minus", "keep": "minus"}),
    Give("txt", "text", "В текст", "Ссылка, расшифрую речь", {"do": "download", "what": "audio"}, {"do": "transcribe"}),
    Give("tor", "magnet", "Торрент", "Magnet или файл .torrent"),
    Give("web", "globe", "Открыть", "Адрес сайта"),
    Give("buf", "clip", "В буфер", "Текст, он окажется в буфере там"),
    Give("msg", "ask", "Записка", "Текст появится на экране"))}
LINKED = ("vid", "snd", "min", "txt")
ACTS = ("set", "after", "off", "stop", "sleep", "lock", "mute", "drop", "update")     # питание и звук: только тому, кто на связи
LINK = re.compile(r"https?://[^\s<>\"']+", re.I)


class Wrong(Exception):
    """Поручение не собрать; текст показываем человеку."""


class Locked(Wrong):
    """Нужен PIN."""


def site(text):
    """Адрес сайта из того, что написали. Только http и https."""
    text = text.strip()
    if re.fullmatch(r"[\w-]+(\.[\w-]+)+(/\S*)?", text):
        text = "https://" + text
    found = LINK.fullmatch(text)
    return found[0] if found else ""


def check(key, text):
    """Текст поручения, готовый к отправке."""
    text = text.strip()
    if key not in GIVE:
        raise Wrong("такого поручения нет")
    if not text:
        raise Wrong(GIVE[key].hint)
    if len(text) > LIMIT:
        raise Wrong("слишком длинно для поручения")
    if key == "tor":
        if not re.match(r"magnet:\?\S*xt=urn:bt", text, re.I) or re.search(r"\s", text):
            raise Wrong("это не magnet-ссылка")
    elif key in LINKED or key == "web":
        text = site(text)
        if not text:
            raise Wrong("тут нужна ссылка")
    return text


def title(key, text):
    """Как назвать дело в списке."""
    if key == "tor":
        from urllib.parse import parse_qs, urlsplit
        name = parse_qs(urlsplit(text).query).get("dn", [""])[0]
        return name[:60] or "Раздача по magnet"
    return re.sub(r"^https?://(www\.)?", "", text)[:60]


def guess(text):
    """Что человек имел в виду: (вид, ключ, значение, подпись кнопки)."""
    text = text.strip()
    if not text:
        return None
    low = text.lower().replace("ё", "е")
    if low.startswith("magnet:"):
        return "give", "tor", text, "Торрент"
    link = LINK.search(text)
    if link:
        rest = (low[:link.start()] + low[link.end():])
        key = ("min" if re.search(r"минус|вокал|голос", rest) else "txt" if re.search(r"текст|расшифр", rest) else
               "snd" if re.search(r"звук|песн|музык|mp3|аудио", rest) else "web" if re.search(r"откр", rest) else "vid")
        return "give", key, link[0], {"vid": "Скачать", "web": "Открыть"}.get(key, GIVE[key].title)
    if re.search(r"\b(не выключ|отмен)", low):
        return "act", "stop", None, "Не выключать"
    power = re.search(r"выключ|отбой|погас", low)
    if re.search(r"(когда|как|после)\s.*(доделае|закончи|дел\b|скача)|доделай", low):
        return "act", "after", True, "После дел"
    long_ = re.search(r"(\d+)\s*(мин|час|ч\b)", low)
    if power and (long_ or "полчаса" in low or re.search(r"через час\b", low)):
        minutes = (30 if "полчаса" in low else 60) if not long_ else int(long_[1]) * (1 if long_[2] == "мин" else 60)
        if 1 <= minutes <= 720:
            return "act", "set", minutes, "Через " + span(minutes)
    if re.search(r"обнови", low):
        return "act", "update", None, "Обновить LOVI"
    if re.search(r"\bспать|усни|усып", low):
        return "act", "sleep", None, "Усыпить"
    if re.search(r"заблокир|на замок", low):
        return "act", "lock", None, "Заблокировать"
    if power and len(low) < 40:
        return "act", "off", None, "Выключить"
    return "give", "msg", text, "Записка"


def span(minutes):
    if minutes < 60:
        return f"{minutes} мин"
    return f"{minutes // 60} ч" + (f" {minutes % 60} мин" if minutes % 60 else "")


def magnet(path):
    """Файл .torrent → magnet. Сам файл остаётся на этом компьютере."""
    try:
        from ..torrent import engine
    except Exception:
        raise Wrong("торренты на этом компьютере не работают") from None
    try:
        params = engine.parse(path)
    except ValueError as problem:
        raise Wrong(str(problem)) from None
    if params.ti is None:
        raise Wrong("это не торрент-файл")
    if params.ti.priv():
        raise Wrong("Закрытый трекер: по magnet такая раздача не скачается. Передай сам файл через LOVI Drop")
    params.name = params.ti.name()
    line = engine.lt.make_magnet_uri(params)
    if len(line) > LIMIT:            # десятки трекеров: хватит первых
        head, *trackers = line.split("&tr=")
        while trackers and len("&tr=".join([head, *trackers])) > LIMIT:
            trackers.pop()
        line = "&tr=".join([head, *trackers])
    return line


def is_torrent(path):
    return os.path.isfile(path) and path.lower().endswith(".torrent")
