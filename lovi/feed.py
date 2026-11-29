"""«Лента»: боковая панель загрузок. Сверху то, что качается, ниже история по дням."""
import datetime as dt
import hashlib
import os
import math
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QEvent, QMimeData, QPoint, QRectF, Qt, QTimer, QUrl
from PySide6.QtGui import (QColor, QDrag, QLinearGradient, QPainter, QPainterPath, QPen,
                           QPixmap, QRegion)
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QLineEdit, QMenu, QScrollArea,
                               QVBoxLayout, QWidget)

from . import engine, sites, spill, store
from .parts import font
from .widgets import T, animate, button, label, round_menu, window_shape

FILTERS = [("all", "Всё"), ("run", "Идут"), ("video", "Видео"), ("audio", "Звук"), ("photo", "Фото")]
BARS = 28
PHOTO = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"}
AUDIO = {".mp3", ".m4a", ".opus", ".ogg", ".wav", ".aac", ".flac"}


def stop(anim):
    if anim:
        try:
            anim.stop()
        except RuntimeError:  # уже доиграла и удалена
            pass


def weight(value):
    if value >= 1 << 30:
        return f"{value / (1 << 30):.1f} ГБ".replace(".", ",")
    return f"{value / 1048576:.0f} МБ" if value >= 1048576 else "<1 МБ"


def remaining(seconds):
    seconds = int(seconds)
    if seconds >= 3600:
        return f"{seconds // 3600} ч {seconds % 3600 // 60} мин"
    return f"{-(-seconds // 60)} мин" if seconds > 59 else f"{seconds} с"


def kind_of(task):
    if task.key.startswith("sub:"):
        return "video" if task.key.startswith("sub:in:") else "text"
    if task.key.startswith("photos") or task.key.startswith("thumb"):
        return "photo"
    if task.key.partition("-")[0] in ("orig", "mp3", "m4a", "flac", "wav"):
        return "audio"
    suffix = Path(task.files[0]).suffix.lower() if task.files else ""
    return "photo" if suffix in PHOTO else "audio" if suffix in AUDIO else "video"


def there(task):
    return bool(task.files) and os.path.exists(task.files[0])


def day_of(task):
    if task.at:
        age = (dt.date.today() - dt.date.fromtimestamp(task.at)).days
        if age <= 0:
            return "СЕГОДНЯ"
        if age == 1:
            return "ВЧЕРА"
    return "РАНЬШЕ"


def status_text(task):
    if task.status == "run":
        parts = [f"{task.progress * 100:.0f}%"] if task.progress else []
        if task.eta is not None:
            parts.append("осталось " + remaining(task.eta))
        elif task.detail:
            parts.append(task.detail)
        return " · ".join(parts) or "Ищу файл…"
    if task.status == "done":
        return weight(task.size) if there(task) else "файл перемещён"
    return (task.message or "Не получилось") if task.status == "error" else "Прервано"


def meta(task):
    site = engine.platform_of(task.url)
    return " · ".join(x for x in (site, task.label, status_text(task)) if x)


# --- обложки ----------------------------------------------------------------
def thumb_path(url):
    return store.data_dir() / "thumbs" / (hashlib.sha1(url.encode()).hexdigest()[:20] + ".jpg")


