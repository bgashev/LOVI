"""Детали «Описи»: паспорт архива, список с перетаскиванием, пустой экран и окошко с полем."""
import os

from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QCursor, QFontMetrics, QKeySequence, QPen
from PySide6.QtWidgets import (QAbstractButton, QAbstractItemView, QApplication, QHBoxLayout, QLineEdit,
                               QListWidget, QStyle, QStyledItemDelegate, QVBoxLayout, QWidget)

from ..loader import card
from ..parts import font
from ..screenrec.keys import ring
from ..screenrec.tiles import icon
from ..showcase import glass
from ..toolparts import painter
from ..typeface import DISPLAY
from ..widgets import T, label
from .pdfview import Cap
from .sheet import Sheet, pill

# вид файла для полосы «что внутри»: (подпись, цвет, расширения)
KINDS = {
    "video": ("Видео", "#6D7BD8", "mp4 mov mkv avi webm m4v mpg mpeg wmv flv"),
    "photo": ("Фото", "#2F9E6E", "jpg jpeg png gif webp tif tiff bmp heic psd raw cr2 nef svg"),
    "audio": ("Звук", "#C98A2B", "mp3 wav flac aac m4a ogg opus aiff wma mid"),
    "doc": ("Документы", "#8D857A", "pdf doc docx xls xlsx ppt pptx txt rtf odt csv md cdr ai eps"),
    "other": ("Остальное", "#BDB4A6", ""),
}
EXTENSIONS = {ext: key for key, (_, _, words) in KINDS.items() for ext in words.split()}
ROW = 52


def kind_name(name):
    return EXTENSIONS.get(os.path.splitext(name)[1].lower().lstrip("."), "other")


def display(size):
    item = font(size)
    item.setFamilies([DISPLAY, *item.families()])
    return item


class Card(QWidget):
    """Карточка с мягкой тенью; содержимое кладётся в self.box."""

    def __init__(self, margins=(16, 14, 16, 14), horizontal=False):
        super().__init__()
        self.box = QHBoxLayout(self) if horizontal else QVBoxLayout(self)
        self.box.setContentsMargins(*margins)
        self.box.setSpacing(8)

    def paintEvent(self, _):
        p = painter(self)
        card(p, QRectF(self.rect()).adjusted(6, 6, -6, -6), 22)


