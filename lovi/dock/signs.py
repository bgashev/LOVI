"""Перерисованные значки: программа → знак из библиотеки, в одном из четырёх видов. Знаки лежат в signs.bin,
собирает их tools/signs/build.py. Не нашлось знака — буква или свой значок серым."""
import functools
import gzip
import json
import math
import os
import re
import threading
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen

from ..hotkey import art
from ..studio import text

FILE = Path(__file__).with_name("signs.bin")
SIDE = 192
LOOKS = ("line", "duo", "own", "tile")
VARIANTS = ("", "letter", "same")                       # сам знак, буква, свой значок серым
# что это за программа: по имени ярлыка и файла. Готовые знаки брендов идут раньше общих слов
HAND = tuple((re.compile(rule), key) for rule, key in (
    (r"chatgpt|openai|codex", "t:brand-openai"), (r"photoshop", "t:brand-adobe-photoshop"), (r"illustrator", "t:brand-adobe-illustrator"), (r"premiere", "t:brand-adobe-premiere"), (r"after ?effects|afterfx", "t:brand-adobe-after-effects"), (r"indesign", "t:brand-adobe-indesign"),
    (r"corel", "s:coreldraw"), (r"epic ?games", "s:epicgames"), (r"\bea (app|desktop)|eadesktop|ealauncher", "s:ea"), (r"battle\.?net", "s:battledotnet"),
    (r"\bchrome\b", "t:brand-chrome"), (r"msedge|microsoft edge", "t:brand-edge"), (r"firefox", "t:brand-firefox"), (r"internet explorer|iexplore", "t:world"), (r"telegram|ayugram", "t:brand-telegram"), (r"discord", "t:brand-discord"),
    (r"\bsteam\b", "t:brand-steam"), (r"whatsapp", "t:brand-whatsapp"), (r"figma", "t:brand-figma"), (r"\bvlc\b", "t:brand-vlc"), (r"spotify", "t:brand-spotify"), (r"yandex|яндекс", "t:brand-yandex"), (r"\bzoom\b", "t:brand-zoom"),
    (r"\bteams\b", "t:brand-teams"), (r"onedrive", "t:brand-onedrive"), (r"capcut", "t:movie"), (r"fl studio|\bfl64\b|ableton|cubase|reaper|audacity", "t:wave-sine"),
    (r"winword|microsoft word|^word\b", "t:file-type-doc"), (r"\bexcel\b", "t:file-type-xls"), (r"powerpnt|powerpoint", "t:file-type-ppt"), (r"onenote", "t:notebook"), (r"acrobat|\bpdf|\bxps\b", "t:file-type-pdf"),
    (r"visual studio installer", "t:package"), (r"visual studio|devenv|vs ?code", "t:brand-visual-studio"), (r"python|\bidle\b", "t:brand-python"), (r"powershell|pwsh", "t:brand-powershell"), (r"git ?hub", "t:brand-github"),
    (r"\bgit\b", "t:brand-git"), (r"node\.?js|\bnode\b", "t:brand-nodejs"), (r"mysql", "t:brand-mysql"), (r"docker", "t:brand-docker"), (r"\bwsl\b|ubuntu", "t:brand-ubuntu"),
    (r"explorer|проводник", "t:folder"), (r"\b7-?z|winrar|\bzip\b", "t:file-zip"), (r"mspaint|\bpaint\b", "t:palette"), (r"\bcalc|калькулятор", "t:calculator"), (r"notepad|блокнот", "t:notes"),
    (r"snipping|ножниц|screenshot|скрин", "t:screenshot"), (r"taskmgr|task manager|диспетчер задач", "t:activity-heartbeat"), (r"control panel|\bcontrol\b|settings|настройк|параметры|панель управления|configurat", "t:adjustments"),
    (r"regedit|registry|реестр", "t:hierarchy-3"), (r"mstsc|remote desktop|удал[её]нн|anydesk|teamviewer|rustdesk", "t:device-desktop-share"), (r"charmap|character map|символ", "t:letter-case"), (r"\bmagnify\b|\bлупа\b", "t:zoom-in"),
    (r"\bosk\b|keyboard|клавиат", "t:keyboard"), (r"cleanmgr|disk cleanup|очистк|defrag|dfrg|ccleaner", "t:eraser"), (r"player|проигрыват|плеер", "t:player-play"), (r"steps recorder|\bpsr\b|record|запись", "t:capture"),
    (r"performance|perfmon|resmon|resource monitor", "t:chart-line"), (r"event viewer|eventvwr|журнал", "t:list-details"), (r"\bservices\b|службы", "t:settings-cog"), (r"printer|принтер|canon|epson", "t:printer"), (r"\bscan|скан", "t:scan"),
    (r"uninstall|деинсталл|удалить|удаление", "t:trash"), (r"firewall|security|defender|антивирус|kaspersky", "t:shield"), (r"recovery|backup|резерв", "t:history"), (r"\bmemory\b", "t:cpu"), (r"\bodbc\b|\bsql|database", "t:database"),
    (r"system info|msinfo|сведения о системе", "t:info-circle"), (r"scheduler|планиров", "t:calendar-time"), (r"command prompt|командная|\bcmd\b|\bbash\b|terminal|терминал|\bshell\b|prompt", "t:terminal-2"),
    (r"documentation|\bmanual|\bdocs\b|руководств|\bfaq|tutorial|справк", "t:book-2"), (r"website|web pages|home page", "t:world"), (r"installer|\bsetup\b|установ", "t:package"),
    (r"музык|music|\baudio|звук", "t:music"), (r"\bphotos?\b|фото|\bimage", "t:photo"), (r"video|видео", "t:video"), (r"\bmail\b|почт|outlook", "t:mail"), (r"\bchat|\bчат", "t:message-circle"), (r"\bgames?\b|\bигр", "t:device-gamepad-2"),
    (r"calendar|календар", "t:calendar"), (r"\bdisk\b|\bдиск\b", "t:device-floppy"), (r"\bmaps?\b|\bкарты\b", "t:map-2"), (r"weather|погода", "t:cloud"), (r"camera|камера", "t:camera"), (r"\bclock\b|\bчасы\b|будильник", "t:clock"),
    (r"microsoft store|магазин", "t:shopping-bag"), (r"\bfonts?\b|шрифт", "t:typography"), (r"translat|перевод", "t:language"), (r"wallet|кошел|\bbank|банк", "t:wallet"), (r"\bai\b|нейро", "t:sparkles")))
