"""Плашки LOVI Drop по эталону инструментов.

ClipCard   — «Ты скопировал ссылку/текст» над полкой: взять из буфера одним нажатием.
PasteSheet — вставка или набор текста: как текст или как файл .txt, «Добавить на полку».
Arrived    — «Карточка в углу» у получателя: что пришло и что с ним сделать.

Общее у всех: стеклянная плита, слева небольшая иллюстрация-плитка с матовым стеклом,
действия собраны на одной прохладной серой капсуле, значки вместо слов, главная кнопка —
акцентная пилюля со значком."""
import os
import time
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (QColor, QDesktopServices, QFont, QFontMetrics, QGuiApplication, QIcon,
                           QLinearGradient, QPainter, QPainterPath, QPen, QPixmap)
from PySide6.QtWidgets import QApplication, QMenu, QPlainTextEdit, QWidget

from . import dropclip
from .llm.lens import draw, slab
from .parts import font
from .widgets import T, animate, round_menu

ROUND = 32      # круглая кнопка-значок на капсуле
PAD = 4         # поле капсулы вокруг кнопок


def colour(name, alpha=1.0):
    c = QColor(T[name] if name in T else name)
    c.setAlphaF(alpha)
    return c


def night():
    return QColor(T["bg"]).lightness() < 128


def cool():
    """Подложка групп эталона: та же, что у капсул всех инструментов."""
    from .voiceparts import cool as same
    return same()


def fill():
    """Заливка внутри плашки: в светлой теме легче подложки."""
    from .voiceparts import fill as same
    return same()


def weighted(size, weight):
    item = font(size)
    item.setWeight(weight)
    return item


def menu_icon(name, size=16):
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.fill(Qt.transparent)
    p = QPainter(pixmap)
    draw(p, name, QPointF(size, size), size * 2, colour("fg"), 3.4)
    p.end()
    pixmap.setDevicePixelRatio(2)
    return QIcon(pixmap)


def size_text(size):
    for unit in ("Б", "КБ", "МБ"):
        if size < 1000:
            return f"{size:.0f} {unit}"
        size /= 1024
    return f"{size:.1f}".replace(".", ",") + " ГБ"


# --- иллюстрация: плитка с матовым стеклом ---
def kind_tint(path):
    kind = dropclip.kind_of(path)
    if kind == "link":
        return "link", QColor(dropclip.LINK_COLOUR), ""
    if kind == "text":
        return "text", QColor(dropclip.TEXT_COLOUR), ""
    from .dropbar import tile_of  # полка знает цвета типов файлов
    label, tint = tile_of(path)
    return ("folder" if os.path.isdir(path) else "file"), tint, label


def tile(p, rect, icon, tint, label="", count=1):
    """Цветная плитка: мягкий градиент, матовая полоса стекла сверху, белый значок или подпись.
    Для нескольких файлов за ней веером ещё две."""
    p.save()
    p.setPen(Qt.NoPen)
    radius = rect.width() * .28
    if count > 1:
        for step, turn, shift in ((2, 13, QPointF(7, -3)), (1, -10, QPointF(-6, -2))):
            if count == 2 and step == 2:
                continue
            back = QColor(tint).lighter(108 + 10 * step)
            back.setAlphaF(.55 if step == 2 else .8)
            p.save()
            p.translate(rect.center() + shift)
            p.rotate(turn)
            p.translate(-rect.center())
            p.setBrush(back)
            p.drawRoundedRect(rect.adjusted(2, 2, -2, -2), radius, radius)
            p.restore()
    shade = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    shade.setColorAt(0, QColor(tint).lighter(122))
    shade.setColorAt(1, QColor(tint).darker(108))
    p.setBrush(shade)
    p.drawRoundedRect(rect, radius, radius)
    glassy = QPainterPath()
    glassy.addRoundedRect(rect, radius, radius)
    p.setClipPath(glassy)
    p.setBrush(QColor(255, 255, 255, 46))
    p.drawRect(QRectF(rect.left(), rect.top(), rect.width(), rect.height() * .46))
    p.setClipping(False)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(255, 255, 255, 70), 1))
    p.drawRoundedRect(rect.adjusted(.5, .5, -.5, -.5), radius, radius)
    white = QColor("#ffffff")
    if count > 1:
        p.setPen(white)
        p.setFont(weighted(int(rect.height() * .36), QFont.ExtraBold))
        p.drawText(rect, Qt.AlignCenter, str(count) if count < 100 else "99+")
    elif label:
        p.setPen(white)
        p.setFont(weighted(max(9, int(rect.height() * .24)), QFont.ExtraBold))
        p.drawText(rect, Qt.AlignCenter, label)
    else:
        draw(p, icon, rect.center(), rect.height() * .5, white, 2.0)
    p.restore()


