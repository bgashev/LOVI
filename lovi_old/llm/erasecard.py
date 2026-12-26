"""«Стереть объект» прямо в разговоре, по эталону «Линза», вариант «Шторка»: стеклянная карточка,
фото в светлом колодце, подсветка того, что сотрётся, в цвете программы, кисть и резинка на одной
капсуле, ползунок «Стекло» для толщины кисти и кнопка «Стереть». Готовое показывает шторка
«стало / было» в плашке результата."""
import os
import tempfile
import threading
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetrics, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QWidget

from .. import toolwork, voiceparts
from ..eraser import SIZES, MaskView
from ..neural import findobject, inpaint
from ..showcase import glass_lens
from ..widgets import T
from . import lens
from .cards import kit

INNER = kit.WIDE - 32
HIGH = 320


class Brush(MaskView):
    """Кисть поверх найденного нейросетью: её пятно лежит снизу и переживает отмену мазков."""
    base = None
    seeking = False

    def __init__(self, parent=None):
        super().__init__(parent)
        self.born = time.monotonic()
        self.clock = QTimer(self)
        self.clock.setInterval(16)
        self.clock.timeout.connect(self.update)

    def colour(self):
        return QColor(T["ac"])

    def backdrop(self, p):
        p.setPen(Qt.NoPen)
        p.setBrush(kit.inner())
        p.drawRoundedRect(QRectF(self.rect()), 22, 22)

    def seek(self, on):
        """Пока нейросеть ищет, по низу фото бегает короткий блик."""
        self.seeking = on
        self.clock.start() if on else self.clock.stop()
        self.update()

    def put(self, found):
        """found — PIL L (белое — найдено)."""
        w, h = self.mask.width(), self.mask.height()
        small = found.resize((w, h))
        alpha = QImage(small.tobytes(), w, h, w, QImage.Format_Alpha8)
        self.base = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
        self.base.fill(self.colour())
        p = QPainter(self.base)
        p.setCompositionMode(QPainter.CompositionMode_DestinationIn)
        p.drawImage(0, 0, alpha)
        p.end()
        self.redraw()

    def redraw(self):
        self.mask.fill(0)
        if self.base is not None:
            p = QPainter(self.mask)
            p.drawImage(0, 0, self.base)
            p.end()
        for stroke in self.strokes:
            self.ink(*stroke)
        self.painted.emit()
        self.update()

    def undo_stroke(self):
        if self.strokes:
            self.strokes.pop()
        elif self.base is not None:
            self.base = None
        else:
            return False
        self.redraw()
        return True

    def selected(self):
        return self.base is not None or super().selected()

    def share(self):
        """Какая доля кадра закрашена: по уменьшенной копии маски, чтобы не тормозить."""
        if self.mask is None:
            return 0.0
        small = self.mask.scaled(64, 64).convertToFormat(QImage.Format_Alpha8)
        raw, line = bytes(small.constBits()), small.bytesPerLine()
        return sum(1 for y in range(64) for x in range(64) if raw[y * line + x] > 24) / 4096

    def wheelEvent(self, event):  # колесо листает разговор, а фото приближает только с Ctrl
        if event.modifiers() & Qt.ControlModifier:
            return super().wheelEvent(event)
        event.ignore()

    def paintEvent(self, event):
        super().paintEvent(event)
        if not self.seeking:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        track = QRectF(18, self.height() - 16, self.width() - 36, 4)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 150))
        p.drawRoundedRect(track, 2, 2)
        run = ((time.monotonic() - self.born) * .6) % 2
        x = track.left() + track.width() * (run if run < 1 else 2 - run) * .72
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(QRectF(x, track.top(), track.width() * .28, 4), 2, 2)


class Mode(QAbstractButton):
    """Кисть или резинка: выбранная — тонкий контур вполсилы акцента и лёгкая заливка."""

    def __init__(self, icon, tip):
        super().__init__()
        self.icon_name = icon
        self.setToolTip(tip)
        self.setAccessibleName(tip)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover)
        self.setFixedSize(30, 30)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if self.isChecked():
            wash = QColor(T["ac"])
            wash.setAlphaF(.14)
            p.setBrush(wash)
            p.setPen(voiceparts.pick(1.5))
            p.drawEllipse(box)
        elif self.underMouse():
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            p.drawEllipse(box)
        lens.draw(p, self.icon_name, box.center(), 17,
                  T["ac"] if self.isChecked() else T["fg"], 1.8)


