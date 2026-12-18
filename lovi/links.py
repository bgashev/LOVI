"""Ссылки из буфера, поля и чата: находим даже без https:// и приводим к виду, который понимают
загрузчики. Убираем метки слежки (si, igsh, utm_…), разворачиваем мобильные, встроенные и старые
адреса YouTube, Instagram, TikTok и Threads."""
import re
from urllib.parse import parse_qs, unquote, urlencode, urlparse, urlunparse

# площадки, ссылки на которые узнаём и без https:// в начале
BARE_HOSTS = ("youtube.com", "youtu.be", "youtube-nocookie.com", "instagram.com", "instagr.am",
              "tiktok.com", "threads.net", "threads.com", "t.me", "x.com", "twitter.com", "vk.com",
              "vkvideo.ru", "pinterest.com", "pin.it", "reddit.com", "vimeo.com", "facebook.com",
              "fb.watch", "soundcloud.com")
BARE = re.compile(r"(?<![\w@./-])((?:[a-z0-9-]+\.)*(?:" + "|".join(re.escape(h) for h in BARE_HOSTS)
                  + r")/[^\s<>\"']*)", re.I)
URL = re.compile(r"https?://[^\s<>\"']+", re.I)
TAIL = ".,;:!?)]}»…\"'"

# метки, которые ничего не меняют в содержимом, только мешают узнать ссылку повторно
TRACKING = {"si", "igsh", "igshid", "feature", "pp", "is_from_webapp", "sender_device", "sender_web_id",
            "_r", "_t", "_d", "xmt", "slof", "share_app_id", "share_link_id", "u_code", "preview_pb",
            "timestamp", "user_id", "utm_source", "utm_medium", "utm_campaign", "utm_content", "utm_term",
            "fbclid", "gclid", "ref", "ref_src", "img_index", "web_id", "embed_source", "refer",
            "referer_url", "referer_video_id", "checksum", "sec_uid", "tt_from", "lang"}

YT_ID = r"[\w-]{11}"


def find(text):
    """Все ссылки из текста по порядку, без повторов, уже приведённые к общему виду."""
    text = text or ""
    hits, spans = [], []
    for match in URL.finditer(text):
        spans.append((match.start(), match.end()))
        hits.append((match.start(), match.group(0)))
    for match in BARE.finditer(text):
        if not any(a <= match.start() < b for a, b in spans):
            hits.append((match.start(), "https://" + match.group(1)))
    found = []
    for _, raw in sorted(hits):
        _add(found, raw)
    return found


def _add(found, raw):
    url = normalize(raw.rstrip(TAIL))
    if urlparse(url).netloc and url not in found:
        found.append(url)


def _clean_query(query, keep=None):
    pairs = [(k, v) for k, values in parse_qs(query, keep_blank_values=True).items() for v in values
             if k.lower() not in TRACKING and not k.lower().startswith("utm_")
             and (keep is None or k in keep)]
    return urlencode(pairs)


def normalize(url):
    """Ссылка в виде, который лучше всего понимают yt-dlp и gallery-dl."""
    try:
        parts = urlparse(url.strip())
    except ValueError:
        return url
    host = (parts.hostname or "").lower()
    bare = host.removeprefix("www.").removeprefix("m.").removeprefix("mobile.")
    path = parts.path or "/"
    if bare in ("youtube.com", "youtu.be", "youtube-nocookie.com", "music.youtube.com") \
            or bare.endswith(".youtube.com"):
        return _youtube(parts, bare, path)
    if bare in ("instagram.com", "instagr.am", "ddinstagram.com"):
        return _instagram(parts, path)
    if bare in ("tiktok.com", "vm.tiktok.com", "vt.tiktok.com") or bare.endswith(".tiktok.com") \
            or bare in ("tiktokv.com",):
        return _tiktok(parts, bare, path)
    if bare in ("threads.net", "threads.com"):
        return _threads(parts, path)
    if host.startswith(("m.", "mobile.")) and bare in ("x.com", "twitter.com", "vk.com", "facebook.com"):
        return urlunparse(("https", bare, path, "", _clean_query(parts.query), ""))
    query = _clean_query(parts.query)
    return urlunparse((parts.scheme or "https", parts.netloc, path, parts.params, query, parts.fragment))


def _youtube(parts, bare, path):
    query = parse_qs(parts.query)
    if path.startswith("/attribution_link"):           # старые ссылки из рассылок: внутри настоящая
        inner = unquote(query.get("u", [""])[0])
        if inner.startswith("/"):
            return _youtube(urlparse("https://www.youtube.com" + inner), "youtube.com", urlparse(inner).path)
    video = None
    if bare == "youtu.be":
        video = path.strip("/").split("/")[0]
    else:
        found = re.match(rf"^/(?:embed|shorts|live|v|e)/({YT_ID})", path)
        if found:
            video = found.group(1)
        elif path.rstrip("/") == "/watch":
            video = query.get("v", [None])[0]
    if video and re.fullmatch(YT_ID, video):
        keep = {"v": video}
        start = query.get("t", query.get("start", [None]))[0]
        if start:
            keep["t"] = start
        if path.startswith("/shorts/"):
            return f"https://www.youtube.com/shorts/{video}"
        return "https://www.youtube.com/watch?" + urlencode(keep)
    domain = "music.youtube.com" if bare == "music.youtube.com" else "www.youtube.com"
    return urlunparse(("https", domain, path, "", _clean_query(parts.query), ""))


def _instagram(parts, path):
    pieces = [p for p in path.split("/") if p]
    # новый вид со своим именем впереди: /имя/reel/КОД/ и /имя/p/КОД/
    if len(pieces) >= 3 and pieces[1] in ("p", "reel", "reels", "tv"):
        pieces = pieces[1:]
    if pieces and pieces[0] == "reels" and len(pieces) >= 2:
        pieces[0] = "reel"
    clean = "/" + "/".join(pieces) + ("/" if pieces else "")
    return urlunparse(("https", "www.instagram.com", clean, "", _clean_query(parts.query, keep=set()), ""))


def _tiktok(parts, bare, path):
    found = re.search(r"/(?:v|embed(?:/v2)?|share/video)/(\d{15,})", path)
    if found:                                     # мобильные и встроенные адреса ролика
        return f"https://www.tiktok.com/@/video/{found.group(1)}"
    host = bare if bare in ("vm.tiktok.com", "vt.tiktok.com") else "www.tiktok.com"
    return urlunparse(("https", host, path, "", _clean_query(parts.query, keep=set()), ""))


def _threads(parts, path):
    pieces = [p for p in path.split("/") if p]
    return urlunparse(("https", "www.threads.com", "/" + "/".join(pieces), "", "", ""))


def needs_resolve(url):
    """Короткие ссылки «поделиться», которые надо развернуть перед загрузкой."""
    parts = urlparse(url)
    host = (parts.hostname or "").lower().removeprefix("www.")
    return (host == "instagram.com" and parts.path.startswith("/share/")) or host in ("pin.it",)


def resolve(url, opener):
    """Куда ведёт короткая ссылка. opener(url) -> ответ с .url (итоговый адрес). Не вышло — как было."""
    try:
        with opener(url) as answer:
            final = getattr(answer, "url", "") or url
    except Exception:
        return url
    return normalize(final) if final else url
