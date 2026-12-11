"""LOVI PDF: читать, искать, и базовые правки — повернуть, убрать, переставить, достать,
добавить листы, вписать текст или картинку (подпись, печать).

Правки копятся во временной копии; исходный файл меняется только по «Сохранить»."""
import os
import shutil
import tempfile

from PySide6.QtCore import (QMarginsF, QModelIndex, QObject, QPoint, QRectF, QSize, QSizeF, Qt,
                          QTimer)
from PySide6.QtGui import (QColor, QImage, QKeySequence, QPageSize, QPainter, QPdfWriter,
                           QShortcut)
from PySide6.QtPdf import QPdfDocument, QPdfPageRenderer, QPdfSearchModel
from PySide6.QtWidgets import (QApplication, QFileDialog, QInputDialog, QLineEdit, QListWidget,
                               QListWidgetItem, QMenu, QMessageBox, QScrollArea, QStyle,
                               QStyledItemDelegate, QWidget)

from .. import toolwork
from ..clip import round_menu
from ..editor.controls import ICONS, IconButton
from ..loader import card
from ..parts import font
from ..showcase import GlassSegmented
from ..widgets import T, button, label
from .base import ViewerWindow
from .pdfview import Cap, Empty, Files, Sheets

GAP = 14
HISTORY = 20
ICONS.setdefault("sheet_left", '<rect x="9" y="11" width="10" height="10" rx="2"/>'
                 '<path d="M14 5H9a4 4 0 00-4 4v5M2 11l3 3 3-3"/>')
ICONS.setdefault("sheet_right", '<rect x="5" y="11" width="10" height="10" rx="2"/>'
                 '<path d="M10 5h5a4 4 0 014 4v5M16 11l3 3 3-3"/>')
ICONS.setdefault("search", '<circle cx="11" cy="11" r="6"/><path d="M16 16l4 4"/>')


class Edits:
    """Правки PDF через pikepdf. Каждая правка — новая копия: отмена бесплатна."""

    def __init__(self, source, password=""):
        self.folder = tempfile.mkdtemp(prefix="lovi-pdf-")
        self.password, self.number = password, 0
        first = os.path.join(self.folder, "0.pdf")
        import pikepdf
        with pikepdf.open(source, password=password) as document:
            document.save(first)  # копия без пароля, чтобы не спрашивать на каждой правке
            count = len(document.pages)
        self.steps = [first]
        self.names = [os.path.basename(source)]  # исходные файлы
        self.history = [[0] * count]  # номер файла каждого листа, по шагу на правку

    @property
    def current(self):
        return self.steps[-1]

    @property
    def changed(self):
        return len(self.steps) > 1

    @property
    def marks(self):
        return self.history[-1]

    def forget_history(self):
        self.steps, self.history = [self.current], [self.marks]

    def apply(self, action, marks=None):
        """action(pikepdf.Pdf): изменить документ; marks(list): так же переставить пометки."""
        import pikepdf
        self.number += 1
        target = os.path.join(self.folder, f"{self.number}.pdf")
        with pikepdf.open(self.current) as document:
            action(document)
            document.save(target)
        changed = list(self.marks)
        if marks:
            marks(changed)
        self.steps = [*self.steps, target][-HISTORY:]
        self.history = [*self.history, changed][-HISTORY:]

    def undo(self):
        if not self.changed:
            return False
        self.steps.pop()
        self.history.pop()
        return True

    def turn(self, page, quarters=1):
        self.apply(lambda d: d.pages[page].rotate(90 * quarters, relative=True))

    def remove(self, page):
        def action(d):
            if len(d.pages) < 2:
                raise ValueError("последний лист не убрать")
            del d.pages[page]

        self.apply(action, lambda m: m.pop(page))

    def remove_many(self, pages):
        def action(d):
            if len(pages) >= len(d.pages):
                raise ValueError("хотя бы один лист нужно оставить")
            for page in sorted(pages, reverse=True):
                del d.pages[page]

        def marks(m):
            for page in sorted(pages, reverse=True):
                del m[page]

        self.apply(action, marks)

    def turn_many(self, pages, quarters=1):
        def action(d):
            for page in pages:
                d.pages[page].rotate(90 * quarters, relative=True)

        self.apply(action)

    def move(self, page, by):
        def action(d):
            to = page + by
            if not 0 <= to < len(d.pages):
                raise ValueError("дальше некуда")
            moved = d.pages[page]
            d.pages.insert(to + (1 if by > 0 else 0), moved)
            del d.pages[page if by > 0 else page + 1]

        self.apply(action, lambda m: m.insert(page + by, m.pop(page)))

    def insert(self, other, after):
        import pikepdf
        with pikepdf.open(other) as extra:
            number, count = len(self.names), len(extra.pages)

            def action(d):
                for i, page in enumerate(extra.pages):
                    d.pages.insert(after + 1 + i, page)

            def marks(m):
                m[after + 1:after + 1] = [number] * count

            self.apply(action, marks)
        self.names.append(os.path.basename(other))

    def extract(self, pages, target):
        import pikepdf
        with pikepdf.open(self.current) as document, pikepdf.new() as out:
            for page in pages:
                out.pages.append(document.pages[page])
            out.save(target)

    def stamp(self, page, box, draw, size):
        """Положить поверх листа то, что нарисует draw(painter, QRectF в пунктах).

        size: видимый размер листа в пунктах; box: прямоугольник на нём (сверху слева)."""
        import pikepdf
        overlay = os.path.join(self.folder, "stamp.pdf")
        writer = QPdfWriter(overlay)
        writer.setResolution(72)
        writer.setPageSize(QPageSize(QSizeF(*size), QPageSize.Point, "", QPageSize.ExactMatch))
        writer.setPageMargins(QMarginsF(0, 0, 0, 0))
        p = QPainter(writer)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        draw(p, box)
        p.end()
        with pikepdf.open(overlay) as top:
            def action(d):
                target = d.pages[page]
                turn = int(target.obj.get("/Rotate", 0)) % 360
                area = target.cropbox
                left, bottom, right, up = (float(v) for v in area)
                form = d.copy_foreign(top.pages[0].as_form_xobject())
                name = target.add_resource(form, pikepdf.Name.XObject)
                w, h = size
                # матрица переводит «как видно на экране» в координаты неповёрнутого листа
                matrix = {0: (1, 0, 0, 1, left, bottom), 90: (0, 1, -1, 0, right, bottom),
                          180: (-1, 0, 0, -1, right, up), 270: (0, -1, 1, 0, left, up)}[turn]
                code = "q {} {} {} {} {} {} cm {} Do Q".format(*matrix, str(name)).encode()
                target.contents_add(b"q\n", prepend=True)
                target.contents_add(b"\nQ\n")
                target.contents_add(code)

            self.apply(action)

    def save(self, target):
        part = target + ".part"
        shutil.copyfile(self.current, part)
        os.replace(part, target)

    def close(self):
        shutil.rmtree(self.folder, ignore_errors=True)


