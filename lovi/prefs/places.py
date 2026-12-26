"""«Папка»: где лежит скачанное и нейросети, переезд на другой диск и сколько места осталось."""
import shutil
import threading

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath
from PySide6.QtWidgets import QAbstractButton, QWidget

from .. import movemodels, voiceparts
from ..convert import Failed
from ..pdfmaker import Cancelled
from ..studio import text
from ..toolparts import blend
from ..widgets import T
from .kit import draw_icon, line, twins
from .modelrows import size_text

LEFT, RIGHT = Qt.AlignLeft | Qt.AlignVCenter, Qt.AlignRight | Qt.AlignVCenter
HIGH, ICON = 76, 40


class Way:
    """Путь строки: полный — для дела, сокращённый посередине — для глаз."""

    def __init__(self, row, full):
        self.row, self.full = row, str(full)

    def set(self, full):
        self.full = str(full)
        self.row.setAccessibleDescription(self.full)
        self.row.update()


class Eye(QAbstractButton):
    """Круглая кнопка «Открыть папку»."""

    def __init__(self, slot):
        super().__init__()
        self.setFixedSize(38, 38)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName("Открыть папку")
        self.setToolTip("Открыть папку")
        self.clicked.connect(lambda _=False: slot())

    def enterEvent(self, _):
        self.update()

    leaveEvent = enterEvent

    def paintEvent(self, _):
        from ..account import half
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawEllipse(QRectF(self.rect()))
        half.sign(p, "open", QRectF(10, 10, 18, 18), QColor(T["ac" if self.underMouse() or self.hasFocus() else "fg"]))


class PlaceRow(QWidget):
    """Одна папка: значок, имя с весом, путь и две кнопки. Во время переезда под путём растёт полоса."""
    moved = Signal(str)                    # новый адрес, всё уже там
    _step, _end = Signal(float, float), Signal(str, str)

    def __init__(self, icon, name, path, show, change, top=True):
        super().__init__()
        self.icon, self.name, self.top, self.weight, self.trouble = icon, name, top, "", ""
        self.path = Way(self, path)
        self.share, self.words, self.stop = 0.0, "", None      # stop — событие «отмена», пока идёт переезд
        self.setFixedHeight(HIGH)
        self.open, self.change = Eye(show), twins(("folder", "Сменить", change))[0]
        self.change.setFixedHeight(38)
        self.cancel = twins(("", "Отмена", self.halt))[0]
        self.cancel.setFixedHeight(38)
        for item in (self.open, self.change, self.cancel):
            item.setParent(self)
        self.cancel.hide()
        self._step.connect(self.step)
        self._end.connect(self.finish)

    def resizeEvent(self, _):
        y, w = (HIGH - 38) // 2, self.width()
        self.change.move(w - self.change.width(), y)
        self.cancel.move(w - self.cancel.width(), y)
        self.open.move(self.change.x() - 8 - self.open.width(), y)

    def say(self, weight=None, trouble=None):
        self.weight = self.weight if weight is None else weight
        self.trouble = self.trouble if trouble is None else trouble
        self.update()

    # --- переезд ---
    @property
    def moving(self):
        return self.stop is not None

    def carry(self, target, settle, items=None):
        """Перевезти содержимое в target; окно в это время живёт как обычно."""
        self.stop, self.share, self.words, self.trouble = threading.Event(), 0.0, "Считаю, сколько везти", ""
        self.sync()
        source, stop = self.path.full, self.stop

        def tell(done, total):
            self._step.emit(float(done), float(total))

        def work():
            try:
                movemodels.move(source, target, settle, items, tell, stop.is_set)
                self._end.emit(str(target), "")
            except Cancelled:
                self._end.emit("", "")
            except Failed as error:
                self._end.emit("", str(error))
            except Exception as error:
                self._end.emit("", "не получилось перенести: " + str(error)[:80])
        threading.Thread(target=work, daemon=True).start()

    def halt(self):
        if self.stop:
            self.stop.set()
            self.words = "Возвращаю как было"
            self.update()

    def step(self, done, total):
        if self.stop and not self.stop.is_set():
            self.share = min(1.0, done / total)
            self.words = f"Переношу {size_text(done)} из {size_text(total)}"
            self.update()

    def finish(self, target, trouble):
        self.stop = None
        self.trouble = trouble[:1].upper() + trouble[1:]
        if target:
            self.path.set(target)
        self.sync()
        if target:
            self.moved.emit(target)

    def sync(self):
        for item, on in ((self.open, not self.moving), (self.change, not self.moving), (self.cancel, self.moving)):
            item.setVisible(on)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        if self.top:
            p.fillRect(ICON + 14, 0, self.width() - ICON - 14, 1, line())
        mid, x = HIGH / 2, ICON + 14
        p.setPen(Qt.NoPen)
        p.setBrush(voiceparts.fill())
        p.drawRoundedRect(QRectF(0, mid - ICON / 2, ICON, ICON), 13, 13)
        draw_icon(p, self.icon, 10.5, mid - 9.5, 19, "ac" if self.moving else "fg")
        room = (self.cancel.x() if self.moving else self.open.x()) - 16 - x
        from PySide6.QtGui import QFontMetricsF

        from ..studio import face
        text(p, QRectF(x, mid - 22, room, 21), self.name, 14.5, T["fg"], 700, align=LEFT, elide=True)
        name = QFontMetricsF(face(14.5, 700)).horizontalAdvance(self.name)
        if self.weight and name + 70 < room:
            text(p, QRectF(x + name + 10, mid - 21.5, room - name - 10, 21), self.weight, 12.5, T["mu"], 600, align=LEFT, elide=True)
        if self.moving:
            bar = QRectF(x, mid + 19, room, 4)
            text(p, QRectF(x, mid - 2, room, 18), self.words, 12.5, T["ac"], 600, align=LEFT, elide=True)
            p.setPen(Qt.NoPen)
            p.setBrush(voiceparts.fill())
            p.drawRoundedRect(bar, 2, 2)
            p.setBrush(QColor(T["ac"]))
            p.drawRoundedRect(QRectF(bar.x(), bar.y(), max(4, bar.width() * self.share), 4), 2, 2)
        elif self.trouble:
            text(p, QRectF(x, mid + 1, room, 18), self.trouble, 12.5, T["bad"], 600, align=LEFT, elide=True)
        else:
            low = face(12.5, 500)
            shown = QFontMetricsF(low).elidedText(self.path.full, Qt.ElideMiddle, room)
            text(p, QRectF(x, mid + 1, room, 18), shown, 12.5, T["mu"], 500, align=LEFT)


