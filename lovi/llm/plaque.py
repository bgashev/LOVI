"""Плашка в разговоре: чем сейчас занят инструмент и какие файлы получились."""
import os
import time

from PySide6.QtCore import QRectF, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QPainter, QPainterPath
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from . import chips, dots, lens, miniplayer, resultparts
from .scan import ScanView

class Field(QWidget):
    """Пока инструмент работает — та же сетка точек, что у картинок и звука."""

    def __init__(self):
        super().__init__()
        self.value = 0.0
        self.born = time.monotonic()
        self.setFixedHeight(104)
        self.clock = QTimer(self)
        self.clock.setInterval(16)   # 60 к/с; точный таймер: обычный на Windows ходит шагами по ~15 мс
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.timeout.connect(self.update)

    def showEvent(self, event):
        self.clock.start()
        super().showEvent(event)

    def hideEvent(self, event):
        self.clock.stop()
        super().hideEvent(event)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        dots.paint(p, QRectF(self.rect()), self.value, time.monotonic() - self.born)


class SizeBar(QWidget):
    """Полоса «из чего состоит»: цветные куски по видам файлов."""

    def __init__(self, kinds):
        super().__init__()
        self.kinds = kinds
        self.setFixedHeight(10)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        total = sum(k[2] for k in self.kinds) or 1
        full = QRectF(self.rect())
        clip = QPainterPath()
        clip.addRoundedRect(full, 5, 5)
        p.setClipPath(clip)
        x = 0.0
        for _, color, size, _ in self.kinds:
            w = full.width() * size / total
            p.fillRect(QRectF(x, 0, max(w - 1, 1), full.height()), QColor(color))
            x += w


def disk_card(data, open_tool=None):
    from ..disk import scan as disk
    box = QWidget()
    lay = QVBoxLayout(box)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(6)
    head = QLabel(f"{os.path.basename(data['path'].rstrip(chr(92) + '/')) or data['path']} · "
                  f"{disk.human(data['size'])}, {data['files']} файлов")
    head.setStyleSheet("font-weight: 600;")
    head.setToolTip(data["path"])
    lay.addWidget(head)
    if data["kinds"]:
        lay.addWidget(SizeBar(data["kinds"]))
    for name, color, size, count in data["kinds"]:
        row = QHBoxLayout()
        row.setSpacing(8)
        dot = QLabel("●")
        dot.setStyleSheet(f"color: {color};")
        row.addWidget(dot)
        row.addWidget(QLabel(name), 1)
        row.addWidget(QLabel(disk.human(size)))
        lay.addLayout(row)
    for title, items in (("Тяжёлые папки", data.get("folders", [])),
                         ("Тяжёлые файлы", data.get("big", []))):
        if not items:
            continue
        cap = QLabel(title)
        cap.setObjectName("muted")
        lay.addWidget(cap)
        for path, size in items:
            row = QHBoxLayout()
            row.setSpacing(8)
            name = QLabel()
            name.setText(name.fontMetrics().elidedText(os.path.basename(path), Qt.ElideMiddle, 250))
            name.setToolTip(path)
            row.addWidget(name, 1)
            row.addWidget(QLabel(disk.human(size)))
            row.addWidget(lens.Round("folder", "Показать в папке",
                                     lambda _=False, p=path: QDesktopServices.openUrl(
                                         QUrl.fromLocalFile(p if os.path.isdir(p) else os.path.dirname(p))),
                                     28, "glass"))
            lay.addLayout(row)
    if "dupes" in data:
        lay.addWidget(resultparts.Dupes(data["dupes"]))
    elif os.path.isdir(data.get("path", "")):
        lay.addWidget(resultparts.FindDupes(data["path"], lambda g: data.__setitem__("dupes", g)))
    if data.get("denied"):
        lay.addWidget(QLabel(f"Не пустили в {data['denied']} мест: цифры могут быть чуть меньше"))
    if open_tool:
        lay.addWidget(lens.Capsule("Открыть LOVI Память", open_tool, "soft", "open"))
    return box


