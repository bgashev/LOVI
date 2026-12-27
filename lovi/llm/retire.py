"""Окно «убери старые модели»: крупно, сколько освободится, из чего это складывается, и одна главная кнопка.

Нажатия, Esc и затемнение — как у обычного вопроса (sure.Ask), своё только лицо."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath, QPen

from ..hotkey import art
from ..studio import face
from ..toolparts import blend
from ..widgets import T, window_shape
from .sure import Ask

ROW, MOST = 34, 4
WHY = "Мы убрали их, чтобы LOVI работала быстрее и меньше нагружала твоё устройство."


class Retire(Ask):
    W, PAD = 420, 28

    def __init__(self, host, old, weigh, after="", trouble="", on_yes=None, on_no=None):
        """old — [(ключ, имя, байты)], weigh — байты словами, after — что LOVI скачает потом."""
        items = [(name, size) for _, name, size in sorted(old, key=lambda one: -one[2])]
        if len(items) > MOST:
            items = items[:MOST - 1] + [(f"И ещё {len(items) - MOST + 1}", sum(size for _, size in items[MOST - 1:]))]
        self.items, self.weigh = items, weigh
        self.total = weigh(sum(size for _, size in items))
        self.note = trouble or (f"Потом LOVI скачает {after}" if after else "Замена уже стоит, ничего скачивать не нужно")
        title = "Старые модели больше не нужны" if len(old) > 1 else "Старая модель больше не нужна"
        lines = [f"{name} · {weigh(size)}" for name, size in items]
        super().__init__(host, title, lines, yes=f"Удалить и освободить {self.total}", no="Выйти из LOVI AI", on_yes=on_yes, on_no=on_no)
        self.lines += [WHY, self.note]
        self.H = self.PAD + 76 + 30 + 26 + 8 + len(items) * ROW + 40 + 58 + 52 + 40 + 14
        self.update()

    def buttons(self):
        """Выйти — тихой строкой внизу, удалить — во всю ширину над ней."""
        c, wide = self.card(), self.W - 2 * self.PAD
        return [QRectF(c.left() + self.PAD, c.bottom() - 46, wide, 32), QRectF(c.left() + self.PAD, c.bottom() - 104, wide, 52)]

    def shades(self):
        return [blend(T["ac"], T["card"], n * .2) for n in range(len(self.items))]

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.setOpacity(self.t)
        p.fillPath(window_shape(self.rect()), QColor(12, 10, 8, 165))
        c = self.card()
        p.setPen(Qt.NoPen)
        for grow in range(16, 0, -1):
            p.setBrush(QColor(0, 0, 0, 1 + (16 - grow) // 5))
            p.drawRoundedRect(c.adjusted(-grow, -grow + 6, grow, grow + 6), 30 + grow, 30 + grow)
        p.setBrush(QColor(T["card"]))
        p.setPen(QPen(QColor(T["line"]), 1.2))
        p.drawRoundedRect(c, 30, 30)
        left, wide, y = c.left() + self.PAD, self.W - 2 * self.PAD, c.top() + self.PAD
        self.say(p, QRectF(left, y, wide, 68), self.total, face(56, 800, True), T["ac"], Qt.AlignHCenter)
        y += 76
        self.say(p, QRectF(left, y, wide, 24), self.title, face(16, 800, True), T["fg"], Qt.AlignHCenter)
        y += 38
        # полоса: из чего складывается место
        bar, whole = QRectF(left, y, wide, 10), sum(size for _, size in self.items) or 1
        clip = QPainterPath()
        clip.addRoundedRect(bar, 5, 5)
        p.save()
        p.setClipPath(clip)
        x, free = left, wide - 3 * (len(self.items) - 1)
        for colour, (_, size) in zip(self.shades(), self.items):
            piece = free * size / whole
            p.fillRect(QRectF(x, y, piece, 10), QColor(colour))
            x += piece + 3
        p.restore()
        y += 22
        for colour, (name, size) in zip(self.shades(), self.items):
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(colour))
            p.drawEllipse(QRectF(left + 2, y + ROW / 2 - 4, 8, 8))
            amount = self.weigh(size)
            room = wide - 30 - QFontMetricsF(face(13, 700)).horizontalAdvance(amount)
            self.say(p, QRectF(left + 20, y, room, ROW), QFontMetricsF(face(13, 600)).elidedText(name, Qt.ElideRight, room), face(13, 600), T["fg"], Qt.AlignLeft)
            self.say(p, QRectF(left, y, wide, ROW), amount, face(13, 700), T["mu"], Qt.AlignRight)
            y += ROW
        self.say(p, QRectF(left, y + 6, wide, 22), QFontMetricsF(face(12, 500)).elidedText(self.note, Qt.ElideRight, wide), face(12, 500), T["mu"], Qt.AlignHCenter)
        # почему так решили
        reason = QRectF(left, y + 36, wide, 50)
        p.setPen(Qt.NoPen)
        p.setBrush(blend(T["card"], T["ac"], .09))
        p.drawRoundedRect(reason, 16, 16)
        p.setFont(face(12, 600))
        p.setPen(QColor(T["fg"]))
        p.drawText(reason.adjusted(14, 4, -14, -4), int(Qt.AlignCenter | Qt.TextWordWrap), WHY)

        quiet, main = self.buttons()
        p.setPen(Qt.NoPen)
        p.setBrush(blend(T["ac"], "#FFFFFF", .12 if 1 in (self.hover, self.key) else 0))
        p.drawRoundedRect(main, 26, 26)
        label = self.labels[1]
        span = QFontMetricsF(face(14, 700)).horizontalAdvance(label)
        x = main.center().x() - (span + 27) / 2
        art.sign(p, "bin", QRectF(x, main.center().y() - 9, 18, 18), QColor(T["on"]), 2.1)
        self.say(p, QRectF(x + 27, main.top(), span + 6, main.height()), label, face(14, 700), T["on"], Qt.AlignLeft)
        self.say(p, quiet, self.labels[0], face(13, 700), T["fg" if 0 in (self.hover, self.key) else "mu"], Qt.AlignHCenter)

    @staticmethod
    def say(p, box, words, kind, ink, side):
        p.setFont(kind)
        p.setPen(QColor(ink))
        p.drawText(box, int(side | Qt.AlignVCenter), words)
