"""Страница «Вход»: пропуска с заливкой цветом площадки и окошко «Про вход, честно»."""
from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (QColor, QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPen,
                           QRadialGradient, QTransform)
from PySide6.QtWidgets import QAbstractButton, QGridLayout, QHBoxLayout, QWidget

from .parts import font
from .sites import draw_mark, renderer
from .smart import halt
from .typeface import display
from .widgets import T, animate, button, label, window_shape

# что открывает вход: только то, что реально умеют загрузчики
PERKS = {
    "YouTube": ("Личные плейлисты", "«Понравившиеся» и «Позже»", "Ролики 18+ и для спонсоров"),
    "Instagram": ("Истории и хайлайты", "Закрытые из твоих подписок", "Твоё «Сохранённое»"),
    "TikTok": ("Истории авторов", "Закрытые из твоих подписок", "Ролики не для гостей"),
    "VK": ("Видео «для друзей» и 18+", "Записи закрытых групп", "Фотоальбомы друзей"),
    "X": ("Посты с пометкой 18+", "Закрытые из твоих подписок", "Твои закладки и лайки"),
    "Facebook": ("Видео из закрытых групп", "Фото и альбомы друзей", "Ролики 18+"),
    "Pinterest": ("Твои секретные доски", "Общие доски с друзьями", "Доски закрытых профилей"),
    "Reddit": ("Видео с пометкой 18+", "Видео закрытых сообществ", "Сообщества «на карантине»"),
}
# цвета заливки (слева направо) и свечения
BRANDS = {
    "YouTube": (("#D90000", "#A80000"), "#FF2020"),
    "Instagram": (("#E8682F", "#C21E8C", "#4E3FB5"), "#D6249F"),
    "TikTok": (("#0E4B52", "#121212", "#69122F"), "#25B8C4"),
    "VK": (("#0A6BE0", "#0450AC"), "#0077FF"),
    "X": (("#26262A", "#050505"), "#8A8A90"),
    "Facebook": (("#0B5BD3", "#073F95"), "#0866FF"),
    "Pinterest": (("#B50D1F", "#7E0714"), "#E60023"),
    "Reddit": (("#D83C00", "#9E2C00"), "#FF4500"),
}
CARD_H = 108  # вместе с полем вокруг карточки
EDGE = 5


