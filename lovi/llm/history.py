"""«Полка»: разговоры рядом с чатом. Поиск, даты, закреплённые, переименовать, вернуть удалённое."""
import datetime
import re
import time

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetrics, QLinearGradient, QPainter, QPen, QPixmap, QRegion
from PySide6.QtWidgets import (QAbstractButton, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QScrollArea, QVBoxLayout, QWidget)

from ..parts import font
from ..widgets import T, button
from .. import haze
from . import lens

WIDE = 276
GAP = 12          # от края окна до раскрытой полки
KEEP = 40  # столько разговоров помним, закреплённые сверх этого не теряются
ENDS = {"video": (".mp4", ".mov", ".mkv", ".webm", ".avi", ".gif"),
        "image": (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".svg", ".heic", ".tif", ".tiff"),
        "voice": (".mp3", ".wav", ".m4a", ".flac", ".ogg", ".aac", ".opus")}


def kind(chat):
    """Значок разговора — по последнему, что в нём сделали."""
    for message in reversed(chat["messages"]):
        made = message.get("media") or {}
        if made.get("kind") in ("image", "video", "voice"):
            return made["kind"]
        for path in [*(made.get("files") or []), made.get("path") or ""]:
            for name, ends in ENDS.items():
                if str(path).lower().endswith(ends):
                    return name
    return "text"


def words(message):
    return str(message.get("shown") or message.get("content") or "")


def snippet(chat):
    for message in reversed(chat["messages"]):
        text = re.sub(r"\s+", " ", re.sub(r"[*_#`>|]+", "", words(message))).strip(" ()")
        if text:
            return text[:120]
    return ""


def group(chat, now=None):
    if chat.get("pin"):
        return "Закреплённые"
    if not chat.get("at"):  # разговоры из прошлых версий: когда были, не знаем
        return "Раньше"
    today = datetime.date.fromtimestamp(now or time.time())
    days = (today - datetime.date.fromtimestamp(chat["at"])).days
    return "Сегодня" if days <= 0 else "Вчера" if days == 1 else "Раньше"


def arranged(chats, query="", now=None):
    """[(заголовок, [разговоры])] — свежие сверху, пустые группы не показываем."""
    query = query.strip().lower().replace("ё", "е")
    found = [c for c in chats if not query or query in
             " ".join([c["title"], *map(words, c["messages"])]).lower().replace("ё", "е")]
    found.sort(key=lambda c: c.get("at", 0), reverse=True)
    heads = ("Закреплённые", "Сегодня", "Вчера", "Раньше")
    groups = [(head, [c for c in found if group(c, now) == head]) for head in heads]
    return [(head, items) for head, items in groups if items]


def stamp(chat):
    """Время ставим, только когда в разговоре что-то появилось: открыть — не значит обновить."""
    count = len(chat["messages"])
    if count != chat.get("count"):
        if "count" in chat or "at" not in chat:
            chat["at"] = time.time()
        chat["count"] = count


def trim(chats, keep=KEEP):
    for chat in reversed(list(chats)):
        if len(chats) <= keep:
            return
        if not chat.get("pin"):
            chats.remove(chat)


def dim() -> QColor:
    """Плашки на чёрной полке: ночью тёмные, днём как везде."""
    return QColor("#171615" if QColor(T["bg"]).lightness() < 128 else T["soft"])


