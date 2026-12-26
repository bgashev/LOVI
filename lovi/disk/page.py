"""«Память»: что занимает место на диске. Карта, список, крупные файлы, виды, дубликаты."""
import csv
import os
import subprocess
import sys
import time
from pathlib import Path

from PySide6.QtCore import QFile, QRect, QRectF, QSize, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QGuiApplication, QPainter
from PySide6.QtWidgets import (QAbstractItemView, QFileDialog, QFrame, QHBoxLayout, QHeaderView,
                               QLabel, QMenu, QProgressBar, QScrollArea,
                               QStackedWidget, QStyledItemDelegate, QTreeWidgetItem, QVBoxLayout,
                               QWidget)

from .. import convert, haze, stats
from ..cutoutparts import Go, Key, Soft
from ..shutterpage import Dock
from ..studio import SIDE, TOP, FullPage, text
from ..toolparts import painter
from ..toolwork import Cancelled
from ..upscaleparts import PANEL
from ..voiceparts import Segments, capsule, flat, header, place_header
from ..menusigns import dress
from ..widgets import T, round_menu
from . import scan
from .parts import (Basket, Hero, Plate, Tree, Treemap, picture, glyph_of, KIND_GLYPH)
from ..viewers import sheet

TABS = (("map", "Карта"), ("list", "Список"), ("top", "Крупные"), ("kinds", "Виды"),
        ("dupes", "Дубликаты"))
NODE = Qt.UserRole
SHARE = Qt.UserRole + 1


def reveal(path):
    if sys.platform == "win32":
        subprocess.Popen(f'explorer /select,"{os.path.normpath(path)}"')
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", path])
    else:
        QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(path)))


class ShareBar(QStyledItemDelegate):
    def paint(self, p, option, index):
        super().paint(p, option, index)
        share = index.data(SHARE)
        if share is None:
            return
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        box = QRectF(option.rect).adjusted(6, 0, -52, 0)
        box.setTop(box.center().y() - 3)
        box.setHeight(6)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(box, 3, 3)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(QRectF(box.x(), box.y(), max(2, box.width() * share), 6), 3, 3)
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(option.rect).adjusted(0, 0, -6, 0), Qt.AlignRight | Qt.AlignVCenter,
                   f"{share * 100:.0f}%")
        p.restore()