def save_thumb(url, pix) -> str:
    if pix.isNull():
        return ""
    target = thumb_path(url)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        small = pix.scaled(200, 140, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        return str(target) if small.save(str(target), "JPG", 86) else ""
    except OSError:
        return ""


_covers = {}


def cover(task) -> QPixmap:
    path = task.thumb
    if not path and task.status == "done" and there(task) and \
            Path(task.files[0]).suffix.lower() in PHOTO:
        path = task.files[0]
    if not path:
        return QPixmap()
    if path not in _covers:
        pix = QPixmap(path)
        if pix.isNull():
            return pix
        _covers[path] = pix.scaled(200, 140, Qt.KeepAspectRatioByExpanding,
                                   Qt.SmoothTransformation)
    return _covers[path]


def draw_cover(p, rect, task):
    shape = QPainterPath()
    shape.addRoundedRect(rect, 12, 12)
    p.save()
    p.setClipPath(shape, Qt.IntersectClip)
    pix = cover(task)
    if pix.isNull():  # без картинки: цвет по ссылке и знак типа файла
        hue = int(hashlib.sha1(task.url.encode()).hexdigest()[:4], 16) % 360
        gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
        gradient.setColorAt(0, QColor.fromHsl(hue, 90, 70))
        gradient.setColorAt(1, QColor.fromHsl((hue + 60) % 360, 120, 135))
        p.fillRect(rect, gradient)
        p.setPen(QColor("white"))
        p.setFont(font(17))
        p.drawText(rect, Qt.AlignCenter, {"video": "▶", "audio": "♪", "photo": "▣", "text": "≡"}[kind_of(task)])
    else:
        scale = max(rect.width() / pix.width(), rect.height() / pix.height())
        w, h = pix.width() * scale, pix.height() * scale
        center = rect.center()
        p.drawPixmap(QRectF(center.x() - w / 2, center.y() - h / 2, w, h), pix, QRectF(pix.rect()))
    p.restore()


# --- строки -----------------------------------------------------------------
class Row(QWidget):
    """Общее для карточки загрузки и строки истории."""

    def __init__(self, feed, task):
        super().__init__()
        self.feed, self.task = feed, task
        self.appear = 1.0
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName(task.title)
        self.setToolTip(task.title if len(task.title) > 40 else "")

    def texts(self, p, x, y, width):
        p.setPen(QColor(T["fg"]))
        p.setFont(font(13))
        p.drawText(QRectF(x, y, width, 19), Qt.AlignVCenter,
                   p.fontMetrics().elidedText(self.task.title, Qt.ElideRight, int(width)))
        bad = self.task.status == "error" or (self.task.status == "done" and not there(self.task))
        p.setPen(QColor(T["bad"] if bad else T["mu"]))
        p.setFont(font(11, False))
        p.drawText(QRectF(x, y + 20, width, 17), Qt.AlignVCenter,
                   p.fontMetrics().elidedText(meta(self.task), Qt.ElideRight, int(width)))

    def start(self, p):
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.setOpacity(self.appear)
        p.translate(-26 * (1 - self.appear), 0)

    def contextMenuEvent(self, event):
        task, window = self.task, self.feed.window_
        menu = round_menu(QMenu(self))
        if task.status == "done" and there(task):
            menu.addAction("Открыть", lambda: window.open_file(task))
            menu.addAction("Показать в папке", lambda: window.show_in_folder(task))
        elif task.status != "run":
            menu.addAction("Повторить", lambda: window.again(task))
        menu.addAction("Скопировать ссылку", lambda: self.feed.copy(task))
        menu.addSeparator()
        menu.addAction("Отменить и убрать" if task.status == "run" else "Убрать из списка",
                       lambda: window.forget(task))
        menu.exec(event.globalPos())
        menu.deleteLater()


class Now(Row):
    """То, что качается: крупнее, с полосой прогресса и графиком скорости."""

    def __init__(self, feed, task, graph):
        super().__init__(feed, task)
        self.graph = graph
        self.setFixedHeight(134 if graph else 76)
        self.cancel = button("✕", "round", lambda: feed.window_.cancel_task(task))
        self.cancel.setParent(self)
        self.cancel.setFixedSize(30, 30)
        self.cancel.setToolTip("Отменить загрузку")
        self.cancel.setAccessibleName("Отменить загрузку")
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)  # подсветка кромки: карточку можно открыть

    def mousePressEvent(self, event):
        event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.feed.window_.open_peek(self.task)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.feed.window_.open_peek(self.task)
        else:
            super().keyPressEvent(event)

    def resizeEvent(self, _):
        self.cancel.move(self.width() - 42, 20)

    def paintEvent(self, _):
        p = QPainter(self)
        self.start(p)
        rect = QRectF(self.rect()).adjusted(0, 0, 0, -6)
        shape = QPainterPath()
        shape.addRoundedRect(rect, 22, 22)
        p.fillPath(shape, QColor(T["bg"]))
        draw_cover(p, QRectF(12, 11, 70, 48), self.task)
        self.texts(p, 94, 16, self.width() - 94 - 50)
        p.setClipPath(shape)
        p.setPen(Qt.NoPen)
        if self.graph:
            speeds = list(self.task.speeds)
            top = max(speeds + [1])
            step = (self.width() - 28) / BARS
            for index in range(BARS):
                back = BARS - 1 - index
                value = speeds[-1 - back] if back < len(speeds) else 0
                height = 3 + 29 * value / top
                color = QColor(T["ac"])
                color.setAlphaF(1.0 if back == 0 and value else .38 if value else .14)
                p.setBrush(color)
                p.drawRoundedRect(QRectF(14 + index * step, 99 - height, step - 3, height), 2.5, 2.5)
            p.setPen(QColor(T["mu"]))
            p.setFont(font(11, False))
            speed = self.task.speed
            text = (f"Скорость {speed / 1048576:.1f} МБ/с".replace(".", ",") if speed
                    else self.task.detail or "Ищу файл…")
            p.drawText(QRectF(14, 102, self.width() - 28, 17), Qt.AlignVCenter,
                       p.fontMetrics().elidedText(text, Qt.ElideRight, self.width() - 28))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        done = max(0.0, min(self.task.progress, 1.0)) * rect.width()
        p.drawRoundedRect(QRectF(-7, rect.bottom() - 6, done + 7, 13), 6, 6)
        if self.hasFocus() or self.underMouse():
            p.setClipping(False)
            p.setBrush(Qt.NoBrush)
            edge = QColor(T["ac"])
            edge.setAlphaF(1.0 if self.hasFocus() else .55)
            p.setPen(QPen(edge, 1.5))
            p.drawPath(shape)


