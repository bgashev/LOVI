"""Посты Threads: ни yt-dlp, ни gallery-dl их не умеют, поэтому разбираем страницу поста сами.

В HTML поста лежит JSON с медиа: у видео — video_versions, у фото — image_versions2, у карусели —
carousel_media. Берём медиа именно этого поста (по его коду), самые крупные варианты."""
import html
import json
import re
from urllib.parse import urlparse

HOSTS = ("threads.net", "threads.com")
GONE = "Пост Threads не открылся: он удалён, скрыт или аккаунт закрытый."
EMPTY = "В этом посте Threads нет фото и видео — только текст."
AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
         "Chrome/131.0 Safari/537.36")


def post_of(url):
    """(автор, код поста) или None, если это не пост Threads."""
    parts = urlparse(url)
    if (parts.hostname or "").lower().removeprefix("www.") not in HOSTS:
        return None
    pieces = [p for p in parts.path.split("/") if p]
    if len(pieces) >= 3 and pieces[0].startswith("@") and pieces[1] == "post" \
            and re.fullmatch(r"[\w-]{5,}", pieces[2]):
        return pieces[0][1:], pieces[2]
    if len(pieces) >= 2 and pieces[0] in ("t", "post") and re.fullmatch(r"[\w-]{5,}", pieces[1]):
        return "", pieces[1]
    return None


def page_address(post):
    user, code = post
    return f"https://www.threads.com/@{user}/post/{code}" if user else f"https://www.threads.com/t/{code}"


def _string(raw):
    """JSON-строка из HTML: \\/ и \\u0026 превращаются в обычные символы."""
    try:
        return json.loads('"' + raw + '"')
    except ValueError:
        return raw.replace("\\/", "/")


def _best(block, key):
    """Самый крупный вариант из списка [{"url", "width"...}] внутри JSON-куска."""
    found = []
    for match in re.finditer(r'\{[^{}]*?"url"\s*:\s*"([^"]+)"[^{}]*\}', block):
        piece = match.group(0)
        width = re.search(r'"width"\s*:\s*(\d+)', piece)
        found.append((int(width.group(1)) if width else 0, _string(match.group(1))))
    return max(found)[1] if found else ""


def _section(text, key, start):
    """Скобочный кусок JSON после ключа (массив или объект), начиная с позиции start."""
    at = text.find(f'"{key}"', start)
    if at < 0:
        return "", -1
    colon = text.find(":", at + len(key) + 2)
    open_at = colon + 1
    while open_at < len(text) and text[open_at] in " \t\r\n":
        open_at += 1
    if colon < 0 or open_at >= len(text) or text[open_at] not in "[{":
        return "", at
    depth, quote, escape = 0, False, False
    for index in range(open_at, len(text)):
        ch = text[index]
        if quote:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                quote = False
            continue
        if ch == '"':
            quote = True
        elif ch in "[{":
            depth += 1
        elif ch in "]}":
            depth -= 1
            if depth == 0:
                return text[open_at:index + 1], at
    return "", -1


def _media_of(chunk):
    """Одна единица медиа: {"link", "thumb", "video"}."""
    videos, _ = _section(chunk, "video_versions", 0)
    images, _ = _section(chunk, "image_versions2", 0)
    picture = _best(images, "url") if images else ""
    if videos and videos.strip() not in ("[]", "null"):
        link = _best(videos, "url")
        if link:
            return {"link": link, "thumb": picture or link, "video": True}
    if picture:
        return {"link": picture, "thumb": picture, "video": False}
    return None


def read(page, post):
    """[{"link", "thumb", "video"}] и заголовок поста."""
    _, code = post
    text = page
    found = re.search(rf'"code"\s*:\s*"{re.escape(code)}"', text)
    start = found.start() if found else -1
    items = []
    if start >= 0:
        # объект поста начинается до его кода: ищем ближайший сверху «"pk":» этого поста
        head = text.rfind('"pk"', max(0, start - 20000), start)
        origin = head if head >= 0 else max(0, start - 8000)
        carousel, at = _section(text, "carousel_media", origin)
        if carousel and carousel.strip() not in ("null", "[]") and at - origin < 20000:
            depth, begin = 0, None
            for index, ch in enumerate(carousel):
                if ch == "{":
                    depth += 1
                    if depth == 1:
                        begin = index
                elif ch == "}":
                    depth -= 1
                    if depth == 0 and begin is not None:
                        one = _media_of(carousel[begin:index + 1])
                        if one:
                            items.append(one)
        if not items:
            window = text[origin:start + 20000]
            one = _media_of(window)
            if one:
                items.append(one)
    if not items:                                   # запасной путь: метатеги страницы
        for name, video in (("og:video", True), ("og:video:secure_url", True), ("og:image", False)):
            found = re.search(rf'<meta[^>]+property="{name}"[^>]+content="([^"]+)"', page)
            if found:
                link = html.unescape(found.group(1))
                items.append({"link": link, "thumb": link, "video": video})
                break
    if not items:
        raise ValueError(GONE if ("login" in page[:5000].lower() and start < 0) else EMPTY)
    title = re.search(r'<meta[^>]+property="og:title"[^>]+content="([^"]*)"', page)
    return items, html.unescape(title.group(1)) if title else "Threads"


def file_name(post, number, item):
    user, code = post
    ext = "mp4" if item["video"] else "jpg"
    return f"Threads {user or 'post'} {code} {number}.{ext}"
