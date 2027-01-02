"""Музыка из интернета для Cut: открытый каталог Openverse (Jamendo, Freesound, Викисклад) и фонотека Кевина Маклауда
(incompetech.com, всё под CC BY 4.0). Ключи не нужны.

Берём только то, что можно ставить в свои ролики, в том числе рекламные: CC BY (нужна подпись автора), CC0 и общественное
достояние. CC BY-SA не показываем: с такой музыкой весь ролик пришлось бы отдавать под той же лицензией.
Каталог просит не частить, поэтому ищем только по нажатию и помним ответы до закрытия программы."""
import hashlib
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from ..store import data_dir
from .model import write

HOME = "https://api.openverse.org/v1/audio/"
AGENT = "LOVI Studio (https://lovi.voob.kz)"
FREE = {"by": "CC BY", "cc0": "CC0", "pdm": "Общественное достояние"}
MOST = 90 * 2 ** 20
MOODS = (("Спокойная", "calm ambient"), ("Бодрая", "upbeat"), ("Кино", "cinematic"), ("Реклама", "corporate"), ("Лоу-фай", "lofi"), ("Фортепиано", "piano"), ("Гитара", "acoustic guitar"), ("Электроника", "electronic"),
         ("Хип-хоп", "hip hop beat"), ("Рок", "rock"), ("Весёлая", "funny happy"), ("Грустная", "sad"), ("Эпичная", "epic"), ("Новогодняя", "christmas"),
         ("Джаз", "jazz"), ("Классика", "classical"), ("Драма", "dramatic"), ("Тревога", "suspense"), ("Комедия", "comedy"), ("Мистика", "mysterious"), ("Восток", "oriental"), ("Романтика", "romantic"), ("Спорт", "sport"), ("Детская", "children"), ("Космос", "space"), ("Ретро", "retro"))
SHELF = "https://incompetech.com/music/royalty-free/pieces.json"
SHEET = 20                          # сколько песен фонотеки на одной порции
# как слова запроса называются в пометках фонотеки
NEAR = {"calm": ("calm", "calming", "relaxed"), "quiet": ("calm", "calming", "relaxed"), "ambient": ("calming", "mystical", "ambient", "pad"), "upbeat": ("uplifting", "bright", "bouncy"), "happy": ("bright", "uplifting", "bouncy"),
        "sad": ("somber", "sad"), "cinematic": ("epic", "cinematic", "dramatic"), "corporate": ("corporate", "uplifting", "bright"), "lofi": ("lofi", "lo-fi", "grooving"), "electronic": ("synth", "electronic"),
        "hip": ("hip hop", "grooving"), "hop": ("hip hop",), "beat": ("drum", "grooving"), "rock": ("rock", "electric guitar", "distort"), "funny": ("humorous", "bouncy", "comedy"), "comedy": ("humorous", "comedy"),
        "dramatic": ("intense", "dramatic", "dark"), "suspense": ("eerie", "unnerving", "suspense"), "horror": ("eerie", "unnerving", "horror"), "mysterious": ("mysterious", "mystical", "eerie"), "christmas": ("christmas", "jingle", "sleigh"),
        "romantic": ("romantic", "love"), "sport": ("action", "driving"), "workout": ("action", "driving", "aggressive"), "energetic": ("driving", "action", "bright"), "fast": ("driving", "action"), "slow": ("calm", "slow"),
        "background": ("relaxed", "calming"), "children": ("children", "playful", "xylophone", "ukulele"), "oriental": ("sitar", "oud", "eastern", "middle east"), "classical": ("classical", "orchestra", "strings"), "space": ("space", "synth"), "retro": ("retro", "8-bit", "chiptune")}
# каталог понимает только английский: жанры и настроения переводим по началу слова
WORDS = {"споко": "calm", "тих": "quiet", "бодр": "upbeat", "весел": "happy", "груст": "sad", "печал": "sad", "кино": "cinematic", "эпич": "epic", "реклам": "corporate", "бизнес": "corporate", "фортепиа": "piano", "пианин": "piano",
         "роял": "piano", "гитар": "guitar", "скрип": "violin", "виолонч": "cello", "барабан": "drums", "флейт": "flute", "саксоф": "saxophone", "труб": "trumpet", "орган": "organ", "оркестр": "orchestra", "хор": "choir",
         "электрон": "electronic", "танц": "dance", "хаус": "house", "техно": "techno", "дабстеп": "dubstep", "хип": "hip", "хоп": "hop", "рэп": "rap", "реп": "rap", "рок": "rock", "метал": "metal", "джаз": "jazz", "блюз": "blues",
         "классич": "classical", "классик": "classical", "фолк": "folk", "народн": "folk", "восточ": "oriental", "казах": "kazakh", "рожд": "christmas", "новогод": "christmas", "зим": "winter", "лет": "summer", "весен": "spring", "осен": "autumn",
         "любов": "love", "романт": "romantic", "свадьб": "wedding", "свадеб": "wedding", "детск": "children", "смешн": "funny", "страш": "horror", "ужас": "horror", "тревож": "suspense", "драм": "dramatic", "космо": "space",
         "природ": "nature", "дожд": "rain", "мор": "ocean", "лес": "forest", "город": "city", "ноч": "night", "утр": "morning", "мечт": "dreamy", "лоуф": "lofi", "лоу": "lofi", "фай": "", "чилл": "chill", "эмбиент": "ambient",
         "спорт": "sport", "трениров": "workout", "энергич": "energetic", "быстр": "fast", "медлен": "slow", "фон": "background", "музык": "", "песн": "song", "ретро": "retro", "синт": "synth", "минус": "instrumental", "бит": "beat", "без": "", "слов": "instrumental"}
