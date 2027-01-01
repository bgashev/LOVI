"""Ссылка в сообщении — аккуратная карточка. Всё берётся из самого адреса: в интернет за превью не ходим."""
import re
from urllib.parse import unquote

from PySide6.QtCore import QPointF, QRectF, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QPen

from ..studio import face, text
from ..widgets import T
from . import fmt
from .draw import icon, mix, square

LINK = re.compile(r"(?:https?://|www\.)[^\s<>«»\"']+[^\s<>«»\"'.,;:!?)\]}…]", re.I)
WIDE, HIGH, GAP, MOST = 288.0, 96.0, 6.0, 3
# домен → (название, цвет, буквы на значке)
SITES = {"youtube.com": ("YouTube", "#E5392F", "YT"), "youtu.be": ("YouTube", "#E5392F", "YT"), "figma.com": ("Figma", "#7B5CF0", "Fg"),
         "drive.google.com": ("Google Диск", "#2E8B57", "Д"), "docs.google.com": ("Google Документы", "#3B7DD8", "G"),
         "instagram.com": ("Instagram", "#C13584", "IG"), "tiktok.com": ("TikTok", "#3A3532", "TT"), "t.me": ("Telegram", "#2AA1DA", "TG"),
         "github.com": ("GitHub", "#3A3532", "GH"), "disk.yandex.ru": ("Яндекс Диск", "#D89B00", "ЯД"), "disk.yandex.kz": ("Яндекс Диск", "#D89B00", "ЯД"),
         "kaspi.kz": ("Kaspi", "#E5392F", "K"), "2gis.kz": ("2ГИС", "#2E8B57", "2Г"), "wa.me": ("WhatsApp", "#2E8B57", "WA")}


def full(link):
    return link if "://" in link else "https://" + link


def video(link):
    """Это ролик с площадки, которую умеет загрузчик."""
    from ..engine import PLATFORMS, platform_of
    return platform_of(full(link)) in PLATFORMS.values()


def about(link):
    """→ (сервис, цвет, значок, что это, домен, хвост адреса)."""
    url = QUrl(full(link))
    host = url.host().lower()
    host = host[4:] if host.startswith("www.") else host
    if re.search("[a-z]", host) and re.search("[^a-z0-9.\\-]", host):       # «аpple.com» с русской «а» — показываем как есть на самом деле
        host = bytes(QUrl.toAce(host)).decode() or host
    path = url.path()
    parts = [unquote(part) for part in path.split("/") if part]
    key = next((site for site in SITES if host == site or host.endswith("." + site)), "")
    name, colour, mark = SITES.get(key, (host, "#6F665E", (host[:1] or "?").upper()))
    first = parts[0] if parts else ""
    title = ""
    if name == "YouTube":
        title = "Shorts" if first == "shorts" else "Плейлист" if first == "playlist" else "Канал " + first if first.startswith("@") else "Видео" if parts else ""
    elif name == "Figma" and len(parts) > 2:
        title = "Макет «" + parts[2].replace("-", " ") + "»"
    elif name == "Google Диск":
        title = "Папка на Диске" if "folders" in parts else "Файл на Диске"
    elif name == "Google Документы":
        title = {"document": "Документ", "spreadsheets": "Таблица", "presentation": "Презентация", "forms": "Форма"}.get(first, "")
    elif name == "Instagram":
        title = {"reel": "Reels", "p": "Публикация", "stories": "История"}.get(first, "@" + first if first else "")
    elif name in ("TikTok", "Telegram") and first:
        title = first if first.startswith("@") else "@" + first
    elif name == "GitHub" and len(parts) > 1:
        title = parts[0] + " / " + parts[1]
    if not title and parts and not key:
        tail = re.sub(r"\.\w{2,5}$", "", parts[-1]).replace("-", " ").replace("_", " ").strip()
        if 3 <= len(tail) <= 60 and re.search("[^\\W\\d]{3}", tail) and (" " in tail or len(tail) <= 24):
            title = tail[:1].upper() + tail[1:]
    rest = path.rstrip("/") + ("?" + url.query() if url.hasQuery() else "")
    return name, colour, mark, title or (name if key else "Ссылка"), host, rest


