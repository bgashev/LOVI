"""Плашка в разговоре: чем сейчас занят инструмент и какие файлы получились."""
import os

from PySide6.QtCore import QRectF, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QPainter
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ..widgets import T, button

MARKS = {"run": "●", "done": "✓", "fail": "✕", "stop": "■"}


class Line(QWidget):
    """Тонкая полоска хода."""

    def __init__(self):
        super().__init__()
        self.value = 0.0
        self.setFixedHeight(3)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["line"]))
        p.drawRoundedRect(QRectF(self.rect()), 1.5, 1.5)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(QRectF(0, 0, self.width() * self.value, self.height()), 1.5, 1.5)


class Plaque(QFrame):
    def __init__(self, made):
        super().__init__()
        self.setFixedWidth(420)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(6)
        head = QHBoxLayout()
        head.setSpacing(8)
        self.mark = QLabel()
        self.title = QLabel()
        self.title.setStyleSheet("font-weight: 700;")
        self.state = QLabel()
        self.state.setObjectName("muted")
        head.addWidget(self.mark)
        head.addWidget(self.title)
        head.addStretch()
        head.addWidget(self.state)
        box.addLayout(head)
        self.line = Line()
        box.addWidget(self.line)
        self.rows = QVBoxLayout()
        self.rows.setSpacing(2)
        box.addLayout(self.rows)
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setTextInteractionFlags(Qt.TextSelectableByMouse)
        box.addWidget(self.note)
        self.show_made(made)

    def progress(self, share, caption=""):
        self.line.value = max(0.0, min(1.0, share))
        self.line.update()
        text = f"{self.line.value * 100:.0f}%"
        self.state.setText(f"{caption.rstrip(' ·')} · {text}" if caption else text)

    def show_made(self, made):
        state = made.get("state", "run")
        colour = {"done": "ok", "fail": "bad"}.get(state, "ac")
        self.mark.setText(MARKS.get(state, "●"))
        self.mark.setStyleSheet(f"color: {T[colour]}; font-weight: 800;")
        self.title.setText(made.get("title", ""))
        self.line.setVisible(state == "run")
        if state != "run":
            self.state.setText(made.get("time", "") if state == "done" else
                               "остановил" if state == "stop" else "не вышло")
        while self.rows.count():
            self.rows.takeAt(0).widget().deleteLater()
        for path in made.get("files", []):
            self.rows.addWidget(self.row(path))
        text = "\n".join([*made.get("notes", []), made.get("error", "")]).strip()
        self.note.setText(text)
        self.note.setVisible(bool(text))

    def row(self, path):
        there = os.path.exists(path)
        widget = QWidget()
        row = QHBoxLayout(widget)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        name = QLabel()
        name.setText(name.fontMetrics().elidedText(os.path.basename(path), Qt.ElideMiddle, 220))
        name.setToolTip(path)
        row.addWidget(name, 1)
        if there:
            row.addWidget(button("Открыть", "soft", lambda: self.reveal(path)))
            row.addWidget(button("Папка", "", lambda: self.reveal(os.path.dirname(path))))
        else:
            gone = QLabel("удалён")
            gone.setObjectName("muted")
            row.addWidget(gone)
        return widget

    def reveal(self, path):
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))
