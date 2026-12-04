"""LOVI PDF: читать, искать, и базовые правки — повернуть, убрать, переставить, достать,
добавить листы, вписать текст или картинку (подпись, печать).

Правки копятся во временной копии; исходный файл меняется только по «Сохранить»."""
import io
import os
import shutil
import tempfile

from PySide6.QtCore import QBuffer, QMarginsF, QModelIndex, QPoint, QRectF, QSize, QSizeF, Qt, QTimer
from PySide6.QtGui import (QColor, QIcon, QImage, QKeySequence, QPageLayout, QPageSize, QPainter,
                           QPdfWriter, QPixmap, QShortcut)
from PySide6.QtPdf import QPdfDocument, QPdfSearchModel
from PySide6.QtWidgets import (QApplication, QFileDialog, QHBoxLayout, QInputDialog, QLineEdit,
                               QListWidget, QListWidgetItem, QMessageBox, QScrollArea, QWidget)

from ..editor.controls import IconButton
from ..parts import font
from ..widgets import T, button, label
from .base import ViewerWindow

GAP = 14
HISTORY = 20


class Edits:
    """Правки PDF через pikepdf. Каждая правка — новая копия: отмена бесплатна."""

    def __init__(self, source, password=""):
        self.folder = tempfile.mkdtemp(prefix="lovi-pdf-")
        self.password, self.number = password, 0
        first = os.path.join(self.folder, "0.pdf")
        import pikepdf
        with pikepdf.open(source, password=password) as document:
            document.save(first)  # копия без пароля, чтобы не спрашивать на каждой правке
        self.steps = [first]

    @property
    def current(self):
        return self.steps[-1]

    @property
    def changed(self):
        return len(self.steps) > 1

    def apply(self, action):
        """action(pikepdf.Pdf): изменить документ."""
        import pikepdf
        self.number += 1
        target = os.path.join(self.folder, f"{self.number}.pdf")
        with pikepdf.open(self.current) as document:
            action(document)
            document.save(target)
        self.steps = [*self.steps, target][-HISTORY:]

    def undo(self):
        if not self.changed:
            return False
        self.steps.pop()
        return True

    def turn(self, page, quarters=1):
        self.apply(lambda d: d.pages[page].rotate(90 * quarters, relative=True))

    def remove(self, page):
        def action(d):
            if len(d.pages) < 2:
                raise ValueError("последний лист не убрать")
            del d.pages[page]

        self.apply(action)

    def move(self, page, by):
        def action(d):
            to = page + by
            if not 0 <= to < len(d.pages):
                raise ValueError("дальше некуда")
            moved = d.pages[page]
            d.pages.insert(to + (1 if by > 0 else 0), moved)
            del d.pages[page if by > 0 else page + 1]

        self.apply(action)

    def insert(self, other, after):
        import pikepdf
        with pikepdf.open(other) as extra:
            def action(d):
                for i, page in enumerate(extra.pages):
                    d.pages.insert(after + 1 + i, page)

            self.apply(action)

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


