"""Основа «больших» инструментов: живут внутри главного окна, без нижней капсулы,
с кнопкой «Разделы» в шапке и крупными кнопками."""
from PySide6.QtCore import QPoint, QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QPainterPath, QPen
from PySide6.QtWidgets import QMenu, QWidget, QWidgetAction

from .parts import font
from .toolparts import painter
from .typeface import DISPLAY
from .widgets import T, raised, round_menu

TOP, SIDE, HEAD, EDGE = 52, 22, 58, 18      # TOP — тот же, что в toolbox


def sheet():
    """Крупные кнопки: не ниже 44 пикселей."""
    return (
        "QPushButton#soft, QPushButton#chip, QPushButton#chipon, QPushButton#go, "
        "QPushButton#gook { min-height: 44px; max-height: 44px; border-radius: 22px; "
        "padding: 0 17px; font-size: 13px; font-weight: 700; }"
        "QPushButton#chip, QPushButton#chipon { border-radius: 14px; }"
        f"QPushButton#chip {{ background: {T['soft']}; border: 1px solid {T['soft']}; "
        f"color: {T['mu']}; }}"
        f"QPushButton#chip:hover {{ color: {T['fg']}; border: 1px solid {T['line']}; }}"
        f"QPushButton#chipon {{ background: {raised().name()}; color: {T['fg']}; "
        f"border: 1px solid {T['mu']}; }}"
        f"QPushButton#round {{ min-width: 44px; max-width: 44px; min-height: 44px; "
        "max-height: 44px; border-radius: 22px; font-size: 18px; }"
        f"QPushButton:disabled {{ color: {T['mu']}; }}")


def menu(parent, entries):
    """Выпадающий список в стиле программы: [(подпись, действие)]."""
    box = round_menu(QMenu(parent))  # без квадратной системной тени
    box.setStyleSheet(
        f"QMenu {{ background: {T['card']}; border: 1px solid {T['line']}; border-radius: 16px; "
        "padding: 6px; }"
        f"QMenu::item {{ color: {T['fg']}; padding: 11px 22px; border-radius: 11px; "
        "font-size: 13px; font-weight: 700; }"
        f"QMenu::item:selected {{ background: {T['soft']}; }}")
    signed = any(len(entry) > 2 for entry in entries)
    for entry in entries:
        slot = entry[1]
        if signed:
            action = Signed(box, entry[0], entry[2] if len(entry) > 2 else None)
            box.addAction(action)
        else:
            action = box.addAction(entry[0])
        action.triggered.connect(lambda _=False, slot=slot: slot())
    return box


class Signed(QWidgetAction):
    """Строка меню со значком слева. sign — рисунок (p, QRectF, цвет) или короткая надпись."""

    def __init__(self, box, title, sign):
        super().__init__(box)
        self.setText(title)
        self.setDefaultWidget(SignRow(box, self, title, sign))


class SignRow(QWidget):
    def __init__(self, box, action, title, sign):
        super().__init__()
        self.box, self.action, self.title, self.sign = box, action, title, sign
        self.side = 84 if isinstance(sign, str) else 46
        self.setFixedHeight(40)
        self.setMinimumWidth(int(QFontMetricsF(face(13, 700)).horizontalAdvance(title)) + self.side + 26)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(title)
        box.hovered.connect(lambda _: self.update())

    def enterEvent(self, _):
        self.box.setActiveAction(self.action)
        self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            top = self.box
            top.close()
            self.action.trigger()

    def paintEvent(self, _):
        p = painter(self)
        if self.box.activeAction() is self.action:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            p.drawRoundedRect(QRectF(self.rect()), 11, 11)
        if isinstance(self.sign, str):
            text(p, QRectF(16, 0, self.side - 16, self.height()), self.sign, 13, T["ac"], 700, align=Qt.AlignLeft | Qt.AlignVCenter)
        elif self.sign:
            self.sign(p, QRectF(14, (self.height() - 20) / 2, 20, 20), T["mu"])
        text(p, QRectF(self.side, 0, self.width() - self.side, self.height()), self.title, 13, None, 700,
             align=Qt.AlignLeft | Qt.AlignVCenter)


def drop_menu(anchor, entries):
    box = menu(anchor.window(), entries)
    size = box.sizeHint()
    at = anchor.mapToGlobal(QPoint(anchor.width() - size.width(), anchor.height() + 6))
    screen = anchor.screen().availableGeometry()
    if at.y() + size.height() > screen.bottom():
        at.setY(anchor.mapToGlobal(QPoint(0, 0)).y() - size.height() - 6)
    box.popup(at)
    return box


def card(p, box, radius=20, fill=None, edge=None):
    p.setPen(QPen(QColor(edge or T["line"]), 1))
    p.setBrush(QColor(fill or T["card"]))
    p.drawRoundedRect(QRectF(box).adjusted(.5, .5, -.5, -.5), radius, radius)


def face(size, weight=600, display=False):
    item = font(size)
    item.setWeight(item.Weight(weight))
    if display:
        item.setFamilies([DISPLAY])
    return item


def text(p, box, value, size=12, color=None, weight=600, display=False, align=Qt.AlignCenter,
         elide=False):
    p.setFont(face(size, weight, display))
    p.setPen(QColor(color or T["fg"]))
    if elide:
        value = p.fontMetrics().elidedText(value, Qt.ElideRight, int(box.width()))
    p.drawText(QRectF(box), align, value)


def rounded(box, radius):
    path = QPainterPath()
    path.addRoundedRect(QRectF(box), radius, radius)
    return path


def __getattr__(name):
    """FullPage и Invite стоят на toolbox, а он тянет за собой все инструменты. Берём их, только когда
    спросили: доку, виджетам и персонажу без LOVI нужны лишь кисти отсюда, и памяти уходит вдвое меньше."""
    if name in ("FullPage", "Invite"):
        from . import fullpage
        return getattr(fullpage, name)
    raise AttributeError(name)
