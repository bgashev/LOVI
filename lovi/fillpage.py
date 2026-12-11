"""«Заливка» в LOVI Фото: закрась кистью или обведи рамкой, нейросеть заменит это по смыслу."""
import os

from PIL import Image
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QLineEdit, QWidget

from . import fillgen, stats, toolwork
from .compare import qimage
from . import cutoutparts, voiceparts
from .cutoutparts import Key, Soft
from .expandpage import MODEL
from .glide import Glide
from .shutterpage import ShutterPage
from .toolparts import painter
from .upscale import save
from .upscaleparts import ModelRow
from .voiceparts import Icons, Segments, fill
from .widgets import T

cutoutparts.ICONS.setdefault("f_brush", cutoutparts.ICONS["brush"])   # значок кисти на плашке размера
voiceparts.EXTRA.setdefault("cut:f_brush", cutoutparts._sign)

WORK = 1600          # маска хранится не крупнее: fillgen сам растянет её до размера фото
UNDO = 12


class Brush(QWidget):
    """Фото с закрашиваемой маской: кисть или рамка."""

    changed = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.before = self.after = self.mask = self.tint = None
        self.tool, self.size, self.sweep = "brush", 40, None
        self.stack, self.last, self.start, self.now = [], None, None, None
        self.zoomed = 1.0
        self.setMouseTracking(True)
        self.setCursor(Qt.CrossCursor)

    # --- то же, что умеет шторка ---
    def set_images(self, before, after=None):
        fresh = before is None or self.before is None or before.size() != self.before.size() \
            or before.cacheKey() != self.before.cacheKey()
        self.before, self.after = before, after
        if before is None or fresh:
            self.reset_mask()
        self.update()

    def set_sweep(self, share):
        self.sweep = share
        self.update()

    def zoom(self, factor):
        self.zoomed = max(.4, min(3.0, self.zoomed * factor))
        self.update()

    def fit(self):
        self.zoomed = 1.0
        self.update()

    def visible_part(self):
        return 0, 0, 1, 1

    # --- маска ---
    def reset_mask(self):
        self.stack, self.tint = [], None
        if self.before is None:
            self.mask = None
            return
        k = min(1.0, WORK / max(self.before.width(), self.before.height()))
        self.mask = QImage(max(1, round(self.before.width() * k)), max(1, round(self.before.height() * k)),
                           QImage.Format_Grayscale8)
        self.mask.fill(0)

    def has_mask(self):
        return self.mask is not None and any(self.mask.constBits().tobytes())

    def clear(self):
        if self.mask is not None:
            self.stack.append(self.mask.copy())
            self.mask.fill(0)
            self.tint = None
            self.update()
            self.changed.emit()

    def undo(self):
        if self.stack:
            self.mask = self.stack.pop()
            self.tint = None
            self.update()
            self.changed.emit()

    def pil_mask(self):
        m = self.mask
        return Image.frombuffer("L", (m.width(), m.height()), m.constBits().tobytes(), "raw", "L",
                                m.bytesPerLine(), 1)

    def showing_result(self):
        return self.after is not None

    # --- геометрия ---
    def place(self):
        if self.before is None:
            return QRectF()
        k = min((self.width() - 60) / self.before.width(), (self.height() - 100) / self.before.height(), 4.0)
        k *= self.zoomed
        box = QRectF(0, 0, self.before.width() * k, self.before.height() * k)
        box.moveCenter(QPointF(self.width() / 2, self.height() / 2 - 14))
        return box

    def to_mask(self, point):
        box = self.place()
        return QPointF((point.x() - box.x()) / box.width() * self.mask.width(),
                       (point.y() - box.y()) / box.height() * self.mask.height())

    def radius(self):
        box = self.place()
        return self.size / 2 / box.width() * self.mask.width()

    # --- события ---
    def mousePressEvent(self, event):
        if self.before is None or event.button() != Qt.LeftButton:
            return
        if self.showing_result():
            self.after = None
            self.update()
            return self.changed.emit()
        self.stack = (self.stack + [self.mask.copy()])[-UNDO:]
        self.start = self.now = event.position()
        self.last = self.to_mask(self.start)
        if self.tool == "brush":
            self.dab(self.last, self.last)

    def mouseMoveEvent(self, event):
        self.now = event.position()
        if self.start is None:
            return self.update()
        if self.tool == "brush":
            at = self.to_mask(self.now)
            self.dab(self.last, at)
            self.last = at
        else:
            self.update()

    def mouseReleaseEvent(self, event):
        if self.start is None:
            return
        if self.tool == "rect":
            a, b = self.to_mask(self.start), self.to_mask(event.position())
            q = QPainter(self.mask)
            q.fillRect(QRectF(a, b).normalized(), QColor(255, 255, 255))
            q.end()
            self.tint = None
        self.start = None
        self.update()
        self.changed.emit()

    def dab(self, a, b):
        q = QPainter(self.mask)
        q.setRenderHint(QPainter.Antialiasing)
        q.setPen(QPen(QColor(255, 255, 255), self.radius() * 2, Qt.SolidLine, Qt.RoundCap))
        q.drawLine(a, b)
        q.end()
        self.tint = None
        self.update()

    # --- рисование ---
    def tinted(self):
        if self.tint is None:
            coral = QColor(T["ac"])
            image = QImage(self.mask.size(), QImage.Format_ARGB32_Premultiplied)
            image.fill(coral)
            image.setAlphaChannel(self.mask.convertToFormat(QImage.Format_Grayscale8).copy())
            q = QPainter(image)
            q.setCompositionMode(QPainter.CompositionMode_DestinationIn)
            q.fillRect(image.rect(), QColor(0, 0, 0, 150))
            q.end()
            self.tint = image
        return self.tint

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 22, 22)
        if self.before is None:
            return
        box = self.place()
        p.save()
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(self.rect()), 22, 22)
        p.setClipPath(clip)
        p.drawImage(box, self.after if self.showing_result() else self.before)
        if not self.showing_result() and self.mask is not None:
            p.drawImage(box, self.tinted())
            if self.start is not None and self.tool == "rect":
                p.setPen(QPen(QColor(T["ac"]), 2, Qt.DashLine))
                p.setBrush(Qt.NoBrush)
                p.drawRect(QRectF(self.start, self.now).normalized())
            elif self.tool == "brush" and self.now is not None and self.underMouse():
                p.setPen(QPen(QColor(255, 255, 255, 230), 1.5))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(self.now, self.size / 2, self.size / 2)
        p.restore()

    def leaveEvent(self, _):
        self.now = None
        self.update()


