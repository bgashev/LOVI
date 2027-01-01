"""Превью перед отправкой, панель выбранных сообщений и починка раскладки в поле ввода."""
import os

from PySide6.QtCore import QEasingCurve, QEvent, QObject, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from ..studio import text
from ..toolparts import painter
from ..widgets import T
from . import walls
from .draw import Round, appear, icon, square
from .engine import PICTURES

SHOWN = 4          # сколько файлов перечислять в превью
ROW = 52


def weigh(size):
    for unit in ("Б", "КБ", "МБ"):
        if size < 1024:
            return f"{size:.0f} {unit}"
        size /= 1024
    return f"{size:.1f} ГБ"


class Tray(QWidget):
    """Перетащили в окно: сначала показываем, что уйдёт и кому."""

    def __init__(self, parent, send):
        super().__init__(parent)
        self.send = send
        self.paths, self.rows, self.who = [], [], ""
        self.no = Round(self, "x", "Отмена", self.hide, 34, "soft", "fg", "Отмена")
        self.yes = Round(self, "up", "Отправить", self.done, 34, "ac", "on", "Отправить")
        self.shut = Round(self, "x", "Закрыть", self.hide, 30)
        self.hide()

    def present(self, paths, who):
        self.paths = [p for p in paths if os.path.isfile(p)]
        if not self.paths:
            return False
        self.who = who
        self.rows = []
        for path in self.paths[:SHOWN]:
            thumb = QPixmap(path) if path.lower().endswith(PICTURES) else QPixmap()
            if not thumb.isNull():
                thumb = thumb.scaled(80, 80, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            self.rows.append((os.path.basename(path), weigh(os.path.getsize(path)), thumb))
        self.setGeometry(self.parentWidget().rect())
        self.arrange()
        self.show()
        self.raise_()
        appear(self)
        return True

    def done(self):
        self.hide()
        self.send(self.paths)

    def card(self):
        more = 22 if len(self.paths) > SHOWN else 0
        high = 66 + ROW * len(self.rows) + more + 62
        wide = min(360, self.width() - 24)
        return QRectF((self.width() - wide) / 2, (self.height() - high) / 2, wide, high)

    def arrange(self):
        card = self.card()
        x = card.right() - 18 - self.yes.width()
        self.yes.move(int(x), int(card.bottom() - 50))
        self.no.move(int(x - 8 - self.no.width()), int(card.bottom() - 50))
        self.shut.move(int(card.right()) - 44, int(card.y()) + 14)

    def resizeEvent(self, _):
        self.arrange()

    def mousePressEvent(self, _):
        pass

    def paintEvent(self, _):
        p = painter(self)
        p.fillRect(self.rect(), QColor(0, 0, 0, 130))
        card = self.card()
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(card, 22, 22)
        icon(p, "up", square(card.x() + 30, card.y() + 27, 18), T["ac"], 2.4)
        text(p, QRectF(card.x() + 48, card.y() + 16, card.width() - 100, 22), "Отправить " + self.who, 15, T["fg"], 800,
             align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        total = sum(os.path.getsize(path) for path in self.paths if os.path.isfile(path))
        text(p, QRectF(card.x() + 20, card.y() + 38, card.width() - 40, 16), f"Файлов: {len(self.paths)} · {weigh(total)}",
             11, T["mu"], 500, align=Qt.AlignLeft | Qt.AlignVCenter)
        y = card.y() + 66
        for name, size, thumb in self.rows:
            box = QRectF(card.x() + 20, y + 4, 44, 44)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            p.drawRoundedRect(box, 12, 12)
            if thumb.isNull():
                icon(p, "doc", square(box.center().x(), box.center().y(), 20), T["mu"])
            else:
                clip = QPainterPath()
                clip.addRoundedRect(box, 12, 12)
                p.save()
                p.setClipPath(clip)
                p.drawPixmap(box, thumb, QRectF((thumb.width() - 80) / 2, (thumb.height() - 80) / 2, 80, 80))
                p.restore()
            wide = card.width() - 96
            text(p, QRectF(box.right() + 12, y + 8, wide, 18), name, 12, T["fg"], 700,
                 align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
            text(p, QRectF(box.right() + 12, y + 28, wide, 16), size, 11, T["mu"], 500, align=Qt.AlignLeft | Qt.AlignVCenter)
            y += ROW
        if len(self.paths) > SHOWN:
            text(p, QRectF(card.x() + 20, y + 2, card.width() - 40, 18), f"и ещё {len(self.paths) - SHOWN}", 11, T["mu"],
                 700, align=Qt.AlignLeft | Qt.AlignVCenter)


class Chosen(QWidget):
    """Полоса вместо строки ввода, пока выбирают сообщения."""

    def __init__(self, parent, forward, remove, close):
        super().__init__(parent)
        self.count = 0
        self.close_ = Round(self, "x", "Закончить выбор", close, 32)
        self.forward = Round(self, "out", "Переслать", forward, 32, "soft", "fg", "Переслать")
        self.remove = Round(self, "trash", "Удалить у себя", remove, 32, "soft", "bad", "Удалить")
        self.remove.setToolTip("Удалить у себя")
        self.hide()

    def show_count(self, count):
        self.count = count
        for button in (self.forward, self.remove):
            button.setEnabled(count > 0)
            button.alpha = 1.0 if count else .45
            button.update()
        self.update()

    def resizeEvent(self, _):
        mid = (self.height() - 32) // 2
        self.close_.move(6, mid)
        x = self.width() - 8 - self.remove.width()
        self.remove.move(x, mid)
        self.forward.move(x - 8 - self.forward.width(), mid)

    def mousePressEvent(self, _):
        pass

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(QRectF(self.rect()), 16, 16)
        text(p, QRectF(46, 0, self.forward.x() - 52, self.height()), f"Выбрано: {self.count}", 13, T["fg"], 800,
             align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)


def swapped(made, word):
    """Сменился алфавит — это раскладка. Обычные опечатки в переписке не трогаем."""
    def cyrillic(s):
        return any("а" <= c <= "я" or c == "ё" for c in s.lower())
    return cyrillic(made) != cyrillic(word)


def unswitched(words, kazakh=False):
    """→ (начало слова, слово, как надо) для последнего слова, набранного не в той раскладке, или None."""
    from ..hotkey.spell import correct
    body = words.rstrip()
    start = body.rfind(" ") + 1
    word = body[start:]
    if len(word) < 2 or "://" in word or "@" in word or "\\" in word:
        return None
    before = body[:start].split()
    found = correct(word, kazakh, before[-1] if before else "")
    if not found or not swapped(found[0], word):
        return None
    return start, word, found[0]


class Glide(QObject):
    """Колесо мыши не прыгает по три строки, а плавно докатывает. Тачпад и так плавный — его не трогаем."""

    def __init__(self, area):
        super().__init__(area)
        self.bar, self.goal = area.verticalScrollBar(), 0
        self.move = QVariantAnimation(self)
        self.move.setDuration(260)
        self.move.setEasingCurve(QEasingCurve.OutCubic)
        self.move.valueChanged.connect(lambda value: self.bar.setValue(int(value)))
        area.viewport().installEventFilter(self)
        area.widget().installEventFilter(self)

    def eventFilter(self, _, event):
        if event.type() == QEvent.MouseButtonPress:
            self.move.stop()
        if event.type() != QEvent.Wheel or not event.pixelDelta().isNull() or event.modifiers():
            return False
        step = event.angleDelta().y()
        if not step:
            return False
        running = self.move.state() == QVariantAnimation.Running
        from_ = self.goal if running else self.bar.value()
        self.goal = max(self.bar.minimum(), min(self.bar.maximum(), int(from_ - step)))
        self.move.stop()
        self.move.setStartValue(self.bar.value())
        self.move.setEndValue(self.goal)
        self.move.start()
        event.accept()
        return True


class Wallpapers(QWidget):
    """Окно выбора обоев: щёлкнул — сразу за окном видно, что получилось."""
    COLS, ROWS = 6, 5

    def __init__(self, parent, current, choose, seen, set_seen):
        super().__init__(parent)
        self.current, self.choose, self.over = current, choose, None
        self.seen, self.set_seen, self.dragging = seen, set_seen, False
        self.setMouseTracking(True)
        self.shut = Round(self, "x", "Закрыть", self.hide, 30)
        self.hide()

    def present(self):
        self.setGeometry(self.parentWidget().rect())
        self.arrange()
        self.show()
        self.raise_()
        self.setFocus()
        appear(self)

    def tile(self):
        wide = max(36, int(min((self.width() - 80) / self.COLS - 10, ((self.height() - 174) / self.ROWS - 10) * .75, 72)))
        return wide, int(wide / .75)

    def card(self):
        wide, high = self.tile()
        w, h = self.COLS * (wide + 10) + 30, 60 + self.ROWS * (high + 10) + 54
        return QRectF((self.width() - w) / 2, (self.height() - h) / 2, w, h)

    def spot(self, n):
        card, (wide, high) = self.card(), self.tile()
        return QRectF(card.x() + 20 + (n % self.COLS) * (wide + 10), card.y() + 60 + (n // self.COLS) * (high + 10), wide, high)

    def track(self):
        card = self.card()
        return QRectF(card.x() + 130, card.bottom() - 30, card.width() - 130 - 72, 6)

    def pull(self, x):
        line = self.track()
        share = max(0.0, min(1.0, (x - line.x()) / line.width()))
        self.set_seen(round(walls.LOW + share * (walls.HIGH - walls.LOW)))
        self.update()

    def arrange(self):
        card = self.card()
        self.shut.move(int(card.right()) - 46, int(card.y()) + 16)

    def hideEvent(self, _):
        self.parentWidget().field.setFocus(Qt.OtherFocusReason)      # фокус не уезжает на соседнюю кнопку

    def resizeEvent(self, _):
        self.arrange()

    def at(self, point):
        return next((n for n in range(len(walls.WALLS)) if self.spot(n).contains(point)), None)

    def mouseMoveEvent(self, event):
        if self.dragging:
            return self.pull(event.position().x())
        self.over = self.at(event.position())
        grip = self.track().adjusted(-8, -12, 8, 12).contains(event.position())
        self.setCursor(Qt.PointingHandCursor if self.over is not None or grip else Qt.ArrowCursor)
        self.update()

    def mouseReleaseEvent(self, _):
        self.dragging = False

    def mousePressEvent(self, event):
        n = self.at(event.position())
        if self.track().adjusted(-8, -12, 8, 12).contains(event.position()):
            self.dragging = True
            self.pull(event.position().x())
        elif n is not None:
            self.choose(n)
            self.update()
        elif not self.card().contains(event.position()):
            self.hide()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.hide()

    def paintEvent(self, _):
        p = painter(self)
        p.fillRect(self.rect(), QColor(0, 0, 0, 110))
        card = self.card()
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(card, 22, 22)
        chosen = self.current()
        name = walls.WALLS[self.over if self.over is not None else chosen][0]
        icon(p, "photo", square(card.x() + 30, card.y() + 31, 18), T["ac"])
        text(p, QRectF(card.x() + 48, card.y() + 20, card.width() - 100, 22), f"Обои · {name}", 15, T["fg"], 800,
             align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        ratio = self.devicePixelRatioF()
        for n in range(len(walls.WALLS)):
            box = self.spot(n)
            clip = QPainterPath()
            clip.addRoundedRect(box, 12, 12)
            p.save()
            p.setClipPath(clip)
            p.fillRect(box, QColor(T["card"]))
            # миниатюра — уменьшенный настоящий экран, а не обрезок узора
            scale = box.width() / 108
            p.translate(box.topLeft())
            p.scale(scale, scale)
            for _ in range(4):           # в миниатюре узор накладываем несколько раз, чтобы его было видно
                p.drawPixmap(0, 0, walls.picture(n, 108, 144, ratio, walls.HIGH))
            p.restore()
            edge = T["ac"] if n == chosen else T["mu"] if n == self.over else T["line"]
            p.setPen(QPen(QColor(edge), 2.2 if n == chosen else 1))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(box, 12, 12)
        line, seen = self.track(), self.seen()
        share = (seen - walls.LOW) / (walls.HIGH - walls.LOW)
        icon(p, "eye", square(card.x() + 30, line.center().y(), 16), T["mu"])
        text(p, QRectF(card.x() + 46, line.center().y() - 10, 84, 20), "Видимость", 12, T["fg"], 700,
             align=Qt.AlignLeft | Qt.AlignVCenter)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(line, 3, 3)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(QRectF(line.x(), line.y(), line.width() * share, line.height()), 3, 3)
        p.setPen(QPen(QColor(T["ac"]), 2))
        p.setBrush(QColor(T["card"]))
        p.drawEllipse(square(line.x() + line.width() * share, line.center().y(), 16))
        text(p, QRectF(card.right() - 62, line.center().y() - 10, 44, 20), f"{seen}%", 12, T["mu"], 700,
             align=Qt.AlignRight | Qt.AlignVCenter)


class Flyer(QWidget):
    """«Из строки»: отправленное вырастает из поля ввода и летит на своё место."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.move_, self.k, self.done = None, 0.0, None
        self.hide()

    def fly(self, shot, start, goal, ground, done):
        self.finish()
        self.shot, self.start, self.goal, self.ground, self.done = shot, QRectF(start), QRectF(goal), ground, done
        self.setGeometry(self.parentWidget().rect())
        self.k = 0.0
        self.move_ = QVariantAnimation(self)
        self.move_.setDuration(380)
        self.move_.setStartValue(0.0)
        self.move_.setEndValue(1.0)
        self.move_.setEasingCurve(QEasingCurve.OutCubic)
        self.move_.valueChanged.connect(self.step)
        self.move_.finished.connect(self.finish)
        self.show()
        self.raise_()
        self.move_.start()

    def step(self, value):
        self.k = value
        self.update()

    def finish(self):
        if self.move_ is not None:
            move, self.move_ = self.move_, None
            move.stop()
        done, self.done = self.done, None
        self.hide()
        if done:
            done()

    def paintEvent(self, _):
        if self.move_ is None:
            return
        p = painter(self)
        k = self.k
        a, b = self.start, self.goal
        box = QRectF(a.x() + (b.x() - a.x()) * k, a.y() + (b.y() - a.y()) * k,
                     a.width() + (b.width() - a.width()) * k, a.height() + (b.height() - a.height()) * k)
        clip = QPainterPath()
        clip.addRoundedRect(box, 18, 18)
        p.setClipPath(clip)
        soft, ground = QColor(T["soft"]), QColor(self.ground)
        p.fillRect(box, QColor(*(round(x + (y - x) * k) for x, y in zip(soft.getRgb()[:3], ground.getRgb()[:3]))))
        p.drawPixmap(box.topLeft(), self.shot)