class PassCard(QAbstractButton):
    def __init__(self, name, parent=None):
        super().__init__(parent)
        self.name, self.icon = name, renderer(name)
        self.logged, self.flood, self.hover = False, 0.0, 0.0
        self.spot = QPointF(.5, .5)
        self.anims = {}
        self.setText(name)
        self.setFixedHeight(CARD_H)
        self.setMinimumWidth(262)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setMouseTracking(True)
        self.describe()

    def describe(self):
        state = "вход выполнен" if self.logged else "войти"
        self.setAccessibleName(f"{self.name}, {state}")
        self.setAccessibleDescription("; ".join(PERKS[self.name]))

    def move_to(self, key, goal, ms, curve=QEasingCurve.OutCubic):
        halt(self.anims.get(key))

        def step(value):
            setattr(self, key, value)
            self.update()

        self.anims[key] = animate(self, float(getattr(self, key)), float(goal), ms, step, curve)

    def set_logged(self, logged):
        changed = logged != self.logged
        self.logged = logged
        self.describe()
        if changed and self.isVisible():
            self.move_to("flood", logged, 820, QEasingCurve.InOutCubic)
        else:
            halt(self.anims.get("flood"))
            self.flood = float(logged)
            self.update()

    def enterEvent(self, _):
        self.move_to("hover", 1, 240)

    def leaveEvent(self, _):
        self.move_to("hover", 0, 320)

    def mouseMoveEvent(self, event):
        self.spot = QPointF(event.position().x() / max(1, self.width()),
                            event.position().y() / max(1, self.height()))
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing
                         | QPainter.SmoothPixmapTransform)
        card = QRectF(self.rect()).adjusted(EDGE, EDGE, -EDGE, -EDGE)
        if self.hover > .001:  # карточка наклоняется за курсором
            tilt = QTransform()
            tilt.translate(card.center().x(), card.center().y())
            tilt.rotate((.5 - self.spot.y()) * 7 * self.hover, Qt.XAxis)
            tilt.rotate((self.spot.x() - .5) * 5 * self.hover, Qt.YAxis)
            tilt.translate(-card.center().x(), -card.center().y())
            p.setTransform(tilt)
        colors, glow = BRANDS[self.name]
        tight = card.width() < 316  # в узком окне значок меньше, а кружок со стрелкой убран
        side = 36 if tight else 44
        mark = QRectF(card.x() + (9 if tight else 14), card.center().y() - side / 2, side, side)
        shape = QPainterPath()
        shape.addRoundedRect(card, 26, 26)

        if self.flood > .01:  # свечение вокруг
            halo = QColor(glow)
            p.setPen(Qt.NoPen)
            for step in (4, 3, 2, 1):
                halo.setAlphaF(.07 * self.flood)
                p.setBrush(halo)
                p.drawRoundedRect(card.adjusted(-step, -step + 2, step, step + 1),
                                  26 + step, 26 + step)
        p.fillPath(shape, QColor(T["card"]))
        p.save()
        p.setClipPath(shape, Qt.IntersectClip)
        haze = QRadialGradient(mark.center(), 62)
        tone = QColor(glow)
        tone.setAlphaF(.30 + .14 * self.hover)
        haze.setColorAt(0, tone)
        tone.setAlphaF(0)
        haze.setColorAt(1, tone)
        p.fillRect(card, haze)
        if self.flood > .001:  # цвет площадки разливается от значка
            paint = QLinearGradient(card.topLeft(), card.bottomRight())
            for i, color in enumerate(colors):
                paint.setColorAt(i / (len(colors) - 1), QColor(color))
            radius = 24 + (card.width() + 20) * self.flood
            p.setPen(Qt.NoPen)
            p.setBrush(paint)
            p.setOpacity(min(1.0, self.flood * 3))
            p.drawEllipse(mark.center(), radius, radius)
            p.setOpacity(1)
        if self.hover > .001:  # блик под курсором
            shine = QRadialGradient(QPointF(card.x() + card.width() * self.spot.x(),
                                            card.y() + card.height() * self.spot.y()), 130)
            light = QColor(255, 255, 255, int(34 * self.hover))
            shine.setColorAt(0, light)
            light.setAlpha(0)
            shine.setColorAt(1, light)
            p.fillRect(card, shine)
        p.restore()

        edge = QColor(T["fg"] if self.hasFocus() else T["line"])
        if not self.hasFocus():
            edge.setAlphaF(edge.alphaF() * (1 - self.flood))
        p.setPen(QPen(edge, 1.5))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(card.adjusted(.75, .75, -.75, -.75), 25.5, 25.5)

        draw_mark(p, mark, self.name, self.icon)
        # текст светлеет, когда заливка до него дошла
        over = max(0.0, min(1.0, (self.flood - .1) * 2.2))
        ink = self.mix(QColor(T["fg"]), QColor("#FFFFFF"), over)
        soft = self.mix(QColor(T["mu"]), QColor(255, 255, 255, 222), over)
        x = mark.right() + (9 if tight else 13)
        wide = card.right() - (6 if tight else 50) - x
        top = card.center().y() - 36
        p.setPen(ink)
        p.setFont(font(15))
        p.drawText(QRectF(x, top, wide, 20), Qt.AlignLeft | Qt.AlignVCenter, self.name)
        small = font(11, False)
        small.setWeight(small.Weight.DemiBold)
        p.setFont(small)
        for i, perk in enumerate(PERKS[self.name]):
            y = top + 24 + i * 16
            p.setPen(Qt.NoPen)
            p.setBrush(self.mix(QColor(glow), QColor("#FFFFFF"), over))
            p.drawEllipse(QPointF(x + 2.5, y + 8), 2.2, 2.2)
            p.setPen(soft)
            text = p.fontMetrics().elidedText(perk, Qt.ElideRight, int(wide - 11))
            p.drawText(QRectF(x + 11, y, wide - 11, 16), Qt.AlignLeft | Qt.AlignVCenter, text)

        if tight:
            return
        knob = QRectF(card.right() - 46, card.center().y() - 17, 34, 34)
        grow = 1 + .09 * self.hover
        knob = QRectF(knob.center().x() - 17 * grow, knob.center().y() - 17 * grow,
                      34 * grow, 34 * grow)
        idle = self.mix(QColor(T["soft"]), QColor(T["fg"]), self.hover)
        p.setPen(Qt.NoPen)
        p.setBrush(self.mix(idle, QColor("#FFFFFF"), over))
        p.drawEllipse(knob)
        sign = self.mix(self.mix(QColor(T["fg"]), QColor(T["bg"]), self.hover),
                        QColor("#17120F"), over)
        p.setPen(QPen(sign, 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        c = knob.center()
        if self.logged and self.hover < .5:  # галочка, под курсором снова стрелка
            p.drawPolyline([c + QPointF(-6, .5), c + QPointF(-1.5, 5), c + QPointF(6.5, -4)])
        else:
            p.drawLine(c + QPointF(-6, 0), c + QPointF(6, 0))
            p.drawPolyline([c + QPointF(1, -5), c + QPointF(6, 0), c + QPointF(1, 5)])

    @staticmethod
    def mix(a, b, t):
        return QColor.fromRgbF(*(x + (y - x) * t for x, y in zip(a.getRgbF(), b.getRgbF())))


class PassGrid(QWidget):
    def __init__(self, sites, open_site, parent=None):
        super().__init__(parent)
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(0)
        self.items = {}
        for i, (name, url, _, _) in enumerate(sites):
            card = PassCard(name, self)
            card.clicked.connect(lambda _=False, url=url: open_site(url))
            grid.addWidget(card, i // 2, i % 2)
            self.items[name] = card
        for column in (0, 1):
            grid.setColumnStretch(column, 1)
        self.setFixedHeight(CARD_H * ((len(sites) + 1) // 2))

    def set_logged(self, names):
        for name, card in self.items.items():
            card.set_logged(name in names)


class WhyButton(QAbstractButton):
    """Пилюля «Зачем вход и безопасно ли» рядом с заголовком."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setText("Зачем вход и безопасно ли")
        self.setAccessibleName(self.text())
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover)
        self.setFixedSize(self.fontMetrics().horizontalAdvance(self.text()) + 90, 38)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        hot = self.underMouse() or self.hasFocus()
        pill = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(QPen(QColor(T["ac"]), 1.5))
        p.setBrush(QColor(T["ac" if hot else "card"]))
        p.drawRoundedRect(pill, pill.height() / 2, pill.height() / 2)
        dot = QRectF(8, 7, 24, 24)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["on" if hot else "ac"]))
        p.drawEllipse(dot)
        p.setPen(QColor(T["ac" if hot else "on"]))
        p.setFont(font(14))
        p.drawText(dot, Qt.AlignCenter, "?")
        p.setPen(QColor(T["on" if hot else "fg"]))
        p.setFont(font(13))
        p.drawText(pill.adjusted(40, 0, -10, 0), Qt.AlignVCenter | Qt.AlignLeft, self.text())


class LoginHead(QWidget):
    why = Signal(QPointF)  # откуда расти окошку, в координатах окна

    def __init__(self, parent=None):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(EDGE, 0, 52, 0)  # справа крестик настроек
        row.setSpacing(18)
        row.addWidget(label("Вход", "huge"))
        self.button = WhyButton()
        self.button.clicked.connect(lambda: self.why.emit(QPointF(
            self.button.mapTo(self.window(), self.button.rect().center()))))
        row.addWidget(self.button, 0, Qt.AlignVCenter)
        row.addStretch()


class LoginFoot(QWidget):
    def __init__(self, logout, parent=None):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, EDGE, 0)
        row.setSpacing(12)
        row.addStretch()
        self.state = label("", "muted")
        row.addWidget(self.state)
        self.leave = button("Выйти везде", "soft", logout)
        row.addWidget(self.leave)

    def set_logged(self, names, total):
        self.state.setText(f"Вход выполнен: {len(names)} из {total}" if names
                           else "Нажми на площадку, чтобы войти")
        self.state.setToolTip(", ".join(names))
        self.leave.setEnabled(bool(names))
        self.leave.setToolTip("Удалить все сохранённые входы" if names
                              else "Ты пока нигде не вошёл")


ANSWERS = [
    ("1", "Зачем вообще входить?",
     "Кое-что площадки показывают только своим: личные плейлисты YouTube, истории, закрытые "
     "аккаунты, на которые ты подписан, ролики 18+. Для обычных открытых ссылок вход не нужен."),
    ("2", "Логин и пароль мы не сохраняем",
     "Ты вводишь их на настоящей странице площадки, во встроенном окне. LOVI их не читает "
     "и никуда не отправляет."),
    ("3", "Что остаётся на компьютере",
     "Cookie, «электронный пропуск» в твой аккаунт. Лежит файлом только у тебя: никому его "
     "не передавай. Кнопка «Выйти везде» удаляет всё."),
    ("!", "Не входи с основного аккаунта",
     "Площадки не любят, когда файлы качают программой. Они могут попросить подтверждение, "
     "временно ограничить или заблокировать аккаунт навсегда, вместе с перепиской и подписками. "
     "С YouTube под угрозой весь аккаунт Google, включая почту. Заведи запасной."),
    ("✓", "Плейлист можно скачать и без входа",
     "Поставь ему на YouTube доступ «По ссылке» и вставь ссылку в LOVI."),
]


class About(QWidget):
    """Окошко «Про вход, честно» поверх настроек."""

    def __init__(self, parent):
        super().__init__(parent)
        self.progress, self.shown = 0.0, False
        self.anim = None
        self.source = QPointF()
        self.setFocusPolicy(Qt.StrongFocus)
        self.ok = button("Понятно", "acc", self.dismiss)
        self.ok.setParent(self)
        self.ok.setFixedHeight(44)
        self.ok.setStyleSheet("border-radius: 22px;")
        self.hide()

    def open(self, source):
        self.source, self.shown = source, True
        self.setGeometry(self.parentWidget().rect())
        self.show()
        self.raise_()
        self.run(1.0, 460, QEasingCurve.OutCubic)

    def dismiss(self):
        if not self.shown:
            return
        self.shown = False
        self.ok.hide()
        self.run(0.0, 240, QEasingCurve.InCubic, self.hide)

    def run(self, goal, ms, curve, done=None):
        halt(self.anim)

        def step(value):
            self.progress = value
            if value >= .999 and self.shown:
                self.ok.show()
                self.setFocus()  # Enter и Esc закрывают, рамка на кнопке не нужна
            self.update()

        self.ok.hide()
        self.anim = animate(self, self.progress, goal, ms, step, curve, done)

    def plan(self):
        """Карточка и строки в ней: высота считается по перенесённому тексту."""
        wide = min(660, self.width() - 40)
        inner = wide - 44
        body = font(13, False)
        rows = []
        metrics = QFontMetrics(body)
        for mark, title, text in ANSWERS:
            high = metrics.boundingRect(0, 0, int(inner - 76), 400, Qt.TextWordWrap, text).height()
            rows.append((mark, title, text, high + 36))
        used = sum(r[3] for r in rows)
        spare = self.height() - 24 - used - 62 - 66
        gap = max(2.0, min(10.0, spare / (len(rows) - 1)))
        total = used + gap * (len(rows) - 1) + 62 + 66
        card = QRectF((self.width() - wide) / 2, (self.height() - total) / 2, wide, total)
        spots, y = [], card.y() + 62
        for row in rows:
            spots.append((QRectF(card.x() + 22, y, inner, row[3]), row))
            y += row[3] + gap
        return card, spots

    def resizeEvent(self, _):
        card, _ = self.plan()
        self.ok.setGeometry(round(card.x() + 22), round(card.bottom() - 56),
                            round(card.width() - 44), 44)

    def showEvent(self, _):
        self.resizeEvent(None)

    def keyPressEvent(self, event):  # клавиши не уходят в настройки под окошком
        if event.key() in (Qt.Key_Escape, Qt.Key_Return, Qt.Key_Enter):
            self.dismiss()

    def mousePressEvent(self, event):
        if not self.plan()[0].contains(event.position()):
            self.dismiss()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        t = max(0.0, min(1.0, self.progress))
        p.fillPath(window_shape(self.rect()), QColor(0, 0, 0, int(165 * t)))
        card, spots = self.plan()
        k = .25 + .75 * t  # вырастает из кнопки
        center = self.source + (card.center() - self.source) * t
        p.setOpacity(min(1.0, t * 1.6))
        p.translate(center)
        p.scale(k, k)
        p.translate(-card.center())
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(card, 32, 32)
        p.setPen(QColor(T["fg"]))
        p.setFont(display(24))
        p.drawText(card.adjusted(26, 16, -20, 0), Qt.AlignLeft | Qt.AlignTop, "Про вход, честно")
        for i, (rect, (mark, title, text, _)) in enumerate(spots):
            part = max(0.0, min(1.0, t * 2 - .5 - i * .1))
            p.save()
            p.setOpacity(p.opacity() * part)
            p.translate(0, 14 * (1 - part))
            p.setBrush(QColor(T["bg"]))
            p.setPen(QPen(QColor(T["ac"]), 1.5) if mark == "!" else Qt.NoPen)
            p.drawRoundedRect(rect, 20, 20)
            dot = QRectF(rect.x() + 14, rect.center().y() - 16, 32, 32)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]))
            p.drawEllipse(dot)
            p.setPen(QColor(T["on"]))
            p.setFont(font(15))
            p.drawText(dot, Qt.AlignCenter, mark)
            p.setPen(QColor(T["fg"]))
            p.setFont(font(14))
            p.drawText(QRectF(rect.x() + 60, rect.y() + 8, rect.width() - 72, 20),
                       Qt.AlignLeft | Qt.AlignVCenter, title)
            p.setPen(QColor(T["mu"]))
            p.setFont(font(13, False))
            p.drawText(QRectF(rect.x() + 60, rect.y() + 28, rect.width() - 76, rect.height() - 28),
                       Qt.TextWordWrap, text)
            p.restore()
