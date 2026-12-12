"""Распознавание текста (Tesseract) и QR-кодов на этом компьютере."""
import hashlib
import os
import re
import ssl
import urllib.request
from urllib.parse import parse_qs, unquote, urlsplit

from PySide6.QtGui import QImage

from .. import store

SOURCE = "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/"
MODELS = {  # язык: (подпись, отпечаток файла)
    "kaz": ("Қаз", "fcc01eed3815a42b9c6321c4c9d3606f39b166cbf95ade98b7d8d12063eae53d"),
    "rus": ("Рус", "e16e5e036cce1d9ec2b00063cf8b54472625b9e14d893a169e2b0dedeb4df225"),
    "eng": ("Eng", "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2"),
}


class Failed(Exception):
    """Понятная человеку причина."""


def folder():
    path = store.data_dir() / "tessdata"
    path.mkdir(parents=True, exist_ok=True)
    return path


def chosen(settings):
    langs = [k for k in settings.get("screentext_langs", list(MODELS)) if k in MODELS]
    return langs or list(MODELS)


def missing(langs):
    return [k for k in langs if not (folder() / f"{k}.traineddata").is_file()]


def fetch(lang, progress=lambda share: None):
    """Докачать язык (около 4 МБ). Битый или чужой файл не остаётся."""
    target = folder() / f"{lang}.traineddata"
    part = target.with_suffix(".part")
    try:
        import certifi
        context = ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        context = ssl.create_default_context()
    digest, done = hashlib.sha256(), 0
    try:
        with urllib.request.urlopen(SOURCE + target.name, timeout=30, context=context) as answer, \
                open(part, "wb") as out:
            total = int(answer.headers.get("Content-Length") or 4_500_000)
            while True:
                piece = answer.read(1 << 16)
                if not piece:
                    break
                out.write(piece)
                digest.update(piece)
                done += len(piece)
                progress(min(1.0, done / total))
        if digest.hexdigest() != MODELS[lang][1]:
            raise Failed("язык скачался с ошибкой, попробуй ещё раз")
        part.replace(target)
    except OSError:
        raise Failed("не получилось скачать язык: проверь интернет") from None
    finally:
        part.unlink(missing_ok=True)


def pillow(image):
    """QImage или путь к файлу → картинка Pillow."""
    from PIL import Image
    if isinstance(image, QImage):
        rgb = image.convertToFormat(QImage.Format_RGB888)
        return Image.frombytes("RGB", (rgb.width(), rgb.height()), bytes(rgb.constBits()),
                               "raw", "RGB", rgb.bytesPerLine())
    try:
        with Image.open(image) as opened:
            return opened.convert("RGB")
    except Exception:
        raise Failed("картинка не читается") from None


def prepare(picture):
    """Серое, светлый фон, мелкое — крупнее: так читается заметно точнее."""
    from PIL import Image, ImageOps, ImageStat
    gray = picture.convert("L")
    if ImageStat.Stat(gray).mean[0] < 118:
        gray = ImageOps.invert(gray)
    side = max(gray.size)
    scale = 3 if side < 900 else 2 if side < 1800 else 1
    if side * scale > 4200:
        scale = 4200 / side
    if scale != 1:
        gray = gray.resize((max(1, int(gray.width * scale)), max(1, int(gray.height * scale))),
                           Image.LANCZOS)
    return ImageOps.expand(gray, 16, fill=int(ImageStat.Stat(gray).median[0]))


