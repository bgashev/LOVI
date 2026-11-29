"""Раздел «Инструменты»: витрина из шести карточек и экран каждого инструмента."""
import os
import tempfile
import threading
import time

from PySide6.QtCore import QObject, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QKeySequence, QPen, QPixmap, QShortcut
from PySide6.QtWidgets import QFileDialog, QLineEdit, QWidget

from . import brush, convert, pdfmaker, stats, toolwork
from .brushview import Canvas
from .compressor import Player
from .parts import ActButton, font
from .toolparts import (beta, Card, Compare, Dial, DropZone, Grid, Palette, Swatches, Tile, Timeline,
                        heading, image_from_png, painter, pixmap_in, read_stamp, stamp)
from .widgets import T, WINDOW, Segmented, animate, button, restyle, window_shape

TOP, BOTTOM, SIDE = 52, 78, 28
# ключ, название, подсказка, событие статистики
TOOLS = (("cutout", "Удалить фон", "Человек, товар, кот", "tool.bg"),
         ("video", "Обрезать видео", "Оставить лучший кусок", "tool.trim_video"),
         ("audio", "Обрезать звук", "По волне, до десятых", "tool.trim_audio"),
         ("split", "Разделить PDF", "Достать нужные листы", "tool.pdf_split"),
         ("join", "Соединить PDF", "Несколько в один", "tool.pdf_merge"),
         ("order", "Порядок страниц", "Переставить и повернуть", "tool.pdf_pages"))
PHOTO = tuple(pdfmaker.TYPES)


def suits(key, path):
    ext = os.path.splitext(path)[1].lower()
    if key == "cutout":
        return ext in PHOTO or ext == ".gif"
    if key == "video":
        return ext in convert.VIDEO_TYPES
    if key == "audio":
        return ext in convert.AUDIO_TYPES
    return ext == ".pdf"


def qpixmap(image):
    """Картинка Pillow → QPixmap."""
    image = image.convert("RGBA")
    data = image.tobytes()
    return QPixmap.fromImage(QImage(data, image.width, image.height, image.width * 4,
                                    QImage.Format_RGBA8888).copy())


def pil_pixmap(path, side):
    """Картинка (в том числе HEIC) → QPixmap не больше side по длинной стороне."""
    try:
        data, w, h = pdfmaker.miniature(path, side)
    except Exception:
        return QPixmap()
    return QPixmap.fromImage(QImage(data, w, h, w * 4, QImage.Format_RGBA8888).copy())


class Work(QObject):
    """Одна работа в фоне: ход, отмена, итог."""
    progress = Signal(float, str)
    finished = Signal(object, str, bool)  # итог, причина неудачи, прервали ли

    def __init__(self, parent=None):
        super().__init__(parent)
        self.stop = threading.Event()
        self.running, self.share, self.thread = False, 0.0, None
        self.progress.connect(self._note)
        self.finished.connect(self._end)  # первым: к этому мигу итог у экрана уже будет

    def _note(self, share, _):
        self.share = share

    def _end(self, *_):
        self.running = False

    def start(self, job):
        self.stop = threading.Event()
        self.running, self.share = True, 0.0
        stop = self.stop

        def work():
            result, error, stopped = None, "", False
            try:
                result = job(self.progress.emit, stop.is_set)
            except toolwork.Cancelled:
                stopped = True
            except toolwork.Failed as problem:
                error = str(problem)
            except MemoryError:
                error = "не хватило памяти"
            except Exception as problem:
                error = pdfmaker.reason(problem)
            self.finished.emit(result, error, stopped)

        self.thread = threading.Thread(target=work, daemon=True)
        self.thread.start()

    def cancel(self):
        self.stop.set()


