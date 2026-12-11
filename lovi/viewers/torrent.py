"""LOVI Торрент: добавить .torrent или magnet, следить за загрузкой, управлять."""
import os
import threading
import time
from pathlib import Path

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QKeySequence, QLinearGradient, QPainterPath, QPen, QShortcut
from PySide6.QtWidgets import (QApplication, QDialog, QFileDialog, QHBoxLayout,
                               QInputDialog, QMenu, QMessageBox, QScrollArea,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from ..editor.controls import ICONS, IconButton
from ..parts import font
from ..screenrec.tiles import icon as draw
from ..touchpad.page import Switch
from ..toolparts import painter
from ..widgets import T, Segmented, label, round_menu
from . import kind_of, open_viewer
from .archive import weight
from .base import ViewerWindow
from .dust import Dust
from .torrent_add import BARE, DROP, AddDialog

ICONS.update({
    "magnet": '<path d="M6 4v8a6 6 0 0 0 12 0V4M6 8h4M14 8h4M10 4v8a2 2 0 0 0 4 0V4M6 4h4M14 4h4"/>',
    "speed": '<path d="M4 17a8 8 0 1 1 16 0M12 17l4-5"/>',
})
ROW = 66
BUSY = ("search", "meta", "wait", "check", "load")  # стадии, где полоса живая


def eta(seconds):
    if seconds is None or seconds > 30 * 86400:
        return ""
    seconds = int(seconds)
    if seconds >= 86400:
        return f"ещё {seconds // 86400} д {seconds % 86400 // 3600} ч"
    if seconds >= 3600:
        return f"ещё {seconds // 3600} ч {seconds % 3600 // 60} мин"
    return f"ещё {seconds // 60} мин" if seconds >= 60 else f"ещё {seconds} с"


class Pulse(QWidget):
    """Живой график скорости: что качается и что раздаётся."""

    def __init__(self, service):
        super().__init__()
        self.service = service
        self.setFixedHeight(92)

    def paintEvent(self, _):
        p = painter(self)
        box = QRectF(self.rect()).adjusted(14, 0, -14, -4)
        shape = QPainterPath()
        shape.addRoundedRect(box, 20, 20)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawPath(shape)
        p.setClipPath(shape)
        down, up = self.service.down, self.service.up
        top = max(100 * 1024, max(down), max(up))

        def line(values):
            path = QPainterPath()
            step = box.width() / (len(values) - 1)
            points = [(box.left() + i * step, box.bottom() - 4 - (box.height() - 24) * v / top)
                      for i, v in enumerate(values)]
            path.moveTo(*points[0])
            for (x0, y0), (x1, y1) in zip(points, points[1:]):
                middle = (x0 + x1) / 2
                path.cubicTo(middle, y0, middle, y1, x1, y1)
            return path

        area = line(down)
        area.lineTo(box.right(), box.bottom())
        area.lineTo(box.left(), box.bottom())
        fill = QLinearGradient(0, box.top(), 0, box.bottom())
        tint = QColor(T["ac"])
        tint.setAlpha(90)
        fill.setColorAt(0, tint)
        tint = QColor(T["ac"])
        tint.setAlpha(8)
        fill.setColorAt(1, tint)
        p.fillPath(area, fill)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(T["ac"]), 2))
        p.drawPath(line(down))
        p.setPen(QPen(QColor(T["mu"]), 1.2, Qt.DotLine))
        p.drawPath(line(up))
        p.setClipping(False)
        for i, (mark, colour, value, word) in enumerate((
                ("arrow_down", T["ac"], down[-1], "загрузка"), ("up", T["ok"], up[-1], "отдача"))):
            left = box.left() + 16 + i * 210
            spot = QPointF(left + 18, box.top() + 30)
            halo = QColor(colour)
            halo.setAlpha(40)
            p.setPen(Qt.NoPen)
            p.setBrush(halo)
            p.drawEllipse(spot, 18, 18)
            draw(p, mark, spot, colour, 19)
            p.setPen(QColor(T["fg"]))
            p.setFont(font(19))
            p.drawText(QRectF(left + 46, box.top() + 10, 160, 26), Qt.AlignLeft | Qt.AlignVCenter,
                       f"{weight(value)}/с")
            p.setPen(QColor(T["mu"]))
            p.setFont(font(10, False))
            p.drawText(QRectF(left + 46, box.top() + 36, 160, 16), Qt.AlignLeft, word)