class Chip(QWidget):
    """Подпись на подложке с точкой акцента: где работает нейросеть и что разово скачается."""

    def __init__(self, text=""):
        super().__init__()
        self.text = ""
        self.setFixedHeight(28)
        self.put(text)

    def put(self, text):
        self.text = text
        self.setFixedWidth(QFontMetrics(lens.font(11, True)).horizontalAdvance(text) + 34)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        box = QRectF(self.rect())
        p.setPen(Qt.NoPen)
        p.setBrush(voiceparts.cool())
        p.drawRoundedRect(box, 14, 14)
        p.setBrush(QColor(T["ac"]))
        p.drawEllipse(QPointF(14, box.center().y()), 3, 3)
        p.setFont(lens.font(11, True))
        p.setPen(QColor(T["mu"]))
        p.drawText(box.adjusted(24, 0, -8, 0), Qt.AlignVCenter | Qt.AlignLeft, self.text)


class EraseCard(kit.Card):
    """chosen отдаёт путь к маске (белое — стереть)."""
    chosen = Signal(str)
    looked = Signal(object, str)   # (маска или None, что пошло не так)
    saying = Signal(str)

    def __init__(self, files, what=""):
        super().__init__("rubber", "Закрась лишнее кистью")
        self.what, self.size_of = "", (0, 0)
        self.view = Brush(self)
        self.body.addWidget(self.view)
        self.paint = Mode("brush", "Кисть")
        self.wipe = Mode("rubber", "Резинка: убрать лишнее из подсветки")
        self.paint.setChecked(True)
        self.paint.clicked.connect(lambda: self.set_rubber(False))
        self.wipe.clicked.connect(lambda: self.set_rubber(True))
        self.undo = kit.Glyph("undo", "Убрать последний мазок", self.view.undo_stroke)
        self.thick = kit.Slide(0, len(SIZES) - 1, 3, "Толщина кисти")
        self.thick.moved.connect(self.resize_brush)
        caption = kit.Elide("Кисть", 11, True, muted=True)
        caption.setFixedWidth(36)
        tools = self.row(kit.Group(self.paint, self.wipe, self.undo), caption)
        tools.addWidget(self.thick, 1)
        self.chip = Chip("Всё на этом компьютере")
        self.go = lens.Capsule("Стереть", self.run, "ink", "rubber")
        self.row(self.chip, None, self.go)
        try:
            picture = toolwork.load_picture(files[0])[0]
        except Exception:
            self.title.put("Не открылось фото")
            self.sub.put(os.path.basename(files[0]))
            self.view.hide()
            self.go.setEnabled(False)
            return
        self.size_of = picture.size
        high = min(HIGH, max(180, round(INNER * picture.height / picture.width)))
        self.view.setFixedSize(INNER, high)
        self.view.open(picture.convert("RGB"))
        self.view.brush = SIZES[3]
        self.view.painted.connect(self.sync)
        self.download(0 if inpaint.ready() else 88)
        self.sync()
        if what:
            self.look(picture, what)

    def download(self, size):
        self.chip.put(f"Разово скачаю {size} МБ" if size else "Всё на этом компьютере")

    def look(self, picture, what):
        words = findobject.english(what)
        if not words:
            self.title.put(f"Не знаю, что такое «{what[:18]}»: закрась кистью")
            return
        self.looked.connect(self.found)
        self.saying.connect(self.title.put)
        self.what = what[:18]
        self.download((0 if findobject.ready() else 140) + (0 if inpaint.ready() else 88))
        self.title.put(f"Ищу «{self.what}»…")
        self.view.seek(True)
        picture = picture.convert("RGB")

        def work():
            try:
                findobject.prepare()
                result, problem = findobject.find(picture, words), ""
            except Exception as error:
                result, problem = None, str(error) or "поиск не вышел"
            try:
                self.looked.emit(result, problem)
            except RuntimeError:  # карточку уже убрали из разговора
                pass

        threading.Thread(target=work, daemon=True).start()

    def found(self, mask, problem):
        self.view.seek(False)
        self.download(0 if inpaint.ready() else 88)
        if problem:
            self.title.put("Поиск не вышел: закрась кистью")
            self.title.setToolTip(problem)
        elif mask is None:
            self.title.put(f"Не нашёл «{self.what}»: закрась кистью")
        else:
            self.view.put(mask)
            self.title.put(f"Нашёл «{self.what}»: проверь подсветку")

    def set_rubber(self, on):
        self.view.rubber = on
        self.paint.setChecked(not on)
        self.wipe.setChecked(on)

    def sync(self):
        w, h = self.size_of
        k = 480 / max(w, h, 480)
        heavy = self.view.selected() and inpaint.too_big(self.view.selection((max(1, round(w * k)), max(1, round(h * k)))))
        self.go.setEnabled(self.view.selected() and not heavy)
        share = self.view.share()
        tail = f"закрашено {max(1, round(share * 100))}% кадра" if share > 0 else "закрась лишнее"
        tail = "слишком много, закрась предмет поменьше" if heavy else tail
        self.sub.put(f"{w} × {h} · {tail}")

    def resize_brush(self, at):
        self.view.brush = SIZES[at]
        self.view.update()

    def run(self):
        if not self.view.selected():
            return
        handle, path = tempfile.mkstemp(prefix="lovi-mask-", suffix=".png")
        os.close(handle)
        self.view.selection(self.size_of).save(path)
        self.setEnabled(False)
        self.chosen.emit(path)