class Page(QWidget):
    """Общее у всех инструментов: шапка, пустое состояние, нижняя кнопка и работа."""
    key = title = ""
    kinds = ""      # что просить в окне выбора
    empty = ""      # заголовок зоны броска
    verb = "Готово"

    def __init__(self, box):
        super().__init__(box)
        self.box = box
        self.outputs = []
        self.error = ""
        self.setFocusPolicy(Qt.ClickFocus)
        self.back_btn = button("←", "round", box.back)
        self.back_btn.setAccessibleName("Назад к инструментам")
        self.back_btn.setParent(self)
        self.zone = DropZone(self.key, self.empty, self)
        self.zone.clicked.connect(lambda _=False: self.browse())
        self.go_btn = ActButton()
        self.go_btn.setParent(self)
        self.go_btn.clicked.connect(lambda _=False: self.press())
        self.another = button("Другой файл", "soft", self.clear)
        self.another.setParent(self)
        self.dest = Segmented((("near", "Рядом"), ("lovi", "В папку LOVI")),
                              box.host.settings.get("tool_dest", "near"), 108, 32, True)
        self.dest.setParent(self)
        self.dest.setToolTip("Куда сохранить: рядом с оригиналом или в папку загрузок")
        self.dest.changed.connect(self.dest_changed)
        self.work = Work(self)
        self.work.progress.connect(self.on_progress)
        self.work.finished.connect(self.on_finished)
        self.hide()

    # --- что переопределяют ---
    def loaded(self):
        return False

    def add(self, paths):
        raise NotImplementedError

    def job(self):
        """Функция для фонового потока: (progress, cancelled) → список готовых файлов."""
        raise NotImplementedError

    def action(self):
        return self.verb, True

    def status(self):
        return ""

    def parts(self):
        """Виджеты, видимые только когда файл уже есть."""
        return []

    def controls(self):
        """Переключатели над нижней кнопкой."""
        return []

    def layout_body(self, area):
        pass

    def lock(self, on):
        pass

    def forget(self):
        pass

    # --- общее ---
    def browse(self):
        mask = {"cutout": "Картинки (%s)" % " ".join("*" + e for e in PHOTO),
                "video": "Видео (%s)" % " ".join("*" + e for e in convert.VIDEO_TYPES),
                "audio": "Звук (%s)" % " ".join("*" + e for e in convert.AUDIO_TYPES)}.get(
                    self.key, "PDF (*.pdf)")
        start = self.box.host.settings.get("folder", "")
        paths, _ = QFileDialog.getOpenFileNames(self.window(), self.empty, start, mask)
        if paths:
            self.box.take(paths)

    def folder(self, source):
        near = os.path.dirname(os.path.abspath(source))
        if self.dest.key() == "near" and os.access(near, os.W_OK):
            return near
        folder = self.box.host.settings["folder"]
        os.makedirs(folder, exist_ok=True)
        return folder

    def dest_changed(self, key):
        self.box.host.set_option("tool_dest", key)
        self.fresh()

    def fresh(self):
        """Что-то поменяли: прошлый итог больше не про это."""
        if self.work.running:
            return
        self.outputs, self.error = [], ""
        self.refresh()

    def refresh(self):
        has = self.loaded()
        self.zone.setVisible(not has)
        for item in (*self.parts(), self.go_btn, self.dest):
            item.setVisible(has)
        for item in self.controls():
            item.setVisible(has)
        self.another.setVisible(has and not self.work.running)
        if has and not self.work.running:
            if self.outputs:
                self.go_btn.setEnabled(True)
                self.go_btn.set_state("done", "Готово · показать в папке")
            elif self.error:
                self.go_btn.setEnabled(True)
                self.go_btn.set_state("error", self.error[:1].upper() + self.error[1:])
                self.go_btn.setToolTip(self.error)
            else:
                text, ready = self.action()
                self.go_btn.setToolTip("")
                self.go_btn.set_state("ready", text)
                self.go_btn.setEnabled(ready)
        self.arrange()
        self.update()

    def press(self):
        if self.work.running:
            self.work.cancel()
            return
        if self.outputs:
            self.box.host.show_path(self.outputs[0])
            return
        if self.error:
            self.error = ""
            self.refresh()
            return
        try:
            job = self.job()
        except (toolwork.Failed, OSError) as problem:
            self.error = str(problem)
            self.refresh()
            return
        self.go_btn.run(0.0, caption="Готовлюсь…")
        self.lock(True)
        self.dest.setEnabled(False)
        self.another.hide()
        self.work.start(job)
        self.box.busy.emit()

    def on_progress(self, share, caption):
        if self.work.running:
            self.go_btn.run(share, caption=f"{caption} {share * 100:.0f}%")

    def on_finished(self, result, error, stopped):
        self.lock(False)
        self.dest.setEnabled(True)
        self.outputs = list(result or [])
        self.error = error
        event = next(t[3] for t in TOOLS if t[0] == self.key)
        if self.outputs:
            stats.track(event)
        elif error:
            stats.track("tool.fail")
        if self.outputs:
            self.done()
        self.refresh()
        self.box.busy.emit()

    def done(self):
        pass

    def clear(self):
        if self.work.running:
            return
        self.forget()
        self.outputs, self.error = [], ""
        self.refresh()

    # --- геометрия и шапка ---
    def arrange(self):
        w, h = self.width(), self.height()
        self.back_btn.setGeometry(SIDE, TOP + 8, 30, 30)
        self.another.adjustSize()
        self.another.move(w - SIDE - self.another.width(), TOP + 8)
        self.zone.setGeometry(SIDE, TOP + 60, w - 2 * SIDE, h - TOP - 60 - BOTTOM)
        bottom = h - BOTTOM - 56
        self.go_btn.setGeometry(w - SIDE - 296, bottom, 296, 56)
        self.dest.move(SIDE, bottom + 12)
        x = SIDE
        for item in self.controls():
            item.move(x, bottom - 42)
            x += item.width() + 12
        top = TOP + 60
        low = bottom - (54 if self.controls() else 12)
        self.layout_body(QRectF(SIDE, top, w - 2 * SIDE, max(low - top, 40)).toRect())

    def resizeEvent(self, _):
        self.arrange()

    def paintEvent(self, _):
        p = painter(self)
        p.setFont(heading(20))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(SIDE + 42, TOP + 4, self.width() - 260, 28),
                   Qt.AlignLeft | Qt.AlignVCenter, self.title)
        beta(p, SIDE + 42 + p.fontMetrics().horizontalAdvance(self.title) + 10, TOP + 19)
        p.setFont(font(12, False))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(SIDE + 42, TOP + 32, self.width() - 260, 20),
                   Qt.AlignLeft | Qt.AlignVCenter, self.status())


# --- PDF ----------------------------------------------------------------------
class PdfPage(Page):
    """Общее для инструментов с PDF: плитки и их картинки."""

    def __init__(self, box):
        super().__init__(box)
        self.documents = {}
        self.grid = Grid(self)
        self.grid.render = self.thumb
        self.grid.changed.connect(self.fresh)
        self.grid.wanted.connect(self.browse)

    def parts(self):
        return [self.grid]

    def loaded(self):
        return bool(self.grid.tiles)

    def lock(self, on):
        self.grid.locked = on
        for item in self.controls():
            item.setEnabled(not on)

    def thumb(self, tile):
        from PySide6.QtPdf import QPdfDocument
        document = self.documents.get(tile.path)
        if document is None:
            document = QPdfDocument(self)
            if document.load(tile.path) != QPdfDocument.Error.None_:
                return None
            self.documents[tile.path] = document
        size = document.pagePointSize(tile.page)
        if size.isEmpty():
            return None
        k = 224 / max(size.width(), size.height())
        picture = document.render(tile.page, QSize(max(round(size.width() * k), 1),
                                                   max(round(size.height() * k), 1)))
        if picture.isNull():
            return None
        paper = QImage(picture.size(), QImage.Format_RGB32)
        paper.fill(Qt.white)
        from PySide6.QtGui import QPainter
        p = QPainter(paper)
        p.drawImage(0, 0, picture)
        p.end()
        return QPixmap.fromImage(paper)

    def forget(self):
        self.grid.fill([])
        for document in self.documents.values():  # на Windows файл иначе остаётся занят
            document.close()
            document.deleteLater()
        self.documents = {}

    def layout_body(self, area):
        self.grid.setGeometry(area)


class OnePdf(PdfPage):
    def __init__(self, box):
        super().__init__(box)
        self.path = ""

    def add(self, paths):
        path = paths[0]
        try:
            total = toolwork.page_count(path)
            if not total:
                raise toolwork.Failed("в документе нет страниц")
        except toolwork.Failed as problem:
            self.box.say(str(problem).capitalize())
            return
        self.forget()
        self.path, self.outputs, self.error = path, [], ""
        self.grid.fill([Tile(path, i, str(i + 1)) for i in range(total)])
        self.arrived()
        self.refresh()

    def arrived(self):
        pass

    def forget(self):
        super().forget()
        self.path = ""

    def name(self):
        return os.path.basename(self.path)


