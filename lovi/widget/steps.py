"""Три шага к своему виджету или персонажу: на виду только текущий. Здесь общее: шаги, выбор чата и спутник."""
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QFontMetricsF, QPainter, QPainterPath, QPen, QTransform
from PySide6.QtWidgets import QAbstractButton

from ..hotkey import art
from ..hotkey.board import blend
from ..hotkey.panel import LEFT, Flat
from ..studio import face, text
from ..voiceparts import cool, melt
from ..widgets import T, reduced_motion
from . import satellite

GAP = 14
# куда отнести задание: имя, адрес, знак из библиотеки
CHATS = (("ChatGPT", "https://chatgpt.com/", "t:brand-openai"), ("Claude", "https://claude.ai/new", "s:claude"))


class Half(Flat):
    """Половина общей капсулы: снаружи круглая, у стыка почти прямая. Значок цветом программы, всё по центру."""

    bare = False                                            # тихой ссылкой, без половинки капсулы

    def __init__(self, words, icon, side, slot):
        self.side = side                                     # -1 левая, 1 правая
        super().__init__(words, icon, slot=slot, high=40)

    def setText(self, words):
        QAbstractButton.setText(self, words)                 # ширину задаёт раскладка, а не слова
        self.update()

    def paintEvent(self, event):
        if self.bare:
            return Bare.paintEvent(self, event)
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        box, hot = QRectF(self.rect()), self.underMouse() or self.hasFocus()
        round_, seam = box.height() / 2, 7.0
        w, h = box.width(), box.height()
        shape = QPainterPath(QPointF(round_, 0))             # левая половина; правая — её отражение
        shape.lineTo(w - seam, 0)
        shape.arcTo(QRectF(w - 2 * seam, 0, 2 * seam, 2 * seam), 90, -90)
        shape.lineTo(w, h - seam)
        shape.arcTo(QRectF(w - 2 * seam, h - 2 * seam, 2 * seam, 2 * seam), 0, -90)
        shape.lineTo(round_, h)
        shape.arcTo(QRectF(0, 0, h, h), 270, -180)
        if self.side > 0:
            shape = QTransform(-1, 0, 0, 1, w, 0).map(shape)
        p.setPen(Qt.NoPen)
        p.setBrush(blend(cool(), T["fg"], .09 if hot else 0))
        p.drawPath(shape)
        room = box.width() - 24 - 24
        metrics = QFontMetricsF(face(13, 700))
        words = metrics.elidedText(self.text(), Qt.ElideRight, room)
        x = (box.width() - metrics.horizontalAdvance(words) - 24) / 2
        art.sign(p, self.icon_name, QRectF(x, (box.height() - 17) / 2, 17, 17), QColor(T["ac"]))
        text(p, QRectF(x + 24, 0, box.width() - x - 24, box.height()), words, 13, T["fg"], 700, align=LEFT)


class Bare(Flat):
    """Тихая ссылка без подложки: значок и слова, под мышью наливаются цветом программы."""

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        ink = QColor(T["ac"] if self.underMouse() or self.hasFocus() else T["mu"])
        art.sign(p, self.icon_name, QRectF(15, (self.height() - 18) / 2, 18, 18), ink)
        text(p, QRectF(self.rect()).adjusted(37, 0, -14, 0), self.text(), 13, ink, 700)