class Drives(QWidget):
    """Диски, на которых всё это лежит: занято другим, занято LOVI, свободно."""

    def __init__(self):
        super().__init__()
        self.rows = []
        self.setFixedHeight(8)

    def put(self, places):
        """places: [(путь, сколько там нашего)]."""
        found = {}
        for path, ours in places:
            try:
                key = movemodels.drive(path)
                if key not in found:
                    spot = path
                    from pathlib import Path
                    spot = Path(spot)
                    while not spot.exists() and spot != spot.parent:
                        spot = spot.parent
                    use = shutil.disk_usage(spot)
                    found[key] = [f"Диск {key}" if key.endswith(":") else "Диск", use.total, use.free, 0]
                found[key][3] += ours
            except OSError:
                continue
        self.rows = list(found.values())
        self.setFixedHeight(max(8, len(self.rows) * 58 + 2))
        self.setAccessibleName(". ".join(f"{name}: свободно {size_text(free)}" for name, _, free, _ in self.rows))
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        w = self.width()
        for n, (name, total, free, ours) in enumerate(self.rows):
            y = n * 58
            text(p, QRectF(0, y + 4, w / 2, 22), name, 14, T["fg"], 700, align=LEFT)
            text(p, QRectF(w / 2, y + 4, w / 2, 22), f"{size_text(free)} свободно из {size_text(total)}", 12.5, T["mu"], 600, align=RIGHT)
            bar = QRectF(0, y + 32, w, 8)
            path = QPainterPath()
            path.addRoundedRect(bar, 4, 4)
            p.fillPath(path, voiceparts.fill())
            p.save()
            p.setClipPath(path, Qt.IntersectClip)
            used = w * (total - free) / max(1, total)
            own = min(used, max(4.0 if ours else 0, w * ours / max(1, total)))
            p.fillRect(QRectF(own, bar.y(), max(0, used - own), 8), blend(T["card"], T["fg"], .30))
            if own:
                p.fillRect(QRectF(0, bar.y(), own, 8), QColor(T["ac"]))
                p.fillRect(QRectF(own, bar.y(), 2, 8), QColor(T["card"]))
            p.restore()
