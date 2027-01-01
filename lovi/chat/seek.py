"""Поиск по переписке: слова, файлы, фото, ссылки и дни. Ищет в памяти, наружу ничего не уходит."""
import re
import time

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QFontMetrics, QPen
from PySide6.QtWidgets import QLineEdit, QWidget

from ..studio import face, text
from ..toolparts import painter
from ..widgets import T
from . import fmt, spoil
from .draw import Round, appear, icon, mix, square

LINK = re.compile(r"(?:https?://|www\.)\S+", re.I)
# (вкладка, какие сообщения в неё попадают)
GLYPHS = ("grid", "dots", "photo", "doc", "out", "mic")
TABS = (("Всё", lambda m, words: True),
        ("Сообщения", lambda m, words: m["kind"] in ("text", "article", "list", "review")),
        ("Фото", lambda m, words: m["kind"] == "photo"),
        ("Файлы", lambda m, words: m["kind"] in ("file", "tool")),
        ("Ссылки", lambda m, words: bool(LINK.search(words))),
        ("Голосовые", lambda m, words: m["kind"] == "voice"))
ICONS = {"text": "doc", "article": "doc", "list": "list", "review": "play", "photo": "photo", "file": "folder",
         "tool": "wand", "voice": "speak"}
ROW = 50


def body(message):
    """Всё, по чему можно найти сообщение. Скрытое спойлером не ищется и не показывается."""
    if message.get("spoiler"):
        return ""
    kind, parts = message["kind"], []
    if kind in ("text", "article"):
        parts.append(spoil.mask(message.get("text", "")))
    elif kind == "list":
        parts += [message.get("title", "")] + [row["t"] for row in message.get("items", ())]
    elif kind == "review":
        parts += [message.get("name", "")] + [row["t"] for row in message.get("items", ())]
    elif kind == "tool":
        parts.append(message.get("title", ""))
    elif kind in ("file", "photo"):
        parts.append(message.get("name", ""))
    parts += [mark["t"] for mark in message.get("marks") or ()]
    parts.append(message.get("heard", ""))
    return " · ".join(part for part in parts if part).replace("\n", " ")


def day(ts, now=None):
    stamp, today = time.localtime(ts), time.localtime(now)
    gone = (today.tm_year - stamp.tm_year) * 365 + today.tm_yday - stamp.tm_yday
    return "Сегодня" if gone == 0 else "Вчера" if gone == 1 else time.strftime("%d.%m", stamp)


def found(log, query="", tab=0, date=None):
    """Подходящие сообщения, свежие сверху."""
    query = query.strip().lower().replace("ё", "е").replace(fmt.ACCENT, "")
    picked = []
    for message in reversed(log):
        if message["kind"] not in ICONS:
            continue
        words = body(message)
        plain = words.lower().replace("ё", "е").replace(fmt.ACCENT, "")
        if TABS[tab][1](message, words) and (date is None or day(message["ts"]) == date) and query in plain:
            picked.append((message, words))
    return picked