class Shutter(QWidget):
    """Шторка «стало / было» в плашке результата: тянешь белую линию — видно, что убрали."""

    def __init__(self, before, after):
        super().__init__()
        self.split, self.drag = .5, False
        self.before, self.after = load(before), load(after)
        ratio = self.before.height() / max(1, self.before.width()) if self.before else .6
        self.setFixedSize(INNER, min(HIGH, max(160, round(INNER * ratio))))
        self.setCursor(Qt.SizeHorCursor)
        self.setAccessibleName("Стало и было: потяни линию")

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.drag = True
            self.mouseMoveEvent(event)

    def mouseMoveEvent(self, event):
        if self.drag:
            self.split = max(.03, min(.97, event.position().x() / max(1, self.width())))
            self.update()

    def mouseReleaseEvent(self, _):
        self.drag = False

    def fitted(self, image):
        box = QRectF(self.rect())
        s = max(box.width() / image.width(), box.height() / image.height())
        wide, high = image.width() * s, image.height() * s
        return QRectF(box.center().x() - wide / 2, box.center().y() - high / 2, wide, high)

    def tag(self, p, text, left):
        p.setFont(lens.font(11, True))
        wide = p.fontMetrics().horizontalAdvance(text) + 20
        box = QRectF(10 if left else self.width() - wide - 10, 10, wide, 24)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(20, 18, 16, 150))
        p.drawRoundedRect(box, 12, 12)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(box, Qt.AlignCenter, text)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(self.rect()), 18, 18)
        p.setClipPath(shape)
        p.fillRect(self.rect(), kit.inner())
        if self.before is None or self.after is None:
            return
        cut = self.width() * self.split
        for image, part in ((self.after, QRectF(0, 0, cut, self.height())),
                            (self.before, QRectF(cut, 0, self.width() - cut, self.height()))):
            p.save()
            p.setClipRect(part, Qt.IntersectClip)
            p.drawImage(self.fitted(image), image)
            p.restore()
        p.setPen(QPen(QColor(255, 255, 255, 235), 2))
        p.drawLine(QPointF(cut, 0), QPointF(cut, self.height()))
        mid = QPointF(cut, self.height() / 2)
        glass_lens(p, QRectF(mid.x() - 16, mid.y() - 16, 32, 32), 16)
        p.setPen(QPen(QColor(T["fg"]), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        for sign in (-1, 1):
            tip = mid + QPointF(sign * 8, 0)
            p.drawLine(tip, tip + QPointF(-sign * 4, -4))
            p.drawLine(tip, tip + QPointF(-sign * 4, 4))
        self.tag(p, "Стало", True)
        self.tag(p, "Было", False)


def load(path):
    """Фото для шторки, уменьшенное до размера карточки."""
    from ..compare import qimage
    try:
        return qimage(toolwork.load_picture(path, INNER * 2)[0])
    except Exception:
        return None
