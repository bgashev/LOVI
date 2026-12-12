"""Дополнения плашки результата: карточка QR-кода и список дубликатов с удалением в корзину.
Вид тот же, что у «B · Линза»: стекло, свечение акцента, значки на кнопках."""
import os
import threading

from PySide6.QtCore import QFile, QRectF, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QImage, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QAbstractButton, QApplication, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ..disk import scan as disk
from ..widgets import T
from . import glasscard, lens, sure


def _open(path):
    QDesktopServices.openUrl(QUrl.fromLocalFile(path))


class QrPreview(QWidget):
    """Код на белой карточке: так он читается камерой и в тёмной теме."""

    def __init__(self, path):
        super().__init__()
        self.picture = QPixmap(path)
        self.setFixedSize(132, 132)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("white"))
        p.drawRoundedRect(QRectF(self.rect()), 18, 18)
        if not self.picture.isNull():
            fit = self.picture.size().scaled(116, 116, Qt.KeepAspectRatio)
            p.drawPixmap(QRectF((132 - fit.width()) / 2, (132 - fit.height()) / 2, fit.width(),
                                fit.height()), self.picture, QRectF(self.picture.rect()))
        p.end()


class QrCard(QWidget):
    """made["qr"]: {"png", "svg", "pdf", "good"} — пути и хватает ли контраста камере."""

    def __init__(self, data):
        super().__init__()
        self.data = data
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 14, 14, 14)
        row.setSpacing(14)
        row.addWidget(QrPreview(data.get("png", "")), 0, Qt.AlignTop)
        side = QVBoxLayout()
        side.setSpacing(8)
        head = QLabel("QR-код готов")
        head.setStyleSheet(f"color: {T['fg']}; font-weight: 700; font-size: 15px;")
        side.addWidget(head)
        good = data.get("good", True)
        note = QLabel("✓ Контраст для камеры в норме" if good else "! Светлый цвет: проверь камерой")
        note.setStyleSheet(f"color: {T['mu']}; font-size: 12px;")
        side.addWidget(note)
        formats = QHBoxLayout()
        formats.setSpacing(6)
        for key in ("png", "svg", "pdf"):
            path = data.get(key, "")
            if os.path.isfile(path):
                formats.addWidget(lens.Capsule(key.upper(), lambda p=path: _open(p), "", "open", 28))
        formats.addStretch()
        side.addLayout(formats)
        tools = QHBoxLayout()
        tools.setSpacing(6)
        tools.addWidget(lens.Capsule("Копировать", self.copy, "ink", "copy", 30))
        if os.path.isfile(data.get("png", "")):
            tools.addWidget(lens.Round("folder", "Показать в папке",
                                       lambda: _open(os.path.dirname(data["png"])), 30, "glass"))
        tools.addStretch()
        side.addLayout(tools)
        side.addStretch()
        row.addLayout(side, 1)

    def copy(self):
        picture = QImage(self.data.get("png", ""))
        if not picture.isNull():
            QApplication.clipboard().setImage(picture)

    def paintEvent(self, _):
        p = QPainter(self)
        glasscard.frame(p, QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 22)
        p.end()


