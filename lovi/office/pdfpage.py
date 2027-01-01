"""PDF: читать, править листы, пометки, подпись и защита — внутри программы, в стиле LOVI.

Режимы сверху (как в макете «A · Режимы»): Читать · Листы · Пометки · Подпись · Защита · LOVI AI.
Правки копит pikepdf во временных копиях (viewers.pdf.Edits): отмена бесплатная, исходник меняется
только по «Сохранить» (и перед этим кладётся резервная копия)."""
import os
import shutil
import tempfile
import time

from PySide6.QtCore import QPointF, QRectF, QSize, QSizeF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (QColor, QDesktopServices, QFont, QIcon, QImage, QKeySequence, QPainter, QPainterPath, QPen,
                           QShortcut)
from PySide6.QtPdf import QPdfDocument
from PySide6.QtWidgets import (QApplication, QDialog, QFileDialog, QHBoxLayout, QInputDialog, QLineEdit,
                               QMessageBox, QScrollArea, QVBoxLayout, QWidget)

from .. import layershow
from ..parts import font
from ..studio import TOP, FullPage
from ..toolparts import DropZone, field_rect, blend, painter
from ..voiceparts import Segments, cool, header, place_header
from ..widgets import T, button
from . import ai as officeai, glyphs, ribbon
from .details import Capsule, Pill, ZoomGlass
from .pdfrender import Renderer
from .ribbon import Ribbon
from .. import journal

SIDE = 22
MODES = (("read", "Читать"), ("sheets", "Листы"), ("mark", "Пометки"), ("sign", "Подпись"), ("guard", "Защита"),
         ("ai", "LOVI AI"))
GAP = 18
RAIL = 132