class Split(OnePdf):
    key, title, empty = "split", "Разделить PDF", "Брось сюда PDF"

    def __init__(self, box):
        super().__init__(box)
        self.grid.pick = True
        self.mode = Segmented((("pick", "Выбранные в один"), ("each", "Каждую отдельно"),
                               ("ranges", "По диапазонам")), "pick", 138, 32, True)
        self.mode.setParent(self)
        self.mode.changed.connect(lambda _: self.mode_changed())
        self.field = QLineEdit(self)
        self.field.setObjectName("search")
        self.field.setPlaceholderText("Например: 1-3, 5, 8-")
        self.field.setFixedSize(220, 38)
        self.field.textChanged.connect(lambda _: self.ranges_changed())
        self.refresh()

    def controls(self):
        return [self.mode] + ([self.field] if self.mode.key() == "ranges" else [])

    def mode_changed(self):
        self.field.setVisible(self.mode.key() == "ranges" and self.loaded())
        self.grid.pick = self.mode.key() == "pick"
        if self.mode.key() == "each":
            for tile in self.grid.tiles:
                tile.group = -1
        self.ranges_changed()

    def groups(self):
        return toolwork.parse_ranges(self.field.text(), len(self.grid.tiles))

    def ranges_changed(self):
        for tile in self.grid.tiles:
            tile.group = -1
        if self.mode.key() == "ranges" and self.loaded():
            try:
                for number, group in enumerate(self.groups()):
                    for page in group:
                        self.grid.tiles[page].group = number
            except toolwork.Failed:
                pass
        keep = [t.on for t in self.grid.tiles]
        if self.mode.key() != "pick":
            for tile in self.grid.tiles:
                tile.on = False
        self.kept = keep
        self.grid.update()
        self.fresh()

    def arrived(self):
        self.field.clear()
        self.mode_changed()

    def status(self):
        if not self.loaded():
            return "Нужные страницы в новый файл, оригинал не меняется"
        tail = " · нажимай на страницы, Shift выделяет подряд" if self.mode.key() == "pick" else ""
        return f"{self.name()} · {len(self.grid.tiles)} стр.{tail}"

    def action(self):
        mode = self.mode.key()
        if mode == "each":
            return f"Разложить на {len(self.grid.tiles)} файлов", True
        if mode == "ranges":
            try:
                count = len(self.groups())
            except toolwork.Failed as problem:
                return (str(problem) if self.field.text().strip() else "Впиши номера страниц"), False
            return f"Сохранить · файлов: {count}", True
        count = sum(t.on for t in self.grid.tiles)
        return (f"Сохранить {count} стр." if count else "Выбери страницы"), bool(count)

    def job(self):
        mode, path, folder = self.mode.key(), self.path, self.folder(self.path)
        if mode == "pick":
            pages = [(path, t.page, 0) for t in self.grid.tiles if t.on]
            stem = os.path.splitext(self.name())[0] + " — выбранное"
            return lambda progress, cancelled: [toolwork.build_pdf(
                pages, folder, stem, lambda v: progress(v, "Собираю"), cancelled)]
        groups = [[t.page] for t in self.grid.tiles] if mode == "each" else self.groups()
        return lambda progress, cancelled: toolwork.split_pdf(
            path, groups, folder, lambda v: progress(v, "Разделяю"), cancelled)


class Order(OnePdf):
    key, title, empty = "order", "Порядок страниц", "Брось сюда PDF"

    def __init__(self, box):
        super().__init__(box)
        self.grid.move_ = self.grid.turn = self.grid.drop = True
        self.reset_btn = button("Вернуть как было", "soft", self.restore)
        self.reset_btn.setParent(self)
        self.reset_btn.adjustSize()
        self.refresh()

    def controls(self):
        return [self.reset_btn]

    def restore(self):
        path = self.path
        if path:
            self.add([path])

    def changed(self):
        return [(t.page, t.turn) for t in self.grid.tiles] != [
            (i, 0) for i in range(self.total)]

    def arrived(self):
        self.total = len(self.grid.tiles)

    def status(self):
        if not self.loaded():
            return "Тяни страницы мышью, поворачивай и убирай лишние"
        return f"{self.name()} · {len(self.grid.tiles)} из {self.total} стр. · тяни, чтобы переставить"

    def action(self):
        ready = self.changed()
        return ("Сохранить новый PDF" if ready else "Пока всё как было"), ready

    def job(self):
        pages = [(self.path, t.page, t.turn) for t in self.grid.tiles]
        folder = self.folder(self.path)
        stem = os.path.splitext(self.name())[0] + " — порядок"
        return lambda progress, cancelled: [toolwork.build_pdf(
            pages, folder, stem, lambda v: progress(v, "Собираю"), cancelled)]


class Join(PdfPage):
    key, title, empty = "join", "Соединить PDF", "Брось сюда несколько PDF"

    def __init__(self, box):
        super().__init__(box)
        self.grid.move_ = self.grid.drop = self.grid.add = True
        self.counts = {}
        self.another.setText("Очистить")
        self.refresh()

    def add(self, paths):
        tiles = list(self.grid.tiles)
        for path in paths:
            try:
                count = toolwork.page_count(path)
            except toolwork.Failed as problem:
                self.box.say(f"{os.path.basename(path)}: {problem}")
                continue
            self.counts[path] = count
            tiles.append(Tile(path, 0, f"{os.path.splitext(os.path.basename(path))[0]}"))
        self.grid.fill(tiles)
        self.fresh()

    def status(self):
        if not self.loaded():
            return "Порядок плиток = порядок страниц в готовом файле"
        pages = sum(self.counts.get(t.path, 0) for t in self.grid.tiles)
        return f"Файлов: {len(self.grid.tiles)} · страниц: {pages} · тяни, чтобы переставить"

    def action(self):
        count = len(self.grid.tiles)
        return (f"Соединить · файлов: {count}", True) if count > 1 else ("Добавь ещё PDF", False)

    def job(self):
        paths = [t.path for t in self.grid.tiles]
        counts = dict(self.counts)
        folder = self.folder(paths[0])
        stem = os.path.splitext(os.path.basename(paths[0]))[0] + " — вместе"

        def work(progress, cancelled):
            pages = [(path, n, 0) for path in paths for n in range(counts[path])]
            return [toolwork.build_pdf(pages, folder, stem,
                                       lambda v: progress(v, "Соединяю"), cancelled)]

        return work


# --- обрезка -------------------------------------------------------------------
class Thought(QObject):
    """Вести от ИИ-кисти из фонового потока."""
    step = Signal(int, str)
    ready = Signal(int, str, object, str)