FILES = {"t:file-type-doc": ".doc .docx .rtf .odt", "t:file-type-xls": ".xls .xlsx .csv .ods", "t:file-type-ppt": ".ppt .pptx .odp", "t:file-type-pdf": ".pdf", "t:file-zip": ".zip .rar .7z .tar .gz",
         "t:music": ".mp3 .wav .flac .ogg .m4a .aac .mid", "t:video": ".mp4 .mov .mkv .avi .webm", "t:photo": ".jpg .jpeg .png .webp .bmp .gif .tif .tiff .heic .svg", "t:code": ".py .js .html .css .cpp .cs .java .json",
         "t:brand-adobe-photoshop": ".psd", "t:brand-adobe-illustrator": ".ai .eps", "s:coreldraw": ".cdr", "t:file-text": ".txt .md .log"}
TOOLS = {"qr": "qrcode", "cutout": "background", "photo": "photo-edit", "editor": "movie", "video": "scissors", "audio": "wave-sine", "analysis": "chart-line", "voice": "microphone-off", "metro": "metronome", "notes": "music",
         "dictate": "microphone", "record": "capture"}
_lock, _lib, _made = threading.Lock(), {}, {}


def library():
    """{"t:имя": [пути], "s:имя": [путь]}, {слитное имя: можно ли узнавать внутри длинного названия}."""
    with _lock:
        if not _lib:
            try:
                raw = json.loads(gzip.decompress(FILE.read_bytes()))
            except (OSError, ValueError, EOFError):             # без библиотеки останутся буквы
                raw = {"signs": {}, "loose": []}
            _lib.update(signs=raw["signs"], loose=set(raw["loose"]))
    return _lib


def find(item):
    """Имя знака или None."""
    return known(item["k"], item["path"], item["name"], item["target"])


@functools.lru_cache(2000)
def known(kind, path, name, target):
    signs, loose = library()["signs"], library()["loose"]
    if kind == "folder":
        return "t:folder"
    if kind == "tool":
        tool = "t:" + TOOLS.get(path, "")
        return tool if tool in signs else None
    if kind == "file":
        ext = os.path.splitext(path)[1].lower()
        if ext not in (".exe", ".lnk", ".url"):
            return next((k for k, row in FILES.items() if ext and ext in row.split()), "t:file")
    exe = os.path.splitext(re.split(r"[\\/]", target or path)[-1])[0] if kind != "site" else re.sub(r"^\w+://(www\.)?|/.*$", "", path)
    low = f"{name} {exe}".lower()
    key = next((k for rule, k in HAND if rule.search(low)), None)
    if key and key in signs and not (kind == "site" and key[0] == "t" and "brand" not in key):
        return key
    if kind == "site":                                    # у сайта важно только имя перед зоной: www.youtube.com → youtube
        parts = exe.lower().split(":")[0].split(".")
        own = parts[-2] if len(parts) > 1 else parts[0]
        return "s:" + own if "s:" + own in signs else "t:world"
    for words in (name.lower(), exe.lower()):
        bits = [b for b in re.findall(r"[a-zа-яё0-9+.#]+", words) if not re.fullmatch(r"[\d.]+|x64|x86|bit|app|desktop|hub|launcher|client|edition|pro|free|lite|beta", b)]
        for n in (3, 2, 1):
            for i in range(len(bits) - n + 1):
                one = "".join(bits[i:i + n]).replace("+", "plus").replace(".", "dot").replace("#", "sharp")
                if len(one) > 2 and "s:" + one in signs and (one in loose or n == len(bits)):       # обычное слово знаком считаем, только если это всё название
                    return "s:" + one
    return None


