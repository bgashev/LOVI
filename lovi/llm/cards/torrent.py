"""Загрузки торрента в разговоре: ход, скорость, пауза, выбор файлов, magnet."""
import os

from PySide6.QtCore import QPointF, QRectF, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QLineEdit, QVBoxLayout, QWidget

from ...voiceparts import cool
from ...widgets import T
from .. import lens
from . import kit

CELLS = 40
MEDIA = (".mp4", ".mkv", ".avi", ".mov", ".webm", ".mp3", ".flac", ".m4a", ".wav")


def human(size):
    from ...disk.scan import human as words
    return words(size)


class Progress(QWidget):
    """Ход загрузки клетками; клетка на стыке мерцает, пока идёт приём."""

    def __init__(self):
        super().__init__()
        self.share, self.live, self.tick = 0.0, False, 0
        self.setFixedHeight(10)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        step = self.width() / CELLS
        done = int(self.share * CELLS + 1e-6)
        for i in range(CELLS):
            colour = QColor(T["fg"]) if i < done else cool()
            if i == done and self.live:
                colour = QColor(T["ac"])
                colour.setAlphaF(1.0 if self.tick % 2 else .45)
            p.setBrush(colour)
            p.drawRoundedRect(QRectF(i * step, 0, step - 2, 10), 2.5, 2.5)


class Graph(QWidget):
    def __init__(self):
        super().__init__()
        self.values = []
        self.setFixedHeight(34)

    def paintEvent(self, _):
        if len(self.values) < 2:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        top = max(max(self.values), 1)
        step = self.width() / (len(self.values) - 1)
        line = QPainterPath()
        for i, value in enumerate(self.values):
            point = QPointF(i * step, self.height() - 2 - value / top * (self.height() - 6))
            line.lineTo(point) if i else line.moveTo(point)
        under = QPainterPath(line)
        under.lineTo(self.width(), self.height())
        under.lineTo(0, self.height())
        tint = QColor(T["ac"])
        tint.setAlpha(30)
        p.fillPath(under, tint)
        p.setPen(QPen(QColor(T["ac"]), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(line)


class FileRow(QAbstractButton):
    def __init__(self, name, size, wanted, slot):
        super().__init__()
        self.name, self.size_text = name, human(size)
        self.setCheckable(True)
        self.setChecked(wanted)
        self.setFixedHeight(28)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(name)
        self.toggled.connect(slot)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        ring = QRectF(4, 5, 18, 18)
        if self.isChecked():
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["fg"]))
            p.drawEllipse(ring)
            lens.draw(p, "check", ring.center(), 12, T["bg"], 2.4)
        else:
            p.setPen(QPen(QColor(T["mu"]), 1.5))
            p.drawEllipse(ring)
        p.setFont(lens.font(12, False))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(30, 0, self.width() - 110, 28), Qt.AlignVCenter,
                   p.fontMetrics().elidedText(self.name, Qt.ElideMiddle, self.width() - 110))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(self.width() - 80, 0, 76, 28), Qt.AlignVCenter | Qt.AlignRight, self.size_text)


