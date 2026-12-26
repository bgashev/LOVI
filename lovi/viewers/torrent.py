"""Торрент: добавить .torrent или magnet, следить за загрузкой, управлять."""
import os
import threading
from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QKeySequence, QLinearGradient, QPainter, QShortcut
from PySide6.QtWidgets import (QApplication, QDialog, QFileDialog, QHBoxLayout,
                               QLineEdit, QMenu, QPlainTextEdit, QScrollArea,
                               QStackedWidget, QVBoxLayout, QWidget)

from ..editor.controls import IconButton
from ..screenrec.keys import Key, ModeSwitch
from ..menusigns import dress
from ..widgets import T, label, round_menu
from .. import haze
from . import kind_of
from .archive import weight
from .base import ViewerWindow
from .dust import Dust
from .pdfview import Cap
from .sheet import Sheet, ask, pill, scrollbar
from .stage import Pill
from .torrent_add import BARE, DROP, AddDialog
from .torrent_list import ROW, Rows
from .torrent_parts import Empty, Limits, Speed
from .torrent_side import Offer, Side, Undo, when

SORTS = (("queue", "По очереди"), ("name", "По имени"), ("share", "Почти готовые"), ("size", "Большие"), ("added", "Новые"))


class Haze(QWidget):
    """Лента уходит под кнопки и тает в фоне окна, а не обрывается ровной кромкой."""
    HIGH = 128

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def paintEvent(self, _):
        veil, colour = QLinearGradient(0, 0, 0, self.height()), QColor(T["bg"])
        for n in range(11):                 # плавный разгон: ни начала, ни конца у дымки не видно
            t = n / 10
            k = min(1.0, t / .86)
            colour.setAlphaF(k * k * (3 - 2 * k))
            veil.setColorAt(t, colour)
        QPainter(self).fillRect(self.rect(), veil)


