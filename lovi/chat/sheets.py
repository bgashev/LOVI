"""Окна поверх «Messenger»: про локальность и сверка значков."""
import math
import time

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFontMetricsF, QPen
from PySide6.QtWidgets import QWidget

from ..studio import face, text
from ..toolparts import painter
from ..widgets import T
from .draw import SYMBOLS, TINTS, Round, icon, square

RULES = (("wifi", "Пока LOVI открыта хотя бы у одного", "из двоих, чат на месте"),
         ("moon", "Оба вышли из программы:", "чат удаляется"),
         ("redo", "Новый компьютер или переустановка:", "чат начнётся с нуля"))


class Sheet(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.kind, self.buttons, self.name, self.code = "", [], "", None
        self.born = 0.0
        self.clock = QTimer(self)
        self.clock.setInterval(40)
        self.clock.timeout.connect(self.update)
        self.hide()

    def present(self, kind, buttons, name="", code=None):
        """buttons: [(подпись, главная, действие)]."""
        for old in self.buttons:
            old.deleteLater()
        self.kind, self.name, self.code, self.born = kind, name, code, time.monotonic()
        glyphs = {"Понятно": "check", "Не те": "x", "Совпали": "check"}
        self.buttons = [Round(self, glyphs.get(words, "check"), words, lambda slot=slot: self.done(slot), 34,
                              "ac" if main else "soft", "on" if main else "fg", words)
                        for words, main, slot in buttons]
        self.setGeometry(self.parentWidget().rect())
        self.arrange()
        for button in self.buttons:
            button.show()
        self.show()
        self.raise_()
        if kind == "info":
            self.clock.start()

    def set_code(self, code):
        self.code = code
        self.update()

    def done(self, slot):
        self.clock.stop()
        self.hide()
        slot()

    def card(self):
        high = 400 if self.kind == "info" else 232
        return QRectF((self.width() - 370) / 2, (self.height() - high) / 2, 370, high)

    def arrange(self):
        card = self.card()
        wide = sum(b.width() for b in self.buttons) + 8 * (len(self.buttons) - 1)
        x = card.center().x() - wide / 2
        for button in self.buttons:
            button.move(int(x), int(card.bottom() - 52))
            x += button.width() + 8

    def resizeEvent(self, _):
        self.arrange()

    def mousePressEvent(self, _):
        pass   # щелчки не проходят на переписку под окном

    def paintEvent(self, _):
        p = painter(self)
        p.fillRect(self.rect(), QColor(0, 0, 0, 160))
        card = self.card()
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(card, 26, 26)
        middle, top = card.center().x(), card.top()
        if self.kind == "info":
            self.stage(p, card)
            text(p, QRectF(card.x(), top + 100, card.width(), 24), "Переписка живёт только здесь", 17, T["fg"], 800)
            text(p, QRectF(card.x(), top + 124, card.width(), 16), "Без интернета и серверов, только ваша сеть", 11, T["mu"], 500)
            y = top + 152
            for glyph, first, second in RULES:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["soft"]))
                p.drawRoundedRect(QRectF(card.x() + 26, y + 2, 32, 32), 11, 11)
                icon(p, glyph, square(card.x() + 42, y + 18, 18), T["ac"])
                for i, words in enumerate((first, second)):
                    text(p, QRectF(card.x() + 70, y + 2 + i * 16, card.width() - 90, 16), words, 12, T["fg"], 600,
                         align=Qt.AlignLeft | Qt.AlignVCenter)
                y += 46
            text(p, QRectF(card.x(), y + 4, card.width(), 16), "Принятые файлы остаются в папке.", 11, T["mu"], 500)
            return
        words = f"Это точно «{self.name}»?"
        wide = min(card.width() - 64, QFontMetricsF(face(15, 800)).horizontalAdvance(words) + 2)
        left = middle - (wide + 26) / 2
        icon(p, "shield", square(left + 9, top + 31, 18), T["ac"])
        text(p, QRectF(left + 26, top + 20, wide, 22), words, 15, T["fg"], 800, elide=True,
             align=Qt.AlignLeft | Qt.AlignVCenter)
        x = middle - (4 * 58 + 3 * 10) / 2
        for i in range(4):
            cell = QRectF(x + i * 68, top + 60, 58, 58)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            p.drawRoundedRect(cell, 18, 18)
            if self.code:
                shape, tint = self.code[i]
                icon(p, SYMBOLS[shape], square(cell.center().x(), cell.center().y(), 30), TINTS[tint])
        hint = "Те же значки и цвета у него на экране?" if self.code else "Жду ответ того компьютера…"
        text(p, QRectF(card.x(), top + 132, card.width(), 18), hint, 11, T["mu"], 600)

    def stage(self, p, card):
        """Сообщение летит между компьютерами и рассыпается, когда оба гаснут."""
        t = ((time.monotonic() - self.born) % 5) / 5
        fade = 1 - .75 * min(1, max(0, (t - .55) / .13)) * (1 if t < .93 else 0)
        left, right = card.x() + 56, card.right() - 102
        for x, glyph in ((left, "lap"), (right, "desk")):
            p.setOpacity(fade)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            p.drawRoundedRect(QRectF(x, card.y() + 30, 46, 46), 16, 16)
            icon(p, glyph, square(x + 23, card.y() + 53, 24), T["fg"])
        way = min(1, t / .4)
        way = 1 - (1 - way) ** 3
        x = left + 58 + (right - left - 104) * way
        p.setOpacity(1 if t < .68 else max(0, 1 - (t - .68) / .1))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(QRectF(x, card.y() + 40, 46, 26), 13, 13)
        if t > .68:
            gone = (t - .68) / .32
            p.setOpacity(max(0, 1 - gone))
            for i in range(7):
                angle = i * math.tau / 7
                p.drawEllipse(square(x + 23 + math.cos(angle) * 34 * gone, card.y() + 53 + math.sin(angle) * 30 * gone,
                                     7 * (1 - gone * .6)))
        p.setOpacity(1)