class TorrentCard(kit.Card):
    def __init__(self, made, page, fresh):
        super().__init__("magnet", "LOVI Торрент")
        self.made, self.page = made, page
        self.host = page.box.host
        self.service = self.host.start_torrents()
        self.key, self.history, self.rows = made.get("key", ""), [], []
        self.pause_key = kit.Glyph("pause", "Пауза", self.pause)
        self.turn_key = kit.Glyph("next", "Следующая загрузка", self.other)
        self.actions(self.turn_key, self.pause_key,
                     kit.Glyph("folder", "Показать в папке", self.folder),
                     kit.Glyph("open", "Открыть LOVI Торрент", self.window_))
        self.percent = kit.Elide("", 19, True, head=True)
        self.percent.setFixedWidth(64)
        self.status = kit.Elide("", 12, muted=True)
        self.speed = kit.Elide("", 12)
        self.speed.setFixedWidth(190)
        row = self.row(self.percent)
        row.addWidget(self.status, 1)
        row.addWidget(self.speed)
        self.progress, self.graph = Progress(), Graph()
        self.body.addWidget(self.progress)
        self.body.addWidget(self.graph)
        self.files_key = lens.Capsule("Файлы", self.toggle_files, "bare", "list")
        self.add_key = lens.Capsule("Добавить", self.toggle_add, "bare", "magnet")
        self.watch_key = lens.Capsule("Смотреть, пока качается", self.watch, "ink", "play")
        self.row(kit.Group(self.files_key, self.add_key), None, self.watch_key)
        self.list = QWidget()
        box = QVBoxLayout(self.list)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        self.list.hide()
        self.body.addWidget(self.list)
        self.field = QLineEdit()
        self.field.setPlaceholderText("Вставь magnet-ссылку и нажми Enter")
        self.field.setStyleSheet(f"QLineEdit {{ background: {cool().name()}; border: none; border-radius: 18px; "
                                 f"padding: 0 14px; color: {T['fg']}; }}")
        self.field.setFixedHeight(36)
        self.field.returnPressed.connect(self.add)
        self.field.hide()
        self.body.addWidget(self.field)
        if self.service is None:
            self.status.put("Торрент-модуль не загрузился")
            for key in (self.files_key, self.add_key, self.watch_key, self.pause_key):
                key.setEnabled(False)
            self.turn_key.hide()
        else:
            self.service.updated.connect(self.refresh)
            self.service.refresh()
            self.refresh()

    def items(self):
        return self.service.items if self.service else []

    def item(self):
        found = self.items()
        for item in found:
            if item.key == self.key:
                return item
        if found:
            self.key = self.made["key"] = found[0].key
            return found[0]
        return None

    def refresh(self):
        item = self.item()
        self.turn_key.setVisible(len(self.items()) > 1)
        for key in (self.pause_key, self.files_key, self.watch_key):
            key.setEnabled(item is not None)
        self.progress.tick += 1
        if item is None:
            self.title.put("Загрузок нет")
            self.sub.put("добавь magnet-ссылку")
            self.percent.put("")
            self.status.put("")
            self.speed.put("")
            self.progress.share, self.progress.live, self.graph.values = 0.0, False, []
        else:
            self.title.put(item.name)
            count = len(self.items())
            self.sub.put((human(item.size) if item.size else "жду список файлов")
                         + (f" · загрузок: {count}" if count > 1 else ""))
            self.percent.put(f"{int(item.progress * 100)}%")
            left = f" · осталось {kit.mmss(item.eta)}" if item.eta else ""
            self.status.put(item.label + left)
            self.speed.put(f"↓ {human(item.down)}/с   ↑ {human(item.up)}/с")
            self.progress.share = item.progress
            self.progress.live = bool(item.down) and not item.finished and not item.paused
            self.history = (self.history + [item.down])[-60:]
            self.graph.values = self.history
            self.pause_key.set("play" if item.paused else "pause")
            self.pause_key.setToolTip("Продолжить" if item.paused else "Пауза")
        self.progress.update()
        self.graph.update()

    def pause(self):
        item = self.item()
        if item:
            engine = self.service.engine
            engine.resume(item.key) if item.paused else engine.pause(item.key)
            self.service.refresh()
            self.refresh()

    def other(self):
        keys = [i.key for i in self.items()]
        if keys:
            self.key = self.made["key"] = keys[(keys.index(self.key) + 1) % len(keys)] \
                if self.key in keys else keys[0]
            self.history = []
            if not self.list.isHidden():
                self.fill_files()
            self.refresh()

    def folder(self):
        item = self.item()
        path = item.folder if item else (self.service.save_folder() if self.service else "")
        if os.path.isdir(path):
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    def window_(self):
        from ...viewers import open_viewer
        open_viewer(self.host, "torrent")

    def toggle_files(self):
        show = self.list.isHidden()
        if show:
            self.fill_files()
        self.list.setVisible(show)
        self.updateGeometry()

    def fill_files(self):
        box = self.list.layout()
        while box.count():
            box.takeAt(0).widget().deleteLater()
        item = self.item()
        files = self.service.engine.files(item.key) if item else []
        for index, (path, size, done, wanted) in enumerate(files[:8]):
            box.addWidget(FileRow(os.path.basename(path), size, wanted,
                                  lambda on, i=index, k=item.key: self.service.engine.want(k, i, on)))
        if len(files) > 8 or not files:
            note = kit.Elide(f"Ещё файлов: {len(files) - 8}. Все — в LOVI Торрент" if files
                             else "Список файлов ещё не пришёл", 11, muted=True)
            box.addWidget(note)

    def toggle_add(self):
        self.field.setVisible(self.field.isHidden())
        if not self.field.isHidden():
            self.field.setFocus()
        self.updateGeometry()

    def add(self):
        link = self.field.text().strip()
        if not link.startswith("magnet:") and not (link.endswith(".torrent") and os.path.isfile(link)):
            self.field.clear()
            self.field.setPlaceholderText("Это не magnet-ссылка и не .torrent")
            return
        from ...viewers import open_viewer
        self.field.clear()
        self.field.hide()
        open_viewer(self.host, "torrent", link)   # там выбирают файлы и папку

    def watch(self):
        item = self.item()
        if not item:
            return
        engine = self.service.engine
        media = [(size, path, done) for path, size, done, wanted in engine.files(item.key)
                 if wanted and path.lower().endswith(MEDIA)]
        if not media:
            return self.status.put("Нечего смотреть: нет видео или музыки")
        engine.set_sequential(item.key, True)
        size, path, done = max(media)
        full = os.path.join(item.folder, path)
        if not os.path.isfile(full) or done < min(size, 8 * 1024 * 1024):
            return self.status.put("Качаю по порядку: нажми ещё раз через минуту")
        from ...viewers import open_viewer
        open_viewer(self.host, "player", full)
