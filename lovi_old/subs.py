"""Субтитры: какие языки есть, чистка текста и файлы SRT, VTT, TXT."""
import html
import re

# форматы: ключ, вкладка, подпись на кнопке
FORMATS = [("srt", "SRT"), ("txt", "Текст"), ("vtt", "VTT"), ("in", "В видео")]
NAMES = {"ru": "Русский", "en": "English", "kk": "Қазақша", "uk": "Українська",
         "de": "Deutsch", "es": "Español", "fr": "Français", "it": "Italiano",
         "pt": "Português", "tr": "Türkçe", "zh": "中文", "ja": "日本語", "ko": "한국어",
         "ar": "العربية", "hi": "हिन्दी", "pl": "Polski", "uz": "Oʻzbekcha", "ky": "Кыргызча"}
TRANSLATE = ("ru", "en", "kk")  # из сотни автопереводов предлагаем только эти
ISO3 = {"ru": "rus", "en": "eng", "kk": "kaz", "uk": "ukr", "de": "deu", "es": "spa",
        "fr": "fra", "it": "ita", "pt": "por", "tr": "tur", "zh": "zho", "ja": "jpn",
        "ko": "kor", "ar": "ara", "hi": "hin", "pl": "pol", "uz": "uzb", "ky": "kir"}
LIMIT = 4_000_000


def base(code) -> str:
    return str(code).split("-")[0].lower()


def tracks(info) -> list:
    """Дорожки ролика: сначала авторские, потом распознанная речь, потом переводы."""
    written = info.get("subtitles") or {}
    machine = info.get("automatic_captions") or {}
    found, seen = [], set()

    def add(code, formats, kind):
        language = base(code)
        if language in seen or code == "live_chat" or not formats:
            return
        link = next((f.get("url") for f in formats if f.get("ext") == "vtt"), None)
        link = link or next((f.get("url") for f in formats
                             if f.get("ext") == "srt" and f.get("url")), None)
        if not link:
            return
        seen.add(language)
        name = NAMES.get(language) or next(
            (str(f["name"]) for f in formats if f.get("name")), language.upper())
        found.append({"code": code, "name": name, "kind": kind, "url": link})

    def order(code):
        language = base(code)
        return TRANSLATE.index(language) if language in TRANSLATE else len(TRANSLATE)

    for code in sorted(written, key=order):
        add(code, written[code], "авторские")
    for code in sorted((c for c in machine if c.endswith("-orig")), key=order):
        add(code, machine[code], "авто")
    for code in TRANSLATE:
        if code in machine:
            add(code, machine[code], "перевод")
    return found[:24]


TIME = re.compile(r"((?:\d+:)?\d{1,2}:\d{2}[.,]\d{3})\s*-->\s*((?:\d+:)?\d{1,2}:\d{2}[.,]\d{3})")


def seconds(stamp) -> float:
    total = 0.0
    for part in stamp.replace(",", ".").split(":"):
        total = total * 60 + float(part)
    return total


def parse(text) -> list:
    """[(начало, конец, текст)] из VTT или SRT без разметки и повторов автосубтитров.

    Автосубтитры идут «бегущей строкой»: каждая реплика повторяет прошлую строку.
    Оставляем только новые строки."""
    cues, shown, until = [], [], 0.0
    rolling = bool(re.search(r"<\d\d:\d\d:\d\d\.\d{3}>", text))
    lines = text.lstrip("﻿").replace("\r", "").split("\n")
    i = 0
    while i < len(lines):
        match = TIME.search(lines[i])
        i += 1
        if not match:
            continue
        body = []
        # пустая строка с пробелом бывает внутри реплики автосубтитров, конец — по-настоящему пустая
        while i < len(lines) and lines[i] != "" and not TIME.search(lines[i]):
            clean = html.unescape(re.sub(r"<[^>]*>", "", lines[i]))
            clean = " ".join(clean.replace("​", "").split())
            if clean:
                body.append(clean)
            i += 1
        start, end = seconds(match[1]), seconds(match[2])
        # одинаковые строки подряд в авторских субтитрах — не повтор, их не трогаем
        repeat = rolling or start < until
        fresh = [line for line in body if not (repeat and line in shown)]
        if body:
            shown, until = body, end
        if not fresh:
            continue
        if cues and cues[-1][1] > start:
            cues[-1] = (cues[-1][0], start, cues[-1][2])
        cues.append((start, end, "\n".join(fresh)))
    return cues


def stamp(value, comma) -> str:
    ms = round(value * 1000)
    hours, ms = divmod(ms, 3600000)
    minutes, ms = divmod(ms, 60000)
    secs, ms = divmod(ms, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}{',' if comma else '.'}{ms:03d}"


def render(cues, kind) -> str:
    if kind == "txt":
        return "\n".join(" ".join(text.split("\n")) for _, _, text in cues) + "\n"
    if kind == "vtt":
        return "WEBVTT\n\n" + "".join(
            f"{stamp(a, False)} --> {stamp(b, False)}\n"
            f"{text.replace('&', '&amp;').replace('<', '&lt;')}\n\n" for a, b, text in cues)
    return "".join(f"{n}\n{stamp(a, True)} --> {stamp(b, True)}\n{text}\n\n"
                   for n, (a, b, text) in enumerate(cues, 1))


def split_quality(quality):
    """(формат, код языка) из «sub:srt:ru», иначе ("", "")."""
    parts = str(quality).split(":", 2)
    if len(parts) == 3 and parts[0] == "sub" and parts[1] in dict(FORMATS):
        return parts[1], parts[2]
    return "", ""