class Item(Row):
    """Строка истории: действия выезжают при наведении, готовый файл можно утащить."""

    def __init__(self, feed, task):
        super().__init__(feed, task)
        self.setFixedHeight(60)
        self.hover, self.shown, self.press, self.anim = False, 0.0, None, None
        self.ready = task.status == "done" and there(task)
        window = feed.window_
        self.tray = QWidget(self)
        self.tray.setObjectName("tray")
        line = QHBoxLayout(self.tray)
        line.setContentsMargins(8, 0, 0, 0)
        line.setSpacing(4)
        if self.ready:
            specs = [("Открыть", "acc", lambda: window.open_file(task), "Открыть файл"),
                     ("В папке", "soft", lambda: window.show_in_folder(task), "Показать в папке")]
        else:
            specs = [("Повторить", "acc", lambda: window.again(task), "Скачать ещё раз")]
        specs.append(("✕", "soft", lambda: window.forget(task), "Убрать из списка, файл останется"))
        self.buttons = []
        for text, name, slot, tip in specs:
            item = button(text, name, slot)
            item.setToolTip(tip)
            item.installEventFilter(self)
            line.addWidget(item)
            self.buttons.append(item)
        self.tray.hide()
        if self.ready:
            self.setCursor(Qt.OpenHandCursor)

    def eventFilter(self, obj, event):
        if event.type() in (QEvent.FocusIn, QEvent.FocusOut):
            QTimer.singleShot(0, self, self.refresh)
        return False

    def refresh(self):
        wanted = self.hover or self.hasFocus() or any(b.hasFocus() for b in self.buttons)
        stop(self.anim)
        if wanted:
            self.tray.show()
        self.anim = animate(self, self.shown, float(wanted), 220, self._slide)

    def _slide(self, value):
        self.shown = value
        self.tray.setVisible(value > .02)
        self.place()
        self.update()

    def place(self):
        size = self.tray.sizeHint()
        x = self.width() - size.width() - 8 + int((size.width() + 8) * (1 - self.shown))
        self.tray.setGeometry(x, (self.height() - 36) // 2, size.width(), 36)

    def resizeEvent(self, _):
        self.place()

    def enterEvent(self, _):
        self.hover = True
        self.refresh()

    def leaveEvent(self, _):
        self.hover = False
        self.refresh()

    def focusInEvent(self, _):
        self.refresh()

    def focusOutEvent(self, _):
        QTimer.singleShot(0, self, self.refresh)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.buttons[0].click()
        elif event.key() == Qt.Key_Delete:
            self.buttons[-1].click()
        else:
            super().keyPressEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.press = event.position().toPoint()

    def mouseReleaseEvent(self, _):
        self.press = None

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton and self.ready:
            self.feed.window_.open_file(self.task)

    def drag_data(self):
        data = QMimeData()
        data.setUrls([QUrl.fromLocalFile(f) for f in self.task.files if os.path.exists(f)])
        return data

    def mouseMoveEvent(self, event):
        if not (self.ready and self.press is not None):
            return
        moved = event.position().toPoint() - self.press
        if moved.manhattanLength() < QApplication.startDragDistance():
            return
        self.press = None
        data = self.drag_data()
        if not data.urls():
            return self.feed.toast("Файл перемещён или удалён")
        drag = QDrag(self)
        drag.setMimeData(data)
        pix = QPixmap(76, 54)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        draw_cover(p, QRectF(0, 0, 76, 54), self.task)
        p.end()
        drag.setPixmap(pix)
        drag.setHotSpot(QPoint(38, 27))
        self.feed.dragging = True
        drag.exec(Qt.CopyAction)  # только копия: проводник не должен уносить файл
        self.feed.dragging = False

    def paintEvent(self, _):
        p = QPainter(self)
        self.start(p)
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(self.rect()).adjusted(0, 1, 0, -1), 18, 18)
        lit = max(self.shown, 1.0 if self.hasFocus() else 0.0)
        if lit:
            color = QColor(T["bg"])
            color.setAlphaF(min(lit, 1.0))
            p.fillPath(shape, color)
        draw_cover(p, QRectF(8, 8, 62, 44), self.task)
        covered = self.tray.width() * self.shown if self.tray.isVisible() else 0
        self.texts(p, 82, 11, max(40, self.width() - 82 - max(26, covered + 12)))
        if not self.shown:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ok"] if self.ready else T["bad"]))
            p.drawEllipse(QRectF(self.width() - 18, self.height() / 2 - 4, 8, 8))


