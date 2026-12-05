"""«LOVI Память»: что занимает место на диске. Карта, список, крупные файлы, виды, дубликаты."""
import csv
import os
import subprocess
import sys
import time
from pathlib import Path

from PySide6.QtCore import QFile, QRectF, Qt, QUrl, Signal
from PySide6.QtGui import QLinearGradient, QColor, QDesktopServices, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import (QAbstractItemView, QFileDialog, QFrame, QHBoxLayout, QHeaderView,
                               QLabel, QMenu, QMessageBox, QProgressBar, QScrollArea,
                               QStackedWidget, QStyledItemDelegate, QToolTip, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from .. import convert, stats
from ..studio import FullPage
from ..toolwork import Cancelled
from ..screenrec.tiles import Tile
from ..widgets import T, Segmented, button, round_menu
from . import scan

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


class Treemap(QWidget):
    opened = Signal(object)   # провалиться в папку
    menu = Signal(object, object)

    def __init__(self):
        super().__init__()
        self.node = None
        self.cells = []  # (прямоугольник, узел, вложенный)
        self.hover = None
        self.setMouseTracking(True)

    def show_node(self, node):
        self.node, self.hover = node, None
        self.arrange()
        self.update()

    def arrange(self):
        self.cells = []
        if not self.node:
            return
        self.fill(self.node, QRectF(0, 0, self.width(), self.height()), 0)

    def fill(self, node, box, depth):
        items = [c for c in node.children if c.size > 0][:160]
        for child, rect in zip(items, scan.squarify([c.size for c in items], box.x(), box.y(),
                                                     box.width(), box.height())):
            cell = QRectF(*rect)
            if cell.width() < 3 or cell.height() < 3:
                continue
            self.cells.append((cell, child, depth))
            if depth == 0 and child.folder and cell.width() > 70 and cell.height() > 60:
                self.fill(child, cell.adjusted(5, 22, -5, -5), 1)

    def resizeEvent(self, _):
        self.arrange()

    def color(self, node):
        if not node.folder:
            return QColor(scan.COLORS[scan.kind_of(node.name)] if node.real else "#8D99BA")
        # папка красится по самому тяжёлому, что в ней лежит
        item = node
        while item.folder and item.children:
            item = item.children[0]
        return self.color(item) if not item.folder else QColor(scan.COLORS["other"])

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        metrics = p.fontMetrics()
        for cell, node, depth in self.cells:
            inner = cell.adjusted(1.5, 1.5, -1.5, -1.5)
            color = self.color(node)
            nested = depth == 0 and node.folder
            round_ = 12 if depth == 0 else 8
            if nested:  # папка — лёгкая подложка своего цвета
                fill = QColor(color)
                fill.setAlpha(46)
                p.setBrush(fill)
            else:
                light = QLinearGradient(inner.topLeft(), inner.bottomRight())
                light.setColorAt(0, color.lighter(126 if node is self.hover else 112))
                light.setColorAt(1, color.darker(96 if node is self.hover else 112))
                p.setBrush(light)
            p.setPen(QPen(QColor(T["fg"]), 1.5) if node is self.hover else Qt.NoPen)
            p.drawRoundedRect(inner, round_, round_)
            if inner.width() > 46 and inner.height() > 18:
                p.setPen(QColor(T["fg"] if nested else "#FFFFFF"))
                box = inner.adjusted(9, 4, -6, -3)
                name = os.path.basename(node.name) or node.name
                text = metrics.elidedText(f"{name} · {scan.human(node.size)}" if nested else name,
                                          Qt.ElideMiddle, int(box.width()))
                p.drawText(box, Qt.AlignLeft | Qt.AlignTop, text)
                if not nested and inner.height() > 38:
                    p.setPen(QColor(255, 255, 255, 190))
                    p.drawText(box.adjusted(0, 18, 0, 0), Qt.AlignLeft | Qt.AlignTop,
                               scan.human(node.size))
        if not self.cells:
            p.setPen(QColor(T["mu"]))
            p.drawText(self.rect(), Qt.AlignCenter, "Здесь пусто")
        p.end()

    def at(self, point):
        for cell, node, _ in reversed(self.cells):
            if cell.contains(point):
                return node
        return None

    def mouseMoveEvent(self, event):
        node = self.at(event.position())
        if node is not self.hover:
            self.hover = node
            self.update()
            self.setCursor(Qt.PointingHandCursor if node else Qt.ArrowCursor)
        if node:
            share = node.size / (self.node.size or 1) * 100
            QToolTip.showText(event.globalPosition().toPoint(),
                              f"{node.name}\n{scan.human(node.size)} · {share:.1f}%", self)

    def leaveEvent(self, _):
        self.hover = None
        self.update()

    def mousePressEvent(self, event):
        node = self.at(event.position())
        if not node:
            return
        if event.button() == Qt.RightButton:
            self.menu.emit(node, event.globalPosition().toPoint())
            return
        # щелчок по вложенному открывает папку первого уровня, потом дальше вглубь
        top = node
        while top.parent and top.parent is not self.node:
            top = top.parent
        if top.folder:
            self.opened.emit(top)

    def mouseDoubleClickEvent(self, event):
        node = self.at(event.position())
        if node and not node.folder and node.real:
            reveal(node.path)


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
    key, title, empty = "disk", "LOVI Память · ALFA", "Папка"
    want, least = (1140, 780), (940, 660)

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
        column.addWidget(self.busy_title, 0, Qt.AlignCenter)
        column.addWidget(self.busy_bar, 0, Qt.AlignCenter)
        column.addWidget(self.busy_note, 0, Qt.AlignCenter)
        column.addWidget(button("Отменить", "soft", self.cancel), 0, Qt.AlignCenter)
        self.stack.addWidget(busy)

        view = QWidget()
        column = QVBoxLayout(view)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(8)
        row = QHBoxLayout()
        self.tabs = Segmented(TABS, "map", 86, 34, True)
        self.tabs.changed.connect(lambda _: self.fill())
        row.addWidget(self.tabs)
        row.addStretch()
        for name, slot, mark, wide in (
                ("Пересканировать", lambda: self.run(self.target), "refresh", 160),
                ("Другой диск", self.home, "disk", 136)):
            item = Tile("act", name, slot, mark)
            item.setFixedSize(wide, 40)
            row.addWidget(item)
        column.addLayout(row)
        row = QHBoxLayout()
        self.up_btn = Tile("act", "Выше", self.up, "up")
        self.up_btn.setFixedSize(100, 34)
        self.crumb = QLabel()
        self.crumb.setObjectName("muted")
        row.addWidget(self.up_btn)
        row.addWidget(self.crumb, 1)
        report = Tile("act", "Отчёт CSV", self.export, "file")
        report.setFixedSize(132, 34)
        row.addWidget(report)
        column.addLayout(row)
        self.views = QStackedWidget()
        self.map = Treemap()
        self.map.opened.connect(self.open_node)
        self.map.menu.connect(self.node_menu)
        self.views.addWidget(self.map)
        self.tree = QTreeWidget()
        self.tree.setRootIsDecorated(False)
        self.tree.setUniformRowHeights(True)
        self.tree.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.tree_menu)
        self.tree.itemDoubleClicked.connect(self.twice)
        self.tree.setItemDelegateForColumn(2, ShareBar(self.tree))
        self.views.addWidget(self.tree)
        column.addWidget(self.views, 1)
        row = QHBoxLayout()
        self.legend = QLabel()
        self.legend.setWordWrap(True)
        row.addWidget(self.legend, 1)
        self.dupe_btn = button("Выбрать лишние копии", "soft", self.pick_extra)
        self.trash_btn = button("В корзину", "soft", self.trash_selected)
        row.addWidget(self.dupe_btn)
        row.addWidget(self.trash_btn)
        column.addLayout(row)
        self.stack.addWidget(view)
        self.paint_style()

    def paint_style(self):
        self.stack.setStyleSheet(f"""
QFrame#volume {{ background: {T['card']}; border: 1px solid {T['line']}; border-radius: 18px; }}
QFrame#volume QLabel {{ border: none; }}
QProgressBar {{ background: {T['soft']}; border: none; border-radius: 4px; }}
QProgressBar::chunk {{ background: {T['ac']}; border-radius: 4px; }}
QTreeWidget {{ background: {T['card']}; border: 1px solid {T['line']}; border-radius: 14px; padding: 4px; outline: 0; }}
QTreeWidget::item {{ height: 28px; }}
QTreeWidget::item:selected {{ background: {T['soft']}; color: {T['fg']}; }}
QHeaderView::section {{ background: transparent; border: none; color: {T['mu']}; padding: 4px 6px; font-size: 12px; }}
QHeaderView {{ background: transparent; }}
""")

    def retheme(self):
        super().retheme()
        self.paint_style()
        self.refresh()

    def layout_page(self, area):
        self.stack.setGeometry(area)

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
            self.stack.setCurrentIndex(2)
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
        for path, name, total, free in scan.volumes():
            card = QFrame()
            card.setObjectName("volume")
            row = QHBoxLayout(card)
            row.setContentsMargins(18, 14, 14, 14)
            column = QVBoxLayout()
            head = QLabel(name)
            head.setObjectName("head")
            column.addWidget(head)
            bar = QProgressBar()
            bar.setTextVisible(False)
            bar.setFixedHeight(8)
            bar.setRange(0, 1000)
            bar.setValue(int((total - free) / total * 1000))
            column.addWidget(bar)
            note = QLabel(f"Занято {scan.human(total - free)} из {scan.human(total)} · "
                          f"свободно {scan.human(free)}")
            note.setObjectName("muted")
            column.addWidget(note)
            row.addLayout(column, 1)
            row.addWidget(button("Разобрать", "go", lambda path=path: self.run(path)))
            self.start_column.addWidget(card)
        holder = QWidget()
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 4, 0, 0)
        for title, folder in (("Загрузки", "Downloads"), ("Рабочий стол", "Desktop"),
                              ("Документы", "Documents"), ("Вся моя папка", "")):
            path = str(Path.home() / folder) if folder else str(Path.home())
            if os.path.isdir(path):
                row.addWidget(button(title, "soft", lambda path=path: self.run(path)))
        row.addWidget(button("Выбрать папку…", "soft", self.browse))
        row.addStretch()
        self.start_column.addWidget(holder)
        hint = QLabel("Ничего не удаляется само. Всё, что уберёшь отсюда, уходит в корзину, "
                      "а системные папки защищены."
                      + (" macOS может спросить доступ к папкам: без него они не посчитаются."
                         if sys.platform == "darwin" else ""))
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        self.start_column.addWidget(hint)
        self.stack.setCurrentIndex(0)
        self.update()

    def browse(self):
        folder = QFileDialog.getExistingDirectory(self.window(), "Что разобрать", str(Path.home()))
        if folder:
            self.run(folder)

    def add(self, paths):
        for path in paths:
            self.run(path if os.path.isdir(path) else os.path.dirname(os.path.abspath(path)))
            return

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
        self.stack.setCurrentIndex(1)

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
        self.stack.setCurrentIndex(1)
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
                self.result, self.node, self.dupes, self.kind = result, result.root, None, None
                self.stack.setCurrentIndex(2)
                self.tabs.select("map")
                self.fill()
                stats.track("tool.disk")
            else:
                self.result = None
                self.home()
        else:
            if result is not None:
                self.dupes = result
            self.stack.setCurrentIndex(2)
            self.fill()
        if error:
            self.box.say("Не получилось: " + error)
        self.update()

    # --- показ -----------------------------------------------------------------------
    def row(self, values, node=None, share=None, color=None, parent=None):
        item = QTreeWidgetItem(values)
        item.setData(0, NODE, node)
        if share is not None:
            item.setData(2, SHARE, share)
        if color:
            item.setForeground(0, QColor(color))
        item.setTextAlignment(1, Qt.AlignRight | Qt.AlignVCenter)
        if parent is None:
            self.tree.addTopLevelItem(item)
        else:
            parent.addChild(item)
        return item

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
        self.trash_btn.setVisible(tab != "map" and not (tab == "kinds" and self.kind is None))
        self.crumb.setText(f"{node.path}  ·  {scan.human(node.size)}")
        self.legend.setText("   ".join(
            f"<span style='color:{color}; font-size:17px'>●</span>&nbsp;{name}" for _, name, color, _ in scan.KINDS)
            if tab == "map" else "Правая кнопка — что можно сделать с файлом")
        if tab == "map":
            self.map.show_node(node)
        elif tab == "list":
            self.columns(["Название", "Размер", "Доля", "Изменён"])
            for child in node.children[:2000]:
                self.row([("📁 " if child.folder else "") + child.name, scan.human(child.size), "",
                          self.date(child)], child, child.size / (node.size or 1))
        elif tab == "top":
            self.crumb.setText("Самые тяжёлые файлы")
            self.listing(self.result.top())
        elif tab == "kinds":
            if self.kind:
                self.crumb.setText(f"{scan.NAMES[self.kind]}: самые тяжёлые")
                self.listing(self.result.top(self.kind))
            else:
                self.crumb.setText("Двойной щелчок покажет самые тяжёлые файлы вида")
                self.columns(["Вид", "Размер", "Доля", "Файлов"])
                total = self.result.root.size or 1
                for key, (size, count) in sorted(self.result.kinds.items(), key=lambda x: -x[1][0]):
                    item = self.row([scan.NAMES[key], scan.human(size), "", str(count)],
                                    share=size / total, color=scan.COLORS[key])
                    item.setData(0, Qt.UserRole + 2, key)
        else:
            self.show_dupes()
        self.update()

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
            self.crumb.setText("Поиск читает содержимое файлов и может занять время")
            item = self.row(["▶  Найти дубликаты", ""])
            item.setData(0, Qt.UserRole + 3, True)
            return
        spare = sum(g[0].size * (len(g) - 1) for g in self.dupes)
        self.crumb.setText(f"Групп: {len(self.dupes)} · лишнего примерно {scan.human(spare)}"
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
        if node.folder:
            self.open_node(node)
        else:
            reveal(node.path)

    # --- действия --------------------------------------------------------------------
    def selected(self):
        return [n for n in (i.data(0, NODE) for i in self.tree.selectedItems()) if n and n.real]

    def pick_extra(self):
        """В каждой группе оставить один файл (с самым коротким путём), остальные выделить."""
        self.tree.clearSelection()
        for index in range(self.tree.topLevelItemCount()):
            head = self.tree.topLevelItem(index)
            kids = [head.child(i) for i in range(head.childCount())]
            if len(kids) > 1:
                keep = min(kids, key=lambda i: (len(i.data(0, NODE).path), i.data(0, NODE).path))
                for item in kids:
                    item.setSelected(item is not keep)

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
        menu.popup(at)

    def enter(self, node):
        self.node = node
        self.tabs.select("map")
        self.fill()

    def trash_selected(self):
        nodes = self.selected()
        if not nodes:
            return self.box.say("Сначала выдели, что убрать")
        self.trash(nodes)

    def confirm(self, text):
        return QMessageBox.question(self.window(), "LOVI Память", text) == QMessageBox.Yes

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
        done, failed = 0, 0
        for node in allowed:
            if QFile.moveToTrash(node.path):
                scan.forget(self.result, node)
                done += node.size
                if self.dupes:
                    self.dupes = [g for g in ([n for n in group if n is not node]
                                              for group in self.dupes) if len(g) > 1]
            else:
                failed += 1
        while self.node and self.node.parent and self.node not in self.node.parent.children:
            self.node = self.node.parent
        self.fill()
        self.box.say(f"В корзину: {scan.human(done)}"
                     + (f". Не получилось: {failed} (занято или нет прав)" if failed else ""))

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