class Row(QAbstractButton):
    menu = Signal()

    def __init__(self, chat, current):
        super().__init__()
        self.chat, self.current = chat, current
        self.kind, self.text = kind(chat), snippet(chat)
        self.setFixedHeight(52)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName(f"Разговор: {chat['title']}")

    def more_box(self):
        return QRectF(self.width() - 34, 12, 28, 28)

    def enterEvent(self, _):
        self.update()

    def leaveEvent(self, _):
        self.update()

    def mouseMoveEvent(self, event):
        self.update()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        spot = event.position()
        if event.button() == Qt.RightButton or (event.button() == Qt.LeftButton
                                                and self.more_box().contains(spot)):
            self.setDown(False)
            return self.menu.emit()
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            return self.click()
        if event.key() == Qt.Key_Menu:
            return self.menu.emit()
        super().keyPressEvent(event)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        hot = self.underMouse() or self.hasFocus()
        ink = QColor(T["bg"] if self.current else T["fg"])
        soft = QColor(ink if self.current else T["mu"])
        if self.current:
            soft.setAlphaF(.65)
        if self.current or hot:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["fg"]) if self.current else dim())
            p.drawRoundedRect(QRectF(self.rect()), 16, 16)
        edge = QColor(ink)
        edge.setAlphaF(.16)
        p.setPen(QPen(edge, 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(10, 12, 28, 28), 10, 10)
        lens.draw(p, self.kind, QPointF(24, 26), 15, ink, 1.8)
        wide = self.width() - 48 - (38 if hot else 10)
        for text, top, size, bold, colour in ((self.chat["title"], 8, 13, True, ink),
                                              (self.text, 27, 11, False, soft)):
            p.setFont(font(size, bold))
            p.setPen(colour)
            p.drawText(QRectF(48, top, wide, 18), Qt.AlignVCenter,
                       QFontMetrics(p.font()).elidedText(text, Qt.ElideRight, int(wide)))
        if hot:
            p.setPen(Qt.NoPen)
            p.setBrush(ink)
            for step in (-5, 0, 5):
                p.drawEllipse(QPointF(self.more_box().center().x() + step, 26), 1.6, 1.6)


class Toast(QFrame):
    """«Удалён… Вернуть» — шесть секунд на передумать."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("toast")
        self.setAttribute(Qt.WA_StyledBackground)
        row = QHBoxLayout(self)
        row.setContentsMargins(18, 7, 8, 7)
        row.setSpacing(14)
        self.label = QLabel()
        row.addWidget(self.label)
        self.back = button("Вернуть", "undo", self.undo)
        row.addWidget(self.back)
        self.action = None
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(6000)
        self.timer.timeout.connect(self.hide)
        self.hide()

    def show_for(self, text, action):
        self.setStyleSheet(
            f"#toast {{ background: {T['fg']}; border-radius: 22px; }}"
            f"#toast QLabel {{ color: {T['bg']}; font-size: 13px; }}"
            f"#toast QPushButton {{ background: {T['ac']}; color: {T['on']}; border: none;"
            " border-radius: 15px; min-height: 30px; padding: 0 14px; font-weight: 800; }")
        self.label.setText("Удалён: " + (text if len(text) <= 28 else text[:27] + "…"))
        self.action = action
        self.adjustSize()
        self.move((self.parentWidget().width() - self.width()) // 2,
                  self.parentWidget().height() - self.height() - 18)
        self.show()
        self.raise_()
        self.timer.start()

    def undo(self):
        action, self.action = self.action, None
        self.hide()
        if action:
            action()


class Slide(QWidget):
    """Полка в пути: её снимок выплывает из-за края окна, у самого края тая в градиенте."""
    FADE = 150

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.shot, self.share = QPixmap(), 0.0
        self.hide()

    def take(self, shelf):
        scale = self.devicePixelRatioF()
        self.shot = QPixmap(shelf.size() * scale)
        self.shot.setDevicePixelRatio(scale)
        self.shot.fill(Qt.transparent)          # углы полки прозрачные, поэтому не grab()
        shelf.render(self.shot, QPoint(), QRegion(), QWidget.RenderFlag.DrawChildren)

    def step(self, share):
        self.share = share
        self.update()

    def paintEvent(self, _):
        if self.shot.isNull():
            return
        scale = self.devicePixelRatioF()
        layer = QPixmap(self.size() * scale)
        layer.setDevicePixelRatio(scale)
        layer.fill(Qt.transparent)
        q = QPainter(layer)
        q.setRenderHint(QPainter.SmoothPixmapTransform)
        q.drawPixmap(QPointF(GAP - (WIDE + GAP) * (1 - self.share), 0), self.shot)
        far = self.FADE * min(1.0, (1 - self.share) * 3)       # доехала: градиента уже нет
        if far > .5:
            veil = QLinearGradient(0, 0, far, 0)
            for n in range(9):
                t = n / 8
                veil.setColorAt(t, QColor(0, 0, 0, round(255 * t * t * (3 - 2 * t))))
            q.setCompositionMode(QPainter.CompositionMode_DestinationIn)
            q.fillRect(self.rect(), veil)
        q.end()
        QPainter(self).drawPixmap(0, 0, layer)


class Shelf(lens.Glass):
    def __init__(self, parent, opened, new, remove, rename, pin, unload):
        """opened(chat), new(), remove(chat), rename(chat, имя), pin(chat), unload — кнопка."""
        super().__init__(26, parent)
        self.black = True          # чисто чёрная подложка ночью, как у окна моделей и плашек в шапке
        self.opened, self.remove_chat, self.rename_chat, self.pin_chat = opened, remove, rename, pin
        self.chats, self.current, self.rows, self.editor = [], None, [], None
        box = QVBoxLayout(self)
        box.setContentsMargins(10, 12, 10, 10)
        box.setSpacing(6)
        self.search = QLineEdit()
        self.search.setObjectName("find")
        self.search.setPlaceholderText("Найти в разговорах")
        self.search.setAccessibleName("Найти в разговорах")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda _: self.refill())
        box.addWidget(self.search)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        holder = QWidget()
        self.list = QVBoxLayout(holder)
        self.list.setContentsMargins(0, 0, 0, 0)
        self.list.setSpacing(2)
        self.list.setAlignment(Qt.AlignTop)
        scroll.setWidget(holder)
        box.addWidget(scroll, 1)
        box.addWidget(button("Новый разговор", "newtalk", new))
        box.addWidget(unload)

    def fill(self, chats, current):
        self.chats, self.current = chats, current
        self.refill()

    def refill(self):
        self.editor = None
        while self.list.count():
            widget = self.list.takeAt(0).widget()
            if widget:
                widget.hide()
                widget.deleteLater()
        self.rows = []
        for head, items in arranged(self.chats, self.search.text()):
            label = QLabel(head.upper())
            label.setObjectName("when")
            self.list.addWidget(label)
            for chat in items:
                row = Row(chat, chat is self.current)
                row.clicked.connect(lambda _=False, chat=chat: self.opened(chat))
                row.menu.connect(lambda row=row: self.menu(row))
                self.list.addWidget(row)
                self.rows.append(row)
        if not self.rows:
            empty = QLabel("Ничего не нашлось" if self.search.text() else "Пока пусто")
            empty.setObjectName("when")
            empty.setAlignment(Qt.AlignCenter)
            self.list.addWidget(empty)

    def menu(self, row):
        chat = row.chat
        lens.drop(row, [("Открепить" if chat.get("pin") else "Закрепить", lambda: self.pin_chat(chat), False, "pin"),
                        ("Переименовать", lambda: self.edit(chat), False, "pencil"),
                        ("Удалить разговор", lambda: self.melt(row), False, "trash")])

    def melt(self, row):
        """Разговор уходит «Дымкой», остальные подтягиваются."""
        haze.remove(row, row.rect(), lambda: self.remove_chat(row.chat), gap=self.list.spacing())

    def edit(self, chat):
        row = next((r for r in self.rows if r.chat is chat), None)
        if row is None:
            return
        self.editor = field = QLineEdit(chat["title"], row)
        field.setObjectName("rename")
        field.setMaxLength(60)
        field.setGeometry(44, 8, row.width() - 52, 36)
        field.installEventFilter(self)
        field.editingFinished.connect(lambda: self.done(chat, field))
        field.show()
        field.setFocus()
        field.selectAll()

    def done(self, chat, field):
        if field is not self.editor:
            return
        self.editor = None
        self.rename_chat(chat, field.text().strip())

    def eventFilter(self, watched, event):
        if watched is self.editor and event.type() == QEvent.KeyPress and event.key() == Qt.Key_Escape:
            self.editor = None
            watched.hide()
            watched.deleteLater()
            return True
        return False

    def restyle_shelf(self, base=""):
        """base — стиль страницы: полка лежит не внутри переписки, а у края окна."""
        plate = dim().name()                            # поиск и «Новый разговор»
        self.setStyleSheet(base + f"""
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; }}
QLineEdit#find {{ background: {plate}; border: 1px solid transparent; border-radius: 16px;
  min-height: 32px; padding: 0 12px; font-size: 13px; color: {T['fg']}; }}
QLineEdit#find:focus {{ border-color: {T['ac']}; }}
QLineEdit#rename {{ background: {T['card']}; border: 1px solid {T['ac']}; border-radius: 10px;
  padding: 0 8px; font-size: 13px; font-weight: 700; color: {T['fg']}; }}
QLabel#when {{ color: {T['mu']}; font-size: 10px; font-weight: 800; padding: 10px 10px 3px; }}
QPushButton#newtalk {{ background: {plate}; border: 1px solid transparent; border-radius: 19px;
  min-height: 36px; font-weight: 800; color: {T['fg']}; }}
QPushButton#newtalk:hover {{ border-color: {T['ac']}; }}
""")
