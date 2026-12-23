"""LOVI Торрент: добавить .torrent или magnet, следить за загрузкой, управлять."""
import os
import threading
from pathlib import Path

from PySide6.QtCore import QPoint, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QDialog, QFileDialog, QHBoxLayout,
                               QLineEdit, QMenu, QPlainTextEdit, QScrollArea,
                               QStackedWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from ..editor.controls import IconButton
from ..screenrec.keys import Key, ModeSwitch
from ..menusigns import dress
from ..widgets import label, round_menu
from . import kind_of, open_viewer
from .archive import weight
from .base import ViewerWindow
from .dust import Dust
from .pdfview import Cap
from .sheet import Sheet, ask, pill, scrollbar
from .stage import Pill
from .torrent_add import BARE, DROP, AddDialog
from .torrent_parts import ROW, Empty, Limits, Rows, Side, Speed


class Viewer(ViewerWindow):
    kind = "torrent"
    made = Signal(str, str)
    least = (760, 560)
    usual = (940, 660)

    def __init__(self, host=None):
        super().__init__(host)
        self.service, self.problem, self.details_for = None, "", ""
        self.dust = None
        self.asking, self.asked = False, set()  # окно выбора файлов открыто; кого уже спросили
        try:
            self.service = self.make_service()
        except ImportError:
            self.problem = ("Модуль торрентов не загрузился в этой системе. "
                            "На Mac нужна macOS 14 или новее.")
        except Exception:
            self.problem = "Движок торрентов не запустился."
        if not self.service:
            note = label(self.problem, "muted")
            note.setAlignment(Qt.AlignCenter)
            note.setWordWrap(True)
            self.root.addWidget(note, 1)
            return
        self.build()
        self.service.updated.connect(self.refresh)
        self.made.connect(self.created)
        for keys, slot in (("Ctrl+M", self.add_magnet), ("Delete", self.remove),
                           ("Space", self.toggle), (QKeySequence.Paste, self.paste)):
            QShortcut(QKeySequence(keys), self, activated=slot)
        self.refresh()

    def build(self):
        for item in self.header.findChildren(IconButton):
            item.hide()  # «Открыть» переезжает на общую капсулу в шапке
        self.actions_row.addWidget(Pill(
            Key("plus", "Открыть .torrent · Ctrl+O", self.browse, wide=36, tall=32),
            Key("magnet", "Magnet-ссылка · Ctrl+M", self.add_magnet, wide=36, tall=32),
            Key("box", "Создать торрент", self.create, wide=36, tall=32)))

        self.pages = QStackedWidget()
        self.pages.setStyleSheet("QStackedWidget { background: transparent; }")
        self.empty = Empty(self.browse, self.add_magnet)
        main = QWidget()
        line = QHBoxLayout(main)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(2)
        column = QVBoxLayout()
        column.setSpacing(2)
        self.pulse = Speed(self.service)
        column.addWidget(self.pulse)
        self.filter = ModeSwitch((("all", "Все"), ("down", "Качаются"), ("done", "Готовые"),
                                  ("pause", "Пауза")), marks=False, name="Какие загрузки").fit()
        self.filter.changed.connect(lambda key: (self.filter.select(key), self.refresh()))
        filters = QHBoxLayout()
        filters.setContentsMargins(6, 0, 6, 6)
        filters.addWidget(self.filter)
        filters.addStretch()
        column.addLayout(filters)
        self.rows = Rows()
        self.rows.picked.connect(self.pick)
        self.rows.opened.connect(self.open_item)
        self.rows.menu.connect(self.item_menu)
        self.scroll = scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.rows)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget "
                             "{ background: transparent; border: none; }" + scrollbar())
        column.addWidget(scroll, 1)
        line.addLayout(column, 1)
        self.details = Side(self.unpick)
        self.tab, self.table = self.details.tab, self.details.table
        self.sequential = self.details.sequential
        self.tab.changed.connect(lambda key: (self.tab.select(key), self.fill_details(True)))
        self.sequential.toggled.connect(
            lambda on: self.act(lambda e, k: e.set_sequential(k, on)))
        self.table.itemChanged.connect(self.toggle_file)
        self.table.itemDoubleClicked.connect(lambda item, _: self.open_file(item))
        self.details.hide()
        line.addWidget(self.details)
        self.pages.addWidget(main)
        self.pages.addWidget(self.empty)
        holder = QVBoxLayout()
        holder.setContentsMargins(10, 0, 10, 0)
        holder.addWidget(self.pages)
        self.root.addLayout(holder, 1)

        self.pause_key = Key("pause", "Пауза · Пробел", self.toggle)
        self.folder_key = Key("folder", "Показать в папке", self.show_folder)
        self.drop_key = Key("trash", "Убрать · Del", self.remove)
        self.own_cap, self.all_cap = Cap(self), Cap(self)
        self.own_cap.add(self.pause_key, self.folder_key, self.drop_key)
        self.speed_key = Key("gauge", "Скорость и раздача", self.limits)
        self.all_cap.add(self.speed_key)
        if self.host is not None and getattr(self.host, "after", None) is not None:
            self.all_cap.add(self.host.after.dock(self))  # «что сделать после загрузки»
        dock = QHBoxLayout()
        dock.setContentsMargins(0, 0, 0, 4)
        dock.setSpacing(0)
        dock.addStretch()
        dock.addWidget(self.own_cap)
        dock.addWidget(self.all_cap)
        dock.addStretch()
        self.root.addLayout(dock)
        self.popup = Limits(self, self.service.engine, self.service.save_folder, self.choose_folder)
        for item in (*self.header.findChildren(Key), *self.findChildren(Key), self.sequential):
            item.setFocusPolicy(Qt.NoFocus)  # иначе пробел «нажимает» кнопку вместо паузы

    def make_service(self):
        from ..torrent.service import Service
        if self.host is None:
            return Service(self)
        if getattr(self.host, "torrents", None) is None:
            self.host.start_torrents()
        if self.host.torrents is None:
            raise ImportError("libtorrent")
        return self.host.torrents

    # --- данные ---------------------------------------------------------------
    def item(self, key=None):
        key = key or self.rows.current
        return next((i for i in self.service.items if i.key == key), None)

    def refresh(self):
        if not self.service or not self.isVisible():
            return
        self.service.refresh()
        mode = self.filter.key()
        items = [i for i in self.service.items if mode == "all"
                 or mode == "down" and not (i.finished or i.paused)
                 or mode == "done" and i.finished or mode == "pause" and i.paused]
        self.rows.note = "Здесь пока пусто"
        self.rows.set(items)
        self.pages.setCurrentIndex(0 if self.service.items else 1)
        self.own_cap.setVisible(bool(self.service.items))
        ready = next((i.key for i in self.service.items
                      if i.held and i.has_info and i.key not in self.asked), "")
        if ready and not self.asking and self.dust is None:
            self.asked.add(ready)  # список пришёл — спросить один раз самим
            QTimer.singleShot(0, lambda: self.ask_files(ready))
        self.pulse.update()
        count = len(self.service.items)
        self.name.setText(f"загрузок: {count}" if count else "")
        if self.item() is None:
            self.rows.current = ""
            self.details.hide()
        else:
            self.fill_details()
        self.sync_keys()

    def sync_keys(self):
        item = self.item()
        paused = bool(item and (item.paused or item.held))
        self.pause_key.mark = "play" if paused else "pause"
        self.pause_key.name("Продолжить · Пробел" if paused else "Пауза · Пробел")
        for key in (self.pause_key, self.drop_key):
            key.setEnabled(bool(item))
        self.pause_key.update()

    def unpick(self):
        self.rows.current = ""
        self.details.hide()
        self.rows.update()
        self.sync_keys()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if getattr(self, "details", None):
            self.details.setFixedWidth(372 if self.width() >= 1100 else 312)
            self.popup.hide()

    def pick(self, key):
        item = self.item(key)
        if not item:
            return
        self.details.show()
        self.sequential.blockSignals(True)
        self.sequential.setChecked(item.sequential)
        self.sequential.blockSignals(False)
        self.details.name(item.name)
        self.fill_details(True)
        self.sync_keys()

    def fill_details(self, fresh=False):
        item = self.item()
        if not item:
            return
        engine, tab = self.service.engine, self.tab.key()
        if tab == "files":
            found = engine.files(item.key)
            paths = [path.replace("\\", "/") for path, *_ in found]
            # общая папка раздачи уже в заголовке — в узкой карточке её не повторяем
            shared = len({p.split("/", 1)[0] for p in paths}) == 1 and all("/" in p for p in paths)
            rows = [([name.split("/", 1)[1] if shared else name, weight(size),
                      f"{done * 100 // max(1, size)}%"], wanted, path)
                    for name, (path, size, done, wanted) in zip(paths, found)]
        elif tab == "peers":
            rows = [([ip, client, f"{progress * 100:.0f}%", f"↓ {weight(down)}/с",
                      f"↑ {weight(up)}/с"], None, None)
                    for ip, client, progress, down, up in engine.peers(item.key)]
        else:
            rows = [([a, b], None, None) for a, b in (
                ("Папка", item.folder), ("Скачано", weight(item.received)),
                ("Роздано", weight(item.sent)), ("Рейтинг", f"{item.ratio:.2f}"),
                ("Хэш", item.key))]
        self.details.name(item.name)
        if tab == "files":
            rows = [([texts[0], f"{texts[1]} · {texts[2]}"], wanted, path)
                    for texts, wanted, path in rows]
        elif tab == "peers":
            rows = [([f"{texts[0]}  {texts[1]}", f"{texts[2]} · {texts[3]}"], wanted, path)
                    for texts, wanted, path in rows]
        columns = 2
        same = (not fresh and self.details_for == (item.key, tab)
                and self.table.topLevelItemCount() == len(rows))
        self.table.blockSignals(True)
        if not same:
            self.table.clear()
            self.table.setColumnCount(columns)
            for number, (texts, wanted, path) in enumerate(rows):
                line = QTreeWidgetItem(texts)
                for column, text in enumerate(texts):
                    line.setToolTip(column, text)
                if tab != "info":
                    line.setTextAlignment(1, Qt.AlignRight | Qt.AlignVCenter)
                if wanted is not None:
                    line.setCheckState(0, Qt.Checked if wanted else Qt.Unchecked)
                    line.setData(0, Qt.UserRole, (number, path))
                self.table.addTopLevelItem(line)
            head = self.table.header()
            head.setStretchLastSection(tab == "info")
            head.setSectionResizeMode(0, head.ResizeMode.Interactive if tab == "info"
                                      else head.ResizeMode.Stretch)
            head.setSectionResizeMode(1, head.ResizeMode.Stretch if tab == "info"
                                      else head.ResizeMode.ResizeToContents)
            if tab == "info":
                self.table.setColumnWidth(0, 80)
        else:
            for number, (texts, _, _) in enumerate(rows):
                for column, text in enumerate(texts):
                    self.table.topLevelItem(number).setText(column, text)
        self.table.blockSignals(False)
        self.details_for = (item.key, tab)

    def toggle_file(self, line, column):
        data = line.data(0, Qt.UserRole)
        if column or not data:
            return
        layout = self.service.engine.handles[self.rows.current].torrent_file().layout()
        for index in range(layout.num_files()):
            if layout.file_path(index) == data[1]:
                self.service.engine.want(self.rows.current, index, line.checkState(0) == Qt.Checked)

    def open_path(self, path):
        """Фото, видео, PDF и прочее наше открываем сами; незнакомое только показываем."""
        what = kind_of(path)
        if os.path.isfile(path) and what and what != "torrent":
            open_viewer(self.host, what, path)
        elif self.host is not None:
            self.host.reveal_path(Path(path))

    def open_file(self, line):
        data, item = line.data(0, Qt.UserRole), self.item()
        if data and item:
            self.open_path(os.path.join(item.folder, data[1]))

    def open_item(self, key):
        item = self.item(key)
        if not item:
            return
        if item.held:
            return self.ask_files(key)
        files = self.service.engine.files(key)
        wanted = [f for f in files if f[3]]
        self.open_path(os.path.join(item.folder, wanted[0][0] if len(files) == 1 and wanted
                                    else item.name))

    # --- действия ---------------------------------------------------------------
    def act(self, action):
        if self.item():
            action(self.service.engine, self.rows.current)
            self.refresh()

    def pause(self):
        item = self.item()
        if item and not item.held:  # ждущая выбора и так ничего не качает
            self.act(lambda e, k: e.pause(k))

    def resume(self):
        item = self.item()
        if item and item.held:
            return self.ask_files(item.key)
        self.act(lambda e, k: e.resume(k))

    def toggle(self):
        item = self.item()
        if item:
            self.resume() if item.paused else self.pause()

    def remove(self):
        item = self.item()
        if not item:
            return
        choice = ask(self, "Убрать из списка?", item.name,
                     [("wipe", "И удалить файлы"), ("keep", "Файлы оставить")], "torrent")
        if choice:
            self.service.engine.remove(item.key, choice == "wipe")
            self.rows.current = ""
            self.refresh()

    def show_folder(self):
        item = self.item()
        if self.host is None:
            return
        folder = Path(item.folder if item else self.service.save_folder())
        target = folder / item.name if item else folder
        self.host.reveal_path(target if target.exists() else folder)

    def item_menu(self, key, point):
        self.pick(key)
        menu = round_menu(QMenu(self))
        entries = [("Продолжить", self.resume), ("Пауза", self.pause),
                   ("Открыть", lambda: self.open_item(key)),
                   ("Показать в папке", self.show_folder),
                   ("Перепроверить файлы", lambda: self.act(lambda e, k: e.recheck(k))),
                   ("Скопировать хэш", lambda: QApplication.clipboard().setText(key)),
                   ("Убрать…", self.remove)]
        actions = {menu.addAction(name): slot for name, slot in entries}
        dress(menu)
        chosen = menu.exec(point)
        if chosen:
            actions[chosen]()

    def limits(self):
        if self.popup.isVisible():
            return self.popup.hide()
        self.popup.open(QRect(self.speed_key.mapTo(self, QPoint()), self.speed_key.size()))

    def choose_folder(self):
        path = QFileDialog.getExistingDirectory(self, "Куда качать", self.service.save_folder())
        if path:
            self.service.engine.set("save_path", path)

    # --- добавить ---------------------------------------------------------------
    def load(self, source):
        if not self.service:
            return
        from ..torrent import engine
        try:
            params = engine.parse(source)
            name, files = engine.contents(params)
        except ValueError as error:
            return self.say(str(error).capitalize())
        core = self.service.engine
        known = core.known(params)
        if known:
            self.say("Эта загрузка уже в списке")
            self.rows.current = known
            self.refresh()
            return self.pick(known)
        choice, dialog, found = self.ask_new(source, name, files)
        if choice not in (QDialog.Accepted, BARE):
            return
        hold = choice == BARE
        if found is not None:
            params.ti = found  # список уже получен — второй раз не спрашиваем
        try:
            key = core.add(params, dialog.folder.text().strip() or self.service.save_folder(),
                           None if hold else dialog.priorities(),
                           not hold and not dialog.start.isChecked(),
                           dialog.sequential.isChecked(), hold=hold)
        except (OSError, RuntimeError):
            return self.say("Не получилось добавить: проверь папку")
        self.refresh()
        self.rows.current = key
        self.pick(key)
        if source.startswith("magnet:") and self.isVisible():
            self.rows.coming = key  # строка появится из пылинок
            self.rows.update()
            QTimer.singleShot(60, lambda: self.sprinkle(source, key))  # ждём раскладку

    def ask_new(self, source, name, files):
        """Окно добавления. → (чем закрыли, окно, описание раздачи, если пришло по magnet)."""
        core = self.service.engine
        folder = self.service.save_folder()
        if files or not source.startswith("magnet:"):
            dialog = AddDialog(self, name, files, folder)
            return dialog.exec(), dialog, None
        try:
            handle, spare = core.peek(source)
        except (OSError, RuntimeError):
            dialog = AddDialog(self, name, [], folder)
            return dialog.exec(), dialog, None
        found = []

        def look():
            ti, title, listed, peers = core.peeked(handle)
            if ti is not None:
                found[:] = [ti]
            return title, listed, peers

        try:
            dialog = AddDialog(self, name, [], folder, peek=look)
            choice = dialog.exec()
            dialog.clock.stop()
        finally:
            core.unpeek(handle, spare)
        return choice, dialog, found[0] if found else None

    def ask_files(self, key):
        """Выбор файлов у загрузки, которую добавили без списка."""
        core, item = self.service.engine, self.item(key)
        if self.asking or not item or not item.held:
            return
        ti, name, files, _ = core.peeked(core.handles[key])
        if ti is None:
            return self.say("Список файлов ещё не пришёл")
        self.asking = True
        dialog = AddDialog(self, name, files, item.folder, held=True)
        choice = dialog.exec()
        self.asking = False
        if key not in core.handles:
            return
        if choice == DROP:
            core.remove(key)
        elif choice == QDialog.Accepted:
            try:
                core.release(key, dialog.priorities(), dialog.folder.text().strip(),
                             not dialog.start.isChecked(), dialog.sequential.isChecked())
            except (OSError, RuntimeError):
                self.say("Не получилось начать: проверь папку")
        self.refresh()

    def sprinkle(self, link, key):
        number = next((n for n, i in enumerate(self.rows.items) if i.key == key), None)
        if number is None or self.rows.coming != key or not self.isVisible():
            return self.arrived()
        self.scroll.ensureVisible(0, number * ROW + ROW // 2, 0, ROW // 2)
        box = QRect(6, number * ROW + 3, self.rows.width() - 12, ROW - 12)
        self.rows.coming = ""
        shot = self.rows.grab(box)
        self.rows.coming = key
        spot = QRectF(self.rows.mapTo(self, box.topLeft()), box.size())
        if self.dust:
            self.dust.stop()
            self.rows.coming = key
        self.dust = Dust(self, link, shot, spot, self.arrived)

    def arrived(self):
        self.dust = None
        self.rows.coming = ""
        self.rows.update()

    def add_magnet(self):
        clip = QApplication.clipboard().text().strip()
        box = Sheet(self, "Magnet-ссылка", 460, "torrent")
        field = QLineEdit(clip if clip.startswith("magnet:") else "")
        field.setPlaceholderText("magnet:?xt=…")
        field.setAccessibleName("Ссылка")
        field.setMinimumHeight(40)
        field.returnPressed.connect(box.accept)
        box.body.addWidget(field)
        box.foot(pill("Отмена", box.reject), pill("Добавить", box.accept, "go"))
        field.setFocus()
        if box.exec() == QDialog.Accepted and field.text().strip():
            self.load(field.text().strip())

    def paste(self):
        text = QApplication.clipboard().text().strip()
        if text.startswith("magnet:?"):
            self.load(text)

    def browse(self):
        path, _ = QFileDialog.getOpenFileName(self, "Открыть торрент", os.path.expanduser("~"),
                                              "Торренты (*.torrent)")
        if path:
            self.load(path)

    def create(self):
        folder = os.path.expanduser("~")
        box = Sheet(self, "Создать торрент", 460, "torrent_file")
        kind = ModeSwitch((("file", "Из файла"), ("folder", "Из папки")), marks=False,
                          name="Из чего").fit(36)
        kind.changed.connect(kind.select)
        box.body.addWidget(kind, 0, Qt.AlignLeft)
        field = QPlainTextEdit()
        field.setPlaceholderText("Адреса трекеров, по одному в строке (можно пусто)")
        field.setFixedHeight(96)
        box.body.addWidget(field)
        box.foot(pill("Отмена", box.reject), pill("Выбрать и создать", box.accept, "go"))
        if box.exec() != QDialog.Accepted:
            return
        if kind.key() == "file":
            source, _ = QFileDialog.getOpenFileName(self, "Файл", folder)
        else:
            source = QFileDialog.getExistingDirectory(self, "Папка", folder)
        if not source:
            return
        target, _ = QFileDialog.getSaveFileName(self, "Куда сохранить торрент",
                                                source.rstrip("/\\") + ".torrent",
                                                "Торрент (*.torrent)")
        if not target:
            return
        trackers = field.toPlainText()
        self.say("Считаю контрольные суммы…")

        def work():
            from ..torrent import engine
            try:
                engine.create(source, target, [t.strip() for t in trackers.split() if t.strip()])
                error = ""
            except Exception:
                error = "Не получилось создать торрент"
            try:
                self.made.emit(target, error)
            except RuntimeError:
                pass

        threading.Thread(target=work, daemon=True).start()

    def created(self, target, error):
        if error:
            return self.say(error)
        self.say("Торрент сохранён")
        if self.host is not None:
            self.host.reveal_path(Path(target))

    def dropEvent(self, event):
        for url in event.mimeData().urls():
            text = url.toString()
            if text.startswith("magnet:"):
                self.load(text)
            elif url.toLocalFile().lower().endswith(".torrent"):
                self.load(url.toLocalFile())
        event.acceptProposedAction()

    def dragEnterEvent(self, event):
        if any(u.toString().startswith("magnet:") or u.isLocalFile()
               for u in event.mimeData().urls()):
            event.acceptProposedAction()

    def present(self):
        super().present()
        if self.service:
            self.refresh()

    def lovi_entries(self):
        return []

    def lovi_menu(self):
        menu = round_menu(QMenu(self))
        actions = {menu.addAction("Открывать .torrent и magnet в LOVI…"): self.make_default,
                   menu.addAction("Окно LOVI Studio"): self.main_window}
        dress(menu)
        chosen = menu.exec(self.lovi.mapToGlobal(self.lovi.rect().bottomLeft()))
        if chosen:
            actions[chosen]()

    def closeEvent(self, event):
        """Идут загрузки, а кроме этого окна программы на экране нет — не бросаем молча."""
        host = self.host
        if (host is not None and self.service and not host.tray and not host.isVisible()
                and self.service.busy() and not getattr(host, "quitting", False)):
            choice = ask(self, "Загрузки идут",
                         "Если закрыть, они остановятся до следующего запуска.",
                         [("close", "Закрыть всё равно"), ("hide", "Свернуть и качать")], "torrent")
            if choice != "close":
                event.ignore()
                if choice == "hide":
                    self.showMinimized()
                return
        super().closeEvent(event)
