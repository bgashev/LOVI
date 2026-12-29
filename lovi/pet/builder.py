"""Конструктор персонажа: вопрос за вопросом, варианты, ползунки и помощник. Собирает описание для задания ИИ."""
import math
import random
import threading
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen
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
         ("temper", "Какой у него характер?", ("весёлый", "ворчливый", "мечтатель", "хитрец", "трудяга", "соня", "смельчак", "стесняшка"), 2, "Характер"),
         ("job", "Чем он занимается?", ("варит кофе", "печёт хлеб", "рисует", "пишет музыку", "чинит технику", "выращивает растения", "путешествует", "читает и изучает"), 1, "Занятие"),
         ("wear", "Во что одет?", ("фартук", "худи", "длинный шарф", "жилет с карманами", "дождевик", "свитер с узором", "комбинезон", "плащ"), 3, "Одежда"),
         ("thing", "Какие у него фишки?", ("круглые очки", "широкая шляпа", "большие наушники", "карандаш за ухом", "рюкзак", "пояс с инструментами", "бабочка", "повязка на лапе"), 3, "Аксессуары"),
         ("colours", "Какие цвета?", ("тёплые осенние", "холодные морские", "нежная пастель", "яркий неон", "природные зелёные", "графит с одним ярким"), 1, "Цвета"),
         ("shape", "Подкрути характер фигуры", (), 0, ""),
         ("done", "Вот кто получается", (), 0, ""))
SLIDERS = (("round", "Стройный", "Круглый", ("стройный", "обычный", "кругленький")),
           ("mischief", "Серьёзный", "Озорной", ("серьёзный вид", "лёгкая улыбка", "озорной вид")),
           ("rich", "Лаконичный", "Щедрый на детали", ("детали только главные", "мелочи прорисованы тонко", "очень тонкая, филигранная прорисовка мелочей")))
# что написано на экране: название ползунка и подписи под его тремя точками
SAID = {"round": ("Телосложение", ("Стройный", "Обычный", "Кругленький")),
        "mischief": ("Настроение", ("Серьёзный", "С улыбкой", "Озорной")),
        "rich": ("Прорисовка", ("Простая", "Тонкая", "Филигранная"))}
NAMES = ("Кто", "Именно", "Характер", "Дело", "Одежда", "Фишки", "Цвета", "Фигура", "Готово")


TOP_BODY = 104      # под лентой шагов, вопросом и подсказкой
TIGHT_BODY = 78     # в низком окне: подсказка убрана, вопрос поднят
FOOT = 66           # полоса с «Назад» и «Дальше»


def snap(v, stops=3):
    """Ползунок встаёт только на свои значения: сколько слов, столько и точек."""
    return round(clamp(v, 0.0, 1.0) * (stops - 1)) / (stops - 1)


def word_at(says, v):
    return says[round(clamp(v, 0.0, 1.0) * (len(says) - 1))]


def clamp(v, low, high):
    return max(low, min(high, v))