class Passport(QWidget):
    """Паспорт архива: стеклянная коробка, что внутри по весу и сколько занимает сам архив."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(100)
        self.title, self.note, self.mix, self.weight, self.saved = "", "", [], "", ""

    def set(self, title, note, mix=(), weight="", saved=""):
        """mix: [(вид, байты, подпись размера)] по убыванию."""
        self.title, self.note, self.mix = title, note, list(mix)
        self.weight, self.saved = weight, saved
        self.setAccessibleName(f"{title}. {note}")
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        box = QRectF(self.rect()).adjusted(6, 6, -6, -6)
        card(p, box, 22)
        p.drawImage(QRectF(box.left() + 8, box.top() + 7, 74, 74),
                    glass("arc_box", "img", True, False))
        right = 120 if self.weight else 18
        names = min(210.0, max(130.0, box.width() * .26))
        left = box.left() + 90
        p.setFont(display(15))
        p.setPen(QColor(T["fg"]))
        words = p.fontMetrics()
        p.drawText(QRectF(left, box.top() + 23, names, 22), Qt.AlignVCenter,
                   words.elidedText(self.title, Qt.ElideMiddle, int(names)))
        p.setFont(font(11, False))
        p.setPen(QColor(T["mu"]))
        bar_left = left + names + 18
        wide = box.right() - right - bar_left
        note_wide = names if self.mix else box.right() - left - 18
        p.drawText(QRectF(left, box.top() + 46, note_wide, 18), Qt.AlignVCenter,
                   p.fontMetrics().elidedText(self.note, Qt.ElideRight, int(note_wide)))
        if self.weight:
            area = QRectF(box.right() - 118, box.top() + 18, 100, 30)
            p.setFont(display(20))
            p.setPen(QColor(T["fg"]))
            p.drawText(area, Qt.AlignRight | Qt.AlignVCenter, self.weight)
            p.setFont(font(11, False))
            p.setPen(QColor(T["mu"]))
            p.drawText(area.translated(0, 28), Qt.AlignRight | Qt.AlignVCenter, self.saved)
        total = sum(part[1] for part in self.mix)
        if not total or wide < 120:
            return
        x, gap = bar_left, 3
        room = wide - gap * (len(self.mix) - 1) - 6 * len(self.mix)
        p.setPen(Qt.NoPen)
        for key, size, _text in self.mix:
            length = 6 + room * size / total
            p.setBrush(QColor(KINDS[key][1]))
            p.drawRoundedRect(QRectF(x, box.top() + 26, length, 10), 5, 5)
            x += length + gap
        p.setFont(font(11, False))
        words, x = p.fontMetrics(), bar_left
        for key, _size, text in self.mix:
            line = f"{KINDS[key][0]} {text}"
            length = words.horizontalAdvance(line) + 26
            if x + length > bar_left + wide + 10:
                break
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(KINDS[key][1]))
            p.drawEllipse(QPointF(x + 4, box.top() + 55), 4, 4)
            p.setPen(QColor(T["mu"]))
            p.drawText(QRectF(x + 13, box.top() + 46, length, 18), Qt.AlignVCenter, line)
            x += length


class RowPaint(QStyledItemDelegate):
    """Строка списка: значок, имя, полоска веса, размер. Данные — словарь в Qt.UserRole."""

    def __init__(self, view):
        super().__init__(view)
        self.view = view

    def sizeHint(self, option, index):
        return QSize(200, ROW)

    def paint(self, p, option, index):
        data = index.data(Qt.UserRole)
        p.save()
        p.setRenderHint(p.RenderHint.Antialiasing)
        box = QRectF(option.rect).adjusted(2, 2, -2, -2)
        chosen = bool(option.state & QStyle.State_Selected)
        aimed = self.view.aim == index.row()
        p.setPen(Qt.NoPen)
        if aimed:
            tint = QColor(T["ac"])
            tint.setAlphaF(.18)
            p.setBrush(tint)
            p.drawRoundedRect(box, 14, 14)
        elif option.state & QStyle.State_MouseOver:
            p.setBrush(QColor(T["bg"]))
            p.drawRoundedRect(box, 14, 14)
        if chosen or aimed:
            p.setPen(QPen(QColor(T["ac"]), 1.8))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(box.adjusted(1, 1, -1, -1), 13, 13)
        folder = data["folder"]
        face = QRectF(box.left() + 8, box.center().y() - 17, 34, 34)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"] if folder else KINDS[kind_name(data["title"])][1]))
        p.drawRoundedRect(face, 11, 11)
        icon(p, "folder" if folder else "file", face.center(), T["ac"] if folder else "#FFFFFF", 18)
        arrow = 30 if data.get("share") is not None else 4
        size_left = box.right() - arrow - 104
        bar = data.get("share") is not None and box.width() > 520
        name_end = size_left - (150 if bar else 10)
        left = face.right() + 12
        room = int(max(40, name_end - left))
        p.setFont(font(13))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(left, box.top() + 6, room, 19), Qt.AlignVCenter,
                   p.fontMetrics().elidedText(data["title"], Qt.ElideMiddle, room))
        p.setFont(font(11, False))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(left, box.top() + 25, room, 17), Qt.AlignVCenter,
                   p.fontMetrics().elidedText(data["note"], Qt.ElideMiddle, room))
        if bar:
            track = QRectF(size_left - 138, box.center().y() - 3, 120, 6)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            p.drawRoundedRect(track, 3, 3)
            tone = QColor(T["mu"])
            tone.setAlpha(150)
            p.setBrush(tone)
            p.drawRoundedRect(QRectF(track.left(), track.top(), max(6, 120 * data["share"]), 6), 3, 3)
        p.setFont(font(13))
        p.setPen(QColor(T["fg"]))
        top = 6 if data.get("packed") else 16
        p.drawText(QRectF(size_left, box.top() + top, 100, 19), Qt.AlignRight | Qt.AlignVCenter,
                   data["size"])
        if data.get("packed"):
            p.setFont(font(11, False))
            p.setPen(QColor(T["mu"]))
            p.drawText(QRectF(size_left, box.top() + 25, 100, 17), Qt.AlignRight | Qt.AlignVCenter,
                       data["packed"])
        if data.get("arrow"):
            icon(p, "right", QPointF(box.right() - 16, box.center().y()), T["fg"], 18)
        p.restore()


class Ghost(QWidget):
    """Метка у курсора, пока тащим внутри окна."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.text = ""
        self.hide()

    def follow(self, text, at):
        self.text = text
        self.resize(min(260, QFontMetrics(font(11)).horizontalAdvance(text) + 28), 30)
        self.move(at + QPoint(14, 10))
        self.show()
        self.raise_()
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(QRectF(self.rect()), 15, 15)
        p.setPen(QColor("#FFFFFF"))
        p.setFont(font(11))
        p.drawText(QRectF(self.rect()).adjusted(12, 0, -12, 0), Qt.AlignVCenter,
                   p.fontMetrics().elidedText(self.text, Qt.ElideMiddle, self.width() - 24))


