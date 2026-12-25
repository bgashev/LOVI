"""Детали Торрент по эталону: скорость, лимиты, пустой экран."""
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ..loader import card
from ..parts import font
from ..screenrec.keys import Key
from ..screenrec.tiles import icon as draw
from ..toolparts import paint_field, painter
from ..touchpad.page import Switch
from ..widgets import T, label
from .archive import weight
from .archive_parts import Go
from .sheet import Group
from .stage import Fader
from .torrent_list import spell

STEPS = [0, 64, 128, 256, 512, 1024, 2048, 3072, 5120, 10240, 20480, 51200]  # КБ/с; 0 — без лимита


class Speed(QWidget):
    """Карточка скорости: две крупные цифры и живой график справа.

    График отстаёт на один замер (секунду): новая точка заранее ждёт за правым краем, поэтому
    линия плывёт, а не прыгает. Слева она растворяется, справа кончается точкой «сейчас»."""
    EDGE = 14  # место справа под пульс точки

    def __init__(self, service):
        super().__init__()
        self.service = service
        self.setFixedHeight(100)
        self.seen, self.since, self.top = None, 0.0, 0.0
        self.clock = QTimer(self)
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.setInterval(16)
        self.clock.timeout.connect(self.update)
        service.updated.connect(self.wake)
        self.shown = [0.0, 0.0]

    def wake(self):
        """Ничего не качается и график уже ровный — не перерисовываем зря."""
        live = self.isVisible() and (any(self.service.down) or any(self.service.up))
        if live != self.clock.isActive():
            self.clock.start() if live else self.clock.stop()
            self.update()

    def showEvent(self, _):
        self.wake()

    def hideEvent(self, _):
        self.clock.stop()

    def shift(self):
        """Доля пути до следующего замера: 0 — только что пришёл, 1 — ждём новый."""
        now = time.monotonic()
        if self.service.down is not self.seen:
            self.seen, self.since = self.service.down, now
        return min(1.0, now - self.since)

    def paintEvent(self, _):
        p = painter(self)
        box = QRectF(self.rect()).adjusted(6, 3, -6, -9)
        card(p, box, 20)
        down, up = self.service.down, self.service.up
        wide = min(186.0, (box.width() - 16) / 2)
        for i, (mark, colour, value, word) in enumerate((
                ("arrow_down", T["ac"], down[-2], self.words()), ("up", T["ok"], up[-2], "отдача"))):
            self.shown[i] += (value - self.shown[i]) * .12      # цифра докатывается, а не прыгает
            value = value if abs(value - self.shown[i]) < 900 else self.shown[i]
            value = round(value)
            left = box.left() + 16 + i * wide
            spot = QPointF(left + 17, box.center().y())
            halo = QColor(colour)
            halo.setAlpha(40)
            p.setPen(Qt.NoPen)
            p.setBrush(halo)
            p.drawEllipse(spot, 17, 17)
            draw(p, mark, spot, colour, 18)
            p.setPen(QColor(T["fg"]))
            p.setFont(font(18))
            p.drawText(QRectF(left + 42, box.top() + 20, wide - 44, 26),
                       Qt.AlignLeft | Qt.AlignVCenter, f"{weight(value)}/с")
            p.setPen(QColor(T["mu"]))
            p.setFont(font(11, False))
            p.drawText(QRectF(left + 42, box.top() + 48, wide - 44, 16), Qt.AlignLeft, word)
        graph = box.adjusted(2 * wide + 20, 8, -10, -8)
        if graph.width() >= self.EDGE + 60:
            p.drawImage(graph.topLeft(), self.chart(graph.width(), graph.height()))

    def words(self):
        limit, left = self.service.engine.down_limit(), spell(self.service.left())
        if limit:
            return ("тихие часы, " if self.service.engine.quiet_now() else "лимит ") + limit_text(limit)
        return f"ещё {left} на всё" if left else "загрузка"

    def chart(self, width, height):
        ratio = self.devicePixelRatioF()
        image = QImage(round(width * ratio), round(height * ratio),
                       QImage.Format_ARGB32_Premultiplied)
        image.setDevicePixelRatio(ratio)
        image.fill(Qt.transparent)
        down, up = self.service.down, self.service.up
        want = max(100 * 1024, max(down), max(up)) * 1.08
        self.top = want if not self.top else self.top + (want - self.top) * .08  # масштаб без рывков
        plot = width - self.EDGE
        shift, step = self.shift(), plot / (len(down) - 2)

        def height_of(value):
            return height - 6 - (height - 12) * min(1.0, value / self.top)

        def now_at(values):
            """Высота кривой ровно у правого края (кривая та же, что у линии)."""
            low, high = 0.0, 1.0
            for _ in range(14):
                u = (low + high) / 2
                x = 1.5 * u * (1 - u) ** 2 + 1.5 * u * u * (1 - u) + u ** 3
                low, high = (u, high) if x < shift else (low, u)
            y0, y1 = height_of(values[-2]), height_of(values[-1])
            return y0 + (y1 - y0) * u * u * (3 - 2 * u)

        def line(values):
            path = QPainterPath()
            points = [((i - shift) * step, height_of(v)) for i, v in enumerate(values)]
            path.moveTo(*points[0])
            for (x0, y0), (x1, y1) in zip(points, points[1:]):
                middle = (x0 + x1) / 2
                path.cubicTo(middle, y0, middle, y1, x1, y1)
            return path

        p = QPainter(image)
        p.setRenderHint(QPainter.Antialiasing)
        p.setClipRect(QRectF(0, 0, plot, height))
        area = line(down)
        area.lineTo((len(down) - 1 - shift) * step, height)
        area.lineTo(-shift * step, height)
        fill = QLinearGradient(0, 0, 0, height)
        for stop, alpha in ((0, 80), (1, 0)):
            tint = QColor(T["ac"])
            tint.setAlpha(alpha)
            fill.setColorAt(stop, tint)
        p.fillPath(area, fill)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(T["ac"]), 2))
        p.drawPath(line(down))
        p.setPen(QPen(QColor(T["ok"]), 1.2))
        p.drawPath(line(up))
        p.setClipping(False)
        fade = QLinearGradient(0, 0, plot, 0)
        for stop, alpha in ((0, 0), (.2, 255), (1, 255)):
            fade.setColorAt(stop, QColor(0, 0, 0, alpha))
        p.setCompositionMode(QPainter.CompositionMode_DestinationIn)
        p.fillRect(QRectF(0, 0, width, height), fade)
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        self.paint_now(p, QPointF(plot, now_at(down)), QPointF(plot, now_at(up)))
        p.end()
        return image


    def paint_now(self, p, here, there):
        beat = (time.monotonic() / 1.6) % 1
        p.setPen(Qt.NoPen)
        halo = QColor(T["ac"])
        halo.setAlpha(int(110 * (1 - beat)))
        p.setBrush(halo)
        p.drawEllipse(here, 4 + 8 * beat, 4 + 8 * beat)
        p.setBrush(QColor(T["ok"]))
        p.drawEllipse(there, 2.5, 2.5)
        p.setBrush(QColor(T["ac"]))
        p.drawEllipse(here, 4.5, 4.5)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(here, 1.8, 1.8)