# --- панель -----------------------------------------------------------------
class Side(QWidget):
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 30, 30)

    def mousePressEvent(self, _):
        self.setFocus()  # клик по панели не должен её закрывать


class TabGlide(QWidget):
    """Капля-ползунок вкладок: перетекает с кнопки на кнопку.

    Лежит поверх кнопок и пропускает клики. Передний край капли летит быстрее
    заднего, а подписи внутри неё перекрашиваются ровно по её контуру."""

    def __init__(self, parent, tabs, current):
        super().__init__(parent)
        self.tabs, self.current = tabs, current
        self.start, self.t, self.anim = None, 1.0, None
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        for widget in (parent, *tabs.values()):
            widget.installEventFilter(self)

    def go(self, key):
        if key == self.current:
            return
        start = self.pill()
        if self.anim:
            try:
                self.anim.stop()
            except RuntimeError:  # прошлая анимация уже удалена
                pass
        self.current = key
        if not self.isVisible():
            self.start, self.t = None, 1.0
            return
        self.start, self.t = start, 0.0
        self.anim = animate(self, 0.0, 1.0, 460, self._step, QEasingCurve.Linear)

    def _step(self, value):
        self.t = value
        self.update()

    def pill(self) -> QRectF:
        end = QRectF(self.tabs[self.current].geometry())
        if self.start is None or self.t >= 1:
            return end
        t = self.t
        fast = 1 - (1 - t) ** 4                                   # передний край
        slow = 4 * t ** 3 if t < .5 else 1 - (2 - 2 * t) ** 3 / 2  # задний край
        right = end.center().x() > self.start.center().x()
        a, b = (slow, fast) if right else (fast, slow)
        left = self.start.left() + (end.left() - self.start.left()) * a
        edge = self.start.right() + (end.right() - self.start.right()) * b
        # растянутая капля чуть худеет
        thin = min(3.0, abs(end.center().x() - self.start.center().x()) / 40) * math.sin(math.pi * t)
        return QRectF(left, end.top() + thin, edge - left, end.height() - 2 * thin)

    def eventFilter(self, source, event):
        if event.type() in (event.Type.Resize, event.Type.Move, event.Type.Show,
                            event.Type.LayoutRequest):
            self.setGeometry(self.parentWidget().rect())
            self.raise_()
            self.update()
        elif event.type() in (event.Type.FocusIn, event.Type.FocusOut):
            self.update()
        return False

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pill = self.pill()
        radius = pill.height() / 2
        shape = QPainterPath()
        shape.addRoundedRect(pill, radius, radius)
        p.fillPath(shape, QColor(T["fg"]))
        p.setClipPath(shape)
        p.setPen(QColor(T["bg"]))
        for tab in self.tabs.values():
            p.setFont(tab.font())
            p.drawText(QRectF(tab.geometry()), Qt.AlignCenter, tab.text())
        if self.tabs[self.current].hasFocus():
            p.setPen(QPen(QColor(T["ac"]), 2))
            p.drawPath(shape)


