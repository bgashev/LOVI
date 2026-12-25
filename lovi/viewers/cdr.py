"""CDR: быстро посмотреть макет CorelDRAW без самого CorelDRAW."""
import os
import threading

from PySide6.QtCore import QBuffer, QByteArray, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QKeySequence, QPainter, QShortcut
from PySide6.QtPdf import QPdfDocument
from PySide6.QtWidgets import QApplication, QFileDialog, QHBoxLayout, QVBoxLayout

from ..store import data_dir
from ..widgets import button
from . import cdrfile, corel
from .base import ViewerWindow
from .cdrparts import Bar, Chip, Desk, Rail, thumb
from .photo import Canvas


SIDE = 3600  # длинная сторона листа в чётком виде, пикселей


def _load_into_memory(document, path):
    """PDF читается из памяти: открытый файл Windows не даст ни удалить, ни переписать."""
    try:
        with open(path, "rb") as file:
            data = file.read()
    except OSError:
        return
    buffer = QBuffer(document)
    buffer.setData(QByteArray(data))
    buffer.open(QBuffer.ReadOnly)
    document.load(buffer)


def render_page(document, page, side=0):
    """Лист PDF в картинку на белом (side — длинная сторона, по умолчанию крупно)."""
    size = document.pagePointSize(page)
    longest = max(size.width(), size.height())
    if longest <= 0:
        return QImage()
    scale = (side or SIDE) / longest
    drawn = document.render(page, QSize(max(1, round(size.width() * scale)),
                                        max(1, round(size.height() * scale))))
    if drawn.isNull():
        return drawn
    sheet = QImage(drawn.size(), QImage.Format_RGB32)
    sheet.fill(QColor("white"))
    painter = QPainter(sheet)
    painter.drawImage(0, 0, drawn)
    painter.end()
    return sheet


class VectorCanvas(Canvas):
    """Лист в чётком виде остаётся векторным: при приближении видимая часть заново
    рисуется из PDF в нужном разрешении и ложится поверх готовой картинки."""
    LIMIT = 4200   # пикселей по стороне одной дорисовки

    def __init__(self):
        super().__init__()
        self.source = None        # (документ PDF, лист) или None
        self.detail = None        # (картинка, куда она ложится в координатах листа, масштаб)
        self.later = QTimer(self)
        self.later.setSingleShot(True)
        self.later.setInterval(140)
        self.later.timeout.connect(self.refine)
        self.changed.connect(self.schedule)

    def use(self, path, page=0):
        """path — PDF чёткого вида (или "" — без вектора), page — номер листа."""
        self.source, self.detail = ((path, page) if path else None), None
        self.cropper = None
        self.schedule()

    def schedule(self):
        if self.source is not None:
            self.later.start()

    def seen(self):
        """Что видно сейчас: часть листа в его пикселях (только без поворота)."""
        if self.turns % 4 or self.image.isNull():
            return QRectF()
        scale = self.scale()
        half = QPointF(self.width() / 2, self.height() / 2)
        top = (QPointF(0, 0) - half - self.center) / scale
        low = (QPointF(self.width(), self.height()) - half - self.center) / scale
        whole = QRectF(-self.image.width() / 2, -self.image.height() / 2,
                       self.image.width(), self.image.height())
        return QRectF(top, low).intersected(whole)

    def piece(self, area):
        """PDF из одного листа, обрезанного по видимой части: Qt сам вырезку не умеет."""
        import io

        import pikepdf
        path, number = self.source
        if self.cropper is None or self.cropper[0] != path:
            self.cropper = (path, pikepdf.open(path))
        pdf = self.cropper[1]
        box = [float(v) for v in pdf.pages[number].MediaBox]
        wide, high = box[2] - box[0], box[3] - box[1]
        whole = self.image
        left = (area.left() + whole.width() / 2) / whole.width()
        right = (area.right() + whole.width() / 2) / whole.width()
        top = (area.top() + whole.height() / 2) / whole.height()
        low = (area.bottom() + whole.height() / 2) / whole.height()
        crop = [box[0] + left * wide, box[3] - low * high, box[0] + right * wide,
                box[3] - top * high]
        out = pikepdf.new()
        out.pages.append(pdf.pages[number])
        for name in ("/MediaBox", "/CropBox"):
            out.pages[0][name] = pikepdf.Array(crop)
        data = io.BytesIO()
        out.save(data)
        return data.getvalue()

    def refine(self):
        if self.source is None or self.zoom is None or self.scale() <= 1.05:
            self.detail = None
            return self.update()
        area = self.seen()
        if area.isEmpty():
            return
        scale = self.scale()
        ratio = self.devicePixelRatioF()
        wide, high = area.width() * scale * ratio, area.height() * scale * ratio
        factor = min(1.0, self.LIMIT / max(wide, high, 1))
        size = QSize(max(1, round(wide * factor)), max(1, round(high * factor)))
        try:
            data = self.piece(area)
        except Exception:
            self.source = None   # PDF не режется: остаёмся на готовой картинке
            return
        document = QPdfDocument(self)
        buffer = QBuffer(document)
        buffer.setData(QByteArray(data))
        buffer.open(QBuffer.ReadOnly)
        document.load(buffer)
        if document.pageCount() < 1:
            return
        drawn = document.render(0, size)
        if drawn.isNull():
            return
        flat = QImage(drawn.size(), QImage.Format_RGB32)
        flat.fill(QColor("white"))
        painter = QPainter(flat)
        painter.drawImage(0, 0, drawn)
        painter.end()
        document.deleteLater()
        self.detail = (flat, area, scale)
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.detail is None or self.turns % 4 or self.image.isNull():
            return
        flat, area, made = self.detail
        if abs(self.scale() / made - 1) > .02:   # масштаб уже другой: ждём свежую дорисовку
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.translate(QPointF(self.width() / 2, self.height() / 2) + self.center)
        p.scale(self.scale(), self.scale())
        p.drawImage(area, flat)
        p.end()


