"""«Лента»: боковая панель загрузок. Сверху то, что качается, ниже история по дням."""
import datetime as dt
import hashlib
import os
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QEvent, QPoint, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRegion
from PySide6.QtWidgets import QAbstractButton, QApplication, QHBoxLayout, QLabel, QLineEdit, QMenu, QVBoxLayout, QWidget

from . import engine, haze, spill, store, voiceparts
from .catcher import count_word
from .catchlist import Catch, tint
from .llm import lens
from .menusigns import dress
from .parts import font
from .toolparts import painter
from .typeface import DISPLAY
from .widgets import T, animate, label, round_menu, window_shape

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
            return "Сегодня"
        if age == 1:
            return "Вчера"
    return "Раньше"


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


class Sweep(QAbstractButton):
    """Корзина «убрать всё»: первый щелчок раскрывает её в вопрос, второй выполняет."""

    def __init__(self, slot):
        super().__init__()
        self.slot, self.armed, self.k, self.anim = slot, False, 0.0, None
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.setToolTip("Убрать всё из списка, файлы на диске останутся")
        self.setAccessibleName("Очистить список")
        self.setFixedSize(34, 34)
        self.calm = QTimer(self)
        self.calm.setSingleShot(True)
        self.calm.setInterval(3000)
        self.calm.timeout.connect(lambda: self.arm(False))
        self.clicked.connect(self.press)

    def press(self):
        if self.armed:
            self.arm(False)
            self.slot()
        else:
            self.arm(True)

    def arm(self, on):
        self.armed = on
        self.calm.start() if on else self.calm.stop()
        stop(self.anim)
        self.anim = animate(self, self.k, float(on), 260, self.grow)

    def grow(self, value):
        self.k = value
        self.setFixedWidth(round(34 + 84 * value))
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(Qt.NoPen)
        if self.k > .01:
            tone = QColor(T["bad"])
            tone.setAlphaF(.2 * self.k)
            p.setBrush(tone)
            p.drawRoundedRect(box, 16, 16)
        elif self.underMouse() and self.isEnabled() or self.hasFocus():
            p.setBrush(tint("fg", .12))
            p.drawEllipse(box)
        ink = tint("fg", .35 if not self.isEnabled() else 1.0 if self.underMouse() else .75)
        lens.draw(p, "trash", QPointF(17, 17), 17, QColor(T["bad"]) if self.k > .5 else ink)
        if self.k > .2:
            p.setClipRect(self.rect())
            p.setPen(tint("bad", self.k))
            p.setFont(font(12))
            p.drawText(QRectF(32, 0, 84, self.height()), Qt.AlignLeft | Qt.AlignVCenter, "Очистить?")


class Tool(QAbstractButton):
    """Круглый значок в капсуле шапки."""

    def __init__(self, icon, tip, slot):
        super().__init__()
        self.icon_name = icon
        self.setFixedSize(34, 34)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.setToolTip(tip)
        self.setAccessibleName(tip)
        self.clicked.connect(lambda _=False: slot())

    def paintEvent(self, _):
        p = painter(self)
        if self.underMouse() or self.hasFocus():
            p.setPen(Qt.NoPen)
            p.setBrush(tint("fg", .12))
            p.drawEllipse(QRectF(self.rect()).adjusted(1, 1, -1, -1))
        lens.draw(p, self.icon_name, QPointF(17, 17), 17, tint("fg", 1.0 if self.underMouse() else .75))


class Ground(QWidget):
    """Общая подложка-капсула под группой."""

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(voiceparts.fill())
        p.drawRoundedRect(QRectF(self.rect()), self.height() / 2, self.height() / 2)


