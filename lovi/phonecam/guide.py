"""Плашка «Телефон ругается на сайт?»: что за предупреждение и как открыть страницу.

Экраны телефона нарисованы кодом: они показывают адрес этого компьютера и следуют теме."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel,
                               QVBoxLayout, QWidget)

from ..parts import font
from ..screenrec.tiles import Tile
from ..widgets import T, animate, button

WIDTH, HEIGHT = 860, 556
SCREEN = (160, 286)  # холст одной картинки
STEPS = {
    "ios": (
        ("warn", "Нажми «Подробнее»", "Серая ссылка внизу окна. Не «Закрыть страницу»."),
        ("visit", "«Посетить этот веб-сайт»", "Ссылка в конце текста. Подтверди ещё раз, если спросит."),
        ("start", "«Начать» и «Разрешить»", "Открылась Камера. Разреши камеру и микрофон."),
        ("pc", "Разреши на компьютере", "Здесь появится вопрос про телефон: нажми «Разрешить»."),
    ),
    "android": (
        ("warn", "Нажми «Дополнительные»", "Кнопка слева внизу. Может называться «Подробнее»."),
        ("visit", "«Перейти на сайт»", "Ссылка в самом низу, с пометкой «небезопасно»."),
        ("start", "«Начать» и «Разрешить»", "Открылась Камера. Разреши камеру и микрофон."),
        ("pc", "Разреши на компьютере", "Здесь появится вопрос про телефон: нажми «Разрешить»."),
    ),
}


class Shot(QWidget):
    """Нарисованный экран телефона; то, что нажимать, обведено."""

    def __init__(self, number):
        super().__init__()
        self.number, self.kind, self.system, self.ip = number, "warn", "ios", ""
        self.setMinimumSize(SCREEN[0] * 5 // 8, SCREEN[1] * 5 // 8)    # телефон ужимается, подписи под ним — нет

    def show_step(self, kind, system, ip):
        self.kind, self.system, self.ip = kind, system, ip
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        wide, high = SCREEN
        scale = min(self.width() / wide, self.height() / high)
        p.translate((self.width() - wide * scale) / 2, (self.height() - high * scale) / 2)
        p.scale(scale, scale)
        body = QRectF(1, 1, wide - 2, high - 2)
        p.setPen(QPen(QColor(T["line"]), 2))
        p.setBrush(QColor("#1E1E1F"))
        p.drawRoundedRect(body, 26, 26)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#000000"))
        p.drawRoundedRect(QRectF(wide / 2 - 24, 8, 48, 12), 6, 6)
        getattr(self, "draw_" + self.kind)(p)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        p.drawEllipse(QPointF(18, 36), 11, 11)
        self.text(p, QRectF(7, 25, 22, 22), str(self.number), T["on"], 11, bold=True)

    def text(self, p, box, value, colour="#E4E4E6", size=9, bold=False, align=Qt.AlignCenter):
        face = font(size)
        face.setPixelSize(size)
        face.setBold(bold)
        p.setFont(face)
        p.setPen(QColor(colour))
        p.drawText(box, align | Qt.TextWordWrap, value)
        p.setPen(Qt.NoPen)

    def block(self, p, box, colour, radius=10):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(colour))
        p.drawRoundedRect(box, radius, radius)

    def press(self, p, box):
        """Обводка «нажми сюда» с мягким ореолом."""
        for grow, alpha in ((5, 60), (2, 255)):
            colour = QColor(T["ac"])
            colour.setAlpha(alpha)
            p.setPen(QPen(colour, 2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(box.adjusted(-grow, -grow, grow, grow), 9 + grow, 9 + grow)
        p.setPen(Qt.NoPen)

    def lock(self, p, x, y):
        p.setPen(QPen(QColor("#E0243F"), 3))
        p.setBrush(Qt.NoBrush)
        p.drawArc(QRectF(x + 4, y, 14, 18), 0, 180 * 16)
        p.drawLine(QPointF(x, y), QPointF(x + 24, y + 26))
        self.block(p, QRectF(x + 2, y + 10, 18, 14), "#E0243F", 3)

    def address(self, p):
        self.block(p, QRectF(16, 248, 128, 24), "#303033", 12)
        self.text(p, QRectF(16, 248, 128, 24), self.ip or "192.168.…", "#E4E4E6", 10)

    def draw_warn(self, p):
        ios = self.system == "ios"
        self.block(p, QRectF(8, 66, 144, 160), "#38393B", 12)
        self.lock(p, 20, 78)
        title = "Это подключение не защищено" if ios else "Подключение не защищено"
        self.text(p, QRectF(48, 74, 98, 34), title, size=10, bold=True,
                  align=Qt.AlignLeft | Qt.AlignVCenter)
        self.text(p, QRectF(18, 112, 126, 68), "Сайт может пытаться украсть ваши данные. "
                  "Закройте эту страницу." if ios else "Злоумышленники могут пытаться украсть "
                  "ваши данные.", "#B6B6BA", 9, align=Qt.AlignLeft)
        left = QRectF(18, 190, 70 if ios else 78, 22)
        self.text(p, left, "Подробнее" if ios else "Дополнительные", "#E4E4E6", 9, bold=True)
        self.text(p, QRectF(100, 190, 46, 22), "Закрыть" if ios else "Назад", "#4C95FF", 9)
        self.press(p, left)
        self.address(p)

    def draw_visit(self, p):
        ios = self.system == "ios"
        self.lock(p, 68, 48)
        self.text(p, QRectF(14, 82, 132, 30), "Safari предупреждает о сайте…" if ios else
                  "net::ERR_CERT_AUTHORITY_INVALID", "#E4E4E6", 9, bold=True)
        for k, wide in enumerate((126, 118, 130, 96, 122, 70)):
            self.block(p, QRectF(16, 120 + k * 11, wide, 4), "#55565A", 2)
        link = QRectF(14, 196, 132, 34)
        self.text(p, link, "посетить этот веб-сайт" if ios else
                  f"Перейти на сайт {self.ip} (небезопасно)", "#4C95FF", 10)
        self.press(p, link.adjusted(2, 2, -2, -2))
        self.address(p)

    def draw_start(self, p):
        self.text(p, QRectF(34, 28, 112, 18), getattr(self, "tool", "Камера"), size=10, bold=True)
        button_box = QRectF(40, 66, 80, 30)
        self.block(p, button_box, "#FF5C39", 15)
        self.text(p, button_box, "Начать", "#FFFFFF", 11, bold=True)
        self.press(p, button_box)
        self.block(p, QRectF(12, 122, 136, 104), "#38393B", 14)
        self.text(p, QRectF(20, 130, 120, 50), "Разрешить доступ к камере?" if getattr(self, "tool", "") == "Сканер нот" else "Разрешить доступ к камере и микрофону?", size=10,
                  bold=True)
        allow = QRectF(84, 188, 56, 26)
        self.text(p, QRectF(20, 188, 56, 26), "Нет", "#B6B6BA", 10)
        self.text(p, allow, "Разрешить", "#4C95FF", 9, bold=True)
        self.press(p, allow)
        self.address(p)

    def draw_pc(self, p):
        self.text(p, QRectF(14, 60, 132, 16), "Экран компьютера", "#B6B6BA", 9)
        self.block(p, QRectF(10, 86, 140, 92), T["card"], 12)
        self.text(p, QRectF(16, 94, 128, 36), "Телефон хочет стать камерой", T["fg"], 10, bold=True)
        no, yes = QRectF(18, 140, 54, 24), QRectF(82, 140, 60, 24)
        self.block(p, no, T["soft"], 12)
        self.text(p, no, "Отклонить", T["fg"], 9)
        self.block(p, yes, T["ac"], 12)
        self.text(p, yes, "Разрешить", T["on"], 9, bold=True)
        self.press(p, yes)
        ring = QPainterPath()
        ring.addEllipse(QPointF(80, 222), 22, 22)
        p.fillPath(ring, QColor(T["ok"]))
        p.setPen(QPen(QColor("#FFFFFF"), 4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPolyline([QPointF(70, 222), QPointF(77, 230), QPointF(91, 214)])
        p.setPen(Qt.NoPen)


class Guide(QFrame):
    """Скруглённая плашка поверх страницы: не отдельное окно."""

    def __init__(self, parent, closed, tool="Камера"):
        super().__init__(parent)
        self.tool = tool                # как зовётся страница, которую откроет телефон
        self.setObjectName("guide")
        self.closed, self.system, self.ip, self.area = closed, "ios", "", QRectF()
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(48)
        shadow.setOffset(0, 14)
        shadow.setColor(QColor(0, 0, 0, 110))
        self.setGraphicsEffect(shadow)
        column = QVBoxLayout(self)
        column.setContentsMargins(24, 20, 24, 18)
        column.setSpacing(10)
        top = QHBoxLayout()
        top.addWidget(self.words("Телефон предупредит о сайте. Так и должно быть", "title"), 1)
        self.tiles = {}
        for key, name in (("ios", "iPhone"), ("android", "Android")):
            tile = Tile("seg", name, lambda key=key: self.pick(key))
            tile.setFixedSize(86, 30)
            top.addWidget(tile)
            self.tiles[key] = tile
        column.addLayout(top)
        column.addWidget(self.words(
            "Это не вирус и не мошенники. Страницу открывает твой собственный компьютер по домашней "
            "сети, а сертификат для шифрования LOVI делает сам. Браузер его не знает, поэтому "
            "пугает. В интернет картинка и звук не уходят.", "body"))
        row = QHBoxLayout()
        row.setSpacing(12)
        self.steps = []
        for number in range(1, 5):
            cell = QVBoxLayout()
            cell.setSpacing(5)
            shot, head, note = Shot(number), self.words("", "head"), self.words("", "note")
            head.setMinimumHeight(36)            # две строки: длинная подпись не залезает под телефон
            for item in (head, note):
                item.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
            note.setFixedHeight(50)
            cell.addWidget(shot, 1)
            cell.addWidget(head)
            cell.addWidget(note)
            row.addLayout(cell, 1)
            self.steps.append((shot, head, note))
        column.addLayout(row, 1)
        bottom = QHBoxLayout()
        bottom.addWidget(self.words(
            "Так обходить предупреждение можно только здесь: адрес из QR-кода своей LOVI, телефон "
            "и компьютер в одной сети. На чужих сайтах такие предупреждения не пропускай.", "note"), 1)
        bottom.addSpacing(14)
        bottom.addWidget(button("Понятно", "go", self.dismiss))
        column.addLayout(bottom)
        self.hide()
        self.paint_style()
        self.pick("ios")

    def words(self, value, role):
        item = QLabel(value)
        item.setProperty("role", role)
        item.setWordWrap(True)
        return item

    def paint_style(self):
        self.setStyleSheet(f"""
