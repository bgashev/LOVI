"""Просьба о QR-коде словами → настройки: точки, глаза, цвет, рамка, логотип, Wi-Fi, визитка, пачка.
Без Qt и без модели."""
import re

URL = re.compile(r"(https?://\S+|www\.\S+|\b[\w-]+(?:\.[\w-]+)*\.(?:kz|ru|com|net|org|io|app|me)\b\S*)", re.I)
COLORS = (("красн", "#c22a1f"), ("оранж", "#c4501a"), ("ж[её]лт", "#8a6a00"), ("зел[её]н", "#1f6b3a"),
          ("бирюз", "#0f6b70"), ("голуб", "#1b6fa8"), ("син", "#1d3f9e"), ("фиолет", "#5b2a8c"),
          ("розов", "#b02a6b"), ("коричнев", "#6b4226"), ("ч[её]рн", "#111111"), ("серый|серого|серым", "#444444"))
_COLOR = "(?:" + "|".join(f"{stem}" for stem, _ in COLORS) + r")\w*"
LOOKS = (  # (ключ, значение, что вырезать из просьбы)
    ("eyes", "circle", r"кругл\w+ (?:глаз|угол|уголк|метк)\w*"),
    ("eyes", "rounded", r"(?:скругл[её]н\w+|мягк\w+) (?:глаз|угол|уголк|метк)\w*"),
    ("eyes", "square", r"квадратн\w+ (?:глаз|угол|уголк|метк)\w*"),
    ("dots", "lines", r"(?:точк\w+ )?(?:лини\w+|слитн\w+ (?:точк|модул)\w*)"),
    ("dots", "rounded", r"(?:скругл[её]н\w+|мягк\w+) (?:точк|модул|квадрат)\w*"),
    ("dots", "dots", r"кругл\w+ (?:точк|модул)\w*|(?:с )?точками|в точк\w+"),
    ("dots", "square", r"квадратн\w+ (?:точк|модул)\w*"),
    ("logo", True, r"(?:с )?(?:моим |этим )?(?:логотип|лого\b)\w*(?: в центре| по центру)?"),
)
OPTION = ("dots", "eyes", "color", "color2", "frame", "caption", "logo")


def colour(word):
    word = word.lower()
    if word.startswith("#"):
        return word
    return next((code for stem, code in COLORS if re.match(f"(?:{stem})", word)), "")


def _cut(text, match):
    return text[:match.start()] + " " + text[match.end():]


def looks(text):
    """(настройки вида, остаток без них). Адреса не трогаем."""
    found, links = {}, []

    def hide(match):
        links.append(match[0])
        return f"\x00{len(links) - 1}\x00"

    text = URL.sub(hide, text)
    caption = re.search(r"(?:с )?(?:подпис\w+|надпис\w+)\s*[«\"“]([^»\"”]{1,40})[»\"”]", text, re.I)
    if caption:
        found.update(caption=caption[1].strip(), frame=True)
        text = _cut(text, caption)
    gradient = re.search(rf"(?:с )?градиент\w*(?:\s+(?:от|из))?\s*({_COLOR}|#[0-9a-f]{{6}})?"
                         rf"(?:\s*(?:в|к|до|и|-)\s*({_COLOR}|#[0-9a-f]{{6}}))?", text, re.I)
    if gradient:
        found["color"] = colour(gradient[1] or "") or "#c4401f"
        found["color2"] = colour(gradient[2] or "") or "#3b1c52"
        text = _cut(text, gradient)
    else:
        solid = re.search(rf"(?<!\w)(?:цвет\w*\s+)?({_COLOR}|#[0-9a-f]{{6}})(?:\s+цвет\w*)?", text, re.I)
        if solid and colour(solid[1]):
            found["color"] = colour(solid[1])
            text = _cut(text, solid)
    for key, value, pattern in LOOKS:
        match = re.search(pattern, text, re.I)
        if match and key not in found:
            found[key] = value
            text = _cut(text, match)
    frame = re.search(r"(?:с |в )?рамк\w+", text, re.I)
    if frame:
        found["frame"] = True
        text = _cut(text, frame)
    text = re.sub("\x00(\\d+)\x00", lambda m: links[int(m[1])], text)
    return found, text