class Contents(QListWidget):
    """Список. Пока тащат внутри окна — это перекладывание по архиву (без распаковки);
    как только курсор ушёл за окно, выбранное достаётся и тащится в систему файлом."""
    enter = Signal(str)

    def __init__(self, viewer):
        super().__init__()
        self.viewer = viewer
        self.aim = -1              # строка-папка под курсором при перетаскивании
        self.press, self.carrying, self.later = None, False, None
        self.setItemDelegate(RowPaint(self))
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setUniformItemSizes(True)
        self.setMouseTracking(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setAcceptDrops(False)
        self.viewport().setAcceptDrops(False)

    def data_at(self, row):
        item = self.item(row)
        return item.data(Qt.UserRole) if item else None

    def picked(self):
        return [i.data(Qt.UserRole) for i in self.selectedItems()]

    def set_aim(self, row):
        if row != self.aim:
            self.aim = row
            self.viewport().update()

    def folder_row(self, at):
        """Строка-папка под точкой (в координатах списка), которую не тащат саму."""
        item = self.itemAt(at)
        if item is None or not item.data(Qt.UserRole)["folder"] or (self.carrying and item.isSelected()):
            return -1
        return self.row(item)

    def mousePressEvent(self, event):
        at = event.position().toPoint()
        item = self.itemAt(at)
        self.press, self.carrying, self.later = None, False, None
        if event.button() == Qt.LeftButton and item is not None:
            data = item.data(Qt.UserRole)
            if data.get("arrow") and at.x() > self.viewport().width() - 40:
                return self.enter.emit(data["full"])
            self.press = at
            if item.isSelected() and not event.modifiers():
                self.later = item  # выделение не сбрасываем: возможно, тащат всю пачку
                return
        elif item is None:
            self.clearSelection()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.press is None or not event.buttons() & Qt.LeftButton:
            return super().mouseMoveEvent(event)
        at = event.position().toPoint()
        if not self.carrying:
            if (at - self.press).manhattanLength() < QApplication.startDragDistance():
                return
            if not self.selectedItems():
                return
            self.carrying = True
        window = self.viewer
        where = window.mapFromGlobal(QCursor.pos())
        if not window.rect().contains(where):
            self.drop_carry()
            return window.drag_out()
        picked = self.picked()
        text = picked[0]["title"] if len(picked) == 1 else f"Выбрано: {len(picked)}"
        window.ghost.follow(text, where)
        window.aim_at(where)

    def drop_carry(self):
        self.press, self.carrying, self.later = None, False, None
        self.viewer.ghost.hide()
        self.viewer.aim_at(None)

    def mouseReleaseEvent(self, event):
        if self.carrying:
            target = self.viewer.aim_at(self.viewer.mapFromGlobal(QCursor.pos()))
            names = [d["full"] for d in self.picked()]
            self.drop_carry()
            if target is not None:
                self.viewer.move_to(names, target)
            return
        if self.later is not None:
            later, self.later = self.later, None
            self.clearSelection()
            later.setSelected(True)
        self.press = None
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Delete:
            return self.viewer.delete_chosen()
        if event.key() == Qt.Key_F2:
            return self.viewer.rename_chosen()
        if event.matches(QKeySequence.Copy):
            return self.viewer.copy_chosen()
        if event.matches(QKeySequence.Paste):
            return self.viewer.paste()
        if event.key() == Qt.Key_Backspace:
            return self.viewer.up()
        super().keyPressEvent(event)


class Go(QAbstractButton):
    """Коралловая главная кнопка по ширине подписи."""

    def __init__(self, mark, text, slot):
        super().__init__()
        self.mark = mark
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover)
        self.say(text)
        self.clicked.connect(lambda _=False: slot())

    def say(self, text):
        self.setText(text)
        self.setAccessibleName(text)
        self.setFixedSize(QFontMetrics(font(13)).horizontalAdvance(text) + 66, 44)
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        p.setOpacity(1.0 if self.isEnabled() else .45)
        box = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac2"] if self.underMouse() else T["ac"]))
        p.drawRoundedRect(box, 22, 22)
        p.setFont(font(13))
        words = p.fontMetrics().horizontalAdvance(self.text())
        left = box.center().x() - (words + 26) / 2
        icon(p, self.mark, QPointF(left + 9, box.center().y()), "#FFFFFF", 18)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(QRectF(left + 26, 0, words + 6, self.height()), Qt.AlignVCenter, self.text())
        if self.hasFocus():
            ring(p, box, 22)


