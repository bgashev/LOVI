"""Превью перед отправкой, панель выбранных сообщений и починка раскладки в поле ввода."""
import os

from PySide6.QtCore import QEasingCurve, QEvent, QObject, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from ..studio import text
from ..toolparts import painter
from ..widgets import T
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
        text(p, QRectF(card.x() + 20, card.y() + 16, card.width() - 40, 22), "Отправить " + self.who, 15, T["fg"], 800,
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
                from PySide6.QtGui import QPainterPath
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
