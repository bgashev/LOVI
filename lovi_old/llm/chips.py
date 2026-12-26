"""Значки вместо символов: плашка файла в своём сообщении и в карточке инструмента."""
import os
import re

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QWidget

from ..parts import font
from ..widgets import T
from . import lens

KINDS = (("video", "Видео", "mp4 mov mkv webm avi m4v wmv flv mpg mpeg ts mts m2ts 3gp"),
         ("music", "Звук", "mp3 wav flac m4a ogg opus aac wma aif aiff mid midi"),
         ("image", "Фото", "jpg jpeg png webp bmp gif tif tiff heic avif svg ico"),
         ("sheet", "Таблица", "xlsx xlsm xls csv tsv"),
         ("slides", "Презентация", "pptx ppt"),
         ("subs", "Субтитры", "srt vtt ass"),
         ("text", "Документ", "pdf docx doc txt md rtf odt json html xml log"))
MARKED = re.compile(r"(📎|🔗)\s*")  # так вложения записаны в разговоре


def kind_of(name):
    """(значок, что это) по расширению."""
    ext = os.path.splitext(name)[1].lstrip(".").lower()
    for icon, title, known in KINDS:
        if ext in known.split():
            return icon, f"{title} · {ext.upper()}"
    return "file", f"Файл · {ext.upper()}" if ext else "Файл"


def parse(attached):
    """Строка вложений из разговора → [(значок, название, подпись)]."""
    pieces = MARKED.split(attached or "")
    found = []
    for mark, name in zip(pieces[1::2], pieces[2::2]):
        name = name.strip()
        if not name:
            continue
        if mark == "🔗":
            found.append(("link", name, "Статья по ссылке"))
        else:
            icon, title = kind_of(name)
            found.append((icon, name, title))
    return found


def tile(p, box, icon):
    """Скруглённый квадрат цвета акцента с белым значком."""
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(T["ac"]))
    p.drawRoundedRect(box, box.width() * .3, box.width() * .3)
    lens.draw(p, icon, box.center(), box.width() * .56, "#ffffff", 1.8)


class Chip(QWidget):
    """Файл внутри своего сообщения: значок, имя, что это."""

    def __init__(self, icon, name, title):
        super().__init__()
        self.icon, self.name, self.title = icon, name, title
        self.setFixedHeight(46)
        self.setToolTip(name)
        self.setAccessibleName(f"{title}: {name}")
        wide = max(QFontMetrics(font(13, True)).horizontalAdvance(name),
                   QFontMetrics(font(11, False)).horizontalAdvance(title))
        self.setMinimumWidth(min(wide + 64, 300))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        back = QColor(T["fg"])
        back.setAlphaF(.07)
        edge = QColor(T["fg"])
        edge.setAlphaF(.10)
        p.setPen(QPen(edge, 1))
        p.setBrush(back)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 14, 14)
        tile(p, QRectF(7, 7, 32, 32), self.icon)
        room = self.width() - 62
        ink = QColor(T["fg"])
        p.setPen(ink)
        p.setFont(font(13, True))
        name = p.fontMetrics().elidedText(self.name, Qt.ElideMiddle, room)
        p.drawText(QRectF(49, 6, room, 18), Qt.AlignLeft | Qt.AlignVCenter, name)
        ink.setAlphaF(.55)
        p.setPen(ink)
        p.setFont(font(11, False))
        p.drawText(QRectF(49, 23, room, 16), Qt.AlignLeft | Qt.AlignVCenter, self.title)
        p.end()


class Badge(QWidget):
    """Значок типа файла в строке карточки инструмента."""

    def __init__(self, path, size=28, icon=None, quiet=False):
        super().__init__()
        self.icon, self.quiet = icon or kind_of(path)[0], quiet     # quiet: исходник рядом с готовым
        self.setFixedSize(size, size)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if self.quiet:
            back = QColor(T["fg"])
            back.setAlphaF(.12)
            p.setPen(Qt.NoPen)
            p.setBrush(back)
            p.drawRoundedRect(box, box.width() * .3, box.width() * .3)
            lens.draw(p, self.icon, box.center(), box.width() * .56, T["fg"], 1.8)
        else:
            tile(p, box, self.icon)
        p.end()


class State(QWidget):
    """Чем кончилась работа инструмента: кружок со значком вместо буквы-символа."""

    def __init__(self):
        super().__init__()
        self.state = "run"
        self.setFixedSize(18, 18)

    def set(self, state):
        self.state = state
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        colour = QColor(T[{"done": "ok", "fail": "bad"}.get(self.state, "ac")])
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        icon = {"done": "check", "fail": "close", "stop": "stop"}.get(self.state)
        p.setPen(Qt.NoPen)
        if icon:
            p.setBrush(colour)
            p.drawEllipse(box)
            lens.draw(p, icon, box.center(), 12, "#ffffff", 2.8)
        else:  # идёт работа: точка в кольце
            p.setBrush(colour)
            p.drawEllipse(box.center(), 3.5, 3.5)
            colour.setAlphaF(.3)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(colour, 1.5))
            p.drawEllipse(box.adjusted(1, 1, -1, -1))
        p.end()