def source(item):
    """Откуда знак: словами для настроек."""
    pick = item.get("sg", "")
    if pick == "same":
        return "свой, серым"
    key = None if pick == "letter" else find(item)
    return "буква" if key is None else "свой знак" if key[0] == "s" or "brand" in key else "по смыслу"


# --- рисунок ---
TOKEN = re.compile(r"[MmLlHhVvCcSsQqTtAaZz]|[-+]?(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?")
SIZE = {"m": 2, "l": 2, "h": 1, "v": 1, "c": 6, "s": 4, "q": 4, "t": 2, "a": 7}


def bend(path, x0, y0, rx, ry, turn, big, sweep, x, y):
    """Дуга SVG кривыми Безье: точна и при крошечных, и при огромных радиусах, и с поворотом."""
    c, s = math.cos(turn), math.sin(turn)
    dx, dy = (x0 - x) / 2, (y0 - y) / 2
    u, v = (c * dx + s * dy) / rx, (c * dy - s * dx) / ry
    far = u * u + v * v
    if not far:
        return
    if far > 1:
        k = math.sqrt(far)
        rx, ry, u, v, far = rx * k, ry * k, u / k, v / k, 1.0
    q = math.sqrt(max(0.0, 1 / far - 1)) * (-1 if big == sweep else 1)
    cu, cv = q * v, -q * u
    a = math.atan2(v - cv, u - cu)
    b = math.atan2(-v - cv, -u - cu) - a
    b = b - math.tau if not sweep and b > 0 else b + math.tau if sweep and b < 0 else b
    parts = max(1, math.ceil(abs(b) / 1.6))
    step = b / parts
    h = 4 / 3 * math.tan(step / 4)
    out = lambda u, v: (c * rx * (u + cu) - s * ry * (v + cv) + (x0 + x) / 2, s * rx * (u + cu) + c * ry * (v + cv) + (y0 + y) / 2)
    for n in range(parts):
        i, j = a + n * step, a + (n + 1) * step
        end = (x, y) if n == parts - 1 else out(math.cos(j), math.sin(j))
        path.cubicTo(*out(math.cos(i) - h * math.sin(i), math.sin(i) + h * math.cos(i)), *out(math.cos(j) + h * math.sin(j), math.sin(j) - h * math.cos(j)), *end)


def trace(words):
    """Любой путь SVG → путь Qt. Флаги дуги бывают слиты со следующим числом: a1 1 0 01.5.5"""
    path = QPainterPath()
    path.setFillRule(Qt.WindingFill)
    at, x, y, sx, sy, own, small, last, was = 0, 0.0, 0.0, 0.0, 0.0, "", False, None, ""
    while True:
        while at < len(words) and words[at] in " ,\n\t":
            at += 1
        if at >= len(words):
            return path
        if words[at].isalpha():
            own, small, at = words[at].lower(), words[at].islower(), at + 1
            if own == "z":
                path.closeSubpath()
                x, y, was = sx, sy, "z"
                continue
        v = []
        for n in range(SIZE[own]):
            while words[at] in " ,\n\t":
                at += 1
            if own == "a" and n in (3, 4):
                v.append(float(words[at]))
                at += 1
            else:
                bit = TOKEN.match(words, at)
                v.append(float(bit.group()))
                at = bit.end()
        ox, oy = (x, y) if small else (0.0, 0.0)
        if was == "z" and own != "m":
            path.moveTo(x, y)
        if own == "m":
            x, y = ox + v[0], oy + v[1]
            sx, sy = x, y
            path.moveTo(x, y)
            own, was = "l", "m"
            continue
        if own == "a":
            to = ox + v[5], oy + v[6]
            if v[0] and v[1]:
                bend(path, x, y, abs(v[0]), abs(v[1]), math.radians(v[2]), bool(v[3]), bool(v[4]), *to)
            else:
                path.lineTo(*to)
        elif own in "cs":
            first = (ox + v[0], oy + v[1]) if own == "c" else (2 * x - last[0], 2 * y - last[1]) if was in "cs" and was else (x, y)
            last, to = (ox + v[-4], oy + v[-3]), (ox + v[-2], oy + v[-1])
            path.cubicTo(*first, *last, *to)
        elif own in "qt":
            last = (ox + v[0], oy + v[1]) if own == "q" else (2 * x - last[0], 2 * y - last[1]) if was in "qt" and was else (x, y)
            to = ox + v[-2], oy + v[-1]
            path.quadTo(*last, *to)
        else:
            to = ox + v[0] if own in "lh" else x, oy + v[-1] if own in "lv" else y
            path.lineTo(*to)
        (x, y), was = to, own


