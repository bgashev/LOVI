"""Общее окно просмотрщика: шапка без лишнего, перетаскивание, полный экран, «В LOVI»."""
import os
from pathlib import Path

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtGui import QColor, QKeySequence, QPainter, QShortcut
from PySide6.QtWidgets import (QApplication, QFileDialog, QHBoxLayout, QMenu, QVBoxLayout,
                               QWidget)

from ..editor.controls import ICONS, IconButton
from ..frame import Drops, make_grips, place_grips, prepare_corners, round_corners
from ..typeface import DISPLAY
from ..widgets import T, button, is_full, label, round_menu
from .. import shadow
from ..menusigns import dress
from . import KINDS, TITLES, kind_of

RADIUS, TOP = 20, 52

ICONS.update({
    "close": '<path d="M6.500 6.500l11 11M17.500 6.500l-11 11"/>',
    "eq": '<path d="M5 4v16M12 4v16M19 4v16M3 15h4M10 8h4M17 13h4"/>',
    "prev": '<path d="M15 5l-7 7 7 7"/>',
    "next": '<path d="M9 5l7 7-7 7"/>',
    "zoom_in": '<circle cx="11" cy="11" r="7"/><path d="M16 16l5 5M8 11h6M11 8v6"/>',
    "zoom_out": '<circle cx="11" cy="11" r="7"/><path d="M16 16l5 5M8 11h6"/>',
    "fit": '<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/>',
    "turn": '<path d="M20 5v5h-5M19 10a8 8 0 1 0 0 6"/>',
    "left_turn": '<path d="M4 5v5h5M5 10a8 8 0 1 1 0 6"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.500v.100"/>',
    "full": '<path d="M5 15v4h4M19 9V5h-4M5 19l5-5M19 5l-5 5"/>',
    "volume": '<path d="M4 9h4l5-4v14l-5-4H4zM17 8a6 6 0 0 1 0 8"/>',
    "mute": '<path d="M4 9h4l5-4v14l-5-4H4zM17 9l5 6M22 9l-5 6"/>',
    "loop": '<path d="M17 3l3 3-3 3M4 11V9a3 3 0 0 1 3-3h13M7 21l-3-3 3-3M20 13v2a3 3 0 0 1-3 3H4"/>',
    "camera": '<path d="M3 8h4l2-3h6l2 3h4v11H3z"/><circle cx="12" cy="13" r="3.500"/>',
    "list": '<path d="M8 6h13M8 12h13M8 18h13M3 6h.100M3 12h.100M3 18h.100"/>',
    "search": '<circle cx="11" cy="11" r="7"/><path d="M16 16l5 5"/>',
    "up": '<path d="M5 15l7-7 7 7"/>',
    "down": '<path d="M5 9l7 7 7-7"/>',
    "sign": '<path d="M3 18c4-1 5-11 8-11s-1 9 2 9 3-4 4-4 1 3 4 3M3 21h18"/>',
    "popout": '<path d="M14 4h6v6M20 4l-8 8M10 5H6a2 2 0 0 0-2 2v11a2 2 0 0 0 2 2h11a2 2 0 0 0 2-2v-4"/>',
    "extract": '<path d="M12 3v12M7 10l5 5 5-5M4 20h16"/>',
    "more": '<circle cx="5" cy="12" r="1.500"/><circle cx="12" cy="12" r="1.500"/><circle cx="19" cy="12" r="1.500"/>',
})