QFrame#guide {{ background: {T['card']}; border: 1px solid {T['line']}; border-radius: 26px; }}
QFrame#guide QLabel {{ border: none; background: transparent; color: {T['fg']}; }}
QFrame#guide QLabel[role="title"] {{ font-size: 18px; font-weight: 700; }}
QFrame#guide QLabel[role="body"] {{ font-size: 13px; }}
QFrame#guide QLabel[role="head"] {{ font-size: 13px; font-weight: 600; }}
QFrame#guide QLabel[role="note"] {{ font-size: 12px; color: {T['mu']}; }}
""")

    def pick(self, system):
        self.system = system
        for key, tile in self.tiles.items():
            tile.set_on(key == system)
        for (shot, head, note), (kind, title, text) in zip(self.steps, STEPS[system]):
            shot.show_step(kind, system, self.ip)
            shot.tool = self.tool
            if self.tool != "Камера":        # сканеру микрофон не нужен
                text = text.replace("Камера. Разреши камеру и микрофон.", f"{self.tool}. Разреши камеру.")
            head.setText(title)
            note.setText(text)

    def spot(self):
        """Место плашки: по центру области страницы."""
        wide = min(WIDTH, int(self.area.width()) - 16)
        high = min(HEIGHT, int(self.area.height()) - 16)
        return (int(self.area.x() + (self.area.width() - wide) / 2),
                int(self.area.y() + (self.area.height() - high) / 2), wide, high)

    def place(self, area):
        self.area = QRectF(area)
        self.setGeometry(*self.spot())

    def open(self, ip):
        self.ip = ip
        self.pick(self.system)
        self.paint_style()
        x, y, wide, high = self.spot()
        self.setGeometry(x, y + 26, wide, high)
        self.show()
        self.raise_()
        animate(self, 26.0, 0.0, 260, lambda v: self.move(x, y + round(v)))

    def dismiss(self):
        self.hide()
        self.closed()