class Pages(QWidget):
    """Лента листов: рисуются только те, что видно."""

    def __init__(self, viewer):
        super().__init__()
        self.viewer = viewer
        self.boxes, self.cache = [], {}
        self.placing = None  # (QImage-образец или None, текст)
        self.pointer = None
        self.setMouseTracking(True)

    def lay(self, width):
        doc = self.viewer.doc
        self.boxes, y = [], GAP
        zoom = self.viewer.zoom
        widest = max((doc.pagePointSize(i).width() for i in range(doc.pageCount())), default=1)
        self.scale = zoom * 96 / 72 if zoom else max(.1, (width - 36) / widest)
        for i in range(doc.pageCount()):
            size = doc.pagePointSize(i)
            w, h = size.width() * self.scale, size.height() * self.scale
            self.boxes.append(QRectF(0, y, w, h))
            y += h + GAP
        full = max(width, int(max((b.width() for b in self.boxes), default=0)) + 36)
        for box in self.boxes:
            box.moveLeft((full - box.width()) / 2)
        self.setFixedSize(full, int(y))
        self.cache.clear()
        self.update()

    def page_image(self, i):
        if i not in self.cache:
            box, ratio = self.boxes[i], self.devicePixelRatioF()
            size = QSize(max(1, int(box.width() * ratio)), max(1, int(box.height() * ratio)))
            if size.width() * size.height() > 24_000_000:
                size *= (24_000_000 / (size.width() * size.height())) ** .5
            self.cache[i] = self.viewer.doc.render(i, size)
            while len(self.cache) > 8:
                self.cache.pop(next(iter(self.cache)))
        return self.cache[i]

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
            p.drawImage(box, self.page_image(i))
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
    kind = "pdf"
    usual = (1100, 800)

    def __init__(self, host=None):
        super().__init__(host)
        self.doc = QPdfDocument(self)
        self.edits, self.zoom, self.found, self.found_at = None, 0.0, [], -1
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        self.thumbs = QListWidget()
        self.thumbs.setFixedWidth(140)
        self.thumbs.setViewMode(QListWidget.IconMode)
        self.thumbs.setIconSize(QSize(96, 128))
        self.thumbs.setGridSize(QSize(120, 156))
        self.thumbs.setMovement(QListWidget.Static)
        self.thumbs.setFocusPolicy(Qt.NoFocus)
        self.thumbs.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.thumbs.setAccessibleName("Листы")
        self.thumbs.currentRowChanged.connect(self.go_to)
        body.addWidget(self.thumbs)
        self.scroll = QScrollArea()
        self.scroll.setAlignment(Qt.AlignHCenter)
        self.scroll.setFocusPolicy(Qt.NoFocus)
        self.pages = Pages(self)
        self.scroll.setWidget(self.pages)
        self.scroll.verticalScrollBar().valueChanged.connect(self.scrolled)
        body.addWidget(self.scroll, 1)

        # панель правок
        tools = QHBoxLayout()
        tools.setContentsMargins(12, 0, 12, 6)
        tools.setSpacing(2)
        for icon, title, keys, slot in (("left_turn", "Повернуть влево", "", lambda: self.turn(-1)),
                                        ("turn", "Повернуть вправо", "R", lambda: self.turn(1)),
                                        ("up", "Лист выше", "", lambda: self.move_page(-1)),
                                        ("down", "Лист ниже", "", lambda: self.move_page(1)),
                                        ("delete", "Убрать лист", "Del", self.remove_page),
                                        ("add", "Добавить PDF после листа", "", self.insert),
                                        ("extract", "Достать листы", "", self.extract),
                                        ("text", "Вписать текст", "T", self.add_text),
                                        ("sign", "Вставить картинку или подпись", "", self.add_image),
                                        ("undo", "Отменить", "Ctrl+Z", self.undo)):
            tools.addWidget(IconButton(icon, title, keys, slot))
        self.save_button = button("Сохранить", "soft", self.save)
        self.save_button.setStyleSheet("min-height: 32px; max-height: 32px; border-radius: 16px; "
                                       "padding: 0 14px;")
        self.save_button.setFocusPolicy(Qt.NoFocus)
        tools.addSpacing(8)
        tools.addWidget(self.save_button)
        tools.addStretch()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Найти в документе")
        self.search.setFixedWidth(180)
        self.search.setClearButtonEnabled(True)
        self.search.returnPressed.connect(self.find_next)
        self.search.textChanged.connect(self.find)
        tools.addWidget(self.search)
        self.counter = label("", "muted")
        self.counter.setMinimumWidth(70)
        self.counter.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        tools.addWidget(self.counter)
        for icon, title, keys, slot in (("zoom_out", "Меньше", "Ctrl+−", lambda: self.zoom_by(.8)),
                                        ("zoom_in", "Крупнее", "Ctrl++", lambda: self.zoom_by(1.25)),
                                        ("fit", "По ширине", "Ctrl+0", self.fit)):
            tools.addWidget(IconButton(icon, title, keys, slot))
        self.root.addLayout(tools)
        self.root.addLayout(body, 1)
        self.found_model = QPdfSearchModel(self)
        self.found_model.setDocument(self.doc)
        self.found_model.countChanged.connect(self.collect)
        self.relay = QTimer(self)
        self.relay.setSingleShot(True)
        self.relay.setInterval(120)
        self.relay.timeout.connect(self.layout_pages)
        for keys, slot in (("Ctrl+Z", self.undo), ("Ctrl+S", self.save), ("Ctrl+Shift+S", self.save_as),
                           ("Ctrl+F", lambda: self.search.setFocus()), ("Ctrl++", lambda: self.zoom_by(1.25)),
                           ("Ctrl+=", lambda: self.zoom_by(1.25)), ("Ctrl+-", lambda: self.zoom_by(.8)),
                           ("Ctrl+0", self.fit), ("R", lambda: self.turn(1)),
                           ("T", self.add_text), ("Delete", self.remove_page),
                           ("PgDown", lambda: self.go_to(self.page() + 1)),
                           ("PgUp", lambda: self.go_to(self.page() - 1))):
            QShortcut(QKeySequence(keys), self, activated=slot)
        self.retheme()

    def retheme(self):
        self.thumbs.setStyleSheet(
            f"QListWidget {{ background: {T['bg']}; border: none; font-size: 10px; }}"
            f"QListWidget::item {{ border-radius: 10px; color: {T['mu']}; }}"
            f"QListWidget::item:selected {{ background: {T['soft']}; color: {T['fg']}; }}")
        self.scroll.setStyleSheet(f"QScrollArea {{ background: {T['soft']}; border: none; }}")
        self.pages.setStyleSheet("background: transparent;")
        self.scroll.viewport().setStyleSheet(f"background: {T['soft']};")
        self.search.setStyleSheet(f"QLineEdit {{ background: {T['card']}; color: {T['fg']}; "
                                  f"border: 1px solid {T['line']}; border-radius: 15px; "
                                  f"padding: 4px 10px; }}")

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
        self.reload(0)

    def reload(self, page):
        self.doc.close()
        self.found = []
        self.doc.load(self.edits.current)
        self.thumbs.blockSignals(True)
        self.thumbs.clear()
        for i in range(self.doc.pageCount()):
            self.thumbs.addItem(QListWidgetItem(str(i + 1)))
        self.thumbs.blockSignals(False)
        self.thumb_next = 0
        QTimer.singleShot(0, self.make_thumbs)
        self.layout_pages()
        QTimer.singleShot(0, lambda: self.go_to(max(0, min(page, self.doc.pageCount() - 1))))
        self.save_button.setText("Сохранить •" if self.edits.changed else "Сохранить")

    def make_thumbs(self):
        """Миниатюры по одной, чтобы большой документ открывался сразу."""
        for i in range(self.thumb_next, min(self.thumb_next + 4, self.thumbs.count())):
            size = self.doc.pagePointSize(i)
            k = min(96 / max(1, size.width()), 128 / max(1, size.height()))
            image = self.doc.render(i, QSize(max(1, int(size.width() * k)),
                                             max(1, int(size.height() * k))))
            paper = QImage(image.size(), QImage.Format_RGB32)
            paper.fill(Qt.white)
            p = QPainter(paper)
            p.drawImage(0, 0, image)
            p.end()
            icon = QIcon()
            for mode in (QIcon.Normal, QIcon.Selected, QIcon.Active):  # без синей заливки
                icon.addPixmap(QPixmap.fromImage(paper), mode)
            self.thumbs.item(i).setIcon(icon)
        self.thumb_next += 4
        if self.thumb_next < self.thumbs.count():
            QTimer.singleShot(1, self.make_thumbs)

    def layout_pages(self):
        if self.edits:
            self.pages.lay(self.scroll.viewport().width())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "relay"):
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

    def turn(self, quarters):
        page = self.page()
        self.edit(lambda: self.edits.turn(page, quarters), page)

    def remove_page(self):
        page = self.page()
        self.edit(lambda: self.edits.remove(page), page)

    def move_page(self, by):
        page = self.page()
        self.edit(lambda: self.edits.move(page, by), max(0, page + by))

    def insert(self):
        if not self.edits:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Какой PDF добавить",
                                              os.path.dirname(self.path), "PDF (*.pdf)")
        if path:
            page = self.page()
            self.edit(lambda: self.edits.insert(path, page), page + 1)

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
        self.edits.steps = [self.edits.current]
        self.opened(target)
        self.save_button.setText("Сохранить")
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
        return [self.tool_entry("Разделить PDF", "split"), self.tool_entry("Соединить PDF", "join"),
                self.tool_entry("Порядок страниц", "order"), None,
                self.tool_entry("Сжать", "compress"), ("Сохранить как…", self.save_as)]

    def closeEvent(self, event):
        if not self.may_drop():
            event.ignore()
            return
        super().closeEvent(event)

    def shutdown(self):
        if self.edits:
            self.doc.close()
            self.pages.boxes = []
            self.pages.cache.clear()
            self.thumbs.clear()
            self.edits.close()
            self.edits = None
            self.path = None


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