class DiskPage(FullPage):
    key, title, empty = "disk", "Память", "Папка"
    want, least = (1140, 780), (940, 660)
    tab_cell = 92

    def __init__(self, box):
        super().__init__(box)
        self.consent.hide()
        self.result = None
        self.node = None
        self.kind = None
        self.dupes = None
        self.stage = ""
        self.target = ""
        self.task = ""
        self.basket = {}          # id(узла) → узел: набор на удаление
        self.filling = False
        self.panel = QRect()
        self.crumb = ""
        self.build()

    # --- сборка ----------------------------------------------------------------------
    def build(self):
        self.stack = QStackedWidget(self)

        start = QScrollArea()
        start.setWidgetResizable(True)
        start.setFrameShape(QFrame.NoFrame)
        inner = QWidget()
        self.start_column = QVBoxLayout(inner)
        self.start_column.setContentsMargins(0, 4, 8, 4)
        self.start_column.setSpacing(10)
        self.start_column.setAlignment(Qt.AlignTop)
        start.setWidget(inner)
        self.stack.addWidget(start)

        busy = QWidget()
        column = QVBoxLayout(busy)
        column.setAlignment(Qt.AlignCenter)
        column.setSpacing(12)
        self.busy_title = QLabel()
        self.busy_title.setObjectName("path")
        self.busy_title.setAlignment(Qt.AlignCenter)
        self.busy_bar = QProgressBar()
        self.busy_bar.setTextVisible(False)
        self.busy_bar.setFixedSize(460, 8)
        self.busy_note = QLabel()
        self.busy_note.setObjectName("muted")
        self.busy_note.setAlignment(Qt.AlignCenter)
        self.busy_note.setFixedWidth(620)
        stop = Soft("reset", "Отменить", None)
        stop.setFixedWidth(150)
        stop.clicked.connect(lambda _=False: self.cancel())
        for item in (Hero(), self.busy_title, self.busy_bar, self.busy_note, stop):
            column.addWidget(item, 0, Qt.AlignCenter)
        self.stack.addWidget(busy)

        self.stack.addWidget(QWidget())      # карта и списки стоят прямо на странице

        self.tabs = Segments(list(TABS), "map", self.tab_cell, 36)
        self.tabs.setParent(self)
        self.tabs.changed.connect(lambda _: self.fill())
        self.up_btn = Key("left", "Выше", self, (36, 36))
        self.up_btn.clicked.connect(lambda _=False: self.up())
        self.views = QStackedWidget(self)
        self.map = Treemap()
        self.map.chosen = self.basket
        self.map.opened.connect(self.open_node)
        self.map.picked.connect(self.toggle)
        self.map.reveal.connect(lambda node: reveal(node.path))
        self.map.menu.connect(self.node_menu)
        self.views.addWidget(self.map)
        self.tree = Tree()
        self.tree.setIndentation(22)
        self.tree.setIconSize(QSize(30, 30))
        self.tree.setSelectionMode(QAbstractItemView.NoSelection)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.tree_menu)
        self.tree.itemDoubleClicked.connect(self.twice)
        self.tree.itemExpanded.connect(self.expand)
        self.tree.itemChanged.connect(self.checked)
        self.tree.setItemDelegateForColumn(2, ShareBar(self.tree))
        self.views.addWidget(self.tree)

        self.list = Basket(self)
        self.list.toggled.connect(self.toggle)
        self.dupe_btn = Soft("check", "Выбрать лишние копии", self)
        self.dupe_btn.clicked.connect(lambda _=False: self.pick_extra())
        self.dock = Dock(self, ("d_report", "Отчёт CSV", self.export),
                         ("eye", "Показать в папке", self.show_last))
        self.trash_btn = Go()
        self.trash_btn.glyph = "d_trash"
        self.trash_btn.setParent(self)
        self.trash_btn.clicked.connect(lambda _=False: self.trash_selected())
        keys = []
        for glyph, tip, slot in (("d_disk", "Другой диск", self.home),
                                 ("reset", "Пересканировать", lambda: self.run(self.target))):
            key = Key(glyph, tip, self)
            key.clicked.connect(lambda _=False, slot=slot: slot())
            keys.append(key)
        self.head_cap = capsule(self, *keys)
        self.parts = (self.tabs, self.views, self.list, self.dock, self.trash_btn, self.head_cap)
        self.paint_style()
        self.reveal_view(False)

    def paint_style(self):
        self.stack.setStyleSheet(f"""
QProgressBar {{ background: {T['soft']}; border: none; border-radius: 4px; }}
QProgressBar::chunk {{ background: {T['ac']}; border-radius: 4px; }}
""")
        self.tree.setStyleSheet(f"""
QTreeWidget {{ background: {T['card']}; border: 1px solid {T['line']}; border-radius: 22px; padding: 8px; outline: 0; }}
QTreeWidget::item {{ height: 36px; color: {T['fg']}; }}
QTreeWidget::item:hover {{ background: {T['soft']}; }}
QTreeWidget::indicator {{ width: 14px; height: 14px; border-radius: 8px; border: 1.5px solid {T['mu']}; background: transparent; }}
QTreeWidget::indicator:checked {{ border: 1.5px solid {T['ac']}; background: {T['ac']}; }}
QHeaderView::section {{ background: transparent; border: none; color: {T['mu']}; padding: 4px 6px; font-size: 11px; }}
QHeaderView {{ background: transparent; }}
""")

    def retheme(self):
        super().retheme()
        self.paint_style()
        self.refresh()

    def viewing(self):
        return bool(self.result) and self.stack.currentIndex() == 2

    def reveal_view(self, on):
        """Показать карту с панелью или стартовый экран / ход работы."""
        for item in self.parts:
            item.setVisible(on)
        if not on:
            self.up_btn.hide()
            self.dupe_btn.hide()
        self.stack.setVisible(not on)
        self.update()

    def page_index(self, index):
        self.stack.setCurrentIndex(index)
        self.reveal_view(index == 2)

    def arrange(self):
        super().arrange()
        place_header(self, TOP, SIDE)
        if hasattr(self, "head_cap"):
            self.head_cap.move(self.nav_btn.x() - self.head_cap.width() - 4,
                               TOP + 20 - self.head_cap.height() // 2)

    def layout_page(self, area):
        self.stack.setGeometry(area)
        if not hasattr(self, "head_cap"):
            return
        x, y, w, h = area.x(), area.y(), area.width(), area.height()
        left = w - PANEL - 14
        self.tabs.move(x, y)
        self.up_btn.move(x + self.tabs.width() + 8, y)
        self.views.setGeometry(x, y + 46, left, h - 46)
        self.panel = QRect(x + w - PANEL, y, PANEL, h)
        px, pw = self.panel.x() + 14, PANEL - 28
        bottom = self.panel.bottom() - 13
        self.dock.move(px, bottom - 52)
        self.trash_btn.setGeometry(px + 108, bottom - 52, pw - 108, 52)
        extra = 48 if not self.dupe_btn.isHidden() else 0
        self.dupe_btn.setGeometry(px, bottom - 100, pw, 40)
        self.list.setGeometry(px, y + 38, pw, bottom - 62 - extra - (y + 38))

    def paintEvent(self, _):
        p = painter(self)
        header(p, self.title, self.status(), TOP, SIDE)
        if not self.viewing():
            return
        flat(p, self.panel, 26)
        text(p, QRectF(self.panel.x() + 16, self.panel.y() + 14, PANEL - 32, 16),
             "В НАБОРЕ НА УДАЛЕНИЕ" if self.basket else "САМОЕ ТЯЖЁЛОЕ", 10, T["mu"], 700)
        left = self.up_btn.geometry().right() + 10 if self.up_btn.isVisible() else self.tabs.geometry().right() + 12
        wide = self.views.geometry().right() - left
        if wide > 60:
            p.setFont(self.font())
            text(p, QRectF(left, self.tabs.y(), wide, 36),
                 p.fontMetrics().elidedText(self.crumb, Qt.ElideMiddle, int(wide)), 11, T["mu"], 500,
                 align=Qt.AlignRight | Qt.AlignVCenter)

    def status(self):
        if self.work.running:
            return "Считаю…" if self.task == "scan" else "Ищу одинаковые…"
        if self.result and self.stack.currentIndex() == 2:
            r = self.result
            note = f" · {r.denied} мест закрыто системой" if r.denied else ""
            return (f"{scan.human(r.root.size)} в {r.root.files:,} файлах за "
                    f"{r.seconds:.0f} с{note}").replace(",", " ")
        return "Что занимает место и что можно убрать"

    def refresh(self):
        super().refresh()
        if self.work.running:
            return
        if self.result:
            self.page_index(2)
            self.fill()
        else:
            self.home()

    # --- начальный экран -------------------------------------------------------------
    def home(self):
        if self.work.running:
            return
        self.result, self.dupes = None, None
        while self.start_column.count():
            widget = self.start_column.takeAt(0).widget()
            if widget:
                widget.hide()
                widget.deleteLater()
        middle = QWidget()
        middle.setFixedWidth(560)
        column = QVBoxLayout(middle)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(10)
        column.addWidget(Hero(), 0, Qt.AlignHCenter)
        title = QLabel("Куда делось место?")
        title.setObjectName("head")
        title.setAlignment(Qt.AlignCenter)
        column.addWidget(title)
        for path, name, total, free in scan.volumes()[:6]:
            plate = Plate("d_disk", name, f"свободно {scan.human(free)} из {scan.human(total)}",
                          (total - free) / total)
            plate.clicked.connect(lambda _=False, path=path: self.run(path))
            column.addWidget(plate)
        plates = []   # пять кнопок в ряд не влезали и наезжали друг на друга — ставим в два
        for name, folder, glyph in (("Загрузки", "Downloads", "d_load"),
                                    ("Рабочий стол", "Desktop", "folder"),
                                    ("Документы", "Documents", "d_docs"), ("Всё моё", "", "folder")):
            path = str(Path.home() / folder) if folder else str(Path.home())
            if os.path.isdir(path):
                plate = Plate(glyph, name)
                plate.clicked.connect(lambda _=False, path=path: self.run(path))
                plates.append(plate)
        plate = Plate("d_more", "Папка…")
        plate.clicked.connect(lambda _=False: self.browse())
        plates.append(plate)
        for part in (plates[:3], plates[3:]):
            row = QHBoxLayout()
            row.setSpacing(8)
            row.addStretch()
            for plate in part:
                row.addWidget(plate)
            row.addStretch()
            column.addLayout(row)
        self.start_column.addWidget(middle, 0, Qt.AlignHCenter)
        hint = QLabel("Ничего не удаляется само. Всё, что уберёшь отсюда, уходит в корзину, "
                      "а системные папки защищены."
                      + (" macOS может спросить доступ к папкам: без него они не посчитаются."
                         if sys.platform == "darwin" else ""))
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        hint.setAlignment(Qt.AlignCenter)
        hint.setFixedWidth(560)
        hint.setMinimumHeight(44)
        self.start_column.addWidget(hint, 0, Qt.AlignHCenter)
        self.basket.clear()
        self.page_index(0)

    def browse(self):
        folder = QFileDialog.getExistingDirectory(self.window(), "Что разобрать", str(Path.home()))
        if folder:
            self.run(folder)

    def add(self, paths):
        for path in paths:
            self.run(path if os.path.isdir(path) else os.path.dirname(os.path.abspath(path)))
            return

    def show_path(self, path):
        """Открыть папку, которую уже разобрали (в чате или здесь), без повторного счёта."""
        if self.work.running or not path:
            return
        ready = scan.recall(path)
        if ready is None:          # программу перезапускали: считаем заново сами, без выбора папки
            return self.run(path)
        self.target, self.task = path, "scan"
        self.basket.clear()
        self.show_result(ready)

    def show_result(self, result):
        self.result, self.node, self.kind = result, result.root, None
        self.dupes = getattr(result, "dupes", None)
        self.page_index(2)
        self.tabs.select("map")
        self.fill()
        self.update()

    # --- работа ----------------------------------------------------------------------
    def run(self, path):
        if self.work.running or not path:
            return
        self.target = path
        self.task = "scan"
        used = next((t - f for p, _, t, f in scan.volumes()
                     if os.path.normcase(p) == os.path.normcase(os.path.abspath(path))), 0)
        self.busy_title.setText("Считаю")
        self.busy_bar.setRange(0, 1000 if used else 0)
        self.busy_note.setText(path)
        self.basket.clear()
        self.page_index(1)

        def job(progress, cancelled):
            def told(total, count, folder):
                short = folder if len(folder) < 70 else "…" + folder[-68:]
                progress(min(.99, total / used) if used else 0.0,
                         f"{scan.human(total)} · файлов {count}\n{short}")

            result = scan.scan(path, told, cancelled)
            if result.cancelled:
                raise Cancelled()
            return result

        self.work.start(job)
        self.update()

    def find_dupes(self):
        if self.work.running:
            return
        self.task = "dupes"
        self.busy_title.setText("Сравниваю файлы")
        self.busy_bar.setRange(0, 1000)
        self.busy_note.setText("Сначала по размеру, потом по содержимому")
        self.page_index(1)
        root = self.result.root

        def job(progress, cancelled):
            found = scan.duplicates(root, lambda s: progress(s, "Читаю содержимое"), cancelled)
            if cancelled():
                raise Cancelled()
            return found

        self.work.start(job)
        self.update()

    def cancel(self):
        self.work.cancel()

    def on_progress(self, share, caption):
        if self.work.running:
            if self.busy_bar.maximum():
                self.busy_bar.setValue(int(share * 1000))
            self.busy_note.setText(caption)
            self.update()

    def on_finished(self, result, error, stopped):
        if self.task == "scan":
            if result is not None:
                scan.remember(self.target, result)
                self.show_result(result)
                stats.track("tool.disk")
            else:
                self.result = None
                self.home()
        else:
            if result is not None and self.result is not None:
                self.dupes = self.result.dupes = result
            self.page_index(2)
            self.fill()
        if error:
            self.box.say("Не получилось: " + error)
        self.update()

    # --- показ -----------------------------------------------------------------------
    def row(self, values, node=None, share=None, glyph=None, parent=None):
        item = QTreeWidgetItem(values)
        item.setData(0, NODE, node)
        if share is not None:
            item.setData(2, SHARE, share)
        if node is not None:
            glyph = glyph or glyph_of(node)
            if node.real and node.parent:
                item.setCheckState(0, Qt.Checked if id(node) in self.basket else Qt.Unchecked)
        if glyph:
            item.setIcon(0, picture(glyph))
        item.setTextAlignment(1, Qt.AlignRight | Qt.AlignVCenter)
        if parent is None:
            self.tree.addTopLevelItem(item)
        else:
            parent.addChild(item)
        return item

    def child_rows(self, node, parent=None):
        for child in node.children[:2000]:
            item = self.row([child.name, scan.human(child.size), "", self.date(child)], child,
                            child.size / (node.size or 1), parent=parent)
            if child.folder and child.children:
                item.setChildIndicatorPolicy(QTreeWidgetItem.ShowIndicator)

    def expand(self, item):
        """Содержимое папки подгружается, когда её раскрыли."""
        node = item.data(0, NODE)
        if node and node.folder and not item.childCount():
            self.filling = True
            self.child_rows(node, item)
            self.filling = False

    def checked(self, item, column):
        node = item.data(0, NODE)
        if self.filling or column or not node or not node.real or not node.parent:
            return
        on = item.checkState(0) == Qt.Checked
        if on != (id(node) in self.basket):
            self.toggle(node, False)

    def toggle(self, node, refill=True):
        if not node.real or not node.parent:
            return
        if self.basket.pop(id(node), None) is None:
            self.basket[id(node)] = node
        if refill and self.tabs.key() != "map":
            self.sync_checks()
        self.map.update()
        self.side()

    def sync_checks(self):
        def walk(item):
            node = item.data(0, NODE)
            if node and node.real and node.parent:
                item.setCheckState(0, Qt.Checked if id(node) in self.basket else Qt.Unchecked)
            for i in range(item.childCount()):
                walk(item.child(i))

        self.filling = True
        for i in range(self.tree.topLevelItemCount()):
            walk(self.tree.topLevelItem(i))
        self.filling = False

    def side(self):
        """Правая панель: набор, а пока он пуст — самое тяжёлое в этой папке."""
        node = self.node or self.result.root
        picked = list(self.basket.values())
        heavy = [c for c in node.children if c.real and c.size > 0][:8]
        self.list.show_nodes(picked or heavy, self.basket)
        size = sum(n.size for n in picked)
        self.trash_btn.setEnabled(bool(picked))
        self.trash_btn.set_state("ready", f"Убрать {scan.human(size)}" if picked else "Набор пуст")
        self.dock.keys[1].setEnabled(bool(picked))
        self.update()

    def show_last(self):
        if self.basket:
            reveal(list(self.basket.values())[-1].path)

    def columns(self, titles):
        self.tree.clear()
        self.tree.setHeaderLabels(titles)
        header = self.tree.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        for column, width in ((1, 100), (2, 150), (3, 120)):
            if column < len(titles):
                header.setSectionResizeMode(column, QHeaderView.Fixed)
                self.tree.setColumnWidth(column, width)

    def date(self, node):
        return time.strftime("%d.%m.%Y", time.localtime(node.mtime)) if node.mtime > 0 else ""

    def fill(self):
        if not self.result:
            return
        tab = self.tabs.key()
        node = self.node or self.result.root
        self.views.setCurrentIndex(0 if tab == "map" else 1)
        self.up_btn.setVisible(tab in ("map", "list") and node is not self.result.root
                               or tab == "kinds" and self.kind is not None)
        self.dupe_btn.setVisible(tab == "dupes" and bool(self.dupes))
        self.crumb = f"{node.path}  ·  {scan.human(node.size)}"
        self.filling = True
        if tab == "map":
            self.map.show_node(node)
        elif tab == "list":
            self.columns(["Название", "Размер", "Доля", "Изменён"])
            self.child_rows(node)
        elif tab == "top":
            self.crumb = "Самые тяжёлые файлы"
            self.listing(self.result.top())
        elif tab == "kinds":
            if self.kind:
                self.crumb = f"{scan.NAMES[self.kind]}: самые тяжёлые"
                self.listing(self.result.top(self.kind))
            else:
                self.crumb = "Двойной щелчок — файлы этого вида"
                self.columns(["Вид", "Размер", "Доля", "Файлов"])
                total = self.result.root.size or 1
                for key, (size, count) in sorted(self.result.kinds.items(), key=lambda x: -x[1][0]):
                    item = self.row([scan.NAMES[key], scan.human(size), "", str(count)],
                                    share=size / total, glyph=KIND_GLYPH[key])
                    item.setData(0, Qt.UserRole + 2, key)
        else:
            self.show_dupes()
        self.filling = False
        self.side()
        self.arrange()

    def listing(self, nodes):
        self.columns(["Файл", "Размер", "Доля", "Изменён"])
        biggest = nodes[0].size if nodes else 1
        for node in nodes:
            item = self.row([node.name, scan.human(node.size), "", self.date(node)], node,
                            node.size / (biggest or 1))
            item.setToolTip(0, node.path)

    def show_dupes(self):
        self.columns(["Одинаковые файлы (от 1 МБ)", "Размер"])
        if self.dupes is None:
            self.crumb = "Поиск читает файлы и может занять время"
            item = self.row(["▶  Найти дубликаты", ""])
            item.setData(0, Qt.UserRole + 3, True)
            return
        spare = sum(g[0].size * (len(g) - 1) for g in self.dupes)
        self.crumb = (f"Групп: {len(self.dupes)} · лишнего примерно {scan.human(spare)}"
                      if self.dupes else "Одинаковых файлов не нашлось")
        for group in self.dupes[:400]:
            head = self.row([f"{group[0].name} — копий: {len(group)}", scan.human(group[0].size)])
            for node in group:
                self.row([node.path, scan.human(node.size)], node, parent=head)
            head.setExpanded(True)

    def open_node(self, node):
        self.node = node
        self.fill()

    def up(self):
        if self.tabs.key() == "kinds":
            self.kind = None
        elif self.node and self.node.parent:
            self.node = self.node.parent
        self.fill()

    def twice(self, item, _column):
        if item.data(0, Qt.UserRole + 3):
            return self.find_dupes()
        kind = item.data(0, Qt.UserRole + 2)
        if kind:
            self.kind = kind
            return self.fill()
        node = item.data(0, NODE)
        if not node or not node.real:
            return
        if not node.folder:        # папку двойной щелчок раскрывает на месте
            reveal(node.path)

    # --- действия --------------------------------------------------------------------
    def selected(self):
        return list(self.basket.values())

    def pick_extra(self):
        """В каждой группе оставить один файл (с самым коротким путём), остальные — в набор."""
        for group in self.dupes or []:
            if len(group) > 1:
                keep = min(group, key=lambda n: (len(n.path), n.path))
                for node in group:
                    if node is keep:
                        self.basket.pop(id(node), None)
                    else:
                        self.basket[id(node)] = node
        self.fill()

    def tree_menu(self, point):
        item = self.tree.itemAt(point)
        node = item.data(0, NODE) if item else None
        if node:
            self.node_menu(node, self.tree.viewport().mapToGlobal(point))

    def node_menu(self, node, at):
        if not node.real:
            return
        path = node.path
        menu = round_menu(QMenu(self))
        if not node.folder:
            menu.addAction("Открыть", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(path)))
        else:
            menu.addAction("Разобрать эту папку", lambda: self.enter(node))
        menu.addAction("Показать в проводнике" if sys.platform == "win32" else "Показать в Finder",
                       lambda: reveal(path))
        menu.addAction("Копировать путь", lambda: QGuiApplication.clipboard().setText(path))
        ext = os.path.splitext(path)[1].lower()
        if not node.folder and ext in (*convert.VIDEO_TYPES, *convert.AUDIO_TYPES, ".jpg",
                                       ".jpeg", ".png", ".pdf"):
            menu.addAction("Сжать в LOVI", lambda: self.box.send([path], "compress"))
        menu.addSeparator()
        move = menu.addAction("В корзину", lambda: self.trash([node]))
        move.setEnabled(not scan.protected(path) and node is not self.result.root)
        dress(menu)
        menu.popup(at)

    def enter(self, node):
        self.node = node
        self.tabs.select("map")
        self.fill()

    def trash_selected(self):
        nodes = self.selected()
        if not nodes:
            return self.box.say("Сначала положи что-нибудь в набор")
        self.trash(nodes)

    def confirm(self, text):
        return sheet.confirm(self.window(), "Память", text, "Убрать", safe=True)

    def trash(self, nodes):
        if self.work.running:
            return
        allowed = [n for n in nodes if n.real and n.parent and not scan.protected(n.path)]
        picked = set(map(id, allowed))

        def covered(node):  # папка и файл из неё выделены вместе — хватит папки
            up = node.parent
            while up:
                if id(up) in picked:
                    return True
                up = up.parent
            return False

        allowed = [n for n in allowed if not covered(n)]
        if not allowed:
            return self.box.say("Это системное, отсюда не удаляю")
        if self.dupes:
            for group in self.dupes:
                if all(id(n) in picked for n in group):
                    if not self.confirm("Выделены все копии одного из файлов: не останется ни "
                                        "одной. Всё равно продолжить?"):
                        return
                    break
        size = sum(n.size for n in allowed)
        what = f"«{allowed[0].name}»" if len(allowed) == 1 else f"выбранное ({len(allowed)})"
        if not self.confirm(f"Убрать {what} в корзину? Это {scan.human(size)}.\n"
                            "Место освободится после очистки корзины."):
            return
        spots = self.spots(allowed)
        done, failed = 0, 0
        for node in allowed:
            if QFile.moveToTrash(node.path):
                scan.forget(self.result, node)
                self.drop(node)
                done += node.size
                if self.dupes:
                    self.dupes = [g for g in ([n for n in group if n is not node]
                                              for group in self.dupes) if len(g) > 1]
            else:
                failed += 1
        while self.node and self.node.parent and self.node not in self.node.parent.children:
            self.node = self.node.parent
        if done:
            self.smoke(spots)
        self.fill()
        self.box.say(f"В корзину: {scan.human(done)}"
                     + (f". Не получилось: {failed} (занято или нет прав)" if failed else ""))

    def spots(self, nodes):
        """Где на экране стоит то, что уходит: [(виджет, место, файл)]."""
        if self.views.currentIndex() == 0:
            return [(self.map, cell, node) for cell, node in self.map.cells if any(node is n for n in nodes)]
        out, item = [], self.tree.itemAt(4, 4) or self.tree.topLevelItem(0)
        while item is not None:
            box = self.tree.visualItemRect(item)
            if box.top() > self.tree.viewport().height():
                break
            node = item.data(0, NODE)
            if any(node is n for n in nodes):
                out.append((self.tree.viewport(), QRectF(0, box.top(), self.tree.viewport().width(), box.height()), node))
            item = self.tree.itemBelow(item)
        return out

    @staticmethod
    def smoke(spots):
        """«Дымка» над каждым, но не больше шести разом: дальше глаз уже не различает."""
        for widget, box, node in spots[:6]:
            if not os.path.exists(node.path):
                haze.puff(widget, box, quick=len(spots) > 1)

    def drop(self, gone):
        """Убрать из набора удалённое и всё, что лежало внутри него."""
        for key, node in list(self.basket.items()):
            up = node
            while up:
                if up is gone:
                    del self.basket[key]
                    break
                up = up.parent

    def export(self):
        if not self.result:
            return
        path, _ = QFileDialog.getSaveFileName(self.window(), "Отчёт", str(Path.home() /
                                              "Память LOVI.csv"), "CSV (*.csv)")
        if not path:
            return
        try:
            self.write_report(path)
            self.box.say("Отчёт сохранён")
        except OSError as error:
            self.box.say(f"Не получилось сохранить: {error.strerror or error}")

    def write_report(self, path):
        with open(path, "w", encoding="utf-8-sig", newline="") as file:
            out = csv.writer(file, delimiter=";")
            out.writerow(["Раздел", "Название или путь", "Байт", "Размер"])

            def safe(value):  # имя файла не должно стать формулой в таблице
                return "'" + value if value[:1] in "=+-@" else value

            for node in self.result.root.children:
                out.writerow(["Папка" if node.folder else "Файл", safe(node.name), node.size,
                              scan.human(node.size)])
            for node in self.result.top():
                out.writerow(["Крупный файл", safe(node.path), node.size, scan.human(node.size)])
            for key, (size, _) in self.result.kinds.items():
                out.writerow(["Вид", scan.NAMES[key], size, scan.human(size)])

    # --- общее с остальными инструментами ----------------------------------------------
    def escape(self):
        if self.work.running:
            self.cancel()
            return True
        if self.result and self.stack.currentIndex() == 2:
            if self.tabs.key() == "kinds" and self.kind:
                self.up()
                return True
            if self.node is not self.result.root and self.tabs.key() in ("map", "list"):
                self.up()
                return True
        return False

    def clear(self):
        pass

    def loaded(self):
        return bool(self.result)

    def shutdown(self):
        self.work.cancel()
        if self.work.thread:
            self.work.thread.join(3)