def cut(plain, spans):
    """Вынимает ссылки из текста → (текст без них, оформление на новых местах, сами ссылки)."""
    found = [m for m in LINK.finditer(plain) if not any(a < m.end() and m.start() < b for a, b in spans["spoil"])][:MOST]
    if not found:
        return plain, spans, []
    keep = [True] * len(plain)
    for m in found:
        keep[m.start():m.end()] = [False] * (m.end() - m.start())
    for n, char in enumerate(plain):                   # лишние пробелы и пустые строки на месте вырезанного
        if char in " \n" and keep[n]:
            before = next((plain[i] for i in range(n - 1, -1, -1) if keep[i]), "\n")
            if before == char or before == "\n" or char == " " and plain[n + 1:n + 2] in ("", "\n"):
                keep[n] = False
    last = len(plain) - 1
    while last >= 0 and (not keep[last] or plain[last] in " \n"):
        keep[last] = False
        last -= 1
    at = [0]
    for flag in keep:
        at.append(at[-1] + flag)
    spans = {kind: [(at[a], at[b]) for a, b in ranges if at[b] > at[a]] for kind, ranges in spans.items()}
    return "".join(c for c, flag in zip(plain, keep) if flag), spans, [m.group() for m in found]


def only(words):
    """Сообщение из одной ссылки → домен, иначе пусто."""
    plain, spans = fmt.parse(words)
    rest, _, found = cut(plain, spans)
    return about(found[0])[4] if found and not rest else ""


def paint(talk, p, mid, link, box):
    name, colour, mark, title, host, rest = about(link)
    p.setPen(QPen(mix(T["card"], T["mu"], .22), 1))
    p.setBrush(QColor(T["card"]))
    p.drawRoundedRect(box.adjusted(.5, .5, -.5, -.5), 8, 8)
    top = QRectF(box.x(), box.y(), box.width(), 62)
    if top.contains(talk.mouse):
        p.setPen(Qt.NoPen)
        p.setBrush(mix(T["card"], colour, .06))
        p.drawRoundedRect(top.adjusted(1, 1, -1, 0), 7, 7)
    badge = QRectF(box.x() + 12, box.y() + 13, 36, 36)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(colour))
    p.drawRoundedRect(badge, 8, 8)
    if name == "YouTube":
        icon(p, "play", square(badge.center().x() + 1, badge.center().y(), 15), "#FFFFFF", 2.2, True)
    else:
        text(p, badge, mark, 13 if len(mark) > 1 else 16, "#FFFFFF", 800)
    left, room = box.x() + 58, box.width() - 68
    text(p, QRectF(left, box.y() + 13, room, 18), title, 13, T["fg"], 800, align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
    where = host + (rest if rest not in ("", "/") else "")          # настоящий домен виден всегда и первым
    text(p, QRectF(left, box.y() + 33, room, 16), where, 11, T["mu"], 500, align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
    p.setPen(QPen(mix(T["card"], T["mu"], .22), 1))
    p.drawLine(QPointF(box.x() + 1, box.y() + 62.5), QPointF(box.right() - 1, box.y() + 62.5))
    buttons = [("link_open", "out", "Открыть"), ("link_copy", "copy", "Копировать")]
    if video(link):                               # ролик можно сразу отдать загрузчику
        buttons = [("link_load", "down", "Скачать"), buttons[0], ("link_copy", "copy", "Копия")]
    part = box.width() / len(buttons)
    for n in range(1, len(buttons)):
        p.setPen(QPen(mix(T["card"], T["mu"], .22), 1))
        p.drawLine(QPointF(box.x() + n * part, box.y() + 63), QPointF(box.x() + n * part, box.bottom() - 1))
    for n, (what, glyph, words) in enumerate(buttons):
        half = QRectF(box.x() + n * part, box.y() + 63, part, box.height() - 63)
        hot = half.contains(talk.mouse)
        if hot:
            p.setPen(Qt.NoPen)
            p.setBrush(mix(T["card"], T["ac"], .10))
            p.drawRoundedRect(half.adjusted(2, 2, -2, -2), 6, 6)
        ink = T["ac"] if hot or what == "link_load" else T["fg"]
        p.setFont(face(11, 800))
        wide = p.fontMetrics().horizontalAdvance(words) + 20
        x = half.center().x() - wide / 2
        icon(p, glyph, square(x + 7, half.center().y(), 13), ink, 2.0)
        text(p, QRectF(x + 20, half.y(), wide, half.height()), words, 11, ink, 800, align=Qt.AlignLeft | Qt.AlignVCenter)
        talk.hits.append((half, what, mid, link))
    talk.hits.append((top, "link_open", mid, link))


def go(link):
    """Открываем только веб-адреса: из чужого сообщения ничего другого не запускаем."""
    url = QUrl(full(link))
    return url.scheme().lower() in ("http", "https") and bool(url.host()) and QDesktopServices.openUrl(url)
