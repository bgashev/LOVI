"""Полоска площадок «Капли»: выбранная капля растягивается в пилюлю с названием."""
from PySide6.QtCore import QByteArray, QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QLinearGradient, QPainter, QPainterPath,
                           QPen)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QAbstractButton, QGridLayout, QHBoxLayout, QWidget

from .logos import LOGOS
from .widgets import T

PILL, MARK, HEIGHT = 46, 36, 56


def face(pixels):
    font = QFont()
    font.setFamilies(["Segoe UI Variable Display", "Segoe UI"])
    font.setPixelSize(pixels)
    font.setWeight(QFont.ExtraBold)
    return font


def renderer(name):
    """Значок площадки нужного цвета: белый, а у вырезанных знаков цвет самой площадки."""
    if name not in LOGOS:
        return None
    color, cut, _, _, data = LOGOS[name]
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
           f'<path fill="{color if cut else "#FFFFFF"}" d="{data}"/></svg>')
    return QSvgRenderer(QByteArray(svg.encode()))


def draw_mark(p, rect, name, icon):
    """Круглый знак площадки в прямоугольнике rect."""
    color, cut, scale, under = LOGOS[name][:4] if icon else ("#6B6F76", False, 0, 0)
    circle = QPainterPath()
    circle.addEllipse(rect)
    if color is None:  # Instagram
        fill = QLinearGradient(rect.bottomLeft(), rect.topRight())
        for stop, tone in ((0, "#FFB02E"), (.3, "#F7403A"), (.6, "#D6249F"), (1, "#5B4BD5")):
            fill.setColorAt(stop, QColor(tone))
    else:
        fill = QColor(color)
    p.save()
    p.setClipPath(circle, Qt.IntersectClip)
    p.fillPath(circle, fill)
    if icon:
        if cut:  # белое, которое видно в прорезях знака
            radius = rect.width() / 2 * under
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#FFFFFF"))
            p.drawEllipse(rect.center(), radius, radius)
        side = rect.width() * scale
        icon.render(p, QRectF(rect.center().x() - side / 2, rect.center().y() - side / 2,
                              side, side))
    else:
        p.setPen(QColor("#FFFFFF"))
        p.setFont(face(14))
        p.drawText(rect, Qt.AlignCenter, name[:2])
    p.restore()
    p.setPen(QPen(QColor(255, 255, 255, 48), 1.5))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(rect.adjusted(.75, .75, -.75, -.75))


