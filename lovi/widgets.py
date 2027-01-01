"""Рисованные элементы «Капли»: темы, капля, переключатель, тост, шторка."""
import math
import sys
import tempfile
import time
from pathlib import Path

from PySide6.QtCore import (QEasingCurve, QPoint, QPointF, QRectF, Qt, QTimer,
                            QVariantAnimation, Signal)
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QWidget

from .typeface import DISPLAY, LOGO, TEXT

THEMES = {
    "light": dict(bg="#F5F1EA", fg="#1D1B18", mu="#77716A", card="#FFFDF9", soft="#E9E4DB",
                  line="#E2DCD2", ac="#FF5C39", ac2="#FF7A5C", on="#FFFFFF", ok="#2F9E6E",
                  bad="#C93A1B"),
    "dark": dict(bg="#161412", fg="#F4F0E9", mu="#9B9388", card="#221F1C", soft="#322E29",
                 line="#34302B", ac="#FF6B4A", ac2="#FF8468", on="#1C0E0A", ok="#43BC88",
                 bad="#FF8A70"),
}
T = dict(THEMES["light"])


MAC = sys.platform == "darwin"
# свой шрифт (lovi/fonts), системные идут следом за значками, которых в нём нет
FAMILIES = [TEXT, *([".AppleSystemUIFont", "Helvetica Neue"] if MAC else
                    ["Segoe UI Variable Display", "Segoe UI"])]
CSS_FAMILIES = ", ".join(f"'{name}'" for name in FAMILIES)


WINDOW = {"radius": 24}


def is_full(window):
    """Окно занимает весь экран. Состоянию окна верим не до конца: безрамочное окно, которое развернула
    сама Windows, иногда о себе этого не знает, поэтому смотрим и на размер."""
    if window is None:
        return False
    if window.isMaximized() or window.isFullScreen():
        return True
    screen = window.screen()
    return bool(screen) and window.geometry().contains(screen.availableGeometry().adjusted(2, 2, -2, -2))


def corner(widget):
    """Радиус углов окна, в котором стоит widget: во весь экран углы прямые."""
    return 0 if is_full(widget.window()) else 24


def window_shape(rect, radius=None) -> QPainterPath:
    """Скруглённый контур окна (у развёрнутого углы прямые)."""
    path = QPainterPath()
    radius = WINDOW["radius"] if radius is None else radius
    path.addRoundedRect(QRectF(rect), radius, radius)
    return path


def round_menu(menu):
    """Скруглённые углы всплывающего меню: окно без системной рамки и тени, фон прозрачный.
    Сам контур рисует стиль QMenu."""
    menu.setWindowFlags(menu.windowFlags() | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
    menu.setAttribute(Qt.WA_TranslucentBackground)
    return menu


def tick() -> str:
    """Белая галочка для флажков: рисуется один раз в служебную папку."""
    path = Path(tempfile.gettempdir()) / "lovi-tick.svg"
    if not path.exists():
        try:
            path.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16">'
                            '<path d="M4 8.5l2.700 2.700L12 5.500" fill="none" stroke="#fff" '
                            'stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>',
                            encoding="utf-8")
        except OSError:
            return ""
    return path.as_posix()