def text_stamp(text, points, colour):
    def draw(p, box):
        face = font(10, False)
        face.setPixelSize(max(1, round(points)))
        p.setFont(face)
        p.setPen(QColor(colour))
        p.drawText(QRectF(box.x(), box.y(), 4000, 4000), Qt.AlignLeft | Qt.AlignTop, text)

    return draw


class Render(QObject):
    """Листы рисуются в отдельном потоке Qt, окно при этом не замирает. В работе всегда один
    заказ: следующий выбирается заново, поэтому видимое всегда впереди, а лишнее не копится."""

    def __init__(self, document, parent, wanted):
        super().__init__(parent)
        self.wanted = wanted  # () -> (лист, размер, отдать) или None
        self.engine = QPdfPageRenderer(self)
        self.engine.setDocument(document)
        self.engine.setRenderMode(QPdfPageRenderer.RenderMode.MultiThreaded)
        self.engine.pageRendered.connect(self.done)
        self.busy = None  # (номер заказа, отдать)

    def pump(self):
        if self.busy:
            return
        job = self.wanted()
        if job:
            page, size, give = job
            self.busy = (self.engine.requestPage(page, size), give)

    def reset(self):
        """Документ сменился: ответ на старый заказ уже не нужен."""
        self.busy = None

    def done(self, page, size, image, options, request):
        if not self.busy or request != self.busy[0]:
            return
        give, self.busy = self.busy[1], None
        give(image)
        self.pump()


class Thumbs(QStyledItemDelegate):
    """Миниатюра по центру панели и номер под ней — без самовольной раскладки списка."""
    SIZE = QSize(124, 158)

    def sizeHint(self, option, index):
        shape = index.data(Qt.UserRole + 1) or 1.41  # высота листа к ширине
        return QSize(self.SIZE.width(), int(min(self.SIZE.height(), 100 * shape + 40)))

    def paint(self, p, option, index):
        box = QRectF(option.rect).adjusted(4, 2, -4, -2)
        chosen = bool(option.state & QStyle.State_Selected)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        if chosen:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            p.drawRoundedRect(box, 12, 12)
        picture = index.data(Qt.UserRole)
        room = QRectF(box.x() + 8, box.y() + 7, box.width() - 16, box.height() - 32)
        if picture is not None:
            k = min(room.width() / picture.width(), room.height() / picture.height())
            w, h = picture.width() * k, picture.height() * k
            paper = QRectF(room.center().x() - w / 2, room.center().y() - h / 2, w, h)
        else:
            paper = room.adjusted(14, 0, -14, 0)
        p.fillRect(paper.translated(0, 2), QColor(0, 0, 0, 30))
        p.fillRect(paper, QColor("#FFFFFF"))
        if picture is not None:
            p.drawImage(paper, picture)
        p.setPen(QColor(T["fg" if chosen else "mu"]))
        p.setFont(font(11, chosen))
        p.drawText(QRectF(box.x(), box.bottom() - 21, box.width(), 18), Qt.AlignCenter,
                   index.data(Qt.DisplayRole))
        p.restore()