class Dock(QWidget):
    """Кнопки внизу висят над лентой. Ширина ровно по кнопкам: рядом с ними строки нажимаются."""

    def __init__(self, parent, *caps):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        for cap in caps:
            row.addWidget(cap)

    def event(self, event):
        done = super().event(event)
        if event.type() == QEvent.LayoutRequest:
            self.fit()
        return done

    def fit(self):
        home = self.parentWidget()
        self.adjustSize()
        self.move((home.width() - self.width()) // 2, home.height() - self.height() - 6)


class Viewer(ViewerWindow):
    kind = "torrent"
    made = Signal(str, str)
    least = (800, 600)
    usual = (1000, 700)

    def __init__(self, host=None, home=None):
        super().__init__(host, home)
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
        self.service.said.connect(self.say)
        for keys, slot in (("Ctrl+M", self.add_magnet), ("Delete", self.remove), ("Space", self.toggle),
                           (QKeySequence.Paste, self.paste), ("Ctrl+F", self.find), ("Ctrl+Z", self.bring_back)):
            QShortcut(QKeySequence(keys), self, activated=slot)
        self.refresh()
        self.rows.setFocus()

    def build(self):
        for item in self.header.findChildren(IconButton):
            item.hide()  # «Открыть» переезжает на общую капсулу в шапке
        self.actions_row.addWidget(Pill(
            Key("plus", "Открыть .torrent · Ctrl+O", self.browse, wide=36, tall=32),
            Key("magnet", "Magnet-ссылка · Ctrl+M", self.add_magnet, wide=36, tall=32),
            Key("box", "Создать торрент", self.create, wide=36, tall=32)))

        # главное здесь — добавить загрузку, а меню «В LOVI» тихое
        self.lovi.setStyleSheet(f"QPushButton {{ min-height: 34px; max-height: 34px; border-radius: 17px; padding: 0 14px; background: {T['card']}; color: {T['fg']}; }}"
                                f"QPushButton:hover {{ background: {T['soft']}; }}")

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
        self.offer = Offer(self.take_offer, self.drop_offer)
        self.offered, self.refused = "", set()
        column.addWidget(self.offer)
        self.filter = ModeSwitch((("all", "Все"), ("down", "Качаются"), ("done", "Готовые"),
                                  ("pause", "Пауза")), marks=False, name="Какие загрузки").fit()
        self.filter.setFocusPolicy(Qt.NoFocus)          # иначе при открытии окна он стоит в рыжей рамке
        self.filter.changed.connect(lambda key: (self.filter.select(key), self.refresh()))
        filters = QHBoxLayout()
        filters.setContentsMargins(6, 0, 0, 4)
        filters.setSpacing(0)
        filters.addWidget(self.filter)
        filters.addSpacing(10)
        filters.addStretch(1)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Найти")
        self.search.setAccessibleName("Найти загрузку")
        self.search.setClearButtonEnabled(True)
        self.search.setFixedHeight(38)
        self.search.setMinimumWidth(90)
        self.search.setMaximumWidth(200)
        self.search.setStyleSheet(f"QLineEdit {{ background: {T['soft']}; color: {T['fg']}; border: none; border-radius: 19px; padding: 0 14px; font-size: 13px; }}")
        self.search.textChanged.connect(lambda _: self.refresh())
        filters.addWidget(self.search, 20)
        self.list_cap = Cap(self)
        self.sort_key = Key("order", "Порядок", self.sort_menu, wide=36, tall=30)
        self.all_key = Key("pause", "Пауза для всех", self.toggle_all, wide=36, tall=30)
        self.list_cap.add(self.sort_key, self.all_key)
        filters.addWidget(self.list_cap)
        column.addLayout(filters)
        self.rows = Rows()
        self.rows.picked.connect(self.pick)
        self.rows.opened.connect(self.open_item)
        self.rows.menu.connect(self.item_menu)
        self.rows.many.connect(self.chose)
        self.rows.act.connect(self.row_act)
        self.rows.moved.connect(lambda keys: (self.service.engine.reorder(keys), self.refresh()))
        self.scroll = scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.rows)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget "
                             "{ background: transparent; border: none; }" + scrollbar())
        column.addWidget(scroll, 1)
        line.addLayout(column, 1)
        self.details = Side(self.unpick)
        self.details.tab.changed.connect(lambda key: (self.details.turn(key), self.fill_details()))
        self.details.files.ranked.connect(self.rank)
        self.details.files.watch.connect(self.watch)
        self.details.files.opened.connect(lambda path: self.item() and self.open_path(os.path.join(self.item().folder, path)))
        self.details.facts.pressed.connect(self.fact)
        self.watching = {}                  # что готовим к просмотру: (ключ, номер файла) → путь
        beside = QVBoxLayout()
        beside.setContentsMargins(0, 0, 0, 80)      # подробности кончаются над кнопками
        beside.addWidget(self.details)
        line.addLayout(beside)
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
        self.haze = Haze(self)
        self.dock = Dock(self, self.own_cap, self.all_cap)
        self.scroll.viewport().installEventFilter(self)
        self.toast = Undo(self, self.service)
        self.popup = Limits(self, self.service.engine, self.service.save_folder, self.choose_folder)
        for item in (*self.header.findChildren(Key), *self.findChildren(Key)):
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

    def listed(self):
        """Что показать: фильтр, поиск и порядок."""
        mode, asked, sort = self.filter.key(), self.search.text().strip().casefold(), self.service.engine.config["sort"]
        items = [i for i in self.service.items if (mode == "all" or mode == "down" and not (i.finished or i.paused)
                 or mode == "done" and i.finished or mode == "pause" and i.paused) and asked in i.name.casefold()]
        order = {"name": lambda i: i.name.casefold(), "share": lambda i: (i.finished, -i.progress), "size": lambda i: -i.size, "added": lambda i: -i.added}.get(sort)
        self.rows.movable = sort == "queue" and mode in ("all", "down") and not asked
        self.rows.note = "Ничего не нашлось" if asked else "Здесь пока пусто"
        return sorted(items, key=order) if order else items

    def refresh(self):
        if not self.service or not self.isVisible():
            return
        if self.rows.held:                  # строку тащат мышью: список сейчас главнее движка
            return
        self.service.refresh()
        self.rows.set(self.listed())
        self.pages.setCurrentIndex(0 if self.service.items or self.rows.rows or self.offered else 1)
        self.lay_haze()
        self.own_cap.setVisible(bool(self.service.items))
        self.all_cap.setVisible(bool(self.service.items))       # пустому списку скорость ни к чему
        ready = next((i.key for i in self.service.items
                      if i.held and i.has_info and i.key not in self.asked), "")
        if ready and not self.asking and self.dust is None:
            self.asked.add(ready)  # список пришёл — спросить один раз самим
            QTimer.singleShot(0, lambda: self.ask_files(ready))
        self.fit_search()
        if self.item() is None:
            self.rows.current = ""
            self.details.open(False)
        else:
            self.fill_details()
        self.serve_watching()
        self.sync_keys()

    def fit_search(self):
        """В узком месте поиск уступает: список с подробностями важнее, а по Ctrl+F он вернётся."""
        room = self.pulse.width() - self.filter.width() - self.list_cap.sizeHint().width() - 30
        self.search.setVisible(room >= 90 and (len(self.service.items) > 3 or bool(self.search.text()) or self.search.hasFocus()))

    def chosen(self):
        """Ключи, к которым относится действие."""
        keys = [i.key for i in self.rows.items if i.key in self.rows.chosen]
        return keys or [k for k in (self.rows.current,) if k]

    def picked_items(self):
        keys = set(self.chosen())
        return [i for i in self.service.items if i.key in keys]

    def sync_keys(self):
        items, count = self.picked_items(), len(self.service.items)
        paused = bool(items) and all(i.paused or i.held or i.error for i in items)
        self.pause_key.mark = "play" if paused else "pause"
        self.pause_key.name("Продолжить · Пробел" if paused else "Пауза · Пробел")
        for key in (self.pause_key, self.drop_key):
            key.setEnabled(bool(items))
        self.pause_key.update()
        halted = self.service.all_paused()
        self.all_key.mark = "play" if halted else "pause"
        self.all_key.name("Продолжить все" if halted else "Пауза для всех")
        self.all_key.setEnabled(any(not i.finished for i in self.service.items))
        self.all_key.update()
        self.name.setText(f"выбрано: {len(items)} из {count}" if len(items) > 1 else "")

    def chose(self):
        """Выбрали несколько или никого: подробности — только у одной."""
        if len(self.rows.chosen) == 1:
            return self.pick(next(iter(self.rows.chosen)))
        self.details.open(False)
        self.sync_keys()

    def unpick(self):
        self.rows.current = ""
        self.details.open(False)
        self.sync_keys()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if getattr(self, "dock", None):
            self.dock.fit()
            self.lay_haze()
        if getattr(self, "details", None):
            self.details.fit(372 if self.width() >= 1100 else 330)
            self.popup.hide()
            if self.toast.isVisible():
                self.toast.fit()

    def lay_haze(self):
        view = self.scroll.viewport()
        spot = view.mapTo(self, QPoint(0, 0))
        self.haze.setGeometry(spot.x() - 4, self.height() - Haze.HIGH, view.width() + 8, Haze.HIGH)
        self.haze.setVisible(self.pages.currentIndex() == 0 and bool(self.rows.items))

    def eventFilter(self, watched, event):
        if watched is self.scroll.viewport() and event.type() == QEvent.Resize:   # выехали подробности: лента уже
            self.lay_haze()
        return super().eventFilter(watched, event)

    def pick(self, key):
        item = self.item(key)
        if not item:
            return
        self.details.name(item.name)
        self.fill_details()
        self.details.open(True)
        self.sync_keys()

    def fill_details(self):
        item = self.item()
        if not item:
            return
        engine, side = self.service.engine, self.details
        tab = side.tab.key()
        side.name(item.name)
        side.pieces.put(engine.pieces(item.key))
        if tab == "files":
            found = engine.files(item.key)
            paths = [path.replace("\\", "/") for path, *_ in found]
            # общая папка раздачи уже в заголовке — в узкой карточке её не повторяем
            shared = len({p.split("/", 1)[0] for p in paths}) == 1 and all("/" in p for p in paths)
            side.files.put([(name.split("/", 1)[1] if shared else name, path, size, done, rank, index)
                            for name, (path, size, done, rank, index) in zip(paths, found)],
                           {n: engine.readiness(key, n) for key, n in self.watching if key == item.key})
        elif tab == "peers":
            side.peers.put([(ip, client, f"↓ {weight(down)}/с" if down >= 1024 else f"{progress * 100:.0f}%", "")
                            for ip, client, progress, down, _ in sorted(engine.peers(item.key), key=lambda p: -p[3])])
        else:
            side.facts.put([(item.folder, "Папка", "", "folder"), (weight(item.size), "Размер", "", ""),
                            (weight(item.received), "Скачано", "", ""), (weight(item.sent), "Роздано", f"рейтинг {item.ratio:.2f}".replace(".", ","), ""),
                            (f"{item.peers}, из них с полным набором {item.seeds}", "Участников на связи", "", ""),
                            (when(item.added), "Добавлено", "", ""),
                            ("Включено" if item.sequential else "Выключено", "Качать по порядку", "", "order"),
                            ("Скопировать magnet-ссылку", "Чтобы поделиться", "", "magnet"), ("Перепроверить файлы", "Если что-то не открывается", "", "check")])

    def fact(self, what):
        item = self.item()
        if not item:
            return
        engine = self.service.engine
        if what == "folder":
            self.show_folder()
        elif what == "order":
            self.act(lambda e, k: e.set_sequential(k, not item.sequential))
        elif what == "check":
            self.act(lambda e, k: e.recheck(k))
        elif what == "magnet":
            link = engine.magnet(item.key)
            self.refused.add(link)
            QApplication.clipboard().setText(link)
            self.say("Ссылка скопирована")

    # --- файлы: важность и просмотр ---
    def rank(self, index, level):
        self.service.engine.rank(self.rows.current, index, level)
        self.watching = {k: v for k, v in self.watching.items() if k != (self.rows.current, index) or level}
        self.fill_details()

    def watch(self, index):
        """Смотреть, пока качается: сначала подтянуть начало и конец файла."""
        key, engine = self.rows.current, self.service.engine
        path = next(f[0] for f in engine.files(key) if f[4] == index)
        engine.watch(key, index)
        self.watching[key, index] = os.path.join(self.item(key).folder, path)
        self.serve_watching()
        self.fill_details()

    def serve_watching(self):
        engine = self.service.engine
        for (key, index), path in list(self.watching.items()):
            if key not in engine.handles:
                del self.watching[key, index]
            elif engine.readiness(key, index) >= 1 and os.path.isfile(path):
                del self.watching[key, index]
                self.open_path(path)

    def open_path(self, path):
        """Фото, видео, PDF и прочее наше открываем сами; незнакомое только показываем."""
        what = kind_of(path)
        if os.path.isfile(path) and what and what != "torrent":
            self.show_other(what, path)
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
        if len(files) == 1 and wanted and not item.finished:       # одно видео: смотрим прямо сейчас
            if kind_of(files[0][0]) == "player":
                self.rows.current = key
                self.pick(key)
                return self.watch(files[0][4])
            return self.say("Ещё качается")
        self.open_path(os.path.join(item.folder, wanted[0][0] if len(files) == 1 and wanted
                                    else item.name))

    def take_files(self, paths):
        for path in paths:
            self.load(path)

    # --- действия ---------------------------------------------------------------
    def act(self, action, keys=None):
        for key in keys or self.chosen():
            if key in self.service.engine.handles:
                action(self.service.engine, key)
        self.refresh()

    def pause(self):
        self.act(lambda e, k: e.pause(k), [i.key for i in self.picked_items() if not i.held])     # ждущая выбора и так ничего не качает

    def resume(self):
        items = self.picked_items()
        if len(items) == 1 and items[0].held:
            return self.ask_files(items[0].key)
        self.act(lambda e, k: e.resume(k), [i.key for i in items if not i.held])

    def toggle(self):
        items = self.picked_items()
        if items:
            self.resume() if all(i.paused or i.held or i.error for i in items) else self.pause()

    def toggle_all(self):
        self.service.pause_all(not self.service.all_paused())
        self.refresh()

    def row_act(self, what, key):
        """Кнопка на строке. Если строка среди выбранных — действие для всех выбранных."""
        if key not in self.rows.chosen or len(self.rows.chosen) < 2:
            keys = [key]
        else:
            keys = self.chosen()
        if what == "files":
            self.ask_files(key)
        elif what == "open":
            self.open_item(key)
        elif what == "folder":
            self.show_folder(key)
        elif what == "remove":
            self.remove(keys)
        else:
            self.act(lambda e, k: e.resume(k) if what == "resume" else e.pause(k), keys)

    def remove(self, keys=None):
        """Без вопросов: убрали сразу, а передумать можно несколько секунд."""
        keys = keys or self.chosen()
        items = [i for i in self.service.items if i.key in keys]
        if not items:
            return
        for item in items[:6]:
            row = self.rows.rows.get(item.key)
            if row is not None and haze.puff(self.rows, self.rows.box(row), quick=True):
                self.rows.rows.pop(item.key)         # строка ушла дымом: гаснуть ей уже незачем, остальные подъедут
        self.service.put_away([i.key for i in items])
        self.rows.current = ""
        self.details.open(False)
        name = f"«{items[0].name}»" if len(items) == 1 else f"загрузок: {len(items)}"
        self.toast.say(f"Убрал {name}, файлы на месте", any(i.done for i in items))
        self.refresh()

    def bring_back(self):
        if self.service.away:
            self.toast.undo()

    def find(self):
        if self.width() < 1000 and self.rows.current:
            self.unpick()
            self.details.setFixedWidth(0)
            self.details.hide()
        self.search.show()
        self.search.setFocus()
        self.search.selectAll()

    def sort_menu(self):
        menu = round_menu(QMenu(self))
        now = self.service.engine.config["sort"]
        actions = {}
        for key, name in SORTS:
            one = menu.addAction(name)
            one.setCheckable(True)
            one.setChecked(key == now)
            actions[one] = key
        chosen = menu.exec(self.sort_key.mapToGlobal(QPoint(0, self.sort_key.height() + 6)))
        if chosen:
            self.service.engine.set("sort", actions[chosen])
            self.refresh()

    # --- magnet в буфере ---
    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.ActivationChange and self.isActiveWindow() and self.service and hasattr(self, "offer"):
            QTimer.singleShot(120, self.look_clipboard)

    def look_clipboard(self):
        """Человек скопировал magnet и открыл торрент: предложить, но не добавлять самим."""
        text = QApplication.clipboard().text().strip()
        if text == self.offered:
            return
        good = text.startswith("magnet:?") and len(text) < 20000 and text not in self.refused
        if good:
            from ..torrent import engine
            try:
                params = engine.parse(text)
                good = not self.service.engine.known(params)
            except ValueError:
                good = False
        if good:
            self.offered = text
            self.pages.setCurrentIndex(0)
            self.lay_haze()
            self.offer.open(True, params.name or "Magnet-ссылка")
        elif self.offered:
            self.offered = ""
            self.offer.open(False)

    def drop_offer(self):
        self.refused.add(self.offered)
        self.offered = ""
        self.offer.open(False)
        self.refresh()

    def take_offer(self):
        link = self.offered
        self.drop_offer()
        self.load(link)

    def show_folder(self, key=None):
        item = self.item(key)
        if self.host is None:
            return
        folder = Path(item.folder if item else self.service.save_folder())
        target = folder / item.name if item else folder
        self.host.reveal_path(target if target.exists() else folder)

    def item_menu(self, key, point):
        self.sync_keys()
        many, item = len(self.rows.chosen) > 1, self.item(key)
        if not many:
            self.pick(key)
        menu = round_menu(QMenu(self))
        entries = [("Продолжить", self.resume) if all(i.paused or i.held or i.error for i in self.picked_items()) else ("Пауза", self.pause)]
        if any(not i.finished for i in self.picked_items()):
            entries.append(("Качать первым", lambda: (self.service.engine.first(self.chosen()), self.refresh())))
        if not many:
            entries += [("Открыть", lambda: self.open_item(key)), ("Показать в папке", self.show_folder),
                        ("Скопировать magnet-ссылку", lambda: self.fact("magnet")), ("Перепроверить файлы", lambda: self.fact("check"))]
        entries.append(("Убрать", self.remove))
        actions = {menu.addAction(name): slot for name, slot in entries}
        dress(menu)
        chosen = menu.exec(point)
        if chosen and (many or item):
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
            self.search.clear()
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
        self.scroll.ensureVisible(0, number * ROW + ROW // 2, 0, ROW // 2 + 70)
        row = self.rows.rows[key]
        row.y, row.seen = row.goal, 1.0
        box = QRect(6, number * ROW + 3, self.rows.width() - 12, ROW - 10)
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