class FillPage(ShutterPage):
    key, title, empty = "fill", "LOVI Фото", "Картинки"
    invite_text = ("Заменим кусок фото", "Перетащи сюда фото",
                   "Закрась ненужное или обведи рамкой: нейросеть заменит это на этом компьютере")
    TASKS = (("remove", "Убрать"), ("bg", "Фон"), ("own", "Свой текст"))

    def __init__(self, box):
        super().__init__(box)
        self.task, self.tool = "remove", "brush"
        self.dress()
        self.sync()
        self.show_state()

    def extra_key(self):
        return ("eye", "Показать готовое", self.show_done)

    def dress(self):
        super().dress()
        old = self.view
        self.view = Brush(self)
        self.view.changed.connect(self.moved)
        old.hide()
        old.deleteLater()
        self.zoom_btns[0].hide()
        self.tools = Icons((("brush", "brush", "Кисть: закрашивай нужное"),
                           ("rect", "marquee", "Рамка: обведи прямоугольник")), "brush")
        self.tools.setParent(self)
        self.tools.changed.connect(self.set_tool)
        self.undo_btn = Key("undo", "Отменить", self)
        self.undo_btn.clicked.connect(lambda _=False: self.view.undo())
        self.sizer = Glide("cut:f_brush", "Размер кисти", 8, 160, 40, 40, lambda v: f"{round(v)}")
        self.sizer.setParent(self)
        self.sizer.changed.connect(self.set_size)
        self.tasks = Segments(list(self.TASKS), self.task, 88, 34)
        self.tasks.setParent(self)
        self.tasks.changed.connect(self.set_task)
        self.words = QLineEdit(self)
        self.words.setPlaceholderText("Что нарисовать на этом месте")
        self.words.setFixedHeight(46)
        self.words.setMaxLength(300)
        self.card = ModelRow(MODEL, "FLUX.2 klein", "та же, что в «Расширить»", self)
        self.card.setChecked(True)
        self.reset_btn = Soft("reset", "Снять выделение", self)
        self.reset_btn.clicked.connect(lambda _=False: self.view.clear())
        self.controls_list = [self.tools, self.undo_btn, self.sizer, self.tasks, self.words,
                              self.card, self.reset_btn]

    def retheme(self):
        self.words.setStyleSheet(
            f"QLineEdit{{background:{fill().name()};border:0;border-radius:23px;padding:0 16px;"
            f"color:{T['fg']};font-size:12px}}")
        self.sync()

    def set_tool(self, key):
        self.tool = self.view.tool = key
        self.arrange()

    def set_size(self, value):
        self.view.size = round(value)
        self.view.update()

    def set_task(self, key):
        self.task = key
        self.arrange()
        self.sync()

    def moved(self):
        self.sync()
        self.update()

    def sync(self):
        if not hasattr(self, "card"):
            return
        if not self.words.styleSheet():
            self.retheme()
            return
        store = self.store()
        chosen = fillgen.choose(store, MODEL)
        self.card.mark = "✓ готова" if chosen and chosen["key"] == MODEL else "5,3 ГБ"
        self.card.update()
        if self.work.running:
            return
        painted = self.view.mask is not None and self.view.has_mask()
        self.reset_btn.setVisible(bool(self.items) and painted)
        word = {"remove": "Убрать", "bg": "Залить фоном", "own": "Нарисовать"}[self.task]
        self.run_btn.set_state("ready", word if painted else "Закрась то, что менять")
        self.run_btn.setEnabled(painted)

    def store(self):
        from .llm import store as model_store
        return model_store.Store(self.box.host.settings.get("llm_folder") or None)

    def show_state(self):
        super().show_state()
        if hasattr(self, "card"):
            self.zoom_btns[0].hide()
            self.sync()

    def show_item(self, item):
        before = qimage(self.read(item["path"]))
        after = None
        if item["out"] and os.path.exists(item["out"]):
            after = qimage(toolwork.load_picture(item["out"], 0)[0])
        self.view.set_images(before, after)

    def changed(self):
        if hasattr(self, "card"):
            self.sync()
        self.update()

    # --- расстановка ---
    def place_controls(self, px, top, pw):
        self.tools_title = top
        self.tools.move(px, top + 22)
        self.undo_btn.move(px + pw - self.undo_btn.width(), top + 22)
        top += 22 + 34 + 8
        self.sizer.setVisible(bool(self.items) and self.tool == "brush")
        if self.tool == "brush":
            self.sizer.setGeometry(px, top, pw, 62)
            top += 62 + 4
        self.task_title = top + 4
        self.tasks.move(px + (pw - self.tasks.width()) // 2, top + 26)
        top += 26 + 34 + 8
        own = self.task == "own"
        self.words.setVisible(bool(self.items) and own)
        if own:
            self.words_title = top + 4
            self.words.setGeometry(px, top + 26, pw, 46)
            top += 26 + 46 + 8
        self.model_title = top + 6
        self.card.setGeometry(px, top + 26, pw, 50)
        top += 26 + 50 + 8
        self.reset_btn.setGeometry(px, top + 6, pw, 40)

    def paint_extra(self, p):
        self.heading_line(p, self.tools_title, "ВЫДЕЛИТЬ")
        self.heading_line(p, self.task_title, "ЗАДАЧА")
        if self.task == "own":
            self.heading_line(p, self.words_title, "ЧТО НАРИСОВАТЬ")
        self.heading_line(p, self.model_title, "НЕЙРОСЕТЬ")

    # --- работа ---
    def prompt(self):
        if self.task == "remove":
            return fillgen.BACKGROUND
        if self.task == "own":
            return self.words.text().strip() or fillgen.CONTINUE
        return fillgen.CONTINUE

    def run(self):
        from .llm import media
        item = self.item()
        if self.work.running or not item or self.view.showing_result() or not self.view.has_mask():
            return
        problem = media.engine_problem()
        if problem:
            self.note = "Здесь не получится: " + problem
            return self.update()
        mask, words, path = self.view.pil_mask(), self.prompt(), item["path"]
        store = self.store()

        def job(progress, cancelled):
            progress(0.0, "Готовлю нейросеть")
            chosen = fillgen.choose(store, MODEL)
            if not chosen or chosen["key"] != MODEL:
                store.download(MODEL, lambda s, *_: progress(s * .3, "Скачиваю модель"), cancelled)
            model = fillgen.choose(store, MODEL)
            if model is None:
                raise toolwork.Failed("модель не скачалась")
            made = fillgen.fill(store, model, self.read(path), mask, words,
                                lambda s, cap="Заливаю": progress(.3 + s * .7, cap), cancelled)
            ext = os.path.splitext(path)[1].lower().lstrip(".")
            ext = ext if ext in ("jpg", "jpeg", "png", "webp") else "png"
            target = self.out_path(path, "заливка", ext)
            save(made, target)
            return ("run", target)

        self.start_job(job, "Готовлюсь")

    def finished_job(self, result, error, stopped):
        if error:
            stats.track("tool.fail")
        if not result:
            return
        item = self.item()
        if item:
            item["out"], item["state"] = result[1], "done"
            stats.track("tool.fill")
            self.note = "Готово. Нажми на картинку, чтобы закрасить ещё"
            self.pick(self.current)