class Pages(QWidget):
    """Лента листов: рисуются только те, что видно."""

    def __init__(self, viewer):
        super().__init__()
        self.viewer = viewer
        self.boxes, self.cache, self.sizes = [], {}, []  # cache: лист -> (размер, картинка)
        self.placing = None  # (QImage-образец или None, текст)
        self.pointer = None
        self.setMouseTracking(True)

    def lay(self, width):
        self.boxes, y = [], GAP
        zoom = self.viewer.zoom
        widest = max((s.width() for s in self.sizes), default=1)
        tallest = max((s.height() for s in self.sizes), default=1)
        room = self.viewer.scroll.viewport().height() - 2 * GAP
        self.scale = zoom * 96 / 72 if zoom else max(.1, min((width - 36) / widest, room / tallest))
        for size in self.sizes:
            w, h = size.width() * self.scale, size.height() * self.scale
            self.boxes.append(QRectF(0, y, w, h))
            y += h + GAP
        full = max(width, int(max((b.width() for b in self.boxes), default=0)) + 36)
        for box in self.boxes:
            box.moveLeft((full - box.width()) / 2)
        self.setFixedSize(full, int(y))
        self.update()  # прежние картинки пока тянутся под новый размер, чёткие подъедут следом

    def target(self, i):
        """В каком размере нужна картинка листа сейчас."""
        box, ratio = self.boxes[i], self.devicePixelRatioF()
        size = QSize(max(1, int(box.width() * ratio)), max(1, int(box.height() * ratio)))
        if size.width() * size.height() > 16_000_000:
            size *= (16_000_000 / (size.width() * size.height())) ** .5
        return size

    def missing(self):
        """Первый видимый (потом соседний) лист без чёткой картинки."""
        shown = QRectF(self.visibleRegion().boundingRect())
        if shown.isEmpty():
            return None
        seen = [i for i, box in enumerate(self.boxes) if box.intersects(shown)]
        near = [i for i in ([seen[-1] + 1, seen[0] - 1] if seen else [])
                if 0 <= i < len(self.boxes)]
        for i in seen + near:
            size = self.target(i)
            if i not in self.cache or self.cache[i][0] != size:
                return i, size
        return None

    def keep(self, i, size, image):
        self.cache.pop(i, None)
        self.cache[i] = (size, image)
        while len(self.cache) > 8:
            self.cache.pop(next(iter(self.cache)))
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        shown = QRectF(event.rect())
        found = self.viewer.found
        for i, box in enumerate(self.boxes):
            if not box.intersects(shown):
                continue
            p.fillRect(box.translated(0, 3), QColor(0, 0, 0, 28))
            p.fillRect(box, QColor("#FFFFFF"))
            if i in self.cache:
                p.drawImage(box, self.cache[i][1])
            else:
                p.setPen(QColor("#9a948c"))
                p.drawText(box.intersected(shown), Qt.AlignCenter, "Рисую лист…")
            mark = QColor(T["ac"])
            mark.setAlpha(80)
            for number, (page, rect) in enumerate(found):
                if page == i:
                    area = QRectF(box.x() + rect.x() * self.scale, box.y() + rect.y() * self.scale,
                                  rect.width() * self.scale, rect.height() * self.scale)
                    p.fillRect(area, mark)
        if self.placing and self.pointer is not None:
            p.setOpacity(.7)
            image, text, points = self.placing
            if image is not None:
                w = points * self.scale
                p.drawImage(QRectF(self.pointer.x(), self.pointer.y(), w,
                                   w * image.height() / image.width()), image)
            else:
                face = font(10, False)
                face.setPixelSize(max(1, round(points * self.scale)))
                p.setFont(face)
                p.setPen(QColor("#111111"))
                p.drawText(QRectF(self.pointer.x(), self.pointer.y(), 4000, 400),
                           Qt.AlignLeft | Qt.AlignTop, text)
        if self.viewer.render.busy is None and self.missing():
            QTimer.singleShot(0, self.viewer.render.pump)

    def mouseMoveEvent(self, event):
        if self.placing:
            self.pointer = event.position()
            self.update()

    def mousePressEvent(self, event):
        if not self.placing or event.button() != Qt.LeftButton:
            if event.button() == Qt.RightButton and self.placing:
                self.viewer.stop_placing()
            return
        point = event.position()
        for i, box in enumerate(self.boxes):
            if box.contains(point):
                self.viewer.place(i, (point.x() - box.x()) / self.scale,
                                  (point.y() - box.y()) / self.scale)
                return