def _esc(value):
    return re.sub(r'([\;,:"])', r"\\\1", value)


def wifi(text):
    mark = re.search(r"(?:wi-?fi|вай-?фай\w*)", text, re.I)
    if not mark:
        return ""
    rest = text[mark.end():]
    word = r"[«\"“]([^»\"”]+)[»\"”]|([^\s,;]+)"
    password = re.search(rf"(?:пароль|password)\s*[:=-]?\s*(?:{word})", rest, re.I)
    name = re.search(rf"(?:сет[ьи]|имя|ssid)\s*[:=-]?\s*(?:{word})", rest, re.I) or \
        re.match(rf"\s*(?:для|:)?\s*(?!пароль)(?:{word})", rest, re.I)
    if not name:
        return ""
    ssid = (name[1] or name[2]).strip()
    key = (password[1] or password[2]) if password else ""
    return f"WIFI:T:{'WPA' if key else 'nopass'};S:{_esc(ssid)};" + (f"P:{_esc(key)};" if key else "") + ";"


def vcard(text):
    mark = re.search(r"(?:визитк\w+|vcard|контакт\w*)\s*(?:для|:|-)?", text, re.I)
    if not mark:
        return ""
    parts = [p.strip(" .") for p in re.split(r"[,;\n]", text[mark.end():]) if p.strip(" .")]
    name, lines, org = "", [], []
    for part in parts:
        if "@" in part:
            lines.append("EMAIL:" + part.split()[-1])
        elif len(re.sub(r"\D", "", part)) >= 6 and not re.search(r"[a-zа-я]{4}", part, re.I):
            lines.append("TEL:" + re.sub(r"[^\d+]", "", part))
        elif URL.fullmatch(part):
            lines.append("URL:" + part)
        elif not name:
            name = part
        else:
            org.append(part)
    if not name:
        return ""
    words = name.split()
    head = ["BEGIN:VCARD", "VERSION:3.0", f"N:{_esc(words[-1])};{_esc(' '.join(words[:-1]))};;;",
            f"FN:{_esc(name)}"]
    if org:
        head.append("ORG:" + _esc(", ".join(org)))
    return "\n".join(head + lines + ["END:VCARD"])


def parse(question):
    """Настройки для make_qr или None, если это не просьба сделать код."""
    asked = re.match(r"\s*(?:а\s+)?(?:(?:сделай|создай|сгенерируй|нарисуй|нужен|хочу|дай)\w*\s+)?(?:мне\s+)?"
                     r"(?P<look>(?:[а-яё-]+(?:ый|ий|ой|ые|ие|ую)\s+){0,2})"
                     r"(?:qr|кьюар|куар)[- ]?(?:код\w*)?", question, re.I)
    if not asked:
        return None
    style = next((key for stem, key in (("строг", "strict"), ("фирменн", "brand"), ("креатив", "creative"))
                  if re.search(stem, URL.sub(" ", asked[0]), re.I)), "")
    # «сделай красный круглый qr на …»: описание перед словом «qr» разбираем вместе с остальным
    said = re.sub(r"(красив|фирменн|строг|креативн|нов)\w*\s*", "", asked["look"], flags=re.I)
    rest = " " + said + question[asked.end():]
    found, rest = looks(rest)
    if style:
        found["style"] = style
    payload = wifi(rest) or vcard(rest)
    if payload:
        return {**found, "text": payload}
    links = [link.rstrip(".,;)") for link in URL.findall(rest)]
    lines = [line.strip(" -•*") for line in rest.split("\n")[1:] if line.strip(" -•*")]
    if len(lines) > 1:
        return {**found, "items": lines[:30]}
    if len(links) > 1:
        return {**found, "items": links[:30]}
    if links:
        return {**found, "text": links[0]}
    body = re.search(r"(?:\bдля\b|\bиз\b|с текстом|:)\s*(.+)", rest, re.I | re.S)
    if not body:
        return None
    text = re.sub(r"\s{2,}", " ", body[1]).strip(" ,.")
    return {**found, "text": text} if text else None