class Loader(QObject):
    """Кадры и волна для дорожки: считаются в фоне, устаревшее отбрасывается."""
    info = Signal(int, object, str)
    frame = Signal(int, int, bytes)
    sound = Signal(int, str, str)
    wave = Signal(int, object)
    edge = Signal(int, str, bytes)


class Trimmer(Page):
    FRAMES = 12

    def __init__(self, box):
        super().__init__(box)
        self.path, self.info, self.visit = "", None, 0
        self.loader = Loader(self)
        self.loader.info.connect(self.on_info)
        self.loader.frame.connect(self.on_frame)
        self.loader.wave.connect(self.on_wave)
        self.loader.edge.connect(self.on_edge)
        self.line = Timeline(self)
        self.line.changed.connect(self.moved)
        self.fields = {}
        for end, hint in (("a", "Начало"), ("b", "Конец")):
            field = QLineEdit(self)
            field.setObjectName("time")
            field.setAlignment(Qt.AlignCenter)
            field.setFixedSize(92, 32)
            field.setAccessibleName(hint)
            field.editingFinished.connect(lambda end=end: self.typed(end))
            self.fields[end] = field
        self.span = QWidget(self)
        self.span.paintEvent = self.paint_span
        self.span.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.edges = {}
        self.wanted = set()
        self.later = QTimer(self)
        self.later.setSingleShot(True)
        self.later.timeout.connect(self.load_edges)

    def loaded(self):
        return self.info is not None

    def parts(self):
        return [self.line, self.span, *self.fields.values()]

    def add(self, paths):
        path = paths[0]
        self.forget()
        self.path, self.outputs, self.error = path, [], ""
        self.visit += 1
        visit, loader, video = self.visit, self.loader, self.key == "video"

        def load():
            try:
                info = toolwork.media_info(path)
                if video and not info["video"]:
                    raise toolwork.Failed("в файле нет картинки")
                if not video and not info["audio"]:
                    raise toolwork.Failed("в файле нет звука")
            except Exception as problem:
                loader.info.emit(visit, None, str(problem))
                return
            loader.info.emit(visit, info, "")
            stale = lambda: visit != self.visit
            try:
                if video:
                    for i in range(self.FRAMES):
                        if stale():
                            return
                        second = info["duration"] * (i + .5) / self.FRAMES
                        loader.frame.emit(visit, i, toolwork.frame_at(path, second, 160))
                else:
                    loader.wave.emit(visit, toolwork.waveform(path, info["duration"], 400, stale))
            except Exception:
                pass  # без картинки дорожка тоже работает

        self.refresh()
        threading.Thread(target=load, daemon=True).start()

    def on_info(self, visit, info, error):
        if visit != self.visit:
            return
        if info is None:
            self.path = ""
            self.box.say(error[:1].upper() + error[1:])
            return
        self.info = info
        self.line.reset(info["duration"], self.key == "audio")
        if self.key == "video":
            self.line.frames = [None] * self.FRAMES
        self.show_times()
        self.refresh()
        self.wanted = {"a", "b"}
        self.later.start(0)

    def on_frame(self, visit, index, data):
        if visit == self.visit and index < len(self.line.frames):
            self.line.frames[index] = QPixmap.fromImage(image_from_png(data))
            self.line.update()

    def on_wave(self, visit, peaks):
        if visit == self.visit:
            self.line.peaks = peaks
            self.line.update()

    def moved(self, end):
        self.show_times()
        self.wanted |= {"a", "b"} if end == "both" else {end}
        self.later.start(140)
        self.fresh()
        self.span.update()

    def show_times(self):
        for end, field in self.fields.items():
            field.setText(stamp(getattr(self.line, end)))

    def typed(self, end):
        if not self.loaded() or self.work.running:
            return
        value = read_stamp(self.fields[end].text())
        if value is not None and abs(value - getattr(self.line, end)) > .05:
            self.line.set_end(end, value)
        self.show_times()

    def load_edges(self):
        pass

    def on_edge(self, visit, end, data):
        if visit == self.visit:
            self.edges[end] = QPixmap.fromImage(image_from_png(data))
            self.update()

    def lock(self, on):
        self.line.locked = on
        for item in (*self.fields.values(), *self.controls()):
            item.setEnabled(not on)

    def forget(self):
        self.visit += 1
        self.path, self.info, self.edges, self.wanted = "", None, {}, set()

    def length(self):
        return self.line.b - self.line.a

    def action(self):
        whole = self.length() > self.line.length - .05
        return ("Сдвинь ручки на дорожке" if whole else f"Вырезать {stamp(self.length())}"), not whole

    def job(self):
        path, a, b, folder = self.path, self.line.a, self.line.b, self.folder(self.path)
        exact, fade = self.options()
        return lambda progress, cancelled: [toolwork.trim(
            path, a, b, folder, exact, fade, lambda v: progress(v, "Вырезаю"), cancelled)]

    def place_row(self, y, area):
        a, b = self.fields["a"], self.fields["b"]
        a.move(area.left(), y)
        b.move(area.right() - b.width(), y)
        self.span.setGeometry(area.left() + 104, y, max(area.width() - 208, 10), 32)

    def paint_span(self, _):
        if not self.loaded():
            return
        p = painter(self.span)
        p.setFont(font(13))
        p.setPen(QColor(T["mu"]))
        p.drawText(self.span.rect(), Qt.AlignCenter,
                   f"кусок {stamp(self.length())} из {stamp(self.line.length)}")


