"""Выбор лица: маленькая капсула «‹ Обычное ▾ ›», а по нажатию — плитки, где то же лицо надето на самого героя.

Лиц десять, ряд значков в окно не помещается, а плитки показывают не значок, а то, что получится."""
from PySide6.QtCore import QEasingCurve, QPoint, QPointF, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from ..hotkey import art
from ..studio import face, text
from ..toolparts import painter
from ..widgets import T, reduced_motion
from . import faces, signs  # noqa: F401  signs раздаёт значки

WIDE, HIGH, ARROW = 200, 34, 30
COLS, TILE, GAP = 5, 50, 6
TALL = 72                                                    # рост сидящего героя в его единицах, с запасом


def eyes_at(hero):
    """(x, y) между глазами: у героев из деталей по описанию, у первых десяти по их записи."""
    eyes = (hero.data or {}).get("eyes")
    if eyes:
        return sum(eyes["x"]) / len(eyes["x"]), eyes["y"]
    return hero.e[0], hero.e[1]


class FacePick(QWidget):
    changed = Signal(str)
    slid = Signal()                                          # герою пора подвинуться: перерисуйте его

    def __init__(self, parent, current, draw, spot):
        """draw(p, ratio) рисует героя ногами в (0, 0); spot() — (x, y) между его глазами в тех же точках."""
        super().__init__(parent)
        self.current, self.draw, self.spot = current, draw, spot
        self.opened, self.hot, self.tiles = False, -1, {}
        self.home = (0, 0, "left")                       # где стоит капсула: (x, y, за какой край держать)
        self.slide = 0.0                                 # 0 — герой на своём месте, 1 — уступил место плиткам
        self.glide = QVariantAnimation(self)
        self.glide.setDuration(300)
        self.glide.setEasingCurve(QEasingCurve.InOutCubic)
        self.glide.valueChanged.connect(self.shift)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.setAccessibleName("Лицо персонажа")
        self.fit()

    # --- то же, что у Marked ---
    def key(self):
        return self.current

    def select(self, key):
        if key != self.current and key in dict(faces.KINDS):
            self.current = key
            self.update()

    # --- место и размер ---
    def place(self, x, y, side="center"):
        """x — середина капсулы или её правый край: при раскрытии плитки растут от того же места."""
        self.home = (x, y, side)
        self.fit()

    def panel(self):
        rows = (len(faces.KINDS) + COLS - 1) // COLS
        return COLS * TILE + (COLS + 1) * GAP, rows * TILE + (rows + 1) * GAP

    def fit(self):
        wide, high = self.panel() if self.opened else (WIDE, 0)
        wide, high = max(wide, WIDE), HIGH + (high + GAP if self.opened else 0)
        x, y, side = self.home
        left = x - wide if side == "right" else x - wide / 2
        if self.parentWidget() is not None:
            left = max(2, min(left, self.parentWidget().width() - wide - 2))
        self.setGeometry(round(left), round(y), wide, high)
        self.update()

    def pill(self):
        x, _, side = self.home
        left = (x - WIDE if side == "right" else x - WIDE / 2) - self.x()
        return QRectF(max(0, min(left, self.width() - WIDE)), 0, WIDE, HIGH)

    def cell(self, n):
        wide = self.panel()[0]
        left = (self.width() - wide) / 2
        return QRectF(left + GAP + (n % COLS) * (TILE + GAP), HIGH + GAP * 2 + (n // COLS) * (TILE + GAP), TILE, TILE)

    # --- что под мышью ---
    def spot_at(self, at):
        """-2 — стрелка назад, -3 — вперёд, -4 — середина, 0… — плитка, -1 — мимо."""
        pill = self.pill()
        if pill.contains(at):
            return -2 if at.x() < pill.left() + ARROW else -3 if at.x() > pill.right() - ARROW else -4
        if self.opened:
            return next((n for n in range(len(faces.KINDS)) if self.cell(n).contains(at)), -1)
        return -1

    def toggle(self, on=None):
        on = not self.opened if on is None else on
        if on != self.opened:
            self.opened, self.tiles = on, {}
            self.fit()
            if on:
                self.raise_()
            self.glide.stop()
            goal = 1.0 if on else 0.0
            if reduced_motion() or not self.isVisible():
                self.shift(goal)
            else:
                self.glide.setStartValue(self.slide)
                self.glide.setEndValue(goal)
                self.glide.start()

    def shift(self, value):
        self.slide = float(value)
        self.slid.emit()

    def stand(self, feet, k, floor, origin=0):
        """(где ноги, масштаб) героя, чтобы открытые плитки его не закрывали: съезжает вниз, а где тесно —
        ещё и чуть меньше. feet и k — обычные, floor — ниже нельзя, origin — верх его холста в окне выбора."""
        if not self.slide:
            return feet, k
        under = self.home[1] - origin + HIGH + GAP + self.panel()[1] + 6
        small = max(.5, min(k, (floor - under) / TALL))
        low = min(max(feet, under + (TALL - 3) * small), floor - 2 * small)
        return feet + (low - feet) * self.slide, k + (small - k) * self.slide

    def choose(self, key):
        if key != self.current:
            self.current = key
            self.changed.emit(key)
        self.update()

    def step(self, by):
        keys = [k for k, _ in faces.KINDS]
        self.choose(keys[(keys.index(self.current) + by) % len(keys)])

    def mousePressEvent(self, event):
        n = self.spot_at(event.position())
        if n == -2 or n == -3:
            self.step(-1 if n == -2 else 1)
        elif n == -4:
            self.toggle()
        elif n >= 0:
            self.choose(faces.KINDS[n][0])
            self.toggle(False)

    def mouseMoveEvent(self, event):
        n = self.spot_at(event.position())
        if n != self.hot:
            self.hot = n
            self.setCursor(Qt.ArrowCursor if n == -1 else Qt.PointingHandCursor)
            self.setToolTip(faces.KINDS[n][1] if n >= 0 else {-2: "Прошлое лицо", -3: "Следующее лицо", -4: "Все лица"}.get(n, ""))
            self.update()

    def leaveEvent(self, _):
        self.hot = -1
        self.update()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Left, Qt.Key_Right):
            self.step(-1 if event.key() == Qt.Key_Left else 1)
        elif event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.toggle()
        elif event.key() == Qt.Key_Escape and self.opened:
            self.toggle(False)
        else:
            super().keyPressEvent(event)

    def focusOutEvent(self, _):
        self.toggle(False)

    def hideEvent(self, _):
        self.toggle(False)

    # --- рисунок ---
    def tile(self, key):
        """Голова героя с этим лицом. Рисуем один раз на открытие."""
        if key not in self.tiles:
            ratio = self.devicePixelRatioF()
            made = QPixmap(round(TILE * ratio), round(TILE * ratio))
            made.setDevicePixelRatio(ratio)
            made.fill(Qt.transparent)
            p = painter(made)
            clip = QPainterPath()
            clip.addRoundedRect(QRectF(0, 0, TILE, TILE), 12, 12)
            p.setClipPath(clip)
            k = TILE / 34
            x, y = self.spot()
            p.translate(TILE / 2, TILE / 2)
            p.scale(k, k)
            p.translate(-x, -y)
            worn = faces.chosen
            faces.use(key)
            try:
                self.draw(p, k * ratio)
            finally:
                faces.use(worn)
            p.end()
            self.tiles[key] = made
        return self.tiles[key]

    def paintEvent(self, _):
        p = painter(self)
        pill = self.pill()
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(pill.adjusted(.5, .5, -.5, -.5), HIGH / 2, HIGH / 2)
        for n, mid, way in ((-2, pill.left() + 17, -1), (-3, pill.right() - 17, 1)):
            p.setPen(QPen(QColor(T["ac" if self.hot == n else "mu"]), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            tip = QPointF(mid + 3 * way, HIGH / 2)
            p.drawLine(QPointF(mid - 2 * way, HIGH / 2 - 5), tip)
            p.drawLine(tip, QPointF(mid - 2 * way, HIGH / 2 + 5))
        ink = T["ac"] if self.opened or self.hot == -4 else T["fg"]
        art.sign(p, "face:" + self.current, QRectF(pill.left() + ARROW + 4, 9, 16, 16), ink, 2)
        text(p, QRectF(pill.left() + ARROW + 24, 0, WIDE - ARROW * 2 - 26, HIGH), dict(faces.KINDS)[self.current], 12, ink, 600, elide=True)
        if not self.opened:
            return
        wide, high = self.panel()
        box = QRectF((self.width() - wide) / 2, HIGH + GAP, wide, high)
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(box.adjusted(.5, .5, -.5, -.5), 18, 18)
        for n, (key, _) in enumerate(faces.KINDS):
            cell = self.cell(n)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            p.drawRoundedRect(cell, 12, 12)
            p.drawPixmap(QPoint(round(cell.x()), round(cell.y())), self.tile(key))
            if key == self.current or n == self.hot:
                p.setPen(QPen(QColor(T["ac" if key == self.current else "mu"]), 2))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(cell.adjusted(1, 1, -1, -1), 11, 11)
