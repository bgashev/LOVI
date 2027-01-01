"""Окна поверх «Рядом»: про локальность и сверка значков."""
import math
import time

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPen
from PySide6.QtWidgets import QLineEdit, QWidget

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
        self.access = None        # (что мешает, подпись кнопки, действие) — строка в окне «по адресу»
        self.extra = None
        self.address = QLineEdit(self)
        self.address.setPlaceholderText("IP второго компьютера")
        self.address.setAccessibleName("IP второго компьютера")
        self.address.setAlignment(Qt.AlignCenter)
        self.address.setMaxLength(15)
        self.address.hide()
        self.clock = QTimer(self)
        self.clock.setInterval(40)
        self.clock.timeout.connect(self.update)
        self.hide()

    def present(self, kind, buttons, name="", code=None):
        """buttons: [(подпись, главная, действие)]."""
        for old in self.buttons + ([self.extra] if self.extra else []):
            old.deleteLater()
        self.extra = None
        self.kind, self.name, self.code, self.born = kind, name, code, time.monotonic()
        self.buttons = [Round(self, "", words, lambda slot=slot: self.done(slot), 34,
                              "ac" if main else "soft", "on" if main else "fg", words)
                        for words, main, slot in buttons]
        self.address.setVisible(kind == "find")
        if kind == "find":
            self.address.setFont(face(15, 700))
            self.address.setStyleSheet(f"QLineEdit {{ background: {T['soft']}; border: 1px solid transparent; "
                                       f"border-radius: 19px; color: {T['fg']}; }} "
                                       f"QLineEdit:focus {{ border: 1px solid {T['line']}; }}")
            if self.access:
                words, slot = self.access[1], self.access[2]
                self.extra = Round(self, "", words, slot, 30, "soft", "fg", words)
                self.extra.show()
            self.address.setFocus()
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
        high = 400 if self.kind == "info" else (296 if self.access else 222) if self.kind == "find" else 232
        return QRectF((self.width() - 370) / 2, (self.height() - high) / 2, 370, high)

    def arrange(self):
        card = self.card()
        wide = sum(b.width() for b in self.buttons) + 8 * (len(self.buttons) - 1)
        x = card.center().x() - wide / 2
        for button in self.buttons:
            button.move(int(x), int(card.bottom() - 52))
            x += button.width() + 8
        self.address.setGeometry(int(card.center().x() - 110), int(card.top() + 100), 220, 38)
        if self.extra:
            self.extra.move(int(card.center().x() - self.extra.width() / 2), int(card.top() + 186))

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
        if self.kind == "find":
            text(p, QRectF(card.x(), top + 22, card.width(), 22), "Не видно компьютер?", 17, T["fg"], 800)
            text(p, QRectF(card.x(), top + 50, card.width(), 16), "Открой на нём LOVI → «Рядом» и впиши его IP.", 11, T["mu"], 500)
            text(p, QRectF(card.x(), top + 68, card.width(), 16), "Адрес этого компьютера: " + (self.name or "нет сети"),
                 11, T["fg"], 700)
            if self.access:
                text(p, QRectF(card.x() + 20, top + 158, card.width() - 40, 18), self.access[0], 11, T["mu"], 600)
            return
        text(p, QRectF(card.x() + 16, top + 20, card.width() - 32, 22), f"Это точно «{self.name}»?", 15, T["fg"], 800,
             elide=True)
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