# --- плашка с капсулой действий ---
class ActionCard(QWidget):
    """Карточка, у которой действия нарисованы на одной капсуле внизу справа.

    actions: [(ключ, значок, подсказка, подпись)] — подпись есть только у главной кнопки."""
    acted = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.actions, self.hot, self.down, self.closing = [], None, None, False
        self.setMouseTracking(True)
        self.setAttribute(Qt.WA_Hover)

    # размеры
    @staticmethod
    def main_width(label):
        return QFontMetrics(weighted(13, QFont.DemiBold)).horizontalAdvance(label) + 46

    def capsule_size(self):
        wide = PAD * 2
        for _, _, _, label in self.actions:
            wide += self.main_width(label) if label else ROUND
        wide += PAD * max(0, len(self.actions) - 1)
        return wide, ROUND + PAD * 2

    def capsule_rect(self):
        """Переопределяется: где стоит капсула."""
        return QRectF()

    def action_boxes(self):
        cap = self.capsule_rect()
        x, out = cap.left() + PAD, []
        for key, icon, tip, label in self.actions:
            wide = self.main_width(label) if label else ROUND
            out.append((key, icon, tip, label, QRectF(x, cap.top() + PAD, wide, ROUND)))
            x += wide + PAD
        return out

    def action_at(self, point):
        return next((key for key, _, _, _, box in self.action_boxes() if box.contains(point)), None)

    def extra_at(self, point):
        """Другие нажимаемые места карточки (крестик и т. п.)."""
        return None

    # мышь
    def mouseMoveEvent(self, event):
        point = event.position()
        hot = self.action_at(point) or self.extra_at(point)
        if hot != self.hot:
            self.hot = hot
            tip = next((t for k, _, t, _, _ in self.action_boxes() if k == hot), "")
            self.setToolTip(tip or self.extra_tip(hot))
            self.setCursor(Qt.PointingHandCursor if hot else Qt.ArrowCursor)
            self.update()

    def extra_tip(self, key):
        return ""

    def leaveEvent(self, event):
        self.hot = None
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        self.down = self.action_at(event.position()) or self.extra_at(event.position())
        event.accept()

    def mouseReleaseEvent(self, event):
        key = self.action_at(event.position()) or self.extra_at(event.position())
        if event.button() == Qt.LeftButton and key and key == self.down and not self.closing:
            self.act(key)
        self.down = None

    def act(self, key):
        self.acted.emit(key)

    # рисование
    def paint_actions(self, p):
        cap = self.capsule_rect()
        p.save()
        p.setPen(Qt.NoPen)
        p.setBrush(cool())
        p.drawRoundedRect(cap, cap.height() / 2, cap.height() / 2)
        for key, icon, _, label, box in self.action_boxes():
            hot = self.hot == key
            if label:
                accent = colour("ac")
                if hot:
                    accent = accent.lighter(108)
                p.setBrush(accent)
                p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
                draw(p, icon, QPointF(box.left() + 20, box.center().y()), 17, colour("on"), 2.0)
                p.setPen(colour("on"))
                p.setFont(weighted(13, QFont.DemiBold))
                p.drawText(box.adjusted(32, 0, -14, 0), Qt.AlignLeft | Qt.AlignVCenter, label)
                p.setPen(Qt.NoPen)
            else:
                if hot:
                    p.setBrush(fill().lighter(112) if night() else QColor(T["card"]))
                    p.drawEllipse(box)
                draw(p, icon, box.center(), 17, colour("fg" if hot else "mu"), 2.0)
        p.restore()