_seen = {}


class Trouble(Exception):
    """Не вышло: слова для человека."""


def english(query):
    """«Спокойное фортепиано» → «calm piano». Имена и незнакомое оставляем как есть."""
    out = []
    for word in re.findall(r"[\w'-]+", query.lower().replace("ё", "е")):
        found = next((v for k, v in sorted(WORDS.items(), key=lambda one: -len(one[0])) if word.startswith(k)), word) if re.search("[а-я]", word) else word
        if found and found not in out:
            out.append(found)
    return " ".join(out)[:180]


def clean(row):
    """Одна находка из ответа каталога или None, если взять её нельзя."""
    link, kind = str(row.get("url") or ""), str(row.get("license") or "").lower()
    if kind not in FREE or not link.startswith("https://"):
        return None
    name = " ".join(str(row.get("title") or "Без названия").split())[:120]
    who = " ".join(str(row.get("creator") or "").split())[:80]
    page = str(row.get("foreign_landing_url") or "")
    deed = str(row.get("license_url") or "")
    credit = f"Музыка: «{name}»" + (f", {who}" if who else "") + (f", {FREE[kind]}" if kind != "pdm" else ", общественное достояние") + (f" ({deed})" if deed.startswith("https://") else "") + (f", {page}" if page.startswith("http") else "")
    return {"id": str(row.get("id") or hashlib.sha1(link.encode()).hexdigest()), "name": name, "who": who, "link": link, "kind": kind, "length": max(0.0, float(row.get("duration") or 0) / 1000), "credit": credit}


# --- фонотека Кевина Маклауда: список качается один раз и ищется на месте ---
_shelf = []
_failed = [0.0]                     # когда в последний раз не достали список: не стучимся на каждый поиск
_lock = threading.Lock()


def shelf():
    """Весь список фонотеки. Не вышло достать — пусто, останется открытый каталог."""
    with _lock:
        if _shelf:
            return _shelf
        path = folder() / "incompetech.json"
        try:
            stale = not path.exists() or time.time() - path.stat().st_mtime > 30 * 86400
            if stale and time.time() - _failed[0] > 600:
                with urllib.request.urlopen(urllib.request.Request(SHELF, headers={"User-Agent": AGENT}), timeout=20) as answer:
                    raw = answer.read(8_000_000)
                if not isinstance(json.loads(raw), list):
                    raise ValueError
                path.write_bytes(raw)
        except (OSError, ValueError):
            _failed[0] = time.time()                                               # старый список лучше, чем никакого
        try:
            _shelf.extend(row for row in json.loads(path.read_bytes()) if isinstance(row, dict))
        except (OSError, ValueError, TypeError):
            pass
        return _shelf


def seconds(clock):
    total = 0
    for part in str(clock or "").split(":"):
        total = total * 60 + (int(part) if part.isdigit() else 0)
    return float(total)


def piece(row):
    name, file = " ".join(str(row.get("title") or "").split())[:120], str(row.get("filename") or "")
    link = str(row.get("url") or "")
    if not link.startswith("https://"):
        link = "https://incompetech.com/music/royalty-free/mp3-royaltyfree/" + urllib.parse.quote(file)
    if not name or not file:
        return None
    credit = f"Музыка: «{name}», Kevin MacLeod (incompetech.com), CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/)"
    return {"id": "km:" + file, "name": name, "who": "Kevin MacLeod", "link": link, "kind": "by", "length": seconds(row.get("length")), "credit": credit}


def library(asked):
    """Песни фонотеки под запрос, самые подходящие впереди."""
    words = [NEAR.get(word, (word,)) for word in asked.split()]
    scored = []
    for n, row in enumerate(shelf()):
        places = [(str(row.get(key) or "").lower(), weight) for key, weight in (("feel", 4), ("instruments", 3), ("title", 3), ("description", 1))]
        marks = [max((weight for text, weight in places for one in group if re.search(r"\b" + re.escape(one), text)), default=0) for group in words]
        if marks and all(marks):
            scored.append((-sum(marks), n, row))
    return [one for one in (piece(row) for _, _, row in sorted(scored, key=lambda one: one[:2])) if one]


