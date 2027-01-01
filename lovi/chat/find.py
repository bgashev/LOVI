"""«Не видно компьютер?»: вход по адресу. Два компьютера, между ними связь, которую надо наладить."""
import math
import time

from PySide6.QtCore import QRectF, QRegularExpression, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QPen, QRegularExpressionValidator
from PySide6.QtWidgets import QLineEdit, QWidget

from ..studio import text
from ..toolparts import painter
from ..widgets import T
from .draw import Round, icon, mix, square

WIDE, CELL, GAP, GREEN, AMBER = 420, 62, 14, "#2FA372", "#E2A52E"
PATIENCE = 6.0          # сколько ждём ответа


class Finder(QWidget):
    def __init__(self, page):
        super().__init__(page)
        self.page = page
        self.state, self.since, self.born, self.found, self.asked = "ask", 0.0, 0.0, None, ""
        self.mine, self.access, self.copied = "", None, 0.0
        self.address = QLineEdit(self)               # невидимое поле: цифры рисуем сами, по ячейкам
        self.address.setAccessibleName("IP второго компьютера")
        self.address.setValidator(QRegularExpressionValidator(QRegularExpression(r"[0-9., ]{0,17}")))
        self.address.setStyleSheet("QLineEdit { background: transparent; border: 0; color: transparent; "
                                   "selection-background-color: transparent; selection-color: transparent; }")
        self.address.setAttribute(Qt.WA_MacShowFocusRect, False)
        self.address.textEdited.connect(self.typed)
        self.address.returnPressed.connect(self.submit)
        self.before = ""
        self.go = Round(self, "wifi", "Подключить", self.submit, 38, "ac", "on", "Подключить")
        self.copy = Round(self, "copy", "Скопировать адрес", self.take, 32)
        self.shut = Round(self, "x", "Закрыть", self.close_, 30)
        self.allow = None
        self.clock = QTimer(self)
        self.clock.setInterval(30)
        self.clock.timeout.connect(self.tick)
        self.hide()

    # --- что происходит ---
    def present(self, mine, access):
        self.mine, self.access = mine, access
        prefix = mine.rsplit(".", 1)[0] + "." if mine else ""    # сеть почти всегда та же: остаётся одно число
        self.address.setText(prefix)
        self.before = prefix
        self.state, self.born, self.found = "ask", time.monotonic(), None
        if self.allow:
            self.allow.deleteLater()
            self.allow = None
        if access:
            self.allow = Round(self, "shield", access[1], self.permit, 30, "card", "fg", access[1])
            self.allow.show()
        self.setGeometry(self.page.rect())
        self.arrange()
        self.show()
        self.raise_()
        self.address.setFocus()
        self.clock.start()

    def typed(self, words):
        clean = words.replace(",", ".").replace(" ", ".")
        last = clean.split(".")[-1]
        if len(clean) > len(self.before) and len(last) == 3 and clean.count(".") < 3:
            clean += "."                                          # три цифры — сами переходим дальше
        if clean != words:
            self.address.setText(clean)
        self.before = clean
        if self.state != "ask":
            self.state = "ask"
        self.update()

    def submit(self):
        ip = self.address.text().strip(". ")
        problem = self.page.connect_to(ip)
        self.since, self.asked = time.monotonic(), ip
        self.state, self.problem = ("wrong", problem) if problem else ("knock", "")
        self.update()

    def tick(self):
        now = time.monotonic()
        if self.state == "knock":
            self.found = next((p for p in self.page.engine.contacts() if p.online and p.ip == self.asked), None)
            if self.found:
                self.state, self.since = "found", now
            elif now - self.since > PATIENCE:
                self.state = "silent"
        elif self.state == "found" and now - self.since > 1.4:
            self.close_()
            return self.page.pick(self.found.id)
        self.go.setEnabled(self.state not in ("knock", "found"))
        self.update()

    def take(self):
        QGuiApplication.clipboard().setText(self.mine)
        self.copied = time.monotonic()

    def permit(self):
        if self.access[2]():
            self.access = None
            self.allow.hide()
            self.arrange()

    def close_(self):
        self.clock.stop()
        self.hide()

    # --- раскладка ---
    def card(self):
        high = 424 if self.access else 366
        return QRectF((self.width() - WIDE) / 2, (self.height() - high) / 2, WIDE, high)

    def cells(self):
        card = self.card()
        left = card.center().x() - (4 * CELL + 3 * GAP) / 2
        return [QRectF(left + i * (CELL + GAP), card.y() + 176, CELL, 50) for i in range(4)]

    def arrange(self):
        card, cells = self.card(), self.cells()
        self.address.setGeometry(int(cells[0].x()), int(cells[0].y()), int(cells[3].right() - cells[0].x()), 50)
        self.go.move(int(card.center().x() - self.go.width() / 2), int(card.y()) + 244)
        self.copy.move(int(card.right()) - 60, int(card.y()) + 310)
        self.copy.setVisible(bool(self.mine))
        self.shut.move(int(card.right()) - 44, int(card.y()) + 14)
        if self.allow:
            self.allow.move(int(card.right()) - 28 - self.allow.width(), int(card.y()) + 369)
        self.update()

    def resizeEvent(self, _):
        self.arrange()

    def mousePressEvent(self, event):
        if not self.card().contains(event.position()):
            self.close_()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.close_()

    # --- рисунок ---
    def paintEvent(self, _):
        p = painter(self)
        now = time.monotonic()
        show = min(1.0, (now - self.born) / .22)
        p.fillRect(self.rect(), QColor(0, 0, 0, int(150 * show)))
        card = self.card()
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(card, 28, 28)
        self.bridge(p, card, now)
        title, hint, ink = {
            "ask": ("Не видно компьютер?", "Открой на нём «Messenger» и впиши его адрес", T["mu"]),
            "knock": ("Стучусь…", f"Жду ответа от {self.asked}", T["mu"]),
            "found": ("Есть связь!", f"Нашёлся «{self.found.name}»" if self.found else "", GREEN),
            "silent": ("Тишина", "Проверь адрес и что у него открыта LOVI", T["ac"]),
            "wrong": ("Не тот адрес", getattr(self, "problem", ""), T["ac"]),
        }[self.state]
        text(p, QRectF(card.x(), card.y() + 116, card.width(), 24), title, 18, T["fg"], 800)
        text(p, QRectF(card.x() + 12, card.y() + 144, card.width() - 24, 18), hint, 11, ink, 600)
        self.digits(p, now)
        self.strip(p, card, 300, "desk", "Адрес этого компьютера",
                   "Скопирован" if now - self.copied < 1.5 else self.mine or "нет сети")
        if self.access:
            self.strip(p, card, 358, "shield", "", self.access[0])

    def bridge(self, p, card, now):
        """Два компьютера и связь между ними: вопрос, волны, галочка или разрыв."""
        middle, y = card.center().x(), card.y() + 62
        good = self.state == "found"
        bad = self.state in ("silent", "wrong")
        tone = QColor(GREEN if good else T["ac"])
        left, right = middle - 132, middle + 132
        pen = QPen(tone if good or bad else QColor(T["line"]), 3, Qt.SolidLine, Qt.RoundCap)
        if not good:
            pen.setDashPattern([.1, 2.6])
        p.setPen(pen)
        for a, b in ((left + 40, middle - 24), (middle + 24, right - 40)):
            p.drawLine(int(a), int(y), int(b), int(y))
        p.setPen(Qt.NoPen)
        if self.state == "knock":                          # посылки летят к тому компьютеру
            for i in range(3):
                t = ((now - self.since) * .9 + i / 3) % 1
                dot = QColor(T["ac"])
                dot.setAlphaF(math.sin(t * math.pi))
                p.setBrush(dot)
                p.drawEllipse(square(left + 40 + t * (right - left - 80), y, 9))
        for x, glyph, lit in ((left, "desk", True), (right, "lap", good)):
            if (x == right and self.state == "knock") or good:      # кольца расходятся
                for i in range(2):
                    t = ((now - self.since) * .8 + i / 2) % 1
                    ring = QColor(tone)
                    ring.setAlphaF(.4 * (1 - t))
                    p.setPen(QPen(ring, 2))
                    p.setBrush(Qt.NoBrush)
                    p.drawRoundedRect(square(x, y, 60 + 24 * t), 20 + 8 * t, 20 + 8 * t)
            p.setPen(Qt.NoPen)
            p.setBrush(mix(T["card"], tone.name(), .16) if lit else QColor(T["soft"]))
            p.drawRoundedRect(square(x, y, 60), 20, 20)
            icon(p, glyph, square(x, y, 30), tone if lit else QColor(T["mu"]))
        bob = math.sin(now * 2.6) * 2 if self.state == "ask" else 0
        p.setPen(Qt.NoPen)
        p.setBrush(tone if good or bad else QColor(T["soft"]))
        p.drawEllipse(square(middle, y + bob, 38))
        if good or bad:
            icon(p, "check" if good else "x", square(middle, y, 20), "#FFFFFF", 2.8)
        elif self.state == "ask":
            text(p, QRectF(middle - 19, y - 19 + bob, 38, 38), "?", 18, T["ac"], 900)
        else:
            icon(p, "wifi", square(middle, y, 20), T["ac"], 2.4)

    def digits(self, p, now):
        parts = self.address.text().split(".")[:4]
        active = min(len(parts) - 1, 3) if self.address.hasFocus() and self.state not in ("knock", "found") else -1
        for i, cell in enumerate(self.cells()):
            value = parts[i] if i < len(parts) else ""
            edge = QColor(GREEN if self.state == "found" else T["ac"])
            p.setPen(QPen(edge, 1.8) if i == active or self.state == "found" else Qt.NoPen)
            p.setBrush(mix(T["card"], T["ac"], .08) if i == active else QColor(T["soft"]))
            p.drawRoundedRect(cell, 16, 16)
            text(p, cell, value, 19, T["fg"], 800)
            if i == active and int(now * 2) % 2 == 0 and len(value) < 3:
                x = cell.center().x() + len(value) * 6 + (2 if value else 0)
                p.setPen(QPen(QColor(T["ac"]), 2, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(int(x), int(cell.y() + 15), int(x), int(cell.bottom() - 15))
            if i < 3:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["mu"]))
                p.drawEllipse(square(cell.right() + GAP / 2, cell.bottom() - 13, 4.5))

    def strip(self, p, card, top, glyph, small, big):
        box = QRectF(card.x() + 18, card.y() + top, card.width() - 36, 52)
        warn = glyph == "shield"
        p.setPen(Qt.NoPen)
        p.setBrush(mix(T["card"], AMBER, .14) if warn else QColor(T["soft"]))
        p.drawRoundedRect(box, 18, 18)
        p.setBrush(QColor(AMBER) if warn else QColor(T["card"]))
        p.drawRoundedRect(QRectF(box.x() + 10, box.y() + 10, 32, 32), 11, 11)
        icon(p, glyph, square(box.x() + 26, box.y() + 26, 18), "#FFFFFF" if warn else T["ac"])
        room = box.width() - 52 - (self.allow.width() + 18 if warn else 48)
        if small:
            text(p, QRectF(box.x() + 52, box.y() + 9, room, 15), small, 10, T["mu"], 600, align=Qt.AlignLeft | Qt.AlignVCenter)
            text(p, QRectF(box.x() + 52, box.y() + 25, room, 18), big, 14, T["fg"], 800, align=Qt.AlignLeft | Qt.AlignVCenter)
            return
        first, _, second = big.partition("\n")
        for n, words in enumerate((first, second)):
            text(p, QRectF(box.x() + 52, box.y() + 10 + n * 16, room, 16), words, 11, T["fg"], 700,
                 align=Qt.AlignLeft | Qt.AlignVCenter)
