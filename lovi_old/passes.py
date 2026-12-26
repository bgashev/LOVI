"""Страница «Вход»: «Созвездие» площадок и окошко «Про вход, честно»."""
import math

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFontMetrics, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QGridLayout, QHBoxLayout, QWidget

from .parts import font
from .sites import draw_mark, renderer
from .smart import halt
from .trayicon import svg_path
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
# фирменный цвет кольца вокруг значка
RINGS = {"YouTube": "#FF2020", "Instagram": "#D6249F", "TikTok": "#25B8C4", "VK": "#0077FF",
         "X": "#8A8A90", "Facebook": "#0866FF", "Pinterest": "#E60023", "Reddit": "#FF4500"}
TILE_H = 160  # вместе с полем вокруг плитки
EDGE = 5
MARK, RING = 56, 70
MORE = "Подробнее"


class PassCard(QAbstractButton):
    """Плитка «Созвездия»: пунктир, пока не вошёл, после входа замыкается фирменное кольцо."""

    def __init__(self, name, parent=None):
        super().__init__(parent)
        self.name, self.icon = name, renderer(name)
        self.logged, self.flood, self.hover = False, 0.0, 0.0
        self.open, self.detail = False, 0.0  # раскрыто ли описание
        self.anims, self.faces = {}, None
        self.setText(name)
        self.setFixedHeight(TILE_H)
        self.setMinimumWidth(120)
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

    def more_rect(self):
        wide = QFontMetrics(font(11)).horizontalAdvance(MORE) + 24
        return QRectF((self.width() - wide) / 2, self.height() - EDGE - 35, wide, 24)

    def reveal(self, on):
        if on != self.open:
            self.open = on
            self.move_to("detail", on, 460 if on else 300, QEasingCurve.InOutCubic)

    def enterEvent(self, _):
        self.move_to("hover", 1, 240)

    def leaveEvent(self, _):
        self.move_to("hover", 0, 320)
        self.reveal(False)

    def mouseMoveEvent(self, event):
        if self.more_rect().contains(event.position()):
            self.reveal(True)
        super().mouseMoveEvent(event)

    def hitButton(self, pos):  # «Подробнее» не запускает вход
        if self.more_rect().contains(QPointF(pos)):
            return False
        return super().hitButton(pos)

    def mousePressEvent(self, event):
        if not self.hitButton(event.position().toPoint()):
            self.reveal(True)  # для сенсорных экранов, где наведения нет
        super().mousePressEvent(event)

    def focusInEvent(self, event):
        super().focusInEvent(event)
        if event.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason):
            self.reveal(True)

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.reveal(False)

    def paint_detail(self, p, card):
        """Описание разливается кругом из кнопки и накрывает плитку."""
        if self.detail <= .001:
            return
        shape = QPainterPath()
        shape.addRoundedRect(card, 28, 28)
        start = self.more_rect().center()
        wave = QPainterPath()
        radius = 12 + math.hypot(card.width(), card.height()) * self.detail
        wave.addEllipse(start, radius, radius)
        p.save()
        p.setClipPath(shape.intersected(wave))
        brand = QColor(RINGS[self.name])
        p.fillPath(shape, self.mix(QColor(T["card"]), brand, .09))
        p.setPen(QPen(brand, 1.5))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(card.adjusted(.75, .75, -.75, -.75), 27.25, 27.25)
        small = font(11, False)
        small.setWeight(small.Weight.DemiBold)
        p.setFont(small)
        flags = Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap
        wide = int(card.width() - 16)
        metrics = QFontMetrics(small)
        heights = [metrics.boundingRect(0, 0, wide, 200, flags, t).height()
                   for t in PERKS[self.name]]
        y = card.center().y() - (sum(heights) + 24) / 2
        p.setOpacity(max(0.0, min(1.0, (self.detail - .35) / .65)))
        for i, (text, high) in enumerate(zip(PERKS[self.name], heights)):
            if i:  # точка-разделитель в цвете площадки
                p.setPen(Qt.NoPen)
                p.setBrush(brand)
                p.drawEllipse(QPointF(card.center().x(), y + 6), 2.2, 2.2)
                y += 12
            p.setPen(QColor(T["fg"]))
            p.drawText(QRectF(card.x() + 8, y, wide, high + 2), flags, text)
            y += high
        p.restore()

    def pictures(self):
        """Значок в цвете и серый, под плотность экрана."""
        ratio = self.devicePixelRatioF()
        if not self.faces or self.faces[0] != ratio:
            side = round(MARK * 1.2 * ratio)
            color = QImage(side, side, QImage.Format_ARGB32_Premultiplied)
            color.fill(Qt.transparent)
            p = QPainter(color)
            p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
            draw_mark(p, QRectF(1, 1, side - 2, side - 2), self.name, self.icon)
            p.end()
            gray = color.convertToFormat(QImage.Format_Grayscale8).convertToFormat(
                QImage.Format_ARGB32_Premultiplied)
            p = QPainter(gray)
            p.setCompositionMode(QPainter.CompositionMode_DestinationIn)
            p.drawImage(0, 0, color)
            p.end()
            self.faces = (ratio, color, gray)
        return self.faces[1:]

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing
                         | QPainter.SmoothPixmapTransform)
        card = QRectF(self.rect()).adjusted(EDGE, EDGE, -EDGE, -EDGE)
        p.setPen(QPen(QColor(T["fg"]), 1.5) if self.hasFocus() else Qt.NoPen)
        p.setBrush(self.mix(QColor(T["card"]), QColor(T["soft"]), self.hover))
        p.drawRoundedRect(card, 28, 28)

        center = QPointF(card.center().x(), card.top() + 47)
        lit = max(0.0, min(1.0, self.flood))
        ring = QRectF(center.x() - RING / 2, center.y() - RING / 2, RING, RING)
        p.setBrush(Qt.NoBrush)
        if lit < .999:
            dash = QPen(QColor(T["line"]), 2, Qt.CustomDashLine, Qt.RoundCap)
            dash.setDashPattern([2.5, 3.5])
            p.setPen(dash)
            p.drawEllipse(ring)
        if lit > .001:  # кольцо замыкается по часовой стрелке
            p.setPen(QPen(QColor(RINGS[self.name]), 2.4, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(ring, 90 * 16, -round(360 * 16 * lit))
        side = MARK * (1 + .07 * self.hover)
        spot = QRectF(center.x() - side / 2, center.y() - side / 2, side, side)
        color, gray = self.pictures()
        shown = max(lit, self.hover)
        if shown < .999:
            p.setOpacity(.4 * (1 - shown))
            p.drawImage(spot, gray)
        if shown > .001:
            p.setOpacity(shown)
            p.drawImage(spot, color)
        p.setOpacity(1)

        p.setPen(QColor(T["fg"]))
        p.setFont(font(14))
        p.drawText(QRectF(card.x(), card.top() + 87, card.width(), 20), Qt.AlignCenter,
                   self.name)
        more = self.more_rect()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card" if self.hover > .5 else "soft"]))
        p.drawRoundedRect(more, 12, 12)
        p.setPen(QColor(T["mu"]))
        p.setFont(font(11))
        p.drawText(more, Qt.AlignCenter, MORE)

        pop = 1 + .16 * math.sin(math.pi * lit)  # знак подпрыгивает в момент входа
        knob = QPointF(card.right() - 20, card.top() + 20)
        p.setPen(Qt.NoPen)
        p.setBrush(self.mix(QColor(T["soft" if self.hover < .5 else "card"]),
                            QColor(T["ok"]), lit))
        p.drawEllipse(knob, 11 * pop, 11 * pop)
        p.setPen(QPen(self.mix(QColor(T["fg"]), QColor("#FFFFFF"), lit), 2, Qt.SolidLine,
                      Qt.RoundCap, Qt.RoundJoin))
        if lit > .5:
            p.drawPolyline([knob + QPointF(-4.5, .3), knob + QPointF(-1.2, 3.6),
                            knob + QPointF(4.8, -3)])
        else:
            p.drawLine(knob + QPointF(-4, 0), knob + QPointF(4, 0))
            p.drawLine(knob + QPointF(0, -4), knob + QPointF(0, 4))
        self.paint_detail(p, card)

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
            grid.addWidget(card, i // 4, i % 4)
            self.items[name] = card
        for at in range(4):
            grid.setColumnStretch(at, 1)
        self.setFixedHeight(TILE_H * ((len(sites) + 3) // 4))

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


# «Бенто»: первым идёт предупреждение во всю ширину, дальше четыре плитки
ANSWERS = [
    ("warn", "Не входи с основного аккаунта",
     "Площадки не любят, когда файлы качают программой. Они могут попросить подтверждение, "
     "временно ограничить или заблокировать аккаунт навсегда, вместе с перепиской и подписками. "
     "С YouTube под угрозой весь аккаунт Google, включая почту. Заведи запасной."),
    ("key", "Зачем вообще входить?",
     "Только для закрытого: личные плейлисты, истории, 18+. Обычные открытые ссылки качаются "
     "без входа."),
    ("shield", "Логин и пароль не сохраняем",
     "Вводишь их на настоящей странице площадки. LOVI их не читает и никуда не отправляет."),
    ("screen", "Что остаётся на компьютере",
     "Файл cookie, твой пропуск в аккаунт. Никому не передавай. «Выйти везде» удаляет всё."),
    ("list", "Плейлист можно и без входа",
     "Открой ему на YouTube доступ «По ссылке» и вставь ссылку в LOVI."),
]
# значки в сетке 24×24
ICONS = {
    "warn": "M12 4L21.5 20H2.5ZM12 10V14.5M12 17.4V17.5",
    "key": "M10 15C7.8 15.6 5 13.6 5 10.5C5 7.5 7.5 5 10.5 5C13.5 5 16 7.5 16 10.5"
           "C16 13.6 13 15.6 10 15ZM8 14L3 19V21H7V18H10V15M12.5 8.5V8.6",
    "shield": "M12 3L20 6V11C20 16 16.5 19.5 12 21C7.5 19.5 4 16 4 11V6ZM8.5 12L11 14.5L15.5 9.5",
    "screen": "M4 6C4 4.5 5 4 6 4H18C19 4 20 4.5 20 6V14C20 15 19 16 18 16H6C5 16 4 15 4 14Z"
              "M9 20H15M12 16V20",
    "list": "M4 6H20M4 12H13M4 18H11M15 16L17.5 18.5L21.5 13.5",
}


class About(QWidget):
    """Окошко «Про вход, честно» поверх настроек."""

    def __init__(self, parent):
        super().__init__(parent)
        self.progress, self.shown = 0.0, False
        self.anim = None
        self.source = QPointF()
        self.lift, self.lifts, self.hovered = [0.0] * len(ANSWERS), {}, -1
        self.setMouseTracking(True)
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
        """Карточка и плитки в ней: верхняя по высоте текста, остальные делят остаток."""
        wide = min(660, self.width() - 40)
        inner = wide - 44
        metrics = QFontMetrics(font(13, False))
        top = metrics.boundingRect(0, 0, int(inner - 108), 400, Qt.TextWordWrap,
                                   ANSWERS[0][2]).height() + 58
        total = min(540, self.height() - 24)
        row = (total - 62 - top - 20 - 70) / 2
        card = QRectF((self.width() - wide) / 2, (self.height() - total) / 2, wide, total)
        x, y = card.x() + 22, card.y() + 62
        spots = [(QRectF(x, y, inner, top), ANSWERS[0])]
        half = (inner - 10) / 2
        for i, answer in enumerate(ANSWERS[1:]):
            spots.append((QRectF(x + (i % 2) * (half + 10), y + top + 10 + (i // 2) * (row + 10),
                                 half, row), answer))
        return card, spots

    def hover(self, index):
        if index == self.hovered:
            return
        for i, goal in ((self.hovered, 0.0), (index, 1.0)):
            if i > 0:  # приподнимаются только маленькие плитки
                halt(self.lifts.get(i))

                def step(value, i=i):
                    self.lift[i] = value
                    self.update()

                self.lifts[i] = animate(self, self.lift[i], goal, 280, step, QEasingCurve.OutBack)
        self.hovered = index

    def mouseMoveEvent(self, event):
        spots = self.plan()[1]
        self.hover(next((i for i, (rect, _) in enumerate(spots)
                         if rect.contains(event.position())), -1))

    def leaveEvent(self, _):
        self.hover(-1)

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
        for i, (rect, (icon, title, text)) in enumerate(spots):
            part = max(0.0, min(1.0, t * 2 - .5 - i * .1))
            warn = icon == "warn"
            p.save()
            p.setOpacity(p.opacity() * part)
            p.translate(0, 14 * (1 - part) - 3 * self.lift[i])
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac" if warn else "bg"]))
            p.drawRoundedRect(rect, 24, 24)
            ink = QColor(T["on" if warn else "fg"])
            side = 48 if warn else 26
            p.save()
            if warn:
                p.translate(rect.x() + 20, rect.center().y() - side / 2)
            else:
                p.translate(rect.x() + 18, rect.y() + 14)
            p.scale(side / 24, side / 24)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(ink if warn else QColor(T["ac"]), 1.8 if warn else 2, Qt.SolidLine,
                          Qt.RoundCap, Qt.RoundJoin))
            p.drawPath(svg_path(ICONS[icon]))
            p.restore()
            if warn:
                area = rect.adjusted(88, 14, -20, -10)
                y = area.y()
            else:  # заголовки в ряду стоят на одной линии
                area = rect.adjusted(18, 0, -16, 0)
                y = rect.y() + 48
            p.setPen(ink)
            p.setFont(font(15 if warn else 14))
            p.drawText(QRectF(area.x(), y, area.width(), 20), Qt.AlignLeft | Qt.AlignVCenter, title)
            p.setPen(ink if warn else QColor(T["mu"]))
            p.setFont(font(13, False))
            p.drawText(QRectF(area.x(), y + 24, area.width(), rect.bottom() - y - 24),
                       Qt.TextWordWrap, text)
            p.restore()
