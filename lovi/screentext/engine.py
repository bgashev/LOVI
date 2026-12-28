"""Распознавание текста и QR-кодов на этом компьютере.

Как читаем (п.11, 14 дек 2026). Раньше Tesseract «fast» смотрел на весь кадр разом и сам искал
строки: на рабочем столе он путал подписи с картинками и фоном и выдавал мусор. Теперь сначала
маленькая нейросеть PP-OCR (textspots.onnx, 2,4 МБ, лежит в программе) находит, где на кадре
текст, а потом Tesseract «best» читает каждую надпись отдельной строкой, крупно и с подложкой,
выровненной под эту надпись. Без нейросети (нет onnxruntime) читаем по-старому, но редким текстом."""
import hashlib
import os
import re
import ssl
import urllib.request
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from PySide6.QtGui import QImage

from .. import cores, store

SOURCE = "https://raw.githubusercontent.com/tesseract-ocr/tessdata_best/4.1.0/"
MODELS = {  # язык: (подпись, отпечаток файла)
    "kaz": ("Қаз", "34cbd9204b1ff3cc813d50b29e3c0ae3752bcc201f261a4a393ceca3895aea9d"),
    "rus": ("Рус", "b617eb6830ffabaaa795dd87ea7fd251adfe9cf0efe05eb9a2e8128b7728d6b6"),
    "eng": ("Eng", "8280aed0782fe27257a68ea10fe7ef324ca0f8d85bd2fd145d1c2b560bcb66ba"),
}
SPOTS = Path(__file__).with_name("textspots.onnx")   # где на кадре текст (PP-OCRv3 det, Apache-2.0)


class Failed(Exception):
    """Понятная человеку причина."""


def folder():
    path = store.data_dir() / "tessdata_best"   # точные языки; старые «fast» лежат рядом и не мешают
    path.mkdir(parents=True, exist_ok=True)
    return path


def chosen(settings):
    langs = [k for k in settings.get("screentext_langs", list(MODELS)) if k in MODELS] or list(MODELS)
    return sorted(langs, key=("rus", "eng", "kaz").index)   # казахский последним: иначе FAQ читается как «ҒАО»


def missing(langs):
    return [k for k in langs if not (folder() / f"{k}.traineddata").is_file()]


def fetch(lang, progress=lambda share: None):
    """Докачать язык (8–15 МБ). Битый или чужой файл не остаётся."""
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
            total = int(answer.headers.get("Content-Length") or 15_000_000)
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


_spots = None


def spotter():
    """Сеть, которая находит надписи. None — читаем без неё."""
    global _spots
    if _spots is None:
        try:
            import onnxruntime
            options = onnxruntime.SessionOptions()
            options.intra_op_num_threads = cores.calm()
            _spots = onnxruntime.InferenceSession(str(SPOTS), options, providers=["CPUExecutionProvider"])
        except Exception:
            _spots = False
    return _spots or None


def spots(picture, session):
    """Рамки надписей (x1, y1, x2, y2) в точках картинки, по строкам сверху вниз."""
    import numpy as np
    from PIL import Image
    w, h = picture.size
    side = max(w, h)
    scale = 1600 / side if side > 1600 else max(1.0, 640 / side)
    nw, nh = (max(32, int(round(v * scale / 32)) * 32) for v in (w, h))
    pixels = np.asarray(picture.resize((nw, nh), Image.BILINEAR), dtype=np.float32) / 255.0
    pixels = (pixels - (.485, .456, .406)) / (.229, .224, .225)
    feed = {session.get_inputs()[0].name: pixels.transpose(2, 0, 1)[None].astype(np.float32)}
    chance = session.run(None, feed)[0][0, 0]
    mask, seen, found = chance > .3, np.zeros((nh, nw), bool), []
    for y0, x0 in zip(*np.nonzero(mask)):
        if seen[y0, x0]:
            continue
        stack, points = [(y0, x0)], []
        seen[y0, x0] = True
        while stack:
            y, x = stack.pop()
            points.append((y, x))
            for yy, xx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                if 0 <= yy < nh and 0 <= xx < nw and mask[yy, xx] and not seen[yy, xx]:
                    seen[yy, xx] = True
                    stack.append((yy, xx))
        if len(points) < 10:
            continue
        points = np.array(points)
        if chance[points[:, 0], points[:, 1]].mean() < .5:
            continue
        (y1, x1), (y2, x2) = points.min(0), points.max(0)
        # сеть даёт ужатое ядро надписи: раздвигаем, чтобы влезли хвосты «Д», «у» и заглавные
        tall, middle = (y2 - y1 + 1) * 1.76, (y1 + y2) / 2
        side_pad = (y2 - y1 + 1) * .9
        fx, fy = w / nw, h / nh
        found.append((max(0, (x1 - side_pad) * fx), max(0, (middle - tall) * fy),
                      min(w, (x2 + side_pad) * fx), min(h, (middle + tall) * fy)))
    found.sort(key=lambda b: (b[1], b[0]))
    lines, row = [], []   # надписи на одной высоте — одна строка, слева направо
    for box in found:
        if row and abs((box[1] + box[3]) / 2 - (row[-1][1] + row[-1][3]) / 2) > (box[3] - box[1]) * .5:
            lines.append(sorted(row))
            row = []
        row.append(box)
    if row:
        lines.append(sorted(row))
    return lines


def plate(crop):
    """Одна надпись: тёмные буквы на белом, высотой 48 точек, с полем."""
    import numpy as np
    from PIL import Image, ImageOps
    gray = np.asarray(crop.convert("L"), dtype=np.float32)
    rim = np.concatenate([gray[0], gray[-1], gray[:, 0], gray[:, -1]])
    ground = float(np.median(rim))
    away = gray - ground
    strong = np.abs(away) > 20
    if strong.any() and (away[strong] > 0).mean() > .5:   # светлые буквы на тёмном
        gray, ground = 255 - gray, 255 - ground
    low = float(gray.min())
    gray = np.clip((gray - low) / max(1.0, ground - low) * 255, 0, 255).astype("uint8")
    image = Image.fromarray(gray)
    k = 48 / max(1, image.height)
    image = image.resize((max(1, int(image.width * k)), max(1, int(image.height * k))), Image.LANCZOS)
    return ImageOps.expand(image, 12, fill=255)


def read(picture, langs):
    try:
        import tesserocr
    except ImportError:
        raise Failed("на этой системе нет движка распознавания") from None
    session = spotter()
    try:
        if session is not None:
            with tesserocr.PyTessBaseAPI(path=str(folder()) + os.sep, lang="+".join(langs),
                                         psm=tesserocr.PSM.SINGLE_LINE) as api:
                lines = []
                for row in spots(picture, session):
                    words = []
                    for box in row:
                        api.SetImage(plate(picture.crop(tuple(int(v) for v in box))))
                        word = " ".join(api.GetUTF8Text().split())
                        if re.search(r"\w", word):   # одни черты и точки — это не текст
                            words.append(word)
                    if words:
                        lines.append("  ".join(words))
                return tidy("\n".join(lines))
        with tesserocr.PyTessBaseAPI(path=str(folder()) + os.sep, lang="+".join(langs),
                                     psm=tesserocr.PSM.SPARSE_TEXT) as api:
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
