"""Детали LOVI Торрент по эталону: скорость, лента загрузок, боковая карточка, лимиты, пустой экран."""
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QHBoxLayout, QTreeWidget, QVBoxLayout, QWidget)

from ..loader import card
from ..parts import font
from ..screenrec.keys import Key, ModeSwitch
from ..screenrec.tiles import icon as draw
from ..toolparts import painter
from ..touchpad.page import Switch
from ..typeface import DISPLAY
from ..widgets import T, label, tick
from .archive import weight
from .sheet import Face, Group, pill, scrollbar
from .stage import Fader

ROW = 84
BUSY = ("search", "meta", "wait", "check", "load")  # стадии, где полоса живая
STEPS = [0, 64, 128, 256, 512, 1024, 2048, 3072, 5120, 10240, 20480, 51200]  # КБ/с; 0 — без лимита
SEARCH = "#6D7BD8"


def eta(seconds):
    if seconds is None or seconds > 30 * 86400:
        return ""
    seconds = int(seconds)
    if seconds >= 86400:
        return f"ещё {seconds // 86400} д {seconds % 86400 // 3600} ч"
    if seconds >= 3600:
        return f"ещё {seconds // 3600} ч {seconds % 3600 // 60} мин"
    return f"ещё {seconds // 60} мин" if seconds >= 60 else f"ещё {seconds} с"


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
        self.clock.timeout.connect(self.update)

    def showEvent(self, _):
        self.clock.start(33)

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
        wide = min(170.0, (box.width() - 16) / 2)
        for i, (mark, colour, value, word) in enumerate((
                ("arrow_down", T["ac"], down[-2], "загрузка"), ("up", T["ok"], up[-2], "отдача"))):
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


