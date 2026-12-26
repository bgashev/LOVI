"""Режим «Стереть объект» внутри фоторедактора: кисть по предмету — нейросеть дорисует фон."""
import os

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen

from . import stats, toolwork
from .compare import CompareView, qimage
from .neural import erasenet, inpaint
from .studio import FullPage, card, text
from .toolparts import painter
from .widgets import T, button, restyle

PANEL = 300
SIZES = (8, 14, 22, 32, 46, 66, 92, 130, 180)  # толщина кисти в точках экрана
MASK_SIDE = 2400  # выделение рисуется не крупнее этого: точнее нейросети не нужно


class MaskView(CompareView):
    """Просмотр с кистью: красным — то, что сотрётся. Правой кнопкой двигают картинку."""
    painted = Signal()

    def colour(self):
        """Цвет кисти; карточка в чате берёт акцент программы."""
        return QColor(255, 40, 40)

    def backdrop(self, p):
        card(p, self.rect(), 22)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.mask, self.strokes = None, []
        self.brush, self.rubber, self.original = SIZES[3], False, None
        self.stroke, self.pointer, self.busy = None, None, False
        self.setCursor(Qt.CrossCursor)
        self.setAccessibleName("Фото и кисть выделения")

    def open(self, picture):
        self.set_images(qimage(picture))
        scale = min(1.0, MASK_SIDE / max(picture.size))
        self.mask = QImage(max(1, round(picture.width * scale)),
                           max(1, round(picture.height * scale)), QImage.Format_ARGB32_Premultiplied)
        self.forget_strokes()

    def forget_strokes(self):
        self.strokes, self.stroke = [], None
        if self.mask is not None:
            self.mask.fill(0)
        self.painted.emit()
        self.update()

    def undo_stroke(self):
        if not self.strokes:
            return False
        self.strokes.pop()
        self.mask.fill(0)
        for path, width, rubber in self.strokes:
            self.ink(path, width, rubber)
        self.painted.emit()
        self.update()
        return True

    def selected(self):
        return bool(self.strokes) and any(not rubber for _, _, rubber in self.strokes)

    def selection(self, size):
        """Маска PIL L нужного размера (белое — стереть)."""
        from PIL import Image
        alpha = self.mask.convertToFormat(QImage.Format_Alpha8)
        raw = bytes(alpha.constBits())
        picture = Image.frombytes("L", (alpha.width(), alpha.height()), raw, "raw", "L",
                                  alpha.bytesPerLine())
        return picture.resize(size, Image.BILINEAR)

    def spot(self, point):
        box = self.target()
        return QPointF((point.x() - box.x()) / box.width() * self.mask.width(),
                       (point.y() - box.y()) / box.height() * self.mask.height())

    def ink(self, path, width, rubber):
        p = QPainter(self.mask)
        p.setRenderHint(QPainter.Antialiasing)
        if rubber:
            p.setCompositionMode(QPainter.CompositionMode_Clear)
        pen = QPen(self.colour(), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        if path.elementCount() == 1:
            first = path.elementAt(0)
            p.setPen(Qt.NoPen)
            p.setBrush(pen.color())
            p.drawEllipse(QPointF(first.x, first.y), width / 2, width / 2)
        else:
            p.setPen(pen)
            p.drawPath(path)
        p.end()

    def mousePressEvent(self, event):
        if self.before is None:
            return
        if event.button() == Qt.LeftButton and not self.busy:
            width = self.brush * self.mask.width() / self.target().width()
            path = QPainterPath(self.spot(event.position()))
            self.stroke = (path, width, self.rubber)
            self.ink(*self.stroke)
            self.update()
        elif event.button() in (Qt.RightButton, Qt.MiddleButton):
            self.drag, self.last = "pan", event.position()
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        self.pointer = event.position()
        if self.stroke:
            self.stroke[0].lineTo(self.spot(event.position()))
            self.ink(*self.stroke)
        elif self.drag == "pan":
            box = self.target()
            moved = event.position() - self.last
            self.last = event.position()
            self.scale = self.zoom_now()
            self.center -= QPointF(moved.x() / box.width(), moved.y() / box.height())
            self.clamp()
        self.update()

    def mouseReleaseEvent(self, _):
        if self.stroke:
            self.strokes.append(self.stroke)
            self.stroke = None
            self.painted.emit()
        self.drag = None
        self.setCursor(Qt.CrossCursor)

    def mouseDoubleClickEvent(self, event):
        self.mousePressEvent(event)

    def leaveEvent(self, _):
        self.pointer = None
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        self.backdrop(p)
        if self.before is None:
            return
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 21, 21)
        p.setClipPath(shape)
        box = self.target()
        p.setRenderHint(QPainter.SmoothPixmapTransform, self.zoom_now() < 3)
        if self.hold and self.original is not None:
            p.drawImage(box, self.original)
            self.tag(p, "ДО", True)
            return
        p.drawImage(box, self.before)
        p.setOpacity(.5)
        p.drawImage(box, self.mask)
        p.setOpacity(1)
        if self.pointer is not None and not self.busy:
            for color, width in ((QColor(0, 0, 0, 150), 3.0), (QColor(255, 255, 255, 235), 1.4)):
                p.setPen(QPen(color, width, Qt.DashLine if self.rubber else Qt.SolidLine))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(self.pointer, self.brush / 2, self.brush / 2)