def columns(count, width):
    """Сколько карточек в ряду: столько, чтобы ряды были ровными, а неполный не выглядел сиротой."""
    if count <= 4:
        most = 2 if count == 4 else count
    else:
        most = 3 if count <= 6 else 4 if count <= 8 else 5
    if width < 520:                          # узкая половина окна
        most = min(most, 3 if width < 420 else 4)
    return max(1, most)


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
        self.help = Flat("Спроси меня", "ai", slot=self.consult, high=34)
        self.help.setToolTip("Расспрошу о деталях: с ними герой выйдет живее")
        for item in (self.back, self.dice, self.next, self.help):
            item.setParent(self)
        self.asked_at = 0.0
        self.answered.connect(self.hear)
        self.pending, self.ticket = QTimer(self), 0
        self.pending.setSingleShot(True)
        self.pending.setInterval(230)
        self.pending.timeout.connect(self.forward)
        self.hits, self.hot, self.dragging = {}, "", ""
        self.cards, self.knobs = {}, {}         # строки ползунков (строка, высота дорожки) и где сейчас их кружки
        self.tall, self.strip, self.top, self.cover = 60.0, 38.0, TOP_BODY, False      # что помещается по высоте
        self.born, self.way, self.glow, self.popped, self.sparks, self.rail_x, self.flying = time.monotonic(), 1, {}, {}, [], None, {}
        self.beat = QTimer(self)
        self.beat.setInterval(16)
        self.beat.timeout.connect(self.tick)
        self.reset()

    # --- ответы ---
    def reset(self):
        self.at, self.answers, self.extras, self.asked = 0, {}, [], []
        self.levels, self.knobs = {"round": .5, "mischief": .5, "rich": 1.0}, {}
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
            words = [word_at(says, self.levels[key]) for key, _, _, says in SLIDERS]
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
            return self.arrange()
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
            self.levels = {key: random.randrange(len(says)) / (len(says) - 1) for key, _, _, says in SLIDERS}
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
        for name, value in self.levels.items():
            now = self.knobs.get(name, value)
            self.knobs[name] = value if abs(value - now) < .004 else now + (value - now) * .35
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
        if self.cover:                      # в низком окне вопрос занимает всё место под заголовком
            return QRectF(14, self.top, self.width() - 28, self.height() - FOOT - self.top)
        return QRectF(14, self.height() - FOOT - self.tall, self.width() - 28, self.tall)

    def asking(self):
        """Карточка вопроса: не шире 560, посередине."""
        box = self.helper()
        wide = min(560.0, box.width())
        return QRectF(box.center().x() - wide / 2, box.top(), wide, box.height())

    def passport(self):
        return QRectF(14, self.helper().top() - self.strip + (6 if self.strip else 0), self.width() - 28, 32 if self.strip else 0)

    def floor(self):
        """Ниже этой черты шагу рисовать нельзя."""
        return self.height() - FOOT - (self.tall + 8 if self.tall else 0) - self.strip - 2

    def needs(self, least):
        """Сколько высоты просит сам шаг: удобно (least=False) или хотя бы читаемо."""
        key, _, _, most, _ = self.step()
        if most:
            rows = math.ceil(len(self.shown()) / columns(len(self.shown()), self.width()))
            return rows * (44 if least else 62) + 10 * (rows - 1) + (42 if least else 50)
        if key == "shape":
            return 3 * (46 if least else 82) + 16
        return len(self.summary()) * 23 + 16

    def budget(self, idle, asked):
        """Что помещается по высоте. Уступают по очереди: паспорт, подсказка под вопросом, кнопка помощника."""
        said = asked or idle
        for top, strip, tall in ((TOP_BODY, 38.0, said), (TOP_BODY, 0.0, said), (TIGHT_BODY, 0.0, said),
                                 *(() if asked else ((TIGHT_BODY, 0.0, 0.0),))):
            self.top, self.strip, self.tall, self.cover = top, strip, tall, False
            if self.floor() - top >= self.needs(bool(asked)):
                return
        if asked:                           # и так не влезло: пока идёт вопрос, варианты ждут
            self.top, self.strip, self.tall, self.cover = TIGHT_BODY, 0.0, asked, True

    def hint(self):
        key, _, _, most, _ = self.step()
        if most > 1:
            said = f"можно выбрать до {'двух' if most == 2 else 'трёх'}"
        elif most:
            said = "выбери одно или напиши своё"
        else:
            said = "потяни ползунки" if key == "shape" else "всё можно поменять, нажав на шаг сверху"
        return f"Шаг {self.at + 1} из {len(STEPS)}: {said}"

    def summary(self):
        """Карточка героя на последнем шаге: что выбрано, по строкам."""
        out = [(NAMES[n], list(self.answers[key])) for n, (key, *_) in enumerate(STEPS) if self.answers.get(key)]
        if self.touched:
            out.append(("Вид", [word_at(says, self.levels[key]) for key, _, _, says in SLIDERS]))
        if self.extras:
            out.append(("Детали", [answer for _, answer in self.extras]))
        return out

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
        self.hits, self.cards = {}, {}
        # лента шагов посередине: все кликабельны, открытый шире и с названием
        named = QFontMetricsF(face(12, 700)).horizontalAdvance(NAMES[self.at])
        small = clamp((self.width() - 28 - named - 48 - 3 * (len(STEPS) - 1)) / (len(STEPS) - 1), 22.0, 32.0)
        wide = small + named + 16
        gap = max(2.0, min(7.0, (self.width() - 28 - wide - small * (len(STEPS) - 1)) / (len(STEPS) - 1)))
        x = (self.width() - wide - small * (len(STEPS) - 1) - gap * (len(STEPS) - 1)) / 2
        for n in range(len(STEPS)):
            w = wide if n == self.at else small
            self.hits[f"r:{n}"] = QRectF(x, 10, w, 32)
            x += w + gap
        # помощник: пока молчит, это небольшая кнопка; с вопросом раскрывается в карточку с ответами
        self.help.setText("Придумываю вопрос" if self.busy else "Спроси ещё" if self.asked else "Спроси меня")
        self.help.setEnabled(not self.busy)
        self.help.adjustSize()
        chips = []
        if self.question:
            metrics = QFontMetricsF(face(12.5, 600))
            wide = min(560.0, self.width() - 28.0)
            left, right = (self.width() - wide) / 2 + 56, (self.width() + wide) / 2 - 12
            x, row = left, 0
            for word in (*self.question[1], "Не надо"):
                w = min(right - left, metrics.horizontalAdvance(word) + 28)
                if x > left and x + w > right:
                    x, row = left, row + 1
                chips.append((word, x, row, w))
                x += w + 8
        self.budget(62.0 if self.note else 40.0, 48.0 + (chips[-1][2] + 1) * 35 + 6 if chips else 0.0)
        helper = self.helper()
        for word, x, row, w in chips:
            self.hits["a:" + word] = QRectF(x, helper.top() + 48 + row * 35, w, 30)
        bottom = self.height() - 54
        self.help.move(int((self.width() - self.help.width()) / 2), int(helper.bottom() - 37))
        self.help.setVisible(not self.question and self.tall > 0)
        # варианты и ползунки: всё вместе стоит посередине свободного места
        floor, top, tight = self.floor(), self.top, self.top == TIGHT_BODY
        if most and not self.cover:
            words = self.shown()
            across = columns(len(words), self.width())
            rows = math.ceil(len(words) / across)
            w = min(190.0, (self.width() - 28 - 10 * (across - 1)) / across)
            field = 32 if tight else 38
            under = field + (10 if tight else 12)
            h = clamp((floor - top - under - 10 * (rows - 1)) / rows, 20.0, 176.0)
            tall = rows * h + 10 * (rows - 1)
            y = top + max(0.0, (floor - top - tall - under) / 2)
            for row in range(rows):                 # неполный последний ряд — по центру
                part = words[row * across:(row + 1) * across]
                x = (self.width() - len(part) * w - 10 * (len(part) - 1)) / 2
                for n, word in enumerate(part):
                    self.hits["o:" + word] = QRectF(x + n * (w + 10), y + row * (h + 10), w, h)
            span = int(min(self.width() - 28, 420.0, max(320.0, across * w + 10 * (across - 1))))    # поле не растягиваем на пол-окна
            self.own.setGeometry((self.width() - span) // 2, int(y + tall + under - field), span, field)
        elif key == "shape" and not self.cover:      # три ползунка одной карточкой
            h = clamp((floor - top - 16) / 3, 36.0, 96.0)
            y = top + max(0.0, (floor - top - 3 * h - 16) / 2) + 8
            span = min(560.0, self.width() - 28)
            left = (self.width() - span) / 2
            for n, (name, *_) in enumerate(SLIDERS):
                row = QRectF(left, y + n * h, span, h)
                side = 0.0 if h >= 74 else 108.0                  # низкая строка: название слева от дорожки
                track = row.top() + (h * .5 if h >= 74 else h * .34)
                self.cards[name] = row, track
                head = min(12.0, track - row.top())
                self.hits["s:" + name] = QRectF(row.left() + 22 + side, track - head, span - 44 - side, min(row.bottom() - track + head, head + 30))
        self.own.setVisible(bool(most) and not self.cover)
        # паспорт героя: набранное по центру, каждое можно снять крестиком
        strip, metrics = self.passport(), QFontMetricsF(face(12, 600))
        pills, used = [], -6.0
        for source, n, word in reversed(self.traits() if self.strip else []):
            w = min(170.0, metrics.horizontalAdvance(word) + 40)
            if used + 6 + w > strip.width():
                break
            pills.append((f"x:{source}:{n}", w))
            used += 6 + w
        x = strip.left() + (strip.width() - used) / 2
        for name, w in pills:
            self.hits[name] = QRectF(x, strip.top() + 2, w, 28)
            x += w + 6
        self.back.setVisible(self.at > 0)
        self.back.move(14, bottom)
        self.next.setText("Скопировать промпт" if key == "done" else "Дальше")
        self.dice.setText("Удиви меня")
        for item in (self.back, self.dice, self.next):
            item.adjustSize()
        self.next.move(self.width() - 14 - self.next.width(), bottom)
        if self.next.x() - 10 - self.dice.width() < (14 + self.back.width() + 8 if self.at else 14):     # узко: остаётся значок
            self.dice.setText("")
            self.dice.adjustSize()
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
        name = self.dragging[2:]
        value = snap((x - box.left()) / box.width(), len(next(s for s in SLIDERS if s[0] == name)[3]))
        if value != self.levels[name] or not self.touched:
            self.levels[name], self.touched = value, True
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
        fill = blend(cool(), T["ac"], .14) if on else blend(cool(), tone, .09 * hot)
        p.setBrush(fill)
        p.drawRoundedRect(card, 20, 20)
        swatch = marks.SWATCH.get(word)
        size = 14.0 if card.width() >= 130 else 12.0
        font = face(size, 700 if on else 600)
        words = QFontMetricsF(font).boundingRect(QRectF(0, 0, card.width() - 10, 100), Qt.AlignCenter | Qt.TextWordWrap, word).height()
        stacked = card.height() >= 92 or card.width() < 140      # значок над подписью; в низкой широкой карточке — слева от неё
        disc = clamp(min(card.height() * .46, card.height() - words - 12), 0.0, 76.0)
        if swatch:
            disc = min(disc, (card.width() - 16) / 1.77)
        bare = stacked and disc < 20 or not stacked and card.width() < 128      # некуда: одна подпись
        if bare:
            disc, icon = 0.0, QRectF()
            where, align = card.adjusted(5, 0, -5, 0), Qt.AlignCenter
        elif stacked:
            gap = clamp((card.height() - disc - words) / 4, 3.0, 12.0)
            top = -(disc + gap + words) / 2
            icon = QRectF(-disc / 2, top, disc, disc)
            where, align = QRectF(card.left() + 5, icon.bottom() + gap, card.width() - 10, words + 2), Qt.AlignCenter
        else:
            disc = min(40.0, card.height() - 12)
            icon = QRectF(card.left() + 10, -disc / 2, disc, disc)
            left = icon.left() + (disc * .6 * 3.04 if swatch else disc) + 9
            where, align = QRectF(left, card.top(), card.right() - left - 6, card.height()), Qt.AlignLeft | Qt.AlignVCenter
        if bare:
            pass
        elif swatch:
            d = disc * (.58 if stacked else .6)
            step_ = d * .68 + 3 * hot
            first = -1.5 * step_ if stacked else card.left() + 10 + d / 2
            for n, colour in enumerate(swatch):
                p.setPen(QPen(fill, 2))
                p.setBrush(QColor(colour))
                p.drawEllipse(QPointF(first + n * step_, icon.center().y()), d / 2, d / 2)
        else:
            shade = QColor(tone)
            shade.setAlphaF(1.0 if on else .18 + .14 * hot)
            p.setPen(Qt.NoPen)
            p.setBrush(shade)
            p.drawEllipse(icon)
            p.save()
            p.translate(icon.center())
            p.rotate(8 * math.sin(time.monotonic() * 9) * hot if not reduced_motion() else 0)
            half = disc * .29
            art.sign(p, marks.icon(word), QRectF(-half, -half, 2 * half, 2 * half), "#FFFFFF" if on else tone, 1.6)
            p.restore()
        p.setPen(QColor(T["fg"]))
        p.setFont(font)
        p.drawText(where, align | Qt.TextWordWrap, word)
        if on and not bare and card.height() >= 44:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]))
            p.drawEllipse(QPointF(card.right() - 14, card.top() + 14), 9, 9)
            art.sign(p, "pc:готово", QRectF(card.right() - 20, card.top() + 8, 12, 12), T["on"], 3)
        p.restore()

    def sliders(self, p):
        """Карточка с тремя ползунками: название, дорожка с тремя точками и под каждой точкой своя подпись."""
        rows = list(self.cards.values())
        whole = QRectF(rows[0][0].left(), rows[0][0].top() - 8, rows[0][0].width(), rows[-1][0].bottom() - rows[0][0].top() + 16)
        still = reduced_motion() or not self.isVisible()
        p.save()
        p.setOpacity(self.age())
        p.translate(0, (1 - ease(self.age())) * 16)
        p.setPen(Qt.NoPen)
        p.setBrush(cool())
        p.drawRoundedRect(whole, 24, 24)
        for n, (name, *_) in enumerate(SLIDERS):
            row, y = self.cards[name]
            box = self.hits["s:" + name]
            title, marks_ = SAID[name]
            stops = len(marks_)
            chosen = round(self.levels[name] * (stops - 1))
            value = self.levels[name] if still else self.knobs.get(name, self.levels[name])
            hot = max(self.glow.get("s:" + name, 0.0), float(self.dragging == "s:" + name))
            if n:
                p.setPen(QPen(blend(cool(), T["fg"], .08), 1))
                p.drawLine(QPointF(row.left() + 22, row.top()), QPointF(row.right() - 22, row.top()))
            tall = row.height() >= 74
            if tall:
                text(p, QRectF(box.left(), y - 32, box.width(), 18), title, 14, T["fg"], 800, align=LEFT)
            else:
                text(p, QRectF(row.left() + 16, row.top(), 104, row.height()), title, 12, T["fg"], 800, align=LEFT, elide=True)
            p.setPen(QPen(blend(cool(), T["fg"], .12), 6, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(box.left(), y), QPointF(box.right(), y))
            p.setPen(QPen(QColor(T["ac"]), 6, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(box.left(), y), QPointF(box.left() + box.width() * value, y))
            p.setPen(Qt.NoPen)
            for stop in range(stops):
                at = stop / (stops - 1)
                p.setBrush(QColor(T["ac"]) if at <= value + .001 else blend(cool(), T["fg"], .28))
                p.drawEllipse(QPointF(box.left() + box.width() * at, y), 5, 5)
            knob = 9 + 2.5 * hot
            p.setPen(QPen(QColor(T["ac"]), 4))
            p.setBrush(QColor(T["card"]))
            p.drawEllipse(QPointF(box.left() + box.width() * value, y), knob, knob)
            third = box.width() / stops
            under = y + (13 if tall else 9)
            for stop, word in enumerate(marks_):
                on = stop == chosen
                if stop == 0:
                    place, align = QRectF(box.left() - 4, under, third + 4, 15), LEFT
                elif stop == stops - 1:
                    place, align = QRectF(box.right() - third, under, third + 4, 15), Qt.AlignRight | Qt.AlignVCenter
                else:
                    place, align = QRectF(box.center().x() - third / 2, under, third, 15), Qt.AlignCenter
                text(p, place, word, 11.5 if box.width() > 300 else 10.5, T["fg" if on else "mu"], 800 if on else 500, align=align, elide=True)
        p.restore()

    def sheet(self, p):
        """Последний шаг: карточка героя — подписи слева, выбранное плашками справа."""
        rows = self.summary()
        floor = self.floor()
        span = min(560.0, self.width() - 28)
        left, label = (self.width() - span) / 2, 92.0
        metrics = QFontMetricsF(face(12, 600))

        def lay(high, gap):
            placed, y = [], 0.0
            for name, words in rows:
                x, pills = 0.0, []
                for word in words:
                    w = min(span - label - 36, metrics.horizontalAdvance(word) + 24)
                    if x and x + w > span - label - 36:
                        x, y = 0.0, y + high + 4
                    pills.append((word, x, y, w))
                    x += w + 6
                placed.append((name, pills))
                y += high + gap
            return placed, y - gap

        room = floor - self.top
        for high, gap, pad in ((28.0, 10.0, 20.0), (24.0, 6.0, 14.0), (20.0, 3.0, 8.0)):
            placed, tall = lay(high, gap)
            if tall + 2 * pad <= room:
                break
        top = self.top + max(0.0, (room - tall - 2 * pad) / 2) + (1 - ease(self.age(.08))) * 16
        p.save()
        p.setOpacity(self.age(.08))
        p.setClipRect(QRectF(0, self.top - 4, self.width(), room + 6))
        p.setPen(Qt.NoPen)
        p.setBrush(cool())
        if not rows:
            p.setPen(QColor(T["mu"]))
            p.setFont(face(13.5, 500))
            p.drawText(QRectF(left, self.top, span, room), Qt.AlignCenter | Qt.TextWordWrap, "Пока пусто: нажми на любой шаг сверху и выбери хоть что-нибудь.")
            return p.restore()
        p.drawRoundedRect(QRectF(left, top, span, tall + 2 * pad), 24, 24)
        soft = QColor(T["ac"])
        soft.setAlphaF(.18)
        for name, pills in placed:
            text(p, QRectF(left + 20, top + pad + pills[0][2], label - 8, high), name, 12.5, T["mu"], 600, align=LEFT, elide=True)
            for word, x, y, w in pills:
                spot = QRectF(left + 20 + label + x, top + pad + y, w, high)
                p.setPen(Qt.NoPen)
                p.setBrush(soft)
                p.drawRoundedRect(spot, high / 2, high / 2)
                text(p, spot.adjusted(8, 0, -8, 0), word, 12, T["fg"], 600, elide=True)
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
            p.drawRoundedRect(box, 16, 16)
        if spot is not None:
            p.setBrush(QColor(T["ac"]))
            p.drawRoundedRect(QRectF(self.rail_x[0], spot.top(), self.rail_x[1], spot.height()), 16, 16)
        for n in range(len(STEPS)):
            box = self.hits.get(f"r:{n}")
            if box is None:
                continue
            here, done = n == self.at, bool(self.answers.get(STEPS[n][0]))
            ink = QColor(T["on"] if here else T["ac"] if done else T["mu"])
            art.sign(p, marks.icon(marks.RAIL[n]), QRectF(box.left() + 8, box.top() + 8, 16, 16), ink, 1.8)
            if here:
                text(p, box.adjusted(29, 0, -6, 0), NAMES[n], 12, ink, 700, align=LEFT, elide=True)
        rise = ease(self.age())
        p.save()
        p.setOpacity(self.age())
        slid = self.way * (1 - rise) * 40
        low = self.top == TIGHT_BODY
        text(p, QRectF(18 + slid, 46 if low else 50, self.width() - 36, 28 if low else 30), ask, 19 if low else 22, T["fg"], 800, elide=True)
        if not low:
            text(p, QRectF(18 + slid, 80, self.width() - 36, 18), self.hint(), 12.5, T["mu"], 500, elide=True)
        p.restore()
        order = 0
        for name, box in self.hits.items():
            if name.startswith("o:"):
                self.tile(p, name, box, order)
                order += 1
        if key == "shape" and self.cards:
            self.sliders(p)
        if key == "done" and not self.cover:
            self.sheet(p)
        # паспорт героя
        if self.strip and not self.traits():
            text(p, self.passport(), "Паспорт героя пуст: выбирай, и он соберётся здесь", 12, T["mu"], 500, elide=True)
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
        if not self.tall:
            return self.spark(p)
        if not self.question:                       # только кнопка; замечание, если есть, строкой над ней
            if self.note:
                text(p, QRectF(helper.left(), helper.top(), helper.width(), 20), self.note, 12, T["ac"], 700, elide=True)
            return self.spark(p)
        soft = QColor(T["ac"])
        soft.setAlphaF(.09)
        p.setPen(Qt.NoPen)
        p.setBrush(soft)
        helper = self.asking()
        p.drawRoundedRect(helper, 22, 22)
        t = 0.0 if reduced_motion() else now
        orb = QPointF(helper.left() + 30, helper.top() + 28 + math.sin(t * 2) * 2)
        for r, alpha in ((19 + math.sin(t * 2.4) * 3, .16), (14, 1.0)):
            tone = QColor(T["ac"])
            tone.setAlphaF(alpha)
            p.setBrush(tone)
            p.drawEllipse(orb, r, r)
        p.setBrush(QColor(T["on"]))
        for side in (-1, 1):
            p.drawEllipse(orb + QPointF(side * 4.5 + math.sin(t * .9) * 1.5, -1), 2.2, .4 if t % 4 > 3.85 else 3)
        fresh = 1.0 if reduced_motion() or not self.isVisible() else min(1.0, (now - self.asked_at) / .4)
        wide = helper.width() - 66
        p.save()
        p.setClipRect(QRectF(helper.left() + 56, helper.top(), wide * fresh, 56))
        p.setPen(QColor(T["fg"]))
        p.setFont(face(13.5, 700))
        p.drawText(QRectF(helper.left() + 56, helper.top() + 8, wide, 40), Qt.TextWordWrap | Qt.AlignVCenter, self.question[0])
        p.restore()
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
        self.spark(p)

    def spark(self, p):
        for x, y, _, _, life, colour in self.sparks:
            tone = QColor(colour)
            tone.setAlphaF(max(0.0, min(1.0, life)))
            p.setPen(Qt.NoPen)
            p.setBrush(tone)
            p.drawEllipse(QPointF(x, y), 2 + 2.5 * life, 2 + 2.5 * life)
