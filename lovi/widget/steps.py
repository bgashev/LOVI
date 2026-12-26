"""Три шага к своему виджету или персонажу: раскрыт всегда один. Здесь общее: плашки, выбор чата и ожидание ответа."""
import math
import time

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QPen

from ..hotkey import art
from ..hotkey.board import blend
from ..hotkey.panel import LEFT
from ..smart import halt
from ..studio import text
from ..voiceparts import cool
from ..widgets import T, animate, reduced_motion

GAP = 14
# куда отнести задание: имя, адрес, знак из библиотеки
CHATS = (("ChatGPT", "https://chatgpt.com/", "t:brand-openai"), ("Claude", "https://claude.ai/new", "s:claude"),
         ("Gemini", "https://gemini.google.com/app", "s:googlegemini"), ("DeepSeek", "https://chat.deepseek.com/", "s:deepseek"))
SHUT = 62                                        # высота свёрнутого шага



def invite(p, box, hot, t, high=50):
    """«Свой»: пустое место, где по пунктиру бежит свет."""
    soft = QColor(T["ac"])
    soft.setAlphaF(.17 if hot else .10)
    p.setPen(Qt.NoPen)
    p.setBrush(soft)
    p.drawRoundedRect(box.adjusted(1, 1, -1, -1), 24, 24)
    pen = QPen(QColor(T["ac"]), 1.8, Qt.CustomDashLine, Qt.RoundCap)
    pen.setDashPattern([4, 4])
    pen.setDashOffset(-t * 5)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(box.adjusted(8, 8, -8, -8), 18, 18)
    c, r = QPointF(box.center().x(), box.top() + (box.height() - 50) / 2 + 4), 23 + math.sin(t * 2.4) * 1.2 + 2 * hot
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(T["ac"]))
    p.drawEllipse(c, r, r)
    art.sign(p, "plus", QRectF(c.x() - 10, c.y() - 10, 20, 20), T["on"], 2.4)
    text(p, QRectF(box.left(), box.bottom() - 50, box.width(), 20), "Свой", 14, T["fg"], 700)
    text(p, QRectF(box.left() + 3, box.bottom() - 30, box.width() - 6, 17), "Придумай через ИИ", 11.5 if box.width() > 130 else 10.5, T["mu"], 500, elide=True)


