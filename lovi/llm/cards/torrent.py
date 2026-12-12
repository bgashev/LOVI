"""LOVI Торрент в разговоре целиком: добавить (magnet или .torrent) с выбором файлов, ход и
скорость, список загрузок, файлы, лимиты, убрать или удалить, создать свой .torrent."""
import os
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from ... import bridge, toolwork
from ...viewers.archive import weight
from ...voiceparts import cool
from ...widgets import T
from .. import lens
from . import kit
from .torrentadd import Choose
from .torrentparts import Check, DownloadRow, FileRow, Graph, Progress, Scroll

MEDIA = (".mp4", ".mkv", ".avi", ".mov", ".webm", ".mp3", ".flac", ".m4a", ".wav")
LIMITS = (0, 256, 512, 1024, 2048, 5120, 10240, 25600)     # КБ/с, 0 — без ограничения


def limit_words(kb):
    if not kb:
        return "без лимита"
    return f"{kb / 1024:g} МБ/с" if kb >= 1024 else f"{kb} КБ/с"


def holder(spacing=8):
    widget = QWidget()
    box = QVBoxLayout(widget)
    box.setContentsMargins(0, 0, 0, 0)
    box.setSpacing(spacing)
    return widget, box


def line(*items):
    row = QHBoxLayout()
    row.setSpacing(8)
    for item in items:
        row.addStretch() if item is None else row.addWidget(item, 0, Qt.AlignVCenter)
    return row