class Rows(QWidget):
    """Список загрузок: рисуем сами, полоса прогресса идёт плавно."""
    picked = Signal(str)
    opened = Signal(str)
    menu = Signal(str, object)

    def __init__(self):
        super().__init__()
        self.items, self.current, self.shown = [], "", {}
        self.note = ""
        self.coming = ""  # строка, которую пока рисует «пыльца»
        self.setAccessibleName("Загрузки")
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.update)

    def animate(self):
        """Таймер крутится, только пока что-то происходит и список на экране."""
        wanted = self.isVisible() and any(i.stage in BUSY for i in self.items)
        if wanted and not self.clock.isActive():
            self.clock.start(40)
        elif not wanted:
            self.clock.stop()

    def showEvent(self, _):
        self.animate()

    def hideEvent(self, _):
        self.clock.stop()

    def set(self, items):
        self.items = items
        self.animate()
        self.setMinimumHeight(max(1, len(items) * ROW))
        self.update()

    def at(self, y):
        i = int(y // ROW)
        return self.items[i] if 0 <= i < len(self.items) else None

    def mousePressEvent(self, event):
        item = self.at(event.position().y())
        if item:
            self.current = item.key
            self.picked.emit(item.key)
            self.update()
            if event.button() == Qt.RightButton:
                self.menu.emit(item.key, event.globalPosition().toPoint())

    def mouseDoubleClickEvent(self, event):
        item = self.at(event.position().y())
        if item:
            self.opened.emit(item.key)

    def paintEvent(self, _):
        p = painter(self)
        if not self.items:
            p.setPen(QColor(T["mu"]))
            p.setFont(font(14, False))
            p.drawText(self.rect(), Qt.AlignCenter, self.note)
            return
        for number, item in enumerate(self.items):
            if item.key == self.coming:
                continue
            box = QRectF(0, number * ROW, self.width(), ROW - 8)
            chosen = item.key == self.current
            p.setPen(QPen(QColor(T["ac"]), 1.5) if chosen else Qt.NoPen)
            p.setBrush(QColor(T["card"]))
            p.drawRoundedRect(box.adjusted(1, 1, -1, -1), 16, 16)
            side = 170
            kind = "pause" if item.paused or item.queued else "check" if item.finished \
                else "arrow_down"
            colour = T["bad"] if item.error else T["mu"] if kind == "pause" else \
                T["ok"] if kind == "check" else T["ac"]
            spot = QPointF(box.left() + 30, box.center().y())
            halo = QColor(colour)
            halo.setAlpha(36)
            p.setPen(Qt.NoPen)
            p.setBrush(halo)
            p.drawEllipse(spot, 18, 18)
            draw(p, kind, spot, colour, 18)
            p.setPen(QColor(T["fg"]))
            p.setFont(font(13))
            room = int(box.width() - side - 74)
            p.drawText(QRectF(box.left() + 58, box.top() + 8, room, 20),
                       Qt.AlignLeft | Qt.AlignVCenter,
                       p.fontMetrics().elidedText(item.name, Qt.ElideMiddle, room))
            p.setFont(font(11, False))
            p.setPen(QColor(T["bad" if item.error else "mu"]))
            parts = [item.error or item.label]
            if item.stage in ("search", "meta", "wait", "check"):
                parts[0] += "." * (int(time.monotonic() * 2.5) % 4)
            if item.has_info:
                parts.append(f"{weight(item.done)} из {weight(item.size)}")
            if not (item.paused or item.queued or item.stage in ("search", "check")):
                parts.append(f"пиры {item.peers}, сиды {item.seeds}")
            p.drawText(QRectF(box.left() + 58, box.top() + 28, room, 16),
                       Qt.AlignLeft | Qt.AlignVCenter, "  ·  ".join(parts))
            shown = self.shown.get(item.key, item.progress)
            shown += (item.progress - shown) * .5
            self.shown[item.key] = shown
            track = QRectF(box.left() + 58, box.bottom() - 10, box.width() - 74, 4)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["line"]))
            p.drawRoundedRect(track, 2, 2)
            p.setBrush(QColor(T["mu" if item.paused or item.queued else
                                "ok" if item.finished else "ac"]))
            filled = QRectF(track.left(), track.top(), max(4, track.width() * shown), 4)
            p.drawRoundedRect(filled, 2, 2)
            self.paint_stage(p, item.stage, track, filled)
            right = QRectF(box.right() - side - 16, box.top() + 8, side, 20)
            p.setPen(QColor(T["fg"]))
            p.setFont(font(13))
            p.drawText(right, Qt.AlignRight | Qt.AlignVCenter, f"{item.progress * 100:.1f}%"
                       .replace(".", ","))
            p.setPen(QColor(T["mu"]))
            p.setFont(font(11, False))
            speed = (f"↑ {weight(item.up)}/с" if item.finished else
                     f"↓ {weight(item.down)}/с  {eta(item.eta)}")
            p.drawText(right.translated(0, 20), Qt.AlignRight | Qt.AlignVCenter,
                       "" if item.paused or item.queued else speed)


    def paint_stage(self, p, stage, track, filled):
        """Ищу — бегунок ходит туда-сюда; жду — полоса дышит; качаю — по скачанному бежит блик;
        проверяю — луч проходит всю дорожку слева направо."""
        if stage not in BUSY:
            return
        now = time.monotonic()
        glow = QColor(T["ac"])
        p.save()
        p.setPen(Qt.NoPen)
        if stage in ("search", "meta", "check"):
            share = (now * .6) % 1 if stage == "check" else 1 - abs((now * .8) % 2 - 1)
            wide = track.width() * .16
            left = track.left() + (track.width() - wide) * share
            fade = QLinearGradient(left, 0, left + wide, 0)
            for stop, alpha in ((0, 0), (.5, 255), (1, 0)):
                glow.setAlpha(alpha)
                fade.setColorAt(stop, glow)
            p.setBrush(fade)
            p.drawRoundedRect(QRectF(left, track.top(), wide, 4), 2, 2)
        elif stage == "wait":
            glow.setAlpha(int(30 + 90 * (1 - abs((now * .9) % 2 - 1))))
            p.setBrush(glow)
            p.drawRoundedRect(track, 2, 2)
        else:
            clip = QPainterPath()
            clip.addRoundedRect(filled, 2, 2)
            p.setClipPath(clip)
            x = filled.left() - 70 + (now / 1.6 % 1) * (filled.width() + 70)
            light = QLinearGradient(x, 0, x + 70, 0)
            for stop, alpha in ((0, 0), (.5, 170), (1, 0)):
                light.setColorAt(stop, QColor(255, 255, 255, alpha))
            p.fillRect(QRectF(x, filled.top(), 70, 4), light)
        p.restore()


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
        self.pulse = Pulse(self.service)
        self.root.addWidget(self.pulse)
        row = QHBoxLayout()
        row.setContentsMargins(14, 4, 14, 4)
        row.setSpacing(2)
        self.filter = Segmented([("all", "Все"), ("down", "Качаются"), ("done", "Готовые"),
                                 ("pause", "Пауза")], "all", width=82, track=True)
        self.filter.changed.connect(lambda _: self.refresh())
        row.addWidget(self.filter)
        row.addStretch()
        if self.host is not None and getattr(self.host, "after", None) is not None:
            row.addWidget(self.host.after.dock(self))  # «что сделать после загрузки»
            row.addSpacing(8)
        for icon, title, keys, slot in (("play", "Продолжить", "", self.resume),
                                        ("pause", "Пауза", "Пробел", self.pause),
                                        ("delete", "Убрать", "Del", self.remove),
                                        ("open", "Показать в папке", "", self.show_folder),
                                        ("speed", "Скорость и раздача", "", self.limits)):
            row.addWidget(IconButton(icon, title, keys, slot))
        self.root.addLayout(row)
        self.rows = Rows()
        self.rows.picked.connect(self.pick)
        self.rows.opened.connect(self.open_item)
        self.rows.menu.connect(self.item_menu)
        self.scroll = scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.rows)
        scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget "
                             "{ background: transparent; border: none; }")
        scroll.setContentsMargins(0, 0, 0, 0)
        holder = QVBoxLayout()
        holder.setContentsMargins(14, 0, 14, 8)
        holder.addWidget(scroll)
        self.root.addLayout(holder, 1)
        self.build_details()
        self.action("magnet", "Magnet-ссылка", "Ctrl+M", self.add_magnet)
        self.action("add", "Создать торрент", "", self.create)
        self.service.updated.connect(self.refresh)
        self.made.connect(self.created)
        for keys, slot in (("Ctrl+M", self.add_magnet), ("Delete", self.remove),
                           ("Space", self.toggle), (QKeySequence.Paste, self.paste)):
            QShortcut(QKeySequence(keys), self, activated=slot)
        self.refresh()

    def make_service(self):
        from ..torrent.service import Service
        if self.host is None:
            return Service(self)
        if getattr(self.host, "torrents", None) is None:
            self.host.start_torrents()
        if self.host.torrents is None:
            raise ImportError("libtorrent")
        return self.host.torrents

    def build_details(self):
        self.details = QWidget()
        self.details.setFixedHeight(190)
        box = QVBoxLayout(self.details)
        box.setContentsMargins(14, 0, 14, 12)
        box.setSpacing(6)
        row = QHBoxLayout()
        self.tab = Segmented([("files", "Файлы"), ("peers", "Пиры"), ("info", "Сведения")],
                             "files", width=80, track=True)
        self.tab.changed.connect(lambda _: self.fill_details(True))
        row.addWidget(self.tab)
        row.addStretch()
        self.sequential = Switch("По порядку")
        self.sequential.setFixedWidth(150)
        self.sequential.toggled.connect(
            lambda on: self.act(lambda e, k: e.set_sequential(k, on)))
        row.addWidget(self.sequential)
        box.addLayout(row)
        self.table = QTreeWidget()
        self.table.setRootIsDecorated(False)
        self.table.setHeaderHidden(True)
        self.table.setStyleSheet(
            f"QTreeWidget {{ background: {T['card']}; color: {T['fg']}; border: none; "
            f"border-radius: 14px; padding: 4px; outline: none; }}"
            f"QTreeWidget::item {{ height: 24px; }}"
            f"QTreeWidget::item:selected {{ background: {T['soft']}; color: {T['fg']}; }}")
        self.table.itemChanged.connect(self.toggle_file)
        self.table.itemDoubleClicked.connect(lambda item, _: self.open_file(item))
        box.addWidget(self.table)
        self.root.addWidget(self.details)
        self.details.hide()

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
        self.rows.note = ("Брось сюда .torrent, вставь magnet-ссылку (Ctrl+V) или нажми «Открыть»"
                          if mode == "all" else "Здесь пока пусто")
        self.rows.set(items)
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

    def pick(self, key):
        item = self.item(key)
        if not item:
            return
        self.details.show()
        self.sequential.blockSignals(True)
        self.sequential.setChecked(item.sequential)
        self.sequential.blockSignals(False)
        self.fill_details(True)

    def fill_details(self, fresh=False):
        item = self.item()
        if not item:
            return
        engine, tab = self.service.engine, self.tab.key()
        if tab == "files":
            rows = [([path.replace("\\", "/"), weight(size), f"{done * 100 // max(1, size)}%"],
                     wanted, path) for path, size, done, wanted in engine.files(item.key)]
        elif tab == "peers":
            rows = [([ip, client, f"{progress * 100:.0f}%", f"↓ {weight(down)}/с",
                      f"↑ {weight(up)}/с"], None, None)
                    for ip, client, progress, down, up in engine.peers(item.key)]
        else:
            rows = [([a, b], None, None) for a, b in (
                ("Папка", item.folder), ("Скачано", weight(item.received)),
                ("Роздано", weight(item.sent)), ("Рейтинг", f"{item.ratio:.2f}"),
                ("Хэш", item.key))]
        columns = {"files": 3, "peers": 5, "info": 2}[tab]
        same = (not fresh and self.details_for == (item.key, tab)
                and self.table.topLevelItemCount() == len(rows))
        self.table.blockSignals(True)
        if not same:
            self.table.clear()
            self.table.setColumnCount(columns)
            for number, (texts, wanted, path) in enumerate(rows):
                line = QTreeWidgetItem(texts)
                if wanted is not None:
                    line.setCheckState(0, Qt.Checked if wanted else Qt.Unchecked)
                    line.setData(0, Qt.UserRole, (number, path))
                self.table.addTopLevelItem(line)
            wide = max(200, self.table.width() - 90 * (columns - 1) - 20)
            self.table.setColumnWidth(0, 90 if tab == "info" else
                                      150 if tab == "peers" else wide)
            for column in range(1, columns):
                self.table.setColumnWidth(column, 600 if tab == "info" else
                                          160 if tab == "peers" and column == 1 else 90)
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
        box = QMessageBox(self)
        box.setWindowTitle("Убрать загрузку")
        box.setText(f"Убрать «{item.name}» из списка?")
        keep = box.addButton("Убрать, файлы оставить", QMessageBox.AcceptRole)
        wipe = box.addButton("Убрать и удалить файлы", QMessageBox.DestructiveRole)
        box.addButton("Отмена", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() in (keep, wipe):
            self.service.engine.remove(item.key, box.clickedButton() is wipe)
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
        chosen = menu.exec(point)
        if chosen:
            actions[chosen]()

    def limits(self):
        engine = self.service.engine
        menu = round_menu(QMenu(self))
        actions = {}
        for name, title in (("down_limit", "Лимит скачивания"), ("up_limit", "Лимит раздачи")):
            now = engine.config[name]
            actions[menu.addAction(f"{title}: {f'{now} КБ/с' if now else 'без лимита'}…")] = \
                lambda name=name, title=title: self.ask_limit(name, title)
        stop = menu.addAction("Останавливать после загрузки (не раздавать)")
        stop.setCheckable(True)
        stop.setChecked(engine.config["stop_seeding"])
        actions[stop] = lambda: engine.set("stop_seeding", stop.isChecked())
        actions[menu.addAction("Папка для новых загрузок…")] = self.choose_folder
        chosen = menu.exec(self.cursor().pos())
        if chosen:
            actions[chosen]()

    def ask_limit(self, name, title):
        value, ok = QInputDialog.getInt(self, title, "КБ/с (0 — без лимита):",
                                        self.service.engine.config[name], 0, 1_000_000)
        if ok:
            self.service.engine.set(name, value)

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
        box = QRect(0, number * ROW, self.rows.width(), ROW - 8)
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
        text, ok = QInputDialog.getText(self, "Magnet-ссылка", "Вставь ссылку:",
                                        text=clip if clip.startswith("magnet:") else "")
        if ok and text.strip():
            self.load(text.strip())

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
        box = QMessageBox(self)
        box.setWindowTitle("Создать торрент")
        box.setText("Из чего сделать торрент?")
        one = box.addButton("Из файла", QMessageBox.AcceptRole)
        many = box.addButton("Из папки", QMessageBox.AcceptRole)
        box.addButton("Отмена", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is one:
            source, _ = QFileDialog.getOpenFileName(self, "Файл", folder)
        elif box.clickedButton() is many:
            source = QFileDialog.getExistingDirectory(self, "Папка", folder)
        else:
            return
        if not source:
            return
        target, _ = QFileDialog.getSaveFileName(self, "Куда сохранить торрент",
                                                source.rstrip("/\\") + ".torrent",
                                                "Торрент (*.torrent)")
        if not target:
            return
        trackers, ok = QInputDialog.getMultiLineText(
            self, "Трекеры", "Адреса трекеров, по одному в строке (можно пусто):")
        if not ok:
            return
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
        chosen = menu.exec(self.lovi.mapToGlobal(self.lovi.rect().bottomLeft()))
        if chosen:
            actions[chosen]()

    def closeEvent(self, event):
        """Идут загрузки, а кроме этого окна программы на экране нет — не бросаем молча."""
        host = self.host
        if (host is not None and self.service and not host.tray and not host.isVisible()
                and self.service.busy() and not getattr(host, "quitting", False)):
            box = QMessageBox(self)
            box.setWindowTitle("Загрузки идут")
            box.setText("Если закрыть, загрузки остановятся до следующего запуска.")
            hide = box.addButton("Свернуть и качать", QMessageBox.AcceptRole)
            box.addButton("Закрыть всё равно", QMessageBox.DestructiveRole)
            box.exec()
            if box.clickedButton() is hide:
                event.ignore()
                self.showMinimized()
                return
        super().closeEvent(event)
