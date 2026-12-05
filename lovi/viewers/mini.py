"""Мини-плеер: маленькое окошко поверх всех программ."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QKeySequence, QPainterPath, QShortcut
from PySide6.QtWidgets import QApplication, QHBoxLayout, QVBoxLayout, QWidget

from ..editor.controls import IconButton
from ..parts import font
from ..toolparts import painter
from .canvas import Canvas
from .stage import PlayButton

BACK, TEXT, MUTED = "#1B1918", "#F4F0E9", "#9B948B"


class Mini(QWidget):
    def __init__(self, viewer, video):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.viewer, self.video = viewer, video
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)
        self.setWindowTitle("LOVI Плеер")
        row = QHBoxLayout()
        row.setSpacing(0)
        self.canvas = None
        # кнопки всегда светлые: окошко тёмное в любой теме
        dark = lambda item: (item.setProperty("ink", TEXT), item)[1]
        back = dark(IconButton("track_back", "Назад", "P", lambda: viewer.step(-1), still=True))
        ahead = dark(IconButton("track_next", "Вперёд", "N", lambda: viewer.step(1), still=True))
        grow = dark(IconButton("full", "Большое окно", "Esc", viewer.leave_mini, still=True))
        self.play_button = PlayButton(viewer.toggle, 36)
        if video:
            self.setFixedSize(416, 282)
            box = QVBoxLayout(self)
            box.setContentsMargins(8, 8, 8, 6)
            self.canvas = Canvas()
            self.canvas.clicked.connect(viewer.toggle)
            self.canvas.double.connect(viewer.leave_mini)
            box.addWidget(self.canvas, 1)
            row.addStretch()
        else:
            self.setFixedSize(380, 80)
            box = QVBoxLayout(self)
            box.setContentsMargins(78, 0, 12, 0)
            row.addStretch()
        for item in (back, self.play_button, ahead, grow):
            row.addWidget(item)
        box.addLayout(row)
        QShortcut(QKeySequence("Escape"), self, activated=viewer.leave_mini)
        QShortcut(QKeySequence("Space"), self, activated=viewer.toggle)
        room = QApplication.primaryScreen().availableGeometry()
        self.move(room.right() - self.width() - 24, room.bottom() - self.height() - 24)

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(BACK))
        radius = 18 if self.video else self.height() / 2
        p.drawRoundedRect(QRectF(self.rect()), radius, radius)
        if self.video:
            return
        stage = self.viewer.stage
        art = QRectF(10, 10, 60, 60)
        if stage.cover is not None:
            shape = QPainterPath()
            shape.addEllipse(art)
            p.save()
            p.setClipPath(shape)
            p.drawImage(art, stage.cover)
            p.restore()
        room = self.width() - 78 - 190
        for text, face, colour, top in ((stage.title, font(11), TEXT, 20),
                                        (stage.line, font(10, False), MUTED, 41)):
            p.setFont(face)
            p.setPen(QColor(colour))
            p.drawText(QRectF(80, top, room, 19), Qt.AlignVCenter,
                       p.fontMetrics().elidedText(text, Qt.ElideRight, room))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.windowHandle():
            self.windowHandle().startSystemMove()

    def mouseDoubleClickEvent(self, _):
        self.viewer.leave_mini()

    def closeEvent(self, event):
        if self.viewer.mini is self:
            self.viewer.leave_mini()
        super().closeEvent(event)