class Seek(QWidget):
    def __init__(self, page):
        super().__init__(page)
        self.page, self.tab, self.date, self.rows_, self.scroll, self.hot = page, 0, None, [], 0, 0
        self.field = QLineEdit(self)
        self.field.setPlaceholderText("Найти в переписке")
        self.field.setAccessibleName("Найти в переписке")
        self.field.setClearButtonEnabled(True)
        self.field.textChanged.connect(lambda _: self.refresh())
        self.field.installEventFilter(self)
        self.shut = Round(self, "x", "Закрыть", self.close_, 30, "card", "mu")
        self.shut.corner = 8
        self.slide = QVariantAnimation(self)              # черта под вкладкой переезжает
        self.slide.setDuration(200)
        self.slide.setEasingCurve(QEasingCurve.OutCubic)
        self.slide.valueChanged.connect(lambda _: self.update())
        self.setMouseTracking(True)
        self.hide()

    def showEvent(self, event):
        appear(self, 8, 160)
        super().showEvent(event)

    def hideEvent(self, event):
        super().hideEvent(event)
        self.page.field.setFocus()

    def present(self):
        if not self.page.peer():
            return
        self.field.setStyleSheet(f"QLineEdit {{ background: {T['soft']}; color: {T['fg']}; border: 1px solid transparent; "
                                 f"border-radius: 8px; padding: 0 10px; font-size: 13px; selection-background-color: {T['ac']}; }}"
                                 f"QLineEdit:focus {{ border: 1px solid {T['line']}; }}")
        self.tab, self.date = 0, None
        self.field.clear()
        self.fill()
        self.show()
        self.raise_()
        self.arrange()
        self.refresh()
        self.field.setFocus()

    def close_(self):
        self.hide()

    def fill(self):
        self.setGeometry(self.page.boxes()[1].toRect())

    def refresh(self):
        peer = self.page.peer()
        self.rows_ = found(peer.log if peer else [], self.field.text(), self.tab, self.date)
        self.scroll = self.hot = 0
        self.update()

    def open_(self, n):
        if 0 <= n < len(self.rows_):
            mid = self.rows_[n][0]["id"]
            self.close_()
            self.page.act("jump", "", mid)

    # --- геометрия ---
    def tabs(self):
        metrics, x, boxes = QFontMetrics(face(12, 700)), 16.0, []
        full = [metrics.horizontalAdvance(name) + 30 for name, _ in TABS]
        tight = sum(full) + 2 * len(full) + 24 > self.width()     # узко: подпись только у выбранной
        for n, (name, _) in enumerate(TABS):
            wide = 32 if tight and n != self.tab else full[n]
            boxes.append(QRectF(x, 58, wide, 30))
            x += wide + 2
        return boxes

    def dates(self):
        peer = self.page.peer()
        names = []
        for message in reversed(peer.log if peer else []):
            if message["kind"] in ICONS and day(message["ts"]) not in names:
                names.append(day(message["ts"]))
        metrics, x, boxes = QFontMetrics(face(11, 700)), 16.0, []
        for name in [None] + names:
            wide = metrics.horizontalAdvance(name or "Любая дата") + 18
            if x + wide > self.width() - 16:
                break
            boxes.append((name, QRectF(x, 98, wide, 22)))
            x += wide + 6
        return boxes

    def list_box(self):
        return QRectF(0, 132, self.width(), self.height() - 142)

    def row(self, n):
        return QRectF(0, self.list_box().y() + n * ROW - self.scroll, self.width(), ROW)

    def arrange(self):
        self.field.setGeometry(16, 12, self.width() - 66, 34)
        self.shut.move(self.width() - 42, 14)

    def resizeEvent(self, _):
        self.arrange()

    # --- мышь и клавиши ---
    def pick_tab(self, n):
        boxes = self.tabs()
        self.slide.stop()
        self.slide.setStartValue(boxes[self.tab])
        self.slide.setEndValue(boxes[n])
        self.tab = n
        self.slide.start()
        self.refresh()

    def mousePressEvent(self, event):
        at = event.position()
        if event.button() != Qt.LeftButton:
            return
        for n, box in enumerate(self.tabs()):
            if box.contains(at):
                return self.pick_tab(n)
        for name, box in self.dates():
            if box.contains(at):
                self.date = name
                return self.refresh()
        if self.list_box().contains(at):
            self.open_(int((at.y() - self.list_box().y() + self.scroll) // ROW))

    def mouseMoveEvent(self, event):
        at = event.position()
        over = int((at.y() - self.list_box().y() + self.scroll) // ROW) if self.list_box().contains(at) else -1
        row = 0 <= over < len(self.rows_)
        if row:
            self.hot = over
        chips = any(box.contains(at) for box in self.tabs()) or any(box.contains(at) for _, box in self.dates())
        self.setCursor(Qt.PointingHandCursor if row or chips else Qt.ArrowCursor)
        self.update()

    def wheelEvent(self, event):
        spare = max(0, len(self.rows_) * ROW - int(self.list_box().height()))
        self.scroll = max(0, min(spare, self.scroll - event.angleDelta().y() // 2))
        self.update()

    def key(self, code):
        if code == Qt.Key_Escape:
            self.close_()
        elif code in (Qt.Key_Return, Qt.Key_Enter):
            self.open_(self.hot)
        elif code in (Qt.Key_Down, Qt.Key_Up) and self.rows_:
            self.hot = max(0, min(len(self.rows_) - 1, self.hot + (1 if code == Qt.Key_Down else -1)))
            top = self.hot * ROW
            self.scroll = int(max(min(self.scroll, top), top + ROW - self.list_box().height(), 0))
            self.update()
        else:
            return False
        return True

    def keyPressEvent(self, event):
        self.key(event.key())

    def eventFilter(self, item, event):
        if item is self.field and event.type() == event.Type.KeyPress and self.key(event.key()):
            return True
        return super().eventFilter(item, event)

    # --- рисунок ---
    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(QRectF(self.rect()), 20, 20)
        hair = mix(T["card"], T["mu"], .22)
        boxes = self.tabs()
        for n, ((name, _), box) in enumerate(zip(TABS, boxes)):
            p.setPen(Qt.NoPen)
            on = n == self.tab
            ink = T["fg" if on else "mu"]
            if box.width() <= 32:
                icon(p, GLYPHS[n], square(box.center().x(), box.center().y(), 16), T["mu"])
                continue
            icon(p, GLYPHS[n], square(box.x() + 11, box.center().y(), 13), T["ac"] if on else T["mu"], 2.2)
            text(p, QRectF(box.x() + 21, box.y(), box.width() - 21, box.height()), name, 12, ink, 800 if on else 600,
                 align=Qt.AlignLeft | Qt.AlignVCenter)
        p.setPen(Qt.NoPen)
        p.setBrush(hair)
        p.drawRect(QRectF(0, 88, self.width(), 1))
        under = self.slide.currentValue() if self.slide.state() == QVariantAnimation.Running else boxes[self.tab]
        p.setBrush(QColor(T["ac"]))
        p.drawRect(QRectF(under.x() + 8, 87, under.width() - 16, 2))
        for name, box in self.dates():
            on = name == self.date
            p.setPen(Qt.NoPen if on else QPen(hair, 1))
            p.setBrush(QColor(T["fg"]) if on else Qt.NoBrush)
            p.drawRoundedRect(box, 6, 6)
            text(p, box, name or "Любая дата", 11, T["card" if on else "mu"], 700)
        area = self.list_box()
        if not self.rows_:
            text(p, QRectF(0, area.y() + 60, self.width(), 18), "Ничего не нашлось", 13, T["fg"], 700)
            text(p, QRectF(0, area.y() + 82, self.width(), 16), "Переписка хранится, пока LOVI открыта", 11, T["mu"], 500)
            return
        p.save()
        p.setClipRect(area)
        peer = self.page.peer()
        query = self.field.text().strip()
        for n, (message, words) in enumerate(self.rows_):
            row = self.row(n)
            if not row.intersects(area):
                continue
            if n == self.hot:
                p.setPen(Qt.NoPen)
                p.setBrush(mix(T["card"], T["ac"], .07))
                p.drawRect(row)
                p.setBrush(QColor(T["ac"]))
                p.drawRect(QRectF(0, row.y(), 2, ROW))
            p.setPen(Qt.NoPen)
            p.setBrush(hair)
            p.drawRect(QRectF(46, row.bottom() - 1, row.width() - 46, 1))
            icon(p, ICONS[message["kind"]], square(25, row.center().y(), 16), T["mu"], 1.8)
            who = "Ты" if message["me"] else peer.name
            text(p, QRectF(46, row.y() + 7, row.width() - 170, 16), who, 12, T["fg"], 800,
                 align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
            when = f"{day(message['ts'])}, {time.strftime('%H:%M', time.localtime(message['ts']))}"
            text(p, QRectF(row.right() - 120, row.y() + 7, 104, 16), when, 10, T["mu"], 600,
                 align=Qt.AlignRight | Qt.AlignVCenter)
            self.snippet(p, QRectF(46, row.y() + 26, row.width() - 62, 17), words or TABS[0][0], query)
        p.restore()

    def snippet(self, p, box, words, query):
        """Кусок вокруг найденного, само совпадение подсвечено."""
        font = face(12, 500)
        metrics = QFontMetrics(font)
        at = words.lower().replace("ё", "е").find(query.lower().replace("ё", "е")) if query else -1
        if at > 24:
            words, at = "…" + words[at - 20:], 21
        shown = metrics.elidedText(words, Qt.ElideRight, int(box.width()))
        if 0 <= at and at + len(query) <= len(shown):
            left = box.x() + metrics.horizontalAdvance(shown[:at])
            p.setPen(Qt.NoPen)
            p.setBrush(mix(T["card"], T["ac"], .28))
            p.drawRoundedRect(QRectF(left - 1, box.y(), metrics.horizontalAdvance(shown[at:at + len(query)]) + 2, box.height()), 3, 3)
        p.setFont(font)
        p.setPen(QColor(T["fg"]))
        p.drawText(QPointF(box.x(), box.y() + (box.height() + metrics.ascent() - metrics.descent()) / 2), shown)
