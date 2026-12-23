"""Общее окно просмотрщика: шапка без лишнего, перетаскивание, полный экран, «В LOVI»."""
import os
from pathlib import Path

from PySide6.QtCore import QPoint, QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QKeySequence, QPainter, QPixmap, QShortcut
from PySide6.QtWidgets import (QApplication, QFileDialog, QHBoxLayout, QMenu, QVBoxLayout,
                               QWidget)

from ..editor.controls import ICONS, IconButton
from ..frame import Drops, make_grips, place_grips, prepare_corners, round_corners
from ..typeface import DISPLAY, LOGO
from ..widgets import T, button, label, round_menu
from .. import shadow
from . import KINDS, TITLES, kind_of

RADIUS, TOP = 20, 52

ICONS.update({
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
    "extract": '<path d="M12 3v12M7 10l5 5 5-5M4 20h16"/>',
    "more": '<circle cx="5" cy="12" r="1.500"/><circle cx="12" cy="12" r="1.500"/><circle cx="19" cy="12" r="1.500"/>',
})


class ViewerWindow(QWidget):
    kind = ""
    hint = "Брось сюда файл или нажми «Открыть»"
    least = (720, 500)
    usual = (1060, 720)
    floating = False      # шапки нет: название и капли плавают поверх и уходят вместе с капсулой
    cap = None

    def __init__(self, host=None):
        super().__init__(None, Qt.Window | Qt.FramelessWindowHint | Qt.WindowMinMaxButtonsHint)
        self.host, self.path = host, None
        self.press_at = None
        prepare_corners(self, RADIUS, native=self.kind == "player")
        shadow.attach(self)  # отдельное окно не сливается с тем, что под ним
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setWindowTitle(f"LOVI {TITLES[self.kind]}")
        if host is not None:
            self.setWindowIcon(host.windowIcon())
        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(0, 0, 0, 0)
        self.root.setSpacing(0)
        self.header = QWidget()
        self.header.setFixedHeight(TOP)
        row = QHBoxLayout(self.header)
        row.setContentsMargins(16, 6, Drops.WIDTH + 18, 6)
        row.setSpacing(4)
        mark = label("")
        mark.setTextFormat(Qt.RichText)  # «LOVI» — фирменным шрифтом
        mark.setText(f"<span style=\"font-family: '{LOGO}'\">LOVI</span> {TITLES[self.kind]}")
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
        self.lovi = button("В LOVI", "acc", self.lovi_menu, menu=True)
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
        self.grips = make_grips(self)
        self.setMinimumSize(*self.least)
        room = QApplication.primaryScreen().availableGeometry()
        self.resize(min(self.usual[0], room.width() - 40), min(self.usual[1], room.height() - 40))
        self.move(room.center() - QPoint(self.width() // 2, self.height() // 2))
        for keys, slot in (("Ctrl+O", self.browse), (QKeySequence.Close, self.close),
                           ("F11", self.toggle_full)):
            QShortcut(QKeySequence(keys), self, activated=slot)

    def action(self, icon, title, keys, slot):
        item = IconButton(icon, title, keys, slot)
        self.actions_row.addWidget(item)
        return item

    # --- файл ----------------------------------------------------------------
    def load(self, path):
        raise NotImplementedError

    def opened(self, path):
        self.path = path
        self.setWindowTitle(f"{os.path.basename(path)} — LOVI {TITLES[self.kind]}")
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
        if key == "ai":   # файл ложится во вложения чата LOVI AI
            host.open_target("llm")
            if host.tools.page is not None and hasattr(host.tools.page, "send_files"):
                host.tools.page.send_files([path])
            return
        host.open_target(key)
        if host.tools.page is not None and key != "viewpdf":
            host.tools.page.add([path])

    def tool_entry(self, title, key):
        return title, lambda: self.to_tool(key)

    def reveal(self):
        if self.path and self.host is not None:
            self.host.reveal_path(Path(self.path))

    # значок по названию строки: одинаковые дела во всех просмотрщиках выглядят одинаково
    SIGNS = {"Править в LOVI Photo": "photo", "Удалить фон": "cutout", "Увеличить изображение": "upscale",
             "Увеличить превью": "upscale", "Растр в вектор": "vector", "Превью в «Растр в вектор»": "vector",
             "Превью в фоторедактор": "photo", "Конвертировать": "convert", "Сжать": "compress", "Обрезать звук": "audio",
             "Анализ звука": "analysis", "Быстрая обрезка": "video", "Удалить голос": "voice",
             "Скопировать картинку": "lens:copy", "Сохранить PNG…": "lens:down", "Сохранить как…": "lens:down",
             "Распаковать всё": "viewarchive", "Новый архив": "lens:plus", "Спросить LOVI AI про файл": "star",
             "Отправить на телефон": "lens:phone", "Показать в папке": "lens:folder",
             "Открывать такие файлы всегда в LOVI…": "lens:check", "Окно LOVI Studio": "lens:window"}

    def sign(self, title):
        """Значок для строки меню."""
        from ..genfill import sparkle
        from ..llm import lens
        from ..toolparts import draw_icon
        name, ratio = self.SIGNS.get(title), self.devicePixelRatioF()
        pix = QPixmap(int(20 * ratio), int(20 * ratio))
        pix.setDevicePixelRatio(ratio)
        pix.fill(Qt.transparent)
        if name:
            p = QPainter(pix)
            p.setRenderHint(QPainter.Antialiasing)
            if name == "star":
                sparkle(p, QPointF(10, 10), 17, T["ac"])
            elif name.startswith("lens:"):
                lens.draw(p, name[5:], QPointF(10, 10), 18, QColor(T["mu"]))
            else:
                draw_icon(p, name, QPointF(10, 10), 18, QColor(T["mu"]), 1.3)
            p.end()
        return QIcon(pix)

    def lovi_menu(self):
        menu = round_menu(QMenu(self))
        menu.setStyleSheet("QMenu::item { padding: 8px 20px 8px 12px; } QMenu::icon { padding-left: 12px; }")
        entries = [*self.lovi_entries()] if self.path else []
        if self.path:
            entries += [None, ("Спросить LOVI AI про файл", lambda: self.to_tool("ai")),
                        ("Отправить на телефон", lambda: self.to_tool("phone")),
                        ("Показать в папке", self.reveal)]
        entries += [("Открывать такие файлы всегда в LOVI…", self.make_default),
                    ("Окно LOVI Studio", self.main_window)]
        actions = {}
        for entry in entries:
            if entry is None:
                menu.addSeparator()
            else:
                actions[menu.addAction(self.sign(entry[0]), entry[0])] = entry[1]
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

    # --- окно ----------------------------------------------------------------
    def present(self):
        if self.isMinimized():
            self.showNormal()
        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus()

    def toggle_max(self):
        self.showNormal() if self.isMaximized() else self.showMaximized()

    def toggle_full(self):
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def full_changed(self, full):
        self.header.setVisible(not full and not self.floating)
        self.drops.setVisible(not full)

    def shape(self):
        full = self.isMaximized() or self.isFullScreen()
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

    def paintEvent(self, _):
        QPainter(self).fillRect(self.rect(), QColor(T["bg"]))

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            if self.isFullScreen():
                return self.toggle_full()
            return self.close()
        super().keyPressEvent(event)

    def mousePressEvent(self, event):
        top = event.button() == Qt.LeftButton and event.position().y() < TOP
        self.press_at = event.position() if top else None

    def mouseMoveEvent(self, event):
        if self.press_at is not None and (event.position() - self.press_at).manhattanLength() > 4:
            self.press_at = None
            if self.windowHandle():
                self.windowHandle().startSystemMove()

    def mouseReleaseEvent(self, _):
        self.press_at = None

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton and event.position().y() < TOP:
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
                    from . import open_viewer
                    open_viewer(self.host, kind_of(path), path)
                break
        event.acceptProposedAction()

    def shutdown(self):
        """Окно или программу закрывают: отпустить файлы."""

    def closeEvent(self, event):
        self.shutdown()
        super().closeEvent(event)