class TorrentCard(kit.Card):
    def __init__(self, made, page, fresh):
        super().__init__("magnet", "LOVI Торрент")
        self.made, self.page = made, page
        self.host = page.box.host
        self.service = self.host.start_torrents()
        self.key, self.history = made.get("key", ""), []
        self.open_panel, self.chooser, self.file_rows, self.files_for = "", None, [], None
        self.pause_key = kit.Glyph("pause", "Пауза", self.pause)
        self.folder_key = kit.Glyph("folder", "Показать в папке", self.folder)
        self.drop_key = kit.Glyph("trash", "Убрать или удалить", self.ask_remove)
        self.actions(self.pause_key, self.folder_key, self.drop_key,
                     kit.Glyph("open", "Открыть LOVI Торрент", self.window_))
        if self.service is None:
            for key in (self.pause_key, self.folder_key, self.drop_key):
                key.setEnabled(False)
            self.sub.put("Торрент-модуль не загрузился в этой системе")
            return
        self.build()
        self.service.updated.connect(self.refresh)
        self.service.refresh()
        self.refresh()
        source, panel, make = made.pop("source", ""), made.pop("panel", ""), made.pop("make", "")
        if fresh and source:
            self.begin(source)
        elif fresh and make:
            self.make(make)
        elif fresh and panel == "remove":
            self.ask_remove()
        elif fresh and panel:
            self.toggle(panel)
        elif not self.items():
            self.toggle("add")

    # --- сборка ---
    def build(self):
        self.main, box = holder(10)
        self.percent = kit.Elide("", 19, True, head=True)
        self.percent.setFixedWidth(64)
        self.status = kit.Elide("", 12, muted=True)
        self.speed = kit.Elide("", 12)
        self.speed.setFixedWidth(190)
        row = line(self.percent)
        row.addWidget(self.status, 1)
        row.addWidget(self.speed)
        box.addLayout(row)
        self.progress, self.graph = Progress(), Graph()
        box.addWidget(self.progress)
        box.addWidget(self.graph)
        self.many = Scroll(32 * 4 + 2)
        box.addWidget(self.many)
        self.body.addWidget(self.main)

        self.files_key = lens.Capsule("Файлы", lambda: self.toggle("files"), "bare", "list")
        self.add_key = lens.Capsule("Добавить", lambda: self.toggle("add"), "bare", "plus")
        self.speed_key = lens.Capsule("Скорость", lambda: self.toggle("speed"), "bare", "load")
        self.go_key = lens.Capsule("Смотреть", self.primary, "ink", "play")
        self.bar = QWidget()
        row = line(kit.Group(self.files_key, self.add_key, self.speed_key), None, self.go_key)
        row.setContentsMargins(0, 0, 0, 0)
        self.bar.setLayout(row)
        self.body.addWidget(self.bar)

        files, box = holder()
        self.file_list = Scroll(28 * 7 + 2)
        box.addWidget(self.file_list)
        self.file_note = kit.Elide("", 11, muted=True)
        box.addWidget(self.file_note)
        box.addLayout(line(kit.Group(
            lens.Capsule("Проверить файлы", self.recheck, "bare", "retry"),
            lens.Capsule("Скопировать magnet", self.copy, "bare", "copy")), None))

        add, box = holder()
        self.field = QLineEdit()
        self.field.setPlaceholderText("Вставь magnet-ссылку и нажми Enter")
        self.field.setStyleSheet(f"QLineEdit {{ background: {cool().name()}; border: none; "
                                 f"border-radius: 18px; padding: 0 14px; color: {T['fg']}; }}")
        self.field.setFixedHeight(36)
        self.field.returnPressed.connect(self.add)
        box.addWidget(self.field)
        self.make_note = kit.Elide("", 11, muted=True)
        box.addLayout(line(kit.Group(
            lens.Capsule("Открыть .torrent", self.browse, "bare", "file"),
            lens.Capsule("Создать из файла", lambda: self.pick_make(False), "bare", "magnet"),
            lens.Capsule("из папки", lambda: self.pick_make(True), "bare", "folder")), None))
        box.addWidget(self.make_note)
        self.make_note.hide()

        speed, box = holder(4)
        self.limit_values = {}
        for name, title in (("down_limit", "Приём"), ("up_limit", "Отдача")):
            value = kit.Elide("", 11)
            value.setFixedWidth(86)
            label = kit.Elide(title, 11, muted=True)
            label.setFixedWidth(56)
            now = self.service.engine.config.get(name, 0)
            nearest = min(range(len(LIMITS)), key=lambda i: abs(LIMITS[i] - now))
            slider = kit.Slide(0, len(LIMITS) - 1, nearest, title)
            slider.moved.connect(lambda i, n=name: self.limit(n, LIMITS[i]))
            row = line(label)
            row.addWidget(slider, 1)
            row.addWidget(value)
            box.addLayout(row)
            self.limit_values[name] = (value, slider)
            value.put(limit_words(now))
        box.addWidget(Check("Не раздавать после скачивания", self.service.engine.config["stop_seeding"],
                            lambda on: self.service.engine.set("stop_seeding", on)))
        self.where = kit.Elide("", 11, muted=True)
        row = line()
        row.addWidget(self.where, 1)
        row.addWidget(kit.Glyph("folder", "Куда качать", self.save_to))
        box.addLayout(row)
        self.where.put("Куда качать: " + self.service.save_folder())

        self.confirm, box = holder()
        self.question = kit.Elide("", 12)
        box.addWidget(self.question)
        box.addLayout(line(lens.Capsule("Отмена", lambda: self.toggle(""), "bare"), None,
                           lens.Capsule("Файлы оставить", lambda: self.remove(False), ""),
                           lens.Capsule("Удалить с файлами", lambda: self.remove(True), "ink", "trash")))

        self.panels = {"files": files, "add": add, "speed": speed, "remove": self.confirm}
        for panel in self.panels.values():
            panel.hide()
            self.body.addWidget(panel)

    # --- данные ---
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
        if self.chooser is not None:
            return
        for key in (self.pause_key, self.drop_key):
            key.setEnabled(item is not None)
        for key in (self.files_key, self.go_key):
            key.setVisible(item is not None)
        self.main.setVisible(item is not None)
        self.progress.tick += 1
        if item is None:
            self.title.put("Загрузок нет")
            self.sub.put("вставь magnet-ссылку или открой .torrent")
            if self.open_panel in ("files", "remove"):
                self.toggle("add")
            return
        items = self.items()
        self.title.put(item.name)
        self.sub.put((weight(item.size) if item.size else "жду список файлов")
                     + (f" · участников: {item.peers}" if item.peers else "")
                     + (f" · загрузок: {len(items)}" if len(items) > 1 else ""))
        self.percent.put(f"{int(item.progress * 100)}%")
        left = f" · осталось {kit.mmss(item.eta)}" if item.eta else ""
        self.status.put(("Выбери, что скачать" if item.held and item.has_info else item.label) + left)
        self.speed.put(f"↓ {weight(item.down)}/с   ↑ {weight(item.up)}/с")
        self.progress.share = item.progress
        self.progress.live = bool(item.down) and not item.finished and not item.paused
        self.history = (self.history + [item.down])[-60:]
        self.graph.values = self.history
        self.pause_key.set("play" if item.paused else "pause")
        self.pause_key.setToolTip("Продолжить" if item.paused else "Пауза")
        self.pause_key.setEnabled(not item.held)
        word = "Выбрать файлы" if item.held else "Открыть" if item.finished else "Смотреть"
        if self.go_key.text() != word:
            self.go_key.setText(word)
        self.many.setVisible(len(items) > 1)
        if len(items) > 1:
            if len(self.many.rows) != len(items):
                self.many.fill(DownloadRow(self.select) for _ in items)
            for row, other in zip(self.many.rows, items):
                note = f"{int(other.progress * 100)}% · {other.state}"
                row.put(other, note, other.key == self.key)
        if self.open_panel == "files":
            self.fill_files()
        self.progress.update()
        self.graph.update()

    def select(self, key):
        self.key = self.made["key"] = key
        self.history = []
        if self.open_panel == "remove":
            self.toggle("")
        self.refresh()

    # --- разделы ---
    def toggle(self, name):
        self.open_panel = "" if name == self.open_panel else name
        for key, panel in self.panels.items():
            panel.setVisible(key == self.open_panel)
        for key, button in (("files", self.files_key), ("add", self.add_key), ("speed", self.speed_key)):
            button.setCheckable(True)
            button.setChecked(key == self.open_panel)
        if self.open_panel == "files":
            self.files_for = None
            self.fill_files()
        if self.open_panel == "add":
            self.field.setFocus()
        self.updateGeometry()

    def paths(self, item):
        """Путь файла → его номер в раздаче (пустышки-выравнивания в счёте тоже есть)."""
        ti = self.service.engine.handles[item.key].torrent_file()
        if ti is None:
            return {}
        layout = ti.layout()
        return {layout.file_path(i): i for i in range(layout.num_files())}

    def fill_files(self):
        item = self.item()
        files = self.service.engine.files(item.key) if item else []
        mark = (item.key, len(files)) if item else None
        if mark != self.files_for:
            self.files_for = mark
            numbers = self.paths(item) if item else {}
            self.file_rows = [
                FileRow(os.path.basename(path), "", wanted,
                        lambda on, i=numbers[path], k=item.key: self.service.engine.want(k, i, on),
                        lambda p=os.path.join(item.folder, path): self.open_path(p))
                for path, _, _, wanted in files]
            self.file_list.fill(self.file_rows)
            self.updateGeometry()
        for row, (path, size, done, _) in zip(self.file_rows, files):
            full = done >= size and os.path.isfile(os.path.join(item.folder, path))
            row.put(weight(size) if full or not done else f"{done * 100 // max(1, size)}% · {weight(size)}", full)
        self.file_note.put("Сними галочку, чтобы не качать файл" if files else "Список файлов ещё не пришёл")

    # --- действия ---
    def pause(self):
        item = self.item()
        if item and not item.held:
            engine = self.service.engine
            engine.resume(item.key) if item.paused else engine.pause(item.key)
            self.service.refresh()
            self.refresh()

    def recheck(self):
        item = self.item()
        if item:
            self.service.engine.recheck(item.key)
            self.file_note.put("Перепроверяю файлы…")

    def copy(self):
        item = self.item()
        if item:
            QGuiApplication.clipboard().setText(f"magnet:?xt=urn:btih:{item.key}")
            self.file_note.put("Ссылка скопирована")

    def ask_remove(self):
        item = self.item()
        if not item:
            return
        self.question.put(f"Убрать из списка «{item.name}»?")
        self.asked = item.key
        if self.open_panel != "remove":
            self.toggle("remove")

    def remove(self, with_files):
        """Удаляем именно то, про что спрашивали."""
        if self.asked in self.service.engine.handles:
            self.service.engine.remove(self.asked, with_files)
        self.key, self.history, self.files_for = "", [], None
        self.toggle("")
        self.service.refresh()
        self.refresh()

    def folder(self):
        item = self.item()
        path = Path(item.folder if item else self.service.save_folder())
        target = path / item.name if item else path
        reveal = getattr(self.host, "reveal_path", None)
        if reveal and target.exists():
            return reveal(target)
        if path.is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def window_(self):
        from ...viewers import open_viewer
        open_viewer(self.host, "torrent")

    def open_path(self, path):
        """Фото, видео, PDF и прочее наше открываем сами; незнакомое показываем в папке."""
        from ...viewers import kind_of, open_viewer
        kind = kind_of(path)
        if os.path.isfile(path) and kind and kind != "torrent":
            open_viewer(self.host, kind, path)
        else:
            self.host.reveal_path(Path(path))

    def primary(self):
        item = self.item()
        if not item:
            return
        if item.held:
            return self.begin("", held=item.key)
        files = [f for f in self.service.engine.files(item.key) if f[3]]
        media = [(size, path, done) for path, size, done, _ in files if path.lower().endswith(MEDIA)]
        if item.finished:
            best = max(media)[1] if media else files[0][0] if len(files) == 1 else item.name
            return self.open_path(os.path.join(item.folder, best))
        if not media:
            return self.status.put("Смотреть пока нечего: нет видео или музыки")
        self.service.engine.set_sequential(item.key, True)
        size, path, done = max(media)
        full = os.path.join(item.folder, path)
        if not os.path.isfile(full) or done < min(size, 8 * 1024 * 1024):
            return self.status.put("Качаю по порядку: нажми ещё раз через минуту")
        from ...viewers import open_viewer
        open_viewer(self.host, "player", full)

    # --- скорость и папка ---
    def limit(self, name, kb):
        self.service.engine.set(name, kb)
        self.limit_values[name][0].put(limit_words(kb))

    def save_to(self):
        path = QFileDialog.getExistingDirectory(self.window(), "Куда качать", self.service.save_folder())
        if path:
            self.service.engine.set("save_path", path)
            self.where.put("Куда качать: " + path)

    # --- добавить ---
    def add(self):
        link = self.field.text().strip()
        if not link.startswith("magnet:") and not (link.lower().endswith(".torrent") and os.path.isfile(link)):
            self.field.clear()
            self.field.setPlaceholderText("Это не magnet-ссылка и не .torrent")
            return
        self.field.clear()
        self.begin(link)

    def browse(self):
        path, _ = QFileDialog.getOpenFileName(self.window(), "Открыть торрент", os.path.expanduser("~"),
                                              "Торренты (*.torrent)")
        if path:
            self.begin(path)

    def begin(self, source, held=""):
        """Показать «что скачать» вместо обычного вида."""
        if self.chooser is not None:
            return
        self.toggle("")
        self.open_panel = ""
        self.main.hide()
        self.bar.hide()
        for key in (self.pause_key, self.drop_key):
            key.setEnabled(False)
        self.title.put("Что скачать" if held else "Новая загрузка")
        self.sub.put("отметь файлы и нажми «Скачать»")
        self.chooser = Choose(self, source, held)
        self.body.addWidget(self.chooser)
        self.updateGeometry()

    def chosen(self, key):
        """Выбор сделан (key) или отменён."""
        if key:
            self.key = self.made["key"] = key
        self.chooser.hide()
        self.chooser.deleteLater()
        self.chooser = None
        self.bar.show()
        self.history, self.files_for = [], None
        self.service.refresh()
        self.refresh()
        self.page.save_chats()
        self.updateGeometry()

    # --- свой торрент ---
    def pick_make(self, folder):
        source = QFileDialog.getExistingDirectory(self.window(), "Папка для торрента") if folder else \
            QFileDialog.getOpenFileName(self.window(), "Файл для торрента")[0]
        if source:
            self.make(source)

    def make(self, source):
        if self.open_panel != "add":
            self.toggle("add")
        self.make_note.show()
        self.make_note.put("Считаю контрольные суммы…")
        folder = self.page.out_folder()

        def job(cancelled):
            from ...torrent import engine
            os.makedirs(folder, exist_ok=True)
            target = bridge.free_path(folder, os.path.basename(source.rstrip("/\\")) + ".torrent")

            def step(_):
                if cancelled():
                    raise toolwork.Cancelled()
            try:
                return engine.create(source, target, progress=step)
            except (RuntimeError, ValueError, OSError):
                raise toolwork.Failed("не получилось создать торрент")

        def done(target, error):
            self.make_note.put(f"Торрент сохранён: {os.path.basename(target)}" if target
                               else error.capitalize())
            if target:
                self.host.reveal_path(Path(target))

        kit.background(self, job, done)