class Feed(QWidget):
    """Затемнение на всё окно и панель, выезжающая слева."""

    def __init__(self, window):
        super().__init__(window)
        self.window_ = window
        self.opened, self.t, self.anim, self.dragging = False, 0.0, None, False
        self.pieces, self.offset = [], (QRectF(), 0.0, 0.0)  # снимки на время «перелива»
        self.filter, self.rows, self.shape_of = "all", {}, None
        self.side = Side(self)
        box = QVBoxLayout(self.side)
        box.setContentsMargins(14, 14, 8, 10)
        box.setSpacing(8)
        head = QHBoxLayout()
        head.setContentsMargins(6, 0, 6, 0)
        head.setSpacing(10)
        head.addWidget(label("Улов", "title"))
        self.total = label("", "muted")
        head.addWidget(self.total, 1, Qt.AlignBottom)
        self.clear = button("Очистить", "", window.clear_history)
        self.clear.setToolTip("Убрать всё из списка, файлы на диске останутся")
        head.addWidget(self.clear)
        self.cross = button("✕", "round", window.close_drawer)
        self.cross.setFixedSize(30, 30)
        self.cross.setAccessibleName("Закрыть")
        head.addWidget(self.cross)
        box.addLayout(head)
        strip = QWidget()
        tabs = QHBoxLayout(strip)
        tabs.setContentsMargins(0, 0, 6, 0)
        tabs.setSpacing(2)
        self.tabs = {}
        for key, text in FILTERS:
            tab = button(text, "tab", lambda k=key: self.pick(k))
            self.tabs[key] = tab
            tabs.addWidget(tab)
        tabs.addStretch()
        box.addWidget(strip)
        self.glide = TabGlide(strip, self.tabs, "all")
        self.search = QLineEdit()
        self.search.setObjectName("search")
        self.search.setPlaceholderText("Найти по названию")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda _: self.fill())
        line = QHBoxLayout()
        line.setContentsMargins(0, 0, 6, 0)
        line.addWidget(self.search)
        box.addLayout(line)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        body = QWidget()
        self.list = QVBoxLayout(body)
        self.list.setContentsMargins(0, 0, 6, 0)
        self.list.setSpacing(0)
        self.scroll.setWidget(body)
        box.addWidget(self.scroll, 1)
        self.note = label("", "toast")
        self.note.setParent(self)
        self.note.setAlignment(Qt.AlignCenter)
        self.note.hide()
        self.note_timer = QTimer(self)
        self.note_timer.setSingleShot(True)
        self.note_timer.timeout.connect(self.note.hide)
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.sample)
        self.hide()

    @property
    def settled(self):
        return self.opened and self.t >= 1.0

    def open(self):
        self.opened = True
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        self.pick("all", False)
        self.setGeometry(self.window_.rect())
        self.show()
        self.raise_()
        self.fill()
        self.scroll.verticalScrollBar().setValue(0)
        self.run(1.0)
        self.clock.start(500)
        self.setFocus()

    def shut(self):
        if not self.opened:
            return
        self.opened = False
        self.clock.stop()
        self.note.hide()
        self.run(0.0)

    def run(self, target):
        stop(self.anim)
        moving = bool(self.pieces)
        before = self.blob_now() if moving else None
        if not moving:
            self.snapshot()
        if before:  # передумали на полпути: капля продолжает с того же места
            rect, radius = spill.blob(self.t, self.button_rect(), self.panel_rect(), self.opened)
            old = before[0]
            self.offset = (QRectF(old.x() - rect.x(), old.y() - rect.y(),
                                  old.width() - rect.width(), old.height() - rect.height()),
                           before[1] - radius, self.t)
        else:
            self.offset = (QRectF(), 0.0, self.t)
        full = spill.OPEN_MS if self.opened else spill.CLOSE_MS
        ms = max(1, int(full * abs(target - self.t)))
        self.anim = animate(self, self.t, target, ms, self._step, QEasingCurve.Linear, self.arrive)
        self.update()

    def snapshot(self):
        """Снимает части панели и прячет её саму: дальше рисуем только снимки."""
        self.place()
        self.side.show()
        for index in range(self.list.count()):  # только что добавленные строки Qt покажет позже
            item = self.list.itemAt(index).widget()
            if item and not (item.isHidden() and item.testAttribute(Qt.WA_WState_ExplicitShowHide)):
                item.show()
        QApplication.sendPostedEvents(None, QEvent.LayoutRequest)
        ratio = self.devicePixelRatioF()
        parts = [item for item in self.side.findChildren(QWidget, options=Qt.FindDirectChildrenOnly)
                 if item is not self.scroll and not item.isHidden()]
        view, body = self.scroll.viewport(), self.scroll.widget()
        floor = view.mapTo(self.side, QPoint(0, 0)).y() + view.height()  # ниже список обрезан
        for index in range(self.list.count()):
            item = self.list.itemAt(index).widget()
            if item and not item.isHidden():
                parts.append(item)
        parts.sort(key=lambda item: item.mapTo(self.side, QPoint(0, 0)).y())
        self.pieces = []
        for item in parts:
            at = item.mapTo(self.side, QPoint(0, 0))
            height = min(item.height(), floor - at.y()) if item.parentWidget() is body else item.height()
            if height <= 0 or item.width() <= 0:
                continue
            pix = QPixmap(round(item.width() * ratio), round(height * ratio))
            pix.setDevicePixelRatio(ratio)
            pix.fill(Qt.transparent)
            item.render(pix, QPoint(), QRegion(0, 0, item.width(), height), QWidget.DrawChildren)
            self.pieces.append((at.x(), at.y(), pix))
        self.side.hide()

    def arrive(self):
        self.anim, self.pieces = None, []
        if self.opened:
            self.t = 1.0
            self.side.show()
            self.side.setFocus()
        else:
            self.t = 0.0
            self.hide()
        self.update()

    def _step(self, value):
        self.t = value
        self.update()

    def button_rect(self) -> QRectF:
        return QRectF(self.window_.hist_btn.geometry())

    def panel_rect(self) -> QRectF:
        return QRectF(10, 10, min(470, self.width() - 80), self.height() - 20)

    def blob_now(self):
        rect, radius = spill.blob(self.t, self.button_rect(), self.panel_rect(), self.opened)
        delta, extra, since = self.offset
        goal = 1.0 if self.opened else 0.0
        left = abs(goal - self.t) / abs(goal - since) if goal != since else 0.0
        return (QRectF(rect.x() + delta.x() * left, rect.y() + delta.y() * left,
                       rect.width() + delta.width() * left, rect.height() + delta.height() * left),
                max(0.0, radius + extra * left))

    def place(self):
        panel = self.panel_rect().toRect()
        self.side.setGeometry(panel)
        self.note.adjustSize()
        self.note.move(10 + (panel.width() - self.note.width()) // 2, self.height() - 62)

    def resizeEvent(self, _):
        if self.pieces:  # окно изменили на ходу: доводим анимацию сразу
            stop(self.anim)
            self.place()
            self.arrive()
        else:
            self.place()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setClipPath(window_shape(self.window_.rect()))
        shade = QColor(T["bg"])
        shade.setAlphaF(.74 * max(0.0, min(self.t * 1.6, 1.0)))
        p.fillPath(window_shape(self.window_.rect()), shade)
        if self.pieces:
            if not self.opened:  # в самом конце капля тает на кнопке
                p.setOpacity(min(1.0, self.t / .1))
            rect, radius = self.blob_now()
            spill.paint_spill(p, self.t, rect, radius, self.panel_rect(), self.pieces)

    def mousePressEvent(self, event):
        if not self.side.geometry().contains(event.position().toPoint()):
            self.window_.close_drawer()

    def pick(self, key, refill=True):
        self.filter = key
        self.glide.go(key)
        if refill:
            self.fill()
            self.scroll.verticalScrollBar().setValue(0)

    def shown(self):
        query = self.search.text().strip().lower()
        found = []
        for task in self.window_.tasks:
            if self.filter == "run" and task.status != "run":
                continue
            if self.filter not in ("all", "run") and kind_of(task) != self.filter:
                continue
            if query and query not in f"{task.title} {engine.platform_of(task.url)}".lower():
                continue
            found.append(task)
        return found

    def summary(self):
        done = [t for t in self.window_.tasks if t.status == "done"]
        size = sum(t.size for t in done)
        self.total.setText(f"{len(done)} готово · {weight(size)}" if done else "")
        self.clear.setEnabled(any(t.status != "run" for t in self.window_.tasks))

    def fill(self):
        if not self.isVisible():
            return
        bar = self.scroll.verticalScrollBar()
        position = bar.value()
        while self.list.count():
            item = self.list.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
        self.rows = {}
        found = self.shown()[:80]
        running = [t for t in found if t.status == "run"]
        if running:
            self.section("СЕЙЧАС")
            for index, task in enumerate(running):
                self.add(task, Now(self, task, index == 0))
        for day in ("СЕГОДНЯ", "ВЧЕРА", "РАНЬШЕ"):
            group = [t for t in found if t.status != "run" and day_of(t) == day]
            if group:
                self.section(day)
                for task in group:
                    self.add(task, Item(self, task))
        if not found:
            empty = label("Тут пусто" if self.window_.tasks else "Улов пока пуст", "muted")
            empty.setAlignment(Qt.AlignCenter)
            empty.setContentsMargins(0, 60, 0, 0)
            self.list.addWidget(empty)
        self.list.addStretch()
        self.summary()
        QTimer.singleShot(0, self, lambda: bar.setValue(position))

    def section(self, text):
        head = label(text, "day")
        head.setContentsMargins(6, 8, 0, 5)
        self.list.addWidget(head)

    def add(self, task, row):
        self.rows[task] = row
        self.list.addWidget(row)

    def touch(self, task):
        if task in self.rows:
            self.rows[task].update()

    def sample(self):
        """Две точки в секунду для графика скорости."""
        for task in self.window_.tasks:
            if task.status == "run":
                task.speeds.append(task.speed or 0)
                self.touch(task)

    def copy(self, task):
        QApplication.clipboard().setText(task.url)
        self.toast("Ссылка скопирована")

    def toast(self, text):
        self.note.setText(text)
        self.note.show()
        self.note.raise_()
        self.place()
        self.note_timer.start(1800)