def shapes(key):
    if key not in _made:
        _made[key] = [trace(words) for words in library()["signs"][key]]
    return _made[key]


def tone(own, light, much=.82):
    return QColor.fromHslF(own, much, light) if own is not None else QColor.fromHslF(.72, .08, light)


def paint(p, box, key, look, own, ink):
    """Знак в box. own — цвет программы 0…1 или None, ink — каким цветом линия на этой подложке."""
    z, day = box.width(), QColor(ink).lightness() < 128
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    if look == "tile":
        plate = box.adjusted(z * .04, z * .04, -z * .04, -z * .04)
        fill = QLinearGradient(plate.topLeft(), plate.bottomLeft())
        fill.setColorAt(0, tone(own, .60, .74))
        fill.setColorAt(1, tone(own, .45, .74))
        p.setPen(Qt.NoPen)
        p.setBrush(fill)
        p.drawRoundedRect(plate, z * .25, z * .25)
    colour = QColor("#FFFFFF") if look == "tile" else tone(own, .42 if day else .70) if look == "own" else QColor(ink)
    k = z * (.60 if look == "tile" else .84) / 24
    p.translate(box.center())
    p.scale(k, k)
    p.translate(-12, -12)
    p.setBrush(Qt.NoBrush)
    if key[0] == "s":
        for path in shapes(key):
            p.fillPath(path, colour)
    else:
        rows = shapes(key) if key in library()["signs"] else [art.shape(key[2:])]
        if look == "duo":
            wash = tone(own, .50 if day else .72)
            wash.setAlphaF(.34)
            for path in rows:
                p.fillPath(path, wash)
        for path in rows:
            p.strokePath(path, QPen(colour, 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.restore()


def letter(p, box, words, look, own, ink):
    """Буква в рамке: та же толщина и тот же размер, что у знаков."""
    z = box.width()
    if look == "tile":
        paint(p, box, "a:none", look, own, ink)
        return text(p, box, words, z * .46, "#FFFFFF", 700, True)
    day = QColor(ink).lightness() < 128
    colour = tone(own, .42 if day else .70) if look == "own" else QColor(ink)
    frame = box.adjusted(z * .13, z * .13, -z * .13, -z * .13)
    wash = tone(own, .50 if day else .72)
    wash.setAlphaF(.30)
    p.setPen(QPen(colour, z * .063))
    p.setBrush(wash if look == "duo" else Qt.NoBrush)
    p.drawRoundedRect(frame, z * .2, z * .2)
    text(p, box, words, z * .40, colour, 700, True)


art.PATHS.setdefault("none", "M0 0")


def face(item, look, ink, own, base, halo=False):
    """QImage готового значка. base — нынешняя картинка программы, own — её цвет, halo — тень для значков прямо на обоях."""
    from . import faces
    pick = item.get("sg", "")
    if pick == "same":
        return faces.grey(base)
    key = None if pick == "letter" else find(item)
    sheet = QImage(SIDE, SIDE, QImage.Format_ARGB32_Premultiplied)
    sheet.fill(0)
    p = faces.brush(sheet)
    box = QRectF(0, 0, SIDE, SIDE)
    if key:
        paint(p, box, key, look, own, ink)
    else:
        words = next((c for c in item["name"] if c.isalnum()), "?").upper()
        letter(p, box, words, look, own, ink)
    p.end()
    return soften(sheet) if halo and look != "tile" else sheet


def soften(sheet):
    """Мягкая тень вокруг линии: на светлых обоях белый знак не теряется."""
    small = sheet.scaled(24, 24, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    p = QPainter(small)
    p.setCompositionMode(QPainter.CompositionMode_SourceIn)
    p.fillRect(small.rect(), QColor(0, 0, 0, 170))
    p.end()
    made = QImage(sheet.size(), sheet.format())
    made.fill(0)
    p = QPainter(made)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.drawImage(QRectF(0, 4, SIDE, SIDE), small)
    p.drawImage(0, 0, sheet)
    p.end()
    return made
