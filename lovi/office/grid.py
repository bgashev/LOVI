"""LOVI Grid: свои таблицы в стиле LOVI — как Excel, но проще и красивее.

Сверху вкладки и лента, под ними строка формул (адрес ячейки и что в ней записано), по центру сетка,
внизу листы книги и итоги выделения. Формулы, оформление, сортировка, фильтр, графики, XLSX/CSV/PDF,
отмена, буфер обмена с Excel и Google Таблицами, LOVI AI пишет формулы словами."""
import copy
import os
import tempfile

from PySide6.QtCore import QAbstractTableModel, QItemSelectionModel, QModelIndex, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QFont, QIcon, QImage, QKeySequence, QPainter, QPainterPath, QPen, QShortcut)
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QDialog, QFileDialog, QHBoxLayout, QHeaderView,
                               QInputDialog, QLabel, QLineEdit, QMenu, QMessageBox, QStyledItemDelegate,
                               QTableView, QVBoxLayout, QWidget)

from ..parts import font
from ..studio import TOP, FullPage
from ..toolparts import blend, painter
from ..voiceparts import Segments, cool, header, place_header
from ..widgets import T, button
from . import ai as officeai, glyphs, gridcore, gridio, ribbon
from .gridcore import FORMATS, col_name, parse_ref, ref_name, shown
from .ribbon import RButton, Ribbon, menu_style, round_menu
from .word import Capsule, Pill, ZoomGlass

SIDE = 22
TABS = (("file", "Файл"), ("home", "Главная"), ("ins", "Вставка"), ("fx", "Формулы"), ("data", "Данные"),
        ("view", "Вид"), ("ai", "LOVI AI"))
ROW_H, COL_W = 26, 96
QUICK = (("SUM", "Сумма"), ("AVERAGE", "Среднее"), ("MIN", "Минимум"), ("MAX", "Максимум"), ("COUNT", "Количество"))
ALL_FUNCS = (("СУММ", "Сумма чисел"), ("СРЗНАЧ", "Среднее"), ("МИН", "Наименьшее"), ("МАКС", "Наибольшее"),
             ("СЧЁТ", "Сколько чисел"), ("СЧЁТЗ", "Сколько непустых"), ("ЕСЛИ", "Если условие…"),
             ("ЕСЛИОШИБКА", "Если ошибка…"), ("ВПР", "Найти в таблице"), ("СУММЕСЛИ", "Сумма по условию"),
             ("СЧЁТЕСЛИ", "Счёт по условию"), ("ОКРУГЛ", "Округлить"), ("СЦЕП", "Склеить текст"),
             ("СЕГОДНЯ", "Сегодняшняя дата"), ("МЕДИАНА", "Медиана"), ("ПРОПИСН", "ПРОПИСНЫЕ"))


# --- модель ---------------------------------------------------------------------------------------
class Model(QAbstractTableModel):
    def __init__(self, page):
        super().__init__()
        self.page = page

    @property
    def sheet(self):
        return self.page.sheet

    def rowCount(self, parent=QModelIndex()):
        return max(200, self.sheet.last_row() + 60)

    def columnCount(self, parent=QModelIndex()):
        return max(26, self.sheet.last_col() + 8)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        r, c = index.row(), index.column()
        style = self.sheet.style(r, c)
        if role == Qt.DisplayRole:
            if self.page.formulas_shown:
                raw = self.sheet.raw(r, c)
                if isinstance(raw, str) and raw.startswith("="):
                    return raw
            value = self.page.book.value(self.sheet, r, c)
            return shown(value, style.get("fmt", "auto"), style.get("dec"))
        if role == Qt.EditRole:
            raw = self.sheet.raw(r, c)
            return "" if raw is None else str(raw)
        if role == Qt.TextAlignmentRole:
            align = style.get("align")
            if align:
                return {"left": Qt.AlignLeft, "center": Qt.AlignHCenter, "right": Qt.AlignRight}[align] | Qt.AlignVCenter
            value = self.page.book.value(self.sheet, r, c)
            numeric = isinstance(value, (int, float)) and not isinstance(value, bool)
            return (Qt.AlignRight if numeric else Qt.AlignLeft) | Qt.AlignVCenter
        if role == Qt.FontRole:
            face = QFont(self.page.view.font())
            if style.get("bold"):
                face.setBold(True)
            if style.get("italic"):
                face.setItalic(True)
            if style.get("underline"):
                face.setUnderline(True)
            if style.get("size"):
                face.setPointSizeF(style["size"] * self.page.zoom)
            return face
        if role == Qt.ForegroundRole:
            value = self.page.book.value(self.sheet, r, c)
            if isinstance(value, str) and value in gridcore.ERRORS:
                return QColor(T["bad"])
            return QColor(style.get("fg", "#1D1B18"))
        if role == Qt.BackgroundRole and style.get("bg"):
            return QColor(style["bg"])
        if role == Qt.ToolTipRole:
            raw = self.sheet.raw(r, c)
            if isinstance(raw, str) and raw.startswith("="):
                return f"{ref_name(r, c)}: {raw}"
        return None

    def setData(self, index, value, role=Qt.EditRole):
        if role != Qt.EditRole or not index.isValid():
            return False
        self.page.write_cells({(index.row(), index.column()): value})
        return True

    def flags(self, index):
        return Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsEditable

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role == Qt.DisplayRole:
            return col_name(section) if orientation == Qt.Horizontal else str(section + 1)
        if role == Qt.TextAlignmentRole:
            return Qt.AlignCenter
        return None

    def refresh(self):
        self.beginResetModel()
        self.endResetModel()


class Delegate(QStyledItemDelegate):
    """Сетка в стиле LOVI: мягкие линии, тонкие рамки, текущая ячейка — рамка акцента."""

    def __init__(self, page):
        super().__init__(page)
        self.page = page

    def createEditor(self, parent, option, index):
        editor = QLineEdit(parent)
        editor.setFrame(False)
        editor.setStyleSheet(f"QLineEdit {{ background: #FFFFFF; color: #1D1B18; border: 2px solid {T['ac']}; "
                             f"padding: 0 4px; font-size: {max(9, round(12 * self.page.zoom))}px; }}")
        editor.textEdited.connect(self.page.mirror)
        return editor

    def setEditorData(self, editor, index):
        if self.page.typed is not None:
            editor.setText(self.page.typed)
            self.page.typed = None
        else:
            editor.setText(index.data(Qt.EditRole) or "")
        self.page.mirror(editor.text())

    def paint(self, p, option, index):
        style = self.page.sheet.style(index.row(), index.column())
        super().paint(p, option, index)
        if style.get("border"):
            p.save()
            p.setPen(QPen(QColor("#5E5850"), 1))
            p.drawRect(QRectF(option.rect).adjusted(0, 0, -1, -1))
            p.restore()


class GridView(QTableView):
    def __init__(self, page):
        super().__init__(page)
        self.page = page
        self.setItemDelegate(Delegate(page))
        self.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.horizontalHeader().setDefaultSectionSize(COL_W)
        self.verticalHeader().setDefaultSectionSize(ROW_H)
        self.verticalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.horizontalHeader().setHighlightSections(True)
        self.verticalHeader().setHighlightSections(True)
        self.setCornerButtonEnabled(True)
        self.setWordWrap(False)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(page.context_menu)

    def restyle(self):
        pick = QColor(T["ac"])
        pick.setAlpha(46)
        rgba = f"rgba({pick.red()},{pick.green()},{pick.blue()},{pick.alpha()})"
        self.setStyleSheet(
            f"QTableView {{ background: #FFFFFF; gridline-color: #EAE4DA; border: none; color: #1D1B18;"
            f" selection-background-color: {rgba}; selection-color: #1D1B18; font-size: {max(9, round(12 * self.page.zoom))}px; }}"
            f"QHeaderView::section {{ background: {cool().name()}; color: {T['mu']}; border: none;"
            f" border-right: 1px solid {T['line']}; border-bottom: 1px solid {T['line']}; padding: 0 4px;"
            f" font-size: {max(9, round(11 * self.page.zoom))}px; font-weight: 600; }}"
            f"QHeaderView::section:checked {{ background: {T['soft']}; color: {T['fg']}; }}"
            f"QTableCornerButton::section {{ background: {cool().name()}; border: none; }}"
            f"QScrollBar {{ background: transparent; width: 10px; height: 10px; margin: 2px; }}"
            f"QScrollBar::handle {{ background: {T['line']}; border-radius: 3px; min-height: 40px; min-width: 40px; }}"
            "QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page { width: 0; height: 0; background: none; }")

    def paintEvent(self, event):
        super().paintEvent(event)
        current = self.currentIndex()
        if not current.isValid() or self.state() == QAbstractItemView.EditingState:
            return
        rect = self.visualRect(current)
        span_r, span_c = self.rowSpan(current.row(), current.column()), self.columnSpan(current.row(), current.column())
        if span_r > 1 or span_c > 1:
            rect = self.visualRect(current).united(
                self.visualRect(self.model().index(current.row() + span_r - 1, current.column() + span_c - 1)))
        p = QPainter(self.viewport())
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(T["ac"]), 2))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(rect).adjusted(1, 1, -1, -1), 2, 2)
        p.setBrush(QColor(T["ac"]))
        p.setPen(QPen(QColor("#FFFFFF"), 1.5))
        p.drawRect(QRectF(rect.right() - 3, rect.bottom() - 3, 6, 6))   # «ручка» как в Excel
        p.end()

    def wheelEvent(self, event):
        if event.modifiers() & Qt.ControlModifier:      # Ctrl + колёсико — масштаб, как в Excel
            self.page.set_zoom(self.page.zoom * (1.1 if event.angleDelta().y() > 0 else 1 / 1.1))
            return event.accept()
        super().wheelEvent(event)

    def keyPressEvent(self, event):
        page = self.page
        key, mods = event.key(), event.modifiers()
        if self.state() != QAbstractItemView.EditingState:
            if key in (Qt.Key_Delete, Qt.Key_Backspace):
                return page.clear_cells()
            if key in (Qt.Key_Return, Qt.Key_Enter):
                return page.step(1 if not mods & Qt.ShiftModifier else -1, 0)
            if key == Qt.Key_Tab:
                return page.step(0, 1)
            if key == Qt.Key_Backtab:
                return page.step(0, -1)
            text = event.text()
            if text and text.isprintable() and not mods & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier):
                page.typed = text          # как в Excel: начал печатать — ячейка сразу правится
                self.edit(self.currentIndex())
                return
        super().keyPressEvent(event)

    def closeEditor(self, editor, hint):
        super().closeEditor(editor, QStyledItemDelegate.NoHint)
        self.page.formula.setText(self.page.raw_here())
        if hint == QStyledItemDelegate.SubmitModelCache:
            self.page.step(1, 0)
        elif hint == QStyledItemDelegate.EditNextItem:
            self.page.step(0, 1)
        elif hint == QStyledItemDelegate.EditPreviousItem:
            self.page.step(0, -1)


