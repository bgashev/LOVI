"""Конструктор персонажа: вопрос за вопросом, варианты, ползунки и помощник. Собирает описание для задания ИИ."""
import math
import random
import threading
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from ..hotkey import art
from ..hotkey.board import blend
from ..hotkey.panel import LEFT, Flat
from ..llm.smooth import SmoothLine
from ..studio import face, text
from ..voiceparts import cool
from ..widgets import T, reduced_motion
from . import marks, muse, rights

WHO = {"Зверёк": "кот, лис, енот, заяц, панда, сова, пингвин, медвежонок, лягушонок, ёж",
       "Человечек": "повар, путешественник, садовник, рыцарь, волшебник, космонавт, рыбак, библиотекарь",
       "Волшебное существо": "дракончик, домовой, облачный дух, гном, морской чудик, лесной дух",
       "Робот": "робот-помощник, робот из старого радио, робот-садовник, летающий дрон с лицом",
       "Оживший предмет": "чайник, кактус в горшке, фонарь, будильник, клубок пряжи, коробка"}
# (ключ, вопрос, варианты, сколько можно выбрать, подпись в описании)
STEPS = (("kind", "Кто это будет?", tuple(WHO), 1, "Это"),
         ("who", "А кто именно?", (), 1, "Персонаж"),
         ("temper", "Какой у него характер? До двух", ("весёлый", "ворчливый", "мечтатель", "хитрец", "трудяга", "соня", "смельчак", "стесняшка"), 2, "Характер"),
         ("job", "Чем он занимается?", ("варит кофе", "печёт хлеб", "рисует", "пишет музыку", "чинит технику", "выращивает растения", "путешествует", "читает и изучает"), 1, "Занятие"),
         ("wear", "Во что одет? До трёх", ("фартук", "худи", "длинный шарф", "жилет с карманами", "дождевик", "свитер с узором", "комбинезон", "плащ"), 3, "Одежда"),
         ("thing", "Какие у него фишки? До трёх", ("круглые очки", "широкая шляпа", "большие наушники", "карандаш за ухом", "рюкзак", "пояс с инструментами", "бабочка", "повязка на лапе"), 3, "Аксессуары"),
         ("colours", "Какие цвета?", ("тёплые осенние", "холодные морские", "нежная пастель", "яркий неон", "природные зелёные", "графит с одним ярким"), 1, "Цвета"),
         ("shape", "Подкрути характер фигуры", (), 0, ""),
         ("done", "Вот кто получается", (), 0, ""))
SLIDERS = (("round", "Стройный", "Круглый", ("стройный", "обычный", "кругленький")),
           ("mischief", "Серьёзный", "Озорной", ("серьёзный вид", "лёгкая улыбка", "озорной вид")),
           ("rich", "Лаконичный", "Щедрый на детали", ("детали только главные", "много деталей", "очень много мелких деталей")))
NAMES = ("Кто", "Именно", "Характер", "Дело", "Одежда", "Фишки", "Цвета", "Фигура", "Готово")


def ease(v):
    """Мягкий выход с лёгким перелётом: плитка садится на место."""
    v = max(0.0, min(1.0, v))
    return 1 + 2.2 * (v - 1) ** 3 + 1.2 * (v - 1) ** 2