def style() -> str:
    return f"""
* {{ font-family: {CSS_FAMILIES}; color: {T['fg']}; font-size: 14px; }}
QDialog {{ background: {T['bg']}; }}
QMessageBox QLabel, QInputDialog QLabel {{ color: {T['fg']}; }}
QMessageBox QPushButton, QInputDialog QPushButton {{ background: {T['soft']}; color: {T['fg']}; border: none; border-radius: 15px; min-width: 76px; min-height: 30px; padding: 0 12px; }}
QMessageBox QPushButton:default, QInputDialog QPushButton:default {{ background: {T['ac']}; color: {T['on']}; }}
QInputDialog QLineEdit, QInputDialog QSpinBox, QInputDialog QPlainTextEdit {{ background: {T['card']}; color: {T['fg']}; border: 1px solid {T['line']}; border-radius: 12px; padding: 7px 10px; min-width: 300px; }}
QInputDialog QLineEdit:focus, QInputDialog QPlainTextEdit:focus {{ border: 1px solid {T['ac']}; }}
QToolTip {{ background: {T['bg']}; color: {T['bg']}; border: none; padding: 0; opacity: 0; }}
QLabel {{ background: transparent; }}
QLabel#title {{ font-family: '{DISPLAY}'; font-size: 22px; font-weight: 800; }}
QLabel#logo {{ font-family: '{LOGO}'; font-size: 13px; font-weight: 900; letter-spacing: 4px; }}
QLabel#poster {{ font-family: '{DISPLAY}'; font-size: 17px; font-weight: 800; }}
QLabel#weight {{ font-size: 34px; font-weight: 300; }}
QLabel#summary {{ font-size: 14px; }}
QLabel#huge {{ font-family: '{DISPLAY}'; font-size: 40px; font-weight: 800; }}
QLabel#path {{ font-size: 24px; font-weight: 800; }}
QLabel#head {{ font-size: 15px; font-weight: 700; }}
QLabel#prefsHead {{ font-family: '{DISPLAY}'; font-size: 34px; font-weight: 800; }}
QLabel#cardTitle {{ font-size: 15px; font-weight: 600; }}
QLabel#prefsBig {{ font-family: '{DISPLAY}'; font-size: 24px; font-weight: 800; }}
QLabel#rowTitle {{ font-size: 14px; font-weight: 700; }}
QLabel#rowSize {{ font-size: 12px; font-weight: 700; }}
QLabel#mpath {{ font-size: 12px; font-weight: 600; }}
QLabel#bigPath {{ font-size: 19px; font-weight: 800; }}
QLabel#group {{ color: {T['mu']}; font-size: 10px; font-weight: 800; letter-spacing: 1px; }}
QPushButton#link {{ background: transparent; border: none; color: {T['mu']}; font-size: 12px;
    font-weight: 700; padding: 6px 4px; }}
QPushButton#link:hover {{ color: {T['fg']}; }}
QFrame#prefsCard {{ background: {T['bg']}; border-radius: 22px; }}
QLabel#name {{ font-weight: 700; }}
QLabel#muted {{ color: {T['mu']}; font-size: 12px; }}
QLabel#accent {{ color: {T['ac']}; font-size: 13px; font-weight: 700; }}
QLabel#bad {{ color: {T['bad']}; font-size: 12px; }}
QLineEdit {{ background: transparent; border: none; font-size: 15px; selection-background-color: {T['ac']}; selection-color: {T['on']}; }}
QPushButton {{ background: transparent; border: none; border-radius: 14px; padding: 5px 12px; min-height: 18px; color: {T['mu']}; font-size: 13px; }}
QPushButton:hover {{ background: {T['soft']}; color: {T['fg']}; }}
QPushButton:pressed {{ padding-top: 6px; padding-bottom: 4px; }}
QPushButton:focus {{ border: 1px solid {T['ac']}; }}
QPushButton:disabled {{ color: {T['mu']}; }}
QPushButton#main {{ color: {T['fg']}; font-weight: 700; }}
QPushButton#seg {{ color: {T['mu']}; font-weight: 700; border-radius: 11px; }}
QPushButton#seg:hover {{ color: {T['fg']}; }}
QPushButton#segon {{ color: {T['fg']}; font-weight: 700; border-radius: 11px; }}
QPushButton#soft {{ background: {T['soft']}; color: {T['fg']}; }}
QPushButton#soft:hover {{ border: 1px solid {T['ac']}; }}
QPushButton#unplug {{ background: {T['soft']}; color: {T['fg']}; }}
QPushButton#unplug:hover {{ background: {T['ac']}; color: {T['on']}; }}
QPushButton#go {{ background: {T['ac']}; color: {T['on']}; font-weight: 800; font-size: 15px; border-radius: 21px; padding: 0 24px; min-height: 42px; }}
QPushButton#go:hover {{ background: {T['ac2']}; }}
QPushButton#go:disabled {{ background: {T['soft']}; color: {T['mu']}; }}
QPushButton#gook {{ background: {T['ok']}; color: #FFFFFF; font-weight: 800; font-size: 15px; border-radius: 21px; padding: 0 24px; min-height: 42px; }}
QPushButton:disabled {{ color: {T['line']}; }}
QPushButton#chip {{ background: {T['soft']}; border: 1px solid {T['soft']}; border-radius: 11px; color: {T['mu']}; font-size: 12px; font-weight: 700; padding: 4px 9px; }}
QPushButton#chip:hover {{ color: {T['fg']}; border: 1px solid {T['line']}; }}
QPushButton#chipon {{ background: {raised().name()}; border: 1px solid {T['mu']}; border-radius: 11px; color: {T['fg']}; font-size: 12px; font-weight: 700; padding: 4px 9px; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator, QTreeWidget::indicator {{ width: 16px; height: 16px; border-radius: 6px; background: {T['soft']}; border: 1px solid {T['line']}; }}
QCheckBox::indicator:checked, QTreeWidget::indicator:checked {{ background: {T['ac']}; border: 1px solid {T['ac']}; image: url("{tick()}"); }}
QTreeWidget::indicator:indeterminate {{ background: {T['mu']}; border: 1px solid {T['mu']}; }}
QPushButton#corner {{ font-size: 18px; padding: 0; border-radius: 17px; }}
QLabel#day {{ color: {T['mu']}; font-size: 11px; font-weight: 800; letter-spacing: 2px; }}
QLabel#toast {{ background: {T['fg']}; color: {T['bg']}; font-size: 13px; font-weight: 700; border-radius: 17px; padding: 8px 18px; min-height: 18px; }}
QPushButton#tab {{ background: {T['soft']}; font-weight: 700; padding: 5px 13px; border: 1px solid {T['soft']}; border-radius: 11px; }}
QPushButton#tabon {{ background: {raised().name()}; color: {T['fg']}; font-weight: 700; padding: 5px 13px; border: 1px solid {T['mu']}; border-radius: 11px; }}
QPushButton#tabon:focus, QPushButton#tab:focus {{ border: 1px solid {T['ac']}; }}
QPushButton#acc {{ background: {T['ac']}; color: {T['on']}; font-weight: 800; padding: 5px 13px; }}
QPushButton#acc:hover {{ background: {T['ac2']}; color: {T['on']}; }}
QPushButton#acc:focus {{ border: 1px solid {T['fg']}; }}
QPushButton#acc:disabled {{ background: {T['soft']}; color: {T['mu']}; }}
QPushButton#round {{ background: {T['soft']}; color: {T['fg']}; font-weight: 800; border-radius: 15px; padding: 0; }}
QLineEdit#search {{ background: {T['bg']}; border: 1px solid {T['line']}; border-radius: 19px; padding: 0 12px; min-height: 36px; font-size: 13px; }}
QLineEdit#search:focus {{ border: 1px solid {T['ac']}; }}
QLineEdit#time {{ background: {T['soft']}; border: 1px solid {T['line']}; border-radius: 12px; font-size: 13px; font-weight: 700; padding: 0; }}
QLineEdit#born {{ background: {T['soft']}; border: 1px solid {T['line']}; border-radius: 12px; font-size: 13px; font-weight: 700; padding: 0; }}
QLineEdit#born:focus {{ border: 1px solid {T['ac']}; }}
QLineEdit#time:focus {{ border: 1px solid {T['ac']}; }}
QMenu {{ background: {T['card']}; border: 1px solid {T['line']}; border-radius: 14px; padding: 6px; }}
QMenu::item {{ padding: 7px 18px; border-radius: 8px; }}
QMenu::item:selected {{ background: {T['soft']}; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 7px; }}
QScrollBar::handle:vertical {{ background: {T['soft']}; border-radius: 3px; min-height: 30px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
"""