def shadow(p, card, radius, strength=1.0):
    p.save()
    p.setPen(Qt.NoPen)
    for step in range(1, 15):
        p.setBrush(QColor(0, 0, 0, int(3 * strength)))
        p.drawRoundedRect(card.adjusted(-step, -step + 6, step, step + 6), radius + step, radius + step)
    p.restore()


# --- A · «Ты скопировал ссылку» ---
class ClipCard(ActionCard):
    """Над полкой LOVI Drop: в буфере ссылка или текст — взять одним нажатием."""
    HIGH, EDGE = 64, 14

    def __init__(self, parent):
        super().__init__(parent)
        self.kind, self.body, self.shown = "link", "", 0.0
        self.actions = [("no", "close", "Не надо", ""), ("add", "plus", "Добавить на полку", "Добавить")]
        self.setAccessibleName("Содержимое буфера обмена")
        self.hide()

    def offer(self, kind, body):
        self.kind, self.body = kind, body
        self.closing = False
        self.place()
        self.show()
        self.raise_()
        animate(self, self.shown, 1.0, 320, self.set_shown)

    def set_shown(self, value):
        self.shown = value
        self.update()

    def dismiss(self):
        if self.isHidden() or self.closing:
            return
        self.closing = True
        animate(self, self.shown, 0.0, 200, self.set_shown, QEasingCurve.InCubic, self.hide)

    def title(self):
        return "Ты скопировал ссылку" if self.kind == "link" else "Ты скопировал текст"

    def note(self):
        return dropclip.preview(self.body, 60)

    def text_width(self):
        top = QFontMetrics(weighted(14, QFont.DemiBold)).horizontalAdvance(self.title())
        low = QFontMetrics(font(12, False)).horizontalAdvance(self.note())
        return max(150, min(260, max(top, low)))

    def place(self):
        cap_w, _ = self.capsule_size()
        wide = 12 + 40 + 12 + self.text_width() + 14 + cap_w + 12 + 2 * self.EDGE
        high = self.HIGH + 2 * self.EDGE
        host = self.parentWidget()
        shelf = getattr(host, "shelf", None)
        bottom = shelf.geometry().top() + 2 if shelf else host.height() - 90
        self.setGeometry(round((host.width() - wide) / 2), round(bottom - high), round(wide), high)

    def card(self):
        return QRectF(self.EDGE, self.EDGE, self.width() - 2 * self.EDGE, self.HIGH)

    def capsule_rect(self):
        card = self.card()
        wide, high = self.capsule_size()
        return QRectF(card.right() - 12 - wide, card.center().y() - high / 2, wide, high)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        k = self.shown
        p.setOpacity(min(1.0, k * 1.4))
        p.translate(0, 14 * (1 - k))
        card = self.card()
        radius = card.height() / 2
        shadow(p, card, radius, .8)
        slab(p, card, radius)
        icon = "link" if self.kind == "link" else "text"
        tint = QColor(dropclip.LINK_COLOUR if self.kind == "link" else dropclip.TEXT_COLOUR)
        tile(p, QRectF(card.left() + 12, card.center().y() - 20, 40, 40), icon, tint)
        left = card.left() + 64
        wide = self.text_width()
        p.setPen(colour("fg"))
        p.setFont(weighted(14, QFont.DemiBold))
        p.drawText(QRectF(left, card.top() + 13, wide, 20), Qt.AlignLeft | Qt.AlignVCenter, self.title())
        p.setPen(colour("mu"))
        p.setFont(font(12, False))
        short = p.fontMetrics().elidedText(self.note(), Qt.ElideRight, int(wide))
        p.drawText(QRectF(left, card.top() + 33, wide, 18), Qt.AlignLeft | Qt.AlignVCenter, short)
        self.paint_actions(p)