class Steps:
    """Нужны поля: idea, paste, again, raw, glow, hot, left, mend; методы: sync(), scene_now(), has_answer(), copy_again(), send(слова)."""
    STEPS, head = (), 0                             # head — отступ сверху под кнопку «Назад»

    def start_steps(self):
        self.step, self.flow, self.flow_anim, self.shown, self.born = 0, None, None, None, time.monotonic()      # открытый шаг; где сейчас плашки
        self.asked, self.waiting = "", False        # какой чат открыли; ждём ли исправленный ответ

    def note_of(self, n, note):
        return note

    def plan(self, step=None):
        """Плашки шагов сверху вниз: открытая занимает всё свободное место."""
        step, y, out = self.step if step is None else step, float(self.head), []
        h = self.height() - self.head
        for n in range(3):
            high = h - 2 * (SHUT + GAP) if n == step else SHUT
            out.append((y, high))
            y += high + GAP
        return out

    def open_step(self, step):
        if step == self.step:
            return
        start, self.step, self.shown = self.flow or self.plan(), step, None
        self.born = time.monotonic()
        halt(self.flow_anim)
        if reduced_motion() or not self.isVisible():
            self.flow = None
            return self.sync()
        goal = self.plan()
        self.flow_anim = animate(self, 0.0, 1.0, 420, lambda v: self.slide(start, goal, v), QEasingCurve.OutQuint, self.arrived)
        self.sync()

    def slide(self, start, goal, v):
        self.flow = [(a + (c - a) * v, b + (d - b) * v) for (a, b), (c, d) in zip(start, goal)]
        self.sync()

    def arrived(self):
        self.flow = None
        self.sync()

    def cards(self):
        return [QRectF(0, y, self.left, high) for y, high in self.flow or self.plan()]

    def chat_chips(self):
        """Чаты, где можно открыть задание."""
        if self.step != 1 or self.raw:
            return {}
        top, w = self.cards()[1].top() + 70, (self.left - 36 - 8) / 2
        return {name: QRectF(18 + n % 2 * (w + 8), top + n // 2 * 54, w, 46) for n, (name, *_) in enumerate(CHATS)}

    def pulse_box(self):
        return QRectF(18, self.cards()[1].bottom() - 18 - 46 - 12 - 40, self.left - 36, 40)

    def open_chat(self, name):
        """Открыть чат в браузере: задание к этому мигу снова в буфере."""
        self.copy_again()
        self.asked, self.born = name, time.monotonic()
        self.browse(name)
        self.sync()

    def browse(self, name):
        QDesktopServices.openUrl(QUrl(next(url for title, url, _ in CHATS if title == name)))

    def carry(self, words):
        """Правка: в буфер, а если знаем, где человек создаёт, сразу туда. Ответ подхватим сами."""
        self.send(words)
        self.waiting = True
        if self.asked:
            self.browse(self.asked)

    def name_mend(self):
        """На кнопке правки видно, куда она отведёт."""
        usual = (f"Поправить в {self.asked}", "shop:go") if self.asked else ("Скопировать правку для ИИ", "copy")
        if self.mend.usual != usual:
            self.mend.usual = usual
            if not self.mend.back.isActive():
                self.mend.say(*usual)

    # --- вид ---
    def frame_card(self, p, n, box):
        on, passed = n == self.step, n < self.step
        icon, title, note = self.STEPS[n]
        p.setPen(Qt.NoPen)
        p.setBrush(blend(T["card"], T["fg"], .05 if self.hot == f"g{n}" else 0))
        p.drawRoundedRect(box, 22, 22)
        if n == 1 and self.glow > .01 and on:                  # ответ в буфере: шаг мягко подсвечен
            tone = QColor(T["ac"])
            tone.setAlphaF(.09 * self.glow)
            p.setBrush(tone)
            p.drawRoundedRect(box, 22, 22)
        disc = QRectF(16, box.top() + 13, 36, 36)
        tone = QColor(T["ac"])
        tone.setAlphaF(1 if on else .18 if passed else 0)
        p.setBrush(tone if on or passed else cool())
        p.drawRoundedRect(disc, 12, 12)
        art.sign(p, "ok" if passed else icon, disc.adjusted(9, 9, -9, -9), T["on"] if on else T["ac"] if passed else T["mu"], 2.1)
        if n == 1 and passed:
            note = f"Ответ пришёл из {self.asked}" if self.asked else "Ответ получен"
        note = self.note_of(n, note)
        text(p, QRectF(64, box.top() + 11, box.width() - 116, 22), title, 14.5, T["fg" if on or passed else "mu"], 700, align=LEFT, elide=True)
        text(p, QRectF(64, box.top() + 32, box.width() - 116, 18), note, 12, T["mu"], 500, align=LEFT, elide=True)
        text(p, QRectF(box.right() - 52, box.top() + 13, 36, 36), f"{n + 1}/3", 12, T["ac" if on else "mu"], 700)

    def chat_card(self, p):
        from ..dock import signs
        chips = self.chat_chips()
        for name, spot in chips.items():
            key, hot, on = next(k for t, _, k in CHATS if t == name), self.hot == "c" + name, name == self.asked
            p.setPen(QPen(QColor(T["ac"]), 1.6) if on else Qt.NoPen)
            p.setBrush(blend(cool(), T["fg"], .08 if hot else 0))
            p.drawRoundedRect(spot.adjusted(.8, .8, -.8, -.8), 14, 14)
            if key in signs.library()["signs"]:
                signs.paint(p, QRectF(spot.left() + 11, spot.center().y() - 13, 26, 26), key, "line", None, T["fg"])
            text(p, spot.adjusted(46, 0, -30, 0), name, 13.5, T["fg"], 700, align=LEFT, elide=True)
            art.sign(p, "ok" if on else "shop:go", QRectF(spot.right() - 28, spot.center().y() - 7, 14, 14), T["ac" if on else "mu"], 2)
        top, low = max(b.bottom() for b in chips.values()) + 16, self.again.y() - 8
        now = -1 if self.has_answer() else self.scene_now()[0]
        rows = (("paste", "Щёлкни в поле чата и нажми Ctrl+V", 1), ("up", "Отправь и дождись ответа", 1), ("copy", "Нажми «Копировать» у ответа", 2))
        for k, (sign, words, scene_) in enumerate(rows):
            y = top + k * 36
            if y + 30 > low:
                break
            lit = scene_ == now
            p.setPen(Qt.NoPen)
            p.setBrush(cool())
            p.drawRoundedRect(QRectF(18, y, 30, 30), 10, 10)
            art.sign(p, sign, QRectF(25.5, y + 7.5, 15, 15), T["ac" if lit else "mu"], 2.1)
            text(p, QRectF(60, y, self.left - 80, 30), words, 13, T["fg" if lit else "mu"], 600, align=LEFT, elide=True)
        y = top + len(rows) * 36 + 8
        if y + 30 < low:                                      # живая точка: программа ждёт ответ сама
            beat = 0 if reduced_motion() else (time.monotonic() - self.born) * 1.1 % 1
            c, ring = QPointF(33, y + 15), QColor(T["ac"])
            ring.setAlphaF(.5 * (1 - beat))
            p.setPen(Qt.NoPen)
            p.setBrush(ring)
            p.drawEllipse(c, 4 + 9 * beat, 4 + 9 * beat)
            p.setBrush(QColor(T["ac"]))
            p.drawEllipse(c, 4, 4)
            text(p, QRectF(60, y, self.left - 80, 30), "Жду ответ. Скопируешь, и я подхвачу сам", 13, T["ac"], 600, align=LEFT, elide=True)