# --- нижняя полоса листов -------------------------------------------------------------------------
class SheetTabs(QWidget):
    """Листы книги капсулами: щелчок — открыть, двойной — переименовать, правая кнопка — меню, «+» — новый."""
    picked = Signal(int)
    added = Signal()
    renamed = Signal(int)
    menu = Signal(int, QPointF)

    def __init__(self, page):
        super().__init__(page)
        self.page, self.hits, self.hover = page, [], -2
        self.setMouseTracking(True)
        self.setFixedHeight(32)

    def paintEvent(self, _):
        p = painter(self)
        self.hits = []
        x = 0
        p.setFont(font(12, False))
        for i, sheet in enumerate(self.page.book.sheets):
            wide = p.fontMetrics().horizontalAdvance(sheet.name) + 28
            rect = QRectF(x, 1, wide, 30)
            on = i == self.page.current
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["card"]) if on else (QColor(T["soft"]) if self.hover == i else cool()))
            p.drawRoundedRect(rect, 15, 15)
            if on:
                p.setPen(QPen(QColor(T["ac"]), 1.6))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(rect.adjusted(.8, .8, -.8, -.8), 14, 14)
            p.setPen(QColor(T["fg"] if on else T["mu"]))
            p.drawText(rect, Qt.AlignCenter, sheet.name)
            self.hits.append((rect, i))
            x += wide + 6
        plus = QRectF(x, 1, 30, 30)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]) if self.hover == -1 else cool())
        p.drawEllipse(plus)
        glyphs.draw(p, "plus", plus.adjusted(8, 8, -8, -8), T["fg"])
        self.hits.append((plus, -1))
        self.setMinimumWidth(int(x + 32))

    def at(self, pos):
        return next((i for rect, i in self.hits if rect.contains(pos)), -2)

    def mouseMoveEvent(self, event):
        i = self.at(event.position())
        if i != self.hover:
            self.hover = i
            self.setCursor(Qt.PointingHandCursor if i != -2 else Qt.ArrowCursor)
            self.update()

    def leaveEvent(self, _):
        self.hover = -2
        self.update()

    def mousePressEvent(self, event):
        i = self.at(event.position())
        if i == -1:
            self.added.emit()
        elif i >= 0 and event.button() == Qt.RightButton:
            self.menu.emit(i, event.globalPosition())
        elif i >= 0:
            self.picked.emit(i)

    def mouseDoubleClickEvent(self, event):
        i = self.at(event.position())
        if i >= 0:
            self.renamed.emit(i)


# --- график ---------------------------------------------------------------------------------------
PALETTE = ("#FF5C39", "#6B5CFF", "#2F9E6E", "#F2A13C", "#2F6FD6", "#B04CB5", "#5E5850")


class Chart(QWidget):
    def __init__(self, labels, series, kind="bar"):
        super().__init__()
        self.labels, self.series, self.kind = labels, series, kind
        self.setMinimumSize(560, 340)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        draw_chart(p, QRectF(self.rect()), self.labels, self.series, self.kind)