# --- B · вставка и набор текста ---
class Toggle:
    """Переключатель из двух кнопок на прохладной подложке, по ширине подписей."""

    def __init__(self, options):
        self.options, self.index = options, 0

    def boxes(self, origin):
        metrics = QFontMetrics(weighted(12, QFont.DemiBold))
        x, out = origin.x() + 3, []
        for text in self.options:
            wide = metrics.horizontalAdvance(text) + 28
            out.append(QRectF(x, origin.y() + 3, wide, 28))
            x += wide
        return out

    def rect(self, origin):
        boxes = self.boxes(origin)
        return QRectF(origin.x(), origin.y(), boxes[-1].right() - origin.x() + 3, 34)

    def paint(self, p, origin, hot=None):
        p.save()
        p.setPen(Qt.NoPen)
        p.setBrush(cool())
        whole = self.rect(origin)
        p.drawRoundedRect(whole, 17, 17)
        for number, (box, text) in enumerate(zip(self.boxes(origin), self.options)):
            if number == self.index:
                p.setPen(Qt.NoPen)
                p.setBrush(fill().lighter(118) if night() else QColor(T["card"]))
                p.drawRoundedRect(box, 14, 14)
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(colour("ac", .5), 1.6))  # выбранное: тонкий контур вполсилы акцента
                p.drawRoundedRect(box.adjusted(.8, .8, -.8, -.8), 13, 13)
            p.setPen(colour("fg" if number == self.index or hot == number else "mu"))
            p.setFont(weighted(12, QFont.DemiBold))
            p.drawText(box, Qt.AlignCenter, text)
        p.restore()


class PasteSheet(ActionCard):
    """Лист поверх экрана LOVI Drop: правка текста перед отправкой, как текст или как .txt."""
    added = Signal(list)
    WIDE, HIGH = 460, 330

    def __init__(self, parent):
        super().__init__(parent)
        self.shown, self.mode = 0.0, Toggle(("Как текст", "Как файл .txt"))
        self.heading = "Вставить из буфера"
        self.actions = [("no", "close", "Отмена", ""), ("add", "plus", "Добавить на полку", "Добавить на полку")]
        self.editor = QPlainTextEdit(self)
        self.editor.setPlaceholderText("Напиши или вставь текст…")
        self.editor.setFrameShape(QPlainTextEdit.NoFrame)
        self.editor.textChanged.connect(self.update)
        self.setAccessibleName("Текст для LOVI Drop")
        self.setFocusPolicy(Qt.StrongFocus)
        self.hide()

    def open(self, text="", heading="Вставить из буфера"):
        self.heading, self.closing = heading, False
        self.editor.setPlainText(text)
        self.mode.index = 0
        self.restyle()
        self.place()
        self.show()
        self.raise_()
        self.editor.setFocus()
        self.editor.moveCursor(self.editor.textCursor().MoveOperation.End)
        animate(self, self.shown, 1.0, 300, self.set_shown)

    def restyle(self):
        back = fill()
        self.editor.setStyleSheet(
            f"QPlainTextEdit {{ background: rgba({back.red()},{back.green()},{back.blue()},255); "
            f"color: {T['fg']}; border: none; border-radius: 16px; padding: 10px 12px; "
            "font-size: 14px; }")

    def set_shown(self, value):
        self.shown = value
        self.editor.setVisible(value > .6)
        self.update()

    def dismiss(self):
        if self.isHidden() or self.closing:
            return
        self.closing = True
        self.editor.hide()
        animate(self, self.shown, 0.0, 180, self.set_shown, QEasingCurve.InCubic, self.gone)

    def gone(self):
        self.hide()
        if self.parentWidget():
            self.parentWidget().setFocus()

    def place(self):
        host = self.parentWidget()
        self.setGeometry(host.rect())
        card = self.card()
        self.editor.setGeometry(round(card.left() + 18), round(card.top() + 66),
                                round(card.width() - 36), round(card.height() - 66 - 72))

    def resizeEvent(self, _):
        if self.isVisible():
            self.place()

    def card(self):
        return QRectF((self.width() - self.WIDE) / 2, (self.height() - self.HIGH) / 2 - 20,
                      self.WIDE, self.HIGH)

    def capsule_rect(self):
        card = self.card()
        wide, high = self.capsule_size()
        return QRectF(card.right() - 16 - wide, card.bottom() - 16 - high, wide, high)

    def toggle_origin(self):
        card = self.card()
        return QPointF(card.left() + 18, self.capsule_rect().center().y() - 17)

    def extra_at(self, point):
        for number, box in enumerate(self.mode.boxes(self.toggle_origin())):
            if box.contains(point):
                return f"mode{number}"
        if not self.card().contains(point):
            return "outside"
        return None

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        if self.hot == "outside":
            self.setCursor(Qt.ArrowCursor)

    def act(self, key):
        if key.startswith("mode"):
            self.mode.index = int(key[4:])
            return self.update()
        if key == "add":
            files = dropclip.from_text(self.editor.toPlainText(), plain=self.mode.index == 1)
            if not files:
                return self.editor.setFocus()
            self.added.emit(files)
        self.dismiss()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            return self.dismiss()
        if event.key() in (Qt.Key_Return, Qt.Key_Enter) and event.modifiers() & Qt.ControlModifier:
            return self.act("add")
        super().keyPressEvent(event)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        k = self.shown
        p.fillRect(self.rect(), QColor(0, 0, 0, int(70 * k)))
        p.setOpacity(min(1.0, k * 1.3))
        card = self.card()
        p.translate(card.center())
        p.scale(.96 + .04 * k, .96 + .04 * k)
        p.translate(-card.center())
        shadow(p, card, 28)
        slab(p, card, 28)
        p.setPen(Qt.NoPen)
        p.setBrush(colour("card", .55 if night() else .7))
        p.drawRoundedRect(card.adjusted(1, 1, -1, -1), 27, 27)
        tile(p, QRectF(card.left() + 18, card.top() + 16, 36, 36), "text", QColor(dropclip.TEXT_COLOUR))
        p.setPen(colour("fg"))
        p.setFont(weighted(16, QFont.Bold))
        p.drawText(QRectF(card.left() + 66, card.top() + 16, 260, 20), Qt.AlignLeft | Qt.AlignVCenter,
                   self.heading)
        count = len(self.editor.toPlainText())
        p.setPen(colour("mu"))
        p.setFont(font(12, False))
        under = "уйдёт карточкой «Скопировать текст»" if self.mode.index == 0 else "уйдёт файлом «Заметка.txt»"
        p.drawText(QRectF(card.left() + 66, card.top() + 36, 300, 18), Qt.AlignLeft | Qt.AlignVCenter,
                   f"{count} зн. · {under}")
        hot = int(self.hot[4:]) if isinstance(self.hot, str) and self.hot.startswith("mode") else None
        self.mode.paint(p, self.toggle_origin(), hot)
        self.paint_actions(p)