def tidy(text):
    lines = [line.rstrip() for line in text.replace("\f", "").splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def join(text):
    """Склеить переносы внутри абзацев; пустая строка между абзацами остаётся."""
    parts = re.split(r"\n\s*\n", text)
    return "\n\n".join(" ".join(re.sub(r"-\n(?=\w)", "", p).split()) for p in parts if p.strip())


def read(picture, langs):
    try:
        import tesserocr
    except ImportError:
        raise Failed("на этой системе нет движка распознавания") from None
    try:
        with tesserocr.PyTessBaseAPI(path=str(folder()) + os.sep, lang="+".join(langs)) as api:
            api.SetImage(prepare(picture))
            return tidy(api.GetUTF8Text())
    except RuntimeError:
        raise Failed("движок распознавания не запустился") from None


def codes(picture):
    """Что зашито в найденных QR-кодах."""
    try:
        import zxingcpp
    except ImportError:
        return []
    try:
        return [c.text for c in zxingcpp.read_barcodes(picture) if c.text][:3]
    except Exception:
        return []


def _split(body):
    """«S:сеть;P:пароль;;» с экранированием обратной чертой → словарь."""
    out = {}
    for piece in re.findall(r"((?:\\.|[^;])+)", body):
        key, _, value = piece.partition(":")
        out[key.upper()] = re.sub(r"\\(.)", r"\1", value)
    return out


def explain(raw):
    """Что зашито в коде: (вид, [(подпись, значение)], адрес для «Открыть» или "")."""
    text = raw.strip()
    low = text.lower()
    if low.startswith("wifi:"):
        d = _split(text[5:])
        lock = {"nopass": "без пароля", "": "без пароля"}.get(d.get("T", "").lower(), d.get("T", ""))
        rows = [("Сеть", d.get("S", "")), ("Пароль", d.get("P", "")), ("Защита", lock)]
        return "Wi-Fi", [r for r in rows if r[1]], ""
    if low.startswith("begin:vcard") or low.startswith("mecard:"):
        rows = []
        if low.startswith("mecard:"):
            d = _split(text[7:])
            rows = [("Имя", d.get("N", "").replace(",", " ")), ("Телефон", d.get("TEL", "")),
                    ("Почта", d.get("EMAIL", "")), ("Сайт", d.get("URL", ""))]
        else:
            names = {"FN": "Имя", "TEL": "Телефон", "EMAIL": "Почта", "ORG": "Компания",
                     "TITLE": "Должность", "URL": "Сайт", "ADR": "Адрес"}
            for line in text.splitlines():
                key, _, value = line.partition(":")
                key = key.split(";")[0].upper()
                if key in names and value.strip(" ;"):
                    rows.append((names[key], " ".join(v for v in value.split(";") if v).strip()))
        return "Контакт", [r for r in rows if r[1]], ""
    if low.startswith("tel:"):
        return "Телефон", [("Номер", text[4:])], ""
    if low.startswith("mailto:") or low.startswith("matmsg:"):
        if low.startswith("matmsg:"):
            d = _split(text[7:])
            to, subject, body = d.get("TO", ""), d.get("SUB", ""), d.get("BODY", "")
        else:
            parts = urlsplit(text)
            q = parse_qs(parts.query)
            to, subject, body = unquote(parts.path), q.get("subject", [""])[0], q.get("body", [""])[0]
        rows = [("Кому", to), ("Тема", subject), ("Письмо", body)]
        return "Письмо", [r for r in rows if r[1]], f"mailto:{to}" if to else ""
    if low.startswith("smsto:") or low.startswith("sms:"):
        _, number, *rest = text.split(":", 2)
        return "SMS", [r for r in [("Номер", number), ("Текст", ":".join(rest))] if r[1]], ""
    if low.startswith("geo:"):
        point = text[4:].split("?")[0]
        return "Точка на карте", [("Координаты", point)], f"https://maps.google.com/?q={point}"
    if re.match(r"(?i)^(https?://|www\.)\S+$", text):
        url = text if "://" in text else "https://" + text
        parts = urlsplit(url)
        if parts.netloc.lower() in ("wa.me", "api.whatsapp.com"):
            q = parse_qs(parts.query)
            number = parts.path.strip("/") if parts.netloc.lower() == "wa.me" else \
                q.get("phone", [""])[0]
            rows = [("Номер", "+" + number.lstrip("+") if number and number != "send" else ""),
                    ("Сообщение", q.get("text", [""])[0])]
            return "WhatsApp", [r for r in rows if r[1]], url
        return "Ссылка", [("Адрес", text)], url
    return "Текст", [("Внутри", text)], ""


def recognize(image, settings, progress=lambda share, caption="": None):
    """Всё разом: (текст, [содержимое QR]). Недостающие языки докачиваются."""
    langs = chosen(settings)
    picture = pillow(image)
    found = codes(picture) if settings.get("screentext_qr", True) else []
    need = missing(langs)
    for number, lang in enumerate(need):
        progress(number / len(need), "Качаю языки")
        fetch(lang, lambda share: progress((number + share) / len(need), "Качаю языки"))
    progress(1.0, "Читаю")
    text = read(picture, langs)
    if settings.get("screentext_join", False):
        text = join(text)
    return text, found