class Steps:
    """Нужны поля: idea, paste, again, raw, glow, hot, left, mend; методы: sync(), scene_now(), has_answer(), copy_again(), send(слова)."""
    head = 0                                        # head — отступ сверху под кнопку «Назад»
    TITLE, KIND = ("", ""), "widget"
    ai, phase = "ChatGPT", "paste"

    def start_steps(self):
        self.step, self.flow, self.flow_anim, self.shown, self.born = 0, None, None, None, time.monotonic()      # открытый шаг; где сейчас плашки
        self.asked, self.waiting = "", False        # какой чат открыли; ждём ли исправленный ответ
        self.ready = Bare("Уже есть код? Вставить", "code", slot=self.have_code, high=34)
        self.ready.setParent(self)
        self.drift = 0.0                                   # сколько секунд уже плывёт сетка
        self.drawn, self.clockwork = 0.0, QTimer(self)
        self.clockwork.setInterval(33)
        self.clockwork.timeout.connect(self.tock)

    def lay_answer(self, low):
        """Низ второго шага: пара половинок и под ней главная кнопка той же ширины."""
        wide = self.left - 36
        half = (wide - 4) // 2
        self.paste.setGeometry(18, low - 48, wide, 48)
        for n, item in enumerate((self.again, self.hand)):
            item.setFixedWidth(half)
            item.move(18 + n * (wide - half), low - 94)

    def plan(self, step=None):
        """Плашки шагов: текущая занимает всю колонку, остальных не видно."""
        step, high = self.step if step is None else step, float(self.height() - self.head)
        return [(float(self.head), high) if n == step else (self.head + high + 4000.0, 0.0) for n in range(3)]

    def open_step(self, step):
        if step == self.step:
            return
        melt(self, 0)
        self.step, self.shown, self.born = step, None, time.monotonic()
        self.sync()

    def cards(self):
        return [QRectF(0, y, self.left, high) for y, high in self.plan()]

    # --- первый шаг: заголовок, поле, чаты, одна кнопка ---
    lines, extra = 0, 0                              # extra — место под переключатель между чатами и кнопкой

    def field_tall(self, room):
        """Поле растёт за текстом: от прежней высоты до семи строк, дальше крутится внутри."""
        field, line = self.idea, self.idea.fontMetrics().lineSpacing()
        rows = min(7, int(field.document().size().height()))      # у QPlainTextEdit это число строк на экране
        most = max(92, rows * line + 2 * int(field.document().documentMargin()) + 2 * field.frameWidth() + 2)
        return round(max(60, min(most, room)))

    def stretch(self, *_):
        rows = int(self.idea.document().size().height())
        if rows != self.lines:
            self.lines = rows
            self.sync()

    def lay_start(self):
        """Всё первого шага одной стопкой посередине колонки; кость — в углу поля."""
        high, wide = self.height() - self.head, self.left - 36
        self.idea.setViewportMargins(0, 0, 52, 0)
        tall = self.field_tall(high - 50 - 12 - 44 - 12 - 46 - 20 - self.extra - 42)
        top = self.head + max(8, (high - (50 + tall + 156 + self.extra)) // 2)
        self.idea.setGeometry(18, round(top) + 50, wide, tall)
        self.make.setGeometry(18, round(top) + 50 + tall + 68 + self.extra, wide, 46)
        self.ready.move(18 + (wide - self.ready.width()) // 2, self.make.geometry().bottom() + 9)
        self.ready.setVisible(self.step == 0)
        self.muse.setText("")
        self.muse.setFixedSize(40, 40)          # свой размер: с высотой кнопки по умолчанию кость накрывала рамку поля
        self.muse.move(18 + wide - 47, round(top) + 50 + tall - 47)
        for item in (self.idea, self.make, self.muse):
            item.setVisible(self.step == 0)
        self.muse.raise_()

    # --- выбор чата ---
    def chat_chips(self):
        """ChatGPT или Claude: под полем описания."""
        if self.step != 0:
            return {}
        top, w = self.idea.geometry().bottom() + 12, (self.left - 36 - 8) / 2
        return {name: QRectF(18 + n * (w + 8), top, w, 44) for n, (name, *_) in enumerate(CHATS)}

    def chips_painted(self, p):
        from ..dock import signs
        for name, spot in self.chat_chips().items():
            key, hot, on = next(k for t, _, k in CHATS if t == name), self.hot == "c" + name, name == self.ai
            p.setPen(QPen(QColor(T["ac"]), 1.6) if on else Qt.NoPen)
            p.setBrush(blend(cool(), T["fg"], .08 if hot else 0))
            p.drawRoundedRect(spot.adjusted(.8, .8, -.8, -.8), 14, 14)
            if key in signs.library()["signs"]:
                signs.paint(p, QRectF(spot.left() + 14, spot.center().y() - 11, 22, 22), key, "line", None, T["fg"])
            text(p, spot.adjusted(44, 0, -10, 0), name, 13.5, T["fg"], 700, align=LEFT, elide=True)

    def open_chat(self, name):
        """Выбран чат. На первом шаге только запоминаем, позже открываем его в браузере."""
        self.ai = name
        if self.step == 0:
            return self.update()
        self.show_chat(name)

    def show_chat(self, name):
        """Задание уже в буфере: открываем чат в обычном браузере, ответ подхватим из буфера."""
        self.ai = self.asked = name
        self.born, self.phase = time.monotonic(), "paste"
        self.browse(name)
        self.sync()

    def keep_time(self):
        """Из sync(): на первых двух шагах плывёт сетка, на втором ещё живут набросок и подсказка."""
        if self.step != 1:
            self.drawn = 0.0
        if self.step < 2 and (self.step == 1 or not reduced_motion()):
            if not self.clockwork.isActive():
                self.clockwork.start()
        else:
            self.clockwork.stop()

    def showEvent(self, event):
        super().showEvent(event)
        if hasattr(self, "step"):
            self.keep_time()

    def hideEvent(self, event):
        super().hideEvent(event)
        if hasattr(self, "clockwork"):
            self.clockwork.stop()                           # не видно — не рисуем

    def tock(self):
        if not self.isVisible() or self.window().isMinimized():
            return
        if self.window().isActiveWindow() and not reduced_motion():
            self.drift += self.clockwork.interval() / 1000
        elif self.step != 1:
            return
        if self.step != 1:
            return self.update(0, 0, round(self.left) + 4, self.height())
        goal = 1.0 if self.has_answer() and not self.waiting else .33 if self.phase == "paste" else .7
        self.drawn = goal if reduced_motion() else self.drawn + (goal - self.drawn) * .12
        self.update(0, 0, round(self.left) + 4, self.height())

    def back_to(self):
        return "g2" if self.step == 1 and self.has_answer() else "g0"

    def back_spot(self):
        """«← Назад»: под подсказкой спутника и в шапке третьего шага."""
        if self.step == 1:
            if self.raw_field():
                return QRectF(18, self.cards()[1].top() + 14, 100, 30)
            return QRectF(self.left / 2 - 50, self.bubble_box().bottom() + 6, 100, 30)
        if self.step == 2:
            return QRectF(self.left - 96, self.cards()[2].top() + 14, 80, 30)
        return QRectF()

    def disc(self):
        """Центр и радиус круга с наброском."""
        top, high = self.cards()[1].top(), self.cards()[1].height()
        r = max(34.0, min(72.0, (high - 300) / 2))
        return QPointF(self.left / 2, top + 16 + r), r

    def bubble_box(self):
        c, r = self.disc()
        wide = min(300.0, self.left - 36)
        return QRectF(self.left / 2 - wide / 2, c.y() + r + 24, wide, 112)

    def carry(self, words):
        """Правка: в буфер, а если знаем, где человек создаёт, сразу туда. Ответ подхватим сами."""
        self.send(words)
        self.waiting = True
        if self.asked:
            self.open_step(1)
            self.show_chat(self.asked)

    def name_mend(self):
        """На кнопке правки видно, куда она отведёт."""
        usual = (f"Поправить в {self.asked}", "shop:go") if self.asked else ("Скопировать правку для ИИ", "copy")
        if self.mend.usual != usual:
            self.mend.usual = usual
            if not self.mend.back.isActive():
                self.mend.say(*usual)

    # --- вид ---
    def frame_card(self, p, n, box):
        if n != self.step or box.height() <= 0:
            return
        if n < 2:
            satellite.grid(p, QRectF(0, 0, self.left, self.height()), self.drift)
        if n == 1:                                          # только спутник, без карточки
            return self.companion(p)
        if n == 0:
            first, second = self.TITLE
            wide = QFontMetricsF(face(23, 800)).horizontalAdvance(first + " ")
            y = self.idea.y() - 48
            text(p, QRectF(20, y, wide, 36), first, 23, T["fg"], 800, True, LEFT)
            text(p, QRectF(20 + wide, y, self.left - 30 - wide, 36), second, 23, T["ac"], 800, True, LEFT, elide=True)
            return self.chips_painted(p)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(box, 22, 22)
        text(p, QRectF(20, box.top() + 14, self.left - 140, 30), "Готово!", 20, T["ac"], 800, True, LEFT)
        back = self.back_spot()
        p.setPen(Qt.NoPen)
        p.setBrush(blend(cool(), T["fg"], .08 if self.hot[:1] == "g" else 0))
        p.drawRoundedRect(back, 15, 15)
        text(p, back, "← Заново", 12.5, T["fg"], 700)

    def companion(self, p):
        """Спутник: набросок дорисовывается по шагам, под ним одна подсказка."""
        if self.raw_field():
            return text(p, self.back_spot(), "← Назад", 12.5, T["fg"], 700, align=LEFT)
        c, r = self.disc()
        t = 0.0 if reduced_motion() else time.monotonic() - self.born
        share = self.drawn or (.33 if self.phase == "paste" else .7)
        satellite.sketch(p, c, r, self.KIND, share, satellite.tint(self.idea.text()), t, self.phase == "wait" and share < .99 and not reduced_motion())
        if self.waiting:
            note = "Правка уже в буфере" if self.sent else "Снимок уже в буфере"
        else:
            note = "Потом скопируй ответ, подхвачу"
        satellite.bubble(p, self.bubble_box(), self.phase, note, t)
        text(p, self.back_spot(), "← Назад", 12.5, T["fg" if self.hot[:1] == "g" else "mu"], 700)

    def raw_field(self):
        return False

    def browse(self, name):
        QDesktopServices.openUrl(QUrl(next(url for title, url, _ in CHATS if title == name)))
