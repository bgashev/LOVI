"""Три шага к своему виджету или персонажу: на виду только текущий. Здесь общее: шаги, чат в окне и спутник рядом."""
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QFontMetricsF, QPen

from ..hotkey.board import blend
from ..hotkey.panel import LEFT
from ..studio import face, text
from ..voiceparts import cool, melt
from ..widgets import T, reduced_motion
from . import chat, satellite

GAP = 14
# куда отнести задание: имя, адрес, знак из библиотеки
CHATS = (("ChatGPT", "https://chatgpt.com/", "t:brand-openai"), ("Claude", "https://claude.ai/new", "s:claude"))


class Steps:
    """Нужны поля: idea, paste, again, raw, glow, hot, left, mend; методы: sync(), scene_now(), has_answer(), copy_again(), send(слова)."""
    head = 0                                        # head — отступ сверху под кнопку «Назад»
    TITLE, KIND = ("", ""), "widget"
    ai, talk, phase, chatbox = "ChatGPT", False, "paste", None

    def start_steps(self):
        self.step, self.flow, self.flow_anim, self.shown, self.born = 0, None, None, None, time.monotonic()      # открытый шаг; где сейчас плашки
        self.asked, self.waiting = "", False        # какой чат открыли; ждём ли исправленный ответ
        self.drawn, self.clockwork = 0.0, QTimer(self)
        self.clockwork.setInterval(33)
        self.clockwork.timeout.connect(self.tock)

    def plan(self, step=None):
        """Плашки шагов: текущая занимает всю колонку, остальных не видно."""
        step, high = self.step if step is None else step, float(self.height() - self.head)
        return [(float(self.head), high) if n == step else (self.head + high + 4000.0, 0.0) for n in range(3)]

    def open_step(self, step):
        if step != 1:
            self.talk = False
        if step == self.step:
            return
        if not (self.chatbox is not None and self.chatbox.isVisible()):
            melt(self, 0)                    # снимок веб-страницы выходит чёрным, поэтому из чата без перетекания
        self.step, self.shown, self.born = step, None, time.monotonic()
        self.sync()

    def cards(self):
        return [QRectF(0, y, self.left, high) for y, high in self.plan()]

    # --- первый шаг: заголовок, поле, чаты, одна кнопка ---
    lines = 0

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
        tall = self.field_tall(high - 50 - 12 - 44 - 12 - 46 - 20)
        top = self.head + max(8, (high - (50 + tall + 114)) // 2)
        self.idea.setGeometry(18, round(top) + 50, wide, tall)
        self.make.setGeometry(18, round(top) + 50 + tall + 68, wide, 46)
        self.muse.setText("")
        self.muse.setFixedSize(40, 40)          # свой размер: с высотой кнопки по умолчанию кость накрывала рамку поля
        self.muse.move(18 + wide - 47, round(top) + 50 + tall - 47)
        for item in (self.idea, self.make, self.muse):
            item.setVisible(self.step == 0)
        self.muse.raise_()

    # --- выбор чата и чат в окне ---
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
        """Выбран чат. На первом шаге только запоминаем, позже открываем его в окне."""
        self.ai = name
        if self.step == 0:
            return self.update()
        self.show_chat(name)

    def show_chat(self, name):
        """Задание уже в буфере: открываем чат справа. Нет встроенного браузера — в обычном."""
        self.ai = self.asked = name
        self.born, self.phase = time.monotonic(), "paste"
        if not chat.available():
            return self.browse(name)
        if self.chatbox is None:
            self.chatbox = chat.Chat(self)
            self.chatbox.hide()
            self.chatbox.pasted.connect(self.pasted_in_chat)
            self.chatbox.outside.connect(self.go_outside)
        self.talk = True
        self.chatbox.open(next(url for title, url, _ in CHATS if title == name))
        self.sync()

    def pasted_in_chat(self):
        self.phase = "wait"
        self.update()

    def go_outside(self):
        if self.sent:                        # то же задание или правка; снимок в буфере не затираем
            self.send(self.sent)
        self.browse(self.asked)

    @property
    def talking(self):
        return self.talk and self.step == 1

    def place_chat(self, hide):
        """Из sync(): чат поверх правой половины, а всё, что там лежало, прячется."""
        on = self.talking
        if self.chatbox is not None:
            self.chatbox.setGeometry(self.right.toAlignedRect())
            self.chatbox.setVisible(on)
            if on:
                self.chatbox.raise_()
        if on:
            for item in hide:
                item.setVisible(False)
            if not self.clockwork.isActive():
                self.clockwork.start()
        else:
            self.clockwork.stop()
            self.drawn = 0.0

    def tock(self):
        if not self.isVisible() or self.window().isMinimized():
            return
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
            satellite.grid(p, QRectF(0, 0, self.left, self.height()))
        if n == 1:                                          # рядом чат: только спутник, без карточки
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
            note = "Есть свой рисунок? Приложи его" if self.KIND == "pet" else "Задание уже в буфере"
        satellite.bubble(p, self.bubble_box(), self.phase, note, t)
        text(p, self.back_spot(), "← Назад", 12.5, T["fg" if self.hot[:1] == "g" else "mu"], 700)

    def raw_field(self):
        return False

    def browse(self, name):
        QDesktopServices.openUrl(QUrl(next(url for title, url, _ in CHATS if title == name)))
