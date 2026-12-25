"""Приветствие пустого экрана. Нажал на него — фраза тает, имя въезжает в поле, рядом галочка и крестик."""
from PySide6.QtCore import QEasingCurve, QPointF, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter
from PySide6.QtWidgets import QAbstractButton, QLineEdit, QWidget

from ..toolparts import heading
from ..widgets import T, reduced_motion
from . import lens

FIELD, HIGH = 470, 64           # поле имени вместе с кнопками
EMPTY = "Твоё имя"


class Tick(QAbstractButton):
    def __init__(self, icon, tip, parent, main=False):
        super().__init__(parent)
        self.icon_name, self.main, self.share = icon, main, 0.0
        self.setFixedSize(44, 44)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)     # иначе нажатие сначала увело бы курсор из поля и сохранило имя
        self.setToolTip(tip)
        self.setAccessibleName(tip)
        self.hide()

    def enterEvent(self, _):
        self.update()

    def leaveEvent(self, _):
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        k = QEasingCurve(QEasingCurve.OutBack).valueForProgress(self.share) * (.93 if self.isDown() else 1)
        p.setOpacity(min(1.0, self.share * 1.5))
        p.translate(22, 22)
        p.scale(k, k)
        hot = self.underMouse()
        fill = QColor(T["ac"] if self.main else T["soft"])
        if hot:
            fill = fill.lighter(112 if self.main or lens.dark() else 96)
        p.setPen(Qt.NoPen)
        p.setBrush(fill)
        p.drawEllipse(QPointF(0, 0), 20, 20)
        lens.draw(p, self.icon_name, QPointF(0, 0), 20, T["on"] if self.main else T["fg"], 2)
        p.end()