class Builder(QWidget):
    """Правая половина первого шага. changed — описание поменялось, finished — «Скопировать промпт»."""
    changed = Signal(str)
    finished = Signal()
    answered = Signal(object, int)      # помощник ответил из фонового потока: (вопрос и варианты или None, номер просьбы)

    def __init__(self, forge):
        super().__init__(forge)
        self.forge = forge
        self.setMouseTracking(True)
        self.setAccessibleName("Конструктор персонажа")
        self.own = SmoothLine(self)
        self.own.setPlaceholderText("Или напиши своё и нажми Enter")
        self.own.returnPressed.connect(self.take_own)
        self.back = Flat("Назад", "back", slot=lambda: self.go(self.at - 1), high=40)
        self.dice = Flat("Удиви меня", "ai", slot=self.surprise, high=40)
        self.next = Flat("Дальше", "ok", True, self.forward, 40)
        self.help = Flat("Помощник, спроси меня", "ai", slot=self.consult, high=36)
        for item in (self.back, self.dice, self.next, self.help):
            item.setParent(self)
        self.asked_at = 0.0
        self.answered.connect(self.hear)
        self.pending, self.ticket = QTimer(self), 0
        self.pending.setSingleShot(True)
        self.pending.setInterval(230)
        self.pending.timeout.connect(self.forward)
        self.hits, self.hot, self.dragging = {}, "", ""
        self.born, self.way, self.glow, self.popped, self.sparks, self.rail_x, self.flying = time.monotonic(), 1, {}, {}, [], None, {}
        self.beat = QTimer(self)
        self.beat.setInterval(16)
        self.beat.timeout.connect(self.tick)
        self.reset()

    # --- ответы ---
    def reset(self):
        self.at, self.answers, self.extras, self.asked = 0, {}, [], []
        self.levels = {"round": .5, "mischief": .5, "rich": .7}
        self.question, self.note, self.busy, self.touched = None, "", False, False
        self.ticket += 1
        self.pending.stop()
        self.own.clear()
        self.born, self.way, self.glow, self.popped, self.sparks, self.rail_x, self.flying = time.monotonic(), 1, {}, {}, [], None, {}
        self.arrange()

    def step(self):
        return STEPS[self.at]

    def options(self):
        key, _, options, *_ = self.step()
        if key == "who":
            kind = (self.answers.get("kind") or [next(iter(WHO))])[0]
            return tuple(WHO.get(kind, WHO[next(iter(WHO))]).split(", "))
        return options

    def describe(self):
        lines = []
        for key, _, _, _, label in STEPS:
            if label and self.answers.get(key):
                lines.append(f"{label}: {', '.join(self.answers[key])}.")
        if self.touched:
            words = [says[min(2, int(self.levels[key] * 3))] for key, _, _, says in SLIDERS]
            lines.append(f"Вид: {', '.join(words)}.")
        lines += [f"{ask} {answer}." for ask, answer in self.extras]
        return " ".join(lines)[:1500]

    def told(self):
        self.changed.emit(self.describe())
        self.arrange()

    def pick(self, option):
        key, _, _, most, _ = self.step()
        chosen = self.answers.get(key, [])
        if option in chosen:
            chosen = [c for c in chosen if c != option]
        else:
            chosen = [option] if most == 1 else (chosen + [option])[-most:]
        if key == "kind" and chosen != self.answers.get("kind"):
            self.answers.pop("who", None)
        self.popped["o:" + option] = time.monotonic()
        if option in chosen:
            box = self.hits.get("o:" + option)
            if box is not None:
                self.burst(box.center(), 10)
                self.flying[option] = (QPointF(box.center()), time.monotonic())
        self.answers[key] = chosen
        self.told()
        if most == 1 and chosen:
            self.pending.start()

    def take_own(self):
        words = " ".join(self.own.text().split())[:80]
        if not words:
            return
        if rights.found(words):
            self.note = rights.words(words)
            return self.update()
        self.own.clear()
        self.note = ""
        if self.step()[3]:
            self.pick(words)
        else:
            self.extras.append(("Ещё:", words))
            self.told()

    def surprise(self):
        key, _, _, most, _ = self.step()
        if not most:
            self.levels = {k: random.random() for k in self.levels}
            self.touched = True
            return self.told()
        options = self.options()
        self.answers[key] = random.sample(options, min(len(options), 1 if most == 1 else 2))
        if key == "kind":
            self.answers.pop("who", None)
        self.told()
        self.pending.start()

    def forward(self):
        if self.step()[0] == "done":
            self.burst(QPointF(self.next.geometry().center()), 36)
            return self.finished.emit()
        self.go(self.at + 1)

    def go(self, at):
        self.pending.stop()
        at = max(0, min(len(STEPS) - 1, at))
        if at == self.at:
            return
        self.way, self.born, self.popped, self.glow = 1 if at > self.at else -1, time.monotonic(), {}, {}
        self.at, self.note = at, ""
        if STEPS[at][0] == "shape":
            self.touched = True
            self.told()
        self.own.clear()
        self.arrange()

    # --- помощник ---
    def model(self):
        keeper = getattr(getattr(getattr(getattr(self.forge.room, "page", None), "box", None), "host", None), "ai_keeper", None)
        if keeper is None:
            return None, None, ""
        if keeper.busy() or keeper.server.wire is not None:
            return None, None, "LOVI AI сейчас занят в чате, спрошу своими словами"
        path = keeper.model()
        return keeper.server, path, "" if path else "Скачай модель в LOVI AI, и вопросы станут умнее"

    def consult(self):
        if self.busy:
            return
        server, path, note = self.model()
        self.note = note
        if not path:
            return self.hear(None, self.ticket)
        self.busy, self.question = True, None
        ticket, described, asked = self.ticket, self.describe(), tuple(self.asked)
        self.arrange()

        def work():
            try:
                found = muse.think(server, path, described, asked, lambda: ticket != self.ticket)
            except Exception:                       # модель не поднялась или оборвалась: есть запас вопросов
                found = None
            try:
                self.answered.emit(found, ticket)
            except RuntimeError:
                pass                                # окно уже закрыто
        threading.Thread(target=work, daemon=True).start()

    def hear(self, found, ticket):
        if ticket != self.ticket:
            return
        self.busy = False
        self.question = found or muse.spare(self.asked)
        self.asked.append(self.question[0])
        self.asked_at = time.monotonic()
        self.arrange()

    def answer(self, option):
        if option:
            self.extras.append((self.question[0], option))
            self.told()
        self.question = None
        self.arrange()

    # --- жизнь ---
    def showEvent(self, _):
        self.born = time.monotonic()
        self.beat.start()

    def hideEvent(self, _):
        self.beat.stop()

    def tick(self):
        if self.window().isMinimized() or reduced_motion():
            return
        for name in self.hits:
            goal, now = 1.0 if name == self.hot else 0.0, self.glow.get(name, 0.0)
            if goal != now:
                self.glow[name] = goal if abs(goal - now) < .02 else now + (goal - now) * .22
        for spark in self.sparks:
            spark[0] += spark[2]
            spark[1] += spark[3]
            spark[3] += .22
            spark[4] -= .026
        self.sparks = [s for s in self.sparks if s[4] > 0]
        self.update()

    def burst(self, at, many):
        if reduced_motion():
            return
        for n in range(many):
            turn, speed = random.random() * 6.283, 1.5 + random.random() * 3.5
            self.sparks.append([at.x(), at.y(), math.cos(turn) * speed, math.sin(turn) * speed - 1.5, 1.0, marks.TONES[n % len(marks.TONES)]])

    def age(self, late=0.0):
        """0…1: насколько проявилось то, что пришло с этим шагом (late — очередь)."""
        return 1.0 if reduced_motion() or not self.isVisible() else max(0.0, min(1.0, (time.monotonic() - self.born - late) / .34))

    # --- разметка ---
    def helper(self):
        return QRectF(14, self.height() - 188, self.width() - 28, 122)

    def passport(self):
        top = self.helper().top() - 40
        return QRectF(14, top, self.width() - 28, 32)

    def traits(self):
        """Что уже набрано: (откуда, номер, слово)."""
        out = [(key, n, word) for key, *_ in STEPS for n, word in enumerate(self.answers.get(key, []))]
        return out + [("extra", n, answer) for n, (_, answer) in enumerate(self.extras)]

    def drop(self, key, n):
        if key == "extra":
            del self.extras[n]
        else:
            word = self.answers[key][n]
            self.answers[key] = [w for w in self.answers[key] if w != word]
            if key == "kind":
                self.answers.pop("who", None)
        self.told()

    def shown(self):
        key = self.step()[0]
        return list(self.options()) + [c for c in self.answers.get(key, []) if c not in self.options()]

    def arrange(self):
        if not hasattr(self, "hits"):
            return
        key, _, _, most, _ = self.step()
        self.hits = {}
        # лента шагов: все кликабельны, открытый шире и с названием
        small, wide = 30.0, 30.0 + QFontMetricsF(face(12, 700)).horizontalAdvance(NAMES[self.at]) + 14
        gap = max(3.0, min(8.0, (self.width() - 28 - wide - small * (len(STEPS) - 1)) / (len(STEPS) - 1)))
        x = 14.0
        for n in range(len(STEPS)):
            w = wide if n == self.at else small
            self.hits[f"r:{n}"] = QRectF(x, 12, w, 30)
            x += w + gap
        floor = self.passport().top() - 8
        low = 96.0
        if most:
            words = self.shown()
            columns = max(2, min(5 if len(words) > 8 else 4, int((self.width() - 30) // 118)))
            rows = math.ceil(len(words) / columns)
            w = (self.width() - 28 - 10 * (columns - 1)) / columns
            h = max(48.0, min(92.0, (floor - 96 - 46 - 8 * (rows - 1)) / rows))
            for n, word in enumerate(words):
                self.hits["o:" + word] = QRectF(14 + (n % columns) * (w + 10), 96 + (n // columns) * (h + 8), w, h)
            low = 96 + rows * h + 8 * (rows - 1)
        elif key == "shape":
            for n, (name, *_) in enumerate(SLIDERS):
                self.hits["s:" + name] = QRectF(30, 110 + n * 52, self.width() * .58 - 30, 26)
        self.own.setGeometry(14, int(min(low + 10, floor - 36)), self.width() - 28, 34)
        self.own.setVisible(key != "done" and key != "shape")
        helper = self.helper()
        if self.question:
            metrics, x, y = QFontMetricsF(face(12.5, 600)), helper.left() + 56, helper.top() + 48
            for word in (*self.question[1], "Не надо"):
                w = metrics.horizontalAdvance(word) + 26
                if x > helper.left() + 56 and x + w > helper.right() - 12:
                    x, y = helper.left() + 56, y + 35
                self.hits["a:" + word] = QRectF(x, y, w, 30)
                x += w + 8
        # паспорт героя: набранное, каждое можно снять крестиком
        strip, metrics = self.passport(), QFontMetricsF(face(12, 600))
        x = strip.left()
        for source, n, word in reversed(self.traits()):
            w = min(170.0, metrics.horizontalAdvance(word) + 38)
            if x + w > strip.right():
                break
            self.hits[f"x:{source}:{n}"] = QRectF(x, strip.top() + 2, w, 28)
            x += w + 6
        self.help.setVisible(not self.question and not self.busy)
        self.help.setText("Помощник, спроси ещё" if self.asked else "Помощник, спроси меня")
        self.help.adjustSize()
        self.help.move(int(helper.left() + 56), int(helper.top() + 66))
        bottom = self.height() - 54
        self.back.setVisible(self.at > 0)
        self.back.move(14, bottom)
        self.next.setText("Скопировать промпт" if key == "done" else "Дальше")
        for item in (self.back, self.dice, self.next):
            item.adjustSize()
        self.next.move(self.width() - 14 - self.next.width(), bottom)
        self.dice.setVisible(key != "done")
        self.dice.move(self.next.x() - 10 - self.dice.width(), bottom)
        self.update()

    def resizeEvent(self, _):
        self.arrange()

    # --- мышь ---
    def under(self, at):
        return next((k for k, box in self.hits.items() if box.adjusted(-2, -2, 2, 2).contains(at)), "")

    def slide(self, x):
        box = self.hits[self.dragging]
        self.levels[self.dragging[2:]] = max(0.0, min(1.0, (x - box.left()) / box.width()))
        self.touched = True
        self.told()

    def mouseMoveEvent(self, event):
        if self.dragging:
            return self.slide(event.position().x())
        hot = self.under(event.position())
        if hot != self.hot:
            self.hot = hot
            self.setCursor(Qt.PointingHandCursor if hot else Qt.ArrowCursor)
            self.update()

    def mousePressEvent(self, event):
        key = self.under(event.position())
        if key.startswith("o:"):
            self.pick(key[2:])
        elif key.startswith("a:"):
            self.answer("" if key == "a:Не надо" else key[2:])
        elif key.startswith("r:"):
            self.go(int(key[2:]))
        elif key.startswith("x:"):
            _, source, n = key.split(":")
            self.drop(source, int(n))
        elif key.startswith("s:"):
            self.dragging = key
            self.slide(event.position().x())

    def mouseReleaseEvent(self, _):
        self.dragging = ""

    # --- рисунок ---
    def tile(self, p, name, box, order):
        """Карточка выбора: значок в кружке (или цвета палитры), подпись, подъём под мышью и хлопок при выборе."""
        key, word = self.step()[0], name[2:]
        on, hot = word in self.answers.get(key, []), self.glow.get(name, 0.0)
        born = ease(self.age(order * .028))
        pop = self.popped.get(name)
        bump = math.sin(min(1.0, (time.monotonic() - pop) / .3) * math.pi) * .07 if pop and not reduced_motion() else 0.0
        p.save()
        p.setOpacity(max(0.0, min(1.0, self.age(order * .028) * 1.6)))
        p.translate(box.center().x() + self.way * (1 - born) * 34, box.center().y() - 3 * hot)
        p.scale(.9 + .1 * born + bump, .9 + .1 * born + bump)
        card = QRectF(-box.width() / 2, -box.height() / 2, box.width(), box.height())
        tone = QColor(marks.TONES[order % len(marks.TONES)])
        if hot > .01 or on:
            shade = QColor(tone if not on else QColor(T["ac"]))
            shade.setAlphaF(.10 + .14 * max(hot, float(on)))
            p.setPen(Qt.NoPen)
            p.setBrush(shade)
            p.drawRoundedRect(card.adjusted(-3, 0, 3, 6), 19, 19)
        p.setPen(QPen(QColor(T["ac"]), 2) if on else Qt.NoPen)
        p.setBrush(blend(cool(), T["fg"], .05 * hot))
        p.drawRoundedRect(card, 16, 16)
        tall = card.height() >= 64
        icon = QRectF(-17, card.top() + 8, 34, 34) if tall else QRectF(card.left() + 8, -14, 28, 28)
        if word in marks.SWATCH:
            colours = marks.SWATCH[word]
            step_ = 14 + 4 * hot
            for n, colour in enumerate(colours):
                p.setPen(QPen(blend(cool(), T["fg"], .05 * hot), 2))
                p.setBrush(QColor(colour))
                p.drawEllipse(QPointF(icon.center().x() + (n - 1.5) * step_, icon.center().y()), 12, 12)
        else:
            disc = QColor(tone)
            disc.setAlphaF(1.0 if on else .16 + .16 * hot)
            p.setPen(Qt.NoPen)
            p.setBrush(disc)
            p.drawEllipse(icon)
            p.save()
            p.translate(icon.center())
            p.rotate(8 * math.sin(time.monotonic() * 9) * hot if not reduced_motion() else 0)
            art.sign(p, marks.icon(word), QRectF(-10, -10, 20, 20), "#FFFFFF" if on else tone, 1.7)
            p.restore()
        where = QRectF(card.left() + 4, card.bottom() - (card.height() - 46), card.width() - 8, card.height() - 48) if tall else QRectF(icon.right() + 6, card.top(), card.right() - icon.right() - 10, card.height())
        p.setPen(QColor(T["fg"]))
        p.setFont(face(11.5 if len(word) > 14 else 12.5, 700 if on else 600))
        p.drawText(where, Qt.AlignCenter | Qt.TextWordWrap, word)
        if on:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]))
            p.drawEllipse(QPointF(card.right() - 11, card.top() + 11), 8, 8)
            art.sign(p, "pc:готово", QRectF(card.right() - 16, card.top() + 6, 10, 10), T["on"], 3)
        p.restore()

    def figure(self, p, box):
        """Живая фигурка к ползункам: круглеет, улыбается и обрастает деталями."""
        round_, smile, rich = self.levels["round"], self.levels["mischief"], self.levels["rich"]
        t = 0.0 if reduced_motion() else time.monotonic()
        p.save()
        p.translate(box.center().x(), box.bottom() - 14 - abs(math.sin(t * (1.5 + smile * 2))) * 5 * smile)
        k = min(box.width() / 120, box.height() / 150)
        p.scale(k, k)
        ac, ink = QColor(T["ac"]), QColor("#2A1D1A")
        w = 30 + 26 * round_
        p.setPen(Qt.NoPen)
        p.setBrush(ac)
        for side in (-1, 1):
            p.drawEllipse(QPointF(side * w * .45, -3), 11, 7)
            p.drawEllipse(QPointF(side * 22, -108), 10, 14)
        p.drawRoundedRect(QRectF(-w / 2, -58, w, 56), 16 + 10 * round_, 16 + 10 * round_)
        p.drawEllipse(QPointF(0, -82), 30 + 8 * round_, 32)
        p.setBrush(QColor(255, 255, 255, 70))
        p.drawEllipse(QPointF(0, -28), w * .28, 18)
        p.setBrush(ink)
        for side in (-1, 1):
            blink = .15 if t % 3.4 > 3.25 else 1.0
            p.drawEllipse(QPointF(side * 12, -86), 4.5, 6 * blink)
        p.setPen(QPen(ink, 3, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        mouth = QPainterPath(QPointF(-9, -71))
        mouth.quadTo(QPointF(0, -71 + 14 * (smile - .35)), QPointF(9, -71))
        p.drawPath(mouth)
        extras = ((lambda: p.drawRoundedRect(QRectF(-w / 2 - 3, -56, w + 6, 10), 5, 5), "#3E8EF7"),            # шарф
                  (lambda: p.drawEllipse(QPointF(18, -108), 8, 8), "#F5A524"),                                    # цветок за ухом
                  (lambda: p.drawRoundedRect(QRectF(-w * .3, -30, w * .6, 16), 6, 6), "#2FB67C"),                 # карман
                  (lambda: [p.drawEllipse(QPointF(0, -42 + n * 10), 3, 3) for n in range(3)], "#FFFFFF"),        # пуговицы
                  (lambda: [p.drawEllipse(QPointF(s * 22, -76), 5, 3.5) for s in (-1, 1)], "#F2766B"))           # румянец
        p.setPen(Qt.NoPen)
        for n, (draw, colour) in enumerate(extras):
            v = max(0.0, min(1.0, rich * len(extras) - n))
            if v > 0:
                p.save()
                p.setOpacity(v)
                p.setBrush(QColor(colour))
                draw()
                p.restore()
        p.restore()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        key, ask, _, _, _ = self.step()
        now = time.monotonic()
        spot = self.hits.get(f"r:{self.at}")
        if spot is not None:                                        # подсветка переезжает к открытому шагу
            if self.rail_x is None or reduced_motion() or not self.isVisible():
                self.rail_x = [spot.left(), spot.width()]
            self.rail_x = [a + (b - a) * .25 for a, b in zip(self.rail_x, (spot.left(), spot.width()))]
        for n in range(len(STEPS)):
            box = self.hits.get(f"r:{n}")
            if box is None:
                continue
            done = bool(self.answers.get(STEPS[n][0]))
            p.setPen(Qt.NoPen)
            p.setBrush(blend(cool(), T["fg"], .1 * self.glow.get(f"r:{n}", 0.0)))
            p.drawRoundedRect(box, 15, 15)
        if spot is not None:
            p.setBrush(QColor(T["ac"]))
            p.drawRoundedRect(QRectF(self.rail_x[0], 12, self.rail_x[1], 30), 15, 15)
        for n in range(len(STEPS)):
            box = self.hits.get(f"r:{n}")
            if box is None:
                continue
            here, done = n == self.at, bool(self.answers.get(STEPS[n][0]))
            ink = QColor(T["on"] if here else T["ac"] if done else T["mu"])
            art.sign(p, marks.icon(marks.RAIL[n]), QRectF(box.left() + 7, box.top() + 7, 16, 16), ink, 1.8)
            if here:
                text(p, box.adjusted(28, 0, -6, 0), NAMES[n], 12, ink, 700, align=LEFT, elide=True)
        rise = ease(self.age())
        p.save()
        p.setOpacity(self.age())
        text(p, QRectF(18 + self.way * (1 - rise) * 40, 54, self.width() - 36, 32), ask, 21, T["fg"], 800, align=LEFT, elide=True)
        p.restore()
        order = 0
        for name, box in self.hits.items():
            if name.startswith("o:"):
                self.tile(p, name, box, order)
                order += 1
        for name, box in self.hits.items():
            if name.startswith("s:"):
                _, low, high, _ = next(s for s in SLIDERS if s[0] == name[2:])
                value, hot = self.levels[name[2:]], max(self.glow.get(name, 0.0), float(self.dragging == name))
                text(p, QRectF(box.left(), box.top() - 14, box.width() / 2, 16), low, 12, T["mu" if value > .5 else "fg"], 700, align=LEFT)
                text(p, QRectF(box.center().x(), box.top() - 14, box.width() / 2, 16), high, 12, T["fg" if value > .5 else "mu"], 700, align=Qt.AlignRight | Qt.AlignVCenter)
                y = box.center().y() + 6
                p.setPen(QPen(blend(cool(), T["fg"], .1), 8, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(QPointF(box.left(), y), QPointF(box.right(), y))
                p.setPen(QPen(QColor(T["ac"]), 8, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(QPointF(box.left(), y), QPointF(box.left() + box.width() * value, y))
                p.setPen(QPen(QColor(T["ac"]), 3))
                p.setBrush(QColor(T["card"]))
                p.drawEllipse(QPointF(box.left() + box.width() * value, y), 10 + 3 * hot, 10 + 3 * hot)
        if key == "shape":
            self.figure(p, QRectF(self.width() * .62, 92, self.width() * .36, self.passport().top() - 100))
        if key == "done":
            self.figure(p, QRectF(self.width() * .66, 92, self.width() * .32, self.passport().top() - 100))
            p.save()
            p.setOpacity(self.age(.08))
            p.setPen(QColor(T["fg"]))
            p.setFont(face(14.5, 500))
            p.drawText(QRectF(18, 96 + (1 - ease(self.age(.08))) * 16, self.width() * .64 - 24, self.passport().top() - 104), Qt.TextWordWrap, self.describe() or "Пока пусто: нажми на любой шаг сверху и выбери хоть что-нибудь.")
            p.restore()
        # паспорт героя
        if not self.traits():
            text(p, self.passport().adjusted(4, 0, 0, 0), "Паспорт героя пуст: выбирай, и он соберётся здесь", 12, T["mu"], 500, align=LEFT, elide=True)
        words = {(source, n): word for source, n, word in self.traits()}
        for name, box in self.hits.items():
            if not name.startswith("x:"):
                continue
            _, source, n = name.split(":")
            word, hot = words.get((source, int(n)), ""), self.glow.get(name, 0.0)
            flight = self.flying.get(word)
            here = QRectF(box)
            if flight and not reduced_motion() and self.isVisible():     # выбранное летит из карточки в паспорт
                v = min(1.0, (now - flight[1]) / .5)
                k = 1 - (1 - v) ** 3
                here.moveCenter(QPointF(flight[0].x() + (box.center().x() - flight[0].x()) * k, flight[0].y() + (box.center().y() - flight[0].y()) * k - 40 * math.sin(v * math.pi)))
            soft = QColor(T["ac"])
            soft.setAlphaF(.14 + .14 * hot)
            p.setPen(Qt.NoPen)
            p.setBrush(soft)
            p.drawRoundedRect(here, 14, 14)
            text(p, here.adjusted(11, 0, -24, 0), word, 12, T["fg"], 600, align=LEFT, elide=True)
            art.sign(p, "x", QRectF(here.right() - 20, here.center().y() - 5, 10, 10), blend(QColor(T["mu"]), T["ac"], hot), 2.2)
        # помощник
        helper = self.helper()
        soft = QColor(T["ac"])
        soft.setAlphaF(.09)
        p.setPen(Qt.NoPen)
        p.setBrush(soft)
        p.drawRoundedRect(helper, 20, 20)
        t = 0.0 if reduced_motion() else now
        orb = QPointF(helper.left() + 30, helper.top() + 28 + math.sin(t * 2) * 2)
        for r, alpha in ((19 + math.sin(t * (7 if self.busy else 2.4)) * 3, .16), (14, 1.0)):
            tone = QColor(T["ac"])
            tone.setAlphaF(alpha)
            p.setBrush(tone)
            p.drawEllipse(orb, r, r)
        p.setBrush(QColor(T["on"]))
        for side in (-1, 1):
            p.drawEllipse(orb + QPointF(side * 4.5 + math.sin(t * .9) * 1.5, -1), 2.2, .4 if t % 4 > 3.85 else 3)
        head = "Придумываю вопрос" if self.busy else self.question[0] if self.question else self.note or "Расспрошу о деталях: с ними герой выйдет живее"
        fresh = 1.0 if not self.question or reduced_motion() or not self.isVisible() else min(1.0, (now - self.asked_at) / .4)
        p.save()
        p.setClipRect(QRectF(helper.left() + 56, helper.top(), (helper.width() - 66) * fresh, 48))
        p.setPen(QColor(T["fg"]))
        p.setFont(face(13.5, 700))
        p.drawText(QRectF(helper.left() + 56, helper.top() + 8, helper.width() - 66, 40), Qt.TextWordWrap | Qt.AlignVCenter, head)
        p.restore()
        if self.busy:
            for n in range(3):
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["ac"]))
                p.drawEllipse(QPointF(helper.left() + 64 + n * 14, helper.top() + 62 - abs(math.sin(t * 5 - n * .7)) * 8), 4, 4)
        for n, (name, box) in enumerate((k, v) for k, v in self.hits.items() if k.startswith("a:")):
            v = 1.0 if reduced_motion() or not self.isVisible() else max(0.0, min(1.0, (now - self.asked_at - .1 - n * .07) / .3))
            hot = self.glow.get(name, 0.0)
            p.save()
            p.setOpacity(v)
            p.translate(0, (1 - ease(v)) * 14 - 2 * hot)
            p.setPen(Qt.NoPen)
            p.setBrush(blend(cool(), T["ac"], .22 * hot))
            p.drawRoundedRect(box, 15, 15)
            text(p, box, name[2:], 12.5, T["mu" if name == "a:Не надо" else "fg"], 600, elide=True)
            p.restore()
        for x, y, _, _, life, colour in self.sparks:
            tone = QColor(colour)
            tone.setAlphaF(max(0.0, min(1.0, life)))
            p.setPen(Qt.NoPen)
            p.setBrush(tone)
            p.drawEllipse(QPointF(x, y), 2 + 2.5 * life, 2 + 2.5 * life)
