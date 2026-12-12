"""Плашка выбора в разговоре: загрузка, стили QR-кода и настройки любого инструмента."""
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QFontMetricsF, QImage, QLinearGradient, QPainter, QPainterPath,
                           QPen, QPolygonF)
from PySide6.QtWidgets import QWidget

from .. import engine
from ..parts import font
from ..accent import shades
from ..widgets import T, groove, thumb
from . import qrstyle

WIDE, SHADOW = 430, 18
LINE, SHOWN = 30, 6  # строка списка роликов и сколько видно разом
LIST_QUALITY = (("best", "Максимум"), ("1080", "1080p"), ("720", "720p"), ("mp3", "MP3"))
FORMATS = (("mp4", "MP4"), ("mkv", "MKV"), ("mp3", "MP3"), ("wav", "WAV"))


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
        self.clock.setInterval(16)
        self.clock.timeout.connect(self.step)

    def resize_card(self):
        self.tall = 268 if self.kind == "qr" else \
            124 + 46 * len(self.form["rows"]) if self.kind == "form" else \
            166 + LINE * min(SHOWN, len(self.items)) if self.kind == "list" else 214
        self.setFixedSize(WIDE + SHADOW * 2, self.tall + SHADOW * 2)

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
        waiting = self.kind == "download" and not self.info and not self.problem
        if not (moving or waiting or self.left_at is not None or now - self.born < 1.2):
            self.clock.stop()
        self.update()

    # --- геометрия -------------------------------------------------------------------
    def box(self):
        return QRectF(SHADOW, SHADOW - 4, WIDE, self.tall)

    def groups(self):
        """{группа: [прямоугольники вариантов]}."""
        box = self.box()
        if self.kind == "qr":
            if self.problem:
                return {}
            wide = (WIDE - 28 - 16) / 3
            return {"style": [QRectF(box.left() + 14 + i * (wide + 8), box.top() + 14, wide, 188)
                              for i in range(3)]}
        found = {}
        if self.kind == "list":
            if self.items:
                area = QRectF(box.left() + 92, self.button().top() - 48, WIDE - 106, 36)
                wide = (area.width() - 6) / len(LIST_QUALITY)
                found["quality"] = [QRectF(area.left() + 3 + i * wide, area.top() + 3, wide, 30)
                                    for i in range(len(LIST_QUALITY))]
                found["video"] = [QRectF(box.left() + 14, box.top() + 56 + LINE * i, WIDE - 28, LINE)
                                  for i in range(min(SHOWN, len(self.items)))]
                found["all"] = [QRectF(box.right() - 104, box.top() + 16, 90, 30)]
            return found
        if self.kind == "form":
            for number, line in enumerate(self.form["rows"]):
                area = QRectF(box.left() + 92, box.top() + 66 + 46 * number, WIDE - 106, 36)
                wide = (area.width() - 6) / len(line["options"])
                found[f"row{number}"] = [QRectF(area.left() + 3 + i * wide, area.top() + 3, wide, 30)
                                         for i in range(len(line["options"]))]
            return found
        for group, count, top in (("quality", len(self.choices), 66), ("format", len(FORMATS), 112)):
            if group == "quality" and (not count or self.picks["format"] > 1):
                continue
            if group == "format" and not self.info:
                continue
            area = QRectF(box.left() + 92, box.top() + top, WIDE - 106, 36)
            wide = (area.width() - 6) / count
            found[group] = [QRectF(area.left() + 3 + i * wide, area.top() + 3, wide, 30)
                            for i in range(count)]
        return found

    def button(self):
        box = self.box()
        return QRectF(box.right() - 14 - 124, box.bottom() - 14 - 40, 124, 40)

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
        p.setPen(Qt.NoPen)
        for k in range(14, 0, -2):  # мягкая тень внутри своего поля: нигде не обрезается
            p.setBrush(QColor(29, 27, 24, 3))
            p.drawRoundedRect(shown.adjusted(-k, -k + 7, k, k + 5), 26 + k, 26 + k)
        p.setBrush(QColor(T["card"]))
        p.setPen(QPen(QColor(T["line"]), 1))
        p.drawRoundedRect(shown.adjusted(.5, .5, -.5, -.5), 26, 26)
        clip = QPainterPath()
        clip.addRoundedRect(shown, 26, 26)
        p.setClipPath(clip)
        {"qr": self.paint_qr, "form": self.paint_form, "list": self.paint_list,
         "subs": self.paint_download}.get(self.kind, self.paint_download)(p, box)
        p.end()

    def paint_segment(self, p, group, rects, labels):
        area = QRectF(rects[0].left() - 3, rects[0].top() - 3,
                      rects[-1].right() - rects[0].left() + 6, 36)
        groove(p, area, 14)
        place = self.thumbs.setdefault(group, (float(self.picks[group]),) * 2)[0]
        thumb(p, rects[0].translated(place * rects[0].width(), 0), 11)
        for i, (rect, label) in enumerate(zip(rects, labels)):
            lit = i == self.picks[group] or self.hover == (group, i)
            self.write(p, rect, label, 13, T["fg"] if lit else T["mu"], True, Qt.AlignHCenter)

    def paint_button(self, p, label, icon=""):
        rect = self.button()
        if self.hover == ("go", 0):
            rect = rect.translated(0, -2)
            p.setPen(Qt.NoPen)
            glow = QColor(T["ac"])
            glow.setAlpha(55)
            p.setBrush(glow)
            p.drawRoundedRect(rect.translated(0, 7).adjusted(6, 0, -6, 0), 15, 15)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(rect, 15, 15)
        if not icon:
            return self.write(p, rect, label, 13, T["on"], True, Qt.AlignHCenter)
        shift = 10   # слово чуть левее, а значок нарисован справа от него
        self.write(p, rect.translated(-shift, 0), label, 13, T["on"], True, Qt.AlignHCenter)
        face = font(13, True)
        wide = QFontMetricsF(face).horizontalAdvance(label)
        from . import lens
        lens.draw(p, icon, QPointF(rect.center().x() - shift + wide / 2 + 14, rect.center().y() + 1),
                  16, T["on"], 2.4)

    def paint_chips(self, p, group, rects, labels):
        for i, (rect, label) in enumerate(zip(rects, labels)):
            on = i in self.picks[group]
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"] if on else T["soft"]))
            p.drawRoundedRect(rect.adjusted(2, 0, -2, 0), 11, 11)
            self.write(p, rect, label, 11, T["on"] if on else
                       T["fg"] if self.hover == (group, i) else T["mu"], True, Qt.AlignHCenter)

    def paint_form(self, p, box):
        x, y = box.left() + 14, box.top() + 14
        if self.row(p, 0):
            self.write(p, QRectF(x + 2, y, WIDE - 32, 20), self.form["title"], 15, T["fg"])
            self.write(p, QRectF(x + 2, y + 21, WIDE - 32, 18), self.form["sub"], 12, T["mu"], False)
        groups = self.groups()
        for number, line in enumerate(self.form["rows"]):
            if not self.row(p, 1 + number):
                continue
            group = f"row{number}"
            self.write(p, QRectF(x, box.top() + 66 + 46 * number, 76, 36), line["label"], 12,
                       T["mu"], False)
            labels = [label for _, label in line["options"]]
            (self.paint_chips if line["many"] else self.paint_segment)(p, group, groups[group], labels)
        if self.row(p, 1 + len(self.form["rows"])):
            self.write(p, QRectF(x, self.button().top(), WIDE - 160, 40),
                       self.form.get("note", ""), 11, T["mu"], False)
            if self.ready():
                self.paint_button(p, self.form["button"])
            else:
                self.write(p, self.button(), "Отметь нужное", 12, T["mu"], False, Qt.AlignHCenter)

    def paint_list(self, p, box):
        x, y = box.left() + 14, box.top() + 14
        count = sum(i["n"] not in self.off for i in self.items)
        if self.row(p, 0):
            title = str((self.info or {}).get("title") or self.args.get("url", ""))
            under = self.problem or (f"отмечено {count} из {len(self.items)}" if self.items else
                                     "смотрю список" + "." * (int(time.monotonic() * 3) % 4))
            self.write(p, QRectF(x + 2, y, WIDE - 134, 20), title, 15, T["fg"])
            self.write(p, QRectF(x + 2, y + 21, WIDE - 134, 18), under, 12,
                       T["bad"] if self.problem else T["mu"], False)
            if self.items:
                self.write(p, self.groups()["all"][0], "Отметить все" if self.off else "Снять все",
                           12, T["ac"], True, Qt.AlignRight)
        groups = self.groups()
        for i, rect in enumerate(groups.get("video", [])):
            if not self.row(p, 1):
                continue
            item = self.items[self.first + i]
            on = item["n"] not in self.off
            mark = QRectF(rect.left() + 2, rect.center().y() - 9, 18, 18)
            p.setPen(Qt.NoPen if on else QPen(QColor(T["line"]), 1.5))
            p.setBrush(QColor(T["ac"] if on else T["soft"]))
            p.drawRoundedRect(mark, 6, 6)
            if on:
                p.setPen(QPen(QColor(T["on"]), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                c = mark.center()
                p.drawPolyline(QPolygonF([c + QPointF(-4, 0), c + QPointF(-1, 3), c + QPointF(4, -3)]))
            seconds = int(item.get("duration") or 0)
            self.write(p, QRectF(rect.left() + 28, rect.top(), WIDE - 112, LINE),
                       f"{item['n']}. {item['title']}", 13, T["fg"] if on else T["mu"], False)
            if seconds:
                self.write(p, QRectF(rect.right() - 54, rect.top(), 50, LINE),
                           f"{seconds // 60}:{seconds % 60:02d}", 11, T["mu"], False, Qt.AlignRight)
        if "quality" in groups and self.row(p, 2):
            self.write(p, QRectF(x, self.button().top() - 48, 74, 36), "Качество", 12, T["mu"], False)
            self.paint_segment(p, "quality", groups["quality"], [n for _, n in LIST_QUALITY])
        if self.row(p, 3):
            if len(self.items) > SHOWN:
                self.write(p, QRectF(x, self.button().top(), 220, 40), "колесо листает список",
                           11, T["mu"], False)
            if self.ready() and (self.items or self.problem):
                self.paint_button(p, "Скачать всё" if self.problem else f"Скачать {count}", "down")

    def paint_download(self, p, box):
        x, y = box.left() + 14, box.top() + 14
        url = str(self.args.get("url", ""))
        site = engine.platform_of(url) or "Ссылка"
        if self.row(p, 0):
            thumb = QRectF(x, y, 64, 40)
            tone = QLinearGradient(thumb.topLeft(), thumb.bottomRight())
            main, soft, deep = shades()
            for at, name in ((0, soft), (.55, main), (1, deep)):
                tone.setColorAt(at, QColor(name))
            p.setPen(Qt.NoPen)
            p.setBrush(tone)
            p.drawRoundedRect(thumb, 11, 11)
            p.setBrush(QColor("#ffffff"))
            c = thumb.center()
            p.drawPolygon(QPolygonF([c + QPointF(-4, -7), c + QPointF(8, 0), c + QPointF(-4, 7)]))
            title = str((self.info or {}).get("title") or url)
            seconds = int((self.info or {}).get("duration") or 0)
            under = site + (f" · {seconds // 60}:{seconds % 60:02d}" if seconds else "")
            cut = self.args.get("cut")
            if cut:
                under += f" · кусок {cut[0] // 60}:{cut[0] % 60:02d}–{cut[1] // 60}:{cut[1] % 60:02d}"
            if self.problem:
                under = self.problem
            elif not self.info:
                under = site + " · смотрю, что по ссылке" + "." * (int(time.monotonic() * 3) % 4)
            self.write(p, QRectF(x + 76, y + 1, WIDE - 104, 20), title, 15, T["fg"])
            self.write(p, QRectF(x + 76, y + 21, WIDE - 104, 18), under, 12,
                       T["bad"] if self.problem else T["mu"], False)
        groups = self.groups()
        if self.row(p, 1):
            if "quality" in groups:
                self.write(p, QRectF(x, box.top() + 66, 74, 36), "Качество", 12, T["mu"], False)
                self.paint_segment(p, "quality", groups["quality"],
                                   [label for _, label, _ in self.choices])
            elif self.info:
                self.write(p, QRectF(x, box.top() + 66, 300, 36), "Только звук, без картинки",
                           12, T["mu"], False)
        if "format" in groups and self.row(p, 2):
            self.write(p, QRectF(x, box.top() + 112, 74, 36), "Формат", 12, T["mu"], False)
            self.paint_segment(p, "format", groups["format"], [label for _, label in FORMATS])
        if self.ready() and self.row(p, 3):
            self.write(p, QRectF(x, self.button().top(), 200, 40), self.size_text(), 14, T["fg"])
            self.paint_button(p, "Скачать как есть" if self.problem else "Скачать", "down")

    def paint_qr(self, p, box):
        if self.problem:
            self.row(p, 0)
            self.write(p, box.adjusted(18, 0, -18, 0), self.problem, 13, T["bad"])
            return
        rects = self.groups()["style"]
        place = self.thumbs.setdefault("style", (float(self.picks["style"]),) * 2)[0]
        for i, (rect, (_, name, note)) in enumerate(zip(rects, qrstyle.STYLES)):
            if not self.row(p, i):
                continue
            side = rect.width() - 12
            picture = QRectF(rect.left() + 6, rect.top() + 6, side, side)
            path = QPainterPath()
            path.addRoundedRect(picture, 12, 12)
            p.save()
            p.setClipPath(path, Qt.IntersectClip)
            p.drawImage(picture, self.codes[i], QRectF(QImage.rect(self.codes[i])))
            p.restore()
            self.write(p, QRectF(rect.left(), picture.bottom() + 7, rect.width(), 18), name, 13,
                       T["fg"], True, Qt.AlignHCenter)
            self.write(p, QRectF(rect.left(), picture.bottom() + 25, rect.width(), 16), note, 11,
                       T["mu"], False, Qt.AlignHCenter)
        if self.row(p, 2):  # рамка выбора плавно переезжает
            ring = rects[0].translated(place * (rects[0].width() + 8), 0)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["ac"]), 2))
            p.drawRoundedRect(ring, 16, 16)
        if self.row(p, 3):
            items = self.args.get("items") or []
            self.write(p, QRectF(box.left() + 16, self.button().top(), WIDE - 170, 40),
                       f"{len(items)} кодов, один стиль" if items else
                       str(self.args.get("text", "")).replace("\n", " "), 13, T["mu"], False)
            self.paint_button(p, "Сделать")
