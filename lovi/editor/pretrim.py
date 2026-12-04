"""«Выбрать кусок»: посмотреть файл и отметить начало и конец до того, как он попадёт на ленту."""
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QDialog, QHBoxLayout, QVBoxLayout, QWidget

from ..playlist import clock
from ..toolparts import painter
from ..widgets import T, button, label
from .keys import letter
from .model import FPS, LEAST, Project, q
from .playback import Engine
from .stage import Stage


class Range(QWidget):
    seek = Signal(float)

    def __init__(self, length):
        super().__init__()
        self.length, self.a, self.b, self.t, self.grab = length, 0.0, length, 0.0, None
        self.setFixedHeight(34)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Начало и конец куска")

    def x(self, t):
        return 10 + t / max(self.length, .001) * (self.width() - 20)

    def time(self, x):
        return q(min(max((x - 10) / max(self.width() - 20, 1), 0), 1) * self.length)

    def mousePressEvent(self, event):
        x = event.position().x()
        near = {name: abs(x - self.x(getattr(self, name))) for name in ("a", "b")}
        best = min(near, key=near.get)
        self.grab = best if near[best] <= 12 else "t"
        self.mouseMoveEvent(event)

    def mouseMoveEvent(self, event):
        if self.grab is None:
            return
        second = self.time(event.position().x())
        if self.grab == "a":
            self.a = max(0.0, min(second, q(self.b - LEAST)))
            second = self.a
        elif self.grab == "b":
            self.b = min(self.length, max(second, q(self.a + LEAST)))
            second = self.b
        self.t = second
        self.seek.emit(second)
        self.update()

    def mouseReleaseEvent(self, _):
        self.grab = None

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(QRectF(10, 12, self.width() - 20, 10), 5, 5)
        p.setBrush(QColor(T["ac"]))
        p.drawRect(QRectF(self.x(self.a), 12, self.x(self.b) - self.x(self.a), 10))
        for value in (self.a, self.b):
            p.drawRoundedRect(QRectF(self.x(value) - 5, 4, 10, 26), 5, 5)
        p.setBrush(QColor(T["fg"]))
        p.drawRect(QRectF(self.x(self.t) - 1, 6, 2, 22))


class PreTrim(QDialog):
    def __init__(self, parent, media, fmt):
        super().__init__(parent)
        self.setWindowTitle("Выбрать кусок: " + media.get("title", ""))
        self.resize(640, 520)
        self.setStyleSheet(f"QDialog {{ background: {T['card']}; }}")
        self.project = Project(fmt if media["kind"] == "audio" else "16:9"
                               if media.get("width", 1) >= media.get("height", 1) else "9:16")
        clip = self.project.add(media)
        self.length = clip.dur
        self.engine = Engine(self.project, self)
        self.stage = Stage(self.project, self.engine)
        self.bar = Range(self.length)
        self.note = label("", "muted")
        box = QVBoxLayout(self)
        box.setContentsMargins(18, 16, 18, 16)
        box.addWidget(label(media.get("title", ""), "head"))
        box.addWidget(self.stage, 1)
        box.addWidget(self.bar)
        row = QHBoxLayout()
        for text, name, slot in (("Играть / пауза", "soft", self.engine.toggle),
                                 ("Начало здесь · I", "soft", lambda: self.mark("a")),
                                 ("Конец здесь · O", "soft", lambda: self.mark("b"))):
            item = button(text, name, slot)
            item.setFocusPolicy(Qt.NoFocus)
            row.addWidget(item)
        row.addWidget(self.note, 1, Qt.AlignCenter)
        done = button("На ленту", "go", self.accept)
        done.setFocusPolicy(Qt.NoFocus)
        row.addWidget(done)
        box.addLayout(row)
        self.engine.redraw.connect(self.stage.update)
        self.engine.moved.connect(self.moved)
        self.stage.clicked.connect(self.engine.toggle)
        self.bar.seek.connect(self.scrub)
        self.setFocusPolicy(Qt.StrongFocus)
        self.engine.seek(0)
        self.tell()

    def scrub(self, second):
        self.engine.pause()
        self.engine.seek(second)
        self.tell()

    def moved(self, t):
        self.bar.t = t
        if self.engine.playing and t >= self.bar.b:
            self.engine.pause()
        self.bar.update()

    def mark(self, edge):
        t = q(self.engine.t)
        if edge == "a":
            self.bar.a = max(0.0, min(t, q(self.bar.b - LEAST)))
        else:
            self.bar.b = min(self.length, max(t, q(self.bar.a + LEAST)))
        self.bar.update()
        self.tell()

    def tell(self):
        a, b = self.bar.a, self.bar.b
        self.note.setText(f"{clock(a)} – {clock(b)} · {b - a:.1f} с")

    def cut(self):
        """(начало в файле, длина)."""
        return self.bar.a, q(self.bar.b - self.bar.a)

    def keyPressEvent(self, event):
        key = letter(event)
        if key in ("I", "O"):
            return self.mark("a" if key == "I" else "b")
        if key == "K" or event.key() == Qt.Key_Space:
            return self.engine.toggle()
        if event.key() in (Qt.Key_Left, Qt.Key_Right):
            step = 1.0 if event.modifiers() & Qt.ShiftModifier else 1 / FPS
            return self.scrub(self.engine.t + (step if event.key() == Qt.Key_Right else -step))
        super().keyPressEvent(event)

    def done(self, result):
        self.engine.close()  # отпускаем файл при любом способе закрытия
        super().done(result)