class Viewer(ViewerWindow):
    kind = "cdr"
    ready = Signal(str, object, str)
    rendered = Signal(str, str, str)  # файл, PDF, что пошло не так ("busy" | "failed" | "")

    def __init__(self, host=None, home=None):
        super().__init__(host, home)
        self.canvas = VectorCanvas()
        self.canvas.note = "Брось сюда .cdr"
        self.sharpen = button("Чёткий вид", "acc", lambda: self.make_sharp(True))
        self.sharpen.setFocusPolicy(Qt.NoFocus)
        self.sharpen.setStyleSheet("min-height: 28px; max-height: 28px; border-radius: 14px; "
                                   "padding: 0 14px;")
        self.sharpen.hide()
        self.rail = Rail()
        self.rail.picked.connect(self.pick_page)
        self.rail.hide()
        self.desk = Desk()
        inside = QVBoxLayout(self.desk)
        inside.setContentsMargins(0, 0, 0, 0)
        inside.addWidget(self.canvas)
        self.chip = Chip(self.desk)
        self.chip.move(14, 14)
        self.bar = Bar(lambda: self.canvas.zoom_by(1 / 1.25), lambda: self.canvas.zoom_by(1.25),
                       self.canvas.fit, lambda: self.canvas.turn(1), self.sharpen)
        self.info = self.bar.info
        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(0)
        right.addWidget(self.desk, 1)
        right.addWidget(self.bar)
        body = QHBoxLayout()
        body.setContentsMargins(22, 6, 22, 10)
        body.setSpacing(12)
        body.addWidget(self.rail)
        body.addLayout(right, 1)
        self.root.addLayout(body, 1)
        self.images, self.page, self.about = [], 0, ""
        self.pdf_path, self.reason = "", ""
        self.document, self.state = None, ""  # PDF чёткого вида; "", "wait", "busy", "failed"
        self.rendered.connect(self.show_sharp)
        self.action("extract", "Сохранить PNG", "Ctrl+S", self.export)
        self.canvas.changed.connect(self.update_info)
        self.canvas.swipe.connect(self.turn_page)
        self.ready.connect(self.show_file)
        for keys, slot in (("Left", lambda: self.turn_page(-1)), ("Right", lambda: self.turn_page(1)),
                           ("PgUp", lambda: self.step(-1)), ("PgDown", lambda: self.step(1)),
                           ("+", lambda: self.canvas.zoom_by(1.25)),
                           ("=", lambda: self.canvas.zoom_by(1.25)),
                           ("-", lambda: self.canvas.zoom_by(1 / 1.25)),
                           ("0", self.canvas.fit), ("R", lambda: self.canvas.turn(1)),
                           ("F", self.toggle_full), ("Ctrl+S", self.export),
                           (QKeySequence.Copy, self.copy)):
            QShortcut(QKeySequence(keys), self, activated=slot)

    def load(self, path):
        self.opened(path)
        self.images, self.page, self.about = [], 0, ""
        self.document, self.state = None, ""
        self.canvas.use("")
        self.sharpen.hide()
        self.rail.use([])
        self.rail.hide()
        self.canvas.note = "Открываю…"
        self.canvas.set(QImage())
        self.info.setText("")

        def work():
            try:
                found = cdrfile.read(path)
                images = [QImage.fromData(QByteArray(data)) for data in found["images"]]
                images = [i for i in images if not i.isNull()]
                weight = found["size"]
                heavy = (f"{weight / 1048576:.1f} МБ" if weight >= 1048576
                         else f"{max(1, weight // 1024)} КБ")
                about = " · ".join(x for x in (found["version"], heavy) if x)
            except (OSError, ValueError):
                images, about = None, ""
            try:
                self.ready.emit(path, images, about)
            except RuntimeError:
                pass

        threading.Thread(target=work, daemon=True).start()

    def show_file(self, path, images, about):
        if path != self.path:
            return
        self.about = about
        if images is None:
            self.canvas.note = "Это не похоже на файл CorelDRAW"
        elif not images:
            self.canvas.note = ("Внутри нет картинки-превью. Пересохрани макет в CorelDRAW "
                                "с включённым эскизом.")
        else:
            self.images, self.canvas.note = images, ""
            self.canvas.set(images[0])
            self.rail.use([thumb(i) for i in images])
            self.rail.setVisible(len(images) > 1)
        self.update_info()
        self.canvas.update()
        if images is not None and corel.available():
            self.make_sharp()

    def make_sharp(self, force=False):
        path = self.path
        if not path or self.state == "wait" or self.document is not None:
            return
        self.state = "wait"
        self.sharpen.hide()
        if not self.images:
            self.canvas.note = "Открываю через CorelDRAW…"
            self.canvas.update()
        self.update_info()
        folder = os.path.join(str(data_dir()), "cdr-preview", "sharp")

        def work():
            pdf, wrong = "", ""
            try:
                pdf = corel.export(path, folder, force, wanted=lambda: self.path == path,
                                   log=os.path.join(os.path.dirname(folder), "export.log"))
            except corel.Busy:
                wrong = "busy"
            except OSError as error:
                wrong = "failed|" + str(error)
            try:
                self.rendered.emit(path, pdf, wrong)
            except RuntimeError:
                pass

        threading.Thread(target=work, daemon=True).start()

    def show_sharp(self, path, pdf, wrong):
        if path != self.path:
            return
        document, first = None, QImage()
        if pdf:
            document = QPdfDocument(self)
            _load_into_memory(document, pdf)
            if document.pageCount() > 0:
                first = render_page(document, 0)
        if first.isNull():
            self.state, _, self.reason = (wrong or "failed").partition("|")
            self.sharpen.show()
            if self.state == "busy":
                # CorelDRAW закроют — чёткий вид появится сам, без нажатия
                QTimer.singleShot(6000, lambda: self.retry(path))
            if not self.images:
                self.canvas.note = ("Нажми «Чёткий вид», чтобы открыть через CorelDRAW"
                                    if self.state == "busy" else "CorelDRAW не смог отдать макет")
        else:
            self.document, self.state, self.canvas.note = document, "", ""
            self.pdf_path = pdf
            known = len(self.images)
            self.images = [first] + [None] * (document.pageCount() - 1)
            if known != document.pageCount():   # в файле нет превью листов: берём из PDF
                self.rail.use([thumb(first)] + [thumb(render_page(document, n, 240))
                                                for n in range(1, min(document.pageCount(), 40))])
            self.rail.setVisible(document.pageCount() > 1)
            self.page = 0
            self.rail.current = 0
            self.canvas.set(first)
            self.canvas.use(pdf, 0)
        self.update_info()
        self.canvas.update()

    def pick_page(self, number):
        if 0 <= number < len(self.images) and number != self.page:
            self.page = number
            self.rail.current = number
            self.rail.update()
            self.canvas.set(self.sheet(number))
            self.canvas.use(self.pdf_path, number)
            self.update_info()

    def retry(self, path):
        if path == self.path and self.state == "busy" and self.document is None:
            self.state = ""
            self.make_sharp()

    def sheet(self, number):
        """Картинка листа; в чётком виде рисуется при первом заходе."""
        if self.images[number] is None:
            self.images[number] = render_page(self.document, number)
        return self.images[number]

    def turn_page(self, by):
        if len(self.images) > 1:
            self.page = (self.page + by) % len(self.images)
            self.canvas.set(self.sheet(self.page))
            self.canvas.use(self.pdf_path, self.page)
            self.rail.current = self.page
            self.rail.update()
        else:
            self.step(by)  # лист один: листаем файлы папки

    def update_info(self):
        self.show_state()
        self.bar.setVisible(bool(self.images or self.about))
        self.bar.percent.setText(f"{round(self.canvas.scale() * 100)}%" if self.images else "")
        if not self.images:
            return self.info.setText(self.about)
        image = self.images[self.page]
        size = ""
        if self.document is not None:   # размер листа по PDF: пункты → миллиметры
            point = self.document.pagePointSize(self.page)
            size = f"{round(point.width() * 25.4 / 72)} × {round(point.height() * 25.4 / 72)} мм"
        pixels = f"{image.width()} × {image.height()} px" if self.document is None and image else ""
        self.info.setText(" · ".join(x for x in (size, self.about, pixels) if x))

    def show_state(self):
        """Чип над листом: чем сейчас смотрим и почему."""
        if not self.images and not self.state and self.document is None:
            return self.chip.show_state("", "")
        if self.document is not None:
            return self.chip.show_state("ok", "Вектор", "CorelDRAW · как в макете")
        if self.state == "wait":
            return self.chip.show_state("wait", "Готовлю вектор", "CorelDRAW собирает макет")
        if self.state == "busy":
            return self.chip.show_state("busy", "Corel открыт", "вектор появится, когда закроешь")
        if self.state == "failed":
            return self.chip.show_state("bad", "Не получилось", self.reason[:70])
        self.chip.show_state("", "Эскиз", "из файла, без вектора" if corel.available()
                             else "для вектора нужен CorelDRAW")

    def preview_file(self):
        """Текущий лист как PNG для инструментов LOVI."""
        if not self.images:
            return None
        folder = os.path.join(str(data_dir()), "cdr-preview")
        os.makedirs(folder, exist_ok=True)
        stem = os.path.splitext(os.path.basename(self.path))[0]
        target = os.path.join(folder, f"{stem}-{self.page + 1}.png")
        return target if self.images[self.page].save(target) else None

    def export(self):
        if not self.images:
            return
        stem = os.path.splitext(self.path)[0]
        target, _ = QFileDialog.getSaveFileName(self, "Сохранить превью", stem + ".png",
                                                "PNG (*.png)")
        if target:
            if not target.lower().endswith(".png"):
                target += ".png"
            self.say("Сохранено" if self.images[self.page].save(target)
                     else "Не получилось сохранить")

    def copy(self):
        if self.images:
            QApplication.clipboard().setImage(self.images[self.page])
            self.say("Картинка в буфере обмена")

    def send(self, key):
        target = self.preview_file()
        if target:
            self.to_tool(key, target)

    def lovi_entries(self):
        if not self.images:
            return []
        return [("Превью в «Растр в вектор»", lambda: self.send("vector")),
                ("Увеличить превью", lambda: self.send("upscale")),
                ("Превью в фоторедактор", lambda: self.send("photo")),
                ("Скопировать картинку", self.copy), ("Сохранить PNG…", self.export)]