class ViewerWindow(QWidget):
    kind = ""
    hint = "Брось сюда файл"
    least = (720, 500)
    usual = (1060, 720)
    floating = False      # шапки нет: название и капли плавают поверх и уходят вместе с капсулой
    cap = None

    returning = False     # из программы развернули во весь экран: свернут, вернёмся туда же

    def __init__(self, host=None, home=None):
        """home — страница инструмента, если показываем внутри программы, а не отдельным окном."""
        if home is None:
            super().__init__(None, Qt.Window | Qt.FramelessWindowHint | Qt.WindowMinMaxButtonsHint)
        else:
            super().__init__(home)
        self.host, self.home, self.path = host, home, None
        self.press_at = None
        if home is None:
            player = self.kind == "player"
            prepare_corners(self, RADIUS, native=player, rim=self.backdrop if player else None)
            shadow.attach(self)  # отдельное окно не сливается с тем, что под ним
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setWindowTitle(TITLES[self.kind])
        if host is not None:
            self.setWindowIcon(host.windowIcon())
        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(0, 0, 0, 0)
        self.root.setSpacing(0)
        self.header = QWidget()
        self.header.setFixedHeight(TOP)
        row = QHBoxLayout(self.header)
        row.setContentsMargins(16, 9, Drops.WIDTH + 18, 3)      # на одной линии с кнопками окна
        row.setSpacing(4)
        mark = label(TITLES[self.kind])
        mark.setStyleSheet(f"font-family: '{DISPLAY}'; font-size: 13px; font-weight: 800;")
        self.name = label("", "muted")
        self.name.setMinimumWidth(40)
        for item in (mark, self.name):
            item.setAttribute(Qt.WA_TransparentForMouseEvents)
        row.addWidget(mark)
        row.addSpacing(10)
        row.addWidget(self.name, 1)
        self.actions_row = QHBoxLayout()
        self.actions_row.setSpacing(2)
        row.addLayout(self.actions_row)
        row.addSpacing(6)
        row.addWidget(IconButton("open", "Открыть", "Ctrl+O", self.browse))
        self.lovi = button("Дальше" if home else "В LOVI", "acc", self.lovi_menu, menu=True)
        self.lovi.setFocusPolicy(Qt.NoFocus)
        self.lovi.setStyleSheet("min-height: 34px; max-height: 34px; border-radius: 17px; "
                                "padding: 0 14px;")
        row.addWidget(self.lovi)
        self.drops = Drops(self, self.showMinimized, self.toggle_max, self.close)
        if self.floating:
            from .capsule import Title
            self.header.setParent(self)
            self.header.hide()
            self.title = Title(self)
            self.drops.glass()
        else:
            self.root.addWidget(self.header)
        if home is None:
            self.grips = make_grips(self)
            self.setMinimumSize(*self.least)
            room = QApplication.primaryScreen().availableGeometry()
            self.resize(min(self.usual[0], room.width() - 40), min(self.usual[1], room.height() - 40))
            self.move(room.center() - QPoint(self.width() // 2, self.height() // 2))
        else:                   # шапка, кнопки окна и рамка — у самой программы
            self.grips = []
            self.drops.hide()
            row.setContentsMargins(0, 3, 0, 3)
            mark.hide()
            self.name.hide()
            if self.floating:
                self.title.hide()
        for keys, slot in (("Ctrl+O", self.browse), *(() if home else ((QKeySequence.Close, self.close),)),
                           ("F11", self.toggle_full)):
            QShortcut(QKeySequence(keys), self, activated=slot)

    def action(self, icon, title, keys, slot):
        item = IconButton(icon, title, keys, slot)
        self.actions_row.addWidget(item)
        return item

    # --- файл ----------------------------------------------------------------
    def load(self, path):
        raise NotImplementedError

    def take_files(self, paths):
        """Файлы передала программа."""
        self.load(paths[0])

    def opened(self, path):
        self.path = path
        if self.home is not None:
            self.home.update()
            return self.elide()
        self.setWindowTitle(f"{os.path.basename(path)} — {TITLES[self.kind]}")
        self.elide()

    def about(self):
        """Сведения о файле рядом с названием."""
        return ""

    def elide(self):
        if self.floating:
            return self.title.show_text(os.path.basename(self.path) if self.path else "", self.about())
        text = os.path.basename(self.path) if self.path else ""
        self.name.setText(self.name.fontMetrics().elidedText(
            text, Qt.ElideMiddle, max(40, self.name.width() - 4)))
        self.name.setToolTip(self.path or "")

    def siblings(self):
        """Файлы того же вида в той же папке, по порядку имён."""
        if not self.path:
            return []
        from ..converter import natural
        folder = os.path.dirname(self.path)
        try:        # папку перечитываем, только когда она изменилась
            mark = (folder, os.stat(folder).st_mtime_ns)
            if getattr(self, "seen", (None,))[0] == mark and self.path in self.seen[1]:
                return self.seen[1]
            names = os.listdir(folder)
        except OSError:
            return [self.path]
        found = [os.path.join(folder, n) for n in names
                 if kind_of(n) == self.kind and not n.startswith(".")]
        found = sorted(found, key=lambda p: natural(os.path.basename(p))) or [self.path]
        self.seen = (mark, found)
        return found

    def step(self, direction):
        files = self.siblings()
        if len(files) > 1 and self.path in files:
            self.load(files[(files.index(self.path) + direction) % len(files)])

    def browse(self):
        kinds = " ".join("*" + e for e in KINDS[self.kind])
        start = os.path.dirname(self.path) if self.path else os.path.expanduser("~")
        path, _ = QFileDialog.getOpenFileName(self, "Открыть", start, f"Файлы ({kinds})")
        if path:
            self.load(path)

    def say(self, text):
        if self.cap is not None:
            return self.cap.say(text)
        if self.home is not None:
            return self.home.box.say(text)
        self.name.setText(text)
        QTimer.singleShot(3500, self.elide)

    # --- «В LOVI» ------------------------------------------------------------
    def lovi_entries(self):
        """[(название, действие) или None-разделитель]."""
        return []

    def main_window(self):
        host = self.host
        if host is not None:
            host.wake()
            host.skip_intro()
        return host

    def to_tool(self, key, path=None):
        path = path or self.path
        host = self.main_window()
        if not host or not path:
            return
        if key == "editor":
            return host.open_editor([path])
        if key in ("convert", "compress"):
            return host.take_files(1 if key == "convert" else 2, [path])
        if key == "phone":
            return host.to_phone([path])
        host.open_target(key)
        if host.tools.page is not None and key != "viewpdf":
            host.tools.page.add([path])

    def tool_entry(self, title, key):
        return title, lambda: self.to_tool(key)

    def reveal(self):
        if self.path and self.host is not None:
            self.host.reveal_path(Path(self.path))

    # значок по названию строки: одинаковые дела во всех просмотрщиках выглядят одинаково
    def fill_menu(self, menu, entries):
        """Строки меню со значками: [(название, действие или список вложенных) или None]. Возвращает {строка: действие}."""
        actions = {}
        for entry in entries:
            if entry is None:
                menu.addSeparator()
            elif isinstance(entry[1], list):
                inside = round_menu(QMenu(entry[0], menu))
                menu.addMenu(inside)
                actions.update(self.fill_menu(inside, entry[1]))
            else:
                actions[menu.addAction(entry[0])] = entry[1]
        return actions

    def lovi_menu(self):
        menu = round_menu(QMenu(self))
        entries = [*self.lovi_entries()] if self.path else []
        if self.path:
            entries += [None, ("Отправить на телефон", lambda: self.to_tool("phone")),
                        ("Показать в папке", self.reveal)]
        entries.append(("Открывать такие файлы всегда в LOVI…", self.make_default))
        entries.append(("В отдельное окно", self.home.out) if self.home is not None else ("В программу", self.go_inside))
        actions = self.fill_menu(menu, entries)
        dress(menu)
        chosen = menu.exec(self.menu_spot(menu, self.lovi))
        if chosen:
            actions[chosen]()

    def menu_spot(self, menu, anchor):
        """Где раскрыть меню: под кнопкой шапки или над кнопкой капсулы."""
        if self.cap is None:
            return anchor.mapToGlobal(anchor.rect().bottomLeft())
        size = menu.sizeHint()
        spot = anchor.mapToGlobal(anchor.rect().topRight())
        return QPoint(spot.x() - size.width() + 8, spot.y() - size.height() - 14)

    def make_default(self):
        from . import defaults
        defaults.ask(self)

    # --- внутри программы и отдельно --------------------------------------------
    def hand(self):
        """Что передать, переезжая между программой и отдельным окном."""
        return {"path": self.path}

    def take(self, kept):
        if kept.get("path") and os.path.exists(kept["path"]):
            self.load(kept["path"])

    def go_inside(self):
        """Из отдельного окна на страницу программы, на том же месте."""
        if self.host is None:
            return
        if getattr(self, "busy", lambda: False)():
            return self.say("Сначала закончу, потом перенесу")
        kept = self.hand()
        self.returning = False
        self.close()
        self.main_window()
        from . import open_here
        open_here(self.host, self.kind).take(kept)

    def show_other(self, kind, path):
        """Файл другого вида: открываем там же, где работаем сами."""
        from . import open_here, open_viewer
        return (open_here if self.home is not None else open_viewer)(self.host, kind, path)

    def escape_inside(self):
        """Esc внутри программы: True, если нашлось что закрыть здесь."""
        return False

    def left(self):
        """Со страницы ушли в другой инструмент."""

    def close(self):
        if self.home is None:
            return super().close()
        self.home.box.back()
        return True

    # --- окно ----------------------------------------------------------------
    def present(self):
        if self.home is not None:
            return self.show()
        if self.isMinimized():
            self.showNormal()
        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus()

    def toggle_max(self):
        self.showNormal() if self.isMaximized() else self.showMaximized()

    def toggle_full(self):
        if self.home is not None:       # во весь экран — своим окном, а потом обратно сюда
            return self.home.out(True)
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def full_changed(self, full):
        if not full and self.returning:
            self.returning = False
            QTimer.singleShot(0, self, self.go_inside)
        self.header.setVisible(not full and not self.floating)
        self.drops.setVisible(not full)

    def shape(self):
        if self.home is not None:
            return
        full = is_full(self)
        round_corners(self, full)
        for grip in self.grips:
            grip.setVisible(not full)
            grip.raise_()
        place_grips(self.grips, self.width(), self.height())
        self.drops.move(self.width() - self.drops.width() - (4 if self.floating else 14), 8)
        if self.floating:
            self.title.raise_()
        self.drops.raise_()

    def resizeEvent(self, _):
        if hasattr(self, "grips"):
            self.shape()
            self.elide()

    def changeEvent(self, event):
        if event.type() == event.Type.WindowStateChange and hasattr(self, "grips"):
            self.shape()
            self.full_changed(self.isFullScreen())
        super().changeEvent(event)

    def backdrop(self):
        """Цвет, которым окно залито в углах."""
        return T["bg"]

    def paintEvent(self, _):
        QPainter(self).fillRect(self.rect(), QColor(T["bg"]))

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape and self.home is None:
            if self.isFullScreen():
                return self.toggle_full()
            return self.close()
        super().keyPressEvent(event)

    def mousePressEvent(self, event):
        top = self.home is None and event.button() == Qt.LeftButton and event.position().y() < TOP
        self.press_at = event.position() if top else None

    def mouseMoveEvent(self, event):
        if self.press_at is not None and (event.position() - self.press_at).manhattanLength() > 4:
            self.press_at = None
            if self.windowHandle():
                self.windowHandle().startSystemMove()

    def mouseReleaseEvent(self, _):
        self.press_at = None

    def mouseDoubleClickEvent(self, event):
        if self.home is None and event.button() == Qt.LeftButton and event.position().y() < TOP:
            self.press_at = None
            self.toggle_max()

    def dragEnterEvent(self, event):
        if any(u.isLocalFile() for u in event.mimeData().urls()):
            event.acceptProposedAction()

    def dropEvent(self, event):
        for url in event.mimeData().urls():
            path = url.toLocalFile()
            if os.path.isfile(path):
                if kind_of(path) == self.kind:
                    self.load(path)
                elif kind_of(path):
                    self.show_other(kind_of(path), path)
                break
        event.acceptProposedAction()

    def shutdown(self):
        """Окно или программу закрывают: отпустить файлы."""

    def closeEvent(self, event):
        self.shutdown()
        super().closeEvent(event)