def mixed(first, second):
    """Два списка через одного, хвост длинного в конце."""
    out = [one for pair in zip(first, second) for one in pair]
    short = min(len(first), len(second))
    return out + first[short:] + second[short:]


def search(query, page=1):
    """[(находка)…], есть ли ещё. Trouble — если не ответил ни один источник."""
    asked = english(query)
    if not asked:
        raise Trouble("Напиши, какую музыку искать")
    if (asked, page) in _seen:
        return _seen[asked, page]
    own = library(asked)
    ours, further = own[(page - 1) * SHEET:page * SHEET], len(own) > page * SHEET
    try:
        theirs, deeper = openverse(asked, page)
    except Trouble:
        if not ours:
            raise
        return mixed(ours, []), further                         # не запоминаем: в другой раз каталог может ответить
    found = mixed(theirs, ours), further or deeper
    _seen[asked, page] = found
    return found


def openverse(asked, page):
    link = HOME + "?" + urllib.parse.urlencode({"q": asked, "license": ",".join(FREE), "category": "music", "page": page, "page_size": 20})
    try:
        with urllib.request.urlopen(urllib.request.Request(link, headers={"User-Agent": AGENT, "Accept": "application/json"}), timeout=20) as answer:
            data = json.loads(answer.read(4_000_000))
        return [one for one in map(clean, data["results"]) if one], page < min(12, int(data.get("page_count") or 0))
    except urllib.error.HTTPError as error:
        raise Trouble("Каталог просит передышку: слишком много поисков подряд. Попробуй позже" if error.code == 429 else "Каталог музыки сейчас не отвечает") from None
    except (OSError, ValueError, KeyError, TypeError):
        raise Trouble("Каталог музыки не отвечает. Проверь интернет") from None


# --- файл ---
def folder():
    box = data_dir() / "cut" / "music"
    box.mkdir(parents=True, exist_ok=True)
    return box


def place(track):
    """Куда ляжет файл. Имя — как у песни: его видно на ленте."""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", (track["who"] + " - " if track["who"] else "") + track["name"])
    ext = os.path.splitext(urllib.parse.urlparse(track["link"]).path)[1].lower()
    return folder() / hashlib.sha1(track["link"].encode()).hexdigest()[:10] / (" ".join(name.split())[:80].rstrip(". ") + (ext if ext in (".mp3", ".ogg", ".oga", ".wav", ".flac", ".m4a", ".opus") else ".mp3"))


def fetch(track, told=lambda share: None, stopped=lambda: False):
    """Скачать, если ещё не скачано. Путь или None, если остановили."""
    path = place(track)
    if path.exists():
        return str(path)
    part = path.with_suffix(path.suffix + ".part")
    try:
        path.parent.mkdir(exist_ok=True)
        with urllib.request.urlopen(urllib.request.Request(track["link"], headers={"User-Agent": AGENT}), timeout=20) as answer, open(part, "wb") as out:
            if not answer.url.startswith("https://") or "text/html" in (answer.headers.get("Content-Type") or ""):
                raise Trouble("Эта песня больше не отдаётся, выбери другую")
            whole, have = int(answer.headers.get("Content-Length") or 0), 0
            while True:
                piece = answer.read(1 << 16)
                if not piece:
                    break
                have += len(piece)
                if have > MOST:
                    raise Trouble("Файл слишком большой, выбери другую песню")
                if stopped():
                    return None
                out.write(piece)
                told(have / whole if whole else 0.0)
        if whole and have < whole or not have:
            raise Trouble("Песня скачалась не до конца, попробуй ещё раз")
        os.replace(part, path)
        remember(str(path), track)
        return str(path)
    except (OSError, ValueError):
        raise Trouble("Не скачалось. Проверь интернет или выбери другую") from None
    finally:
        if part.exists():
            try:
                os.remove(part)
            except OSError:
                pass


# --- подписи ---
def book():
    try:
        return json.loads((folder() / "credits.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def remember(path, track):
    write(str(folder() / "credits.json"), json.dumps({**book(), os.path.basename(os.path.dirname(path)): {"kind": track["kind"], "credit": track["credit"]}}, ensure_ascii=False))


def credits(paths):
    """Подписи к песням из ролика: по строке на каждую. Без подписи — только CC0 и общественное достояние."""
    kept, home = book(), str(folder())
    names = dict.fromkeys(os.path.basename(os.path.dirname(p)) for p in paths if os.path.dirname(os.path.dirname(p)) == home)
    return [kept[name]["credit"] for name in names if name in kept and kept[name]["kind"] == "by"]