# --- холст страниц --------------------------------------------------------------------------------
class Canvas(QWidget):
    """Все листы столбиком. В «Пометках» и «Подписи» мышь рисует и ставит штампы."""
    placed = Signal(int, QRectF, object)     # лист, прямоугольник в пунктах, что положить

    def __init__(self, page):
        super().__init__()
        self.page = page
        self.rects = []
        self.fast = False   # идёт зум: рисуем то, что уже есть, а резкий кадр — когда остановился
        self.settle = QTimer(self)
        self.settle.setSingleShot(True)
        self.settle.setInterval(140)
        self.settle.timeout.connect(self.sharpen)
        self.warm_timer = QTimer(self)
        self.warm_timer.setSingleShot(True)
        self.warm_timer.setInterval(90)
        self.warm_timer.timeout.connect(self.warm)
        self.drag, self.trail, self.here = None, [], QPointF()
        self.setMouseTracking(True)

    def sharpen(self):
        self.fast = False
        self.update()

    def wheelEvent(self, event):
        """Ctrl + колёсико — зум к месту под мышью; без Ctrl — обычная прокрутка."""
        if not event.modifiers() & Qt.ControlModifier:
            return event.ignore()
        page = self.page
        steps = event.angleDelta().y() / 120 or event.pixelDelta().y() / 120
        if not steps or not self.rects:
            return event.accept()
        pos = event.position()
        i = next((n for n, r in enumerate(self.rects) if pos.y() < r.bottom() + GAP), len(self.rects) - 1)
        rect = self.rects[i]
        fy, fx = (pos.y() - rect.top()) / max(1, rect.height()), (pos.x() - rect.left()) / max(1, rect.width())
        bar_v, bar_h = page.scroll.verticalScrollBar(), page.scroll.horizontalScrollBar()
        seen = pos - QPointF(bar_h.value(), bar_v.value())
        page.set_zoom(page.zoom * 1.1 ** steps)
        now = self.rects[i]
        bar_v.setValue(int(now.top() + fy * now.height() - seen.y()))
        bar_h.setValue(int(now.left() + fx * now.width() - seen.x()))
        event.accept()

    def warm(self):
        """В тишине заказываем соседние листы заранее (в конец очереди), чтобы прокрутка не спотыкалась."""
        if not self.rects or not self.isVisible() or self.fast:
            return
        here = self.page.current_page()
        for i in (here + 1, here - 1, here + 2):
            if 0 <= i < len(self.rects):
                self.image(i, self.rects[i], low=True)

    def layout_pages(self, width):
        doc = self.page.doc
        self.rects = []
        y = GAP
        zoom = self.page.zoom
        for i in range(doc.pageCount()):
            size = doc.pagePointSize(i)
            w, h = size.width() * zoom * 96 / 72, size.height() * zoom * 96 / 72
            x = max(GAP, (width - w) / 2)
            self.rects.append(QRectF(x, y, w, h))
            y += h + GAP
        # точный размер, а не минимум: после «Мельче» холст должен сжиматься, иначе внизу остаётся пустота
        self.setFixedSize(int(max(width, (self.rects[0].width() + 2 * GAP) if self.rects else width)), int(y))
        self.update()

    def image(self, i, rect, low=False):
        """Готовая картинка листа; пока резкая рисуется в фоне, — прежняя, растянутая под размер."""
        renderer = self.page.renderer
        if self.fast:
            return renderer.stale(i)
        ratio = self.devicePixelRatioF()
        picture = renderer.get(i, rect.width() * ratio, rect.height() * ratio, ratio, low)
        return picture if picture is not None else renderer.stale(i)

    def repaint_page(self, i):
        if 0 <= i < len(self.rects):
            self.update(self.rects[i].toAlignedRect().adjusted(-10, -10, 10, 14))

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        seen = event.rect()
        for i, rect in enumerate(self.rects):
            if not rect.intersects(QRectF(seen)):
                continue
            for grow, alpha in ((6, 6), (3, 10), (1, 16)):
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(40, 25, 10, alpha))
                p.drawRoundedRect(rect.adjusted(-grow, -grow + 3, grow, grow + 3), 4 + grow, 4 + grow)
            p.fillRect(rect, QColor("#FFFFFF"))
            picture = self.image(i, rect)
            if picture is not None:
                p.drawImage(rect, picture)
            for hit_page, box in self.page.hits:
                if hit_page == i:
                    k = rect.width() / self.page.doc.pagePointSize(i).width()
                    tint = QColor(T["ac"])
                    tint.setAlpha(70)
                    p.fillRect(QRectF(rect.left() + box.left() * k, rect.top() + box.top() * k,
                                      box.width() * k, box.height() * k), tint)
        if self.drag is not None:
            self.preview(p)
        elif self.page.mode == "sign" and self.page.tool in ("signature", "check") and self.page_at(self.here) >= 0:
            p.setOpacity(.55)
            self.page.draw_tool_preview(p, self.here)
            p.setOpacity(1)
        p.end()

    def preview(self, p):
        tool, colour = self.page.tool, QColor(self.page.ink)
        if tool == "pen" and len(self.trail) > 1:
            path = QPainterPath(self.trail[0])
            for point in self.trail[1:]:
                path.lineTo(point)
            p.setPen(QPen(colour, self.page.pen_width() , Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPath(path)
        elif tool in ("highlight", "box", "strike", "redact"):
            rect = QRectF(self.drag, self.here).normalized()
            if tool == "highlight":
                tint = QColor(self.page.marker)
                tint.setAlpha(110)
                p.fillRect(rect, tint)
            elif tool == "redact":
                p.fillRect(rect, QColor("#111111"))
            elif tool == "box":
                p.setPen(QPen(colour, 2))
                p.setBrush(Qt.NoBrush)
                p.drawRect(rect)
            else:
                p.setPen(QPen(colour, 2))
                p.drawLine(QPointF(rect.left(), rect.center().y()), QPointF(rect.right(), rect.center().y()))

    def page_at(self, point):
        return next((i for i, rect in enumerate(self.rects) if rect.contains(point)), -1)

    def to_points(self, i, rect):
        page = self.rects[i]
        k = self.page.doc.pagePointSize(i).width() / page.width()
        return QRectF((rect.left() - page.left()) * k, (rect.top() - page.top()) * k, rect.width() * k, rect.height() * k)

    def drawing(self):
        return self.page.mode in ("mark", "sign")

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton or not self.drawing():
            return super().mousePressEvent(event)
        i = self.page_at(event.position())
        if i < 0:
            return
        if self.page.mode == "sign" or self.page.tool in ("text", "note"):
            return self.page.place_at(i, event.position())
        self.drag, self.trail, self.here = event.position(), [event.position()], event.position()
        self.active = i

    def mouseMoveEvent(self, event):
        self.here = event.position()
        if self.drawing():
            self.setCursor(Qt.CrossCursor if self.page_at(self.here) >= 0 else Qt.ArrowCursor)
        if self.drag is not None:
            if self.page.tool == "pen":
                self.trail.append(event.position())
            self.update()
        elif self.page.mode == "sign":
            self.update()

    def mouseReleaseEvent(self, event):
        if self.drag is None:
            return
        i, start, trail = self.active, self.drag, list(self.trail)
        self.drag, self.trail = None, []
        page = self.rects[i]
        if self.page.tool == "pen":
            if len(trail) < 2:
                return self.update()
            points = [self.to_points(i, QRectF(pt, QSizeF(0, 0))).topLeft() for pt in trail]
            self.page.stamp_pen(i, points)
        else:
            rect = QRectF(start, event.position()).normalized().intersected(page)
            if rect.width() < 4 or rect.height() < 3:
                return self.update()
            self.page.stamp_rect(i, self.to_points(i, rect))
        self.update()


class Rail(QWidget):
    """Колонка миниатюр слева: щелчок — к листу."""
    jump = Signal(int)

    def __init__(self, page):
        super().__init__(page)
        self.page, self.scroll, self.cache = page, 0, {}
        self.setMouseTracking(True)

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(cool())
        p.drawRoundedRect(QRectF(self.rect()), 18, 18)
        doc = self.page.doc
        now = self.page.current_page()
        y = 12 - self.scroll
        for i in range(doc.pageCount()):
            size = doc.pagePointSize(i)
            w = RAIL - 40
            h = w * size.height() / max(1, size.width())
            rect = QRectF((self.width() - w) / 2, y, w, h)
            if rect.bottom() > 0 and rect.top() < self.height():
                picture = self.page.renderer.get(i, w * 2, h * 2, 2.0, low=True)
                p.fillRect(rect, QColor("#FFFFFF"))
                if picture is not None:
                    p.drawImage(rect, picture)
                if i == now:
                    p.setPen(QPen(QColor(T["ac"]), 2))
                    p.setBrush(Qt.NoBrush)
                    p.drawRoundedRect(rect.adjusted(-3, -3, 3, 3), 4, 4)
                    p.setPen(Qt.NoPen)
                p.setPen(QColor(T["mu"]))
                p.setFont(font(10, False))
                p.drawText(QRectF(rect.left(), rect.bottom() + 2, rect.width(), 16), Qt.AlignCenter, str(i + 1))
                p.setPen(Qt.NoPen)
            y += h + 26
        self.total = y + self.scroll

    def wheelEvent(self, event):
        if self.coast is None:
            from ..coast import Coast
            self.coast = Coast(self, lambda: self.scroll, self.slide_to, lambda: (0, max(0, getattr(self, "total", 0) - self.height() + 12)))
        self.coast.wheel(event, 96)

    coast = None

    def slide_to(self, value):
        self.scroll = value
        self.update()

    def mousePressEvent(self, event):
        doc = self.page.doc
        y = 12 - self.scroll
        for i in range(doc.pageCount()):
            size = doc.pagePointSize(i)
            h = (RAIL - 40) * size.height() / max(1, size.width())
            if y <= event.position().y() <= y + h + 26:
                return self.jump.emit(i)
            y += h + 26


class Tiles(QWidget):
    """Режим «Листы»: плитки всех листов; щелчок — выбрать (Ctrl — несколько), тянуть — переставить."""

    def __init__(self, page):
        super().__init__()
        self.page, self.picked, self.cache = page, {0}, {}
        self.press, self.dragging, self.over = None, None, -1
        self.setMouseTracking(True)

    def cells(self):
        width = max(200, self.parent().width() if self.parent() else self.width())
        tile = 150
        per = max(1, int((width - 20) // (tile + 22)))
        out = []
        doc = self.page.doc
        for i in range(doc.pageCount()):
            row, col = divmod(i, per)
            out.append(QRectF(20 + col * (tile + 22), 16 + row * (tile + 64), tile, tile + 34))
        rows = (doc.pageCount() + per - 1) // per
        self.setMinimumHeight(int(16 + rows * (tile + 64)))
        return out

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        doc = self.page.doc
        for i, cell in enumerate(self.cells()):
            size = doc.pagePointSize(i)
            k = min(cell.width() / max(1, size.width()), (cell.height() - 34) / max(1, size.height()))
            w, h = size.width() * k, size.height() * k
            rect = QRectF(cell.center().x() - w / 2, cell.top() + (cell.height() - 34 - h) / 2, w, h)
            picture = self.page.renderer.get(i, w * 2, h * 2, 2.0, low=True)
            on = i in self.picked
            if on:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["soft"]))
                p.drawRoundedRect(cell.adjusted(-8, -8, 8, 4), 16, 16)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(40, 25, 10, 18))
            p.drawRoundedRect(rect.adjusted(-2, 0, 2, 4), 4, 4)
            p.fillRect(rect, QColor("#FFFFFF"))
            if picture is not None:
                p.drawImage(rect, picture)
            if on:
                p.setPen(QPen(QColor(T["ac"]), 2))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(rect.adjusted(-3, -3, 3, 3), 5, 5)
            if self.dragging is not None and i == self.over and i != self.dragging:
                p.setPen(QPen(QColor(T["ac"]), 3, Qt.SolidLine, Qt.RoundCap))
                x = cell.left() - 11 if i < self.dragging else cell.right() + 11
                p.drawLine(QPointF(x, cell.top()), QPointF(x, cell.bottom() - 30))
            p.setPen(QColor(T["fg"] if on else T["mu"]))
            p.setFont(font(11, on))
            p.drawText(QRectF(cell.left(), cell.bottom() - 26, cell.width(), 22), Qt.AlignCenter, f"Лист {i + 1}")

    def at(self, pos):
        return next((i for i, cell in enumerate(self.cells()) if cell.adjusted(-10, -8, 10, 4).contains(pos)), -1)

    def mousePressEvent(self, event):
        i = self.at(event.position())
        if i < 0:
            return
        if event.modifiers() & Qt.ControlModifier:
            self.picked ^= {i}
        elif event.modifiers() & Qt.ShiftModifier and self.picked:
            low = min(self.picked)
            self.picked = set(range(min(low, i), max(low, i) + 1))
        elif i not in self.picked:
            self.picked = {i}
        self.press = (i, event.position())
        self.update()
        self.page.sync()

    def mouseMoveEvent(self, event):
        if self.press and (event.position() - self.press[1]).manhattanLength() > 12:
            self.dragging = self.press[0]
            self.over = self.at(event.position())
            self.update()

    def mouseReleaseEvent(self, event):
        if self.dragging is not None and self.over >= 0 and self.over != self.dragging:
            self.page.reorder(self.dragging, self.over)
        self.press, self.dragging, self.over = None, None, -1
        self.update()

    def mouseDoubleClickEvent(self, event):
        i = self.at(event.position())
        if i >= 0:
            self.page.open_mode("read")
            self.page.go_to(i)


class SignPad(QDialog):
    """Нарисовать подпись мышью или пером."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Подпись")
        self.strokes, self.now = [], []
        self.setStyleSheet(f"QDialog {{ background: {T['bg']}; }}")
        self.resize(560, 300)
        lay = QVBoxLayout(self)
        lay.addStretch(1)
        row = QHBoxLayout()
        row.addWidget(button("Очистить", "soft", self.wipe))
        row.addStretch(1)
        row.addWidget(button("Готово", "acc", self.accept))
        lay.addLayout(row)

    def wipe(self):
        self.strokes, self.now = [], []
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pad = QRectF(16, 16, self.width() - 32, self.height() - 84)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#FFFFFF"))
        p.drawRoundedRect(pad, 16, 16)
        p.setPen(QPen(QColor("#D9D2C7"), 1, Qt.DashLine))
        p.drawLine(QPointF(pad.left() + 30, pad.bottom() - 40), QPointF(pad.right() - 30, pad.bottom() - 40))
        if not self.strokes and not self.now:
            p.setPen(QColor("#9B9388"))
            p.setFont(font(13, False))
            p.drawText(pad, Qt.AlignCenter, "Распишись здесь мышью")
        p.setPen(QPen(QColor("#1D2B6B"), 2.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        for stroke in self.strokes + [self.now]:
            for a, b in zip(stroke, stroke[1:]):
                p.drawLine(a, b)

    def mousePressEvent(self, event):
        self.now = [event.position()]

    def mouseMoveEvent(self, event):
        if self.now:
            self.now.append(event.position())
            self.update()

    def mouseReleaseEvent(self, _):
        if len(self.now) > 1:
            self.strokes.append(self.now)
        self.now = []
        self.update()

    def image(self):
        points = [pt for stroke in self.strokes for pt in stroke]
        if not points:
            return None
        left = min(pt.x() for pt in points) - 6
        top = min(pt.y() for pt in points) - 6
        right = max(pt.x() for pt in points) + 6
        bottom = max(pt.y() for pt in points) + 6
        picture = QImage(int((right - left) * 3), int((bottom - top) * 3), QImage.Format_ARGB32_Premultiplied)
        picture.fill(Qt.transparent)
        p = QPainter(picture)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(3, 3)
        p.translate(-left, -top)
        p.setPen(QPen(QColor("#1D2B6B"), 2.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        for stroke in self.strokes:
            for a, b in zip(stroke, stroke[1:]):
                p.drawLine(a, b)
        p.end()
        return picture


# --- страница -------------------------------------------------------------------------------------
class PdfPage(FullPage):
    key, title = "viewpdf", "PDF"
    empty = "Открыть PDF"
    masks = "PDF (*.pdf)"
    want, least = (1200, 800), (1100, 680)
    many = True

    def __init__(self, box):
        super().__init__(box)
        self.consent.hide()
        self.doc = QPdfDocument(self)
        self.renderer = Renderer(self, self.doc)      # листы рисует фоновый поток, окно не замирает
        self.renderer.arrived.connect(self.drawn)
        self.edits, self.path, self.version = None, "", 0
        self.zoom, self.mode, self.tool = 1.0, "read", "highlight"
        self.ink, self.marker, self.signature = "#C93A1B", "#FFE48A", None
        self.hits, self.found_at = [], -1
        self.modes = Segments(MODES, "read", 92, 38, True)
        self.modes.setParent(self)
        self.modes.changed.connect(self.open_mode)
        self.ribbon = Ribbon(self.act, self.pick, self)
        self.cap = Capsule((("undo", "Отменить", "Ctrl+Z", self.undo), ("open", "Открыть PDF", "Ctrl+O", self.browse),
                            ("share", "Отправить · Drop", "", self.to_drop)), self)
        self.save_btn = button("Сохранить", "acc", self.save)
        self.save_btn.setParent(self)
        self.canvas = Canvas(self)
        self.scroll = QScrollArea(self)
        self.scroll.setWidget(self.canvas)
        self.scroll.setWidgetResizable(False)
        self.scroll.setAlignment(Qt.AlignHCenter)
        self.scroll.setFrameShape(QScrollArea.NoFrame)
        self.sync_timer = QTimer(self)      # прокрутка шлёт десятки событий в секунду: пересчитываем раз в 40 мс
        self.sync_timer.setSingleShot(True)
        self.sync_timer.timeout.connect(self.sync)
        self.scroll.verticalScrollBar().valueChanged.connect(self.scrolled)
        self.tiles = Tiles(self)
        self.tile_scroll = QScrollArea(self)
        self.tile_scroll.setWidget(self.tiles)
        self.tile_scroll.setWidgetResizable(True)
        self.tile_scroll.setFrameShape(QScrollArea.NoFrame)
        self.rail = Rail(self)
        self.rail.jump.connect(self.go_to)
        self.page_pill = Pill("page", self)
        self.state_pill = Pill("save", self)
        self.zoom_glass = ZoomGlass(self)
        self.zoom_glass.changed.connect(self.set_zoom)
        self.search = QLineEdit(self)
        self.search.setPlaceholderText("Найти в документе")
        self.search.returnPressed.connect(self.find_next)
        self.search.setClearButtonEnabled(True)
        from ..toolbox import Work
        self.work = Work(self)
        self.work.finished.connect(self.work_done)
        self.work.progress.connect(self.on_progress)
        self.show_ = layershow.Show(self, caption=True)     # «Слои»: буквы поднимаются со скана
        self.after = None
        for combo, slot in (("Ctrl+Z", self.undo), ("Ctrl+S", self.save), ("Ctrl+O", self.browse),
                            ("Ctrl+F", lambda: self.search.setFocus()), ("Ctrl+=", lambda: self.set_zoom(self.zoom * 1.15)),
                            ("Ctrl+-", lambda: self.set_zoom(self.zoom / 1.15)), ("Escape", self.escape),
                            ("Ctrl++", lambda: self.set_zoom(self.zoom * 1.15)),
                            ("Ctrl+0", lambda: self.set_zoom(1.0)), ("Ctrl+9", self.fit_width),
                            ("Ctrl+P", lambda: self.act("print", None)), ("F3", self.find_next),
                            ("Ctrl+G", lambda: self.search.setFocus()),
                            ("Home", lambda: self.go_to(0)), ("End", lambda: self.go_to(self.doc.pageCount() - 1)),
                            ("PgDown", lambda: self.page_step(1)), ("PgUp", lambda: self.page_step(-1)),
                            ("Ctrl+Shift+S", self.save)):
            short = QShortcut(QKeySequence(combo), self)
            short.setContext(Qt.WidgetWithChildrenShortcut)
            short.activated.connect(slot)
        self.zone = DropZone("", "Брось сюда PDF", self)
        self.zone.glyph = "cut:copy"
        self.zone.clicked.connect(lambda _=False: self.browse())
        self.restyle()
        self.build_ribbon()
        self.arrange()

    # --- витрина ---
    def loaded(self):
        return True

    def status(self):
        if not self.path:
            return "Брось сюда PDF"
        name = os.path.basename(self.path)
        if self.edits and self.edits.changed:
            return f"{name} · есть несохранённые правки"
        return name

    def add(self, paths):
        pdfs = [p for p in paths if p.lower().endswith(".pdf")]
        if not pdfs:
            return
        if self.edits is None or not self.edits.changed:
            self.open_file(pdfs[0])
            pdfs = pdfs[1:]
        for extra in pdfs:          # остальные PDF — дописать в конец, как «Соединить»
            self.edit(lambda e, extra=extra: e.insert(extra, self.doc.pageCount() - 1), "Соединено")

    def take(self, paths):
        self.add(paths)

    def clear(self):
        pass

    def refresh(self):
        super().refresh()
        self.arrange()

    def retheme(self):
        self.restyle()
        self.build_ribbon()
        self.update()

    def restyle(self):
        back = blend(T["bg"], cool().name(), .55)
        bar = (f"QScrollBar {{ background: transparent; width: 10px; height: 10px; margin: 2px; }}"
               f"QScrollBar::handle {{ background: {T['line']}; border-radius: 3px; min-height: 40px; }}"
               "QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page "
               "{ width: 0; height: 0; background: none; }")
        for area in (self.scroll, self.tile_scroll):
            area.setStyleSheet(f"QScrollArea {{ background: {back}; border: none; border-radius: 20px; }}" + bar)
            area.viewport().setStyleSheet(f"QWidget {{ background: {back}; }}")
        self.search.setStyleSheet(f"QLineEdit {{ background: {T['card']}; border: 1px solid {T['line']}; "
                                  f"border-radius: 15px; padding: 4px 12px; color: {T['fg']}; font-size: 13px; }}")

    # --- раскладка ---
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
        top = ribbon.place_tabs(self, self.modes, TOP, SIDE, w)
        self.ribbon.setGeometry(SIDE, top, w - 2 * SIDE, self.ribbon.height())
        for item in (self.modes, self.ribbon):              # без файла менять нечего, а из-под зоны «Брось сюда» они торчали обрезками
            item.setVisible(bool(self.path))
        y = self.ribbon.geometry().bottom() + 10
        body = h - y - 56
        sheets = self.mode == "sheets"
        self.tile_scroll.setVisible(sheets)
        self.scroll.setVisible(not sheets)
        self.rail.setVisible(not sheets and self.doc.pageCount() > 0)
        if sheets:
            self.tile_scroll.setGeometry(SIDE, y, w - 2 * SIDE, body)
        else:
            left = SIDE
            if self.rail.isVisible():
                self.rail.setGeometry(SIDE, y, RAIL, body)
                left += RAIL + 8
            self.scroll.setGeometry(left, y, w - left - SIDE, body)
            self.canvas.layout_pages(self.scroll.viewport().width())
        bottom = h - 44
        self.page_pill.move(SIDE, bottom)
        self.state_pill.move(SIDE + self.page_pill.width() + 8, bottom)
        self.search.setGeometry(w - SIDE - self.zoom_glass.width() - 12 - 240, bottom, 240, 30)
        self.zoom_glass.move(w - SIDE - self.zoom_glass.width(), bottom)
        self.zone.setGeometry(field_rect(w, h))
        self.zone.setVisible(not self.path)
        for item in (self.page_pill, self.state_pill, self.search, self.zoom_glass):
            item.setVisible(bool(self.path))
        self.zone.raise_()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange()

    def paintEvent(self, _):
        p = painter(self)
        room = (self.modes.x() if self.path and getattr(self, "tabs_inline", False) else self.cap.x()) - (SIDE + 52) - 24
        header(p, self.title, self.status(), TOP, SIDE, room)
        if not self.path and self.mode != "sheets":
            area = QRectF(self.scroll.geometry())
            p.setPen(Qt.NoPen)
            p.setBrush(blend(T["bg"], cool().name(), .55))
            p.drawRoundedRect(area, 20, 20)

    # --- лента режимов ---
    def open_mode(self, key):
        self.mode = key
        if self.modes.key() != key:
            self.modes.select(key)
        self.tool = {"mark": "highlight", "sign": "signature"}.get(key, self.tool)
        self.build_ribbon()
        self.arrange()
        self.canvas.update()

    def build_ribbon(self):
        self.ribbon.build(self.spec(self.mode))
        self.mark()

    def spec(self, mode):
        if mode == "sheets":
            return [("Повернуть", [("col", [("small", "undo", "Влево", "turn-left", "", False),
                                            ("small", "redo", "Вправо", "turn-right", "", False)])]),
                    ("Порядок", [("col", [("small", "up", "Раньше", "move-up", "", False),
                                          ("small", "dn", "Позже", "move-down", "", False)])]),
                    ("Листы", [("big", "trash", "Удалить", "delete", "Del", False),
                               ("big", "export", "Вынести", "extract", "", False),
                               ("big", "plus", "Добавить PDF", "insert", "", False)]),
                    ("Файлы", [("big", "merge2", "Соединить", "merge", "", False),
                               ("big", "cut2", "Разделить", "split", "", True)])]
        if mode == "mark":
            tool = lambda g, text, key: ("big", g, text, "tool-" + key, "", False)
            return [("Инструменты", [tool("mark", "Маркер", "highlight"), tool("pen", "Перо", "pen"),
                                     tool("textbox", "Текст", "text"), tool("note", "Заметка", "note")]),
                    ("Фигуры", [("col", [("small", "border", "Рамка", "tool-box", "", False),
                                         ("small", "s", "Зачеркнуть", "tool-strike", "", False)]),
                                tool("shape", "Скрыть", "redact")]),
                    ("Цвет", [("col", [("small", "color", "Цвет пера", "ink", "", True),
                                       ("small", "hl", "Цвет маркера", "marker", "", True)])])]
        if mode == "sign":
            return [("Подпись", [("big", "sign", "Нарисовать", "draw-sign", "", False),
                                 ("big", "pen", "Поставить", "tool-signature", "", False)]),
                    ("Заполнить", [("big", "textbox", "Текст", "tool-text", "", False),
                                   ("big", "dt", "Дата", "tool-date", "", False),
                                   ("big", "save", "Галочка", "tool-check", "", False)])]
        if mode == "guard":
            return [("Пароль", [("big", "lock", "Поставить", "lock", "", False),
                                ("big", "x", "Снять", "unlock", "", False)]),
                    ("Размер", [("big", "shrink", "Сжать", "compress", "", True)]),
                    ("Оформление", [("big", "wm", "Водяной знак", "watermark", "", False),
                                    ("big", "num", "Номера", "numbers", "", False)]),
                    ("Текст", [("big", "find", "Распознать скан", "ocr", "", False)])]
        if mode == "ai":
            return [("Документ", [("big", "spark", "Пересказать", "ai-sum", "", False),
                                  ("big", "fn", "Спросить", "ai-ask", "", False)]),
                    ("Страница", [("big", "lang", "Перевести", "ai-translate", "", True),
                                  ("big", "tpl", "Сохранить в Word", "to-word", "", False)])]
        return [("Файл", [("big", "open", "Открыть", "open", "Ctrl+O", False),
                          ("big", "print", "Печать", "print", "", False)]),
                ("Масштаб", [("big", "zoom", "100 %", "z100", "", False),
                             ("big", "aj", "По ширине", "zfit", "", False),
                             ("col", [("small", "up", "Крупнее", "zin", "Ctrl+=", False),
                                      ("small", "dn", "Мельче", "zout", "Ctrl+-", False)])]),
                ("Поиск", [("col", [("small", "find", "Найти", "find", "Ctrl+F", False),
                                    ("small", "dn", "Следующее", "find-next", "Enter", False)])]),
                ("Переход", [("col", [("small", "up", "Первый лист", "first", "Home", False),
                                      ("small", "dn", "Последний", "last", "End", False)])])]

    def mark(self):
        self.ribbon.mark({f"tool-{self.tool}": self.mode in ("mark", "sign")})

    def pick(self, key, anchor):
        pass

    def act(self, action, anchor):
        if action.startswith("tool-"):
            self.tool = action[5:]
            if self.tool == "signature" and self.signature is None:
                self.draw_signature()
            self.mark()
            hints = {"highlight": "Проведи по тексту — выделится маркером", "pen": "Рисуй прямо на листе",
                     "text": "Щёлкни, где написать текст", "note": "Щёлкни, где оставить заметку",
                     "box": "Обведи рамкой", "strike": "Проведи по строке — зачеркнётся",
                     "redact": "Закрась то, что нужно скрыть навсегда", "signature": "Щёлкни, где поставить подпись",
                     "date": "Щёлкни, куда поставить дату", "check": "Щёлкни, где поставить галочку"}
            return self.box.say(hints.get(self.tool, ""))
        simple = {"open": self.browse, "print": self.print_out, "z100": lambda: self.set_zoom(1.0),
                  "zfit": self.fit_width, "zin": lambda: self.set_zoom(self.zoom * 1.15),
                  "zout": lambda: self.set_zoom(self.zoom / 1.15), "find": lambda: self.search.setFocus(),
                  "find-next": self.find_next, "first": lambda: self.go_to(0),
                  "last": lambda: self.go_to(self.doc.pageCount() - 1),
                  "turn-left": lambda: self.turn(-1), "turn-right": lambda: self.turn(1),
                  "move-up": lambda: self.shift(-1), "move-down": lambda: self.shift(1), "delete": self.delete,
                  "extract": self.extract, "insert": self.insert, "merge": self.merge_files,
                  "draw-sign": self.draw_signature, "lock": self.lock, "unlock": self.unlock,
                  "watermark": self.watermark, "numbers": self.page_numbers, "ocr": self.ocr,
                  "ai-sum": lambda: self.ai("sum"), "ai-ask": self.ai_ask, "to-word": self.to_word}
        if action in simple:
            if self.edits is None and action not in ("open", "draw-sign"):
                return self.box.say("Сначала открой PDF")
            return simple[action]()
        if anchor is None:
            return
        if action == "ink":
            return ribbon.palette_menu(anchor, "Цвет пера", lambda c: setattr(self, "ink", c or "#C93A1B"))
        if action == "marker":
            return ribbon.palette_menu(anchor, "Цвет маркера", lambda c: setattr(self, "marker", c or "#FFE48A"))
        if action == "split":
            return ribbon.glass_menu(anchor, [("cut2", "Каждый лист отдельно", "each"),
                                              ("cut2", "По выделенным листам", "picked")], self.split)
        if action == "compress":
            return ribbon.glass_menu(anchor, [("shrink", "Сильно · для почты", 50), ("shrink", "Сбалансированно", 70),
                                              ("shrink", "Бережно · для печати", 85)], self.compress)
        if action == "ai-translate":
            return ribbon.glass_menu(anchor, [("lang", "На русский", "ru"), ("lang", "На английский", "en"),
                                              ("lang", "На казахский", "kk")], self.ai)

    # --- файл ---
    def open_file(self, path, password=""):
        try:
            from ..viewers.pdf import Edits
            edits = Edits(path, password)
        except Exception as problem:
            if "password" in type(problem).__name__.lower() or "password" in str(problem).lower():
                text, ok = QInputDialog.getText(self.window(), "PDF под паролем", "Пароль:", QLineEdit.Password)
                if ok and text:
                    return self.open_file(path, text)
                return
            return self.box.say(f"PDF не открылся: {problem}"[:160])
        if self.edits:
            self.edits.close()
        self.edits, self.path = edits, path
        self.tiles.picked = {0}
        self.reload()
        self.fit_width()
        self.scroll.verticalScrollBar().setValue(0)

    def reload(self, keep=True):
        spot = self.scroll.verticalScrollBar().value()
        self.doc.close()
        self.doc.load(self.edits.current)
        self.version += 1
        self.renderer.reset(self.edits.current, self.version)
        self.hits = []
        self.arrange()
        if keep:
            QTimer.singleShot(0, lambda: self.scroll.verticalScrollBar().setValue(spot))
        self.tiles.update()
        self.rail.update()
        self.sync()
        self.update()

    def edit(self, change, said=""):
        if self.edits is None:
            return self.box.say("Сначала открой PDF")
        try:
            change(self.edits)
        except Exception as problem:
            return self.box.say(str(problem).capitalize()[:160])
        self.reload()
        if said:
            self.box.say(said)

    def undo(self):
        if self.edits and self.edits.undo():
            self.reload()
            self.box.say("Отменено")

    def save(self):
        if self.edits is None:
            return False
        if not self.edits.changed:
            self.box.say("Изменений нет")
            return True
        try:
            if os.path.exists(self.path):
                folder = os.path.join(tempfile.gettempdir(), "lovi-pdf-backup")
                os.makedirs(folder, exist_ok=True)
                shutil.copy2(self.path, os.path.join(folder, time.strftime("%Y%m%d-%H%M%S-") + os.path.basename(self.path)))
            self.edits.save(self.path)
            self.edits.forget_history()
        except Exception as problem:
            self.box.say(f"Не получилось сохранить: {problem}"[:160])
            return False
        self.update()
        self.sync()
        self.box.say("Сохранено")
        return True

    def can_leave(self):
        return True

    def to_drop(self):
        if self.edits is None:
            return
        folder = os.path.join(tempfile.gettempdir(), "lovi-pdf-out")
        os.makedirs(folder, exist_ok=True)
        target = os.path.join(folder, os.path.basename(self.path))
        self.edits.save(target)
        self.box.send([target], "phone")

    def print_out(self):
        from PySide6.QtPrintSupport import QPrintDialog, QPrinter
        printer = QPrinter(QPrinter.HighResolution)
        if not QPrintDialog(printer, self.window()).exec():
            return
        p = QPainter(printer)
        for i in range(self.doc.pageCount()):
            if i:
                printer.newPage()
            area = p.viewport()
            size = self.doc.pagePointSize(i)
            k = min(area.width() / size.width(), area.height() / size.height())
            picture = self.doc.render(i, QSize(int(size.width() * k), int(size.height() * k)))
            p.drawImage(QRectF(0, 0, picture.width(), picture.height()), picture)
        p.end()

    # --- просмотр ---
    def set_zoom(self, value):
        self.zoom = max(.3, min(3.0, value))
        self.zoom_glass.set_value(min(2.0, max(.5, self.zoom)))
        self.canvas.fast = True
        self.canvas.settle.start()
        self.canvas.layout_pages(self.scroll.viewport().width())

    def fit_width(self):
        if self.doc.pageCount():
            width = self.doc.pagePointSize(0).width() * 96 / 72
            self.set_zoom((self.scroll.viewport().width() - 2 * GAP - 26) / max(1, width))

    def current_page(self):
        middle = self.scroll.verticalScrollBar().value() + self.scroll.viewport().height() / 3
        for i, rect in enumerate(self.canvas.rects):
            if rect.bottom() + GAP >= middle:
                return i
        return max(0, len(self.canvas.rects) - 1)

    def go_to(self, i):
        if 0 <= i < len(self.canvas.rects):
            self.scroll.verticalScrollBar().setValue(int(self.canvas.rects[i].top() - GAP))
        self.sync()

    def drawn(self, i):
        """Фон дорисовал лист: перерисовать его и миниатюры."""
        self.canvas.repaint_page(i)
        self.rail.update()
        self.tiles.update()

    def page_step(self, direction):
        """PgUp/PgDown: на высоту окна без одной строки."""
        bar = self.scroll.verticalScrollBar()
        bar.setValue(bar.value() + direction * int(self.scroll.viewport().height() * .9))

    def scrolled(self, _=0):
        if not self.sync_timer.isActive():
            self.sync_timer.start(40)
        self.canvas.warm_timer.start()

    def sync(self):
        total = self.doc.pageCount()
        here = (min(self.tiles.picked) + 1 if self.tiles.picked else 1) if self.mode == "sheets" else self.current_page() + 1
        self.page_pill.say(f"Лист <b style='color:{T['fg']}'>{here if total else 0}</b> из "
                           f"<b style='color:{T['fg']}'>{total}</b>"
                           + (f" · выбрано <b style='color:{T['fg']}'>{len(self.tiles.picked)}</b>"
                              if self.mode == "sheets" and len(self.tiles.picked) > 1 else ""))
        changed = self.edits is not None and self.edits.changed
        self.state_pill.say("Есть правки · Ctrl+S" if changed else ("Сохранено" if self.path else "Нет файла"))
        self.rail.update()
        self.page_pill.adjustSize()

    def escape(self):
        if self.mode != "read":
            return self.open_mode("read")
        self.box.back()

    # --- поиск ---
    def find_next(self):
        text = self.search.text().strip().lower()
        if not text or self.doc.pageCount() == 0:
            return
        start = self.found_at + 1
        total = self.doc.pageCount()
        for step in range(total):
            i = (self.current_page() + step) % total if self.found_at < 0 else (start + step) % total
            found = self.doc.getAllText(i).text() if hasattr(self.doc, "getAllText") else ""
            if text in found.lower():
                self.found_at = i
                self.hits = []
                try:
                    from PySide6.QtPdf import QPdfSearchModel
                    model = QPdfSearchModel(self)
                    model.setDocument(self.doc)
                    model.setSearchString(self.search.text().strip())
                    QApplication.processEvents()
                    for n in range(model.count()):
                        link = model.resultAtIndex(n)
                        for rect in link.rectangles():
                            self.hits.append((link.page(), rect.boundingRect()))
                except Exception:
                    journal.note()
                self.open_mode("read") if self.mode == "sheets" else None
                self.go_to(i)
                self.canvas.update()
                return self.box.say(f"Нашлось на листе {i + 1}")
        self.found_at = -1
        self.box.say("Не нашлось")

    # --- листы ---
    def chosen(self):
        if self.mode == "sheets" and self.tiles.picked:
            return sorted(self.tiles.picked)
        return [self.current_page()]

    def turn(self, quarters):
        pages = self.chosen()
        self.edit(lambda e: e.turn_many(pages, quarters), "Повёрнуто")

    def shift(self, by):
        pages = self.chosen()
        if len(pages) != 1:
            return self.box.say("Выбери один лист")
        self.edit(lambda e: e.move(pages[0], by))
        self.tiles.picked = {max(0, min(self.doc.pageCount() - 1, pages[0] + by))}
        self.tiles.update()

    def reorder(self, old, new):
        self.edit(lambda e: self._walk(e, old, new), "Порядок изменён")
        self.tiles.picked = {new}

    @staticmethod
    def _walk(edits, old, new):
        step = 1 if new > old else -1
        for i in range(old, new, step):
            edits.move(i, step)

    def delete(self):
        pages = self.chosen()
        self.edit(lambda e: e.remove_many(pages), f"Убрано листов: {len(pages)}")
        self.tiles.picked = {max(0, min(pages) - 1)}

    def extract(self):
        pages = self.chosen()
        stem = os.path.splitext(os.path.basename(self.path))[0]
        target, _ = QFileDialog.getSaveFileName(self.window(), "Вынести листы", os.path.join(
            os.path.dirname(self.path), f"{stem} — листы.pdf"), "PDF (*.pdf)")
        if target:
            self.edits.extract(pages, target)
            self.box.say(f"Листов вынесено: {len(pages)}")

    def insert(self):
        paths, _ = QFileDialog.getOpenFileNames(self.window(), "Добавить PDF", os.path.dirname(self.path), "PDF (*.pdf)")
        after = max(self.chosen())
        for path in reversed(paths):
            self.edit(lambda e, path=path: e.insert(path, after))
        if paths:
            self.box.say("Добавлено")

    def merge_files(self):
        paths, _ = QFileDialog.getOpenFileNames(self.window(), "Соединить с PDF", os.path.dirname(self.path), "PDF (*.pdf)")
        for path in paths:
            self.edit(lambda e, path=path: e.insert(path, self.doc.pageCount() - 1))
        if paths:
            self.box.say(f"Соединено файлов: {len(paths) + 1}")

    def split(self, how):
        folder = QFileDialog.getExistingDirectory(self.window(), "Куда сложить части", os.path.dirname(self.path))
        if not folder:
            return
        stem = os.path.splitext(os.path.basename(self.path))[0]
        if how == "each":
            for i in range(self.doc.pageCount()):
                self.edits.extract([i], os.path.join(folder, f"{stem} — лист {i + 1}.pdf"))
            self.box.say(f"Готово: {self.doc.pageCount()} файлов")
        else:
            pages = self.chosen()
            self.edits.extract(pages, os.path.join(folder, f"{stem} — выбранные листы.pdf"))
            rest = [i for i in range(self.doc.pageCount()) if i not in pages]
            if rest:
                self.edits.extract(rest, os.path.join(folder, f"{stem} — остальные листы.pdf"))
            self.box.say("Разделено на две части")

    # --- пометки и подпись ---
    def pen_width(self):
        return 2.4 * self.zoom

    def stamp_rect(self, i, box):
        tool, ink, marker = self.tool, QColor(self.ink), QColor(self.marker)
        size = self.doc.pagePointSize(i)

        def draw(p, rect):
            p.setRenderHint(QPainter.Antialiasing)
            if tool == "highlight":
                tint = QColor(marker)
                tint.setAlpha(110)
                p.fillRect(rect, tint)
            elif tool == "redact":
                p.fillRect(rect, QColor("#000000"))
            elif tool == "box":
                p.setPen(QPen(ink, 1.6))
                p.drawRect(rect)
            elif tool == "strike":
                p.setPen(QPen(ink, 1.4))
                p.drawLine(QPointF(rect.left(), rect.center().y()), QPointF(rect.right(), rect.center().y()))
        self.edit(lambda e: e.stamp(i, box, draw, (size.width(), size.height())))

    def stamp_pen(self, i, points):
        ink = QColor(self.ink)
        size = self.doc.pagePointSize(i)

        def draw(p, _):
            p.setRenderHint(QPainter.Antialiasing)
            path = QPainterPath(points[0])
            for point in points[1:]:
                path.lineTo(point)
            p.setPen(QPen(ink, 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPath(path)
        self.edit(lambda e: e.stamp(i, QRectF(), draw, (size.width(), size.height())))

    def place_at(self, i, where):
        rect = self.canvas.rects[i]
        k = self.doc.pagePointSize(i).width() / rect.width()
        x, y = (where.x() - rect.left()) * k, (where.y() - rect.top()) * k
        size = self.doc.pagePointSize(i)
        ink = QColor(self.ink if self.tool != "signature" else "#1D2B6B")
        tool = self.tool
        if tool in ("text", "note"):
            text, ok = QInputDialog.getMultiLineText(self.window(), "Текст на листе" if tool == "text" else "Заметка",
                                                     "Что написать:")
            if not ok or not text.strip():
                return
            text = text.strip()

            def draw(p, _):
                face = QFont("Arial")
                face.setPixelSize(11)
                p.setFont(face)
                metrics = p.fontMetrics()
                lines = text.split("\n")
                wide = max(metrics.horizontalAdvance(line) for line in lines) + 12
                high = metrics.height() * len(lines) + 8
                box = QRectF(x, y - metrics.height() / 2 - 4, wide, high)
                if tool == "note":
                    p.setPen(QPen(QColor("#E2B93B"), .8))
                    p.setBrush(QColor("#FFF3B0"))
                    p.drawRoundedRect(box, 3, 3)
                p.setPen(ink if tool == "text" else QColor("#4A4033"))
                p.drawText(box.adjusted(6, 4, -6, -4), Qt.AlignLeft | Qt.AlignTop, text)
        elif tool == "date":
            stamp = time.strftime("%d.%m.%Y")

            def draw(p, _):
                face = QFont("Arial")
                face.setPixelSize(11)
                p.setFont(face)
                p.setPen(ink)
                p.drawText(QPointF(x, y + 4), stamp)
        elif tool == "check":
            def draw(p, _):
                p.setRenderHint(QPainter.Antialiasing)
                p.setPen(QPen(QColor("#1D2B6B"), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.drawPolyline([QPointF(x - 5, y), QPointF(x - 1, y + 4), QPointF(x + 6, y - 5)])
        else:
            if self.signature is None:
                return self.draw_signature()
            picture = self.signature
            wide = 150.0
            high = wide * picture.height() / max(1, picture.width())

            def draw(p, _):
                p.setRenderHint(QPainter.SmoothPixmapTransform)
                p.drawImage(QRectF(x - wide / 2, y - high / 2, wide, high), picture)
        self.edit(lambda e: e.stamp(i, QRectF(), draw, (size.width(), size.height())))

    def draw_tool_preview(self, p, where):
        if self.tool == "signature" and self.signature is not None:
            i = self.canvas.page_at(where)
            k = self.canvas.rects[i].width() / self.doc.pagePointSize(i).width()
            wide = 150 * k
            high = wide * self.signature.height() / max(1, self.signature.width())
            p.drawImage(QRectF(where.x() - wide / 2, where.y() - high / 2, wide, high), self.signature)

    def draw_signature(self):
        pad = SignPad(self.window())
        if pad.exec():
            picture = pad.image()
            if picture is not None:
                self.signature = picture
                self.tool = "signature"
                self.mark()
                self.box.say("Подпись готова · щёлкни на листе, где её поставить")

    # --- защита ---
    def lock(self):
        password, ok = QInputDialog.getText(self.window(), "Пароль на PDF", "Новый пароль:", QLineEdit.Password)
        if not ok or not password:
            return
        target, _ = QFileDialog.getSaveFileName(self.window(), "Сохранить PDF с паролем", os.path.join(
            os.path.dirname(self.path), os.path.splitext(os.path.basename(self.path))[0] + " — с паролем.pdf"), "PDF (*.pdf)")
        if not target:
            return
        import pikepdf
        with pikepdf.open(self.edits.current) as pdf:
            pdf.save(target, encryption=pikepdf.Encryption(owner=password, user=password, R=6))
        self.box.say("Готово: PDF под паролем")

    def unlock(self):
        self.box.say("Пароль снят: PDF открыл файл и при сохранении запишет его без пароля") \
            if self.edits else None
        if self.edits:
            self.edits.apply(lambda d: None)
            self.reload()

    def compress(self, quality):
        source = self.edits.current
        before = os.path.getsize(source)

        def job(progress, cancelled):
            import io
            import pikepdf
            from PIL import Image
            out = source + f".small{quality}.pdf"
            with pikepdf.open(source) as pdf:
                count = len(pdf.pages)
                for n, page in enumerate(pdf.pages):
                    progress(n / max(1, count), "Сжимаю картинки")
                    for name, raw in list(page.images.items()):
                        try:
                            picture = pikepdf.PdfImage(raw).as_pil_image()
                        except Exception:
                            continue
                        if picture.width * picture.height < 160_000:
                            continue
                        picture = picture.convert("RGB")
                        side = {50: 1400, 70: 2000, 85: 2800}[quality]
                        if max(picture.size) > side:
                            picture.thumbnail((side, side))
                        data = io.BytesIO()
                        picture.save(data, "JPEG", quality=quality, optimize=True)
                        raw.write(data.getvalue(), filter=pikepdf.Name.DCTDecode)
                        raw.ColorSpace = pikepdf.Name.DeviceRGB
                        raw.Width, raw.Height = picture.size
                        raw.BitsPerComponent = 8
                        for key in ("/SMask", "/DecodeParms", "/Decode"):
                            if key in raw:
                                del raw[key]
                pdf.remove_unreferenced_resources()
                pdf.save(out, compress_streams=True, object_stream_mode=pikepdf.ObjectStreamMode.generate)
            return out

        def done(result):
            after = os.path.getsize(result)
            if after >= before:
                return self.box.say("Сильнее не сжать: файл уже лёгкий")
            self.edit(lambda e: e.apply(lambda d: None) or shutil.copyfile(result, e.current))
            self.box.say(f"Сжато: {before / 1e6:.1f} → {after / 1e6:.1f} МБ")
        self.run(job, done)

    def watermark(self):
        text, ok = QInputDialog.getText(self.window(), "Водяной знак", "Текст на каждом листе:", text="КОПИЯ")
        if not ok or not text.strip():
            return
        text = text.strip()
        for i in range(self.doc.pageCount()):
            size = self.doc.pagePointSize(i)

            def draw(p, _, size=size):
                p.setRenderHint(QPainter.Antialiasing)
                p.translate(size.width() / 2, size.height() / 2)
                p.rotate(-35)
                face = QFont("Arial")
                face.setPixelSize(int(min(size.width(), size.height()) / max(4, len(text)) * 1.6))
                face.setBold(True)
                p.setFont(face)
                p.setPen(QColor(200, 60, 40, 60))
                p.drawText(QRectF(-size.width(), -size.height() / 2, size.width() * 2, size.height()), Qt.AlignCenter, text)
            self.edits.stamp(i, QRectF(), draw, (size.width(), size.height()))
        self.reload()
        self.box.say("Водяной знак на всех листах · Ctrl+Z — по одному листу назад")

    def page_numbers(self):
        total = self.doc.pageCount()
        for i in range(total):
            size = self.doc.pagePointSize(i)

            def draw(p, _, i=i, size=size):
                face = QFont("Arial")
                face.setPixelSize(10)
                p.setFont(face)
                p.setPen(QColor("#6B6358"))
                p.drawText(QRectF(0, size.height() - 30, size.width(), 16), Qt.AlignCenter, f"{i + 1} / {total}")
            self.edits.stamp(i, QRectF(), draw, (size.width(), size.height()))
        self.reload()
        self.box.say("Номера страниц добавлены")

    def ocr(self):
        from ..llm import officeskills
        source, folder = self.edits.current, os.path.dirname(self.path) or tempfile.gettempdir()
        settings = self.box.host.settings

        def job(progress, cancelled):
            ctx = {"folder": folder, "notes": [], "settings": settings}
            made = officeskills.pdf_ocr([source], {"format": "docx"}, progress, cancelled, ctx)
            return made

        def done(result):
            self.show_.finish()
            files = result if isinstance(result, list) else []
            path = files[0] if files else ""
            if path and os.path.exists(path):
                self.box.say(f"Текст распознан: {os.path.basename(path)}")
                QDesktopServices.openUrl(QUrl.fromLocalFile(path))
        if self.work.running:
            return self.box.say("Подожди, предыдущая работа ещё идёт")
        self.run(job, done)
        size = self.doc.pagePointSize(self.current_page())
        k = 1300 / max(size.width(), size.height(), 1)
        page = self.doc.render(self.current_page(), QSize(max(2, round(size.width() * k)), max(2, round(size.height() * k))))
        if page.isNull():
            return
        sheet = QImage(page.size(), QImage.Format_RGB32)
        sheet.fill(QColor("white"))
        p = QPainter(sheet)
        p.drawImage(0, 0, page)
        p.end()
        white = QImage(sheet.size(), QImage.Format_RGB32)
        white.fill(QColor("white"))
        room = self.scroll.geometry()
        self.show_.setGeometry(room)
        self.show_.ground = T["bg"]
        high = min(room.height() * .8, room.width() * .8 * sheet.height() / sheet.width())
        flat = QRectF(0, 0, high * sheet.width() / sheet.height(), high)
        flat.moveCenter(QRectF(0, 0, room.width(), room.height()).center())
        self.show_.start(sheet, flat, top=lambda: layershow.ink(sheet), rows="down", base=white, words="Готовлюсь")

    def on_progress(self, share, caption):
        if self.show_.state == "run":
            self.show_.push(share, caption or None)

    # --- LOVI AI ---
    def text_of(self, pages):
        if not hasattr(self.doc, "getAllText"):
            return ""
        return "\n\n".join(self.doc.getAllText(i).text() for i in pages)

    def ai(self, mode):
        if self.edits is None:
            return self.box.say("Сначала открой PDF")
        pages = range(self.doc.pageCount()) if mode == "sum" else [self.current_page()]
        text = self.text_of(pages)[:officeai.LIMIT]
        if not text.strip():
            return self.box.say("В PDF нет текста (это скан?) — нажми «Защита → Распознать скан»")
        try:
            job = officeai.job(self.box.host.settings, mode, text)
        except Exception as problem:
            return self.box.say(str(problem).capitalize())
        self.run(job, lambda result: self.show_answer(officeai.TITLES.get(mode, "LOVI AI"), result))

    def ai_ask(self):
        question, ok = QInputDialog.getText(self.window(), "Спросить документ", "Вопрос по PDF:")
        if not ok or not question.strip():
            return
        text = self.text_of(range(self.doc.pageCount()))[:officeai.LIMIT]
        if not text.strip():
            return self.box.say("В PDF нет текста — сначала «Распознать скан»")
        try:
            job = officeai.job(self.box.host.settings, "Ответь на вопрос по документу, кратко и по делу. Вопрос: "
                               + question.strip(), text)
        except Exception as problem:
            return self.box.say(str(problem).capitalize())
        self.run(job, lambda result: self.show_answer("Ответ", result))

    def show_answer(self, title, text):
        box = QMessageBox(self.window())
        box.setWindowTitle(f"LOVI AI · {title}")
        box.setText(text)
        box.setTextInteractionFlags(Qt.TextSelectableByMouse)
        word = box.addButton("Сохранить в Word", QMessageBox.ActionRole)
        box.addButton("Закрыть", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is word:
            self.save_word(text, title)

    def save_word(self, text, name):
        """Текст в DOCX рядом с PDF и сразу открыть тем, чем человек открывает документы."""
        from ..llm import docs
        folder = os.path.dirname(self.path) or tempfile.gettempdir()
        try:
            path = docs.write(text, "docx", folder, name)
        except (OSError, ValueError) as problem:
            return self.box.say(f"Документ не сохранился: {problem}")
        self.box.say(f"Готово: {os.path.basename(path)}")
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    def to_word(self):
        text = self.text_of(range(self.doc.pageCount()))
        if not text.strip():
            return self.box.say("В PDF нет текста — сначала «Распознать скан»")
        self.save_word(text, os.path.splitext(os.path.basename(self.path))[0] or "PDF")

    # --- фоновые работы ---
    def run(self, job, done):
        if self.work.running:
            return self.box.say("Подожди, предыдущая работа ещё идёт")
        self.after = done
        self.box.say("Работаю…")
        self.work.start(job)

    def work_done(self, result, error, stopped):
        done, self.after = self.after, None
        if error or stopped:
            self.show_.stop()
        if error:
            return self.box.say("Не получилось: " + error)
        if stopped or done is None:
            return
        done(result)
