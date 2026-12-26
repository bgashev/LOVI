"""Архив, «Опись»: что внутри и сколько весит, распаковка и упаковка, а ещё полная правка
архива: бросить файлы внутрь, вытащить наружу, переложить, переименовать, убрать."""
import math
import os
import shutil
import tempfile
import threading
import time
from pathlib import Path

from PySide6.QtCore import QFile, QMimeData, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QDrag, QKeySequence, QPainterPath, QShortcut
from PySide6.QtWidgets import (QApplication, QFileDialog, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem,
                               QStackedWidget, QVBoxLayout, QWidget)

from ..converter import natural
from ..parts import font
from ..screenrec.keys import Key, ModeSwitch
from ..screenrec.tiles import pixmap_icon
from ..studio import menu
from ..toolparts import painter
from ..touchpad.page import Switch
from ..widgets import T, button, label
from . import KINDS, arc, kind_of
from .archive_parts import (Card, Contents, Ghost, Go, Hollow, Passport, entry as ask_text,
                            kind_name)
from .base import ViewerWindow
from .pdfview import Cap
from .sheet import ask, scrollbar
from .sheet import Face
from .stage import Fader

def weight(size):
    if size < 1024:
        return f"{size} Б"
    for unit in ("КБ", "МБ", "ГБ", "ТБ"):
        size /= 1024
        if size < 1024 or unit == "ТБ":
            return f"{size:.0f} {unit}" if size >= 100 else f"{size:.1f} {unit}".replace(".", ",")


def plural(n, one, few, many):
    if n % 10 == 1 and n % 100 != 11:
        return one
    return few if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14 else many


def children(found, folder):
    """Что лежит в папке архива: [(имя, это папка, запись или None, размер, упаковано)]."""
    inside, prefix = {}, folder + "/" if folder else ""
    for entry in found:
        name = entry.name.replace("\\", "/").rstrip("/")
        if not name.startswith(prefix) or name == folder:
            continue
        head, deeper, _ = name[len(prefix):].partition("/")
        if not head:
            continue
        item = inside.setdefault(head, [head, False, None, 0, 0])
        if deeper or entry.folder:
            item[1] = True
        else:
            item[2] = entry
        item[3] += entry.size
        item[4] += entry.packed or 0
    return sorted(inside.values(), key=lambda i: (not i[1], natural(i[0])))


# программы: при двойном щелчке распаковывается весь архив, чтобы рядом были их файлы (как в Bandizip)
PROGRAMS = (".exe", ".msi", ".bat", ".cmd", ".com", ".command", ".sh", ".pkg")
OUTSIDE = ("pdf",)   # PDF пока в разработке: PDF открывает программа системы


def launchable(name):
    return os.path.splitext(name.rstrip("/"))[1].lower() in PROGRAMS


DRAG_LIMIT = 1024 ** 3  # больше гигабайта тащить мышью долго: окно бы «зависло»




