"""Основа «больших» инструментов: живут внутри главного окна, без нижней капсулы,
с кнопкой «Разделы» в шапке и крупными кнопками."""
from PySide6.QtCore import QPoint, QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QPainterPath, QPen
from PySide6.QtWidgets import QFileDialog, QMenu, QWidget, QWidgetAction

from . import toolbox
from .island import KEYS
from .parts import font
from .rail import NoNav
from .toolparts import DropZone, paint_field, draw_name, painter
from .typeface import DISPLAY
from .widgets import T, button, raised, round_menu

TOP, SIDE, HEAD, EDGE = toolbox.TOP, 22, 58, 18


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


class FullPage(toolbox.Page):
    full = True
    want = (1040, 720)     # до такого размера окно подрастает при открытии
    least = (880, 640)     # меньше нельзя, пока инструмент открыт
    masks = "Все файлы (*)"
    many = False           # берёт ли несколько файлов сразу

    def __init__(self, box):
        super().__init__(box)
        self.zone.hide()
        self.go_btn.hide()
        self.dest.hide()
        self.another.hide()
        self.nav_btn = NoNav(self)
        self.nav_btn.hide()
        self.actions = []  # кнопки в шапке справа, левее «Разделов»
        self.setStyleSheet(sheet())

    def action_button(self, text, slot, kind="soft"):
        item = button(text, kind, slot)
        item.setParent(self)
        self.actions.append(item)
        return item

    def heading_text(self):
        return self.title

    def body(self):
        """Всё место под шапкой."""
        top = TOP + HEAD
        return self.rect().adjusted(SIDE, top, -SIDE, -EDGE)

    def browse(self):
        start = self.box.host.settings.get("folder", "")
        if self.many:
            paths, _ = QFileDialog.getOpenFileNames(self.window(), self.empty, start, self.masks)
        else:
            path, _ = QFileDialog.getOpenFileName(self.window(), self.empty, start, self.masks)
            paths = [path] if path else []
        if paths:
            self.box.take(paths)

    def refresh(self):
        self.arrange()
        self.update()

    def arrange(self):
        if not self.back_btn.isHidden():
            self.back_btn.setGeometry()
        x = self.width() - SIDE
        # бывшая «Разделы» (NoNav) скрыта, но остаётся точкой у правого края: от неё страницы
        # отсчитывают свои кнопки. Без этого она стоит в x=0, и кнопки уезжают за левый край
        self.nav_btn.setGeometry(x, TOP + 4, 0, 44)
        for item in [self.nav_btn, *reversed(self.actions)]:
            if item.isHidden():
                continue
            item.adjustSize()
            x -= item.width()
            item.setGeometry(x, TOP + 4, item.width(), 44)
            x -= 8
        self.head_edge = x
        self.layout_page(self.body())

    def layout_page(self, area):
        pass

    def resizeEvent(self, _):
        self.arrange()
        self.consent.setGeometry(self.rect())

    def retheme(self):
        self.setStyleSheet(sheet())
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(QColor(T["fg"]))
        left = SIDE + (0 if self.back_btn.isHidden() else 50)
        wide = max(60, getattr(self, "head_edge", self.width()) - left)
        named = draw_name(p, QRectF(left, TOP + 4, wide, 26), self.heading_text(), 19)
        if self.key == "llm":  # фирменная точка после «AI», без анимации
            metrics = p.fontMetrics()
            base = TOP + 17 + (metrics.ascent() - metrics.descent()) / 2
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]))
            p.drawEllipse(QRectF(left + named + 3, base - 5, 5, 5))
        wide = max(60, getattr(self, "head_edge", self.width()) - left)
        text(p, QRectF(left, TOP + 30, wide, 18), self.status(), 12, T["mu"], 500,
             align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)


class Invite(DropZone):
    """То же поле «Брось сюда», которое умеет показать ход работы."""

    def __init__(self, parent, title, note, clicked, glyph="bars"):
        super().__init__("", title, parent)
        self.note, self.glyph = note, glyph
        self.share, self.step, self.problem = None, "", ""
        self.clicked.connect(lambda _=False: self.share is None and clicked())

    def busy(self, share, step=""):
        self.share, self.step = share, step
        self.setCursor(Qt.ArrowCursor if share is not None else Qt.PointingHandCursor)
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        w, middle = self.width(), self.height() / 2
        busy = self.share is not None
        paint_field(p, self, self.glyph, self.title if not busy else self.step or "Работаю",
                    "или нажми, чтобы выбрать" if not busy else f"{self.share * 100:.0f}%",
                    "" if busy else self.note, 1.0 if busy else self.heat, self.march)
        if busy:
            bar = QRectF(w / 2 - 190, middle + 78, 380, 8)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            p.drawRoundedRect(bar, 4, 4)
            bar.setWidth(max(8.0, 380 * self.share))
            p.setBrush(QColor(T["ac"]))
            p.drawRoundedRect(bar, 4, 4)
        text(p, QRectF(20, middle + 96, w - 40, 22), self.problem, 12, T["bad"], 700)