def draw_chart(p, box, labels, series, kind):
    p.fillRect(box, QColor("#FFFFFF"))
    if not series:
        return
    area = box.adjusted(56, 24, -20, -56)
    p.setFont(font(10, False))
    if kind == "pie":
        values = [max(0.0, v) for v in series[0][1]]
        total = sum(values) or 1
        side = min(area.width() * .6, area.height())
        circle = QRectF(area.left(), area.center().y() - side / 2, side, side)
        angle = 90 * 16
        for i, value in enumerate(values):
            span = -int(value / total * 360 * 16)
            p.setPen(QPen(QColor("#FFFFFF"), 2))
            p.setBrush(QColor(PALETTE[i % len(PALETTE)]))
            p.drawPie(circle, angle, span)
            angle += span
        for i, (label, value) in enumerate(zip(labels, values)):
            y = area.top() + i * 22
            if y > area.bottom():
                break
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(PALETTE[i % len(PALETTE)]))
            p.drawRoundedRect(QRectF(circle.right() + 24, y + 5, 12, 12), 3, 3)
            p.setPen(QColor("#1D1B18"))
            p.drawText(QRectF(circle.right() + 42, y, 220, 22), Qt.AlignVCenter,
                       f"{label} — {shown(value)} ({value / total * 100:.0f} %)")
        return
    every = [v for _, values in series for v in values]
    low, high = min(0.0, min(every)), max(0.0, max(every))
    if high == low:
        high = low + 1
    y_of = lambda v: area.bottom() - (v - low) / (high - low) * area.height()
    p.setPen(QPen(QColor("#EAE4DA"), 1))
    for k in range(5):
        v = low + (high - low) * k / 4
        y = y_of(v)
        p.drawLine(QPointF(area.left(), y), QPointF(area.right(), y))
        p.setPen(QColor("#8C8378"))
        p.drawText(QRectF(box.left(), y - 9, 50, 18), Qt.AlignRight | Qt.AlignVCenter, shown(round(v, 2)))
        p.setPen(QPen(QColor("#EAE4DA"), 1))
    count = max(len(values) for _, values in series)
    step = area.width() / max(1, count)
    for i, label in enumerate(labels[:count]):
        p.setPen(QColor("#5E5850"))
        p.drawText(QRectF(area.left() + i * step, area.bottom() + 6, step, 18), Qt.AlignCenter,
                   p.fontMetrics().elidedText(str(label), Qt.ElideRight, int(step - 4)))
    for s, (name, values) in enumerate(series):
        colour = QColor(PALETTE[s % len(PALETTE)])
        if kind == "bar":
            width = step * .7 / len(series)
            for i, v in enumerate(values):
                x = area.left() + i * step + step * .15 + s * width
                top, base = y_of(max(v, 0)), y_of(min(v, 0))
                p.setPen(Qt.NoPen)
                p.setBrush(colour)
                p.drawRoundedRect(QRectF(x, top, width - 2, max(1.0, base - top)), 4, 4)
        else:
            path = QPainterPath()
            for i, v in enumerate(values):
                point = QPointF(area.left() + i * step + step / 2, y_of(v))
                path.moveTo(point) if i == 0 else path.lineTo(point)
            p.setPen(QPen(colour, 2.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
            p.setBrush(colour)
            for i, v in enumerate(values):
                p.drawEllipse(QPointF(area.left() + i * step + step / 2, y_of(v)), 3.5, 3.5)
        p.setPen(Qt.NoPen)
        p.setBrush(colour)
        p.drawRoundedRect(QRectF(area.left() + s * 140, box.bottom() - 24, 12, 12), 3, 3)
        p.setPen(QColor("#1D1B18"))
        p.drawText(QRectF(area.left() + s * 140 + 18, box.bottom() - 28, 120, 20), Qt.AlignVCenter, str(name))


# --- страница -------------------------------------------------------------------------------------
class GridPage(FullPage):
    key, title = "gridcraft", "LOVI Grid"
    empty = "Открыть таблицу"
    masks = "Таблицы (*.xlsx *.xlsm *.csv *.tsv *.txt)"
    want, least = (1200, 800), (1150, 700)

    def __init__(self, box):
        super().__init__(box)
        self.consent.hide()
        self.book = gridcore.Book()
        self.current = 0
        self.path, self.dirty, self.note = "", False, ""
        self.zoom, self.typed, self.tab_key = 1.0, None, "home"
        self.formulas_shown = False
        self.past, self.future = [], []
        self.model = Model(self)
        self.view = GridView(self)
        self.view.setModel(self.model)
        self.view.restyle()
        self.view.selectionModel().currentChanged.connect(lambda *_: self.follow())
        self.view.selectionModel().selectionChanged.connect(lambda *_: self.totals())
        self.view.horizontalHeader().sectionResized.connect(self.col_resized)
        self.view.verticalHeader().sectionResized.connect(self.row_resized)
        self.tabs = Segments(TABS, "home", 84, 38, True)
        self.tabs.setParent(self)
        self.tabs.changed.connect(self.pick_tab)
        self.ribbon = Ribbon(self.act, self.pick, self)
        self.cap = Capsule((("undo", "Отменить", "Ctrl+Z", self.undo), ("redo", "Вернуть", "Ctrl+Y", self.redo),
                            ("share", "Отправить · LOVI Drop", "", self.to_drop)), self)
        self.save_btn = button("Сохранить", "acc", self.save)
        self.save_btn.setParent(self)
        self.save_btn.setToolTip("Сохранить  ·  Ctrl+S")
        self.name_box = QLineEdit(self)
        self.name_box.setAlignment(Qt.AlignCenter)
        self.name_box.setToolTip("Адрес ячейки: напиши, например, C12 и нажми Enter")
        self.name_box.returnPressed.connect(self.jump)
        self.formula = QLineEdit(self)
        self.formula.setPlaceholderText("Значение или формула, например =СУММ(A1:A10)")
        self.formula.returnPressed.connect(self.formula_done)
        self.formula.textEdited.connect(lambda _: setattr(self, "formula_dirty", True))
        self.formula_dirty = False
        self.sheets = SheetTabs(self)
        self.sheets.picked.connect(self.open_sheet)
        self.sheets.added.connect(self.add_sheet)
        self.sheets.renamed.connect(self.rename_sheet)
        self.sheets.menu.connect(self.sheet_menu)
        self.sum_pill = Pill("sum", self)
        self.state_pill = Pill("save", self)
        self.zoom_glass = ZoomGlass(self)
        self.zoom_glass.changed.connect(self.set_zoom)
        from ..toolbox import Work
        self.thinker = Work(self)
        self.thinker.finished.connect(self.ai_done)
        self.ai_mode = ""
        self.shortcuts()
        self.restyle_fields()
        self.build_ribbon()
        self.load_sheet()
        self.arrange()

    # --- витрина ---
    @property
    def sheet(self):
        return self.book.sheets[self.current]

    def loaded(self):
        return True

    def status(self):
        name = os.path.basename(self.path) if self.path else "Новая таблица"
        if self.note:
            return f"{name} · {self.note}"
        return f"{name} · изменена" if self.dirty else name

    def add(self, paths):
        found = [p for p in paths if os.path.splitext(p)[1].lower() in gridio.KINDS]
        if found and self.can_leave():
            self.open_file(found[0])

    def take(self, paths):
        self.add(paths)

    def clear(self):
        pass

    def refresh(self):
        super().refresh()
        self.arrange()
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self.view.setFocus)

    def retheme(self):
        self.view.restyle()
        self.restyle_fields()
        self.build_ribbon()
        self.update()

    def restyle_fields(self):
        style = (f"QLineEdit {{ background: {T['card']}; border: 1px solid {T['line']}; border-radius: 12px; "
                 f"padding: 4px 10px; color: {T['fg']}; font-size: 13px; }}"
                 f"QLineEdit:focus {{ border: 1.5px solid {T['ac']}; }}")
        self.name_box.setStyleSheet(style + "QLineEdit { font-weight: 700; }")
        self.formula.setStyleSheet(style + "QLineEdit { font-family: 'Consolas', 'Menlo', monospace; }")

    # --- геометрия ---
    def arrange(self):
        if not hasattr(self, "ribbon"):
            return
        w, h = self.width(), self.height()
        place_header(self, TOP, SIDE)
        self.save_btn.setFixedHeight(40)
        self.save_btn.setIcon(QIcon(glyphs.pixmap("save", "#FFFFFF", 18)))
        self.save_btn.setIconSize(QSize(18, 18))
        self.save_btn.setStyleSheet("min-height: 40px; max-height: 40px; border-radius: 20px; padding: 0 18px;"
                                    " font-weight: 700;")
        self.save_btn.adjustSize()
        right = w - SIDE - self.save_btn.width()
        self.save_btn.move(right, TOP)
        self.cap.move(right - 8 - self.cap.width(), TOP + (40 - self.cap.height()) // 2)
        top = ribbon.place_tabs(self, self.tabs, TOP, SIDE, w)
        self.ribbon.setGeometry(SIDE, top, w - 2 * SIDE, self.ribbon.height())
        y = self.ribbon.geometry().bottom() + 10
        self.name_box.setGeometry(SIDE, y, 92, 34)
        self.formula.setGeometry(SIDE + 92 + 40, y, w - 2 * SIDE - 92 - 40, 34)
        y += 44
        self.view.setGeometry(SIDE, y, w - 2 * SIDE, h - y - 92)
        self.sheets.move(SIDE, h - 84)
        self.sheets.resize(max(self.sheets.minimumWidth(), 200), 32)
        bottom = h - 44
        self.sum_pill.move(SIDE, bottom)
        self.state_pill.move(SIDE + self.sum_pill.width() + 8, bottom)
        self.zoom_glass.move(w - SIDE - self.zoom_glass.width(), bottom)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange()

    def paintEvent(self, _):
        p = painter(self)
        room = (self.tabs.x() if getattr(self, "tabs_inline", False) else self.cap.x()) - (SIDE + 52) - 24
        header(p, self.title, self.status(), TOP, SIDE, room)
        box = QRectF(self.view.geometry()).adjusted(-1, -1, 1, 1)
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(box, 8, 8)
        fx = QRectF(SIDE + 92 + 6, self.formula.y() + 3, 28, 28)
        p.setPen(Qt.NoPen)
        p.setBrush(cool())
        p.drawEllipse(fx)
        glyphs.draw(p, "fn", fx.adjusted(6, 6, -6, -6), T["fg"])

    # --- лента ---
    def pick_tab(self, key):
        self.tab_key = key
        self.build_ribbon()

    def build_ribbon(self):
        self.ribbon.build(self.spec(self.tab_key))
        self.mark()

    def spec(self, tab):
        icon = lambda g, tip, a, keys="", bar=None: ("icon", g, tip, a, keys, bar)
        if tab == "file":
            return [("Книга", [("big", "plus", "Новая", "new", "Ctrl+N", False),
                               ("big", "open", "Открыть", "open", "Ctrl+O", False)]),
                    ("Сохранить", [("big", "save", "Сохранить", "save", "Ctrl+S", False),
                                   ("col", [("small", "sheet", "Как XLSX", "as-xlsx", "", False),
                                            ("small", "csv", "Как CSV", "as-csv", "", False)]),
                                   ("big", "pdf", "PDF", "as-pdf", "", False)]),
                    ("Ещё", [("big", "share", "LOVI Drop", "drop", "", False)])]
        if tab == "ins":
            return [("Ячейки", [("col", [("small", "rowup", "Строку выше", "row-up", "", False),
                                         ("small", "rowdn", "Строку ниже", "row-down", "", False)]),
                                ("col", [("small", "colle", "Столбец слева", "col-left", "", False),
                                         ("small", "colri", "Столбец справа", "col-right", "", False)])]),
                    ("Графики", [("big", "chart", "График", "chart", "", True)]),
                    ("Лист", [("big", "sheet", "Новый лист", "sheet-add", "", False)]),
                    ("Значения", [("col", [("small", "dt", "Дата", "date", "Ctrl+;", False),
                                           ("small", "sum", "Автосумма", "autosum", "Alt+=", False)])])]
        if tab == "fx":
            return [("Быстрые", [("big", "sum", "Сумма", "fx-SUM", "Alt+=", False),
                                 ("col", [("small", "fn", "Среднее", "fx-AVERAGE", "", False),
                                          ("small", "fn", "Количество", "fx-COUNT", "", False)]),
                                 ("col", [("small", "up", "Максимум", "fx-MAX", "", False),
                                          ("small", "dn", "Минимум", "fx-MIN", "", False)])]),
                    ("Библиотека", [("big", "fn", "Все функции", "fx-all", "", True)]),
                    ("Проверка", [("big", "find", "Показать формулы", "show-formulas", "", False)])]
        if tab == "data":
            return [("Сортировка", [("col", [("small", "sortup", "А → Я", "sort-up", "", False),
                                             ("small", "sortdn", "Я → А", "sort-down", "", False)])]),
                    ("Фильтр", [("col", [("small", "filter", "По значению", "filter", "", False),
                                         ("small", "x", "Сбросить", "unfilter", "", False)])]),
                    ("Инструменты", [("big", "copy", "Без дублей", "dedupe", "", False),
                                     ("big", "dn", "Заполнить", "fill-down", "Ctrl+D", False),
                                     ("big", "loop", "Ряд", "series", "", False)]),
                    ("Закрепить", [("col", [("small", "freeze", "Верхнюю строку", "freeze-row", "", False),
                                            ("small", "freeze", "Первый столбец", "freeze-col", "", False)])])]
        if tab == "view":
            return [("Масштаб", [("big", "zoom", "100 %", "z100", "", False),
                                 ("col", [("small", "up", "Крупнее", "zin", "", False),
                                          ("small", "dn", "Мельче", "zout", "", False)])]),
                    ("Сетка", [("col", [("small", "aj", "Ширина по тексту", "autofit", "", False),
                                        ("small", "rows", "Обычная высота", "rows-reset", "", False)])])]
        if tab == "ai":
            return [("Формулы", [("big", "spark", "Формула словами", "ai-formula", "", False),
                                 ("big", "fn", "Объяснить", "ai-explain", "", False)]),
                    ("Данные", [("big", "chart", "Выводы", "ai-insight", "", False),
                                ("big", "lang", "Перевести", "ai-translate", "", True),
                                ("big", "clear", "Исправить текст", "ai-fix", "", False)])]
        return [("Буфер", [("big", "paste", "Вставить", "paste", "Ctrl+V", False),
                           ("col", [icon("cut", "Вырезать", "cut", "Ctrl+X"), icon("copy", "Копировать", "copy", "Ctrl+C")])]),
                ("Шрифт", [("col", [("row", [icon("b", "Жирный", "bold", "Ctrl+B"), icon("i", "Курсив", "italic", "Ctrl+I"),
                                             icon("u", "Подчёркнутый", "underline", "Ctrl+U")]),
                                    ("row", [icon("color", "Цвет текста", "fore", "", lambda: getattr(self, "fore", "#C93A1B")),
                                             icon("fillc", "Заливка", "back", "", lambda: getattr(self, "back", "#FFE48A")),
                                             icon("border", "Рамка", "border")])]),
                           ("drop", "size", 56, self.font_size, "Размер")]),
                ("Выравнивание", [("col", [("row", [icon("al", "Влево", "left"), icon("ac", "По центру", "center"),
                                                    icon("ar", "Вправо", "right")]),
                                           ("row", [icon("wrap", "Перенос текста", "wrap"),
                                                    icon("merge", "Объединить ячейки", "merge"),
                                                    icon("split", "Разъединить", "unmerge")])])]),
                ("Число", [("col", [("drop", "fmt", 96, self.fmt_name, "Формат"),
                                    ("row", [icon("money", "Деньги ₸", "fmt-money"), icon("pct", "Процент", "fmt-pct"),
                                             icon("up", "Больше знаков", "dec-up"), icon("dn", "Меньше знаков", "dec-down")])])]),
                ("Правка", [("big", "sum", "Сумма", "autosum", "Alt+=", False),
                            ("col", [("small", "find", "Найти", "find", "Ctrl+F", False),
                                     ("small", "clear", "Очистить", "clear-all", "", True)])])]

    def font_size(self):
        size = self.style_here().get("size")
        return f"{size:g}" if size else "11"

    def fmt_name(self):
        return FORMATS.get(self.style_here().get("fmt", "auto"), "Общий")

    def style_here(self):
        index = self.view.currentIndex()
        return self.sheet.style(index.row(), index.column()) if index.isValid() else {}

    def mark(self):
        style = self.style_here()
        self.ribbon.mark({"bold": style.get("bold"), "italic": style.get("italic"), "underline": style.get("underline"),
                          "left": style.get("align") == "left", "center": style.get("align") == "center",
                          "right": style.get("align") == "right", "wrap": style.get("wrap"),
                          "border": style.get("border"), "show-formulas": self.formulas_shown,
                          "fmt-money": style.get("fmt") == "money", "fmt-pct": style.get("fmt") == "pct"})

    # --- клавиши ---
    def shortcuts(self):
        keys = {"Ctrl+B": "bold", "Ctrl+I": "italic", "Ctrl+U": "underline", "Ctrl+S": "save", "Ctrl+O": "open",
                "Ctrl+N": "new", "Ctrl+Z": "undo", "Ctrl+Y": "redo", "Ctrl+Shift+Z": "redo", "Ctrl+C": "copy",
                "Ctrl+X": "cut", "Ctrl+V": "paste", "Ctrl+D": "fill-down", "Ctrl+R": "fill-right", "Alt+=": "autosum",
                "Ctrl+;": "date", "Ctrl+F": "find", "F2": "edit", "Ctrl+Home": "home", "Escape": "escape",
                "Ctrl+=": "zin", "Ctrl++": "zin", "Ctrl+-": "zout", "Ctrl+0": "z100", "Ctrl+Shift+S": "save"}
        for combo, action in keys.items():
            short = QShortcut(QKeySequence(combo), self)
            short.setContext(Qt.WidgetWithChildrenShortcut)
            short.activated.connect(lambda action=action: self.act(action, None))

    # --- выделение ---
    def chosen(self):
        """Выделенные ячейки (строка, столбец); без выделения — текущая."""
        found = sorted({(i.row(), i.column()) for i in self.view.selectionModel().selectedIndexes()})
        if not found:
            here = self.view.currentIndex()
            found = [(here.row(), here.column())] if here.isValid() else [(0, 0)]
        return found

    def bounds(self):
        cells = self.chosen()
        rows = [r for r, _ in cells]
        cols = [c for _, c in cells]
        return min(rows), min(cols), max(rows), max(cols)

    def raw_here(self):
        index = self.view.currentIndex()
        raw = self.sheet.raw(index.row(), index.column()) if index.isValid() else ""
        return "" if raw is None else str(raw)

    def follow(self):
        index = self.view.currentIndex()
        if index.isValid():
            self.name_box.setText(ref_name(index.row(), index.column()))
            self.formula.setText(self.raw_here())
            self.formula_dirty = False
        self.mark()
        self.totals()

    def mirror(self, text):
        self.formula.setText(text)

    def totals(self):
        cells = self.chosen()
        numbers = []
        filled = 0
        for r, c in cells[:20000]:
            value = self.book.value(self.sheet, r, c)
            if value not in (None, ""):
                filled += 1
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                numbers.append(float(value))
        if len(cells) > 1 and numbers:
            text = (f"Сумма <b style='color:{T['fg']}'>{shown(sum(numbers), decimals=None)}</b> · среднее "
                    f"<b style='color:{T['fg']}'>{shown(round(sum(numbers) / len(numbers), 4))}</b> · "
                    f"количество <b style='color:{T['fg']}'>{filled}</b>")
        else:
            text = f"Лист <b style='color:{T['fg']}'>{self.sheet.name}</b> · заполнено ячеек " \
                   f"<b style='color:{T['fg']}'>{len(self.sheet.cells)}</b>"
        self.sum_pill.say(text)
        self.state_pill.say("Не сохранено" if self.dirty else ("Сохранено" if self.path else "Новая таблица"))
        self.arrange()

    def step(self, dr, dc):
        index = self.view.currentIndex()
        r = max(0, index.row() + dr) if index.isValid() else 0
        c = max(0, index.column() + dc) if index.isValid() else 0
        target = self.model.index(r, c)
        self.view.setCurrentIndex(target)
        self.view.scrollTo(target)

    def jump(self):
        spot = parse_ref(self.name_box.text())
        if spot is None:
            return self.box.say("Адрес вроде B12 или AA3")
        self.step_to(*spot)

    def step_to(self, r, c):
        target = self.model.index(r, c)
        self.view.setCurrentIndex(target)
        self.view.scrollTo(target, QAbstractItemView.PositionAtCenter)
        self.view.setFocus()

    def formula_done(self):
        index = self.view.currentIndex()
        if index.isValid():
            self.write_cells({(index.row(), index.column()): self.formula.text()})
            self.step(1, 0)
            self.view.setFocus()

    # --- правки с отменой ---
    def snapshot(self):
        sheet = self.sheet
        return (self.current, dict(sheet.cells), copy.deepcopy(sheet.styles), dict(sheet.widths), dict(sheet.heights),
                list(sheet.spans), sheet.freeze, set(sheet.hidden), [s.name for s in self.book.sheets])

    def remember(self):
        self.past.append(self.snapshot())
        self.past = self.past[-120:]
        self.future = []

    def restore(self, state):
        index, cells, styles, widths, heights, spans, freeze, hidden, _ = state
        self.current = min(index, len(self.book.sheets) - 1)
        sheet = self.sheet
        sheet.cells, sheet.styles, sheet.widths, sheet.heights = cells, styles, widths, heights
        sheet.spans, sheet.freeze, sheet.hidden = spans, freeze, hidden
        self.book.touch()
        self.load_sheet()
        self.changed()

    def undo(self):
        if self.past:
            self.future.append(self.snapshot())
            self.restore(self.past.pop())

    def redo(self):
        if self.future:
            self.past.append(self.snapshot())
            self.restore(self.future.pop())

    def changed(self):
        self.book.touch()
        self.dirty = True
        self.model.layoutChanged.emit()
        self.view.viewport().update()
        self.follow()
        self.update()

    def write_cells(self, values, remember=True):
        if remember:
            self.remember()
        for (r, c), raw in values.items():
            text = raw if not isinstance(raw, str) else raw.rstrip("\n")
            self.book.set(self.sheet, r, c, text)
        self.changed()

    def styled(self, change):
        """Поменять оформление всех выделенных ячеек: change(dict стиля)."""
        self.remember()
        for r, c in self.chosen():
            style = dict(self.sheet.styles.get((r, c), {}))
            change(style)
            style = {k: v for k, v in style.items() if v not in (None, False, "")}
            if style:
                self.sheet.styles[(r, c)] = style
            else:
                self.sheet.styles.pop((r, c), None)
        self.changed()

    def toggle_style(self, key):
        on = not self.style_here().get(key)
        self.styled(lambda s: s.__setitem__(key, on))

    def clear_cells(self, what="all"):
        self.remember()
        for spot in self.chosen():
            if what in ("all", "values"):
                self.sheet.cells.pop(spot, None)
            if what in ("all", "styles"):
                self.sheet.styles.pop(spot, None)
        self.changed()

    # --- действия ---
    def act(self, action, anchor):
        typing = QApplication.focusWidget()
        if isinstance(typing, QLineEdit) and action in ("copy", "cut", "paste", "undo", "redo"):
            return getattr(typing, action)()        # пока правят текст ячейки — буфер этого поля
        simple = {
            "clear-cells": self.clear_cells,
            "bold": lambda: self.toggle_style("bold"), "italic": lambda: self.toggle_style("italic"),
            "underline": lambda: self.toggle_style("underline"), "wrap": lambda: self.toggle_style("wrap"),
            "border": lambda: self.toggle_style("border"),
            "left": lambda: self.styled(lambda s: s.__setitem__("align", "left")),
            "center": lambda: self.styled(lambda s: s.__setitem__("align", "center")),
            "right": lambda: self.styled(lambda s: s.__setitem__("align", "right")),
            "fmt-money": lambda: self.styled(lambda s: s.__setitem__("fmt", None if s.get("fmt") == "money" else "money")),
            "fmt-pct": lambda: self.styled(lambda s: s.__setitem__("fmt", None if s.get("fmt") == "pct" else "pct")),
            "dec-up": lambda: self.decimals(1), "dec-down": lambda: self.decimals(-1),
            "merge": self.merge, "unmerge": self.unmerge, "undo": self.undo, "redo": self.redo,
            "copy": self.copy, "cut": self.cut, "paste": self.paste, "fill-down": lambda: self.fill(True),
            "fill-right": lambda: self.fill(False), "autosum": lambda: self.quick("SUM"),
            "date": self.today, "find": self.find, "edit": lambda: self.view.edit(self.view.currentIndex()),
            "home": lambda: self.step_to(0, 0), "escape": self.escape,
            "new": self.new, "open": self.browse, "save": self.save, "drop": self.to_drop,
            "as-xlsx": lambda: self.save_as("xlsx"), "as-csv": lambda: self.save_as("csv"),
            "as-pdf": lambda: self.save_as("pdf"),
            "row-up": lambda: self.insert_rows(False), "row-down": lambda: self.insert_rows(True),
            "col-left": lambda: self.insert_cols(False), "col-right": lambda: self.insert_cols(True),
            "row-del": self.delete_rows, "col-del": self.delete_cols, "sheet-add": self.add_sheet,
            "sort-up": lambda: self.sort(False), "sort-down": lambda: self.sort(True),
            "filter": self.filter_value, "unfilter": self.unfilter, "dedupe": self.dedupe, "series": self.series,
            "freeze-row": lambda: self.freeze(1, 0), "freeze-col": lambda: self.freeze(0, 1),
            "z100": lambda: self.set_zoom(1.0), "zin": lambda: self.set_zoom(self.zoom * 1.15),
            "zout": lambda: self.set_zoom(self.zoom / 1.15), "autofit": self.autofit, "rows-reset": self.rows_reset,
            "show-formulas": self.show_formulas, "ai-formula": self.ai_formula, "ai-explain": self.ai_explain,
            "ai-insight": self.ai_insight, "ai-fix": lambda: self.ai_cells("fix"),
        }
        if action in simple:
            return simple[action]()
        if action.startswith("fx-") and action != "fx-all":
            return self.quick(action[3:])
        if anchor is None:
            return
        if action == "fore":
            return ribbon.palette_menu(anchor, "Цвет текста", lambda c: self.paint_cells("fg", c), ("Авто", ""))
        if action == "back":
            return ribbon.palette_menu(anchor, "Заливка", lambda c: self.paint_cells("bg", c), ("Без заливки", ""))
        if action == "clear-all":
            return ribbon.glass_menu(anchor, [("clear", "Всё", "all"), ("tpl", "Только значения", "values"),
                                              ("brush", "Только оформление", "styles")], self.clear_cells)
        if action == "chart":
            return ribbon.glass_menu(anchor, [("chart", "Столбцы", "bar"), ("wave", "Линия", "line"),
                                              ("shape", "Круг", "pie")], self.chart)
        if action == "fx-all":
            return ribbon.glass_menu(anchor, [("fn", f"{name} — {about}", name) for name, about in ALL_FUNCS],
                                     self.start_func)
        if action == "ai-translate":
            return ribbon.glass_menu(anchor, [("lang", "На английский", "en"), ("lang", "На казахский", "kk"),
                                              ("lang", "На русский", "ru")], self.ai_cells)

    def pick(self, key, anchor):
        if key == "size":
            return ribbon.glass_menu(anchor, [(None, s, s) for s in ("8", "9", "10", "11", "12", "14", "16", "18",
                                                                     "20", "24", "28", "36")],
                                     lambda s: self.styled(lambda st: st.__setitem__("size", None if s == "11" else float(s))))
        if key == "fmt":
            return ribbon.glass_menu(anchor, [(None, name, key_) for key_, name in FORMATS.items()],
                                     lambda f: self.styled(lambda st: st.__setitem__("fmt", None if f == "auto" else f)))

    def paint_cells(self, key, colour):
        if key == "fg":
            self.fore = colour or "#1D1B18"
        else:
            self.back = colour or "#FFFFFF"
        self.styled(lambda s: s.__setitem__(key, colour or None))

    def decimals(self, step):
        now = self.style_here().get("dec")
        if now is None:
            now = 2 if self.style_here().get("fmt") in ("num", "money") else 0
        self.styled(lambda s: s.__setitem__("dec", max(0, min(8, now + step))))

    def escape(self):
        if self.view.state() == QAbstractItemView.EditingState:
            return
        self.box.back()

    # --- буфер обмена: табуляция и строки, как в Excel ---
    def copy(self):
        top, left, bottom, right = self.bounds()
        rows = []
        for r in range(top, bottom + 1):
            rows.append("\t".join(shown(self.book.value(self.sheet, r, c), self.sheet.style(r, c).get("fmt", "auto"))
                                  for c in range(left, right + 1)))
        QApplication.clipboard().setText("\n".join(rows))
        self.copied = (self.current, top, left, bottom, right)
        self.box.say("Скопировано")

    def cut(self):
        self.copy()
        self.clear_cells("values")

    def paste(self):
        text = QApplication.clipboard().text()
        if not text:
            return
        index = self.view.currentIndex()
        r0, c0 = (index.row(), index.column()) if index.isValid() else (0, 0)
        rows = text.rstrip("\n").split("\n")
        values = {}
        for dr, line in enumerate(rows):
            for dc, value in enumerate(line.rstrip("\r").split("\t")):
                values[(r0 + dr, c0 + dc)] = value
        source = getattr(self, "copied", None)
        if source and source[0] == self.current:     # свои формулы переносим со сдвигом ссылок
            _, top, left, bottom, right = source
            if (bottom - top + 1, right - left + 1) == (len(rows), len(rows[0].split("\t"))):
                for (r, c) in list(values):
                    raw = self.sheet.raw(top + r - r0, left + c - c0)
                    if isinstance(raw, str) and raw.startswith("="):
                        values[(r, c)] = shift_formula(raw, r - (top + r - r0), c - (left + c - c0))
        self.write_cells(values)

    # --- формулы ---
    def quick(self, func):
        """Автосумма и быстрые функции: по выделению или по числам над ячейкой."""
        top, left, bottom, right = self.bounds()
        name = {"SUM": "СУММ", "AVERAGE": "СРЗНАЧ", "MIN": "МИН", "MAX": "МАКС", "COUNT": "СЧЁТ"}[func]
        if (top, left) != (bottom, right):
            target = (bottom + 1, left) if right == left or bottom > top else (top, right + 1)
            zone = f"{ref_name(top, left)}:{ref_name(bottom, right)}"
            if bottom > top and right > left:   # прямоугольник — итог под каждым столбцом
                return self.write_cells({(bottom + 1, c): f"={name}({ref_name(top, c)}:{ref_name(bottom, c)})"
                                         for c in range(left, right + 1)})
            self.write_cells({target: f"={name}({zone})"})
            return self.step_to(*target)
        r, c = top, left
        start = r - 1
        while start >= 0 and isinstance(self.book.value(self.sheet, start, c), (int, float)):
            start -= 1
        if start == r - 1:
            self.typed = f"={name}("
            return self.view.edit(self.view.currentIndex())
        self.write_cells({(r, c): f"={name}({ref_name(start + 1, c)}:{ref_name(r - 1, c)})"})

    def start_func(self, name):
        self.typed = f"={name}("
        self.view.setFocus()
        self.view.edit(self.view.currentIndex())

    def show_formulas(self):
        self.formulas_shown = not self.formulas_shown
        if self.formulas_shown:
            self.box.say("Показаны формулы · нажми ещё раз, чтобы вернуть значения")
        self.model.layoutChanged.emit()
        self.mark()

    def today(self):
        import datetime
        index = self.view.currentIndex()
        self.write_cells({(index.row(), index.column()): datetime.date.today().strftime("%d.%m.%Y")})

    # --- строки и столбцы ---
    def move_cells(self, shift):
        """shift((r, c)) → новое место или None (удалить)."""
        sheet = self.sheet
        cells, styles = {}, {}
        for spot, raw in sheet.cells.items():
            target = shift(spot)
            if target is not None:
                cells[target] = raw
        for spot, style in sheet.styles.items():
            target = shift(spot)
            if target is not None:
                styles[target] = style
        sheet.cells, sheet.styles = cells, styles

    def insert_rows(self, below):
        self.remember()
        top, _, bottom, _ = self.bounds()
        at, count = (bottom + 1 if below else top), bottom - top + 1
        self.move_cells(lambda s: (s[0] + count, s[1]) if s[0] >= at else s)
        self.fix_refs(lambda r, c: (r + count if r >= at else r, c))
        self.changed()

    def insert_cols(self, right):
        self.remember()
        _, left, _, end = self.bounds()
        at, count = (end + 1 if right else left), end - left + 1
        self.move_cells(lambda s: (s[0], s[1] + count) if s[1] >= at else s)
        self.fix_refs(lambda r, c: (r, c + count if c >= at else c))
        self.changed()

    def delete_rows(self):
        self.remember()
        top, _, bottom, _ = self.bounds()
        count = bottom - top + 1
        self.move_cells(lambda s: None if top <= s[0] <= bottom else ((s[0] - count, s[1]) if s[0] > bottom else s))
        self.fix_refs(lambda r, c: (r - count if r > bottom else r, c))
        self.changed()

    def delete_cols(self):
        self.remember()
        _, left, _, right = self.bounds()
        count = right - left + 1
        self.move_cells(lambda s: None if left <= s[1] <= right else ((s[0], s[1] - count) if s[1] > right else s))
        self.fix_refs(lambda r, c: (r, c - count if c > right else c))
        self.changed()

    def fix_refs(self, move):
        for spot, raw in list(self.sheet.cells.items()):
            if isinstance(raw, str) and raw.startswith("="):
                self.sheet.cells[spot] = move_refs(raw, move)

    # --- данные ---
    def region(self):
        top, left, bottom, right = self.bounds()
        if (top, left) == (bottom, right):
            top, left = 0, 0
            bottom, right = self.sheet.last_row(), self.sheet.last_col()
        return top, left, bottom, right

    def sort(self, reverse):
        top, left, bottom, right = self.region()
        if bottom <= top:
            return
        key_col = self.view.currentIndex().column()
        first = self.book.value(self.sheet, top, key_col)
        has_head = isinstance(first, str) and all(isinstance(self.book.value(self.sheet, r, key_col), (int, float))
                                                  for r in range(top + 1, bottom + 1)
                                                  if self.book.value(self.sheet, r, key_col) not in (None, ""))
        start = top + 1 if has_head else top
        rows = []
        for r in range(start, bottom + 1):
            rows.append(([self.sheet.cells.get((r, c)) for c in range(left, right + 1)],
                         [self.sheet.styles.get((r, c)) for c in range(left, right + 1)],
                         self.book.value(self.sheet, r, key_col)))

        def order(item):
            value = item[2]
            if value in (None, ""):
                return (2, 0, "")
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                return (0, float(value), "")
            return (1, 0, str(value).lower())
        filled = [row for row in rows if row[2] not in (None, "")]
        empty = [row for row in rows if row[2] in (None, "")]
        filled.sort(key=order, reverse=reverse)
        self.remember()
        for i, (raws, styles, _) in enumerate(filled + empty):
            for j, c in enumerate(range(left, right + 1)):
                spot = (start + i, c)
                if raws[j] in (None, ""):
                    self.sheet.cells.pop(spot, None)
                else:
                    self.sheet.cells[spot] = raws[j]
                if styles[j]:
                    self.sheet.styles[spot] = styles[j]
                else:
                    self.sheet.styles.pop(spot, None)
        self.changed()
        self.box.say(("По убыванию" if reverse else "По возрастанию") + f": столбец {col_name(key_col)}")

    def filter_value(self):
        index = self.view.currentIndex()
        target = self.book.value(self.sheet, index.row(), index.column())
        top, _, bottom, _ = self.region()
        hidden = set()
        for r in range(top + 1, bottom + 1):
            if r != index.row() and gridcore._equal(self.book.value(self.sheet, r, index.column()), target) is False:
                hidden.add(r)
        self.sheet.hidden = hidden
        self.apply_hidden()
        self.box.say(f"Показаны строки, где {col_name(index.column())} = «{shown(target)}» · «Сбросить» — все строки")

    def unfilter(self):
        self.sheet.hidden = set()
        self.apply_hidden()

    def apply_hidden(self):
        for r in range(self.model.rowCount()):
            self.view.setRowHidden(r, r in self.sheet.hidden)

    def dedupe(self):
        top, left, bottom, right = self.region()
        seen, keep = set(), []
        for r in range(top, bottom + 1):
            key = tuple(shown(self.book.value(self.sheet, r, c)) for c in range(left, right + 1))
            if key in seen:
                continue
            seen.add(key)
            keep.append(r)
        removed = bottom - top + 1 - len(keep)
        if not removed:
            return self.box.say("Повторов нет")
        self.remember()
        rows = [([self.sheet.cells.get((r, c)) for c in range(left, right + 1)],
                 [self.sheet.styles.get((r, c)) for c in range(left, right + 1)]) for r in keep]
        for r in range(top, bottom + 1):
            for c in range(left, right + 1):
                self.sheet.cells.pop((r, c), None)
                self.sheet.styles.pop((r, c), None)
        for i, (raws, styles) in enumerate(rows):
            for j, c in enumerate(range(left, right + 1)):
                if raws[j] not in (None, ""):
                    self.sheet.cells[(top + i, c)] = raws[j]
                if styles[j]:
                    self.sheet.styles[(top + i, c)] = styles[j]
        self.changed()
        self.box.say(f"Убрано повторов: {removed}")

    def fill(self, down):
        top, left, bottom, right = self.bounds()
        values = {}
        if down:
            if bottom == top:
                top -= 1
            for c in range(left, right + 1):
                raw = self.sheet.raw(top, c)
                for r in range(top + 1, bottom + 1):
                    values[(r, c)] = shift_formula(raw, r - top, 0) if isinstance(raw, str) and raw.startswith("=") else raw
        else:
            if right == left:
                left -= 1
            for r in range(top, bottom + 1):
                raw = self.sheet.raw(r, left)
                for c in range(left + 1, right + 1):
                    values[(r, c)] = shift_formula(raw, 0, c - left) if isinstance(raw, str) and raw.startswith("=") else raw
        if top >= 0 and left >= 0:
            self.write_cells(values)

    def series(self):
        """Продолжить ряд вниз по выделению: 1, 2 → 3, 4…; Пн → Вт…; формулы — со сдвигом."""
        top, left, bottom, right = self.bounds()
        values = {}
        for c in range(left, right + 1):
            known = [self.sheet.raw(r, c) for r in range(top, bottom + 1) if self.sheet.raw(r, c) not in (None, "")]
            length = len(known)
            if not length:
                continue
            extra = max(5, bottom - top + 1 - length) if bottom == top + length - 1 else bottom - top + 1 - length
            for i, value in enumerate(gridcore.series(known, extra)):
                values[(top + length + i, c)] = value
        if values:
            self.write_cells(values)

    def freeze(self, rows, cols):
        current = self.sheet.freeze
        target = (rows if rows else current[0], cols if cols else current[1])
        if target == current:
            target = (0 if rows else current[0], 0 if cols else current[1])
        self.sheet.freeze = target
        self.box.say("Закреплено" if any(target) else "Закрепление снято")
        self.view.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.dirty = True

    def merge(self):
        top, left, bottom, right = self.bounds()
        if (top, left) == (bottom, right):
            return self.box.say("Выдели несколько ячеек")
        self.remember()
        self.sheet.spans = [s for s in self.sheet.spans if not (top <= s[0] <= bottom and left <= s[1] <= right)]
        self.sheet.spans.append((top, left, bottom - top + 1, right - left + 1))
        style = dict(self.sheet.styles.get((top, left), {}))
        style["align"] = "center"
        self.sheet.styles[(top, left)] = style
        self.apply_spans()
        self.changed()

    def unmerge(self):
        r, c = self.chosen()[0]
        self.remember()
        self.sheet.spans = [s for s in self.sheet.spans if not (s[0] <= r < s[0] + s[2] and s[1] <= c < s[1] + s[3])]
        self.apply_spans()
        self.changed()

    def apply_spans(self):
        self.view.clearSpans()
        for r, c, rows, cols in self.sheet.spans:
            self.view.setSpan(r, c, rows, cols)

    # --- вид ---
    def set_zoom(self, value):
        self.zoom = max(.5, min(2.0, value))
        self.zoom_glass.set_value(self.zoom)
        self.view.horizontalHeader().setDefaultSectionSize(int(COL_W * self.zoom))
        self.view.verticalHeader().setDefaultSectionSize(int(ROW_H * self.zoom))
        self.view.restyle()
        self.apply_sizes()

    def apply_sizes(self):
        header_h, header_v = self.view.horizontalHeader(), self.view.verticalHeader()
        header_h.blockSignals(True)
        header_v.blockSignals(True)
        for c in range(self.model.columnCount()):
            header_h.resizeSection(c, int(self.sheet.widths.get(c, COL_W) * self.zoom))
        for r in range(min(self.model.rowCount(), 2000)):
            header_v.resizeSection(r, int(self.sheet.heights.get(r, ROW_H) * self.zoom))
        header_h.blockSignals(False)
        header_v.blockSignals(False)

    def col_resized(self, index, _, new):
        self.sheet.widths[index] = int(new / self.zoom)
        self.dirty = True

    def row_resized(self, index, _, new):
        self.sheet.heights[index] = int(new / self.zoom)
        self.dirty = True

    def autofit(self):
        _, left, _, right = self.region()
        from PySide6.QtGui import QFontMetrics
        metrics = QFontMetrics(self.view.font())
        for c in range(left, right + 1):
            wide = max([metrics.horizontalAdvance(self.model.index(r, c).data() or "")
                        for r in range(self.sheet.last_row() + 1)] + [40])
            self.sheet.widths[c] = int(wide / max(.5, self.zoom) + 22)
        self.apply_sizes()
        self.dirty = True

    def rows_reset(self):
        self.sheet.heights = {}
        self.apply_sizes()

    # --- листы ---
    def load_sheet(self):
        self.model.refresh()
        self.apply_sizes()
        self.apply_spans()
        self.apply_hidden()
        self.sheets.update()
        self.follow()

    def open_sheet(self, index):
        self.current = index
        self.load_sheet()
        self.update()

    def add_sheet(self):
        names = {s.name for s in self.book.sheets}
        number = len(self.book.sheets) + 1
        while f"Лист {number}" in names:
            number += 1
        self.book.sheets.append(gridcore.Sheet(f"Лист {number}"))
        self.dirty = True
        self.open_sheet(len(self.book.sheets) - 1)

    def rename_sheet(self, index):
        name, ok = QInputDialog.getText(self.window(), "Лист", "Название листа:", text=self.book.sheets[index].name)
        if ok and name.strip():
            self.book.sheets[index].name = name.strip()[:31]
            self.dirty = True
            self.sheets.update()

    def sheet_menu(self, index, where):
        menu = round_menu(QMenu(self))
        menu.setStyleSheet(menu_style())
        menu.addAction("Переименовать").triggered.connect(lambda: self.rename_sheet(index))
        menu.addAction("Копия листа").triggered.connect(lambda: self.copy_sheet(index))
        remove = menu.addAction("Удалить лист")
        remove.setEnabled(len(self.book.sheets) > 1)
        remove.triggered.connect(lambda: self.remove_sheet(index))
        menu.popup(where.toPoint())

    def copy_sheet(self, index):
        twin = copy.deepcopy(self.book.sheets[index])
        twin.name = (twin.name + " (2)")[:31]
        self.book.sheets.insert(index + 1, twin)
        self.dirty = True
        self.open_sheet(index + 1)

    def remove_sheet(self, index):
        if len(self.book.sheets) > 1:
            del self.book.sheets[index]
            self.current = min(self.current, len(self.book.sheets) - 1)
            self.dirty = True
            self.book.touch()
            self.load_sheet()

    # --- меню правой кнопки ---
    def context_menu(self, pos):
        menu = round_menu(QMenu(self))
        menu.setStyleSheet(menu_style())

        def add(glyph, text, action, keys=""):
            item = menu.addAction(text + (f"\t{keys}" if keys else ""))
            if glyph:
                item.setIcon(QIcon(glyphs.pixmap(glyph, T["fg"], 16)))
            item.triggered.connect(lambda: self.act(action, None))
        add("cut", "Вырезать", "cut", "Ctrl+X")
        add("copy", "Копировать", "copy", "Ctrl+C")
        add("paste", "Вставить", "paste", "Ctrl+V")
        menu.addSeparator()
        add("rowup", "Вставить строку выше", "row-up")
        add("colle", "Вставить столбец слева", "col-left")
        add("trash", "Удалить строки", "row-del")
        add("trash", "Удалить столбцы", "col-del")
        menu.addSeparator()
        add("sortup", "Сортировать А → Я", "sort-up")
        add("filter", "Фильтр по этому значению", "filter")
        add("clear", "Очистить", "clear-cells")
        menu.addSeparator()
        add("spark", "LOVI AI: формула словами", "ai-formula")
        add("chart", "LOVI AI: выводы по данным", "ai-insight")
        menu.popup(self.view.viewport().mapToGlobal(pos))

    # --- график ---
    def chart(self, kind):
        top, left, bottom, right = self.region()
        if bottom < top or right < left:
            return self.box.say("Выдели данные для графика")
        first_col_text = any(isinstance(self.book.value(self.sheet, r, left), str) for r in range(top, bottom + 1))
        head = any(isinstance(self.book.value(self.sheet, top, c), str) for c in range(left + (1 if first_col_text else 0), right + 1))
        start = top + 1 if head else top
        labels = [shown(self.book.value(self.sheet, r, left)) if first_col_text else str(r + 1)
                  for r in range(start, bottom + 1)]
        series = []
        for c in range(left + (1 if first_col_text else 0), right + 1):
            values = [gridcore._try_number(self.book.value(self.sheet, r, c)) or 0.0 for r in range(start, bottom + 1)]
            name = shown(self.book.value(self.sheet, top, c)) if head else col_name(c)
            series.append((name, values))
        if not series:
            return self.box.say("Для графика нужны числа")
        dialog = QDialog(self.window())
        dialog.setWindowTitle("LOVI Grid · график")
        dialog.setStyleSheet(f"QDialog {{ background: {T['bg']}; }}")
        lay = QVBoxLayout(dialog)
        view = Chart(labels, series, kind)
        lay.addWidget(view)
        row = QHBoxLayout()
        for text, value in (("Столбцы", "bar"), ("Линия", "line"), ("Круг", "pie")):
            item = button(text, "soft", lambda _=False, value=value: (setattr(view, "kind", value), view.update()))
            row.addWidget(item)
        row.addStretch(1)
        save = button("Сохранить PNG", "acc", lambda: self.save_chart(view))
        row.addWidget(save)
        lay.addLayout(row)
        dialog.resize(760, 480)
        dialog.show()
        self.chart_dialog = dialog

    def save_chart(self, view):
        folder = os.path.dirname(self.path) if self.path else self.box.host.settings.get("folder", "")
        path, _ = QFileDialog.getSaveFileName(self.window(), "Сохранить график", os.path.join(folder, "График.png"),
                                              "PNG (*.png)")
        if path:
            image = QImage(1600, 960, QImage.Format_ARGB32)
            image.fill(QColor("#FFFFFF"))
            p = QPainter(image)
            p.setRenderHint(QPainter.Antialiasing)
            p.scale(2, 2)
            draw_chart(p, QRectF(0, 0, 800, 480), view.labels, view.series, view.kind)
            p.end()
            image.save(path)
            self.box.say("График сохранён")

    # --- поиск ---
    def find(self):
        text, ok = QInputDialog.getText(self.window(), "Найти", "Что найти на листе:")
        if not ok or not text.strip():
            return
        needle = text.strip().lower()
        here = self.view.currentIndex()
        start = (here.row(), here.column()) if here.isValid() else (-1, -1)
        spots = sorted(s for s in self.sheet.cells
                       if needle in shown(self.book.value(self.sheet, *s)).lower() or needle in str(self.sheet.raw(*s)).lower())
        if not spots:
            return self.box.say("Не нашлось")
        after = [s for s in spots if s > start]
        target = (after or spots)[0]
        self.step_to(*target)
        self.box.say(f"Найдено: {len(spots)}")

    # --- LOVI AI ---
    def ai_formula(self):
        text, ok = QInputDialog.getText(self.window(), "Формула словами",
                                        "Что посчитать? Например: «сумма продаж, где город Павлодар»")
        if not ok or not text.strip():
            return
        sample = self.describe()
        ask = ("Напиши ОДНУ формулу Excel на русском (функции СУММ, ЕСЛИ, ВПР и т.д., разделитель «;»), которая "
               "решает задачу. Ответь только формулой, начиная с «=». Таблица:\n" + sample + "\nЗадача:")
        self.run_ai("formula", ask, text.strip())

    def ai_explain(self):
        raw = self.raw_here()
        if not raw.startswith("="):
            return self.box.say("Выбери ячейку с формулой")
        self.run_ai("explain", "Объясни простыми словами, что считает эта формула Excel (2–4 предложения):", raw)

    def ai_insight(self):
        sample = self.describe(limit=60)
        if not sample.strip():
            return self.box.say("Таблица пустая")
        self.run_ai("insight", "Посмотри на таблицу и дай 3–5 коротких выводов: итоги, лидеры, тренды, странности.",
                    sample)

    def ai_cells(self, mode):
        texts = [(spot, self.sheet.raw(*spot)) for spot in self.chosen()
                 if isinstance(self.sheet.raw(*spot), str) and not str(self.sheet.raw(*spot)).startswith("=")]
        if not texts:
            return self.box.say("Выдели ячейки с текстом")
        joined = "\n".join(f"{i + 1}. {text}" for i, (_, text) in enumerate(texts))
        self.ai_cells_list = [spot for spot, _ in texts]
        self.run_ai("cells", officeai.ASKS.get(mode, mode) + " Сохрани нумерацию строк «N.» и их количество.", joined)

    def describe(self, limit=30):
        top, left, bottom, right = 0, 0, min(self.sheet.last_row(), limit), min(self.sheet.last_col(), 12)
        lines = []
        for r in range(top, bottom + 1):
            lines.append(" | ".join(f"{ref_name(r, c)}={shown(self.book.value(self.sheet, r, c))}"
                                    for c in range(left, right + 1) if self.sheet.raw(r, c) not in (None, "")))
        return "\n".join(line for line in lines if line)

    def run_ai(self, mode, ask, text):
        if self.thinker.running:
            return self.box.say("LOVI AI ещё думает")
        try:
            job = officeai.job(self.box.host.settings, ask, text)
        except Exception as problem:
            return self.box.say(str(problem).capitalize())
        self.ai_mode = mode
        self.ai_cell = self.view.currentIndex()
        self.note = "✦ LOVI AI думает…"
        self.update()
        self.thinker.start(job)

    def ai_done(self, result, error, stopped):
        self.note = ""
        self.update()
        if error or stopped or not result:
            if error:
                self.box.say("LOVI AI: " + error)
            return
        if self.ai_mode == "formula":
            found = next((line.strip() for line in result.splitlines() if line.strip().startswith("=")), "")
            if not found:
                return self.box.say("LOVI AI не дал формулу — попробуй сказать иначе")
            index = self.ai_cell if self.ai_cell.isValid() else self.view.currentIndex()
            self.write_cells({(index.row(), index.column()): found})
            self.box.say(f"Формула: {found}")
        elif self.ai_mode == "cells":
            import re
            lines = [re.sub(r"^\s*\d+[.)]\s*", "", line) for line in result.splitlines() if line.strip()]
            spots = getattr(self, "ai_cells_list", [])
            self.write_cells({spot: line for spot, line in zip(spots, lines)})
        else:
            QMessageBox.information(self.window(), "LOVI AI", result)

    # --- файлы ---
    def can_leave(self):
        if not self.dirty or not self.sheet.cells:
            return True
        box = QMessageBox(self.window())
        box.setWindowTitle("LOVI Grid")
        box.setText("Сохранить изменения в таблице?")
        save = box.addButton("Сохранить", QMessageBox.AcceptRole)
        drop = box.addButton("Не сохранять", QMessageBox.DestructiveRole)
        box.addButton("Отмена", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is save:
            return self.save()
        return box.clickedButton() is drop

    def new(self):
        if self.can_leave():
            self.book, self.current, self.path, self.dirty, self.note = gridcore.Book(), 0, "", False, ""
            self.past, self.future = [], []
            self.load_sheet()
            self.update()

    def open_file(self, path):
        try:
            book = gridio.load(path)
        except Exception as problem:
            return self.box.say(f"Не получилось открыть: {problem}"[:160])
        self.book, self.current, self.path, self.dirty, self.note = book, 0, path, False, ""
        self.past, self.future = [], []
        self.load_sheet()
        self.update()

    def write(self, path):
        try:
            gridio.save(path, self.book)
            return True
        except Exception as problem:
            self.box.say(f"Не получилось сохранить: {problem}"[:160])
            return False

    def save(self):
        ext = os.path.splitext(self.path)[1].lower()
        if not self.path or ext not in (".xlsx", ".csv", ".tsv"):
            return self.save_as("xlsx")
        if self.write(self.path):
            self.dirty = False
            self.totals()
            self.update()
            self.box.say("Сохранено")
            return True
        return False

    def save_as(self, kind):
        stem = os.path.splitext(os.path.basename(self.path))[0] if self.path else "Таблица"
        folder = os.path.dirname(self.path) if self.path else self.box.host.settings.get("folder", "") \
            or os.path.expanduser("~/Documents")
        masks = {"xlsx": "Книга Excel (*.xlsx)", "csv": "CSV (*.csv)", "pdf": "PDF (*.pdf)"}
        path, _ = QFileDialog.getSaveFileName(self.window(), "Сохранить как", os.path.join(folder, f"{stem}.{kind}"),
                                              masks[kind])
        if not path:
            return False
        if not path.lower().endswith("." + kind):
            path += "." + kind
        if not self.write(path):
            return False
        if kind != "pdf":
            self.path, self.dirty = path, False
        self.totals()
        self.update()
        self.box.say(f"Сохранено: {os.path.basename(path)}")
        return True

    def to_drop(self):
        path = self.path
        if not path or self.dirty:
            if not path:
                folder = os.path.join(tempfile.gettempdir(), "lovi-grid")
                os.makedirs(folder, exist_ok=True)
                path = os.path.join(folder, "Таблица.xlsx")
            if not self.write(path):
                return
        self.box.send([path], "phone")


# --- сдвиг ссылок в формулах ----------------------------------------------------------------------
import re as _re

_REF = _re.compile(r"(?<![A-Za-zА-Яа-я_!'])(\$?)([A-Za-z]{1,3})(\$?)(\d{1,7})(?![\w(])")


def shift_formula(raw, dr, dc):
    """Скопировали формулу на dr строк и dc столбцов: относительные ссылки едут, $-ссылки стоят."""
    if not isinstance(raw, str) or not raw.startswith("="):
        return raw

    def move(match):
        dollar_c, letters, dollar_r, digits = match.groups()
        col = gridcore.col_index(letters) + (0 if dollar_c else dc)
        row = int(digits) - 1 + (0 if dollar_r else dr)
        if col < 0 or row < 0:
            return gridcore.ERR_REF
        return f"{dollar_c}{col_name(col)}{dollar_r}{row + 1}"
    return _outside_quotes(raw, lambda part: _REF.sub(move, part))


def move_refs(raw, move):
    """Вставили или удалили строки и столбцы: ссылки в формулах смещаются вслед за ячейками."""
    def fix(match):
        dollar_c, letters, dollar_r, digits = match.groups()
        r, c = move(int(digits) - 1, gridcore.col_index(letters))
        if r < 0 or c < 0:
            return gridcore.ERR_REF
        return f"{dollar_c}{col_name(c)}{dollar_r}{r + 1}"
    return _outside_quotes(raw, lambda part: _REF.sub(fix, part))


def _outside_quotes(text, change):
    parts = _re.split(r'("(?:[^"]|"")*")', text)
    return "".join(part if part.startswith('"') else change(part) for part in parts)
