"""Лента: линейка, три дорожки, головка, маркеры и магнит."""
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainterPath, QPen

from ..parts import font
from ..playlist import clock
from ..toolparts import painter
from ..widgets import T
from PySide6.QtWidgets import QWidget

from .model import FPS, TRACKS, q

LEFT, RULER, GAP = 66, 22, 6
NAMES = {"text": "Текст", "over": "Поверх", "main": "Видео", "sound": "Звук"}
HEIGHTS = {"text": 26, "over": 34, "main": 58, "sound": 42}
COLOURS = {"video": "#3F6F8F", "image": "#7A63C7", "audio": "#1F5B4B", "text": "#B4532F"}
EDGE = 8      # столько пикселей у края клипа тянут его длину
REACH = 9     # на таком расстоянии срабатывает магнит


class Timeline(QWidget):
    seek = Signal(float)
    picked = Signal(object)     # номер клипа или None
    edited = Signal()           # правка закончена: можно запоминать для отмены
    touched = Signal()          # клип двигают прямо сейчас
    dropped = Signal(object, str, float)  # материал, дорожка, секунда

    def __init__(self, project, art):
        """art(clip) -> (миниатюра или None, волна или None)."""
        super().__init__()
        self.project, self.art = project, art
        self.t, self.selected, self.magnet = 0.0, None, True
        self.zoom, self.offset = 60.0, 0.0   # пикселей на секунду и левый край в секундах
        self.drag, self.guide = None, None
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setMinimumHeight(RULER + sum(HEIGHTS.values()) + GAP * len(HEIGHTS) + 10)
        self.setMaximumHeight(RULER + sum(HEIGHTS.values()) * 3 + GAP * len(HEIGHTS) + 10)
        self.setAccessibleName("Лента монтажа")

    # --- пересчёт ---------------------------------------------------------------
    def x(self, t):
        return LEFT + (t - self.offset) * self.zoom

    def time(self, x):
        return max(0.0, self.offset + (x - LEFT) / self.zoom)

    def sizeHint(self):
        return QSize(800, self.minimumHeight())

    def lane(self, track):
        # лента растянута выше обычного: дорожки растут вместе с ней
        free = self.height() - RULER - GAP * len(HEIGHTS) - 10
        grow = max(1.0, free / sum(HEIGHTS.values()))
        top = RULER
        for name in TRACKS:
            if name == track:
                return QRectF(LEFT, top, self.width() - LEFT - 10, HEIGHTS[name] * grow)
            top += HEIGHTS[name] * grow + GAP

    def box(self, clip):
        lane = self.lane(clip.track)
        return QRectF(self.x(clip.start), lane.y(), max(3.0, clip.dur * self.zoom), lane.height())

    def track_at(self, y):
        return next((n for n in TRACKS if self.lane(n).y() - GAP / 2 <= y
                     <= self.lane(n).bottom() + GAP / 2), None)

    def clip_at(self, pos):
        return next((c for c in self.project.clips if self.box(c).contains(pos)), None)

    def fit(self):
        total = max(self.project.duration(), 10.0)
        self.zoom = max(2.0, min(240.0, (self.width() - LEFT - 40) / total))
        self.offset = 0.0
        self.update()

    def follow(self, t):
        """Во время воспроизведения лента листается за головкой."""
        self.t = t
        shown = (self.width() - LEFT - 10) / self.zoom
        if self.drag is None and not self.offset <= t <= self.offset + shown * .96:
            self.offset = max(0.0, t - shown * .08)
        self.update()

    def snapped(self, t, skip=None, tail=0.0, playhead=True):
        if not self.magnet:
            self.guide = None
            return q(max(0.0, t))
        value, point = self.project.snap(t, REACH / self.zoom, skip,
                                         self.t if playhead else None, tail)
        self.guide = point
        return value

    # --- мышь ------------------------------------------------------------------
    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        pos = event.position()
        clip = self.clip_at(pos)
        if pos.y() < RULER or not clip:
            if pos.x() < LEFT:
                return
            if pos.y() >= RULER and self.selected is not None:
                self.select(None)
            self.drag = ("head",)
            self.seek.emit(self.snapped(self.time(pos.x()), playhead=False))
            return
        self.select(clip.id)
        box = self.box(clip)
        near = min(EDGE, box.width() / 3)
        if pos.x() - box.left() <= near:
            self.drag = ("a", clip.id)
        elif box.right() - pos.x() <= near:
            self.drag = ("b", clip.id)
        else:
            self.drag = ("move", clip.id, self.time(pos.x()) - clip.start, pos.x(), False)

    def mouseMoveEvent(self, event):
        pos = event.position()
        if self.drag is None:
            clip = self.clip_at(pos)
            box = self.box(clip) if clip else None
            edge = box and min(pos.x() - box.left(), box.right() - pos.x()) <= min(EDGE, box.width() / 3)
            self.setCursor(Qt.SizeHorCursor if edge else Qt.OpenHandCursor if clip else Qt.ArrowCursor)
            return
        kind = self.drag[0]
        if kind == "head":
            self.seek.emit(self.snapped(self.time(pos.x()), playhead=False))
        elif kind in ("a", "b"):
            ident = self.drag[1]
            self.project.trim(ident, kind, self.snapped(self.time(pos.x()), ident))
            self.touched.emit()
        else:
            _, ident, hold, press, moving = self.drag
            if not moving and abs(pos.x() - press) < 4:
                return  # просто щелчок: клип не сдвигаем
            self.drag = ("move", ident, hold, press, True)
            clip = self.project.get(ident)
            start = self.snapped(self.time(pos.x()) - hold, ident, clip.dur)
            self.project.move(ident, start, self.track_at(pos.y()))
            self.touched.emit()
        self.update()

    def mouseReleaseEvent(self, _):
        if self.drag and self.drag[0] != "head":
            self.edited.emit()
        self.drag = self.guide = None
        self.update()

    def mouseDoubleClickEvent(self, event):
        if event.position().y() < RULER:
            self.fit()

    def wheelEvent(self, event):
        delta = event.angleDelta().y() or event.angleDelta().x()
        if event.modifiers() & Qt.ControlModifier:
            x = max(event.position().x(), LEFT)
            under = self.time(x)
            self.zoom = max(2.0, min(600.0, self.zoom * 1.0015 ** delta))
            self.offset = max(0.0, under - (x - LEFT) / self.zoom)
        else:
            self.offset = max(0.0, min(self.project.duration(),
                                       self.offset - delta / 2 / self.zoom))
        self.update()
        event.accept()

    def select(self, ident):
        self.selected = ident
        self.picked.emit(ident)
        self.update()

    # --- перетаскивание материала из списка ----------------------------------------
    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat("application/x-lovi-media"):
            event.acceptProposedAction()

    def dragMoveEvent(self, event):
        event.acceptProposedAction()

    def dropEvent(self, event):
        key = bytes(event.mimeData().data("application/x-lovi-media")).decode()
        pos = event.position()
        self.dropped.emit(key, self.track_at(pos.y()) or "", self.snapped(self.time(pos.x())))
        self.guide = None
        event.acceptProposedAction()

    # --- рисование -------------------------------------------------------------------
    def paintEvent(self, _):
        p = painter(self)
        p.setFont(font(11))
        for name in TRACKS:
            lane = self.lane(name)
            back = QColor(T["soft"])
            back.setAlphaF(.45)
            p.setPen(Qt.NoPen)
            p.setBrush(back)
            p.drawRoundedRect(lane, 9, 9)
            p.setPen(QColor(T["mu"]))
            p.drawText(QRectF(6, lane.y(), LEFT - 10, lane.height()), Qt.AlignVCenter, NAMES[name])
        p.save()
        p.setClipRect(QRectF(LEFT, 0, self.width() - LEFT - 10, self.height()))
        step = next((s for s in (.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600) if s * self.zoom >= 70), 900)
        mark = int(self.offset / step) * step
        p.setFont(font(10, False))
        while self.x(mark) < self.width():
            p.setPen(QColor(T["mu"]))
            text = clock(mark) if step >= 1 else f"{clock(mark)}.{int(mark * 10) % 10}"
            p.drawText(QPointF(self.x(mark) + 3, 13), text)
            p.setPen(QPen(QColor(T["line"]), 1))
            p.drawLine(QPointF(self.x(mark), 16), QPointF(self.x(mark), RULER - 2))
            mark += step
        for clip in self.project.clips:
            self.paint_clip(p, clip)
        for second, text in self.project.markers:
            x = self.x(second)
            p.setPen(QPen(QColor(T["ok"]), 1, Qt.DashLine))
            p.drawLine(QPointF(x, 10), QPointF(x, self.height() - 8))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ok"]))
            p.drawPolygon([QPointF(x - 5, 0), QPointF(x + 5, 0), QPointF(x + 5, 7),
                           QPointF(x, 12), QPointF(x - 5, 7)])
            if text:
                p.setPen(QColor(T["ok"]))
                p.drawText(QPointF(x + 8, 9), text[:24])
        if self.guide is not None:
            p.setPen(QPen(QColor(T["ac"]), 1.5, Qt.DotLine))
            p.drawLine(QPointF(self.x(self.guide), RULER - 6), QPointF(self.x(self.guide), self.height()))
        x = self.x(self.t)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        p.drawRect(QRectF(x - 1, 6, 2, self.height() - 12))
        p.drawRoundedRect(QRectF(x - 7, 2, 14, 14), 5, 5)
        p.restore()
        if not self.project.clips:
            p.setPen(QColor(T["mu"]))
            p.setFont(font(12, False))
            p.drawText(self.lane("main"), Qt.AlignCenter, "Перетащи сюда видео, фото или музыку")

    def paint_clip(self, p, clip):
        box = self.box(clip).adjusted(1, 0, -1, 0)
        if box.right() < LEFT or box.left() > self.width():
            return
        shape = QPainterPath()
        shape.addRoundedRect(box, 9, 9)
        p.save()
        p.setClipPath(shape, Qt.IntersectClip)
        p.fillRect(box, QColor(COLOURS[clip.kind]))
        thumb, wave = self.art(clip)
        if thumb is not None and not thumb.isNull() and clip.kind != "audio":
            wide = thumb.width() * box.height() / max(thumb.height(), 1)
            x = box.left()
            if x < LEFT:
                x += int((LEFT - x) / wide) * wide
            p.setOpacity(.55)
            while x < min(box.right(), self.width()):
                p.drawImage(QRectF(x, box.top(), wide - 2, box.height()), thumb)
                x += wide
            p.setOpacity(1)
        if wave:
            colour = QColor("#7FF0C8")
            colour.setAlphaF(.9 if clip.track == "sound" else .55)
            p.setPen(QPen(colour, 2))
            high = box.height() * (.7 if clip.track == "sound" else .32)
            x = max(box.left(), float(LEFT))
            while x < min(box.right(), self.width()):
                second = clip.src + (x - self.box(clip).left()) / self.zoom * clip.speed
                index = int(second * 20)
                level = wave[index] * min(clip.volume, 1.5) if 0 <= index < len(wave) else 0
                tall = max(1.0, min(1.0, level) * high)
                middle = box.center().y() if clip.track == "sound" else box.bottom() - high / 2 - 2
                p.drawLine(QPointF(x, middle - tall / 2), QPointF(x, middle + tall / 2))
                x += 4
        p.setFont(font(10))
        text = QRectF(max(box.left(), LEFT) + 8, box.top() + 3, box.width() - 14, 15)
        name = " ".join(clip.text.split()) if clip.kind == "text" else \
            "Картинка" if clip.kind == "image" else clip.name
        if clip.speed != 1:
            name = f"{clip.speed:g}× · {name}"
        p.setPen(QColor(0, 0, 0, 160))
        p.drawText(text.translated(0, 1), Qt.AlignLeft | Qt.AlignVCenter, name)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(text, Qt.AlignLeft | Qt.AlignVCenter, name)
        for share, side in ((clip.fade_in, box.left()), (-clip.fade_out, box.right())):
            if share:
                p.setPen(QPen(QColor("#FFFFFF"), 1.2))
                p.drawLine(QPointF(side, box.bottom()), QPointF(side + share * self.zoom, box.top()))
        p.restore()
        if clip.id == self.selected:
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["ac"]), 3))
            p.drawRoundedRect(box, 9, 9)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#FFFFFF"))
            for x in (box.left() + 3, box.right() - 6):
                p.drawRoundedRect(QRectF(x, box.center().y() - 8, 3, 16), 1.5, 1.5)