def limit_text(value):
    if not value:
        return "без лимита"
    return f"{value // 1024} МБ/с" if value >= 1024 and not value % 1024 else f"{value} КБ/с"


class Limits(QWidget):
    """Карточка «Скорость и раздача» над капсулой: ползунки «Стекло». Клик мимо закрывает."""
    WIDE = 340

    def __init__(self, parent, engine, folder, choose):
        super().__init__(parent)
        self.engine, self.folder_of = engine, folder
        self.setFocusPolicy(Qt.StrongFocus)
        self.box = QWidget(self)
        rows = QVBoxLayout(self.box)
        rows.setContentsMargins(18, 16, 18, 14)
        rows.setSpacing(10)
        self.faders = {}
        for name, title in (("down_limit", "Скачивание"), ("up_limit", "Раздача")):
            fader = Fader(title, 0, 1, 0, lambda _: "", lambda _: None)
            fader.valueChanged.connect(lambda i, name=name: self.engine.set(name, self.steps[name][i]))
            self.faders[name] = fader
            rows.addWidget(fader)
        self.steps = {}
        self.active = Fader("Качать одновременно", 1, 10, 3, lambda v: str(v), lambda v: self.engine.set("active", v))
        rows.addWidget(self.active)
        self.quiet = Switch("Тихие часы: качать медленнее")
        self.quiet.toggled.connect(self.turn_quiet)
        rows.addWidget(self.quiet)
        clock = lambda v: f"{v // 2:02d}:{v % 2 * 30:02d}"
        self.span = QWidget()
        line = QHBoxLayout(self.span)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(12)
        self.since = Fader("С", 0, 47, 18, clock, lambda v: self.engine.set("quiet_from", v))
        self.till = Fader("До", 0, 47, 36, clock, lambda v: self.engine.set("quiet_to", v))
        for fader in (self.since, self.till):
            line.addWidget(fader)
        rows.addWidget(self.span)
        self.calm = Fader("Скорость в это время", 0, len(STEPS) - 2, 3, lambda i: limit_text(STEPS[i + 1]), lambda i: self.engine.set("quiet_down", STEPS[i + 1]))
        rows.addWidget(self.calm)
        self.stop = Switch("Не раздавать после загрузки")
        self.stop.toggled.connect(lambda on: self.engine.set("stop_seeding", on))
        rows.addWidget(self.stop)
        line = QHBoxLayout()
        self.where = label("", "muted")
        self.where.setMinimumWidth(40)
        line.addWidget(self.where, 1)
        line.addWidget(Key("folder", "Папка для новых загрузок", lambda: (choose(), self.fill()),
                           wide=36, tall=36))
        rows.addLayout(line)
        for item, mark in ((self.faders["down_limit"], "arrow_down"), (self.faders["up_limit"], "up"), (self.active, "grid"), (self.quiet, "moon"),
                           (self.calm, "gauge"), (self.stop, "pause"), (self.since, "timer"), (self.till, "timer")):
            item.mark = mark
        self.hide()

    def turn_quiet(self, on):
        self.engine.set("quiet", on)
        self.span.setVisible(on)
        self.calm.setVisible(on)
        if self.isVisible():
            self.settle()

    def settle(self):
        """Высота по содержимому: тихие часы то есть, то нет."""
        self.box.layout().activate()
        high, x, anchor = self.box.sizeHint().height(), self.box.x(), self.anchor
        self.box.setGeometry(x, max(8, anchor.top() - high - 14), self.WIDE, high)
        self.update()

    def fill(self):
        config = self.engine.config
        for fader, value in ((self.active, config["active"]), (self.since, config["quiet_from"]), (self.till, config["quiet_to"]),
                             (self.calm, max(0, min(range(len(STEPS) - 1), key=lambda i: abs(STEPS[i + 1] - config["quiet_down"]))))):
            fader.blockSignals(True)
            fader.now = fader.home = value
            fader.blockSignals(False)
            fader.update()
        self.quiet.blockSignals(True)
        self.quiet.setChecked(bool(config["quiet"]))
        self.quiet.blockSignals(False)
        self.span.setVisible(bool(config["quiet"]))
        self.calm.setVisible(bool(config["quiet"]))
        for name, fader in self.faders.items():
            now = self.engine.config[name]
            steps = self.steps[name] = sorted(set(STEPS) | {now})
            fader.blockSignals(True)
            fader.low, fader.high = 0, len(steps) - 1
            fader.now = fader.home = steps.index(now)
            fader.show_ = lambda i, steps=steps: limit_text(steps[i])
            fader.blockSignals(False)
            fader.update()
        self.stop.blockSignals(True)
        self.stop.setChecked(bool(self.engine.config["stop_seeding"]))
        self.stop.blockSignals(False)
        folder = self.folder_of()
        self.where.setToolTip(folder)
        self.where.setText(self.where.fontMetrics().elidedText(folder, Qt.ElideMiddle, 250))

    def open(self, anchor):
        """anchor — прямоугольник кнопки в окне."""
        self.setGeometry(self.parentWidget().rect())
        self.anchor = anchor
        self.fill()
        self.box.layout().activate()
        high = self.box.sizeHint().height()
        x = max(10, min(anchor.center().x() - self.WIDE // 2, self.width() - self.WIDE - 10))
        self.box.setGeometry(x, max(8, anchor.top() - high - 14), self.WIDE, high)
        self.show()
        self.raise_()
        self.setFocus()

    def mousePressEvent(self, event):
        if not self.box.geometry().contains(event.position().toPoint()):
            self.hide()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            return self.hide()
        super().keyPressEvent(event)

    def paintEvent(self, _):
        p, box = painter(self), QRectF(self.box.geometry())
        p.setPen(Qt.NoPen)
        for grow, alpha in ((24, 3), (20, 4), (16, 5), (12, 7), (8, 9), (5, 11), (2, 13)):        # карточка стоит над списком того же цвета: нужна тень и кромка
            p.setBrush(QColor(0, 0, 0, alpha))
            p.drawRoundedRect(box.adjusted(-grow, -grow + 8, grow, grow + 8), 22 + grow, 22 + grow)
        card(p, box, 22)
        edge = QColor(T["fg"])
        edge.setAlpha(34)
        p.setPen(QPen(edge, 1.4))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(box.adjusted(.7, .7, -.7, -.7), 21.3, 21.3)


class Empty(QWidget):
    """Поле «Брось сюда» и две кнопки под ним."""

    def __init__(self, browse, magnet):
        super().__init__()
        self.keys = Group(Go("file", "Открыть .torrent", browse), Go("magnet", "Magnet", magnet, main=False))
        self.keys.setParent(self)

    def resizeEvent(self, _):
        self.keys.adjustSize()
        self.keys.move((self.width() - self.keys.width()) // 2, self.height() // 2 + 50)

    def paintEvent(self, _):
        paint_field(painter(self), self, "cut:magnet", "Брось сюда .torrent",
                    "или вставь magnet-ссылку: Ctrl+V", lift=30)
