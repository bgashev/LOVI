"""Основа «больших» инструментов: живут внутри главного окна, без нижней капсулы,
с кнопкой «Разделы» в шапке и крупными кнопками."""
from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QFileDialog, QMenu, QWidget

from . import toolbox
from .island import KEYS
from .parts import font
from .toolparts import heading, painter
from .typeface import DISPLAY
from .widgets import T, button, raised, round_menu

TOP, SIDE, HEAD, EDGE = toolbox.TOP, 22, 58, 18
SECTIONS = (("loader", "Загрузчик"), ("convert", "Конвертер"), ("compress", "Компрессор"),
            ("tools", "Все инструменты"))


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
    for text, slot in entries:
        box.addAction(text).triggered.connect(lambda _=False, slot=slot: slot())
    return box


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
        self.back_btn.setFixedSize(44, 44)
        self.nav_btn = button("Разделы", "soft", self.sections)
        self.nav_btn.setParent(self)
        self.nav_icon()
        self.actions = []  # кнопки в шапке справа, левее «Разделов»
        self.setStyleSheet(sheet())

    def nav_icon(self):
        """Значок «Разделов» в цвет темы."""
        mark = QPixmap(36, 36)
        mark.fill(Qt.transparent)
        p = painter(mark)
        p.setPen(QPen(QColor(T["fg"]), 3.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        for x, y in ((4, 4), (21, 4), (4, 21)):  # три плитки и плюс: «Разделы»
            p.drawRoundedRect(QRectF(x, y, 11, 11), 3, 3)
        for a, b in (((21, 26.5), (32, 26.5)), ((26.5, 21), (26.5, 32))):
            p.drawLine(QPointF(*a), QPointF(*b))
        p.end()
        self.nav_btn.setIcon(QIcon(mark))
        self.nav_btn.setIconSize(QSize(18, 18))

    def sections(self):
        def go(key):
            if key in KEYS:
                self.box.host.open_target(key)
            else:
                self.box.home()

        drop_menu(self.nav_btn, [(name, lambda key=key: go(key)) for key, name in SECTIONS])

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
        self.back_btn.setGeometry(SIDE, TOP + 4, 44, 44)
        x = self.width() - SIDE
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
        self.nav_icon()
        self.setStyleSheet(sheet())
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        p.setFont(heading(19))
        p.setPen(QColor(T["fg"]))
        left = SIDE + 58
        wide = max(60, getattr(self, "head_edge", self.width()) - left)
        p.drawText(QRectF(left, TOP + 4, wide, 26), Qt.AlignLeft | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(self.heading_text(), Qt.ElideRight, int(wide)))
        if self.key == "llm":  # фирменная точка после «AI», без анимации
            metrics = p.fontMetrics()
            base = TOP + 17 + (metrics.ascent() - metrics.descent()) / 2
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]))
            p.drawEllipse(QRectF(left + metrics.horizontalAdvance(self.heading_text()) + 3,
                                 base - 5, 5, 5))
        wide = max(60, getattr(self, "head_edge", self.width()) - left)
        text(p, QRectF(left, TOP + 30, wide, 18), self.status(), 12, T["mu"], 500,
             align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)


class Invite(QWidget):
    """Пустое состояние большого инструмента: приглашение принести файл и ход работы."""

    def __init__(self, parent, title, line, note, clicked):
        super().__init__(parent)
        self.title, self.line, self.note = title, line, note
        self.share, self.step, self.problem = None, "", ""
        self.clicked = clicked
        self.over = False
        self.setCursor(Qt.PointingHandCursor)

    def busy(self, share, step=""):
        self.share, self.step = share, step
        self.setCursor(Qt.ArrowCursor if share is not None else Qt.PointingHandCursor)
        self.update()

    def enterEvent(self, _):
        self.over = True
        self.update()

    def leaveEvent(self, _):
        self.over = False
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.share is None:
            self.clicked()

    def paintEvent(self, _):
        p = painter(self)
        w, h = self.width(), self.height()
        box = QRectF(1, 1, w - 2, h - 2)
        p.setBrush(QColor(T["card"]))
        p.setPen(QPen(QColor(T["ac"] if self.over or self.share is not None else T["line"]), 2,
                      Qt.DashLine))
        p.drawRoundedRect(box, 28, 28)
        mid = h / 2
        text(p, QRectF(20, mid - 92, w - 40, 40), self.title, 25, None, 900, True)
        text(p, QRectF(20, mid - 38, w - 40, 22), self.line, 15, None, 700)
        text(p, QRectF(20, mid - 12, w - 40, 20), self.note, 12, T["mu"], 500)
        if self.share is not None:
            bar = QRectF(w / 2 - 190, mid + 40, 380, 8)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            p.drawRoundedRect(bar, 4, 4)
            bar.setWidth(max(8.0, 380 * self.share))
            p.setBrush(QColor(T["ac"]))
            p.drawRoundedRect(bar, 4, 4)
            text(p, QRectF(20, mid + 60, w - 40, 22), f"{self.step} · {self.share * 100:.0f}%", 13,
                 None, 800)
        else:
            pill = QRectF(w / 2 - 96, mid + 30, 192, 48)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]))
            p.drawRoundedRect(pill, 24, 24)
            text(p, pill, "Выбрать файл", 14, T["on"], 800)
        text(p, QRectF(20, mid + 96, w - 40, 22), self.problem, 12, T["bad"], 700)