class Greeting(QWidget):
    renamed = Signal(str)

    def __init__(self, said, name):
        super().__init__()
        self.said, self.name, self.size_, self.share, self.editing = said, name, 40, 0.0, False
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Поменять имя")
        self.setAccessibleName(self.text())
        self.setFocusPolicy(Qt.TabFocus)
        self.edit = QLineEdit(self)
        self.edit.setMaxLength(32)
        self.edit.setAlignment(Qt.AlignCenter)
        self.edit.setAccessibleName("Твоё имя")
        self.edit.setPlaceholderText(EMPTY)
        self.edit.hide()
        self.edit.returnPressed.connect(lambda: self.close_name(True))
        self.edit.focusOutEvent = self.left
        self.edit.keyPressEvent = self.keys
        self.yes = Tick("check", "Сохранить имя (Enter)", self, True)
        self.no = Tick("close", "Не менять (Esc)", self)
        self.yes.clicked.connect(lambda: self.close_name(True))
        self.no.clicked.connect(lambda: self.close_name(False))
        self.move_ = QVariantAnimation(self)
        self.move_.setDuration(380)
        self.move_.setEasingCurve(QEasingCurve.InOutCubic)
        self.move_.valueChanged.connect(self.step)
        self.move_.finished.connect(self.rest)
        self.fit()

    def text(self):
        return f"{self.said}, {self.name}" if self.name else self.said

    def set_size(self, size):
        if size != self.size_ and not self.editing:
            self.size_ = size
            self.fit()

    def fit(self):
        wide = QFontMetricsF(heading(self.size_)).horizontalAdvance(self.text())
        self.setFixedSize(QSize(round(max(FIELD, wide)) + 24, HIGH + 8))
        self.edit.setFont(heading(self.size_ - 8))
        box = self.field()
        self.edit.setGeometry(round(box.x()) + 100, round(box.y()) + 4, round(box.width()) - 200, HIGH - 8)
        self.yes.move(round(box.right()) - 54, round(box.center().y()) - 22)
        self.no.move(round(box.right()) - 100, round(box.center().y()) - 22)
        self.edit.setStyleSheet(f"QLineEdit {{ background: transparent; border: none; padding: 0; color: {T['fg']}; "
                                f"font-family: '{heading(20).family()}'; font-size: {self.size_ - 8}px; font-weight: 800; }}")
        self.update()

    def field(self):
        return QRectF(self.width() / 2 - FIELD / 2, 4, FIELD, HIGH)

    # --- правка ---
    def mousePressEvent(self, event):
        wide = QFontMetricsF(heading(self.size_)).horizontalAdvance(self.text()) / 2 + 16
        if not self.editing and abs(event.position().x() - self.width() / 2) <= wide:
            return self.open_name()
        event.ignore()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space) and not self.editing:
            return self.open_name()
        super().keyPressEvent(event)

    def keys(self, event):
        if event.key() == Qt.Key_Escape:
            return self.close_name(False)
        QLineEdit.keyPressEvent(self.edit, event)

    def left(self, event):
        QLineEdit.focusOutEvent(self.edit, event)
        if self.editing and self.share >= 1 and event.reason() != Qt.PopupFocusReason:
            self.close_name(True)

    def open_name(self):
        if self.editing:
            return
        self.editing = True
        self.edit.setText(self.name)
        self.run(1.0)

    def close_name(self, keep):
        if not self.editing:
            return
        self.editing = False
        said = " ".join(self.edit.text().split())
        changed = keep and said != self.name
        if changed:
            self.name = said
        self.edit.hide()
        self.setAccessibleName(self.text())
        wide = QFontMetricsF(heading(self.size_)).horizontalAdvance(self.text())
        self.setFixedWidth(round(max(FIELD, wide)) + 24)
        self.fit()
        self.run(0.0)
        if changed:
            self.renamed.emit(said)

    def run(self, goal):
        self.move_.stop()
        if reduced_motion() or not self.isVisible():
            self.step(goal)
            return self.rest()
        self.move_.setStartValue(self.share)
        self.move_.setEndValue(goal)
        self.move_.start()

    def step(self, share):
        self.share = float(share)
        for tick, wait in ((self.no, .45), (self.yes, .6)):
            tick.share = max(0.0, min(1.0, (self.share - wait) / (1 - wait)))
            tick.setVisible(tick.share > 0)
            tick.update()
        self.update()

    def rest(self):
        if self.share >= 1 and self.editing:
            self.edit.show()
            self.edit.setFocus(Qt.OtherFocusReason)
            self.edit.selectAll()
        self.setCursor(Qt.ArrowCursor if self.editing else Qt.PointingHandCursor)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        t, middle = self.share, self.width() / 2
        big = QFontMetricsF(heading(self.size_))
        first = self.said + (", " if self.name else "")
        whole = big.horizontalAdvance(self.text())
        if t > 0:                       # поле вырастает из середины
            wide = 160 + (FIELD - 160) * t
            p.setOpacity(min(1.0, t * 1.6))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#000000") if lens.dark() else QColor(T["card"]))
            p.drawRoundedRect(QRectF(middle - wide / 2, 4, wide, HIGH), HIGH / 2, HIGH / 2)
        line = QRectF(0, 4, self.width(), HIGH)
        if t < 1:                       # «Добрый день,» уходит влево и тает
            p.setOpacity(max(0.0, 1 - t * 2.2))
            p.setPen(QColor(T["fg"]))
            p.setFont(heading(self.size_))
            p.drawText(QRectF(middle - whole / 2 - 46 * t, 4, whole + 40, HIGH), Qt.AlignLeft | Qt.AlignVCenter, first)
        if self.name and not self.edit.isVisible():      # а имя плывёт в середину поля
            face = heading(max(1, round(self.size_ - 8 * t)))
            own = QFontMetricsF(face).horizontalAdvance(self.name)
            start = middle - whole / 2 + big.horizontalAdvance(first)
            x = start + (middle - own / 2 - start) * t
            p.setOpacity(1)
            p.setPen(QColor(T["fg"]))
            p.setFont(face)
            p.drawText(QRectF(x, line.y(), own + 40, HIGH), Qt.AlignLeft | Qt.AlignVCenter, self.name)
        if self.hasFocus() and not self.editing:
            p.setOpacity(1)
            p.setPen(QColor(T["ac"]))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(middle - whole / 2 - 14, 5, whole + 28, HIGH - 2), 22, 22)
        p.end()
