"""Посты открытых каналов Telegram: фото и видео прямо из веб-виджета поста.

yt-dlp берёт оттуда только часть видео и не видит фото, поэтому разбираем сами."""
import html
import re
from urllib.parse import parse_qs, urlparse

HOSTS = ("t.me", "telegram.me", "telegram.dog")
TAG = re.compile(r"<(a|i|div|video|source)\b([^>]*)>", re.I)
BACK = re.compile(r"background-image\s*:\s*url\(\s*['\"]?([^'\")]+)")
TOO_BIG = "Это видео слишком большое: Telegram не отдаёт его без своего приложения."
GONE = "Пост не открывается: он удалён, или канал закрытый."
EMPTY = "В этом посте нет фото и видео."


def post_of(url):
    """(канал, номер, только этот файл из альбома) или None, если это не пост."""
    parts = urlparse(url)
    if (parts.hostname or "").lower().removeprefix("www.") not in HOSTS:
        return None
    pieces = [p for p in parts.path.split("/") if p]
    if pieces[:1] == ["s"]:
        pieces = pieces[1:]
    if len(pieces) not in (2, 3) or pieces[0] in ("c", "joinchat") \
            or not all(p.isdigit() for p in pieces[1:]) \
            or not re.fullmatch(r"\w{3,}", pieces[0]):
        return None  # у тем в группах два номера: нужен последний
    return pieces[0], int(pieces[-1]), "single" in parse_qs(parts.query, keep_blank_values=True)


def page_address(post):
    channel, number, single = post
    return f"https://t.me/{channel}/{number}?embed=1" + ("&single" if single else "")


def attribute(tag, name):
    found = re.search(rf"(?<![\w-]){name}\s*=\s*(\"[^\"]*\"|'[^']*')", tag)
    return html.unescape(found.group(1)[1:-1]) if found else ""


def media(page):
    """[{"link", "thumb", "video"}] по порядку и сколько видео виджет не отдал."""
    items, seen, thumb, players = [], set(), None, 0
    for match in TAG.finditer(page):
        name, rest = match.group(1).lower(), match.group(2)
        kind = attribute(rest, "class")
        if "link_preview" in kind or "reply" in kind:
            continue
        picture = BACK.search(attribute(rest, "style"))
        picture = picture.group(1) if picture else ""
        if picture.startswith("//"):
            picture = "https:" + picture
        if "tgme_widget_message_video_player" in kind.split() \
                or "tgme_widget_message_roundvideo_player" in kind.split():
            players += 1
            thumb = None
        if "video_thumb" in kind and picture:
            thumb = picture
        elif "tgme_widget_message_photo_wrap" in kind and picture.startswith("https://"):
            if picture not in seen:
                seen.add(picture)
                items.append({"link": picture, "thumb": picture, "video": False})
        elif name in ("video", "source"):
            link = attribute(rest, "src")
            if link.startswith("https://") and link not in seen:
                seen.add(link)
                items.append({"link": link, "thumb": thumb, "video": True})
                thumb = None
    videos = sum(item["video"] for item in items)
    return items, max(players - videos, 0)


def title_of(page, channel):
    found = re.search(r'class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>', page, re.S)
    if found:
        text = re.sub(r"<br\s*/?>", " ", found.group(1))
        text = " ".join(html.unescape(re.sub(r"<[^>]+>", "", text)).split())
        if text:
            return text[:120]
    return f"Telegram · {channel}"


def read(page, post):
    """(файлы, название, сколько видео недоступно). ValueError с понятной причиной."""
    if "tgme_widget_message_error" in page:
        raise ValueError(GONE)
    items, lost = media(page)
    if not items:
        raise ValueError(TOO_BIG if lost or "Media is too big" in page else EMPTY)
    return items, title_of(page, post[0]), lost


def file_name(post, number, item):
    """Имя файла: канал, номер поста, место в альбоме."""
    tail = urlparse(item["link"]).path.rsplit(".", 1)[-1].lower()
    known = ("mp4", "webm", "mov") if item["video"] else ("jpg", "jpeg", "png", "webp")
    ext = tail if tail in known else ("mp4" if item["video"] else "jpg")
    return f"{post[0]}_{post[1]}_{number}.{ext}"