class Tick(QAbstractButton):
    """Круглая отметка: залита акцентом, когда файл уйдёт в корзину."""

    def __init__(self, on):
        super().__init__()
        self.setCheckable(True)
        self.setChecked(on)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(20, 20)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        circle = QRectF(1.5, 1.5, 17, 17)
        if self.isChecked():
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]))
            p.drawEllipse(circle)
            mark = QPainterPath()
            mark.moveTo(6, 10.4)
            mark.lineTo(9, 13.2)
            mark.lineTo(14, 7.4)
            p.setPen(QPen(QColor("white"), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            p.drawPath(mark)
        else:
            p.setPen(QPen(QColor(T["mu"]), 1.4))
            p.drawEllipse(circle)
        p.end()


MOST_SHOWN = 6


class Keep(QLabel):
    """Пометка «оставлю» у копии, которая останется на месте."""

    def __init__(self):
        super().__init__("оставлю")
        self.setStyleSheet(f"color: {T['mu']}; font-size: 11px; font-weight: 600;")


class Pile(QWidget):
    """Группа одинаковых файлов в светлом колодце."""

    def paintEvent(self, _):
        from .cards import kit
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(kit.inner())
        p.drawRoundedRect(QRectF(self.rect()), 16, 16)


class Dupes(QWidget):
    """Группы одинаковых файлов. Первый в группе остаётся, остальные отмечены."""

    def __init__(self, groups):
        from .cards import kit
        super().__init__()
        self.ticks = []   # (отметка, путь, размер, номер группы, пометка «оставлю»)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(6)
        box.addWidget(kit.Elide("Одинаковые файлы" if groups else "Одинаковых файлов крупнее 1 МБ нет",
                                11, True, muted=True))
        for number, (size, paths) in enumerate(groups[:MOST_SHOWN]):
            group = Pile()
            rows = QVBoxLayout(group)
            rows.setContentsMargins(12, 8, 6, 6)
            rows.setSpacing(2)
            rows.addWidget(kit.Elide(f"{len(paths)} копии по {disk.human(size)}" if len(paths) < 5
                                     else f"{len(paths)} копий по {disk.human(size)}", 11, muted=True))
            for i, path in enumerate(paths[:6]):
                row = QHBoxLayout()
                row.setSpacing(10)
                tick = Tick(i > 0 and os.path.exists(path) and not disk.protected(path))
                tick.setEnabled(os.path.exists(path) and not disk.protected(path))
                tick.toggled.connect(lambda *_: self.sync())
                keep = Keep()
                self.ticks.append((tick, path, size, number, keep))
                name = kit.Elide(os.path.basename(path), 12)
                name.setToolTip(path)
                row.addWidget(tick)
                row.addWidget(name, 1)
                row.addWidget(keep)
                row.addWidget(kit.Glyph("folder", "Показать в папке",
                                        lambda p=path: _open(os.path.dirname(p)), 26))
                rows.addLayout(row)
            box.addWidget(group)
        if len(groups) > MOST_SHOWN:
            box.addWidget(kit.Elide(f"Ещё групп: {len(groups) - MOST_SHOWN}. Все — в LOVI Память",
                                    11, muted=True))
        foot = QHBoxLayout()
        foot.setSpacing(10)
        self.go = lens.Capsule("В корзину", self.ask, "ink", "trash")
        self.left = kit.Elide("по одной копии каждого останется", 11, muted=True)
        foot.addWidget(self.go)
        foot.addWidget(self.left, 1)
        box.addLayout(foot)
        self.done = kit.Elide("", 11, muted=True)
        box.addWidget(self.done)
        self.done.hide()
        self.sync()

    def chosen(self):
        """Отмеченные файлы. В каждой группе хотя бы одна копия всегда остаётся."""
        picked = [(path, size, group) for tick, path, size, group, _ in self.ticks
                  if tick.isChecked() and tick.isEnabled() and os.path.exists(path)]
        for group in {g for _, _, g in picked}:
            kept = [1 for tick, path, _, g, _ in self.ticks
                    if g == group and not tick.isChecked() and os.path.exists(path)]
            if not kept:   # отметили все копии: первую из отмеченных не трогаем
                first = next(item for item in picked if item[2] == group)
                picked.remove(first)
        return picked

    def sync(self):
        picked = self.chosen()
        going = {path for path, _, _ in picked}
        for tick, path, _, _, keep in self.ticks:
            keep.setVisible(os.path.exists(path) and path not in going)
        self.go.setVisible(bool(picked))
        self.left.setVisible(bool(picked))
        if picked:
            self.go.setText(f"В корзину · {len(picked)} · {disk.human(sum(s for _, s, _ in picked))}")
            self.go.updateGeometry()

    def ask(self):
        picked = self.chosen()
        if picked:
            sure.Ask(self.window(), "Убрать копии?",
                     f"Файлов: {len(picked)}. Они уйдут в корзину, по одной копии каждого останется.",
                     yes="В корзину", no="Отмена", on_yes=lambda: self.trash(picked))

    def trash(self, picked):
        moved = freed = 0
        for path, size, _ in picked:
            if not disk.protected(path) and QFile.moveToTrash(path):
                moved, freed = moved + 1, freed + size
        for tick, path, _, _, _ in self.ticks:
            if not os.path.exists(path):
                tick.setChecked(False)
                tick.setEnabled(False)
        failed = len(picked) - moved
        self.done.put(f"В корзине: {moved}, освободится {disk.human(freed)}"
                      + (f". Не вышло: {failed}" if failed else ""))
        self.done.show()
        self.sync()


class FindDupes(QWidget):
    """Кнопка «Найти дубли» под картой диска: ищет прямо здесь, окно не замирает.
    place(виджет) — куда положить найденное; без него список ложится под кнопку."""

    found = Signal(object)

    def __init__(self, path, keep=None, place=None):
        super().__init__()
        self.path, self.keep, self.place = path, keep, place
        self.stop = threading.Event()
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.button = lens.Capsule("Найти дубли", self.start, "soft", "copy")
        self.box.addWidget(self.button, 0, Qt.AlignLeft)
        self.found.connect(self.show_groups)
        stop = self.stop
        self.destroyed.connect(lambda *_: stop.set())   # плашку убрали — поиск не нужен

    def start(self):
        self.button.setText("Ищу дубли…")
        self.button.setEnabled(False)
        threading.Thread(target=self.work, daemon=True).start()

    def work(self):
        try:
            result = disk.scan(self.path, None, self.stop.is_set)
            groups = disk.duplicates(result.root, None, self.stop.is_set)
            found = [(g[0].size, [n.path for n in g]) for g in groups[:30]]
        except OSError:
            found = None
        if not self.stop.is_set():
            try:
                self.found.emit(found)
            except RuntimeError:   # окно уже закрыли
                pass

    def show_groups(self, groups):
        if groups is None:
            self.button.setText("Не вышло прочитать папку, ещё раз")
            self.button.setEnabled(True)
            return
        if self.keep:
            self.keep(groups)   # чтобы список пережил перерисовку плашки
        if self.place:
            self.place(Dupes(groups))
            self.hide()
        else:
            self.button.hide()
            self.box.addWidget(Dupes(groups))