class Rows(QWidget):
    """Лента загрузок: карточки рисуем сами, полоса прогресса идёт плавно."""
    picked = Signal(str)
    opened = Signal(str)
    menu = Signal(str, object)

    def __init__(self):
        super().__init__()
        self.items, self.current, self.shown = [], "", {}
        self.note = ""
        self.coming = ""  # строка, которую пока рисует «пыльца»
        self.setAccessibleName("Загрузки")
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.update)

    def animate(self):
        """Таймер крутится, только пока что-то происходит и список на экране."""
        wanted = self.isVisible() and any(i.stage in BUSY for i in self.items)
        if wanted and not self.clock.isActive():
            self.clock.start(40)
        elif not wanted:
            self.clock.stop()

    def showEvent(self, _):
        self.animate()

    def hideEvent(self, _):
        self.clock.stop()

    def set(self, items):
        self.items = items
        self.animate()
        self.setMinimumHeight(max(1, len(items) * ROW))
        self.update()

    def at(self, y):
        i = int(y // ROW)
        return self.items[i] if 0 <= i < len(self.items) else None

    def mousePressEvent(self, event):
        item = self.at(event.position().y())
        if item:
            self.current = item.key
            self.picked.emit(item.key)
            self.update()
            if event.button() == Qt.RightButton:
                self.menu.emit(item.key, event.globalPosition().toPoint())

    def mouseDoubleClickEvent(self, event):
        item = self.at(event.position().y())
        if item:
            self.opened.emit(item.key)

    def paintEvent(self, _):
        p = painter(self)
        if not self.items:
            p.setPen(QColor(T["mu"]))
            p.setFont(font(13, False))
            p.drawText(QRectF(0, 0, self.width(), 90), Qt.AlignCenter, self.note)
            return
        for number, item in enumerate(self.items):
            if item.key != self.coming:
                self.paint_row(p, item, QRectF(6, number * ROW + 3, self.width() - 12, ROW - 12))

    def paint_row(self, p, item, box):
        card(p, box, 20)
        if item.key == self.current:
            p.setPen(QPen(QColor(T["ac"]), 2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(box.adjusted(1, 1, -1, -1), 19, 19)
        idle = item.paused or item.queued
        mark = "pause" if idle else "check" if item.finished else \
            "probe" if item.stage in ("search", "meta") else "arrow_down"
        colour = T["bad"] if item.error else T["mu"] if idle else T["ok"] if item.finished else \
            SEARCH if mark == "probe" else T["ac"]
        tile = QRectF(box.left() + 14, box.center().y() - 20, 40, 40)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(colour))
        p.drawRoundedRect(tile, 13, 13)
        draw(p, mark, tile.center(), "#FFFFFF", 19)
        side = 112 if box.width() < 520 else 140
        left = box.left() + 66
        room = int(box.width() - side - 66 - 20)
        p.setPen(QColor(T["fg"]))
        p.setFont(font(13))
        p.drawText(QRectF(left, box.top() + 10, room, 20), Qt.AlignLeft | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(item.name, Qt.ElideMiddle, room))
        p.setFont(font(11, False))
        p.setPen(QColor(T["bad" if item.error else "mu"]))
        parts = [item.error or item.label]
        if item.stage in ("search", "meta", "wait", "check"):
            parts[0] += "." * (int(time.monotonic() * 2.5) % 4)
        if item.has_info:
            parts.append(f"{weight(item.done)} из {weight(item.size)}")
        if not (idle or item.stage in ("search", "check")):
            parts.append(f"пиры {item.peers}, сиды {item.seeds}")
        p.drawText(QRectF(left, box.top() + 31, room, 16), Qt.AlignLeft | Qt.AlignVCenter,
                   p.fontMetrics().elidedText("  ·  ".join(parts), Qt.ElideRight, room))
        shown = self.shown.get(item.key, item.progress)
        shown += (item.progress - shown) * .5
        self.shown[item.key] = shown
        track = QRectF(left, box.top() + 54, room, 6)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(track, 3, 3)
        p.setBrush(QColor(T["mu" if idle else "ok" if item.finished else "ac"]))
        filled = QRectF(track.left(), track.top(), max(6, track.width() * shown), 6)
        p.drawRoundedRect(filled, 3, 3)
        self.paint_stage(p, item.stage, track, filled)
        right = QRectF(box.right() - side - 14, box.top() + 9, side, 20)
        p.setPen(QColor(T["fg"]))
        p.setFont(font(15))
        p.drawText(right, Qt.AlignRight | Qt.AlignVCenter,
                   f"{item.progress * 100:.1f}%".replace(".", ","))
        if idle:
            return
        p.setPen(QColor(T["mu"]))
        p.setFont(font(11, False))
        p.drawText(right.translated(0, 22), Qt.AlignRight | Qt.AlignVCenter,
                   f"↑ {weight(item.up)}/с" if item.finished else f"↓ {weight(item.down)}/с")
        if not item.finished:
            p.drawText(right.translated(0, 38), Qt.AlignRight | Qt.AlignVCenter, eta(item.eta))

    def paint_stage(self, p, stage, track, filled):
        """Ищу — бегунок ходит туда-сюда; жду — полоса дышит; качаю — по скачанному бежит блик;
        проверяю — луч проходит всю дорожку слева направо."""
        if stage not in BUSY:
            return
        now = time.monotonic()
        glow = QColor(T["ac"])
        p.save()
        p.setPen(Qt.NoPen)
        high = track.height()
        if stage in ("search", "meta", "check"):
            share = (now * .6) % 1 if stage == "check" else 1 - abs((now * .8) % 2 - 1)
            wide = track.width() * .16
            left = track.left() + (track.width() - wide) * share
            fade = QLinearGradient(left, 0, left + wide, 0)
            for stop, alpha in ((0, 0), (.5, 255), (1, 0)):
                glow.setAlpha(alpha)
                fade.setColorAt(stop, glow)
            p.setBrush(fade)
            p.drawRoundedRect(QRectF(left, track.top(), wide, high), 3, 3)
        elif stage == "wait":
            glow.setAlpha(int(30 + 90 * (1 - abs((now * .9) % 2 - 1))))
            p.setBrush(glow)
            p.drawRoundedRect(track, 3, 3)
        else:
            clip = QPainterPath()
            clip.addRoundedRect(filled, 3, 3)
            p.setClipPath(clip)
            x = filled.left() - 70 + (now / 1.6 % 1) * (filled.width() + 70)
            light = QLinearGradient(x, 0, x + 70, 0)
            for stop, alpha in ((0, 0), (.5, 170), (1, 0)):
                light.setColorAt(stop, QColor(255, 255, 255, alpha))
            p.fillRect(QRectF(x, filled.top(), 70, high), light)
        p.restore()


class Side(QWidget):
    """Карточка выбранной загрузки: файлы, пиры, сведения и «по порядку»."""

    def __init__(self, close):
        super().__init__()
        box = QVBoxLayout(self)
        box.setContentsMargins(22, 14, 22, 18)
        box.setSpacing(10)
        head = QHBoxLayout()
        self.title = label("")
        self.title.setStyleSheet(f"font-family: '{DISPLAY}'; font-size: 15px; font-weight: 800;")
        self.title.setMinimumWidth(40)
        self.full = ""
        head.addWidget(self.title, 1)
        head.addWidget(Key("close", "Закрыть", close, wide=32, tall=32))
        box.addLayout(head)
        self.tab = ModeSwitch((("files", "Файлы"), ("peers", "Пиры"), ("info", "Сведения")),
                              marks=False, name="Подробности").fit(36)
        box.addWidget(self.tab, 0, Qt.AlignLeft)
        self.table = QTreeWidget()
        self.table.setRootIsDecorated(False)
        self.table.setHeaderHidden(True)
        self.table.setTextElideMode(Qt.ElideMiddle)
        self.table.setStyleSheet(
            f"QTreeWidget {{ background: transparent; color: {T['fg']}; border: none; "
            f"outline: none; font-size: 12px; }}"
            f"QTreeWidget::item {{ height: 30px; border-bottom: 1px solid {T['line']}; }}"
            f"QTreeWidget::item:selected {{ background: {T['soft']}; color: {T['fg']}; }}"
            f"QTreeWidget::indicator {{ width: 16px; height: 16px; border-radius: 5px; "
            f"border: 1px solid {T['line']}; background: {T['card']}; }}"
            f"QTreeWidget::indicator:checked {{ background: {T['ac']}; border-color: {T['ac']}; "
            f"image: url({tick()}); }}" + scrollbar())
        box.addWidget(self.table, 1)
        self.sequential = Switch("По порядку")
        self.sequential.setToolTip("Качать по порядку: можно смотреть, пока грузится")
        box.addWidget(self.sequential)

    def name(self, text):
        self.full = text
        self.title.setToolTip(text)
        self.title.setText(self.title.fontMetrics().elidedText(text, Qt.ElideMiddle,
                                                              max(60, self.width() - 96)))

    def resizeEvent(self, _):
        self.name(self.full)

    def paintEvent(self, _):
        p = painter(self)
        card(p, QRectF(self.rect()).adjusted(6, 3, -6, -9), 22)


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
        self.hide()

    def fill(self):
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
        self.fill()
        high = self.box.sizeHint().height()
        x = max(10, min(anchor.center().x() - self.WIDE // 2, self.width() - self.WIDE - 10))
        self.box.setGeometry(x, anchor.top() - high - 14, self.WIDE, high)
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
        p = painter(self)
        card(p, QRectF(self.box.geometry()), 22)


class Empty(QWidget):
    """Пустой экран: матовый магнит, подсказка и две кнопки на общей подложке."""

    def __init__(self, browse, magnet):
        super().__init__()
        box = QVBoxLayout(self)
        box.setSpacing(8)
        box.addStretch()
        self.face = Face("torrent", 128)
        box.addWidget(self.face, 0, Qt.AlignHCenter)
        for text, style in (("Брось сюда .torrent",
                             f"font-family: '{DISPLAY}'; font-size: 19px; font-weight: 800;"),
                            ("или вставь magnet-ссылку: Ctrl+V", f"color: {T['mu']};")):
            item = label(text)
            item.setStyleSheet(style)
            box.addWidget(item, 0, Qt.AlignHCenter)
        box.addWidget(Group(pill("Открыть .torrent", browse, "go"), pill("Magnet", magnet)),
                      0, Qt.AlignHCenter)
        box.addStretch()

    def enterEvent(self, _):
        self.face.hover = True
        self.face.update()

    def leaveEvent(self, _):
        self.face.hover = False
        self.face.update()

    def paintEvent(self, _):
        p = painter(self)
        pen = QPen(QColor(T["line"]), 2, Qt.DashLine)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(7, 3, -7, -9), 24, 24)
