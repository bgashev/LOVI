"""Плашка выбора в разговоре по эталону «Линза», вариант «Плитки»: загрузка, стили QR-кода
и настройки любого инструмента. У каждого варианта своя плитка с пояснением (вес, «для печати»),
выбранная обведена тонким контуром вполсилы цвета программы."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QFontMetricsF, QImage, QLinearGradient, QPainter, QPainterPath,
                           QPen, QPolygonF)
from PySide6.QtWidgets import QWidget

from .. import pace
from .. import engine, voiceparts
from ..parts import font
from ..accent import shades
from ..widgets import T, reduced_motion
from . import glasscard, lens, qrstyle

WIDE, SHADOW = glasscard.WIDE, 18
LINE, SHOWN = 30, 6  # строка списка роликов и сколько видно разом
PAD, HEAD, LABEL, TILE, GAP, FOOT = 16, 72, 20, 46, 6, 52
LIST_QUALITY = (("best", "Максимум"), ("1080", "1080p"), ("720", "720p"), ("mp3", "MP3"))
FORMATS = (("mp4", "MP4"), ("mkv", "MKV"), ("mp3", "MP3"), ("wav", "WAV"))
# пояснения под плитками: (ключ строки, ключ варианта) → пара слов
HINTS = {
    ("format", "mp4"): "везде", ("format", "mkv"): "как есть",
    ("format", "mp3"): "звук", ("format", "wav"): "без сжатия",
    ("format", "m4a"): "для iPhone", ("format", "svg"): "для макета", ("format", "pdf"): "для печати",
    ("format", "both"): "SVG и PDF",
    ("sub_format", "srt"): "для плееров", ("sub_format", "txt"): "просто читать",
    ("sub_format", "vtt"): "для сайта",
    ("strength", "light"): "без потерь", ("strength", "medium"): "баланс",
    ("strength", "strong"): "мельче, мыльнее",
    ("target_mb", ""): "как выйдет", ("target_mb", "8"): "для чата", ("target_mb", "25"): "для почты",
    ("keep", "minus"): "без голоса", ("keep", "voice"): "только голос", ("keep", "both"): "два файла",
    ("bitrate", "320"): "лучше всего", ("bitrate", "128"): "меньше файл",
    ("speed", ""): "как есть", ("volume", ""): "как есть",
    ("mode", ""): "по листу", ("mode", "half"): "разворот на два", ("mode", "first"): "обложку отдельно",
    ("page", ""): "размер фото", ("margin", "none"): "в край",
    ("factor", "2"): "быстро", ("factor", "4"): "чётче", ("factor", "8"): "долго",
    ("sound", "system"): "что играет", ("sound", "mic"): "твой голос",
}


def columns(count):
    """Сколько плиток в ряд: до четырёх в одну строку, больше — сеткой."""
    return count if count <= 4 else 3 if count in (5, 6, 9) else 4


def tiles(left, top, count, wide=WIDE - 2 * PAD, high=TILE):
    """Прямоугольники плиток и высота, которую они заняли."""
    if not count:
        return [], 0
    cols = columns(count)
    one = (wide - GAP * (cols - 1)) / cols
    rects = [QRectF(left + (i % cols) * (one + GAP), top + (i // cols) * (high + GAP), one, high)
             for i in range(count)]
    lines = (count + cols - 1) // cols
    return rects, lines * high + (lines - 1) * GAP


def inner():
    return QColor(255, 255, 255, 14 if QColor(T["bg"]).lightness() < 128 else 165)


def ease(x):
    return 1 - (1 - max(0.0, min(1.0, x))) ** 3


def weight(size):
    if not size:
        return ""
    return f"≈ {size / 1e9:.1f} ГБ" if size >= 1e9 else f"≈ {max(1, round(size / 1e6))} МБ"


class Card(QWidget):
    """made: {"ask": "download"|"qr", "args": {...}}. chosen отдаёт дополненные настройки."""
    chosen = Signal(dict)

    def __init__(self, made):
        super().__init__()
        self.kind, self.args = made["ask"], dict(made["args"])
        self.info, self.problem = None, ""
        self.born = time.monotonic()
        self.left_at = None  # когда нажали главную кнопку
        self.picks = {"quality": 0, "format": 0, "style": 0}
        self.thumbs = {}     # где сейчас бегунок каждой группы
        self.hover = None
        self.choices = []    # [(ключ качества, надпись, вес)]
        self.form = made.get("form") or {}
        self.tool = made.get("tool", "")
        for number, line in enumerate(self.form.get("rows", [])):
            self.picks[f"row{number}"] = set(line["pick"]) if line["many"] else line["pick"]
        self.setMouseTracking(True)
        self.setCursor(Qt.ArrowCursor)
        self.setAccessibleName("Выбор настроек")
        self.setFocusPolicy(Qt.StrongFocus)
        self.items, self.off, self.first = [], set(), 0  # список роликов
        if self.kind == "qr":
            text = str(self.args.get("text") or (self.args.get("items") or [""])[0])
            try:
                self.codes = [qrstyle.render(text, key, 360) for key, _, _ in qrstyle.STYLES]
            except ValueError:  # столько в один код не помещается
                self.codes, self.problem = [], "Текст слишком длинный для QR-кода"
        self.resize_card()
        self.clock = QTimer(self)
        pace.steady(self.clock)
        self.clock.timeout.connect(self.step)

    def resize_card(self):
        self.tall = 0
        rows, bottom = self.layout(0)
        self.tall = bottom + (FOOT if self.has_foot() else 4)
        self.setFixedSize(WIDE + SHADOW * 2, self.tall + SHADOW * 2)

    def has_foot(self):
        return self.kind != "form" or bool(self.form.get("button"))

    # --- данные ----------------------------------------------------------------------
    def describe(self, info):
        """Что нашлось по ссылке."""
        self.info = info
        if self.kind == "list":
            self.items = info.get("items", [])
            if len(self.items) > 10:  # длинный список целиком по одной кнопке не качаем
                self.off = {item["n"] for item in self.items[5:]}
            self.resize_card()
            return self.wake()
        if self.kind == "subs":
            return self.subtitles(info)
        self.choices = list(info.get("qualities") or [("best", "Максимум", 0)])[:4]
        names = [label for _, label, _ in self.choices]
        self.picks["quality"] = names.index("1080p") if "1080p" in names else 0
        self.thumbs.pop("quality", None)
        self.resize_card()
        self.wake()

    def subtitles(self, info):
        """Нашлись дорожки: дальше это обычная плашка из строк."""
        tracks = (info.get("subs") or [])[:5]
        if not tracks:
            return self.fail("У этого ролика нет субтитров")
        short = {"ru": "Рус", "en": "Англ", "kk": "Қаз"}
        self.form = {"title": str(info.get("title") or "Субтитры"), "sub": "Субтитры",
                     "button": "Скачать", "rows": [
                         {"key": "lang", "label": "Язык", "pick": 0, "many": False,
                          "options": [[t["code"], short.get(t["code"].split("-")[0],
                                                            t["code"].split("-")[0].upper())]
                                      for t in tracks]},
                         {"key": "sub_format", "label": "Формат", "pick": 0, "many": False,
                          "options": [["srt", "SRT"], ["txt", "Текст"], ["vtt", "VTT"]]}]}
        self.kind = "form"
        self.born = time.monotonic()
        self.picks.update(row0=0, row1=0)
        self.resize_card()
        self.wake()

    def fail(self, problem):
        self.problem = problem or "Не смог разобрать ссылку"
        self.resize_card()
        self.wake()

    def result(self):
        args = dict(self.args)
        if self.kind == "form":  # только сам выбор, в настройки его переводит forms.apply
            chosen = {}
            for number, line in enumerate(self.form["rows"]):
                pick = self.picks[f"row{number}"]
                chosen[line["key"]] = [line["options"][i][0] for i in sorted(pick)] \
                    if line["many"] else line["options"][pick][0]
            if self.args.get("what") == "subs":
                return dict(self.args, **chosen)
            return chosen
        if self.kind == "list":
            if self.problem:
                return dict(self.args, pick="all", quality="best")
            wanted = [str(i["n"]) for i in self.items if i["n"] not in self.off]
            name = LIST_QUALITY[self.picks.get("quality", 0)][0]
            args.update(pick="all" if len(wanted) == len(self.items) else ",".join(wanted))
            if name == "mp3":
                args.update(what="audio", quality="mp3")
            else:
                args.update(what="video", quality=name)
            return args
        if self.kind == "qr":
            args["style"] = qrstyle.STYLES[self.picks["style"]][0]
            return args
        name = FORMATS[self.picks["format"]][0]
        if name in ("mp3", "wav"):
            args.update(what="audio", quality=name)
        else:
            res = self.choices[self.picks["quality"]][0] if self.choices else "best"
            args.update(what="video", quality=engine.join_video(res, name))
        return args

    def size_text(self):
        if not self.info:
            return ""
        name = FORMATS[self.picks["format"]][0]
        if name in ("mp3", "wav"):
            return weight(engine.audio_size(name, self.info.get("duration"),
                                            self.info.get("audio_size", 0)))
        return weight(self.choices[self.picks["quality"]][2]) if self.choices else ""

    # --- движение --------------------------------------------------------------------
    def wake(self):
        self.clock.start()
        self.update()

    def showEvent(self, event):
        self.wake()
        super().showEvent(event)

    def hideEvent(self, event):
        self.clock.stop()
        super().hideEvent(event)

    def step(self):
        moving = False
        for group, (place, goal) in list(self.thumbs.items()):
            place += (goal - place) * .22
            moving |= abs(goal - place) > .004
            self.thumbs[group] = (place, goal)
        now = time.monotonic()
        if self.left_at is not None and now - self.left_at > .28:
            self.clock.stop()
            self.left_at = None
            self.setEnabled(False)
            self.chosen.emit(self.result())
            return
        waiting = self.waiting()
        if not (moving or waiting or self.left_at is not None or now - self.born < 1.2):
            self.clock.stop()
        self.update()

    def waiting(self):
        """Ещё узнаём, что по ссылке."""
        return self.kind in ("download", "list", "subs") and not self.info and not self.problem

    def glint(self, p, shape, strength=26):
        """Мягкий блик, который раз за разом проходит по всей плашке: один на все плитки, поэтому читается волной."""
        if not self.waiting() or reduced_motion():
            return
        box = self.box()
        run = (time.monotonic() - self.born) % 1.5 / 1.5
        at = box.left() - 150 + (box.width() + 300) * run
        sweep = QLinearGradient(at - 90, box.top(), at + 90, box.top() + 70)
        clear, light = QColor(T["ac"]), QColor(T["ac"])
        clear.setAlpha(0)
        light.setAlpha(strength)
        for stop, colour in ((0, clear), (.5, light), (1, clear)):
            sweep.setColorAt(stop, colour)
        p.fillPath(shape, sweep)

    def skeleton(self, p, rect, order):
        """Заготовка надписи вместо «…»: две полоски, дышат по очереди."""
        breath = 0.0 if reduced_motion() else .5 + .5 * math.sin(time.monotonic() * 4 - order * .8)
        colour = QColor(T["fg"])
        p.setPen(Qt.NoPen)
        for top, wide, high, alpha in ((12, .52, 9, 30), (28, .34, 7, 18)):
            colour.setAlpha(int(alpha + alpha * breath))
            p.setBrush(colour)
            p.drawRoundedRect(QRectF(rect.left() + 11, rect.top() + top, rect.width() * wide, high), high / 2, high / 2)

    # --- геометрия -------------------------------------------------------------------
    def box(self):
        return QRectF(SHADOW, SHADOW - 4, WIDE, self.tall)

    def options(self, number, line):
        """Надпись плитки и пояснение: из «Подробно · все ноты» или из подсказок выше."""
        found = []
        for key, label in line["options"]:
            name, _, hint = str(label).partition(" · ")
            found.append((name, hint or HINTS.get((line["key"], str(key)), "")))
        return found

    def rows(self):
        """[(группа, подпись, [(надпись, пояснение)], тусклая, несколько)] сверху вниз."""
        if self.kind == "form":
            return [(f"row{n}", line["label"], self.options(n, line), False, line["many"])
                    for n, line in enumerate(self.form.get("rows", []))]
        if self.kind == "list":
            return [("quality", "Качество", [(label, HINTS.get(("list", key), ""))
                                             for key, label in LIST_QUALITY], False, False)] \
                if self.items else []
        if self.kind == "subs":
            return []
        if self.kind == "download":
            if self.problem:
                return []
            audio = self.picks["format"] > 1
            quality = [(label, weight(size)) for _, label, size in self.choices] or \
                [("…", "") for _ in range(4)]
            return [("quality", "Качество · для звука не нужно" if audio else "Качество", quality,
                     audio or not self.choices, False),
                    ("format", "Формат", [(label, HINTS.get(("format", key), ""))
                                          for key, label in FORMATS], not self.info, False)]
        return []

    def layout(self, top):
        """Ряды плиток с их прямоугольниками и где кончилось содержимое."""
        x, y = SHADOW + PAD, top + HEAD
        if self.kind == "list" and self.items:
            y += LINE * min(SHOWN, len(self.items)) + 10 + 10
        if self.kind == "qr":
            one = (WIDE - 2 * PAD - 2 * 8) / 3
            y += (one + 42 if not self.problem else 30) + 10
        placed = []
        for group, label, options, dim, many in self.rows():
            if label:
                y += LABEL
            hinted = any(hint for _, hint in options)
            rects, high = tiles(x, y, len(options), high=TILE if hinted else 36)
            placed.append((group, label, options, rects, dim, many))
            y += high + 10
        return placed, y - 4

    def groups(self):
        """{группа: [прямоугольники вариантов]}."""
        box = self.box()
        found = {group: rects for group, _, _, rects, dim, _ in self.layout(box.top())[0] if not dim}
        if self.kind == "qr" and not self.problem:
            one = (WIDE - 2 * PAD - 2 * 8) / 3
            found["style"] = [QRectF(box.left() + PAD + i * (one + 8), box.top() + HEAD, one, one + 42)
                              for i in range(3)]
        if self.kind == "list" and self.items:
            found["video"] = [QRectF(box.left() + PAD + 4, box.top() + HEAD + 5 + LINE * i,
                                     WIDE - 2 * PAD - 8, LINE)
                              for i in range(min(SHOWN, len(self.items)))]
            found["all"] = [QRectF(box.right() - PAD - 100, box.top() + PAD + 6, 100, 30)]
        return found

    def label(self):
        if self.kind == "list":
            count = sum(i["n"] not in self.off for i in self.items)
            return "Скачать всё" if self.problem else f"Скачать {count}"
        if self.kind == "form":
            return self.form.get("button", "")
        if self.kind == "qr":
            return "Сделать"
        return "Скачать как есть" if self.problem else "Скачать"

    def button(self):
        box = self.box()
        icon = self.kind in ("download", "list", "subs")
        wide = QFontMetricsF(font(13, True)).horizontalAdvance(self.label()) + (52 if icon else 34)
        return QRectF(box.right() - PAD - wide, box.bottom() - PAD - 36, wide, 36)

    def ready(self):
        if self.kind == "qr":
            return not self.problem
        if self.kind == "form":  # из нескольких галочек нужна хотя бы одна настройка
            return any(not line["many"] for line in self.form["rows"]) and self.chose_something()
        if self.kind == "list":
            return bool(self.problem) or any(i["n"] not in self.off for i in self.items)
        return bool(self.info or self.problem)

    def chose_something(self):
        rows = self.form["rows"]
        if not any(line["many"] for line in rows):
            return True
        for number, line in enumerate(rows):
            pick = self.picks[f"row{number}"]
            if pick if line["many"] else line["options"][pick][0]:
                return True
        return False

    def under(self, point):
        if self.ready() and self.button().contains(point):
            return ("go", 0)
        for group, rects in self.groups().items():
            for i, rect in enumerate(rects):
                if rect.contains(point):
                    return (group, i)
        return None

    def pick(self, group, index):
        if group == "video":
            self.off ^= {self.items[self.first + index]["n"]}
            return self.wake()
        if group == "all":  # всё отмечено — снять всё, иначе отметить всё
            self.off = set() if self.off else {item["n"] for item in self.items}
            return self.wake()
        if isinstance(self.picks.get(group), set):  # можно отметить несколько
            self.picks[group] ^= {index}
            return self.wake()
        self.picks[group] = index
        if self.form.get("now"):     # одно касание: выбрал — значит ответил
            return self.go()
        if group in self.thumbs:
            self.thumbs[group] = (self.thumbs[group][0], float(index))
        self.wake()

    def go(self):
        if self.left_at is None and self.ready() and self.isEnabled():
            self.left_at = time.monotonic()
            self.wake()

    # --- ввод ------------------------------------------------------------------------
    def wheelEvent(self, event):
        last = max(0, len(self.items) - SHOWN)
        step = -1 if event.angleDelta().y() > 0 else 1
        moved = max(0, min(last, self.first + step))
        if self.kind != "list" or moved == self.first:
            return event.ignore()  # край списка: дальше листается разговор
        self.first = moved
        event.accept()
        self.update()

    def mouseMoveEvent(self, event):
        found = self.under(event.position())
        if found != self.hover:
            self.hover = found
            self.setCursor(Qt.PointingHandCursor if found else Qt.ArrowCursor)
            self.update()

    def leaveEvent(self, _):
        self.hover = None
        self.update()

    def mousePressEvent(self, event):
        found = self.under(event.position())
        if not found:
            return
        if found[0] == "go":
            self.go()
        else:
            self.pick(*found)

    def keyPressEvent(self, event):
        group = "quality" if self.kind == "list" else "row0" if self.kind == "form" else "style" if self.kind == "qr" else "quality" if "quality" in self.groups() else "format"
        rects = self.groups().get(group)
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.go()
        elif rects and event.key() in (Qt.Key_Left, Qt.Key_Right) \
                and not isinstance(self.picks.get(group), set):
            step = 1 if event.key() == Qt.Key_Right else -1
            self.pick(group, (self.picks[group] + step) % len(rects))
        else:
            super().keyPressEvent(event)

    # --- рисование -------------------------------------------------------------------
    def row(self, p, order):
        """Строки выезжают по очереди. Возвращает False, пока строки ещё не видно."""
        share = ease((time.monotonic() - self.born - .12 - order * .09) / .5)
        p.setOpacity(share * self.fading)
        p.resetTransform()
        p.translate(0, (1 - share) * 10)
        return share > 0

    def write(self, p, rect, text, size, colour, bold=True, align=Qt.AlignLeft):
        p.setFont(font(size, bold))
        p.setPen(QColor(colour))
        while size > 9 and QFontMetricsF(p.font()).horizontalAdvance(text) > rect.width() + 1:
            size -= 1           # сначала мельче, и только потом многоточие
            p.setFont(font(size, bold))
        text = QFontMetricsF(p.font()).elidedText(text, Qt.ElideRight, rect.width() + 1)
        p.drawText(rect, align | Qt.AlignVCenter, text)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        left = 0.0 if self.left_at is None else ease((time.monotonic() - self.left_at) / .28)
        self.fading = 1 - left
        grow = ease((time.monotonic() - self.born) / .6)
        box = self.box()
        shown = QRectF(box.left(), box.top(), box.width(), 60 + (box.height() - 60) * grow)
        p.setOpacity(min(1.0, grow * 2) * self.fading)
        glasscard.frame(p, shown.adjusted(.5, .5, -.5, -.5), 26)
        clip = QPainterPath()
        clip.addRoundedRect(shown, 26, 26)
        p.setClipPath(clip)
        self.paint_head(p, box)
        if self.kind == "list":
            self.paint_list(p, box)
        elif self.kind == "qr":
            self.paint_qr(p, box)
        for order, (group, label, options, rects, dim, many) in enumerate(self.layout(box.top())[0]):
            if self.row(p, 2 + order):
                self.paint_tiles(p, group, label, options, rects, dim, many)
        self.glint(p, clip)
        if self.has_foot() and self.row(p, 3 + len(self.rows())):
            self.paint_foot(p, box)
        p.end()

    # шапка: иллюстрация инструмента, что выбираем и чем кончится
    def heading(self):
        """(заголовок, строка под ним, красная ли она)."""
        dots = "." * (int(time.monotonic() * 3) % 4)
        if self.kind == "form":
            return self.form.get("title", ""), self.form.get("sub", ""), False
        if self.kind == "qr":
            items = self.args.get("items") or []
            return "QR-код", self.problem or (f"{len(items)} кодов, один стиль" if items else
                                              str(self.args.get("text", "")).replace("\n", " ")), \
                bool(self.problem)
        url = str(self.args.get("url", ""))
        title = str((self.info or {}).get("title") or url)
        if self.problem:
            return title, self.problem, True
        if self.kind == "list":
            count = sum(i["n"] not in self.off for i in self.items)
            return title, (f"отмечено {count} из {len(self.items)}" if self.items else
                           "смотрю список" + dots), False
        site = engine.platform_of(url) or "Ссылка"
        if not self.info:
            return title, site + " · смотрю, что по ссылке" + dots, False
        seconds = int(self.info.get("duration") or 0)
        under = site + (f" · {seconds // 60}:{seconds % 60:02d}" if seconds else "")
        cut = self.args.get("cut")
        if cut:
            under += f" · кусок {cut[0] // 60}:{cut[0] % 60:02d}–{cut[1] // 60}:{cut[1] % 60:02d}"
        return title, under, False

    def paint_head(self, p, box):
        if not self.row(p, 0):
            return
        x, y = box.left() + PAD, box.top() + PAD
        if self.kind in ("download", "subs"):  # обложка ролика в цветах программы
            art = QRectF(x, y, 58, 40)
            tone = QLinearGradient(art.topLeft(), art.bottomRight())
            main, soft, deep = shades()
            for at, name in ((0, soft), (.55, main), (1, deep)):
                tone.setColorAt(at, QColor(name))
            p.setPen(Qt.NoPen)
            beat = 0.0 if not self.waiting() or reduced_motion() else .5 + .5 * math.sin(time.monotonic() * 4)
            p.setBrush(tone)
            p.drawRoundedRect(art.adjusted(-2 * beat, -2 * beat, 2 * beat, 2 * beat), 12 + beat, 12 + beat)
            p.setBrush(QColor("#ffffff"))
            c = art.center()
            p.drawPolygon(QPolygonF([c + QPointF(-4, -7), c + QPointF(8, 0), c + QPointF(-4, 7)]))
            text = x + 70
        else:
            glyph, tone = self.badge()
            p.drawImage(QRectF(x - 4, y - 4, 48, 48), voiceparts.badge(glyph, tone))
            text = x + 52
        title, under, bad = self.heading()
        right = box.right() - PAD - (108 if self.kind == "list" and self.items else 0)
        self.write(p, QRectF(text, y + 1, right - text, 20), title, 15, T["fg"])
        self.write(p, QRectF(text, y + 21, right - text, 18), under, 12,
                   T["bad"] if bad else T["mu"], False)
        if self.kind == "list" and self.items:
            hit = self.groups()["all"][0]
            self.write(p, hit, "Отметить все" if self.off else "Снять все", 12,
                       T["fg"] if self.hover == ("all", 0) else T["ac"], True, Qt.AlignRight)

    def badge(self):
        """(значок, цвет шара) из того же набора, что у шагов «Нити»."""
        from . import chain  # chain тянет plaque, а тот — эту плашку
        key = {"qr": "make_qr", "list": "download", "download": "download",
               "subs": "download"}.get(self.kind, self.tool)
        _, glyph, tone = chain.look(key) if key else ("", "star", None)
        return glyph, tone

    # плитки
    def is_on(self, group, index):
        pick = self.picks.get(group)
        return index in pick if isinstance(pick, set) else index == pick

    def paint_tile(self, p, rect, on, hover, radius=14):
        p.setPen(Qt.NoPen)
        p.setBrush(inner())
        p.drawRoundedRect(rect, radius, radius)
        line = QColor(T["ac"] if on else T["fg"] if hover else T["line"])
        if on:
            wash = QColor(T["ac"])
            wash.setAlpha(18)
            p.setBrush(wash)
            p.drawRoundedRect(rect, radius, radius)
            line.setAlpha(128)
        elif hover:
            line.setAlpha(70)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(line, 1.5 if on else 1))
        p.drawRoundedRect(rect.adjusted(.75, .75, -.75, -.75), radius - .75, radius - .75)
        if on:  # точка выбора в углу
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]))
            p.drawEllipse(QPointF(rect.right() - 10, rect.top() + 10), 3, 3)

    def paint_tiles(self, p, group, label, options, rects, dim, many):
        if label:
            top = rects[0].top() - LABEL
            self.write(p, QRectF(rects[0].left() + 2, top, WIDE - 2 * PAD, LABEL - 4),
                       label + (" · можно несколько" if many else ""), 12, T["mu"])
        keep = p.opacity()
        if dim:
            p.setOpacity(keep * .4)
        for i, (rect, (name, hint)) in enumerate(zip(rects, options)):
            on = not dim and self.is_on(group, i)
            hover = not dim and self.hover == (group, i)
            self.paint_tile(p, rect, on, hover)
            words = rect.adjusted(10, 0, -16 if on else -10, 0)
            if name == "…":
                p.setOpacity(keep)
                self.skeleton(p, rect, i)
                shape = QPainterPath()
                shape.addRoundedRect(rect, 14, 14)
                self.glint(p, shape, 44)
                p.setOpacity(keep * .4 if dim else keep)
            elif rect.height() >= TILE:
                self.write(p, QRectF(words.left(), rect.top() + 6, words.width(), 18), name, 13,
                           T["fg"])
                self.write(p, QRectF(words.left(), rect.top() + 23, rect.width() - 16, 16), hint, 11,
                           T["mu"], False)
            else:
                self.write(p, words, name, 13, T["fg"])
        p.setOpacity(keep)

    def paint_list(self, p, box):
        if not self.row(p, 1) or not self.items:
            return
        shown = min(SHOWN, len(self.items))
        well = QRectF(box.left() + PAD, box.top() + HEAD, WIDE - 2 * PAD, LINE * shown + 10)
        p.setPen(Qt.NoPen)
        p.setBrush(inner())
        p.drawRoundedRect(well, 14, 14)
        for i, rect in enumerate(self.groups().get("video", [])):
            item = self.items[self.first + i]
            on = item["n"] not in self.off
            mark = QRectF(rect.left() + 6, rect.center().y() - 8, 16, 16)
            if on:
                wash = QColor(T["ac"])
                wash.setAlpha(28)
                p.setBrush(wash)
                edge = QColor(T["ac"])
                edge.setAlpha(140)
                p.setPen(QPen(edge, 1.5))
            else:
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QColor(T["fg"] if self.hover == ("video", i) else T["line"]), 1))
            p.drawRoundedRect(mark, 5, 5)
            if on:
                p.setPen(QPen(QColor(T["ac"]), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                c = mark.center()
                p.drawPolyline(QPolygonF([c + QPointF(-3.5, 0), c + QPointF(-1, 2.5),
                                          c + QPointF(3.5, -2.5)]))
            seconds = int(item.get("duration") or 0)
            self.write(p, QRectF(rect.left() + 32, rect.top(), rect.width() - 92, LINE),
                       f"{item['n']}. {item['title']}", 13, T["fg"] if on else T["mu"], False)
            if seconds:
                self.write(p, QRectF(rect.right() - 58, rect.top(), 50, LINE),
                           f"{seconds // 60}:{seconds % 60:02d}", 11, T["mu"], False, Qt.AlignRight)

    def paint_qr(self, p, box):
        if self.problem or not self.row(p, 1):
            return
        for i, (rect, (_, name, note)) in enumerate(zip(self.groups()["style"], qrstyle.STYLES)):
            on, hover = i == self.picks["style"], self.hover == ("style", i)
            self.paint_tile(p, rect, on, hover, 16)
            side = rect.width() - 16
            picture = QRectF(rect.left() + 8, rect.top() + 8, side, side)
            path = QPainterPath()
            path.addRoundedRect(picture, 10, 10)
            p.save()
            p.setClipPath(path, Qt.IntersectClip)
            p.drawImage(picture, self.codes[i], QRectF(QImage.rect(self.codes[i])))
            p.restore()
            self.write(p, QRectF(rect.left(), picture.bottom() + 5, rect.width(), 18), name, 13,
                       T["fg"], True, Qt.AlignHCenter)
            self.write(p, QRectF(rect.left() + 4, picture.bottom() + 22, rect.width() - 8, 15), note,
                       11, T["mu"], False, Qt.AlignHCenter)

    # низ: капсула с итогом и главная кнопка
    def note(self):
        if self.kind == "form":
            return self.form.get("note", "")
        if self.kind == "list":
            return "колесо листает список" if len(self.items) > SHOWN else ""
        if self.kind == "qr":
            return "сохраню в Загрузки"
        size = self.size_text()
        return f"{size} · в Загрузки" if size else ""

    def paint_foot(self, p, box):
        button = self.button()
        note = self.note()
        if note:
            words = QFontMetricsF(font(12, True)).horizontalAdvance(note) + 28
            cap = QRectF(box.left() + PAD, button.top(), min(words, button.left() - box.left() - PAD - 8),
                         button.height())
            p.setPen(Qt.NoPen)
            p.setBrush(voiceparts.fill())
            p.drawRoundedRect(cap, cap.height() / 2, cap.height() / 2)
            self.write(p, cap.adjusted(14, 0, -12, 0), note, 12, T["fg"] if self.kind == "download"
                       else T["mu"])
        if self.ready():
            icon = "down" if self.kind in ("download", "list", "subs") else ""
            self.paint_button(p, self.label(), icon)
        elif self.kind == "form":
            self.write(p, button, "Отметь нужное", 12, T["mu"], False, Qt.AlignRight)

    def paint_button(self, p, label, icon=""):
        """Главная кнопка «чернилами»: тёмная в светлой теме, светлая в тёмной."""
        rect = self.button()
        ink = QColor(T["fg"])
        if self.hover == ("go", 0):
            rect = rect.translated(0, -1)
            ink = ink.lighter(125) if QColor(T["bg"]).lightness() >= 128 else ink.darker(112)
        p.setPen(Qt.NoPen)
        p.setBrush(ink)
        p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        if not icon:
            return self.write(p, rect, label, 13, T["bg"], True, Qt.AlignHCenter)
        shift = 9   # слово чуть левее, а значок нарисован справа от него
        self.write(p, rect.translated(-shift, 0), label, 13, T["bg"], True, Qt.AlignHCenter)
        wide = QFontMetricsF(font(13, True)).horizontalAdvance(label)
        lens.draw(p, icon, QPointF(rect.center().x() - shift + wide / 2 + 13, rect.center().y() + 1),
                  15, T["bg"], 2.2)