def add_menu(parent, at, clip_kind):
    """Меню круглой «+»: файлы, буфер, свой текст. Возвращает ключ или None."""
    menu = round_menu(QMenu(parent))
    menu.addAction(menu_icon("file"), "Файлы…").setData("files")
    label = {"link": "Из буфера: ссылка", "text": "Из буфера: текст"}.get(clip_kind, "Из буфера")
    clip = menu.addAction(menu_icon("copy"), f"{label}\tCtrl+V")
    clip.setData("clip")
    clip.setEnabled(bool(clip_kind))
    menu.addAction(menu_icon("text"), "Написать текст…").setData("write")
    picked = menu.exec(at)
    return picked.data() if picked else None


# --- получатель: «Карточка в углу» ---
class Arrived(ActionCard):
    """Пришло по LOVI Drop. Сама уходит через 9 секунд, под курсором ждёт."""
    WIDE, EDGE, LIFE = 344, 22, 9.0

    def __init__(self, host, paths, name, on_close=None):
        super().__init__(host)
        self.host, self.paths, self.who = host, list(paths), name or "соседа"
        self.on_close = on_close
        self.shown, self.spent, self.copied = 0.0, 0.0, False
        self.last = time.monotonic()
        first = self.paths[0]
        self.kind = dropclip.kind_of(first) if len(self.paths) == 1 else "many"
        self.text = dropclip.read_text(first, 4000) if self.kind == "text" else ""
        self.url = dropclip.read_link(first) if self.kind == "link" else ""
        if self.kind == "link" and not self.url:
            self.kind = "file"   # ярлык без http(s): просто файл
        self.actions = {
            "file": [("reveal", "folder", "Показать в папке", ""), ("open", "open", "Открыть файл", "Открыть")],
            "many": [("list", "list", "Что пришло", ""), ("folder", "folder", "Открыть папку", "Открыть папку")],
            "link": [("copy", "copy", "Скопировать ссылку", ""), ("open", "open", "Открыть в браузере", "Открыть")],
            "text": [("open", "file", "Открыть как файл", ""), ("copy", "copy", "Скопировать текст", "Скопировать")],
        }[self.kind]
        self.setAccessibleName(f"LOVI Drop: пришло от «{self.who}»")
        away = not host.isVisible() or host.isMinimized()
        if away:  # LOVI в трее: карточка сама в углу экрана
            self.setParent(None)
            self.setWindowFlags(Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
            self.setAttribute(Qt.WA_TranslucentBackground)
            self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setFixedSize(self.WIDE + 2 * self.EDGE, self.card_high() + 2 * self.EDGE)
        screen = QApplication.primaryScreen() if away else None
        if screen:
            area = screen.availableGeometry()
            self.move(area.right() - self.width() + 4, area.bottom() - self.height() + 4)
        else:
            bottom = host.height() + 4
            radar = getattr(host, "radar", None)
            if radar is not None and not radar.isHidden():   # над полкой LOVI Drop, не поверх неё
                bottom = min(bottom, radar.shelf.geometry().top() + 4)
            self.move(host.width() - self.width() + 4, bottom - self.height())
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(33)
        self.show()
        self.raise_()
        animate(self, 0.0, 1.0, 380, self.set_shown)

    # размеры
    def card_high(self):
        return 16 + 44 + (12 + 62 if self.kind == "text" else 0) + 14 + ROUND + 2 * PAD + 16

    def card(self):
        return QRectF(self.EDGE, self.EDGE, self.WIDE, self.card_high())

    def capsule_rect(self):
        card = self.card()
        wide, high = self.capsule_size()
        return QRectF(card.right() - 16 - wide, card.bottom() - 16 - high, wide, high)

    def close_box(self):
        card = self.card()
        return QRectF(card.right() - 16 - 28, card.top() + 14, 28, 28)

    def extra_at(self, point):
        return "close" if self.close_box().contains(point) else None

    def extra_tip(self, key):
        return "Закрыть" if key == "close" else ""

    # что пришло
    def total(self):
        return sum(os.path.getsize(p) for p in self.paths if os.path.isfile(p))

    def title(self):
        if self.kind == "many":
            count = len(self.paths)
            tail = "файл" if count % 10 == 1 and count % 100 != 11 else \
                "файла" if 2 <= count % 10 <= 4 and not 12 <= count % 100 <= 14 else "файлов"
            return f"{count} {tail}"
        if self.kind == "link":
            return dropclip.host_of(self.url)
        if self.kind == "text":
            return "Текст"
        return os.path.basename(self.paths[0])

    def note(self):
        source = f"от «{self.who}»"
        if self.kind == "link":
            return f"Ссылка {source}"
        if self.kind == "text":
            return f"{len(self.text)} зн. {source}"
        return f"{size_text(self.total())} · {source}"

    # жизнь
    def set_shown(self, value):
        self.shown = value
        self.update()

    def tick(self):
        now = time.monotonic()
        dt, self.last = now - self.last, now
        if not self.underMouse() and not self.closing and self.shown >= 1:
            self.spent += dt
            if self.spent >= self.LIFE:
                return self.dismiss()
        self.update()

    def dismiss(self):
        if self.closing:
            return
        self.closing = True
        self.timer.stop()
        animate(self, self.shown, 0.0, 240, self.set_shown, QEasingCurve.InCubic, self.gone)

    def gone(self):
        self.hide()
        if self.on_close:
            self.on_close(self)
        self.deleteLater()

    def act(self, key):
        first = self.paths[0]
        if key == "close":
            return self.dismiss()
        if key == "copy":
            QGuiApplication.clipboard().setText(self.url if self.kind == "link" else self.text
                                                if len(self.text) < 4000 else dropclip.read_text(first))
            self.copied = True
            self.actions = [(k, "check" if k == "copy" else i, "Скопировано" if k == "copy" else t,
                             ("Скопировано" if l else "") if k == "copy" else l)
                            for k, i, t, l in self.actions]
            self.spent = min(self.spent, self.LIFE - 2.0)
            return self.update()
        if key == "open" and self.kind == "link":
            QDesktopServices.openUrl(QUrl(self.url))
        elif key == "open":
            opener = getattr(self.host, "open_received", None)
            if opener and self.kind == "file":
                opener(first)
            else:
                QDesktopServices.openUrl(QUrl.fromLocalFile(first))
        elif key == "reveal":
            self.reveal(first)
        elif key == "folder":
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(first)))
        elif key == "list":
            return self.show_list()
        self.dismiss()

    def reveal(self, path):
        reveal = getattr(self.host, "reveal_path", None)
        if reveal:
            reveal(Path(path))
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(path)))

    def show_list(self):
        menu = round_menu(QMenu(self))
        for path in self.paths[:30]:
            item = menu.addAction(menu_icon("file"), os.path.basename(path))
            item.setData(path)
        if len(self.paths) > 30:
            menu.addAction(f"и ещё {len(self.paths) - 30}…").setEnabled(False)
        box = self.action_boxes()[0][4]
        picked = menu.exec(self.mapToGlobal(box.bottomLeft().toPoint()))
        if picked and picked.data():
            self.reveal(picked.data())

    # рисование
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        k = self.shown
        p.setOpacity(min(1.0, k * 1.3))
        p.translate(28 * (1 - k), 0)
        card = self.card()
        shadow(p, card, 24)
        slab(p, card, 24)
        p.setPen(Qt.NoPen)
        p.setBrush(colour("card", .5 if night() else .66))
        p.drawRoundedRect(card.adjusted(1, 1, -1, -1), 23, 23)
        # иллюстрация
        icon, tint, label = kind_tint(self.paths[0])
        if self.kind == "many":
            icon, tint, label = "file", QColor(T["ac"]), ""
        tile(p, QRectF(card.left() + 16, card.top() + 16, 44, 44), icon, tint, label,
             len(self.paths) if self.kind == "many" else 1)
        # подписи
        left, wide = card.left() + 72, card.width() - 72 - 52
        p.setPen(colour("fg"))
        p.setFont(weighted(14, QFont.DemiBold))
        elide = Qt.ElideMiddle if self.kind == "file" else Qt.ElideRight
        p.drawText(QRectF(left, card.top() + 18, wide, 20), Qt.AlignLeft | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(" ".join(self.title().split()), elide, int(wide)))
        p.setPen(colour("mu"))
        p.setFont(font(12, False))
        p.drawText(QRectF(left, card.top() + 38, wide, 18), Qt.AlignLeft | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(" ".join(self.note().split()), Qt.ElideRight, int(wide)))
        # крестик
        box = self.close_box()
        if self.hot == "close":
            p.setBrush(cool())
            p.drawEllipse(box)
        draw(p, "close", box.center(), 14, colour("fg" if self.hot == "close" else "mu"), 2.0)
        # текст: три строки на светлой заливке
        if self.kind == "text":
            inner = QRectF(card.left() + 16, card.top() + 72, card.width() - 32, 62)
            p.setPen(Qt.NoPen)
            p.setBrush(fill())
            p.drawRoundedRect(inner, 14, 14)
            p.setPen(colour("fg"))
            p.setFont(font(12, False))
            lines = [" ".join(line.split()) for line in self.text.splitlines() if line.strip()][:3]
            metrics, y = p.fontMetrics(), inner.top() + 8
            for line in lines:
                p.drawText(QRectF(inner.left() + 12, y, inner.width() - 24, 16), Qt.AlignLeft | Qt.AlignVCenter,
                           metrics.elidedText(line, Qt.ElideRight, int(inner.width() - 24)))
                y += 16
        self.paint_actions(p)
        # сколько осталось: тонкая полоска слева от капсулы
        cap = self.capsule_rect()
        track = QRectF(card.left() + 18, cap.center().y() - 1.5, max(0.0, cap.left() - card.left() - 34), 3)
        if track.width() > 20:
            p.setPen(Qt.NoPen)
            p.setBrush(cool())
            p.drawRoundedRect(track, 1.5, 1.5)
            left_share = max(0.0, 1 - self.spent / self.LIFE)
            p.setBrush(colour("ac", .6 if self.underMouse() else 1.0))
            p.drawRoundedRect(QRectF(track.left(), track.top(), track.width() * left_share, 3), 1.5, 1.5)
