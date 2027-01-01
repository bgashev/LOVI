"""Кнопки «Записи экрана»: плитки, строки с переключателем и сегменты, со своими значками."""
import math
from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QAbstractButton

from ..parts import font
from ..toolparts import painter
from ..widgets import T


def icon(p, name, c, colour, size=22.0):
    """Значок в квадрате 24×24 с центром c."""
    p.save()
    p.translate(c.x() - size / 2, c.y() - size / 2)
    p.scale(size / 24, size / 24)
    p.setPen(QPen(QColor(colour), 1.7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    path = QPainterPath()
    line = lambda *pts: (path.moveTo(*pts[0]), [path.lineTo(*q) for q in pts[1:]])  # noqa: E731
    box = path.addRoundedRect
    if name == "screen":
        box(2.5, 4, 19, 13, 2.5, 2.5)
        line((8.5, 20.5), (15.5, 20.5))
        line((12, 17), (12, 20.5))
    elif name == "window":
        box(3, 4.5, 18, 15, 3, 3)
        line((3, 9), (21, 9))
        line((6, 6.8), (6.1, 6.8))
        line((8.8, 6.8), (8.9, 6.8))
    elif name == "area":
        for x, y, dx, dy in ((3, 3, 1, 1), (21, 3, -1, 1), (3, 21, 1, -1), (21, 21, -1, -1)):
            line((x, y + 5 * dy), (x, y), (x + 5 * dx, y))
        line((12, 9), (12, 15))
        line((9, 12), (15, 12))
    elif name == "speaker":
        line((4, 9), (7.5, 9), (12.5, 5), (12.5, 19), (7.5, 15), (4, 15), (4, 9))
        path.arcMoveTo(QRectF(9, 7.5, 9, 9), 55)
        path.arcTo(QRectF(9, 7.5, 9, 9), 55, -110)
        path.arcMoveTo(QRectF(8, 4, 14, 16), 55)
        path.arcTo(QRectF(8, 4, 14, 16), 55, -110)
    elif name == "mic":
        box(9, 3, 6, 11, 3, 3)
        path.moveTo(5.5, 11)
        path.cubicTo(5.5, 19.5, 18.5, 19.5, 18.5, 11)
        line((12, 17.5), (12, 21))
        line((8.5, 21), (15.5, 21))
    elif name == "cursor":
        line((6, 3.5), (18.5, 12.5), (12.5, 13.5), (15.5, 19.5), (12.8, 20.8), (10, 14.8), (6, 19), (6, 3.5))
    elif name == "hide":
        path.moveTo(3, 12)
        path.cubicTo(7, 5, 17, 5, 21, 12)
        path.cubicTo(17, 19, 7, 19, 3, 12)
        path.addEllipse(QPointF(12, 12), 2.8, 2.8)
        line((4.5, 20), (19.5, 4))
    elif name == "trim":
        path.addEllipse(QPointF(6, 7), 2.8, 2.8)
        path.addEllipse(QPointF(6, 17), 2.8, 2.8)
        line((8.3, 8.5), (20, 17))
        line((8.3, 15.5), (20, 7))
    elif name == "play":
        line((8, 5), (19, 12), (8, 19), (8, 5))
    elif name == "folder":
        line((3, 18.5), (3, 6), (9, 6), (11, 8.5), (21, 8.5), (21, 18.5), (3, 18.5))
    elif name == "minus":
        line((6, 12), (18, 12))
    elif name == "plus":
        line((6, 12), (18, 12))
        line((12, 6), (12, 18))
    elif name == "fit":
        for x, y, dx, dy in ((4, 4, 1, 1), (20, 4, -1, 1), (4, 20, 1, -1), (20, 20, -1, -1)):
            line((x, y + 5 * dy), (x, y), (x + 5 * dx, y))
    elif name == "photo":
        box(3, 4.5, 18, 15, 3, 3)
        path.addEllipse(QPointF(8.5, 9.5), 1.7, 1.7)
        line((4, 18), (10, 12.5), (13.5, 15.5), (16.5, 13), (21, 17))
    elif name == "bolt":
        line((13, 2.5), (5, 13.5), (11, 13.5), (10, 21.5), (19, 10), (12.5, 10), (13, 2.5))
    elif name == "brush":
        line((20.5, 3.5), (11, 13))
        path.moveTo(9.5, 14.5)
        path.cubicTo(5, 13.5, 6, 19, 3, 20.5)
        path.cubicTo(8, 22, 13, 20, 12, 16)
        path.lineTo(9.5, 14.5)
    elif name == "skin":                                # капля
        path.moveTo(12, 3)
        path.cubicTo(8.5, 8, 5.5, 11, 5.5, 14.5)
        path.cubicTo(5.5, 23, 18.5, 23, 18.5, 14.5)
        path.cubicTo(18.5, 11, 15.5, 8, 12, 3)
    elif name == "backdrop":                            # человек в рамке
        box(3, 3.5, 18, 17, 4, 4)
        path.addEllipse(QPointF(12, 10), 3, 3)
        path.moveTo(6.5, 20)
        path.cubicTo(7, 13.5, 17, 13.5, 17.5, 20)
    elif name == "palette":
        for x, y in ((12, 8.5), (8.5, 14.5), (15.5, 14.5)):
            path.addEllipse(QPointF(x, y), 5, 5)
    elif name == "follow":                              # уголки и голова
        for x, y, dx, dy in ((3, 3, 1, 1), (21, 3, -1, 1), (3, 21, 1, -1), (21, 21, -1, -1)):
            line((x, y + 4.5 * dy), (x, y), (x + 4.5 * dx, y))
        path.addEllipse(QPointF(12, 10), 3, 3)
        path.moveTo(7.5, 18)
        path.cubicTo(8, 13.5, 16, 13.5, 16.5, 18)
    elif name == "mask":
        path.moveTo(3, 8)
        path.cubicTo(9, 5.5, 15, 5.5, 21, 8)
        path.cubicTo(22, 16, 16, 18.5, 12, 14.5)
        path.cubicTo(8, 18.5, 2, 16, 3, 8)
        line((7, 11), (9.5, 11))
        line((14.5, 11), (17, 11))
    elif name == "eye":
        path.moveTo(3, 12)
        path.cubicTo(7, 5, 17, 5, 21, 12)
        path.cubicTo(17, 19, 7, 19, 3, 12)
        path.addEllipse(QPointF(12, 12), 2.8, 2.8)
    elif name == "spark":
        for cx, cy, r in ((10, 13, 7.5), (18, 6, 3.5)):
            path.moveTo(cx, cy - r)
            for dx, dy in ((r, 0), (0, r), (-r, 0), (0, -r)):
                path.quadTo(cx, cy, cx + dx, cy + dy)
    elif name == "probe":
        path.addEllipse(QPointF(10.5, 10.5), 6.5, 6.5)
        line((15.5, 15.5), (20.5, 20.5))
    elif name == "half":
        path.addEllipse(QPointF(12, 12), 8.5, 8.5)
        for x in (12, 14.5, 17):
            line((x, 4.5 + (x - 12) * .5), (x, 19.5 - (x - 12) * .5))
    elif name == "box":
        line((3.5, 7.5), (12, 3), (20.5, 7.5), (20.5, 16.5), (12, 21), (3.5, 16.5), (3.5, 7.5), (12, 12), (20.5, 7.5))
        line((12, 12), (12, 21))
        line((7.8, 5.2), (16.3, 9.8))
    elif name == "file":
        line((6, 3), (14, 3), (19, 8), (19, 21), (6, 21), (6, 3))
        line((14, 3), (14, 8), (19, 8))
    elif name == "trash":
        line((4, 7), (20, 7))
        line((9, 7), (9, 4), (15, 4), (15, 7))
        line((6, 7), (7, 20), (17, 20), (18, 7))
    elif name == "refresh":
        path.arcMoveTo(QRectF(4.5, 4.5, 15, 15), 40)
        path.arcTo(QRectF(4.5, 4.5, 15, 15), 40, 285)
        line((18.5, 3.5), (18, 7.8), (13.8, 7.3))
    elif name == "disk":
        box(3, 13, 18, 7, 2.5, 2.5)
        line((3.5, 14), (6.5, 4.5), (17.5, 4.5), (20.5, 14))
        line((7, 16.5), (7.1, 16.5))
    elif name == "up":
        line((12, 19), (12, 5))
        line((6, 11), (12, 5), (18, 11))
    elif name == "arrow_down":
        line((12, 5), (12, 19))
        line((6, 13), (12, 19), (18, 13))
    elif name == "check":
        line((5, 12.5), (10, 17.5), (19, 7))
    elif name == "pause":
        line((9, 6), (9, 18))
        line((15, 6), (15, 18))
    elif name == "order":
        for y in (6, 12, 18):
            line((10, y), (20, y))
        line((4, 5), (6, 4), (6, 9))
        line((4, 15), (7, 15), (4, 20), (7, 20))
    elif name == "down":
        line((7, 10), (12, 15), (17, 10))
    elif name in ("sun", "light"):
        path.addEllipse(QPointF(12, 12), 4.2, 4.2)
        for n in range(8):
            a = n * math.pi / 4
            line((12 + 7.4 * math.cos(a), 12 + 7.4 * math.sin(a)), (12 + 9.6 * math.cos(a), 12 + 9.6 * math.sin(a)))
    elif name in ("same", "system"):                    # наполовину светлый, наполовину тёмный круг
        path.addEllipse(QPointF(12, 12), 8.6, 8.6)
        line((12, 3.4), (12, 20.6))
        for y, x in ((8.2, 19.7), (12, 20.6), (15.8, 19.7)):
            line((12, y), (x, y))
    elif name in ("moon", "dark"):
        path.moveTo(20, 14.2)
        path.cubicTo(14, 16.6, 7.4, 10.6, 9.8, 4)
        path.cubicTo(1.6, 6.6, 2, 18.6, 10.6, 20.4)
        path.cubicTo(14.8, 21.2, 18.4, 18.4, 20, 14.2)
    elif name == "timer":
        path.addEllipse(QPointF(12, 13), 8, 8)
        line((12, 13), (12, 9))
        line((9, 2.5), (15, 2.5))
    elif name == "fps":
        box(3, 5, 18, 14, 3, 3)
        line((8, 5), (8, 19))
        line((16, 5), (16, 19))
    elif name == "magnet":
        for inset in (0.0, 4.0):
            path.moveTo(6 + inset, 4)
            path.lineTo(6 + inset, 12)
            path.cubicTo(6 + inset, 20 - inset * 1.3, 18 - inset, 20 - inset * 1.3, 18 - inset, 12)
            path.lineTo(18 - inset, 4)
        for a, b in ((6, 10), (14, 18)):
            line((a, 4), (b, 4))
            line((a, 8), (b, 8))
    elif name == "gauge":
        path.moveTo(4, 17)
        path.arcTo(QRectF(4, 9, 16, 16), 180, -180)
        line((12, 17), (16, 12))
    elif name == "close":
        line((7, 7), (17, 17))
        line((17, 7), (7, 17))
    elif name == "pencil":
        line((4, 20), (4.8, 15.8), (16, 4.6), (19.4, 8), (8.2, 19.2), (4, 20))
        line((13.8, 6.8), (17.2, 10.2))
    elif name == "newfolder":
        line((3, 7), (3, 18), (21, 18), (21, 8.5), (11.5, 8.5), (9.5, 5.5), (3, 5.5), (3, 7))
        line((12, 11), (12, 16))
        line((9.5, 13.5), (14.5, 13.5))
    elif name == "shield":
        line((12, 3), (19.5, 6), (19.5, 12), (12, 21), (4.5, 12), (4.5, 6), (12, 3))
        line((8.7, 11.8), (11, 14.2), (15.4, 9.4))
    elif name == "search":
        path.addEllipse(QPointF(11, 11), 6.5, 6.5)
        line((15.8, 15.8), (20, 20))
    elif name == "right":
        line((9.5, 6), (15.5, 12), (9.5, 18))
    elif name == "left":
        line((14.5, 6), (8.5, 12), (14.5, 18))
    elif name == "gear":
        path.addEllipse(QPointF(12, 12), 3.2, 3.2)
        for a, b in (((12, 2.5), (12, 5.5)), ((12, 18.5), (12, 21.5)), ((2.5, 12), (5.5, 12)),
                     ((18.5, 12), (21.5, 12)), ((5.3, 5.3), (7.4, 7.4)), ((16.6, 16.6), (18.7, 18.7)),
                     ((18.7, 5.3), (16.6, 7.4)), ((7.4, 16.6), (5.3, 18.7))):
            line(a, b)
    elif name == "help":
        path.addEllipse(QPointF(12, 12), 9, 9)
        path.moveTo(9.3, 9.3)
        path.cubicTo(9.5, 5.8, 15.2, 6.1, 14.7, 9.8)
        path.cubicTo(14.4, 11.6, 12, 11.7, 12, 14)
        line((12, 17), (12.05, 17.05))
    elif name == "mirror":
        line((12, 3), (12, 21))
        line((8.5, 7), (3.5, 17), (8.5, 17), (8.5, 7))
        line((15.5, 7), (20.5, 17), (15.5, 17), (15.5, 7))
    elif name == "turn":
        box(4, 11, 11, 9, 2.5, 2.5)
        path.moveTo(9, 4.5)
        path.cubicTo(15, 3, 19.5, 7, 19.5, 12.5)
        line((17, 10.5), (19.5, 13), (22, 10.5))
    elif name == "grid":
        box(3, 3, 18, 18, 3, 3)
        for v in (9, 15):
            line((v, 3), (v, 21))
            line((3, v), (21, v))
    elif name == "frame":
        box(7, 2.5, 10, 19, 2.5, 2.5)
        line((11, 18.5), (13, 18.5))
    p.drawPath(path)
    p.restore()


def pixmap_icon(name, colour, size=18):
    """Значок как QIcon — для списков и таблиц."""
    image = QPixmap(size * 2, size * 2)
    image.fill(Qt.transparent)
    image.setDevicePixelRatio(2)
    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing)
    icon(p, name, QPointF(size / 2, size / 2), colour, size)
    p.end()
    return QIcon(image)


class Tile(QAbstractButton):
    """look: tile — значок над подписью; row — значок, подпись и переключатель;
    seg — сегмент; slide — сегмент под общим ползунком; pick — выбор из списка; act — значок и подпись в ряд."""

    def __init__(self, look, name="", slot=None, mark=""):
        super().__init__()
        self.look, self.mark, self.on, self.share = look, mark, False, 0.0
        self.setText(name)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover)
        self.move_to = QVariantAnimation(self)
        self.move_to.setDuration(240)
        self.move_to.setEasingCurve(QEasingCurve.OutCubic)
        self.move_to.valueChanged.connect(self.step)
        if slot:
            self.clicked.connect(lambda _=False: slot())

    def step(self, value):
        self.share = value
        self.update()

    def set_on(self, on):
        if on == self.on:
            return
        self.on = on
        self.move_to.stop()
        if not self.isVisible():
            self.share = float(on)
            return self.update()
        self.move_to.setStartValue(float(self.share))
        self.move_to.setEndValue(1.0 if on else 0.0)
        self.move_to.start()

    def paintEvent(self, _):
        p = painter(self)
        p.setOpacity(1.0 if self.isEnabled() else .45)
        box = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        over = self.underMouse() and self.isEnabled()
        look, share = self.look, self.share
        radius = 18 if look in ("tile", "row") else box.height() / 2
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"] if over else T["bg"]))
        if look == "round":
            p.setPen(QPen(QColor(T["line"]), 1))
            p.setBrush(QColor(T["soft"] if over else T["card"]))
            p.drawRoundedRect(box, radius, radius)
            return icon(p, self.mark, box.center(), T["fg"], 19)
        if look == "slide":     # фон и ползунок рисует дорожка
            ink = QColor(T["mu"])
            to = QColor(T["bg"])
            ink = QColor(*(round(a + (b - a) * share) for a, b in
                           zip((ink.red(), ink.green(), ink.blue()),
                               (to.red(), to.green(), to.blue()))))
            if over and not self.on:
                ink = QColor(T["fg"])
            p.setPen(ink)
            p.setFont(font(11))
            return p.drawText(box, Qt.AlignCenter, self.text())
        if look != "seg":
            p.drawRoundedRect(box, radius, radius)
        if look in ("tile", "seg") and share > 0:
            fill = QColor(T["fg"])
            fill.setAlphaF(share)
            p.setBrush(fill)
            p.drawRoundedRect(box, radius, radius)
        ink = QColor(T["bg"] if look in ("tile", "seg") and self.on else T["fg"])
        words = self.fontMetrics()
        p.setFont(font(11))
        words = p.fontMetrics()
        if look == "tile":
            icon(p, self.mark, QPointF(box.center().x(), box.top() + box.height() * .38), ink, 24)
            p.setPen(ink)
            p.drawText(box.adjusted(2, box.height() * .6, -2, -4), Qt.AlignCenter, self.text())
        elif look == "seg":
            p.setPen(ink if self.on else QColor(T["mu"]))
            p.drawText(box, Qt.AlignCenter, self.text())
        elif look == "row":
            spot = QPointF(box.left() + 24, box.center().y())
            p.setPen(Qt.NoPen)
            if share > 0:
                halo = QColor(T["ac"])
                halo.setAlphaF(.16 * share)
                p.setBrush(halo)
                p.drawEllipse(spot, 16, 16)
            icon(p, self.mark, spot, T["ac"] if self.on else T["mu"], 19)
            p.setPen(QColor(T["fg"]))
            room = box.width() - 48 - (52 if look == "row" else 8)
            p.drawText(QRectF(box.left() + 48, box.top(), room, box.height()), Qt.AlignVCenter,
                       words.elidedText(self.text(), Qt.ElideRight, round(room)))
            pill = QRectF(box.right() - 44, box.center().y() - 10, 34, 20)
            off, on = QColor(T["line"]), QColor(T["ac"])
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(*(round(a + (b - a) * share)
                                for a, b in zip(off.getRgb()[:3], on.getRgb()[:3]))))
            p.drawRoundedRect(pill, 10, 10)
            p.setBrush(QColor("#FFFFFF"))
            p.drawEllipse(QPointF(pill.left() + 10 + 14 * share, pill.center().y()), 7, 7)
        elif look == "pick":
            room = round(box.width() - 40)
            p.setPen(QColor(T["fg"]))
            if self.text():
                p.drawText(box.adjusted(16, 0, -30, 0), Qt.AlignVCenter,
                           words.elidedText(self.text(), Qt.ElideRight, room - 6))
            icon(p, "down", QPointF(box.right() - 18 if self.text() else box.center().x(),
                                    box.center().y()), T["mu"], 18)
        else:  # act
            name = words.elidedText(self.text(), Qt.ElideRight, round(box.width() - 40))
            wide = words.horizontalAdvance(name)
            left = box.center().x() - (wide + 24) / 2
            icon(p, self.mark, QPointF(left + 8, box.center().y()), T["fg"], 17)
            p.setPen(QColor(T["fg"]))
            p.drawText(QRectF(left + 24, box.top(), wide + 4, box.height()), Qt.AlignVCenter, name)
        if self.hasFocus():
            p.setPen(QPen(QColor(T["ac"]), 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(box.adjusted(1, 1, -1, -1), radius, radius)


class StartButton(QAbstractButton):
    """Большая красная кнопка: кружок записи с кольцом, при записи — квадрат «стоп»."""

    def __init__(self, slot):
        super().__init__()
        self.mode = "idle"
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover)
        self.clicked.connect(lambda _=False: slot())

    def paintEvent(self, _):
        p = painter(self)
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac2"] if self.underMouse() else T["ac"]))
        if not self.isEnabled():
            p.setOpacity(.55)
        p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        p.setFont(font(14))
        wide = p.fontMetrics().horizontalAdvance(self.text())
        left = box.center().x() - (wide + 36) / 2
        c = QPointF(left + 11, box.center().y())
        p.setBrush(QColor("#FFFFFF"))
        if self.mode == "rec":
            p.drawRoundedRect(QRectF(c.x() - 7, c.y() - 7, 14, 14), 3, 3)
        else:
            p.drawEllipse(c, 6, 6)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(255, 255, 255, 150), 1.6))
            p.drawEllipse(c, 11, 11)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(QRectF(left + 36, box.top(), wide + 6, box.height()), Qt.AlignVCenter,
                   self.text())