class EraserPage(FullPage):
    key, title, empty = "eraser", "Стереть объект", ""
    want, least = (1120, 760), (880, 640)

    def __init__(self, box):
        super().__init__(box)
        self.path, self.history, self.current = "", [], None
        self.done = None  # кому отдать готовое
        self.note = ""
        self.view = MaskView(self)
        self.view.painted.connect(self.sync)
        self.paint_btn = button("● Кисть", "chipon", lambda: self.set_rubber(False))
        self.rubber_btn = button("○ Ластик", "chip", lambda: self.set_rubber(True))
        self.smaller = button("−", "chip", lambda: self.resize_brush(-1))
        self.bigger = button("+", "chip", lambda: self.resize_brush(1))
        self.undo_btn = button("↺ Отменить", "chip", self.undo)
        self.clear_btn = button("Снять выделение", "chip", self.view.forget_strokes)
        self.hold_btn = button("◐ Показать «до»", "chip")
        self.hold_btn.pressed.connect(lambda: self.hold(True))
        self.hold_btn.released.connect(lambda: self.hold(False))
        self.zoom_out = button("−", "soft", lambda: self.view.zoom(1 / 1.5))
        self.zoom_in = button("+", "soft", lambda: self.view.zoom(1.5))
        self.zoom_fit = button("⤢", "soft", self.view.fit)
        self.run_btn = button("Стереть выделенное", "go", self.run)
        self.stop_btn = button("Остановить", "soft", self.work.cancel)
        self.apply_btn = self.action_button("Готово ✓", self.accept, "go")
        for item in (self.paint_btn, self.rubber_btn, self.smaller, self.bigger, self.undo_btn,
                     self.clear_btn, self.hold_btn, self.zoom_out, self.zoom_in, self.zoom_fit,
                     self.run_btn, self.stop_btn):
            item.setParent(self)
        for item in (self.smaller, self.bigger, self.zoom_out, self.zoom_in, self.zoom_fit):
            item.setProperty("square", True)
            item.setStyleSheet("padding: 0;")
        self.panel = QRect()
        self.caption = ""
        self.back_btn.clicked.disconnect()
        self.back_btn.clicked.connect(lambda: self.leave(False))

    def start(self, path, done):
        """path — фото из редактора; done(путь или None) вызывается при уходе."""
        picture = toolwork.load_picture(path)[0]
        if picture.getchannel("A").getextrema()[0] == 255:
            picture = picture.convert("RGB")
        self.path, self.done = path, done
        self.history, self.current, self.note = [], picture, ""
        self.view.open(picture)
        self.view.original = self.view.before
        self.set_rubber(False)
        self.sync()

    def status(self):
        if self.note:
            return self.note
        return "Закрась лишнее и нажми «Стереть»"

    def loaded(self):
        return self.current is not None

    def take(self, paths):
        pass

    def set_rubber(self, on):
        self.view.rubber = on
        restyle(self.paint_btn, "chip" if on else "chipon")
        restyle(self.rubber_btn, "chipon" if on else "chip")
        self.view.update()

    def resize_brush(self, direction):
        i = SIZES.index(self.view.brush) + direction
        self.view.brush = SIZES[max(0, min(len(SIZES) - 1, i))]
        self.view.update()
        self.update()

    def hold(self, on):
        self.view.hold = on
        self.view.update()

    def undo(self):
        if self.work.running:
            return
        if self.view.undo_stroke():
            return
        if self.history:
            self.current = self.history.pop()
            self.show_current()

    def show_current(self):
        self.view.before = qimage(self.current)
        self.view.update()
        self.sync()

    def sync(self):
        if not hasattr(self, "run_btn"):
            return
        busy = self.work.running
        self.view.busy = busy
        self.run_btn.setVisible(not busy)
        self.stop_btn.setVisible(busy)
        self.run_btn.setEnabled(self.view.selected())
        self.undo_btn.setEnabled(not busy and bool(self.view.strokes or self.history))
        self.clear_btn.setEnabled(not busy and bool(self.view.strokes))
        self.hold_btn.setEnabled(bool(self.history))
        self.apply_btn.setEnabled(bool(self.history) and not busy)
        self.update()

    def refresh(self):
        self.arrange()
        self.sync()

    def layout_page(self, area):
        x, y, w, h = area.x(), area.y(), area.width(), area.height()
        self.panel = QRect(x + w - PANEL, y, PANEL, h)
        self.view.setGeometry(x, y, w - PANEL - 12, h)
        px, pw = self.panel.x() + 14, PANEL - 28
        half = (pw - 8) // 2
        top = y + 34
        self.paint_btn.setGeometry(px, top, half, 44)
        self.rubber_btn.setGeometry(px + half + 8, top, half, 44)
        self.size_title = top + 56
        self.smaller.setGeometry(px, top + 76, 56, 44)
        self.bigger.setGeometry(px + pw - 56, top + 76, 56, 44)
        self.size_box = QRect(px + 60, top + 76, pw - 120, 44)
        self.undo_btn.setGeometry(px, top + 136, pw, 44)
        self.clear_btn.setGeometry(px, top + 186, pw, 44)
        self.hold_btn.setGeometry(px, top + 236, pw, 44)
        bottom = self.panel.bottom() - 13
        self.run_btn.setGeometry(px, bottom - 52, pw, 52)
        self.run_btn.setStyleSheet("min-height: 52px; max-height: 52px; border-radius: 26px; "
                                   "font-size: 15px;")
        self.stop_btn.setGeometry(px, bottom - 44, pw, 44)
        self.hint_box = QRect(px, top + 288, pw, max(0, bottom - 62 - top - 288))
        base = self.view.geometry()
        for i, item in enumerate((self.zoom_out, self.zoom_in, self.zoom_fit)):
            item.setGeometry(base.right() - 158 + i * 50, base.bottom() - 56, 44, 44)
            item.raise_()

    def paintEvent(self, event):
        super().paintEvent(event)
        p = painter(self)
        card(p, self.panel, 22)
        align = Qt.AlignLeft | Qt.AlignVCenter
        px = self.panel.x() + 16
        text(p, QRect(px, self.panel.y() + 14, 200, 16), "ИНСТРУМЕНТ", 10, T["mu"], 800, align=align)
        text(p, QRect(px, self.size_title, 200, 16), "ТОЛЩИНА КИСТИ", 10, T["mu"], 800, align=align)
        # живой образец кисти в настоящую величину (крупные — в масштабе)
        mid = QPointF(self.size_box.center())
        radius = min(21.0, self.view.brush / 2)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 60, 60, 120))
        p.drawEllipse(mid, radius, radius)
        text(p, self.size_box, str(self.view.brush), 11, T["fg"], 800)
        box = self.hint_box
        if self.work.running:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            top = self.stop_btn.y() - 18
            p.drawRoundedRect(self.stop_btn.x(), top, self.stop_btn.width(), 8, 4, 4)
            p.setBrush(QColor(T["ac"]))
            p.drawRoundedRect(self.stop_btn.x(), top,
                              max(8, int(self.stop_btn.width() * self.work.share)), 8, 4, 4)
            text(p, QRect(box.x(), top - 24, box.width(), 18), self.caption, 12, None, 700)
            return
        size = "" if inpaint.ready() else "Первый раз скачаю нейросеть: 88 МБ"
        lines = ["Колесо — приблизить", "Правая кнопка — двигать фото",
                 "[ и ] — толщина, Ctrl+Z — назад", size]
        for i, line in enumerate(lines):
            if line and (i + 1) * 18 <= box.height():
                text(p, QRect(box.x(), box.y() + i * 18, box.width(), 16), line, 11,
                     T["ac"] if line == size else T["mu"], 700 if line == size else 500)

    def run(self):
        if self.work.running or not self.view.selected():
            return
        problem = toolwork.unsupported()
        if problem:
            self.note = "Здесь не получится: нужна macOS 14 или новее"
            return self.update()
        picture = self.current
        selection = self.view.selection(picture.size)

        def job(progress, cancelled):
            strong = erasenet.wanted()
            if not strong:
                inpaint.prepare(progress, cancelled)
            progress(0.0, "Дорисовываю фон")
            return inpaint.erase(picture, selection, progress, cancelled, strong=strong)

        self.note, self.caption = "", "Готовлюсь"
        self.work.start(job)
        self.sync()
        self.box.busy.emit()

    def on_progress(self, share, caption):
        self.caption = f"{caption} · {share * 100:.0f}%"
        self.update()

    def on_finished(self, result, error, stopped):
        if error:
            self.note = "Не получилось: " + error
            stats.track("tool.fail")
        elif stopped:
            self.note = "Остановлено"
        elif result is not None:
            self.history = [*self.history[-7:], self.current]
            self.current = result
            self.view.forget_strokes()
            self.show_current()
            self.note = "Стёрто. Не идеально — закрась ещё раз или отмени"
            stats.track("tool.eraser")
        self.sync()
        self.box.busy.emit()

    def accept(self):
        if self.history and not self.work.running:
            self.leave(True)

    def leave(self, keep):
        if self.work.running:
            self.work.cancel()
        done, self.done = self.done, None
        picture = self.current if keep and self.history else None
        self.current, self.history = None, []
        self.view.before = self.view.original = self.view.mask = None
        self.box.back(False)
        if done:
            done(picture)

    def escape(self):
        self.leave(False)
        return True

    def keyPressEvent(self, event):
        key, native = event.key(), event.nativeVirtualKey()
        if event.modifiers() & Qt.ControlModifier and (key == Qt.Key_Z or native == 90):
            self.undo()
        elif key == Qt.Key_BracketLeft or native == 219:
            self.resize_brush(-1)
        elif key == Qt.Key_BracketRight or native == 221:
            self.resize_brush(1)
        else:
            super().keyPressEvent(event)
