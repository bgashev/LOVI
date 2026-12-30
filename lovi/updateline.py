"""Капсула о новой версии в верхней строке, слева от «Улова».

Состояния: offer (есть новая), load (качается), ready (скачана, ждёт нажатия),
install (ставится), error."""
from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from .parts import font
from .widgets import T, animate, reduced_motion

HIGH = 30
ACTIONS = {"offer": "Скачать", "ready": "Обновить", "error": "Повторить"}


def mix(a, b, t):
    return QColor(*(round(x + (y - x) * t) for x, y in zip(a.getRgb(), b.getRgb())))


class UpdateLine(QWidget):
    action = Signal()
    dismissed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(HIGH)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.TabFocus)
        self.mode, self.text, self.note, self.progress = "offer", "", "", 0.0
        self.appear = 1.0
        self.wide, self.fill, self.turn = None, 0.0, 1.0   # ширина, налив и смена состояния: всё доезжает плавно
        self.was, self.aims, self.anims = "offer", {}, {}
        self.cross = QRectF()
        self.tight = False      # в шапке тесно: вместо подписи кружок со стрелкой
        self.over = ""  # что под курсором: act или cross

    def show_state(self, mode, text, note="", progress=0.0):
        head = getattr(self.parentWidget(), "head", None)
        wanted = head is not None and self in head.slots and head.wanted(self)
        first = self.wide is None or self.isHidden() and not wanted
        changed = not first and mode != self.mode
        if changed:
            self.was = self.mode
        self.mode, self.text, self.note, self.progress = mode, text, note, progress
        self.setAccessibleName(" ".join(x for x in (text, note, ACTIONS.get(mode, "")) if x))
        full = float(self.full_width())
        if first:                       # появление: капсула неспешно вырастает и проступает
            self.wide, self.fill, self.turn, self.appear = float(HIGH), progress, 1.0, 0.0
            self._glide("wide", full, 850)
            self._glide("appear", 1.0, 850)
        else:
            if changed:
                self.turn = 0.0
                self._glide("turn", 1.0, 480, again=True)
            self._glide("wide", full, 560)
            if mode == "load":
                if changed:
                    self.fill = 0.0
                self._glide("fill", progress, 420)
        self.fit()
        self.show()
        self.update()

    def _glide(self, name, goal, ms, again=False):
        """Довести значение до цели без рывка. Повтор той же цели движение не перезапускает."""
        if not again and self.aims.get(name) == goal:
            return
        self.aims[name] = goal
        old = self.anims.pop(name, None)
        if old:
            try:
                old.stop()
            except RuntimeError:
                pass
        if reduced_motion() or not self.window().isVisible():
            return self._step(name, goal)
        start = getattr(self, name)
        curve = QEasingCurve.OutCubic if name == "fill" else QEasingCurve.InOutCubic
        self.anims[name] = animate(self, start, goal, ms, lambda v, n=name: self._step(n, v), curve)

    def _step(self, name, value):
        setattr(self, name, value)
        if name == "wide":
            self.fit()
        self.update()

    def full_width(self):
        text = "Качаю 100%" if self.mode == "load" else self.text   # проценты растут, а размер не дышит
        wide = QFontMetricsF(font(12)).horizontalAdvance(text) + (32 if self._dot() else 14) + 14
        return round(wide) + (22 if self.mode in ACTIONS else 0)

    slim = HIGH

    def natural(self):
        return self.full_width() if self.wide is None else round(self.wide)

    def fit(self):
        """Ширину даёт шапка (headrow): в тесноте вместо подписи кружок со стрелкой."""
        head = getattr(self.parentWidget(), "head", None)
        if head is not None and self in head.slots:
            head.arrange()
        else:
            self.setFixedWidth(self.natural())
        self.tune()

    def tune(self):
        self.tight = self.width() < HIGH + 14
        self.cross = QRectF(self.width() - 27, 4, 22, 22) if self.mode in ACTIONS and self.width() > self.full_width() - 6 else QRectF()
        self.setToolTip(" · ".join(x for x in (self.text, self.note) if x) if self.tight else
                        self.note or ("Скачать обновление" if self.mode == "offer" else ""))
        self.update()

    def resizeEvent(self, _):
        self.tune()

    def _dot(self):
        return self.mode == "offer"

    def _under(self, point):
        if self.cross.contains(point):
            return "cross"
        return "act" if self.mode in ACTIONS and QRectF(self.rect()).contains(point) else ""

    def mouseMoveEvent(self, event):
        self.over = self._under(event.position())
        self.setCursor(Qt.PointingHandCursor if self.over else Qt.ArrowCursor)
        self.update()

    def leaveEvent(self, _):
        self.over = ""
        self.update()

    def mousePressEvent(self, event):
        under = self._under(event.position())
        if event.button() == Qt.LeftButton and under:
            (self.dismissed if under == "cross" else self.action).emit()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space) and self.mode in ACTIONS:
            self.action.emit()
        else:
            super().keyPressEvent(event)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.setOpacity(max(0.0, min(1.0, self.appear)))
        p.translate(10 * (1 - self.appear), 0)
        body = QRectF(self.rect()).adjusted(.75, .75, -.75, -.75)
        shape = QPainterPath()
        shape.addRoundedRect(body, body.height() / 2, body.height() / 2)
        full = self.mode == "ready"
        solid = self.turn if full else 1 - self.turn if self.was == "ready" else 0.0
        p.fillPath(shape, mix(QColor(T["card"]), QColor(T["ok"]), max(0.0, min(1.0, solid))))
        if self.mode == "load":  # капсула наливается по мере скачивания
            p.save()
            p.setClipPath(shape)
            tint = QColor(T["ac"])
            tint.setAlpha(90)
            p.fillRect(QRectF(0, 0, self.width() * self.fill, HIGH), tint)
            p.restore()
        edge = QColor(T["bad" if self.mode == "error" else "ok" if full else "ac"])
        edge.setAlpha(255 if self.over == "act" or self.hasFocus() else 110)
        p.setPen(QPen(edge, 1.2))
        p.setBrush(Qt.NoBrush)
        p.drawPath(shape)
        told = max(0.0, min(1.0, (self.width() - HIGH) / max(1, self.full_width() - HIGH)))   # подпись ↔ стрелка
        if self.natural() < self.full_width() and self.width() >= self.natural() - 2:
            told = 1.0          # ещё растёт (а не сжата шапкой): подпись открывается, без стрелки по дороге
        shown = p.opacity()
        if told < .5:
            p.setOpacity(shown * (1 - told * 2))
            ink = QColor("#FFFFFF" if full else T["bad" if self.mode == "error" else "fg"])
            p.setPen(QPen(ink, 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            c = QPointF(self.width() / 2, HIGH / 2)
            p.drawLine(c + QPointF(0, -6), c + QPointF(0, 4))
            p.drawPolyline([c + QPointF(-4, .5), c + QPointF(0, 4.5), c + QPointF(4, .5)])
            p.drawLine(c + QPointF(-5, 8), c + QPointF(5, 8))
            return
        shown *= .15 + .85 * self.turn      # новая подпись проступает
        p.setOpacity(shown * (told * 2 - 1))
        p.setClipPath(shape)
        x = 14.0
        if self._dot():
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]))
            p.drawEllipse(QPointF(16, HIGH / 2), 3.5, 3.5)
            x = 28.0
        p.setFont(font(12))
        p.setPen(QColor("#FFFFFF" if full else T["bad" if self.mode == "error" else "fg"]))
        p.drawText(QRectF(x, 0, self.full_width(), HIGH), Qt.AlignLeft | Qt.AlignVCenter, self.text)
        if not self.cross.isNull():
            c = self.cross.center()
            color = QColor("#FFFFFF" if full else T["fg" if self.over == "cross" else "mu"])
            p.setPen(QPen(color, 1.4, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(c + QPointF(-3.2, -3.2), c + QPointF(3.2, 3.2))
            p.drawLine(c + QPointF(3.2, -3.2), c + QPointF(-3.2, 3.2))