class VideoTrim(Trimmer):
    key, title, empty = "video", "Обрезать видео", "Брось сюда видео"

    def __init__(self, box):
        super().__init__(box)
        self.mode = Segmented((("fast", "Без потерь"), ("exact", "Точно по кадру")), "exact",
                              130, 32, True)
        self.mode.setParent(self)
        self.mode.changed.connect(lambda _: (self.fresh(), self.update()))
        self.screen = QRectF()
        self.refresh()

    def controls(self):
        return [self.mode]

    def options(self):
        return self.mode.key() == "exact", False

    def status(self):
        if not self.loaded():
            return "Две ручки на дорожке, и готово"
        note = ("начало может сдвинуться к ближайшему опорному кадру"
                if self.mode.key() == "fast" else "перекодирую в высоком качестве")
        return f"{os.path.basename(self.path)} · {note}"

    def load_edges(self):
        if not self.loaded():
            return
        visit, path, loader = self.visit, self.path, self.loader
        last = max(self.line.length - .15, 0)
        asked = [(end, min(getattr(self.line, end) - (.1 if end == "b" else 0), last))
                 for end in sorted(self.wanted)]
        self.wanted = set()

        def load():
            for end, second in asked:
                try:
                    loader.edge.emit(visit, end, toolwork.frame_at(path, second, 480))
                except Exception:
                    pass

        threading.Thread(target=load, daemon=True).start()

    def layout_body(self, area):
        row = area.bottom() - 32
        self.line.setGeometry(area.left(), row - 72, area.width(), 64)
        self.place_row(row, area)
        self.screen = QRectF(area.left(), area.top(), area.width(),
                             max(row - 84 - area.top(), 20))

    def paintEvent(self, event):
        super().paintEvent(event)
        if not self.loaded():
            return
        p = painter(self)
        half = (self.screen.width() - 16) / 2
        for i, (end, word) in enumerate((("a", "Начало"), ("b", "Конец"))):
            box = QRectF(self.screen.left() + i * (half + 16), self.screen.top(), half,
                         self.screen.height())
            pix = self.edges.get(end)
            if pix and not pix.isNull():
                place = pixmap_in(p, box, pix)
            else:
                place = box
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["card"]))
                p.drawRoundedRect(place, 18, 18)
            badge = QRectF(place.left() + 10, place.bottom() - 34, 74, 24)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]))
            p.drawRoundedRect(badge, 12, 12)
            p.setFont(font(11))
            p.setPen(QColor(T["on"]))
            p.drawText(badge, Qt.AlignCenter, word)


