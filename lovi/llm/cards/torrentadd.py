"""Выбор «что скачать» прямо в плашке: список файлов, папка, место на диске."""
import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QVBoxLayout, QWidget

from ...viewers.archive import weight
from ...viewers.torrent_add import free_space
from .. import lens
from . import kit
from .torrentparts import Check, FileRow, Scroll


class Choose(QWidget):
    """Новая раздача (ссылка или .torrent) или та, что ждёт выбора файлов (held)."""

    def __init__(self, card, source="", held=""):
        super().__init__()
        self.card, self.core = card, card.service.engine
        self.source, self.held = source, held
        self.params = self.found = None
        self.spare = []                        # временная раздача «заглянуть»: (handle, папка)
        self.files, self.rows = [], []
        self.folder = card.service.save_folder()
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(8)
        self.name = kit.Elide("", 13, True)
        self.summary = kit.Elide("Получаю список файлов…", 11, muted=True)
        box.addWidget(self.name)
        box.addWidget(self.summary)
        self.list = Scroll(28 * 6 + 2)
        self.list.fill([])
        box.addWidget(self.list)
        self.all_key = lens.Capsule("Все", lambda: self.check_all(True), "bare", "check")
        self.none_key = lens.Capsule("Ничего", lambda: self.check_all(False), "bare", "close")
        self.picks = kit.Group(self.all_key, self.none_key)
        self.where = kit.Elide("", 11, muted=True)
        line = QHBoxLayout()
        line.addWidget(self.picks)
        line.addStretch()
        box.addLayout(line)
        line = QHBoxLayout()
        line.addWidget(self.where, 1)
        line.addWidget(kit.Glyph("folder", "Куда сохранить", self.choose_folder))
        box.addLayout(line)
        self.in_order = Check("По порядку — смотреть, пока качается", False)
        self.now = Check("Начать сразу", True)
        box.addWidget(self.in_order)
        box.addWidget(self.now)
        self.cancel_key = lens.Capsule("Отмена", self.cancel, "bare")
        self.bare_key = lens.Capsule("Без списка", lambda: self.add(hold=True), "")
        self.bare_key.setToolTip("Встанет в список и спросит про файлы, когда они придут")
        self.go_key = lens.Capsule("Скачать", self.add, "ink", "load")
        line = QHBoxLayout()
        line.addWidget(self.cancel_key)
        line.addStretch()
        line.addWidget(self.bare_key)
        line.addWidget(self.go_key)
        box.addLayout(line)
        self.clock = kit.every(self, 500, self.look)
        self.clock.stop()
        self.open()

    # --- откуда берём список ---
    def open(self):
        if self.held:
            handle = self.core.handles.get(self.held)
            item = next((i for i in self.card.items() if i.key == self.held), None)
            if handle is None or item is None:
                return self.fail("Этой загрузки уже нет")
            ti, name, files, _ = self.core.peeked(handle)
            self.folder = item.folder
            self.bare_key.hide()
            self.name.put(name)
            return self.listed(files) if ti is not None else self.fail("Список файлов ещё не пришёл")
        from ...torrent import engine
        try:
            self.params = engine.parse(self.source)
            name, files = engine.contents(self.params)
        except ValueError as error:
            return self.fail(str(error).capitalize())
        if self.core.known(self.params):
            return self.fail("Эта загрузка уже в списке", self.core.known(self.params))
        self.name.put(name or "magnet-ссылка")
        if files or not self.source.startswith("magnet:"):
            self.bare_key.hide()
            return self.listed(files)
        try:                                   # заглянуть: ни одного куска не качаем
            handle, spare = self.core.peek(self.source)
        except (OSError, RuntimeError, ValueError):
            return self.wait_text("Список придёт после добавления")
        self.spare.append((handle, spare))
        core, box = self.core, self.spare
        self.destroyed.connect(lambda *_: box and core.unpeek(*box.pop()))   # закрыли — убрали
        self.go_key.setEnabled(False)
        self.picks.hide()
        self.clock.start()

    def look(self):
        if not self.spare:
            return self.clock.stop()
        ti, name, files, peers = self.core.peeked(self.spare[0][0])
        if ti is None:
            return self.wait_text(f"Получаю список файлов… участников: {peers}" if peers
                                  else "Получаю список файлов… ищу участников")
        self.clock.stop()
        self.found = ti
        self.name.put(name)
        self.bare_key.hide()
        self.listed(files)

    def wait_text(self, text):
        self.summary.put(text)

    def fail(self, text, key=""):
        self.summary.put(text)
        self.go_key.setEnabled(False)
        for widget in (self.bare_key, self.picks, self.in_order, self.now):
            widget.hide()
        if key:
            self.card.key = self.card.made["key"] = key
        self.cancel_key.setText("Понятно")

    def listed(self, files):
        self.files = list(files)
        rows = []
        self.rows = []
        for index, (path, size) in enumerate(self.files):
            if "/.pad/" in "/" + path.replace("\\", "/"):
                continue
            row = FileRow(os.path.basename(path), weight(size), True, lambda _: self.count())
            rows.append(row)
            self.rows.append((index, size, row))
        self.list.fill(rows)
        self.picks.setVisible(len(rows) > 1)
        self.count()
        self.card.updateGeometry()

    def check_all(self, on):
        for _, _, row in self.rows:
            row.setChecked(on)

    def count(self):
        chosen = [(i, size) for i, size, row in self.rows if row.isChecked()]
        total = sum(size for _, size in chosen)
        free = free_space(self.folder)
        line = f"Выбрано {len(chosen)} из {len(self.rows)} · {weight(total)}"
        if free is not None:
            line += f" · свободно {weight(free)}" + (" — не поместится!" if total > free else "")
        self.summary.put(line)
        self.where.put("В папку: " + self.folder)
        self.go_key.setEnabled(bool(chosen))

    def choose_folder(self):
        path = QFileDialog.getExistingDirectory(self.window(), "Куда сохранить", self.folder)
        if path:
            self.folder = path
            self.count() if self.files else self.where.put("В папку: " + path)

    def priorities(self):
        if not self.files:
            return None
        found = [0] * len(self.files)
        for index, _, row in self.rows:
            if row.isChecked():
                found[index] = 4
        return found

    # --- конец выбора ---
    def release_peek(self):
        self.clock.stop()
        if self.spare:
            self.core.unpeek(*self.spare.pop())

    def cancel(self):
        self.release_peek()
        self.card.chosen("")

    def add(self, hold=False):
        start, order = self.now.isChecked(), self.in_order.isChecked()
        try:
            if self.held:
                if self.held not in self.core.handles:
                    return self.fail("Этой загрузки уже нет")
                self.core.release(self.held, self.priorities(), self.folder, not start, order)
                key = self.held
            else:
                self.release_peek()
                if self.found is not None:
                    self.params.ti = self.found
                key = self.core.add(self.params, self.folder, None if hold else self.priorities(),
                                    not hold and not start, order, hold=hold)
        except (OSError, RuntimeError, ValueError):
            return self.summary.put("Не получилось добавить: проверь папку")
        self.card.chosen(key)
