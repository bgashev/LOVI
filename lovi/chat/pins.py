"""Плашка закреплённых над перепиской: нажал — показывает то сообщение, следующим нажатием предыдущее."""
from PySide6.QtCore import QPoint, QRectF, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QWidget

from ..studio import menu, text
from ..toolparts import painter
from ..widgets import T
from .draw import Round, appear, icon, mix, signed, square
from .view import brief

HIGH = 46


class Bar(QWidget):
    def __init__(self, page):
        super().__init__(page)
        self.page, self.found, self.n, self.who = page, [], 0, None
        self.off = Round(self, "x", "Открепить", self.unpin, 28)
        self.setCursor(Qt.PointingHandCursor)
        self.setMouseTracking(True)
        self.hide()

    def show_for(self, who, log):
        found = [m for m in log if m.get("pin")]
        ids = [m["id"] for m in found]
        if who != self.who or ids != [m["id"] for m in self.found]:      # новый список: показываем самое свежее
            self.n = len(found) - 1
        fresh = self.isHidden()
        self.who, self.found = who, found
        self.setVisible(bool(found))
        if found and fresh:
            appear(self, rise=-8)
        self.update()

    def current(self):
        return self.found[self.n] if 0 <= self.n < len(self.found) else None

    def unpin(self):
        message, peer = self.current(), self.page.peer()
        if not message or not peer:
            return
        mid = message["id"]
        if message["pin"] != "both" or not peer.online:
            return self.page.pin(mid, False)
        box = menu(self.window(), signed([("Открепить у себя", lambda: self.page.pin(mid, False)),
                                          ("Открепить у обоих", lambda: self.page.pin(mid, False, True))]))
        box.popup(self.off.mapToGlobal(QPoint(0, self.off.height() + 4)))

    def resizeEvent(self, _):
        self.off.move(self.width() - 40, (self.height() - 28) // 2)

    def mousePressEvent(self, event):
        message = self.current()
        if event.button() != Qt.LeftButton or not message:
            return
        self.page.act("jump", "", message["id"])
        self.n = (self.n - 1) % len(self.found)
        self.update()

    def enterEvent(self, _):
        self.update()

    def leaveEvent(self, _):
        self.update()

    def paintEvent(self, _):
        message = self.current()
        if not message:
            return
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(mix(T["card"], T["ac"], .06) if self.underMouse() else QColor(T["card"]))
        p.drawRect(self.rect())
        p.setBrush(QColor(T["line"]))
        p.drawRect(QRectF(0, self.height() - 1, self.width(), 1))
        count = min(len(self.found), 4)                   # чёрточки: сколько закреплено и какое показано
        step = 30 / count
        lit = min(count - 1, self.n * count // len(self.found))
        for i in range(count):
            p.setBrush(QColor(T["ac"]) if i == lit else mix(T["card"], T["ac"], .3))
            p.drawRoundedRect(QRectF(12, 8 + i * step, 3, step - 2), 1.5, 1.5)
        icon(p, "pushpin", square(34, self.height() / 2 - 1, 17), T["ac"], 2)
        head = "Закреплено" + (f" · {self.n + 1} из {len(self.found)}" if len(self.found) > 1 else "")
        head += " · у обоих" if message["pin"] == "both" else " · только у тебя"
        room = self.width() - 100
        text(p, QRectF(52, 6, room, 15), head, 11, T["ac"], 800, align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        text(p, QRectF(52, 23, room, 16), brief(message).replace("\n", " "), 12, T["fg"], 500,
             align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
