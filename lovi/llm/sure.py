"""Свой вопрос «Точно?» вместо системного окна: карточка поверх приглушённого окна."""
from PySide6.QtCore import QEasingCurve, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QWidget

from ..hotkey import art
from ..studio import face
from ..toolparts import blend
from ..widgets import T, reduced_motion, window_shape


def picture(line):
    """Значок к строке последствий по её смыслу."""
    line = line.lower()
    for words, name in ((("освобод", "гб", "мб"), "save"), (("скача",), "down"), (("памят",), "bolt"), (("файл", "папк"), "file")):
        if any(w in line for w in words):
            return name
    return "menu"


class Ask(QWidget):
    """Показывается поверх окна `host`; Esc или клик мимо: отмена.

    text — строка или список последствий: у каждого свой значок."""

    W, PAD, FACE = 420, 26, 72
    corner = 99                          # строгий вид (Cut) урезает скругления

    def __init__(self, host, title, text, yes="Удалить", no="Оставить", on_yes=None, danger=True, high=0, on_no=None):
        super().__init__(host)
        self.on_yes, self.on_no, self.danger = on_yes, on_no, danger
        self.title, self.labels = title, (no, yes)
        self.text, self.lines = (text, []) if isinstance(text, str) else ("", [line for line in text if line])
        self.glyph = "art:bin" if danger else "art:ask"
        self.signs = ("undo", "bin") if danger else ("x", "ok")
        self.hover, self.key = -1, -1
        self.t = 1.0 if reduced_motion() else 0.0
        room = self.W - 2 * self.PAD
        self.top = max(self.FACE, self.tall(title, face(19, 800, True), room - self.FACE - 14))
        self.rows = [max(38, self.tall(line, face(13, 500), room - 60) + 18) for line in self.lines]
        middle = sum(self.rows) + 6 * (len(self.rows) - 1) if self.rows else self.tall(text, face(14, 500), room)
        self.H = max(high, round(self.PAD + self.top + 16 + middle + 22 + 46 + self.PAD))
        self.setGeometry(host.rect())
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        host.installEventFilter(self)
        self.show()
        self.raise_()
        self.setFocus()
        if self.t < 1:
            self.anim = QVariantAnimation(self, startValue=0.0, endValue=1.0, duration=280)
            self.anim.setEasingCurve(QEasingCurve.OutCubic)
            self.anim.valueChanged.connect(self.step)
            self.anim.start()

    @staticmethod
    def tall(words, kind, room):
        return QFontMetricsF(kind).boundingRect(QRectF(0, 0, room, 900), int(Qt.TextWordWrap), words).height()

    def step(self, value):
        self.t = value
        self.update()

    def eventFilter(self, obj, event):
        if event.type() == event.Type.Resize and obj is self.parent():
            self.setGeometry(obj.rect())
        return False

    def card(self):
        lift = (1 - self.t) * 14
        return QRectF((self.width() - self.W) / 2, (self.height() - self.H) / 2 + lift, self.W, self.H)

    def buttons(self):
        """Две равные кнопки во всю ширину карточки."""
        c = self.card()
        wide = (self.W - 2 * self.PAD - 10) / 2
        return [QRectF(c.left() + self.PAD + n * (wide + 10), c.bottom() - self.PAD - 46, wide, 46) for n in (0, 1)]

    def paintEvent(self, _):
        from ..voiceparts import badge, cool
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        p.setOpacity(self.t)
        p.fillPath(window_shape(self.rect()), QColor(20, 16, 12, 130))
        c = self.card()
        p.setPen(Qt.NoPen)
        for grow in range(16, 0, -1):
            p.setBrush(QColor(0, 0, 0, 1 + (16 - grow) // 5))
            p.drawRoundedRect(c.adjusted(-grow, -grow + 6, grow, grow + 6), min(28, self.corner) + grow, min(28, self.corner) + grow)
        p.setBrush(QColor(T["card"]))
        p.setPen(QPen(QColor(T["line"]), 1.3))
        p.drawRoundedRect(c, min(28, self.corner), min(28, self.corner))
        tone = T["bad"] if self.danger else T["ac"]
        left, y = c.left() + self.PAD, c.top() + self.PAD
        p.drawImage(QRectF(left - 4, y + (self.top - self.FACE) / 2, self.FACE, self.FACE), badge(self.glyph, tone))
        self.words(p, QRectF(left + self.FACE + 14, y, c.right() - self.PAD - left - self.FACE - 14, self.top), self.title, face(19, 800, True), T["fg"], Qt.AlignVCenter)
        y += self.top + 16
        if self.text:
            self.words(p, QRectF(left, y, self.W - 2 * self.PAD, self.buttons()[0].top() - y), self.text, face(14, 500), T["mu"], Qt.AlignTop)
        for line, high in zip(self.lines, self.rows):
            row = QRectF(left, y, self.W - 2 * self.PAD, high)
            p.setPen(Qt.NoPen)
            p.setBrush(cool())
            p.drawRoundedRect(row, min(15, self.corner), min(15, self.corner))
            art.sign(p, picture(line), QRectF(row.left() + 14, row.center().y() - 9, 18, 18), T["mu"], 2)
            self.words(p, row.adjusted(44, 0, -14, 0), line, face(13, 500), T["fg"], Qt.AlignVCenter)
            y += high + 6
        for n, box in enumerate(self.buttons()):
            on = n in (self.hover, self.key)
            fill = blend(tone, "#FFFFFF", .12 if on else 0) if n else blend(cool(), T["fg"], .08 if on else 0)
            ink = QColor("#FFFFFF" if n else T["fg"])
            p.setPen(Qt.NoPen)
            p.setBrush(fill)
            p.drawRoundedRect(box, min(23, self.corner), min(23, self.corner))
            p.setFont(face(14, 700))
            wide = p.fontMetrics().horizontalAdvance(self.labels[n])
            x = box.center().x() - (wide + 25) / 2
            art.sign(p, self.signs[n], QRectF(x, box.center().y() - 9, 18, 18), ink, 2.1)
            p.setPen(ink)
            p.drawText(QRectF(x + 25, box.top(), wide + 8, box.height()), Qt.AlignLeft | Qt.AlignVCenter, self.labels[n])

    @staticmethod
    def words(p, box, line, kind, ink, how):
        p.setFont(kind)
        p.setPen(QColor(ink))
        p.drawText(box, int(how | Qt.AlignLeft | Qt.TextWordWrap), line)

    def mouseMoveEvent(self, event):
        pos = event.position()
        now = next((i for i, b in enumerate(self.buttons()) if b.contains(pos)), -1)
        if now != self.hover:
            self.hover = now
            self.setCursor(Qt.PointingHandCursor if now >= 0 else Qt.ArrowCursor)
            self.update()

    def mousePressEvent(self, event):
        pos = event.position()
        for i, box in enumerate(self.buttons()):
            if box.contains(pos):
                return self.done(i == 1)
        if not self.card().contains(pos):
            self.done(False)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.done(False)
        elif event.key() in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Tab):
            self.key = 1 - self.key if self.key >= 0 else 0
            self.update()
        elif event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.done(self.key != 0)

    def done(self, yes):
        self.parent().removeEventFilter(self)
        self.hide()
        self.deleteLater()
        then = self.on_yes if yes else self.on_no
        if then:
            then()