class Hollow(QWidget):
    """Пустой экран: что бросить и капсула с действиями."""

    def __init__(self, items):
        super().__init__()
        self.title, self.note = "", ""
        self.cap = Cap(self)
        self.cap.add(*items)
        self.cap.fit()

    def say(self, title, note):
        self.title, self.note = title, note
        self.update()

    def resizeEvent(self, _):
        self.cap.fit()
        self.cap.move((self.width() - self.cap.width()) // 2, self.height() // 2 + 76)

    def paintEvent(self, _):
        p = painter(self)
        box = QRectF(self.rect()).adjusted(6, 6, -6, -6)
        card(p, box, 22)
        middle = self.height() / 2
        p.drawImage(QRectF(self.width() / 2 - 62, middle - 126, 124, 124),
                    glass("arc_box", "img", True, False))
        p.setFont(display(24))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(20, middle + 6, self.width() - 40, 34), Qt.AlignCenter, self.title)
        p.setFont(font(13, False))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(20, middle + 42, self.width() - 40, 22), Qt.AlignCenter, self.note)


def entry(parent, title, note, value="", secret=False, ok="Готово", mark="arc_box"):
    """Окошко с одним полем: имя или пароль. → строка или None."""
    box = Sheet(parent, title, 420, mark, note)
    field = QLineEdit(value)
    if secret:
        field.setEchoMode(QLineEdit.Password)
    field.setStyleSheet(f"QLineEdit {{ background: {T['soft']}; color: {T['fg']}; border: none; "
                        "border-radius: 19px; min-height: 38px; padding: 0 14px; }")
    box.body.addWidget(field)
    box.foot(label(""), pill("Отмена", box.reject), pill(ok, box.accept, "go"))
    field.returnPressed.connect(box.accept)
    field.setFocus()
    if value:
        field.setSelection(0, len(os.path.splitext(value)[0]) or len(value))
    return field.text() if box.exec() and field.text() else None
