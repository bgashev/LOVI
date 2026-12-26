"""«Перо»: значок программы бледнеет, а поверх него сам рисуется новый знак. И список, где знак можно сменить."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap, QPolygonF, QRadialGradient, QTransform
from PySide6.QtWidgets import QWidget

from ..hotkey.board import blend
from ..hotkey.panel import LEFT
from ..pace import tune
from ..studio import text
from ..toolparts import painter
from ..voiceparts import cool
from ..widgets import T, reduced_motion
from . import signs, wild

LONG, GAP, SWAP, CALM = 1.45, .12, .34, .035          # знак рисуется, сосед начинает позже, смена вида, её шаг
soft = lambda t: (t := max(0.0, min(1.0, t))) * t * (3 - 2 * t)
_lines = {}


def lines(key):
    """Знак ломаными: [(точки, длины нарастающим итогом)] и общая длина."""
    if key not in _lines:
        rows, big = [], QTransform.fromScale(8, 8)
        if key == "letter":
            from PySide6.QtGui import QPainterPath
            frame = QPainterPath()
            frame.addRoundedRect(QRectF(3.4, 3.4, 17.2, 17.2), 5, 5)
            paths = [frame]
        else:
            paths = signs.shapes(key)
        for path in paths:
            for poly in path.toSubpathPolygons(big):
                points, total, sums = [QPointF(q.x() / 8, q.y() / 8) for q in poly], 0.0, [0.0]
                for a, b in zip(points, points[1:]):
                    total += math.hypot(b.x() - a.x(), b.y() - a.y())
                    sums.append(total)
                if len(points) > 1:
                    rows.append((points, sums))
        _lines[key] = rows, sum(sums[-1] for _, sums in rows)
    return _lines[key]


def pen(p, box, key, look, colour, share):
    """Провести знак до доли share. Отдаёт место кончика пера."""
    rows, whole = lines(key)
    rest, tip = whole * share, None
    k = box.width() * (.60 if look == "tile" else .84) / 24
    p.save()
    p.translate(box.center())
    p.scale(k, k)
    p.translate(-12, -12)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(colour, .8 if key[0] == "s" else 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    for points, sums in rows:
        if rest <= 0:
            break
        if rest >= sums[-1]:
            p.drawPolyline(QPolygonF(points))
            tip = points[-1]
        else:
            n = next(i for i, s in enumerate(sums) if s > rest)
            part = (rest - sums[n - 1]) / (sums[n] - sums[n - 1])
            tip = points[n - 1] + (points[n] - points[n - 1]) * part
            p.drawPolyline(QPolygonF(points[:n] + [tip]))
        rest -= sums[-1]
    p.restore()
    return None if tip is None else box.center() + (tip - QPointF(12, 12)) * k


def shine(p, at, r, colour, much):
    fill = QRadialGradient(at, r)
    for stop, a in ((0, .95), (.35, .42), (1, 0)):
        c = QColor(colour)
        c.setAlphaF(a * max(0.0, min(1.0, much)))
        fill.setColorAt(stop, c)
    p.setPen(Qt.NoPen)
    p.setBrush(fill)
    p.drawEllipse(at, r, r)


class Turner:
    """Кто сейчас каким значком нарисован и кто как раз превращается."""

    def __init__(self):
        self.now, self.turns, self.free, self.born, self.frames = {}, {}, 0.0, time.monotonic(), {}

    def busy(self):
        return bool(self.turns)

    def look(self, album, item, kind, tag=""):
        """(картинка, None) или (картинка, превращение)."""
        key, want, clock = (item["id"], tag), (kind, item.get("sg", "")), time.monotonic()
        seen, pix = self.now.get(key), album.get(item, kind)
        if seen is None:
            if clock - self.born > 3 and isinstance(kind, tuple):             # новую программу сначала показываем как есть
                seen, first = (False, ""), album.get(item, False)
                if first is None:
                    return None, None
                self.now[key] = seen
            elif pix is None:
                return None, None
            else:
                self.now[key] = want
                return pix, None
        if seen != want and pix is not None:
            old = album.shown(item["id"], *seen)
            self.now[key] = want
            pair = isinstance(seen[0], tuple), isinstance(kind, tuple)
            if old is not None and not reduced_motion() and any(pair):
                how = "swap" if all(pair) or "same" in (want[1], seen[1]) else "draw" if pair[1] else "wipe"
                start = max(clock, self.free)
                self.free = start + (CALM if how == "swap" else GAP)
                sign = seen if how == "wipe" else want                     # какой из двух видов — нарисованный знак
                self.turns[key] = start, how, old, dict(item, sg=sign[1], own=album.tones.get(item["id"])), sign[0]
            else:
                self.turns.pop(key, None)
        elif seen != want:
            pix = album.shown(item["id"], *seen)
        turn = self.turns.get(key)
        if turn and clock - turn[0] > (SWAP if turn[1] == "swap" else LONG):
            del self.turns[key]
            self.frames.pop(key, None)
            turn = None
        return pix, turn

    def flat(self, album, item, kind, tag=""):
        """Для сцен: превращение готовой картинкой."""
        pix, turn = self.look(album, item, kind, tag)
        if turn is None or pix is None:
            return pix
        key, clock = (item["id"], tag), time.monotonic()
        was = self.frames.get(key)
        if was is None or clock - was[0] > .012:
            made = QPixmap(128, 128)
            made.fill(Qt.transparent)
            p = QPainter(made)
            p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
            paint(p, QRectF(0, 0, 128, 128), pix, turn, 1.0)
            p.end()
            was = self.frames[key] = clock, made
        return was[1]


def put(p, box, pix, share, ratio):
    if share > .004:
        p.save()
        p.setOpacity(p.opacity() * min(1.0, share))
        pix = wild.fit(pix, box.width() * ratio)
        p.drawPixmap(box, pix, QRectF(pix.rect()))
        p.restore()


def paint(p, box, pix, turn, ratio):
    """Один кадр превращения."""
    start, how, old, item, kind = turn
    t = time.monotonic() - start
    if t <= 0:
        return put(p, box, old, 1, ratio)
    if how == "swap":
        q = soft(t / SWAP)
        put(p, box, old, 1 - q, ratio)
        k = .86 + .14 * q
        w = box.width() * (1 - k) / 2
        return put(p, box.adjusted(w, w, -w, -w), pix, q, ratio)
    if how == "wipe":                                       # обратно: линия сматывается, картинка возвращается
        t, old, pix = LONG - t, pix, old
    _, look, ink, _ = kind
    key = None if item.get("sg") == "letter" else signs.find(item)
    fade, go = soft(t / .36), soft((t - .12) / 1.02)
    w = box.width() * .03 * fade
    put(p, box.adjusted(w, w, -w, -w), old, (1 - .80 * fade) * (1 - soft((t - .92) / .36)), ratio)
    own = item.get("own")
    colour = signs.tone(own, .66)
    done = soft((t - 1.02) / .30)
    if done < 1 and go > 0:
        line = QColor("#FFFFFF") if look == "tile" else colour if look == "own" else QColor(ink)
        p.save()
        p.setOpacity(p.opacity() * (1 - done))
        tip = pen(p, box, key or "letter", look, line, go)
        p.restore()
        if tip is not None and go < 1:
            much = min(1.0, go * 9) * min(1.0, (1 - go) * 9)
            shine(p, tip, box.width() * .30, colour, much)
            p.setBrush(QColor(255, 255, 255, round(255 * much)))
            p.drawEllipse(tip, box.width() * .035, box.width() * .035)
    put(p, box, pix, done, ratio)
    if .98 < t < LONG:                                     # знак готов: по нему проходит мягкая вспышка
        shine(p, box.center(), box.width() * .62, colour, .34 * math.sin((t - .98) / (LONG - .98) * math.pi))


class Signs(QWidget):
    """Программы дока: что было и что стало. Нажал — другой знак."""
    HIGH, MIN = 58, 210
    changed = Signal()

    def __init__(self, page):
        super().__init__()
        self.page, self.hot, self.turner = page, None, Turner()
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName("Знаки программ")
        self.timer = QTimer(self)
        tune(self.timer)
        self.timer.timeout.connect(self.live)

    def rows(self):
        return [i for i in self.page.dock.state["items"] if i["k"] != "gap"]

    def columns(self):
        return max(1, self.width() // self.MIN)

    def fit_(self):
        n = len(self.rows()) if self.page.dock.state["sign"] else 0
        high = -(-n // self.columns()) * (self.HIGH + 8)
        self.setVisible(bool(n))
        if n and self.height() != high:
            self.setFixedHeight(high)

    def resizeEvent(self, _):
        self.fit_()

    def showEvent(self, _):
        self.timer.start()

    def hideEvent(self, _):
        self.timer.stop()

    def live(self):
        if getattr(self.page, "gliding", None) is None and (self.turner.busy() or self.page.album.waits()):
            self.page.album.work()
            self.update()

    def cell(self, n):
        c = self.columns()
        w = (self.width() - (c - 1) * 8) / c
        return QRectF(n % c * (w + 8), n // c * (self.HIGH + 8) + 8, w, self.HIGH)

    def mouseMoveEvent(self, event):
        hot = next((n for n in range(len(self.rows())) if self.cell(n).contains(event.position())), None)
        if hot != self.hot:
            self.hot = hot
            self.setCursor(Qt.PointingHandCursor if hot is not None else Qt.ArrowCursor)
            self.update()

    def leaveEvent(self, _):
        self.hot = None
        self.update()

    def keyPressEvent(self, event):
        step, rows = {Qt.Key_Left: -1, Qt.Key_Right: 1, Qt.Key_Up: -self.columns(), Qt.Key_Down: self.columns()}.get(event.key()), self.rows()
        if step and rows:
            self.hot = max(0, min(len(rows) - 1, (self.hot if self.hot is not None else -step) + step))
            return self.update()
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space) and self.hot is not None and self.hot < len(rows):
            return self.page.dock.resign(rows[self.hot]["id"])
        super().keyPressEvent(event)

    def mousePressEvent(self, event):
        rows = self.rows()
        if event.button() == Qt.LeftButton and self.hot is not None and self.hot < len(rows):
            self.page.dock.resign(rows[self.hot]["id"])
            self.update()

    def paintEvent(self, event):
        p, state, album = painter(self), self.page.dock.state, self.page.album
        ratio, kind = self.devicePixelRatioF(), ("sign", state["sign"], "#FFFFFF", False)
        for n, item in enumerate(self.rows()):
            box = self.cell(n)
            if not state["sign"] or not box.intersects(QRectF(event.rect())):
                continue
            p.setPen(Qt.NoPen)
            p.setBrush(blend(cool(), T["fg"], .07 if self.hot == n else 0))
            p.drawRoundedRect(box, 18, 18)
            was = album.get(item, False)
            if was is not None:
                put(p, QRectF(box.left() + 12, box.center().y() - 13, 26, 26), was, 1, ratio)
            plate = QRectF(box.left() + 48, box.center().y() - 21, 42, 42)
            p.setBrush(QColor("#1B1922"))
            p.drawRoundedRect(plate, 13, 13)
            pix, turn = self.turner.look(album, item, kind)
            place = plate.adjusted(6, 6, -6, -6)
            if turn is not None and pix is not None:
                paint(p, place, pix, turn, ratio)
            elif pix is not None:
                put(p, place, pix, 1, ratio)
            left = box.left() + 100
            text(p, QRectF(left, box.top() + 10, box.right() - left - 10, 20), item["name"], 13, T["fg"], 600, align=LEFT, elide=True)
            text(p, QRectF(left, box.top() + 30, box.right() - left - 10, 17), "сменить знак" if self.hot == n else signs.source(item), 11.5, T["mu"], 500, align=LEFT, elide=True)