class SiteDrop(QAbstractButton):
    def __init__(self, name, parent):
        super().__init__(parent)
        self.name = name
        self.icon = renderer(name)
        self.on, self.logged = False, False
        self.spread, self.lift = 0.0, 0.0
        self.anims = {}
        self.extra = QFontMetricsF(face(14)).horizontalAdvance(name) + 21
        self.setText(name)
        self.setToolTip(name)
        self.setAccessibleName(name)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)  # иначе первая капля сама получает рамку
        self.setFixedSize(PILL + 6, HEIGHT)

    def move_to(self, key, target, duration, curve):
        old = self.anims.get(key)
        if old:
            old.stop()
        anim = self.anims[key] = QVariantAnimation(self)
        anim.setStartValue(float(getattr(self, key)))
        anim.setEndValue(float(target))
        anim.setDuration(duration)
        anim.setEasingCurve(curve)
        anim.valueChanged.connect(lambda value: self.step(key, value))
        anim.start()

    def step(self, key, value):
        setattr(self, key, value)
        if key == "spread":
            self.setFixedWidth(round(PILL + 6 + self.extra * max(0.0, value)))
        self.update()

    def select(self, on):
        if on == self.on:
            return
        self.on = on
        curve = QEasingCurve(QEasingCurve.OutBack)
        curve.setOvershoot(.9)
        self.move_to("spread", 1 if on else 0, 460, curve)

    def set_logged(self, logged):
        self.logged = logged
        self.setAccessibleName(f"{self.name}, вход выполнен" if logged else self.name)
        self.setToolTip(self.accessibleName())
        self.update()

    def enterEvent(self, _):
        self.move_to("lift", 1, 220, QEasingCurve.OutCubic)

    def leaveEvent(self, _):
        self.move_to("lift", 0, 220, QEasingCurve.OutCubic)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pill = QRectF(3, 6 - 3 * self.lift, self.width() - 6, PILL)
        mix = max(0.0, min(1.0, self.spread))
        card, ink = QColor(T["card"]), QColor(T["fg"])
        back = QColor.fromRgbF(*(a + (b - a) * mix for a, b in
                                 zip(card.getRgbF()[:3], ink.getRgbF()[:3])))
        p.setPen(Qt.NoPen)
        p.setBrush(back)
        p.drawRoundedRect(pill, PILL / 2, PILL / 2)
        if self.hasFocus() or mix > .01:
            ring = QColor(T["fg" if self.hasFocus() else "ac"])
            ring.setAlphaF(1.0 if self.hasFocus() else mix)
            p.setPen(QPen(ring, 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(pill.adjusted(-2, -2, 2, 2), PILL / 2 + 2, PILL / 2 + 2)

        mark = QRectF(pill.x() + 5, pill.y() + 5, MARK, MARK)
        draw_mark(p, mark, self.name, self.icon)

        if mix > .01:
            p.save()
            p.setClipRect(pill.adjusted(0, 0, -8, 0))
            p.setOpacity(mix)
            p.setPen(QColor(T["bg"]))
            p.setFont(face(14))
            p.drawText(QRectF(mark.right() + 9, pill.y(), self.extra, PILL),
                       Qt.AlignVCenter | Qt.AlignLeft, self.name)
            p.restore()

        if self.logged:
            spot = QPointF(pill.right() - 6, pill.bottom() - 6)
            p.setPen(QPen(QColor(T["bg"]), 2.5))
            p.setBrush(QColor(T["ok"]))
            p.drawEllipse(spot, 8.5, 8.5)
            p.setPen(QPen(QColor("#FFFFFF"), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPolyline([spot + QPointF(-3.5, .2), spot + QPointF(-1, 2.7),
                            spot + QPointF(3.6, -2.4)])


class SiteBar(QWidget):
    def __init__(self, sites, go, parent=None):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(2)
        self.sites = sites
        self.items = {}
        for name, url, _, _ in sites:
            item = SiteDrop(name, self)
            item.clicked.connect(lambda _=False, name=name, url=url: (self.select(name), go(url)))
            row.addWidget(item)
            self.items[name] = item
        row.addStretch()

    def select(self, name):
        for key, item in self.items.items():
            item.select(key == name)

    def follow(self, host):
        """Подсветка идёт за адресом; на чужих страницах (вход через Google) не меняется."""
        for name, _, domains, _ in self.sites:
            if any(host == d or host.endswith("." + d) for d in domains):
                self.select(name)
                return

    def set_logged(self, names):
        for name, item in self.items.items():
            item.set_logged(name in names)


class SiteTile(QAbstractButton):
    """Крупная кнопка площадки в настройках."""
    WIDTH, HEIGHT = 124, 128

    def __init__(self, name, parent):
        super().__init__(parent)
        self.name, self.icon = name, renderer(name)
        self.logged, self.lift, self.anim = False, 0.0, None
        self.setText(name)
        self.setFixedSize(self.WIDTH, self.HEIGHT)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.set_logged(False)

    def set_logged(self, logged):
        self.logged = logged
        self.setAccessibleName(f"{self.name}, вход выполнен" if logged else f"Войти в {self.name}")
        self.setToolTip(self.accessibleName())
        self.update()

    def raise_to(self, target):
        if self.anim:
            self.anim.stop()
        self.anim = QVariantAnimation(self)
        self.anim.setStartValue(float(self.lift))
        self.anim.setEndValue(float(target))
        self.anim.setDuration(280)
        self.anim.setEasingCurve(QEasingCurve.OutBack)
        self.anim.valueChanged.connect(self.step)
        self.anim.start()

    def step(self, value):
        self.lift = value
        self.update()

    def enterEvent(self, _):
        self.raise_to(1)

    def leaveEvent(self, _):
        self.raise_to(0)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        card = QRectF(2, 6 - 4 * self.lift, self.width() - 4, self.height() - 8)
        edge = "fg" if self.hasFocus() else "ok" if self.logged else "ac" if self.lift > .5 else "line"
        p.setPen(QPen(QColor(T[edge]), 1.5))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(card, 26, 26)
        size = 54 + 5 * self.lift
        mark = QRectF(card.center().x() - size / 2, card.y() + 42 - size / 2, size, size)
        draw_mark(p, mark, self.name, self.icon)
        p.setPen(QColor(T["fg"]))
        p.setFont(face(14))
        p.drawText(QRectF(card.x(), card.y() + 74, card.width(), 20), Qt.AlignCenter, self.name)
        p.setPen(QColor(T["ok" if self.logged else "mu"]))
        p.setFont(face(11))
        p.drawText(QRectF(card.x(), card.y() + 94, card.width(), 16), Qt.AlignCenter,
                   "✓ в аккаунте" if self.logged else "войти")


class SiteGrid(QWidget):
    def __init__(self, sites, open_site, columns=4, parent=None):
        super().__init__(parent)
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(8)
        self.items = {}
        for i, (name, url, _, _) in enumerate(sites):
            tile = SiteTile(name, self)
            tile.clicked.connect(lambda _=False, url=url: open_site(url))
            grid.addWidget(tile, i // columns, i % columns)
            self.items[name] = tile

    def set_logged(self, names):
        for name, tile in self.items.items():
            tile.set_logged(name in names)