class Viewer(ViewerWindow):
    """Два режима одного документа: «Читать» и «Страницы» (порядок, соединить, разделить)."""
    kind = "pdf"
    usual = (1100, 800)

    def __init__(self, host=None):
        super().__init__(host)
        self.doc = QPdfDocument(self)
        self.edits, self.zoom, self.found, self.found_at = None, 0.0, [], -1
        self.mode = 0
        self.stage = QWidget()
        self.root.addWidget(self.stage, 1)
        row = self.header.layout()
        row.insertStretch(row.indexOf(self.name) + 1, 1)  # место под переключатель по центру

        # «Читать»: миниатюры, лист и капсулы вокруг
        self.thumbs = QListWidget(self.stage)
        self.thumbs.setItemDelegate(Thumbs(self.thumbs))
        self.thumbs.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.thumbs.setFocusPolicy(Qt.NoFocus)
        self.thumbs.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.thumbs.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.thumbs.setAccessibleName("Листы")
        self.thumbs.currentRowChanged.connect(self.go_to)
        self.scroll = QScrollArea(self.stage)
        self.scroll.setAlignment(Qt.AlignHCenter)
        self.scroll.setFocusPolicy(Qt.NoFocus)
        self.pages = Pages(self)
        self.render = Render(self.doc, self, self.next_render)
        self.thumbs.verticalScrollBar().valueChanged.connect(lambda _: self.render.pump())
        self.scroll.setWidget(self.pages)
        self.scroll.verticalScrollBar().valueChanged.connect(self.scrolled)

        def key(icon, title, keys, slot):
            return IconButton(icon, title, keys, slot, still=True)

        self.side = Cap(self.stage, vertical=True)
        self.side.add(key("search", "Найти", "Ctrl+F", self.toggle_search),
                      key("text", "Вписать текст", "T", self.add_text),
                      key("sign", "Вставить картинку или подпись", "", self.add_image))
        self.side.divider()
        self.side.add(key("sheet_left", "Повернуть влево", "", lambda: self.turn(-1)),
                      key("sheet_right", "Повернуть вправо", "R", lambda: self.turn(1)),
                      key("delete", "Убрать лист", "Del", self.remove_page))
        self.side.divider()
        self.side.add(key("undo", "Отменить", "Ctrl+Z", self.undo))
        self.zooms = Cap(self.stage)
        self.counter = label("", "muted")
        self.counter.setMinimumWidth(52)
        self.counter.setAlignment(Qt.AlignCenter)
        self.zooms.add(key("zoom_out", "Меньше", "Ctrl+−", lambda: self.zoom_by(.8)), self.counter,
                       key("zoom_in", "Крупнее", "Ctrl++", lambda: self.zoom_by(1.25)),
                       key("fit", "Лист целиком", "Ctrl+0", self.fit))
        self.search = QLineEdit(self.stage)
        self.search.setPlaceholderText("Найти в документе")
        self.search.setClearButtonEnabled(True)
        self.search.returnPressed.connect(self.find_next)
        self.search.textChanged.connect(self.find)
        self.search.hide()

        # «Страницы»: плашки файлов и стол листов
        self.files = Files(self)
        self.files.setParent(self.stage)
        self.table = QScrollArea(self.stage)
        self.table.setFocusPolicy(Qt.NoFocus)
        self.sheets = Sheets(self)
        self.sheets.moved.connect(self.reorder)
        self.sheets.picked.connect(self.refresh_docks)
        self.sheets.opened.connect(self.read_page)
        self.table.setWidget(self.sheets)
        self.table.verticalScrollBar().valueChanged.connect(lambda _: self.sheets.update())

        # нижние капсулы
        def dock(*groups):
            cap = Cap(self.stage)
            add = IconButton("add", "Добавить PDF", "", self.insert, still=True)
            cap.add(add)
            for group in groups:
                cap.divider()
                cap.add(*group)
            return cap

        self.read_dock = dock([key("extract", "Достать листы по номерам", "", self.extract)])
        self.page_dock = dock([key("sheet_left", "Повернуть влево", "", lambda: self.turn(-1)),
                               key("sheet_right", "Повернуть вправо", "", lambda: self.turn(1)),
                               key("delete", "Убрать выбранные", "Del", self.remove_page)],
                              [key("split", "Разделить на файлы", "", self.split_menu),
                               key("undo", "Отменить", "Ctrl+Z", self.undo)])
        self.go_cap = Cap(self.stage)
        self.save_button = button("Сохранить", "go", self.primary)
        self.save_button.setFocusPolicy(Qt.NoFocus)
        self.save_button.setFixedHeight(40)
        self.go_cap.add(self.save_button)
        self.empty = Empty(self.stage)
        self.empty.wanted.connect(self.browse)
        self.switch = GlassSegmented((("read", "Читать"), ("pages", "Страницы")), "read", 108, 32, True)
        self.switch.setParent(self)
        self.switch.changed.connect(lambda v: self.set_mode(1 if v == "pages" else 0))

        self.found_model = QPdfSearchModel(self)
        self.found_model.setDocument(self.doc)
        self.found_model.countChanged.connect(self.collect)
        self.relay = QTimer(self)
        self.relay.setSingleShot(True)
        self.relay.setInterval(120)
        self.relay.timeout.connect(self.layout_pages)
        for keys, slot in (("Ctrl+Z", self.undo), ("Ctrl+S", self.save), ("Ctrl+Shift+S", self.save_as),
                           ("Ctrl+F", self.open_search), ("Ctrl++", lambda: self.zoom_by(1.25)),
                           ("Ctrl+=", lambda: self.zoom_by(1.25)), ("Ctrl+-", lambda: self.zoom_by(.8)),
                           ("Ctrl+0", self.fit), ("R", lambda: self.turn(1)),
                           ("T", self.add_text), ("Delete", self.remove_page),
                           ("PgDown", lambda: self.go_to(self.page() + 1)),
                           ("PgUp", lambda: self.go_to(self.page() - 1))):
            QShortcut(QKeySequence(keys), self, activated=slot)
        self.retheme()
        self.arrange()

    def retheme(self):
        bars = (f"QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px; }}"
                f"QScrollBar:horizontal {{ background: transparent; height: 8px; margin: 2px; }}"
                f"QScrollBar::handle {{ background: {T['line']}; border-radius: 2px; min-height: 30px; "
                f"min-width: 30px; }}"
                f"QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}"
                f"QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}")
        self.thumbs.setStyleSheet(
            "QListWidget { background: transparent; border: none; padding: 6px 0; }" + bars)
        for area in (self.scroll, self.table):
            area.setStyleSheet("QScrollArea { background: transparent; border: none; }" + bars)
            area.viewport().setStyleSheet("background: transparent;")
        self.pages.setStyleSheet("background: transparent;")
        self.sheets.setStyleSheet("background: transparent;")
        self.search.setStyleSheet(f"QLineEdit {{ background: {T['card']}; color: {T['fg']}; "
                                  f"border: 1px solid {T['line']}; border-radius: 17px; "
                                  f"padding: 6px 12px; }}")

    # --- раскладка и режимы ------------------------------------------------------
    def arrange(self):
        wide, high = self.width(), self.height() - self.header.height()
        loaded, reading = bool(self.edits), self.mode == 0
        for item in (self.thumbs, self.scroll, self.side, self.zooms, self.read_dock):
            item.setVisible(loaded and reading)
        for item in (self.files, self.table, self.page_dock):
            item.setVisible(loaded and not reading)
        self.go_cap.setVisible(loaded)
        self.switch.setVisible(loaded)
        self.empty.setVisible(not loaded)
        self.search.setVisible(loaded and reading and self.search.isVisibleTo(self.stage))
        self.empty.setGeometry(0, 0, wide, high)
        self.switch.move((wide - self.switch.width()) // 2, (self.header.height() - 32) // 2)
        self.name.setMaximumWidth(max(wide // 2 - 260, 40) if loaded else 16777215)
        bottom = high - 76
        self.thumbs.setGeometry(20, 6, 124, bottom - 8)
        self.side.fit()
        self.side.move(wide - self.side.width() - 12, max((bottom - self.side.height()) // 2, 0))
        self.scroll.setGeometry(156, 0, max(wide - 156 - self.side.width() - 20, 100), bottom)
        self.zooms.fit()
        self.zooms.move(14, high - self.zooms.height() - 6)
        self.search.setGeometry(self.side.x() - 244, 8, 232, 34)
        self.files.setGeometry(20, 2, wide - 40, 50)
        self.table.setGeometry(26, 62, wide - 52, bottom - 66)
        self.sheets.fit(self.table.width() - 10)
        self.save_button.setMinimumWidth(180)
        self.go_cap.fit()
        left = self.read_dock if reading else self.page_dock
        left.fit()
        total = left.width() + self.go_cap.width()
        x = (wide - total) // 2
        if reading:  # не наезжать на масштаб в левом углу
            x = max(x, self.zooms.geometry().right() + 4)
        left.move(x, high - left.height() - 6)
        self.go_cap.move(x + left.width(), high - self.go_cap.height() - 6)
        for item in (self.side, self.zooms, self.search, left, self.go_cap):
            item.raise_()
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        if not self.edits:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        area = self.thumbs if self.mode == 0 else self.table
        box = QRectF(area.geometry().translated(self.stage.pos()))
        card(p, box.adjusted(-6, -4 if self.mode else 0, 6, 0), 20)

    def set_mode(self, mode):
        if mode != self.mode:
            self.stop_placing()
            page = self.page()
            self.mode = mode
            self.sheets.chosen.clear()
            key = "pages" if mode else "read"
            if self.switch.key() != key:
                self.switch.blockSignals(True)
                self.switch.select(key)
                self.switch.blockSignals(False)
            self.arrange()
            if self.edits and not mode:
                self.layout_pages()
                self.go_to(page)
            self.refresh_docks()
            self.render.pump()

    def read_page(self, page):
        self.set_mode(0)
        QTimer.singleShot(0, lambda: self.go_to(page))

    def marks(self):
        return self.edits.marks if self.edits else []

    def names(self):
        return self.edits.names if self.edits else []

    def refresh_docks(self):
        """Главная кнопка говорит, что сделает: достать выбранное, собрать или сохранить."""
        if not self.edits:
            return
        chosen = len(self.sheets.chosen) if self.mode else 0
        if chosen:
            text = f"Достать выбранные: {chosen}"
        elif len(set(self.marks())) > 1:
            text = "Собрать в один PDF"
        else:
            text = "Сохранить •" if self.edits.changed else "Сохранить"
        self.save_button.setText(text)
        self.arrange()
        self.elide()

    def primary(self):
        if self.mode and self.sheets.chosen:
            return self.extract_pages(sorted(self.sheets.chosen))
        self.save()

    def toggle_search(self):
        if self.search.isVisible():
            self.search.clear()
            self.search.hide()
        else:
            self.open_search()

    def open_search(self):
        if self.edits:
            self.set_mode(0)
            self.search.show()
            self.search.raise_()
            self.search.setFocus()

    # --- файл ----------------------------------------------------------------
    def load(self, path):
        if not self.may_drop():
            return
        password = ""
        import pikepdf
        while True:
            try:
                edits = Edits(path, password)
                break
            except pikepdf.PasswordError:
                password, ok = QInputDialog.getText(self, "PDF под паролем", "Пароль:",
                                                    QLineEdit.Password)
                if not ok:
                    return
            except Exception:
                return self.say("Этот PDF не открывается")
        if self.edits:
            self.edits.close()
        self.edits = edits
        self.opened(path)
        self.zoom = 0.0
        self.sheets.chosen.clear()
        self.arrange()
        self.reload(0)

    def add_files(self, paths):
        """Несколько PDF: первый открывается, остальные ложатся следом."""
        paths = [p for p in paths if p.lower().endswith(".pdf") and os.path.isfile(p)]
        if paths and not self.edits:
            self.load(paths.pop(0))
        if not self.edits or not paths:
            return
        failed = 0
        for path in paths:
            try:
                self.edits.insert(path, len(self.marks()) - 1)
            except Exception:
                failed += 1
        self.reload(self.page())
        if failed:
            self.say(f"Не открылись: {failed} (повреждены или под паролем)")

    def dropEvent(self, event):
        paths = [u.toLocalFile() for u in event.mimeData().urls()]
        if any(p.lower().endswith(".pdf") for p in paths):
            self.add_files([os.path.abspath(p) for p in paths if p])
            event.acceptProposedAction()
        else:
            super().dropEvent(event)

    def reload(self, page):
        self.render.reset()
        self.pages.cache.clear()
        self.doc.close()
        self.found = []
        self.doc.load(self.edits.current)
        self.pages.sizes = [self.doc.pagePointSize(i) for i in range(self.doc.pageCount())]
        self.thumbs.blockSignals(True)
        self.thumbs.clear()
        for i in range(self.doc.pageCount()):
            item = QListWidgetItem(str(i + 1))
            item.setData(Qt.UserRole + 1, self.pages.sizes[i].height()
                         / max(1.0, self.pages.sizes[i].width()))
            self.thumbs.addItem(item)
        self.thumbs.blockSignals(False)
        self.layout_pages()
        self.files.update()
        self.refresh_docks()
        self.render.pump()
        self.relay.start()  # окно уже разложено: подогнать лист под настоящую высоту
        QTimer.singleShot(0, lambda: self.go_to(max(0, min(page, self.doc.pageCount() - 1))))

    def next_render(self):
        """Что рисовать следующим: видимые листы, потом миниатюры (сначала те, что на виду)."""
        if not self.edits or not self.thumbs.count():
            return None
        found = self.pages.missing()
        if found:
            i, size = found
            return i, size, lambda image, i=i, size=size: self.pages.keep(i, size, image)
        top = 0 if self.mode else self.thumbs.indexAt(
            QPoint(self.thumbs.viewport().width() // 2, 4)).row()
        count = self.thumbs.count()
        for step in range(count):
            i = (max(0, top) + step) % count
            if self.thumbs.item(i).data(Qt.UserRole) is None:
                size = self.pages.sizes[i]
                k = min(216 / max(1, size.width()), 252 / max(1, size.height()))
                small = QSize(max(1, int(size.width() * k)), max(1, int(size.height() * k)))
                return i, small, lambda image, i=i: self.set_thumb(i, image)
        return None

    def set_thumb(self, i, image):
        item = self.thumbs.item(i)
        if item is None:
            return
        paper = QImage(image.size(), QImage.Format_RGB32)
        paper.fill(Qt.white)
        p = QPainter(paper)
        p.drawImage(0, 0, image)
        p.end()
        item.setData(Qt.UserRole, paper)
        self.sheets.update()

    def layout_pages(self):
        if self.edits:
            self.pages.lay(self.scroll.viewport().width())
            self.render.pump()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "relay"):
            self.arrange()
            self.relay.start()

    # --- ход по листам ------------------------------------------------------------
    def page(self):
        """Лист, который сейчас в середине окна."""
        middle = self.scroll.verticalScrollBar().value() + self.scroll.viewport().height() / 3
        for i, box in enumerate(self.pages.boxes):
            if box.bottom() >= middle:
                return i
        return max(0, len(self.pages.boxes) - 1)

    def scrolled(self):
        if not self.pages.boxes:
            return
        i = self.page()
        self.counter.setText(f"{i + 1} / {len(self.pages.boxes)}")
        self.thumbs.blockSignals(True)
        self.thumbs.setCurrentRow(i)
        self.thumbs.blockSignals(False)
        self.render.pump()

    def go_to(self, i):
        if 0 <= i < len(self.pages.boxes):
            self.scroll.verticalScrollBar().setValue(int(self.pages.boxes[i].top() - GAP))
            self.scrolled()
            self.thumbs.blockSignals(True)
            self.thumbs.setCurrentRow(i)
            self.thumbs.blockSignals(False)
            self.counter.setText(f"{i + 1} / {len(self.pages.boxes)}")

    def zoom_by(self, k):
        if not self.edits:
            return
        now = self.zoom or self.pages.scale * 72 / 96
        page = self.page()
        self.zoom = max(.15, min(5.0, now * k))
        self.layout_pages()
        self.go_to(page)
        self.say(f"Масштаб {round(self.zoom * 100)}%")

    def fit(self):
        page = self.page()
        self.zoom = 0.0
        self.layout_pages()
        self.go_to(page)

    def wheelEvent(self, event):
        if event.modifiers() & Qt.ControlModifier:
            self.zoom_by(1.15 if event.angleDelta().y() > 0 else 1 / 1.15)

    # --- поиск ----------------------------------------------------------------
    def find(self, text):
        self.found, self.found_at = [], -1
        self.found_model.setSearchString(text.strip())
        self.pages.update()

    def collect(self):
        self.found = []
        for i in range(self.found_model.rowCount(QModelIndex())):
            link = self.found_model.resultAtIndex(i)
            rects = link.rectangles()  # по прямоугольнику на букву: склеиваем в один
            if rects:
                area = QRectF(rects[0])
                for rect in rects[1:]:
                    area = area.united(rect)
                self.found.append((link.page(), area))
        self.pages.update()
        if self.search.text().strip():
            self.say(f"Найдено: {self.found_model.rowCount(QModelIndex())}")

    def find_next(self):
        if not self.found:
            return self.say("Ничего не нашлось")
        self.found_at = (self.found_at + 1) % len(self.found)
        page, rect = self.found[self.found_at]
        box = self.pages.boxes[page]
        self.scroll.verticalScrollBar().setValue(
            int(box.top() + rect.y() * self.pages.scale - self.scroll.viewport().height() / 3))

    # --- правки ----------------------------------------------------------------
    def edit(self, action, page=None):
        if not self.edits:
            return
        page = self.page() if page is None else page
        try:
            action()
        except ValueError as error:
            return self.say(str(error).capitalize())
        except Exception:
            return self.say("Не получилось изменить этот PDF")
        self.reload(page)

    def chosen(self):
        pages = sorted(self.sheets.chosen)
        if not pages:
            self.say("Сначала выбери листы")
        return pages

    def turn(self, quarters):
        if not self.edits:
            return
        if self.mode:
            pages, keep = self.chosen(), set(self.sheets.chosen)
            if pages:
                self.edit(lambda: self.edits.turn_many(pages, quarters), pages[0])
                self.sheets.chosen = keep
                self.refresh_docks()
            return
        page = self.page()
        self.edit(lambda: self.edits.turn(page, quarters), page)

    def remove_page(self):
        if not self.edits:
            return
        if self.mode:
            pages = self.chosen()
            if pages:
                self.sheets.chosen = set()
                self.edit(lambda: self.edits.remove_many(pages), 0)
            return
        page = self.page()
        self.edit(lambda: self.edits.remove(page), page)

    def move_page(self, by):
        page = self.page()
        self.edit(lambda: self.edits.move(page, by), max(0, page + by))

    def reorder(self, old, new):
        self.sheets.chosen = set()
        self.edit(lambda: self.edits.move(old, new - old), new)

    def split_menu(self):
        menu = round_menu(QMenu(self))
        menu.addAction("Каждый лист отдельным файлом…").triggered.connect(lambda _=False: self.split_each())
        menu.addAction("По диапазонам…").triggered.connect(lambda _=False: self.split_ranges())
        menu.exec(self.page_dock.mapToGlobal(QPoint(self.page_dock.width() - 120, -64)))

    def split_each(self):
        self.write_parts([[i] for i in range(len(self.marks()))])

    def split_ranges(self):
        text, ok = QInputDialog.getText(self, "Разделить", "Каждый кусок станет файлом, "
                                        "например 1-3, 5, 8-:")
        if not ok:
            return
        try:
            groups = toolwork.parse_ranges(text, len(self.marks()))
        except toolwork.Failed as error:
            return self.say(str(error).capitalize())
        self.write_parts(groups)

    def write_parts(self, groups):
        folder = QFileDialog.getExistingDirectory(self, "Куда сложить файлы",
                                                  os.path.dirname(self.path))
        if not folder:
            return
        stem = os.path.splitext(os.path.basename(self.path))[0]
        try:
            for number, pages in enumerate(groups, 1):
                target, again = os.path.join(folder, f"{stem} — {number}.pdf"), 1
                while os.path.exists(target):  # чужие файлы не затираем
                    again += 1
                    target = os.path.join(folder, f"{stem} — {number} ({again}).pdf")
                self.edits.extract(pages, target)
        except Exception:
            return self.say("Не получилось разделить")
        self.say(f"Готово, файлов: {len(groups)}")

    def insert(self):
        if not self.edits:
            return self.browse()
        paths, _ = QFileDialog.getOpenFileNames(self, "Какие PDF добавить",
                                                os.path.dirname(self.path), "PDF (*.pdf)")
        self.add_files(paths)

    def extract(self):
        if not self.edits:
            return
        total = self.doc.pageCount()
        text, ok = QInputDialog.getText(self, "Достать листы",
                                        f"Номера листов (всего {total}), например 1-3, 5:",
                                        text=str(self.page() + 1))
        if not ok:
            return
        pages = parse_pages(text, total)
        if not pages:
            return self.say("Не понял номера листов")
        self.extract_pages(pages)

    def extract_pages(self, pages):
        stem = os.path.splitext(self.path)[0]
        target, _ = QFileDialog.getSaveFileName(self, "Куда сохранить",
                                                f"{stem} — листы.pdf", "PDF (*.pdf)")
        if target:
            if not target.lower().endswith(".pdf"):
                target += ".pdf"
            try:
                self.edits.extract(pages, target)
                self.say("Листы сохранены")
            except Exception:
                self.say("Не получилось сохранить листы")

    def add_text(self):
        if not self.edits:
            return
        text, ok = QInputDialog.getMultiLineText(self, "Вписать текст", "Текст:")
        if not ok or not text.strip():
            return
        points, ok = QInputDialog.getInt(self, "Вписать текст", "Размер букв, пунктов:", 14, 5, 120)
        if ok:
            self.start_placing(None, text.strip(), points)

    def add_image(self):
        if not self.edits:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Картинка или подпись",
                                              os.path.dirname(self.path),
                                              "Картинки (*.png *.jpg *.jpeg *.webp *.bmp)")
        if not path:
            return
        image = QImage(path)
        if image.isNull():
            return self.say("Картинка не открывается")
        wide, ok = QInputDialog.getInt(self, "Картинка", "Ширина на листе, мм:", 50, 5, 400)
        if ok:
            self.start_placing(image, "", wide * 72 / 25.4)

    def start_placing(self, image, text, points):
        self.pages.placing = (image, text, points)
        self.pages.pointer = None
        self.pages.setCursor(Qt.CrossCursor)
        self.say("Щёлкни по листу, куда поставить · Esc — отмена")

    def stop_placing(self):
        self.pages.placing = None
        self.pages.unsetCursor()
        self.pages.update()
        self.elide()

    def place(self, page, x, y):
        image, text, points = self.pages.placing
        size = self.doc.pagePointSize(page)
        self.stop_placing()
        if image is not None:
            box = QRectF(x, y, points, points * image.height() / image.width())
            draw = lambda p, b: p.drawImage(b, image)
        else:
            box = QRectF(x, y, 0, 0)
            draw = text_stamp(text, points, "#111111")
        self.edit(lambda: self.edits.stamp(page, box, draw, (size.width(), size.height())), page)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape and self.pages.placing:
            return self.stop_placing()
        super().keyPressEvent(event)

    def undo(self):
        if self.edits and self.edits.undo():
            self.reload(self.page())

    # --- сохранение ------------------------------------------------------------
    def save(self):
        if not self.edits or not self.edits.changed:
            return self.say("Пока всё как было")
        if len(set(self.marks())) > 1:  # склейку поверх первого файла не пишем
            return self.save_as()
        if QMessageBox.question(self, "Сохранить", "Записать правки поверх этого файла?\n"
                                "«Нет» — сохранить копией.",
                                QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel) \
                == QMessageBox.Yes:
            self.write(self.path)
        else:
            self.save_as()

    def save_as(self):
        if not self.edits:
            return
        stem = os.path.splitext(self.path)[0]
        target, _ = QFileDialog.getSaveFileName(self, "Сохранить как", f"{stem} — правка.pdf",
                                                "PDF (*.pdf)")
        if target:
            self.write(target if target.lower().endswith(".pdf") else target + ".pdf")

    def write(self, target):
        try:
            self.edits.save(target)
        except OSError:
            return self.say("Не получилось сохранить: файл занят или нет прав")
        self.edits.forget_history()
        self.edits.names = [os.path.basename(target)]
        self.edits.history = [[0] * len(self.marks())]
        self.opened(target)
        self.files.update()
        self.refresh_docks()
        self.say("Сохранено")

    def may_drop(self):
        """Есть несохранённые правки — спросить, прежде чем потерять."""
        if not self.edits or not self.edits.changed:
            return True
        return QMessageBox.question(self, "Несохранённые правки", "Закрыть без сохранения?") \
            == QMessageBox.Yes

    def to_tool(self, key, path=None):
        if self.edits and self.edits.changed:
            return self.say("Сначала сохрани правки")
        super().to_tool(key, path)

    def lovi_entries(self):
        return [self.tool_entry("Сжать", "compress"), ("Сохранить как…", self.save_as)]

    def closeEvent(self, event):
        if not self.may_drop():
            event.ignore()
            return
        super().closeEvent(event)

    def shutdown(self):
        if self.edits:
            self.render.reset()
            self.doc.close()
            self.pages.boxes = []
            self.pages.cache.clear()
            self.thumbs.clear()
            self.edits.close()
            self.edits = None
            self.path = None
            self.sheets.chosen.clear()
            self.arrange()


def parse_pages(text, total):
    """«1-3, 5» → [0, 1, 2, 4]."""
    found = []
    for part in text.replace(";", ",").split(","):
        ends = [e.strip() for e in part.replace("–", "-").split("-")]
        if not all(e.isdigit() for e in ends) or len(ends) > 2:
            if part.strip():
                return []
            continue
        a, b = int(ends[0]), int(ends[-1])
        if not (1 <= a <= b <= total):
            return []
        found += range(a - 1, b)
    return list(dict.fromkeys(found))