class Finder(Ground):
    """Поиск: лупа и поле на той же подложке."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(40)
        row = QHBoxLayout(self)
        row.setContentsMargins(38, 0, 10, 0)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText("Найти")
        self.edit.setAccessibleName("Найти по названию")
        self.edit.setClearButtonEnabled(True)
        self.edit.setStyleSheet("QLineEdit { background: transparent; border: none; padding: 0; font-size: 13px; }")
        row.addWidget(self.edit)

    def mousePressEvent(self, _):
        self.edit.setFocus()

    def paintEvent(self, event):
        super().paintEvent(event)
        p = painter(self)
        ink = tint("fg", .9 if self.edit.hasFocus() else .5)
        p.setPen(QPen(ink, 1.7, Qt.SolidLine, Qt.RoundCap))
        p.drawEllipse(QPointF(21, 19), 5.2, 5.2)
        p.drawLine(QPointF(25, 23), QPointF(28.2, 26.2))


class Feed(QWidget):
    """Затемнение на всё окно и компактная панель, вырастающая из «Капли-приёмника»."""

    def __init__(self, window):
        super().__init__(window)
        self.window_ = window
        self.opened, self.t, self.anim = False, 0.0, None
        self.pieces, self.offset = [], (QRectF(), 0.0, 0.0)  # снимки на время «перелива»
        self.filter, self.ran = "all", set()      # ran: что качалось в прошлый раз
        self.side = Side(self)
        box = QVBoxLayout(self.side)
        box.setContentsMargins(16, 16, 10, 0)
        box.setSpacing(12)
        head = QHBoxLayout()
        head.setContentsMargins(8, 0, 6, 0)
        head.setSpacing(12)
        name = QLabel("Улов")
        name.setStyleSheet(f"font-family: '{DISPLAY}'; font-size: 24px; font-weight: 700;")
        self.name = name
        head.addWidget(name)
        self.total = label("", "muted")
        head.addWidget(self.total, 1, Qt.AlignVCenter)
        cap = Ground()
        cap.setFixedHeight(40)
        keys = QHBoxLayout(cap)
        keys.setContentsMargins(3, 3, 3, 3)
        keys.setSpacing(2)
        self.clear = Sweep(window.clear_history)
        self.cross = Tool("close", "Закрыть", window.close_drawer)
        keys.addWidget(self.clear)
        keys.addWidget(self.cross)
        head.addWidget(cap)
        box.addLayout(head)
        line = QHBoxLayout()
        line.setContentsMargins(0, 0, 6, 0)
        line.setSpacing(8)
        self.tabs = voiceparts.Segments(FILTERS, "all", 66, 40)
        self.tabs.tone = voiceparts.fill
        self.tabs.changed.connect(self.pick)
        line.addWidget(self.tabs)
        self.finder = Finder()
        self.search = self.finder.edit
        self.search.textChanged.connect(lambda _: self.fill())
        line.addWidget(self.finder, 1)
        box.addLayout(line)
        self.list = Catch()
        self.list.opened.connect(window.open_peek)
        self.list.asked.connect(self.act)
        self.list.missed.connect(lambda: self.toast("Файл перемещён или удалён"))
        self.list.menu.connect(self.context)
        box.addWidget(self.list, 1)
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
        self.filter = "all"
        if self.tabs.key() != "all":
            self.tabs.blockSignals(True)
            self.tabs.select("all")
            self.tabs.blockSignals(False)
        self.setGeometry(self.window_.rect())
        self.show()
        self.raise_()
        self.place()
        self.fill(True)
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
        QApplication.sendPostedEvents(None, QEvent.LayoutRequest)
        ratio = self.devicePixelRatioF()
        self.pieces = []
        for item in self.side.findChildren(QWidget, options=Qt.FindDirectChildrenOnly):
            if item is self.list or item.isHidden() or item.width() <= 0 or item.height() <= 0:
                continue
            pix = QPixmap(round(item.width() * ratio), round(item.height() * ratio))
            pix.setDevicePixelRatio(ratio)
            pix.fill(Qt.transparent)
            item.render(pix, QPoint(), QRegion(item.rect()), QWidget.DrawChildren)
            self.pieces.append((item.x(), item.y(), pix))
        self.pieces.sort(key=lambda piece: piece[1])
        self.pieces += self.list.pieces(self.list.x(), self.list.y())
        self.side.hide()

    def arrive(self):
        self.anim, self.pieces = None, []
        if self.opened:
            self.t = 1.0
            self.side.show()
            self.list.setFocus()
        else:
            self.t = 0.0
            self.hide()
        self.update()

    def _step(self, value):
        self.t = value
        self.update()

    def button_rect(self) -> QRectF:
        return QRectF(self.window_.catcher.geometry())

    def panel_rect(self) -> QRectF:
        wide = min(620, self.width() - 80)
        return QRectF((self.width() - wide) // 2, 52, wide, self.height() - 104)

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
        self.note.move(panel.x() + (panel.width() - self.note.width()) // 2,
                       panel.y() + panel.height() - 52)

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

    def pick(self, key):
        self.filter = key
        self.list.target = 0.0
        self.fill()

    def act(self, action, task):
        window = self.window_
        {"open": lambda: window.open_file(task), "folder": lambda: window.show_in_folder(task),
         "phone": lambda: window.to_phone(task.files), "again": lambda: window.again(task),
         "forget": lambda: window.forget(task), "cancel": lambda: window.cancel_task(task)}[action]()

    def context(self, task, point):
        window = self.window_
        menu = round_menu(QMenu(self))
        if task.status == "done" and there(task):
            menu.addAction("Открыть", lambda: window.open_file(task))
            menu.addAction("Показать в папке", lambda: window.show_in_folder(task))
            menu.addAction("На телефон", lambda: window.to_phone(task.files))
        elif task.status != "run":
            menu.addAction("Повторить", lambda: window.again(task))
        menu.addAction("Скопировать ссылку", lambda: self.copy(task))
        menu.addSeparator()
        menu.addAction("Отменить и убрать" if task.status == "run" else "Убрать из списка", lambda: window.forget(task))
        dress(menu)
        menu.exec(point)
        menu.deleteLater()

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
        self.total.setText(f"{len(done)} {count_word(len(done))} · {weight(size)}" if done else "")
        self.clear.setEnabled(any(t.status != "run" for t in self.window_.tasks))

    def fill(self, fresh=False):
        """Собрать список заново: что осталось — доедет на новое место, лишнее растает."""
        if not self.isVisible():
            return
        found = self.shown()[:200]
        groups = []
        running = [t for t in found if t.status == "run"]
        if running:
            groups.append(("run", "Сейчас", running))
        for key, day in (("today", "Сегодня"), ("yesterday", "Вчера"), ("older", "Раньше")):
            group = [t for t in found if t.status != "run" and day_of(t) == day]
            if group:
                groups.append((key, day, group))
        asked = bool(self.search.text().strip())
        self.list.empty = (("Не нашлось", "Попробуй другое слово") if asked else
                           ("Сейчас ничего не качается", "Вставь ссылку на главном экране") if self.filter == "run" else
                           ("Здесь пусто", "Таких файлов ещё не было") if self.window_.tasks else
                           ("Улов пока пуст", "Вставь ссылку на главном экране"))
        self.list.set(groups, fresh)
        for task in self.ran:
            if task.status == "done":
                self.list.catch(task)
        self.ran = {t for t in self.window_.tasks if t.status == "run"}
        self.summary()

    def melt(self, tasks):
        """Строки, которые сейчас уберут, уходят «Дымкой»; остальные список подвинет сам."""
        if not self.isVisible():
            return
        for task in tasks:
            slot = self.list.slots.get(task)
            if slot is not None and haze.puff(self.list, self.list.box(slot), quick=True):
                del self.list.slots[task]

    def touch(self, task):
        if self.isVisible() and task in self.list.slots:
            self.list.wake()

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