class Tank(QWidget):
    """Пока идёт работа: коробка наполняется волной."""
    stop = Signal()

    def __init__(self):
        super().__init__()
        self.share, self.shown, self.phase = 0.0, 0.0, 0.0
        self.title = ""
        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self.tick)
        self.cancel = button("Остановить", "soft", self.stop.emit)
        self.cancel.setParent(self)
        self.cancel.setFixedSize(130, 34)

    def begin(self, title):
        self.title, self.share, self.shown = title, 0.0, 0.0
        self.timer.start()

    def tick(self):
        self.phase += .06
        self.shown += (self.share - self.shown) * .075
        self.update()

    def resizeEvent(self, _):
        self.cancel.move((self.width() - 130) // 2, self.height() // 2 + 118)

    def paintEvent(self, _):
        p = painter(self)
        side = 160.0
        box = QRectF(self.width() / 2 - side / 2, self.height() / 2 - 120, side, side)
        shape = QPainterPath()
        shape.addRoundedRect(box, 36, 36)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawPath(shape)
        level = box.bottom() - side * self.shown
        wave = QPainterPath()
        wave.moveTo(box.left(), box.bottom())
        high = 6 * (1 - abs(self.shown - .5) * 1.6)
        for step in range(0, 41):
            x = box.left() + side * step / 40
            wave.lineTo(x, level + math.sin(self.phase + step / 6.3) * max(1.0, high))
        wave.lineTo(box.right(), box.bottom())
        wave.closeSubpath()
        p.setBrush(QColor(T["ac"]))
        p.drawPath(wave.intersected(shape))
        p.setPen(QColor(T["on" if self.shown > .55 else "fg"]))
        p.setFont(font(30))
        p.drawText(box, Qt.AlignCenter, f"{round(self.shown * 100)}%")
        p.setPen(QColor(T["fg"]))
        p.setFont(font(15))
        p.drawText(QRectF(0, box.bottom() + 20, self.width(), 24), Qt.AlignCenter, self.title)


LEVELS = (("1", "Быстро"), ("5", "Обычно"), ("9", "Сильно"))


class Viewer(ViewerWindow):
    kind = "archive"
    listed = Signal(str, object, object)
    moved = Signal(float)
    finished = Signal(object, object)
    least = (760, 560)
    usual = (940, 680)

    def __init__(self, host=None, home=None):
        super().__init__(host, home)
        self.found, self.folder, self.password = [], "", ""
        self.stopper, self.thread, self.after = None, None, None
        self.back_to, self.can_write = "", False
        self.sources, self.last_move, self.auto = [], 0.0, False
        self.queue = []  # ждут «Распаковать здесь»
        self.pulled = []  # временные папки с тем, что вытаскивали мышью
        self.mode = ModeSwitch((("inside", "Внутри архива"), ("pack", "Запаковать")), marks={"inside": "folder", "pack": "box"},
                               name="Что делать").fit(36)
        self.mode.changed.connect(self.switch_mode)
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 6)
        top.addStretch()
        top.addWidget(self.mode)
        top.addStretch()
        self.root.addLayout(top)
        self.stack = QStackedWidget()
        self.stack.setStyleSheet("QStackedWidget { background: transparent; }")
        holder = QVBoxLayout()
        holder.setContentsMargins(12, 0, 12, 8)
        holder.addWidget(self.stack)
        self.root.addLayout(holder, 1)
        self.browse_page, self.create_page, self.tank = QWidget(), QWidget(), Tank()
        self.hollow = Hollow(self.hollow_keys())
        for page in (self.browse_page, self.create_page, self.hollow, self.tank):
            self.stack.addWidget(page)
        self.build_browse()
        self.build_create()
        self.ghost = Ghost(self)
        self.tank.stop.connect(self.cancel)
        self.listed.connect(self.show_list)
        self.moved.connect(self.progressed)
        self.finished.connect(self.done)
        for keys, slot in (("Ctrl+N", self.new_archive), ("Ctrl+E", self.extract_all),
                           ("Ctrl+F", self.search.setFocus), ("Ctrl+Shift+N", self.new_folder)):
            QShortcut(QKeySequence(keys), self, activated=slot)
        for item in (*self.findChildren(Key), self.mode):
            item.setFocusPolicy(Qt.NoFocus)  # без рамок фокуса: клавиши работают в списке
        self.retheme()
        self.new_archive()
        self.switch_mode("inside")

    # --- вид --------------------------------------------------------------------------
    def hollow_keys(self):
        self.hollow_go = Go("file", "Открыть архив", self.hollow_main)
        return [self.hollow_go,
                Key("file", "Запаковать файлы", self.add_files),
                Key("folder", "Запаковать папку", self.add_folder)]

    def hollow_main(self):
        if self.mode.key() == "pack":
            return self.add_files()
        self.browse()

    def retheme(self):
        field = (f"QLineEdit {{ background: {T['bg']}; color: {T['fg']}; border: 1.5px solid "
                 f"{T['bg']}; border-radius: 18px; min-height: 33px; padding: 0 12px; }}"
                 f"QLineEdit:focus {{ border-color: {T['ac']}; }}")
        for item in (self.search, self.out_name, self.out_password):
            item.setStyleSheet(field)
        plate = ("QListWidget { background: transparent; border: none; outline: none; }"
                 + scrollbar())
        self.list.setStyleSheet(plate)
        self.pile.setStyleSheet(plate)
        self.update()

    def build_browse(self):
        box = QVBoxLayout(self.browse_page)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        self.passport = Passport()
        box.addWidget(self.passport)
        sheet = Card((16, 14, 14, 14))
        row = QHBoxLayout()
        self.back_key = Key("left", "Назад · Backspace. Сюда же можно перетащить", self.up,
                            wide=34, tall=34)
        row.addWidget(self.back_key)
        self.crumbs = label("")
        self.crumbs.setStyleSheet("font-size: 15px; font-weight: 700; padding-left: 6px;")
        self.crumbs.setMinimumWidth(40)
        row.addWidget(self.crumbs, 1)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Найти файл")
        self.search.setClearButtonEnabled(True)
        self.search.setFixedWidth(220)
        self.search.textChanged.connect(self.fill)
        row.addWidget(self.search)
        sheet.box.addLayout(row)
        self.list = Contents(self)
        self.list.setAccessibleName("Содержимое архива")
        self.list.enter.connect(self.enter)
        self.list.itemActivated.connect(self.activate)
        self.list.itemSelectionChanged.connect(self.sync_keys)
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self.item_menu)
        sheet.box.addWidget(self.list, 1)
        box.addWidget(sheet, 1)

        self.extract_go = Go("box", "Распаковать всё", self.extract_main)
        self.to_key = Key("folder", "Распаковать в другую папку…", self.extract_to)
        self.add_key = Key("plus", "Добавить файлы в архив", self.add_to_archive)
        self.folder_key = Key("newfolder", "Новая папка · Ctrl+Shift+N", self.new_folder)
        self.rename_key = Key("pencil", "Переименовать · F2", self.rename_chosen)
        self.delete_key = Key("trash", "Убрать из архива · Del", self.delete_chosen)
        self.check_key = Key("shield", "Проверить целостность", self.check)
        main, edit = Cap(self), Cap(self)
        main.add(self.extract_go, self.to_key)
        edit.add(self.add_key, self.folder_key, self.rename_key, self.delete_key)
        edit.divider()
        edit.add(self.check_key)
        dock = QHBoxLayout()
        dock.setSpacing(0)
        dock.addStretch()
        dock.addWidget(main)
        dock.addWidget(edit)
        dock.addStretch()
        box.addLayout(dock)

    def build_create(self):
        box = QHBoxLayout(self.create_page)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(2)
        sheet = Card((16, 14, 14, 14))
        row = QHBoxLayout()
        self.total = label("")
        self.total.setStyleSheet("font-size: 15px; font-weight: 700; padding-left: 6px;")
        row.addWidget(self.total, 1)
        for mark, tip, slot in (("plus", "Добавить файлы", self.add_files),
                                ("newfolder", "Добавить папку", self.add_folder),
                                ("trash", "Убрать из списка · Del", self.drop_chosen)):
            row.addWidget(Key(mark, tip, slot, wide=36, tall=34))
        sheet.box.addLayout(row)
        self.pile = Contents(self)
        self.pile.setAccessibleName("Что запаковать")
        self.pile.mousePressEvent = lambda e: QListWidget.mousePressEvent(self.pile, e)
        self.pile.keyPressEvent = self.pile_key
        sheet.box.addWidget(self.pile, 1)
        box.addWidget(sheet, 1)

        form = Card((22, 18, 22, 18))
        form.setFixedWidth(312)
        form.box.setSpacing(7)
        self.face = Face("arc_box", 74)
        form.box.addWidget(self.face, 0, Qt.AlignHCenter)
        self.out_name = QLineEdit()
        self.out_name.setPlaceholderText("Имя архива")
        form.box.addWidget(self.out_name)
        self.out_password = QLineEdit()
        self.out_password.setPlaceholderText("Пароль (не обязательно)")
        self.out_password.setEchoMode(QLineEdit.Password)
        form.box.addWidget(self.out_password)
        self.format = ModeSwitch((("zip", "ZIP"), ("7z", "7z"), ("targz", "TAR.GZ")), marks=False,
                                 name="Формат").fit(34, 28)
        self.format.changed.connect(self.format.select)
        form.box.addWidget(self.format, 0, Qt.AlignLeft)
        self.level = Fader("Сжатие", 0, 2, 1, lambda i: LEVELS[i][1], lambda _: None)
        form.box.addWidget(self.level)
        self.trash_after = Switch("Оригиналы потом в корзину")
        form.box.addWidget(self.trash_after)
        form.box.addStretch()
        form.box.addWidget(Go("box", "Создать архив", self.make), 0, Qt.AlignHCenter)
        box.addWidget(form)

    def pile_key(self, event):
        if event.key() == Qt.Key_Delete:
            return self.drop_chosen()
        if event.matches(QKeySequence.Paste):
            return self.paste()
        QListWidget.keyPressEvent(self.pile, event)

    def switch_mode(self, key):
        if self.busy():
            return
        self.mode.select(key)
        if key == "inside" and self.path:
            self.stack.setCurrentWidget(self.browse_page)
        elif key == "pack" and self.sources:
            self.stack.setCurrentWidget(self.create_page)
        else:
            packing = key == "pack"
            self.hollow_go.say("Файлы" if packing else "Открыть архив")
            self.hollow.say("Брось сюда файлы и папки" if packing else "Брось сюда архив",
                            "Запакую в ZIP, 7z или TAR.GZ" if packing else
                            "ZIP, 7z, RAR, TAR, ISO. Или нажми «Открыть архив»")
            self.stack.setCurrentWidget(self.hollow)
            self.hollow.resizeEvent(None)
        self.name.setText(os.path.basename(self.path) if key == "inside" and self.path else
                          "Новый архив" if key == "pack" else "")

    def unpack_now(self, path):
        """«Распаковать здесь»: несколько архивов — по очереди."""
        if self.busy() or self.auto:
            self.queue.append(path)
            return
        self.auto = True
        self.load(path)

    def next_queued(self):
        if self.queue and not self.busy() and not self.auto:
            self.unpack_now(self.queue.pop(0))

    # --- открыть архив ------------------------------------------------------------
    def load(self, path, password=""):
        if self.busy():
            return self.say("Дождись, пока закончу")
        self.opened(path)
        self.mode.select("inside")
        self.stack.setCurrentWidget(self.browse_page)
        self.found, self.folder, self.password, self.can_write = [], "", password, False
        self.back_to = ""  # папка, в которой остаться после перечитывания
        self.list.clear()
        self.passport.set(os.path.basename(path), "Читаю архив…")
        self.sync_keys()

        def work():
            try:
                result, error = arc.entries(path, password), None
            except arc.ArcError as problem:
                result, error = None, problem
            except OSError:
                result, error = None, arc.ArcError("файл не читается")
            try:
                self.listed.emit(path, result, error)
            except RuntimeError:
                pass

        threading.Thread(target=work, daemon=True).start()

    def ask_password(self, why):
        return ask_text(self, "Архив под паролем", why.capitalize(), secret=True, ok="Открыть",
                        mark="arc_lock")

    def unlocked(self):
        """Спросить пароль, если без него не обойтись."""
        if any(e.locked for e in self.found) and not self.password:
            self.password = self.ask_password("нужен пароль") or ""
            return bool(self.password)
        return True

    def show_list(self, path, found, error):
        if path != self.path:
            return
        if error:
            if isinstance(error, arc.NeedPassword):
                password = self.ask_password(str(error))
                if password:
                    return self.load(path, password)
            self.auto = False
            return self.passport.set(os.path.basename(path), str(error).capitalize())
        self.found, self.can_write = found, arc.writable(path)
        self.folder, self.back_to = self.back_to, ""
        files = [e for e in found if not e.folder]
        inside = sum(e.size for e in files)
        outside = os.path.getsize(path)
        text = f"{len(files)} {plural(len(files), 'файл', 'файла', 'файлов')}"
        if inside:
            text += f" · внутри {weight(inside)}"
        if any(e.locked for e in files):
            text += " · пароль"
        if not self.can_write:
            text += " · только чтение"
        mix = {}
        for e in files:
            mix[kind_name(e.name)] = mix.get(kind_name(e.name), 0) + e.size
        saved = f"архив · −{round((1 - outside / inside) * 100)}%" if inside > outside else "архив"
        self.passport.set(os.path.basename(path), text,
                          [(k, v, weight(v)) for k, v in sorted(mix.items(), key=lambda i: -i[1]) if v],
                          weight(outside), saved)
        self.fill()
        self.list.setFocus()
        if self.auto:  # «Распаковать здесь» из меню Проводника
            self.auto = False
            self.extract_all()

    def fill(self):
        self.list.clear()
        query = self.search.text().strip().casefold()
        if query:
            rows = [[e.name.replace("\\", "/"), False, e, e.size, e.packed or 0] for e in self.found
                    if not e.folder and query in e.name.casefold()][:2000]
        else:
            rows = children(self.found, self.folder)
        biggest = max((r[3] for r in rows), default=0)
        for name, is_folder, found, size, packed in rows:
            full = name if query else f"{self.folder}/{name}" if self.folder else name
            parent, _, base = full.rpartition("/")
            if query:
                note = parent or "в корне архива"
            elif is_folder:
                count = sum(1 for e in self.found if not e.folder
                            and e.name.replace("\\", "/").startswith(full + "/"))
                note = f"{count} {plural(count, 'файл', 'файла', 'файлов')}"
            else:
                note = found.when if found else ""
            item = QListWidgetItem()
            item.setData(Qt.UserRole, {
                "full": full, "title": base, "folder": is_folder, "note": note,
                "arrow": is_folder, "share": size / biggest if biggest else 0,
                "size": weight(size) if size or not is_folder else "",
                "packed": f"сжато {weight(packed)}" if packed else ""})
            item.setData(Qt.AccessibleTextRole, f"{base}, {weight(size)}")
            self.list.addItem(item)
        self.crumbs.setText(f"Найдено: {len(rows)}" if query else
                            self.folder.replace("/", "  /  ") if self.folder else "Весь архив")
        self.back_key.setVisible(bool(self.folder) and not query)
        self.sync_keys()

    def sync_keys(self):
        chosen = self.list.picked()
        ready, write = bool(self.found), bool(self.found) and self.can_write
        self.extract_go.say(f"Распаковать выбранное · {len(chosen)}" if chosen else "Распаковать всё")
        for item in (self.extract_go, self.to_key, self.check_key):
            item.setEnabled(ready)
        self.add_key.setEnabled(bool(self.path) and self.can_write)
        self.folder_key.setEnabled(bool(self.path) and self.can_write)
        self.rename_key.setEnabled(write and len(chosen) == 1)
        self.delete_key.setEnabled(write and bool(chosen))

    def enter(self, folder):
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        self.folder = folder
        self.fill()

    def up(self):
        if self.stack.currentWidget() is self.browse_page and self.folder:
            self.enter(self.folder.rpartition("/")[0])

    def activate(self, item):
        data = item.data(Qt.UserRole)
        if data["folder"]:
            return self.enter(data["full"])
        if not self.unlocked():
            return
        # как в Bandizip: файл достаётся во временную папку и открывается сразу — в своём
        # просмотрщике LOVI или в программе, которая в системе открывает такой тип;
        # программа из архива запускается, а рядом с ней распаковывается весь архив
        where = tempfile.mkdtemp(prefix="lovi-peek-")
        self.pulled.append(where)
        name, path, password = self.raw_name(data["full"]), self.path, self.password

        if launchable(name):
            inside = arc.safe(name.replace("\\", "/").rstrip("/")) or os.path.basename(name)
            target = os.path.join(where, *inside.split("/"))
            return self.run("Готовлю запуск",
                            lambda p, c: arc.unpack_all(path, where, password, p, c),
                            lambda _made: self.launch(target))
        self.run("Достаю файл", lambda p, c: arc.export(path, [name], where, password, p, c),
                 lambda made: self.launch(made[0]))

    def launch(self, target):
        """Открыть штатно: свой просмотрщик LOVI, иначе программа системы для этого типа."""
        if not os.path.exists(target):
            return self.say("Файл не достался из архива")
        what = kind_of(target)
        if what and what not in OUTSIDE:
            return self.show_other(what, target)
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(target)):
            self.say("Нет программы, которая открывает такие файлы")
            if self.host is not None:   # открыть нечем: хотя бы показать, где лежит
                self.host.reveal_path(Path(target))

    def raw_name(self, shown):
        return next((e.name for e in self.found
                     if e.name.replace("\\", "/").rstrip("/") == shown), shown)

    def chosen(self):
        return [self.raw_name(d["full"]) for d in self.list.picked()]

    # --- наружу: мышью и через буфер ---------------------------------------------------
    def pull_chosen(self):
        """Достать выделенное во временную папку перед перетаскиванием или копированием."""
        names = self.chosen()
        if not names or not self.path or self.busy():
            return []
        picked = arc._chosen(self.found, names)
        if any(e.locked for e in picked) and not self.password:
            if self.unlocked():
                self.say("Пароль принят: перетащи ещё раз")
            return []
        if sum(e.size for e in picked) > DRAG_LIMIT:
            self.say("Это больше 1 ГБ: распакуй кнопкой с папкой")
            return []
        where = tempfile.mkdtemp(prefix="lovi-drag-")
        self.pulled.append(where)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            return arc.pull(self.path, names, where, self.password)
        except arc.ArcError as problem:
            if isinstance(problem, arc.NeedPassword):
                self.password = ""
            self.say(str(problem).capitalize())
        except OSError:
            self.say("Не получилось достать из архива")
        finally:
            QApplication.restoreOverrideCursor()
        return []

    def mime(self, paths):
        data = QMimeData()
        data.setUrls([QUrl.fromLocalFile(p) for p in paths])
        return data

    def drag_out(self):
        paths = self.pull_chosen()
        if not paths:
            return
        drag = QDrag(self.list)
        drag.setMimeData(self.mime(paths))
        drag.setPixmap(pixmap_icon("file", T["ac"]).pixmap(32, 32))
        drag.exec(Qt.CopyAction)

    def copy_chosen(self):
        paths = self.pull_chosen()
        if paths:
            QApplication.clipboard().setMimeData(self.mime(paths))
            self.say("Скопировал: вставляй в любую папку")

    def paste(self):
        data = QApplication.clipboard().mimeData()
        paths = [u.toLocalFile() for u in data.urls() if u.isLocalFile()] if data else []
        if not paths:
            return self.say("В буфере нет файлов")
        if self.stack.currentWidget() is self.browse_page:
            return self.add_inside(paths)
        self.pack(paths)

    # --- правка архива ----------------------------------------------------------
    def editable(self):
        if self.busy():
            self.say("Дождись, пока закончу")
            return False
        if not self.path or self.stack.currentWidget() is not self.browse_page:
            return False
        if not self.can_write:
            self.say("RAR, ISO и подобные можно только распаковывать")
            return False
        return self.unlocked()

    def change(self, title, job, said, folder=None):
        """job(path, password, progress, cancel) меняет архив; потом список перечитывается."""
        path, password = self.path, self.password
        stay = self.folder if folder is None else folder

        def show(_):
            self.load(path, password)
            self.back_to = stay
            self.say(said)

        self.run(title, lambda p, c: job(path, password, p, c), show)

    def add_inside(self, paths, folder=None):
        if not self.editable():
            return
        inside = self.folder if folder is None else folder
        self.change("Добавляю в архив", lambda path, password, p, c: arc.append(
            path, paths, inside, password, p, c), "Добавил в архив")

    def add_to_archive(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Что добавить в архив")
        if paths:
            self.add_inside(paths)

    def move_to(self, names, folder):
        names = [n for n in names if n != folder and n.rpartition("/")[0] != folder]
        if names and self.editable():
            raw = [self.raw_name(n) for n in names]
            self.change("Перекладываю", lambda path, password, p, c: arc.move(
                path, raw, folder, password, p, c), "Переложил")

    def delete_chosen(self):
        names = self.chosen()
        if not names or not self.editable():
            return
        shown = [d["title"] for d in self.list.picked()]
        what = f"«{shown[0]}»" if len(shown) == 1 else f"выбранное ({len(shown)})"
        if ask(self, "Убрать из архива?", f"Убираю {what}. Вернуть будет нельзя.",
               [("go", "Убрать")], "arc_box") == "go":
            self.change("Убираю", lambda path, password, p, c: arc.remove(
                path, names, password, p, c), "Убрал из архива")

    def rename_chosen(self):
        picked = self.list.picked()
        if len(picked) != 1 or not self.editable():
            return
        old, name = picked[0]["title"], self.raw_name(picked[0]["full"])
        fresh = ask_text(self, "Новое имя", old, old, ok="Переименовать")
        if fresh and fresh != old:
            self.change("Переименовываю", lambda path, password, p, c: arc.rename(
                path, name, fresh, password, p, c), "Переименовал")

    def new_folder(self):
        if not self.editable():
            return
        name = ask_text(self, "Новая папка", "Появится здесь же, в архиве", "Новая папка",
                        ok="Создать")
        if name:
            inside = self.folder
            self.change("Создаю папку", lambda path, password, p, c: arc.new_folder(
                path, inside, name, password, p, c), "Папка создана")

    def move_out(self):
        """Переместить из архива: сначала достать всё целиком, и только потом убрать."""
        names = self.chosen()
        if not names or not self.editable():
            return
        where = QFileDialog.getExistingDirectory(self, "Куда переместить",
                                                 os.path.dirname(self.path))
        if not where:
            return

        def job(path, password, progress, cancel):
            arc.export(path, names, where, password, lambda v: progress(v / 2), cancel)
            arc.remove(path, names, password, lambda v: progress(.5 + v / 2), cancel)

        self.change("Перемещаю из архива", job, "Переместил из архива")

    def item_menu(self, at):
        item = self.list.itemAt(at)
        if item is None:
            entries = [("Вставить · Ctrl+V", self.paste), ("Добавить файлы…", self.add_to_archive),
                       ("Новая папка", self.new_folder)]
        else:
            if not item.isSelected():
                self.list.clearSelection()
                item.setSelected(True)
            entries = [("Открыть", lambda: self.activate(item)),
                       ("Распаковать рядом с архивом", self.extract_chosen),
                       ("Распаковать в папку…", self.extract_to),
                       ("Скопировать · Ctrl+C", self.copy_chosen)]
            if self.can_write:
                entries += [("Переместить из архива…", self.move_out)]
                if self.folder:
                    names = [d["full"] for d in self.list.picked()]
                    parent = self.folder.rpartition("/")[0]
                    entries.append(("Поднять на уровень выше", lambda: self.move_to(names, parent)))
                if len(self.list.picked()) == 1:
                    entries.append(("Переименовать · F2", self.rename_chosen))
                entries.append(("Убрать из архива · Del", self.delete_chosen))
        menu(self, entries).popup(self.list.viewport().mapToGlobal(at))

    # --- распаковка ------------------------------------------------------------
    def extract(self, destination, names=None):
        if not self.found or not self.unlocked():
            return
        path, password = self.path, self.password

        def show(result):
            first = result[0] if isinstance(result, list) else result
            self.say(f"Готово: {os.path.basename(first)}")
            if self.host is not None:
                self.host.reveal_path(Path(first))

        if names:  # выбранное кладём как есть, без папок из архива
            job = lambda p, c: arc.export(path, names, destination, password, p, c)  # noqa: E731
        else:
            job = lambda p, c: arc.extract(path, destination, None, password, p, c)  # noqa: E731
        self.run("Распаковываю", job, show)

    def extract_main(self):
        if self.path:
            self.extract(os.path.dirname(self.path), self.chosen() or None)

    def extract_all(self):
        if self.path:
            self.extract(os.path.dirname(self.path))

    def extract_chosen(self):
        names = self.chosen()
        if names:
            self.extract(os.path.dirname(self.path), names)

    def extract_to(self):
        if not self.path:
            return
        folder = QFileDialog.getExistingDirectory(self, "Куда распаковать",
                                                  os.path.dirname(self.path))
        if folder:
            self.extract(folder, self.chosen() or None)

    def check(self):
        if not self.found or not self.unlocked():
            return
        path, password = self.path, self.password
        self.run("Проверяю", lambda p, c: arc.test(path, password, p, c),
                 lambda _: self.say("Архив цел"))

    # --- создание ------------------------------------------------------------
    def new_archive(self):
        if self.busy():
            return
        self.fill_pile()
        self.switch_mode("pack")

    def pack(self, paths):
        """Добавить файлы и папки в будущий архив."""
        for path in paths:
            path = os.path.abspath(path)
            if os.path.exists(path) and path not in self.sources:
                self.sources.append(path)
        self.fill_pile()
        self.switch_mode("pack")

    def fill_pile(self):
        self.pile.clear()
        for path in self.sources:
            folder = os.path.isdir(path)
            try:
                size = "" if folder else weight(os.path.getsize(path))
            except OSError:
                size = ""
            item = QListWidgetItem()
            item.setData(Qt.UserRole, {"full": path, "title": os.path.basename(path), "folder": folder,
                                       "note": os.path.dirname(path), "size": size})
            item.setData(Qt.AccessibleTextRole, os.path.basename(path))
            self.pile.addItem(item)
        self.total.setText(f"Что запаковать · {len(self.sources)}")
        if self.sources and not self.out_name.text():
            first = self.sources[0]
            self.out_name.setText(os.path.basename(first) if os.path.isdir(first)
                                  else os.path.splitext(os.path.basename(first))[0])

    def add_files(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Какие файлы")
        if paths:
            self.pack(paths)

    def add_folder(self):
        path = QFileDialog.getExistingDirectory(self, "Какую папку")
        if path:
            self.pack([path])

    def drop_chosen(self):
        gone = {self.pile.row(i) for i in self.pile.selectedItems()}
        self.sources = [p for n, p in enumerate(self.sources) if n not in gone]
        if not self.sources:
            self.out_name.clear()
        self.fill_pile()
        self.switch_mode("pack")

    def make(self):
        if not self.sources:
            return self.say("Сначала добавь файлы или папку")
        fmt = self.format.key()
        password = self.out_password.text()
        if password and fmt == "targz":
            return self.say("TAR.GZ не умеет пароль: выбери ZIP или 7z")
        name = (arc.safe(self.out_name.text().strip()) or "архив").replace("/", "_")
        if not name.lower().endswith(arc.FORMATS[fmt]):
            name += arc.FORMATS[fmt]
        target = os.path.join(os.path.dirname(self.sources[0]), name)
        level = int(LEVELS[self.level.value()][0])
        sources, bin_ = list(self.sources), self.trash_after.isChecked()

        def job(progress, cancel):
            share = .6 if bin_ else 1.0
            made = arc.create(sources, target, fmt, level, password, lambda v: progress(v * share),
                              cancel)
            if bin_:  # оригиналы трогаем только после проверки того, что получилось
                arc.test(made, password, lambda v: progress(.6 + v * .4), cancel)
            return made

        def show(result):
            left = 0
            if bin_:
                for item in sources:
                    if os.path.commonpath([item, result]) != item:  # архив внутри самой папки
                        QFile.moveToTrash(item)
                    left += os.path.exists(item)
            self.sources = []
            self.out_name.clear()
            self.out_password.clear()
            self.fill_pile()
            self.load(result, password)
            if bin_:
                self.say("Оригиналы в корзине" if not left else f"Не убралось в корзину: {left}")

        self.run("Упаковываю", job, show)

    # --- работа в фоне --------------------------------------------------------
    def busy(self):
        return self.thread is not None and self.thread.is_alive()

    def run(self, title, job, after):
        if self.busy():
            return
        self.before = self.stack.currentWidget()
        self.after, self.stopper = after, threading.Event()
        self.tank.begin(title)
        self.stack.setCurrentWidget(self.tank)
        stopper = self.stopper

        def report(share):
            if share >= 1 or time.monotonic() - self.last_move > .05:
                self.last_move = time.monotonic()
                self.moved.emit(share)

        def work():
            try:
                result, error = job(report, stopper), None
            except arc.ArcError as problem:
                result, error = None, problem
            except OSError as problem:
                result, error = None, arc.ArcError(problem.strerror or str(problem))
            except Exception:
                result, error = None, arc.ArcError("не получилось")
            try:
                self.finished.emit(result, error)
            except RuntimeError:
                pass

        self.thread = threading.Thread(target=work, daemon=True)
        self.thread.start()

    def progressed(self, share):
        self.tank.share = share

    def done(self, result, error):
        self.thread.join(2)
        self.thread = None
        self.tank.timer.stop()
        self.stack.setCurrentWidget(self.before)
        if isinstance(error, arc.NeedPassword):
            self.password = ""
        if error:
            self.say(str(error).capitalize())
        else:
            self.after(result)
        QTimer.singleShot(0, self.next_queued)

    def cancel(self):
        if self.stopper:
            self.stopper.set()

    # --- окно ----------------------------------------------------------------
    def browse(self):
        kinds = " ".join("*" + e for e in KINDS["archive"])
        path, _ = QFileDialog.getOpenFileName(self, "Открыть архив", os.path.expanduser("~"),
                                              f"Архивы ({kinds})")
        if path:
            self.load(path)

    def aim_at(self, where):
        """Куда ляжет то, что тащат (точка в окне): папка архива или None. Заодно подсвечивает."""
        row, target = -1, None
        if where is not None and self.stack.currentWidget() is self.browse_page:
            local = self.list.viewport().mapFrom(self, where)
            if self.list.viewport().rect().contains(local):
                row = self.list.folder_row(local)
                if row >= 0:
                    target = self.list.data_at(row)["full"]
            elif self.back_key.isVisible() and self.back_key.rect().contains(
                    self.back_key.mapFrom(self, where)):
                target = self.folder.rpartition("/")[0]
        self.list.set_aim(row)
        return target

    def dragMoveEvent(self, event):
        self.aim_at(event.position().toPoint())
        event.acceptProposedAction()

    def dragLeaveEvent(self, _):
        self.aim_at(None)

    def dropEvent(self, event):
        target = self.aim_at(event.position().toPoint())
        self.list.set_aim(-1)
        if event.source() is self.list:  # своё же, вернули в окно
            if target is None:
                return event.ignore()
            event.setDropAction(Qt.CopyAction)
            event.accept()
            return self.move_to([d["full"] for d in self.list.picked()], target)
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if not paths:
            return
        # всегда копия: Проводник не должен удалить оригинал сам
        event.setDropAction(Qt.CopyAction)
        event.accept()
        if self.stack.currentWidget() is self.browse_page:
            # вне списка открытый ZIP не путаем с «добавить»: бросили в архив — значит внутрь
            return self.add_inside(paths, target)
        packing = self.mode.key() == "pack"
        if len(paths) == 1 and os.path.isfile(paths[0]) and kind_of(paths[0]) == "archive" \
                and not (packing and self.sources):
            self.load(paths[0])
        else:
            self.pack(paths)

    def lovi_entries(self):
        return [("Распаковать всё", self.extract_all), ("Новый архив", self.new_archive)]

    def closeEvent(self, event):
        if self.busy():
            self.cancel()
            self.thread.join(5)
        for where in self.pulled:
            shutil.rmtree(where, ignore_errors=True)
        self.pulled = []
        super().closeEvent(event)