def label(text, name=""):
    item = QLabel(text)
    item.setTextFormat(Qt.PlainText)
    item.setObjectName(name)
    return item


class MenuButton(QPushButton):
    """Кнопка с меню: галочка нарисована, а не набрана значком «▾», и нажимается вся кнопка."""
    ROOM = "\u2003\u2002"      # место под галочку справа от подписи

    def setText(self, text):
        super().setText(text + self.ROOM)
        self.setAccessibleName(text)

    def paintEvent(self, event):
        super().paintEvent(event)
        self.ensurePolished()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        ink = self.palette().color(self.foregroundRole())
        p.setPen(QPen(ink, 1.7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        wide = self.fontMetrics().horizontalAdvance(self.text())
        x = min(self.width() - 14.0, (self.width() + wide) / 2 - 5)
        y = self.height() / 2
        p.drawPolyline([QPointF(x - 4, y - 2), QPointF(x, y + 2), QPointF(x + 4, y - 2)])


def button(text, name="", slot=None, menu=False):
    item = MenuButton() if menu else QPushButton()
    item.setText(text)
    item.setObjectName(name)
    item.setCursor(Qt.PointingHandCursor)
    item.setAutoDefault(False)
    item.setFocusPolicy(Qt.TabFocus)  # без рамки фокуса после клика мышью
    if slot:
        item.clicked.connect(lambda _=False: slot())
    return item


def restyle(item, name):
    if item.objectName() != name:
        item.setObjectName(name)
        item.style().unpolish(item)
        item.style().polish(item)


def animate(parent, start, end, ms, on_value, curve=QEasingCurve.OutCubic, done=None):
    anim = QVariantAnimation(parent)
    anim.setStartValue(start)
    anim.setEndValue(end)
    anim.setDuration(ms)
    anim.setEasingCurve(curve)
    anim.valueChanged.connect(on_value)
    if done:
        anim.finished.connect(done)
    anim.start(QVariantAnimation.DeleteWhenStopped)
    return anim


class Knobs:
    """Ручки тумблеров, нарисованных прямо в списке: каждая доезжает до нового положения, а не прыгает."""

    def __init__(self, owner):
        self.owner, self.now, self.goal, self.run = owner, {}, {}, {}

    def at(self, key, on):
        """Где ручка сейчас: 0 — выключено, 1 — включено."""
        goal = 1.0 if on else 0.0
        if key not in self.goal or reduced_motion():       # впервые на экране — сразу на месте
            self.goal[key] = self.now[key] = goal
        elif self.goal[key] != goal:
            self.goal[key] = goal
            if key in self.run:
                try:
                    self.run[key].stop()
                except RuntimeError:                       # уже доиграла и удалена
                    pass
            self.run[key] = animate(self.owner, self.now[key], goal, 300, lambda v, k=key: self.put(k, v), QEasingCurve.InOutCubic)
        return self.now[key]

    def put(self, key, value):
        self.now[key] = value
        self.owner.update()


_still = None


def reduced_motion():
    """Попросил ли человек в системе поменьше движения (Windows: «Эффекты анимации», Mac: «Уменьшить движение»)."""
    global _still
    if _still is None:
        _still = False
        try:
            if sys.platform == "win32":
                import ctypes
                on = ctypes.c_int(1)
                if ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(on), 0):
                    _still = not on.value      # SPI_GETCLIENTAREAANIMATION
            elif sys.platform == "darwin":
                import subprocess
                said = subprocess.run(["defaults", "read", "com.apple.universalaccess", "reduceMotion"],
                                      capture_output=True, text=True, timeout=1)
                _still = said.stdout.strip() == "1"
        except Exception:
            _still = False
    return _still


class Elided(QLabel):
    """Подпись с многоточием: длинный текст не распирает окно."""

    def __init__(self, text="", name=""):
        super().__init__()
        self.setObjectName(name)
        self.full = text
        self.setMinimumWidth(40)
        self.set(text)

    def set(self, text):
        self.full = text
        self.setToolTip(text if len(text) > 55 else "")
        super().setText(text)  # задаёт высоту; рисуем сами
        self.update()

    def minimumSizeHint(self):
        size = super().minimumSizeHint()
        size.setWidth(40)
        return size

    def sizeHint(self):
        return self.minimumSizeHint()

    def paintEvent(self, _):
        self.ensurePolished()
        p = QPainter(self)
        p.setFont(self.font())
        p.setPen(self.palette().color(self.foregroundRole()))
        p.drawText(self.rect(), Qt.AlignVCenter,
                   self.fontMetrics().elidedText(self.full, Qt.ElideRight, self.width()))


class Drop(QWidget):
    """Дышащая капля. gulp(): проглотить ссылку."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(86)
        self.scale = 0.0
        self.hot = False
        self.t0 = time.monotonic()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update)
        self.timer.start(16)

    def gulp(self):
        animate(self, 0.0, 1.0, 700, lambda v: setattr(self, "scale", v))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        t = time.monotonic() - self.t0
        wave = (1 - math.cos(t * math.pi / 2)) / 2
        gulp = math.sin(self.scale * math.pi)
        size = 60 * (1 + .28 * gulp + (.14 if self.hot else 0))
        cx, cy = self.width() / 2, 42 + wave * 4
        w, h = size * (1 + .05 * wave), size * (1.08 - .08 * wave)
        top, k = cy - h / 2, .55
        path = QPainterPath(QPointF(cx, top))
        tip = .78 + .22 * (1 - wave)  # острота верхушки
        path.cubicTo(cx + w / 2 * k * tip, top, cx + w / 2, cy - h / 2 * k, cx + w / 2, cy + h * .04)
        path.cubicTo(cx + w / 2, cy + h / 2 * .8, cx + w / 2 * k, cy + h / 2, cx, cy + h / 2)
        path.cubicTo(cx - w / 2 * k, cy + h / 2, cx - w / 2, cy + h / 2 * .8, cx - w / 2, cy + h * .04)
        path.cubicTo(cx - w / 2, cy - h / 2 * k, cx - w / 2 * k * tip, top, cx, top)
        p.fillPath(path, QColor(T["ac"]))
        if 0 < self.scale < 1:
            ring = QColor(T["ac"])
            ring.setAlphaF((1 - self.scale) * .7)
            p.setPen(QPen(ring, 2))
            p.drawEllipse(QPointF(cx, cy), 30 + self.scale * 140, 30 + self.scale * 140)


class Pill(QFrame):
    """Скруглённая подложка; рамка может вспыхивать акцентом."""

    def __init__(self, radius):
        super().__init__()
        self.radius = radius
        self.glow = 0.0

    def flash(self):
        animate(self, 0.0, 1.0, 1100, self._glow)

    def _glow(self, value):
        self.glow = abs(math.sin(value * math.pi * 2)) if value < 1 else 0.0
        self.update()

    def border(self):
        return QColor(T["line"])

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
        radius = min(self.radius, rect.height() / 2)
        p.setBrush(QColor(T["card"]))
        p.setPen(QPen(self.border(), 1))
        p.drawRoundedRect(rect, radius, radius)
        if self.glow:
            color = QColor(T["ac"])
            color.setAlphaF(self.glow)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(color, 2.5))
            p.drawRoundedRect(rect, radius, radius)


# Единый стиль выбора, как в плашке загрузки: мягкая дорожка и светлый бегунок.
def raised():
    """Цвет бегунка: в тёмной теме он светлее дорожки, а не темнее."""
    card, soft = QColor(T["card"]), QColor(T["soft"])
    return card if card.lightness() > 128 else soft.lighter(142)


def groove(p, rect, radius=None):
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(T["soft"]))
    radius = min(14, rect.height() * .4) if radius is None else radius
    p.drawRoundedRect(rect, radius, radius)


def thumb(p, rect, radius=None):
    radius = min(11, rect.height() * .38) if radius is None else radius
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(29, 27, 24, 22))
    p.drawRoundedRect(rect.translated(0, 2), radius, radius)
    p.setBrush(raised())
    p.drawRoundedRect(rect, radius, radius)


class Segmented(QWidget):
    """Переключатель с ползунком."""
    changed = Signal(object)      # ключ пункта как есть: с Signal(str) числовые ключи приходили пустой строкой

    def __init__(self, options, current, width=64, height=30, track=False):
        super().__init__()
        self.high, self.track = height, track
        self.keys = [key for key, _ in options]
        self.cell = width
        self.setFixedSize(width * len(options), height)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        self.buttons = []
        for key, text in options:
            item = button(text, "", lambda key=key: self.select(key))
            item.setFixedSize(width, height)
            item.setStyleSheet("QPushButton, QPushButton:hover, QPushButton:pressed "
                               "{ background: transparent; padding: 0; }")
            row.addWidget(item)
            self.buttons.append(item)
        self.index = self.keys.index(current) if current in self.keys else 0
        self.pos_ = float(self.index)
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(420)
        self.anim.setEasingCurve(QEasingCurve.OutBack)
        self.anim.valueChanged.connect(self._move)
        self._mark()

    def key(self):
        return self.keys[self.index]

    def set_cell(self, width):
        """Другая ширина пунктов: для узких колонок."""
        if width != self.cell:
            self.cell = width
            self.setFixedSize(width * len(self.keys), self.high)
            for item in self.buttons:
                item.setFixedSize(width, self.high)
            self.update()

    def select(self, key):
        self.index = self.keys.index(key)
        self.anim.stop()
        self.anim.setStartValue(self.pos_)
        self.anim.setEndValue(float(self.index))
        self.anim.start()
        self._mark()
        self.changed.emit(key)

    def _move(self, value):
        # OutBack перелетает цель: на крайних пунктах линза выходила бы за край капсулы
        self.pos_ = max(0.0, min(len(self.keys) - 1.0, value))
        self.update()

    def _mark(self):
        for i, item in enumerate(self.buttons):
            restyle(item, "segon" if i == self.index else "seg")

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        groove(p, QRectF(self.rect()))
        thumb(p, QRectF(self.pos_ * self.cell + 3, 3, self.cell - 6, self.high - 6))


class Toast(QFrame):
    """Всплывашка снизу с одной кнопкой действия."""

    def __init__(self, parent):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(20, 7, 8, 7)
        row.setSpacing(16)
        self.text = QLabel()
        self.text.setTextFormat(Qt.PlainText)
        self.action = button("", "", self.press)
        row.addWidget(self.text)
        row.addWidget(self.action)
        self.callback = None
        self.shown = 0.0
        self.anim = None
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.dismiss)
        self.hide()

    def show_message(self, text, action="Ок", callback=None):
        self.callback = callback
        self.text.setText(text)
        self.action.setText(action)
        self.recolor()
        self.show()
        self.raise_()
        self._to(1.0)
        self.timer.start(6000)

    def recolor(self):
        self.text.setStyleSheet(f"color:{T['bg']};font-size:13px;")
        self.action.setStyleSheet(
            f"QPushButton{{color:{T['bg']};font-weight:800;background:rgba(128,128,128,70);}}"
            f"QPushButton:hover{{background:{T['ac']};color:{T['on']};}}")

    def press(self):
        callback, self.callback = self.callback, None
        self.dismiss()
        if callback:
            callback()

    def dismiss(self):
        self.timer.stop()
        self._to(0.0)

    def _to(self, target):
        if self.anim:
            self.anim.stop()
        self.anim = QVariantAnimation(self)
        self.anim.setStartValue(self.shown)
        self.anim.setEndValue(target)
        self.anim.setDuration(380)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.valueChanged.connect(self._step)
        self.anim.finished.connect(lambda: self.shown <= 0.01 and self.hide())
        self.anim.start()

    def _step(self, value):
        self.shown = value
        self.place()

    def place(self):
        self.adjustSize()
        parent = self.parentWidget()
        y = parent.height() - (self.height() + 18) * self.shown
        self.move((parent.width() - self.width()) // 2, int(y))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["fg"]))
        p.drawRoundedRect(QRectF(self.rect()), self.height() / 2, self.height() / 2)


class Fade(QLabel):
    """Снимок старой темы, который плавно растворяется."""

    def __init__(self, parent):
        super().__init__(parent)
        self.pix = parent.grab()
        self.alpha = 1.0
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setGeometry(parent.rect())
        self.show()
        self.raise_()

    def start(self):
        animate(self, 1.0, 0.0, 450, self._step, QEasingCurve.InOutSine, self.deleteLater)

    def _step(self, value):
        self.alpha = value
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setClipPath(window_shape(self.rect()))
        p.setOpacity(self.alpha)
        p.drawPixmap(QPoint(0, 0), self.pix)
