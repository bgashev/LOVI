"""Ссылки и текст для Drop.

Drop умеет возить только файлы, поэтому всё остальное становится маленьким файлом:
ссылка — ярлыком «Ссылка · сайт.url», текст — «Текст · начало.txt» (или обычной
«Заметка.txt», если просили именно файл). У получателя по этим именам видно, что пришло,
и плашка предлагает открыть ссылку или скопировать текст, а не «показать в папке»."""
import hashlib
import os
import re
import tempfile
from urllib.parse import urlparse

from .bridge import safe_name

LINK_HEAD, TEXT_HEAD, NOTE = "Ссылка · ", "Текст · ", "Заметка"
LINK_COLOUR, TEXT_COLOUR = "#6E56CF", "#30A46C"
LINK = re.compile(r"^https?://[^\s<>\"]+$", re.I)
LIMIT = 2_000_000  # больше двух миллионов знаков текстом не возим: это уже файл


def folder():
    path = os.path.join(tempfile.gettempdir(), "lovi-drop-clip")
    os.makedirs(path, exist_ok=True)
    return path


def is_link(text):
    text = (text or "").strip()
    return bool(text) and "\n" not in text and bool(LINK.match(text))


def host_of(url):
    host = (urlparse(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host or "ссылка"


def preview(text, size=40):
    line = " ".join((text or "").split())
    return line if len(line) <= size else line[:size - 1].rstrip() + "…"


def keep(name, body):
    """Файл в своей временной папке. Одинаковое содержимое — тот же путь:
    вставили ссылку дважды — на полке одна карточка."""
    digest = hashlib.sha1(name.encode() + b"\0" + body).hexdigest()[:12]
    place = os.path.join(folder(), digest)
    os.makedirs(place, exist_ok=True)
    path = os.path.join(place, name)
    if not os.path.exists(path):
        with open(path, "wb") as out:
            out.write(body)
    return path


def link_file(url):
    url = url.strip()
    name = safe_name(f"{LINK_HEAD}{host_of(url)}.url")
    return keep(name, f"[InternetShortcut]\r\nURL={url}\r\n".encode())


def text_file(text, plain=False):
    text = (text or "")[:LIMIT]
    stem = NOTE if plain else TEXT_HEAD + (preview(text, 32) or "без названия")
    return keep(safe_name(stem + ".txt"), text.encode("utf-8"))


def from_text(text, plain=False):
    """Ссылка или текст из буфера → список с одним файлом (пустой, если нечего брать)."""
    text = (text or "").strip("\r\n")
    if not text.strip():
        return []
    if is_link(text):
        return [link_file(text)]
    return [text_file(text, plain)]


def web_urls(data):
    return [u.toString() for u in data.urls() if not u.isLocalFile()
            and u.scheme().lower() in ("http", "https")]


def from_mime(data):
    """Файлы как есть; ссылки из браузера и выделенный текст — маленькими файлами."""
    if data is None:
        return []
    urls = data.urls() if data.hasUrls() else []
    files = [u.toLocalFile() for u in urls if u.isLocalFile()]
    if files:
        return files
    links = web_urls(data) if urls else []
    if links:
        return [link_file(u) for u in dict.fromkeys(links)]
    return from_text(data.text()) if data.hasText() else []


def can_take(data):
    """Есть ли что передать. То же, что from_mime, но файлов не создаёт."""
    if data is None:
        return False
    if data.hasUrls() and any(u.isLocalFile() or u.scheme().lower() in ("http", "https") for u in data.urls()):
        return True
    return data.hasText() and bool(data.text().strip())


def offer_of(data):
    """Что в буфере, кроме файлов: ("link"|"text", содержимое) или None."""
    if data is None or (data.hasUrls() and any(u.isLocalFile() for u in data.urls())):
        return None
    links = web_urls(data) if data.hasUrls() else []
    text = (links[0] if links else data.text() if data.hasText() else "").strip()
    if not text:
        return None
    return ("link", text) if is_link(text) else ("text", text[:LIMIT])


# --- у получателя и на полке ---
def kind_of(path):
    name = os.path.basename(path)
    if name.lower().endswith(".url"):
        return "link"
    if name.startswith(TEXT_HEAD) and name.lower().endswith(".txt"):
        return "text"
    return "file"


def title(path):
    """Как подписать на полке: сайт для ссылки, начало для текста, имя для файла."""
    name = os.path.basename(path.rstrip("/\\")) or path
    kind = kind_of(path)
    if kind == "link":
        stem = os.path.splitext(name)[0]
        return stem[len(LINK_HEAD):] if stem.startswith(LINK_HEAD) else stem
    if kind == "text":
        return os.path.splitext(name)[0][len(TEXT_HEAD):]
    return name


def read_link(path):
    """Адрес из ярлыка .url — только http и https, остальное не открываем."""
    try:
        with open(path, encoding="utf-8", errors="replace") as source:
            body = source.read(8192)
    except OSError:
        return ""
    found = re.search(r"^\s*URL\s*=\s*(\S+)\s*$", body, re.M | re.I)
    url = found.group(1) if found else ""
    return url if is_link(url) else ""


def read_text(path, size=LIMIT):
    try:
        with open(path, encoding="utf-8", errors="replace") as source:
            return source.read(size)
    except OSError:
        return ""