class AudioTrim(Trimmer):
    key, title, empty = "audio", "Обрезать звук", "Брось сюда песню или запись"

    def __init__(self, box):
        super().__init__(box)
        self.mode = Segmented((("copy", "Как есть"), ("fade", "Плавные края")), "copy",
                              124, 32, True)
        self.mode.setParent(self)
        self.mode.changed.connect(lambda _: (self.hush(), self.fresh()))
        self.player = Player()
        self.listen = button("▶  Прослушать", "soft", self.toggle_play)
        self.listen.setParent(self)
        self.listen.setFixedSize(150, 32)
        self.listen.setToolTip("Проиграть выбранный кусок (пробел)")
        self.token, self.started, self.span_played = 0, 0.0, (0.0, 0.0)
        self.temp = None
        self.ticker = QTimer(self)
        self.ticker.timeout.connect(self.tick_play)
        self.loader.sound.connect(self.on_sound)
        self.refresh()

    def controls(self):
        return [self.mode, self.listen]

    # --- прослушивание ---
    def playing(self):
        return self.listen.text() != "▶  Прослушать"

    def toggle_play(self):
        if self.playing():
            self.hush()
            return
        if not self.loaded() or self.work.running:
            return
        if not self.player.available():
            self.box.say("На этом компьютере нечем проиграть звук")
            return
        self.token += 1
        token, loader = self.token, self.loader
        path, a, b, fade = self.path, self.line.a, self.line.b, self.mode.key() == "fade"
        if not self.temp:
            self.temp = tempfile.TemporaryDirectory(prefix="lovi-listen-")
        target = os.path.join(self.temp.name, f"{token}.wav")
        self.span_played = (a, b)
        self.listen.setText("■  Готовлю…")

        def load():
            try:
                toolwork.preview(path, a, b, target, fade)
                loader.sound.emit(token, target, "")
            except Exception as problem:
                loader.sound.emit(token, "", str(problem))

        threading.Thread(target=load, daemon=True).start()

    def on_sound(self, token, path, error):
        if token != self.token or not self.playing():
            return
        if error:
            self.hush()
            self.box.say(error[:1].upper() + error[1:])
            return
        self.player.play(path)
        self.started = time.monotonic()
        self.listen.setText("■  Стоп")
        self.ticker.start(30)

    def tick_play(self):
        a, b = self.span_played
        now = a + time.monotonic() - self.started
        if now >= b:
            self.hush()
            return
        self.line.head = now
        self.line.update()

    def hush(self):
        if not self.playing():
            return
        self.token += 1
        self.ticker.stop()
        self.player.stop()
        self.listen.setText("▶  Прослушать")
        self.line.head = None
        self.line.update()

    def moved(self, end):
        self.hush()
        super().moved(end)

    def forget(self):
        self.hush()
        super().forget()

    def lock(self, on):
        if on:
            self.hush()
        super().lock(on)

    def hideEvent(self, event):
        self.hush()
        super().hideEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Space and self.loaded():
            self.toggle_play()
            return
        super().keyPressEvent(event)

    def options(self):
        return False, self.mode.key() == "fade"

    def status(self):
        if not self.loaded():
            return "Рингтон, припев, кусок интервью"
        return f"{os.path.basename(self.path)} · стрелки двигают границу по 0,1 с"

    def layout_body(self, area):
        tall = min(area.height() - 56, 230)
        top = area.top() + max((area.height() - tall - 48) // 2, 0)
        self.line.setGeometry(area.left(), top, area.width(), tall)
        self.place_row(top + tall + 14, area)


# --- удаление фона ----------------------------------------------------------------
class Cutout(Page):
    key, title, empty = "cutout", "Удалить фон", "Брось сюда фото"
    SIDE_VIEW = 1100  # до какого размера уменьшать для показа

    def __init__(self, box):
        super().__init__(box)
        self.paths, self.index = [], 0
        self.masks = {}  # исходник → маска нейросети: с ней фон и края меняются сразу
        self.small = None  # (исходник, уменьшенная картинка)
        self.view = Compare(self)
        self.prev = button("‹", "round", lambda: self.show_at(self.index - 1))
        self.next = button("›", "round", lambda: self.show_at(self.index + 1))
        for item, name in ((self.prev, "Предыдущее фото"), (self.next, "Следующее фото")):
            item.setParent(self)
            item.setAccessibleName(name)
        self.backs = Swatches(self)
        self.backs.changed.connect(
            lambda _: self.relook(self.backs.KEYS[self.backs.index] == "color"))
        self.backs.asked.connect(self.ask)
        self.edge = Dial("Край", -4, 4, self)
        self.edge.setToolTip("Минус поджимает край и убирает кайму, плюс расширяет")
        self.soft = Dial("Мягкость", -5, 5, self)
        self.soft.setToolTip("Минус делает край жёстче, плюс мягче")
        for dial in (self.edge, self.soft):
            dial.changed.connect(lambda _: self.relook())
        self.clean = button("Без каймы", "chipon", self.toggle_clean)
        self.clean.setParent(self)
        self.clean.setFixedSize(100, 32)
        self.clean.setToolTip("Убирает с края цвет старого фона")
        self.cleaning = True
        self.palette_ = Palette(self)
        self.palette_.picked.connect(self.color_picked)
        self.build_brush()
        self.later = QTimer(self)  # пока тянут ползунок, не пересчитываем на каждый пиксель
        self.later.setSingleShot(True)
        self.later.timeout.connect(lambda: self.show_at(self.index))
        self.refresh()

    def loaded(self):
        return bool(self.paths)

    def build_brush(self):
        self.brushing, self.visit = False, 0
        self.edits = {}     # исходник → правки кистью
        self.clickers = {}  # исходник → разобранная картинка для ИИ-кисти
        self.thinking = ""  # что сейчас делает ИИ-кисть
        self.canvas = Canvas(self)
        self.canvas.edited.connect(self.brushed)
        self.canvas.clicked.connect(self.ai_click)
        self.brush_btn = button("✎  Кисть", "acc", self.open_brush)
        self.brush_btn.setParent(self)
        self.brush_btn.setFixedSize(104, 30)
        self.brush_btn.setToolTip("Подправить вручную: стереть или вернуть")
        self.kind = Segmented((("plain", "Простая"), ("smart", "Умная"), ("ai", "ИИ")), "smart",
                              74, 32, True)
        self.kind.changed.connect(lambda _: self.tune_brush())
        self.action_ = Segmented((("erase", "Стереть"), ("keep", "Вернуть")), "erase", 78, 32, True)
        self.action_.changed.connect(lambda _: self.tune_brush())
        self.thick = Dial("Размер", 1, 100, self, 35, 120)
        self.feather = Dial("Мягкость", 0, 10, self, 3, 120)
        self.grip = Dial("Захват", 1, 10, self, 5, 120)
        for item in (self.kind, self.action_):
            item.setParent(self)
        for dial in (self.thick, self.feather, self.grip):
            dial.changed.connect(lambda _: self.apply_brush())
        self.action_.setToolTip("Клавиша X")
        self.undo_btn = button("↶  Отменить", "soft", self.canvas.undo)
        self.wipe_btn = button("Сбросить кисть", "soft", self.canvas.clear)
        for item in (self.undo_btn, self.wipe_btn):
            item.setParent(self)
            item.setFixedSize(126, 32)
        self.undo_btn.setToolTip("Ctrl+Z")
        for keys, slot in ((QKeySequence.Undo, self.canvas.undo),
                           (QKeySequence("["), lambda: self.thick.set(self.thick.value - 5)),
                           (QKeySequence("]"), lambda: self.thick.set(self.thick.value + 5)),
                           (QKeySequence("X"), self.flip_action)):
            QShortcut(QKeySequence(keys), self, context=Qt.WidgetWithChildrenShortcut,
                      activated=lambda slot=slot: self.brushing and slot())
        self.thought = Thought(self)
        self.thought.step.connect(self.on_thought)
        self.thought.ready.connect(self.on_clicker)
        self.tune_brush()

    def brush_parts(self):
        dial = {"plain": [self.thick, self.feather], "smart": [self.thick, self.grip]}.get(
            self.kind.key(), [])
        return [self.kind, self.action_, *dial]

    def apply_brush(self):
        c = self.canvas
        c.mode, c.erase = self.kind.key(), self.action_.key() == "erase"
        c.size_, c.soft, c.grip = self.thick.value, self.feather.value, self.grip.value
        c.update()

    def tune_brush(self):
        self.apply_brush()
        if self.brushing:
            self.refresh()
            if self.canvas.mode == "ai":
                self.wake_ai()

    def flip_action(self):
        self.action_.select("keep" if self.action_.key() == "erase" else "erase")

    def open_brush(self):
        path = self.paths[self.index]
        if self.work.running or path not in self.masks:
            return
        try:
            image = toolwork.load_picture(path, brush.SIDE)[0]
            edits = self.edits.get(path)
            if edits is None or edits.size != image.size:
                edits = self.edits[path] = brush.Edits(*image.size)
            self.canvas.load(image, self.masks[path], edits, self.look())
        except Exception as problem:
            self.box.say(str(problem).capitalize())
            return
        self.brushing, self.shot = True, image
        self.palette_.hide()
        self.refresh()
        self.canvas.setFocus()
        if self.kind.key() == "ai":
            self.wake_ai()

    def close_brush(self):
        if not self.brushing:
            return
        self.canvas.unload()
        self.brushing, self.thinking = False, ""
        self.canvas.busy = False
        self.visit += 1
        self.refresh()
        self.show_at(self.index)
        self.setFocus()

    def brushed(self):
        self.outputs, self.error = [], ""
        self.refresh()

    def wake_ai(self):
        """Первый раз качает нейросеть, на каждое фото один раз разбирает картинку."""
        path = self.paths[self.index]
        if path in self.clickers or self.thinking:
            return
        self.visit += 1
        visit, thought, image = self.visit, self.thought, self.shot
        self.thinking = "Готовлю ИИ-кисть…"
        self.canvas.busy = True
        self.refresh()
        stale = lambda: visit != self.visit

        def think():
            try:
                if not brush.ready():
                    brush.fetch(lambda v: thought.step.emit(
                        visit, f"Качаю нейросеть кисти {v * 100:.0f}% (45 МБ, один раз)"), stale)
                thought.step.emit(visit, "Разбираю фото для ИИ-кисти…")
                thought.ready.emit(visit, path, brush.Clicker(image), "")
            except toolwork.Cancelled:
                pass
            except Exception as problem:
                thought.ready.emit(visit, path, None, str(problem))

        threading.Thread(target=think, daemon=True).start()

    def on_thought(self, visit, text):
        if visit == self.visit:
            self.thinking = text
            self.update()

    def on_clicker(self, visit, path, clicker, error):
        if visit != self.visit:
            return
        self.thinking = ""
        self.canvas.busy = False
        if clicker is None:
            self.box.say(error[:1].upper() + error[1:])
            self.kind.select("smart")
        else:
            self.clickers = {path: clicker}
        self.refresh()

    def ai_click(self, x, y):
        clicker = self.clickers.get(self.paths[self.index])
        if clicker is None:
            self.wake_ai()
            return
        try:
            box = brush.click(self.canvas.edits, clicker, x, y, self.canvas.erase)
        except Exception as problem:
            self.box.say("ИИ-кисть не справилась: " + str(problem)[:80])
            return
        if box:
            self.canvas.refresh(box)
            self.brushed()

    def parts(self):
        many = [self.prev, self.next] if len(self.paths) > 1 else []
        for item in (self.prev, self.next):
            item.setVisible(False)
        return [self.view, *many]

    def controls(self):
        if self.brushing:
            return self.brush_parts()
        return [self.backs, self.edge, self.soft, self.clean]

    def refresh(self):
        # чужой набор прячем, а нужный не трогаем: спрятанный ползунок отпустил бы мышь
        wanted = self.controls()
        for item in (self.backs, self.edge, self.soft, self.clean, self.kind, self.action_,
                     self.thick, self.feather, self.grip):
            if item not in wanted:
                item.setVisible(False)
        super().refresh()
        for item in (self.edge, self.soft, self.clean):
            item.setEnabled(bool(self.masks) and not self.work.running)
        if not self.loaded():
            self.palette_.hide()
        on = self.brushing
        self.canvas.setVisible(on)
        for item in (self.undo_btn, self.wipe_btn):
            item.setVisible(on)
        has = bool(self.paths) and self.paths[self.index] in self.masks
        self.brush_btn.setVisible(has and not on and not self.work.running)
        if on:
            for item in (self.view, self.prev, self.next, self.dest, self.another):
                item.hide()
            self.go_btn.setEnabled(True)
            self.go_btn.set_state("ready", "Готово")
        self.arrange()

    def arrange(self):
        super().arrange()
        self.brush_btn.move(self.another.x() - self.brush_btn.width() - 8, TOP + 8)
        bottom = self.height() - BOTTOM - 56
        self.undo_btn.move(SIDE, bottom + 12)
        self.wipe_btn.move(SIDE + 134, bottom + 12)

    def press(self):
        if self.brushing:
            self.close_brush()
            return
        super().press()

    def escape(self):
        if self.palette_.isVisible():
            self.palette_.hide()
        elif self.brushing:
            self.close_brush()
        else:
            return False
        return True

    def add(self, paths):
        self.close_brush()
        if self.outputs:  # прошлая пачка готова: начинаем новую
            self.forget()
        fresh = [p for p in paths if p not in self.paths]
        first = not self.paths
        self.paths += fresh
        self.outputs, self.error = [], ""
        self.show_at(0 if first else self.index)
        self.refresh()

    def toggle_clean(self):
        self.cleaning = not self.cleaning
        restyle(self.clean, "chipon" if self.cleaning else "chip")
        self.relook()

    def ask(self, what):
        if what == "color":
            if self.palette_.isVisible():
                self.palette_.hide()
                return
            self.palette_.open(self.backs.custom)
            self.arrange()
            return
        self.palette_.hide()
        mask = " ".join("*" + e for e in PHOTO)
        path, _ = QFileDialog.getOpenFileName(self.window(), "Картинка для фона",
                                              self.box.host.settings.get("folder", ""),
                                              f"Картинки ({mask})")
        if path:
            self.set_picture(path)

    def set_picture(self, path):
        if pil_pixmap(path, 64).isNull():
            self.box.say("Не получается открыть эту картинку")
            return
        self.backs.picture = path
        self.backs.choose(self.backs.KEYS.index("image"))

    def color_picked(self, color):
        self.backs.custom = color
        self.backs.choose(self.backs.KEYS.index("color"))

    def relook(self, keep_palette=False):
        """Поменяли фон или край: показываем сразу, сохранить нужно заново."""
        if not keep_palette:
            self.palette_.hide()
        self.fresh()
        self.later.start(40)

    def look(self):
        return {"back": self.backs.value(), "edge": self.edge.value, "soft": self.soft.value,
                "clean": self.cleaning}

    def show_at(self, index, reveal=False):
        if not self.paths:
            return
        self.index = index % len(self.paths)
        path = self.paths[self.index]
        try:
            if not self.small or self.small[0] != path:
                self.small = (path, toolwork.load_picture(path, self.SIDE_VIEW)[0])
            image = self.small[1]
            after = None
            if path in self.masks:
                after = qpixmap(toolwork.compose(image, self.masks[path], **self.look(),
                                                 edits=self.edits.get(path)))
        except Exception as problem:
            self.view.show_pair(None)
            self.box.say(str(problem).capitalize())
            return
        self.view.show_pair(qpixmap(image), after, reveal)
        self.update()

    def status(self):
        if self.brushing:
            if self.thinking:
                return self.thinking
            if self.kind.key() == "ai":
                return "Нажми на предмет: уберу или верну целиком · колесо приближает"
            how = "Берёт похожий цвет" if self.kind.key() == "smart" else "Красит всё под собой"
            return f"{how} · колесо: зум · правая кнопка: двигать"
        if not self.loaded():
            return toolwork.unsupported() or (
                "Считается на этом компьютере · нейросеть IS-Net (Apache 2.0)")
        name = os.path.basename(self.paths[self.index])
        count = f" · {self.index + 1} из {len(self.paths)}" if len(self.paths) > 1 else ""
        if not self.masks and not toolwork.model_ready():
            return f"{name}{count} · в первый раз скачаю нейросеть, 179 МБ"
        return name + count

    def action(self):
        many = f" · фото: {len(self.paths)}" if len(self.paths) > 1 else ""
        if all(p in self.masks for p in self.paths):
            return "Сохранить изменения" + many, True
        return "Убрать фон" + many, True

    def job(self):
        reason = toolwork.unsupported()
        if reason:
            raise toolwork.Failed(reason)
        paths, look = list(self.paths), self.look()
        folders = [self.folder(p) for p in paths]
        masks, edits = self.masks, dict(self.edits)
        self.palette_.hide()

        def work(progress, cancelled):
            word = "Сохраняю"
            if any(p not in masks for p in paths):
                toolwork.fetch_model(lambda v: progress(v, "Качаю нейросеть"), cancelled)
                word = "Убираю фон"
            progress(0, word)
            made, problems = [], []
            for i, (path, folder) in enumerate(zip(paths, folders)):
                if cancelled():
                    break
                try:
                    made.append(toolwork.cutout(path, folder, cancelled=cancelled, masks=masks,
                                                edits=edits.get(path), **look))
                except toolwork.Failed as problem:
                    problems.append(str(problem))
                progress((i + 1) / len(paths), word)
            if not made:
                if cancelled():
                    raise toolwork.Cancelled()
                raise toolwork.Failed(problems[0])
            return made

        return work

    def on_progress(self, share, caption):
        super().on_progress(share, caption)
        if self.paths and self.paths[self.index] in self.masks and self.view.after is None:
            self.show_at(self.index, True)

    def done(self):
        if self.paths[self.index] not in self.masks:
            self.index = self.paths.index(next(iter(self.masks)))
        if self.view.after is None:
            self.show_at(self.index, True)

    def lock(self, on):
        for item in self.controls():
            item.setEnabled(not on)

    def forget(self):
        self.close_brush()
        self.paths, self.index, self.masks, self.small = [], 0, {}, None
        self.edits, self.clickers = {}, {}
        self.palette_.hide()
        self.view.show_pair(None)

    def layout_body(self, area):
        many = len(self.paths) > 1
        inset = 42 if many else 0
        self.view.setGeometry(area.adjusted(inset, 0, -inset, 0))
        self.canvas.setGeometry(area)
        middle = area.center().y() - 15
        self.prev.setGeometry(area.left(), middle, 30, 30)
        self.next.setGeometry(area.right() - 29, middle, 30, 30)
        self.palette_.move(area.left() + 40, area.bottom() - self.palette_.height())
        self.palette_.raise_()


PAGES = {"cutout": Cutout, "video": VideoTrim, "audio": AudioTrim, "split": Split, "join": Join,
         "order": Order}


# --- витрина ------------------------------------------------------------------------
class Toolbox(QWidget):
    busy = Signal()

    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.pages, self.page = {}, None
        self.waiting = []  # файлы брошены на витрину: ждём, какой инструмент выбрать
        self.message = ""
        self.setAccessibleName("Инструменты")
        self.setFocusPolicy(Qt.ClickFocus)
        self.cards = []
        for key, name, note, _ in TOOLS:
            card = Card(key, name, note, self)
            card.clicked.connect(lambda _=False, key=key: self.open(key))
            self.cards.append(card)
        self.quiet = QTimer(self)
        self.quiet.setSingleShot(True)
        self.quiet.timeout.connect(lambda: self.say(""))
        self.hide()

    # --- переходы ---
    def screen(self, key):
        if key not in self.pages:
            self.pages[key] = PAGES[key](self)
        return self.pages[key]

    def open(self, key):
        page = self.screen(key)
        files = [p for p in self.waiting if suits(key, p)]
        self.waiting = []
        self.page = page
        for card in self.cards:
            card.hide()
        page.setGeometry(self.rect())
        page.show()
        page.refresh()
        page.setFocus()  # иначе фокус уходит на остров и обводит его рамкой
        self.slide(page, 36)
        if files:
            page.add(files)
        self.update()

    def back(self):
        if self.page:
            self.page.hide()
            self.page = None
        self.waiting, self.message = [], ""
        for card in self.cards:
            card.dim = False
            card.show()
        self.arrange()
        self.setFocus()
        self.update()

    def slide(self, item, far):
        animate(item, float(far), 0.0, 320, lambda v: item.move(int(v), 0))

    def take(self, paths):
        """Файлы бросили в раздел или выбрали в окне."""
        paths = [p for p in paths if os.path.isfile(p)]
        if self.page:
            fit = [p for p in paths if suits(self.page.key, p)]
            if fit:
                if not self.page.work.running:
                    self.page.add(fit)
                else:
                    self.say("Дождись, пока закончу")
                return
        keys = [t[0] for t in TOOLS if any(suits(t[0], p) for p in paths)]
        if not keys:
            self.say("Эти файлы мне не подходят: нужны фото, видео, звук или PDF")
            return
        pdfs = sum(suits("split", p) for p in paths)
        if pdfs > 1:
            keys = ["join"]
        self.back()
        self.waiting = paths
        if len(keys) == 1:
            self.open(keys[0])
            return
        for card in self.cards:
            card.dim = card.key not in keys
            card.update()
        self.message = "Что сделать с этим файлом?"
        self.update()

    def say(self, text):
        self.message = text
        if text:
            if self.page:
                self.host.notice(text)
            else:
                self.quiet.start(5000)
        self.update()

    # --- работа ---
    def working(self):
        return [p for p in self.pages.values() if p.work.running]

    def status(self):
        parts = [p.work.share for p in self.working()]
        return parts

    def escape(self):
        """Esc внутри раздела: сначала закрывает кисть, потом сам инструмент."""
        if self.page and getattr(self.page, "escape", None) and self.page.escape():
            return
        self.back()

    def cancel(self):
        for page in self.working():
            page.work.cancel()

    def shutdown(self):
        """Программу закрывают: прервать и дать убрать черновики."""
        working = self.working()
        self.cancel()
        for page in working:
            if page.work.thread:
                page.work.thread.join(3)

    # --- вид ---
    def arrange(self):
        wide = min((self.width() - 2 * SIDE - 32) / 3, 262)
        high = min(max((self.height() - 168 - BOTTOM - 20) / 2, 130), 176)
        left = (self.width() - 3 * wide - 32) / 2
        top = 160 + max((self.height() - 160 - BOTTOM - 2 * high - 14) / 2, 0)
        for i, card in enumerate(self.cards):
            card.setGeometry(int(left + (i % 3) * (wide + 16)), int(top + (i // 3) * (high + 14)),
                             int(wide), int(high))

    def resizeEvent(self, _):
        self.arrange()
        for page in self.pages.values():
            page.setGeometry(self.rect())

    def showEvent(self, _):
        if not self.page:
            self.arrange()
            for i, card in enumerate(self.cards):  # карточки всплывают по очереди
                home = card.pos()
                card.move(home.x(), home.y() + 40 + i * 12)
                animate(card, float(40 + i * 12), 0.0, 520 + i * 40,
                        lambda v, c=card, h=home: c.move(h.x(), h.y() + int(v)))

    def paintEvent(self, _):
        p = painter(self)
        radius = 0 if self.window().isMaximized() else WINDOW["radius"]
        p.fillPath(window_shape(self.rect(), radius), QColor(T["bg"]))
        if self.page:
            return
        p.setFont(heading(27))
        p.setPen(QColor(T["fg"]))
        wide = p.fontMetrics().horizontalAdvance("Инструменты")
        left = (self.width() - wide - 58) / 2  # заголовок и пометка вместе по центру
        p.drawText(QRectF(left, 72, wide + 4, 40), Qt.AlignLeft | Qt.AlignVCenter, "Инструменты")
        beta(p, left + wide + 10, 93)
        p.setFont(font(14, False))
        p.setPen(QColor(T["ac" if self.message else "mu"]))
        p.drawText(QRectF(0, 114, self.width(), 24), Qt.AlignCenter,
                   self.message or "Выбери, что нужно, или брось сюда файл")