class Files:
    """Готовые файлы под плашкой: строки с кнопками, «до и после», «Послушать», заметки."""

    icons = False   # True: вместо капсул с подписью — круглые кнопки со значками

    def files_setup(self, box, compare=None, listen=None, disk_open=None, in_player=None):
        self.disk_open = disk_open
        self.in_player = in_player   # открыть файл в окне «LOVI Плеер»: in_player(путь, мс)
        self.players = {}
        self.listen = listen     # окно «Послушать»: listen([пути])
        self.compare = compare   # открыть окно «до / после»: compare(до, после)
        self.rows = QVBoxLayout()
        self.rows.setSpacing(6)
        box.addLayout(self.rows)
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setTextInteractionFlags(Qt.TextSelectableByMouse)
        box.addWidget(self.note)

    def show_files(self, made, state, error=True):
        while self.rows.count():
            self.rows.takeAt(0).widget().deleteLater()
        qr = made.get("qr") if state == "done" else None
        if qr and os.path.isfile(qr.get("png", "")):
            self.rows.addWidget(resultparts.QrCard(qr))   # код карточкой вместо трёх строк с файлами
        for path in [] if qr and os.path.isfile(qr.get("png", "")) else made.get("files", []):
            self.rows.addWidget(self.row(path))
            if path in self.players and state == "done":
                self.rows.addWidget(self.players[path])
        pair = made.get("compare")
        if pair and self.compare and state == "done" and all(os.path.exists(p) for p in pair):
            self.rows.addWidget(lens.Capsule("До и после", lambda: self.compare(*pair), "soft",
                                             "open"), 0, Qt.AlignLeft)
        if made.get("disk") and state == "done":
            self.rows.addWidget(disk_card(made["disk"], self.disk_open))
        tracks = [p for p in made.get("listen", []) if os.path.exists(p)]
        if tracks and self.listen and state == "done":
            self.rows.addWidget(lens.Capsule("Послушать", lambda: self.listen(tracks), "soft",
                                             "play"), 0, Qt.AlignLeft)
        text = "\n".join([*made.get("notes", []), made.get("error", "") if error else ""]).strip()
        self.note.setText(text)
        self.note.setVisible(bool(text))

    def row(self, path):
        there = os.path.exists(path)
        widget = QWidget()
        row = QHBoxLayout(widget)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        row.addWidget(chips.Badge(path))
        name = QLabel()
        name.setText(name.fontMetrics().elidedText(os.path.basename(path), Qt.ElideMiddle,
                                                   210 if self.icons else 240))
        name.setToolTip(path)
        row.addWidget(name, 1)
        if there and miniplayer.kind(path):   # слушать и смотреть прямо здесь
            row.addWidget(lens.Round("play", miniplayer.verb(path), lambda: self.watch(path), 30, "glass")
                          if self.icons else
                          lens.Capsule(miniplayer.verb(path), lambda: self.watch(path), "ink", "play"))
        if there:
            if self.icons:
                row.addWidget(lens.Round("open", "Открыть", lambda: self.reveal(path), 30, "glass"))
            elif not miniplayer.kind(path):
                row.addWidget(lens.Capsule("Открыть", lambda: self.reveal(path), "ink", "open"))
            row.addWidget(lens.Round("folder", "Показать в папке",
                                     lambda: self.reveal(os.path.dirname(path)), 30, "glass"))
        else:
            gone = QLabel("удалён")
            gone.setObjectName("muted")
            row.addWidget(gone)
        return widget

    def watch(self, path):
        """Плеер раскрывается под плашкой; ещё раз нажали — сворачивается."""
        old = self.players.pop(path, None)
        if old is not None:
            old.hide()
            old.deleteLater()
            return
        player = miniplayer.MiniPlayer(path, self.in_player)
        self.players[path] = player
        self.show_made(self.last)
        player.toggle()

    def reveal(self, path):
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))


class Plaque(Files, QFrame):
    def __init__(self, made, compare=None, listen=None, disk_open=None, in_player=None):
        super().__init__()
        self.setFixedWidth(420)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(6)
        head = QHBoxLayout()
        head.setSpacing(8)
        self.mark = chips.State()
        self.title = QLabel()
        self.title.setStyleSheet("font-weight: 700;")
        self.state = QLabel()
        self.state.setObjectName("muted")
        head.addWidget(self.mark)
        head.addWidget(self.title)
        head.addStretch()
        head.addWidget(self.state)
        box.addLayout(head)
        self.line = Field()
        box.addWidget(self.line)
        self.scan = ScanView()
        box.addWidget(self.scan)
        self.files_setup(box, compare, listen, disk_open, in_player)
        self.show_made(made)

    def progress(self, share, caption="", made=None):
        if made:
            self.title.setText(made.get("title", ""))
        self.line.value = max(0.0, min(1.0, share))
        self.scan.set(self.line.value)
        self.line.update()
        text = f"{self.line.value * 100:.0f}%"
        self.state.setText(f"{caption.rstrip(' ·')} · {text}" if caption else text)

    def show_made(self, made):
        self.last = made
        state = made.get("state", "run")
        self.mark.set(state)
        self.title.setText(made.get("title", ""))
        scanning = state == "run" and bool(made.get("scan"))
        self.line.setVisible(state == "run" and not scanning)
        self.scan.setVisible(scanning)
        if state != "run":
            self.state.setText(made.get("time", "") if state == "done" else
                               "остановил" if state == "stop" else "не вышло")
        self.show_files(made, state)
