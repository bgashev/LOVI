"""Конструктор персонажа: вопрос за вопросом, варианты, ползунки и помощник. Собирает описание для задания ИИ."""
import random
import threading

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QWidget

from ..hotkey.board import blend
from ..hotkey.panel import LEFT, Flat
from ..llm.smooth import SmoothLine
from ..studio import face, text
from ..voiceparts import cool, melt
from ..widgets import T
from . import muse, rights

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
        self.answered.connect(self.hear)
        self.pending, self.ticket = QTimer(self), 0
        self.pending.setSingleShot(True)
        self.pending.setInterval(230)
        self.pending.timeout.connect(self.forward)
        self.hits, self.hot, self.dragging = {}, "", ""
        self.reset()

    # --- ответы ---
    def reset(self):
        self.at, self.answers, self.extras, self.asked = 0, {}, [], []
        self.levels = {"round": .5, "mischief": .5, "rich": .7}
        self.question, self.note, self.busy, self.touched = None, "", False, False
        self.ticket += 1
        self.pending.stop()
        self.own.clear()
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
            return self.finished.emit()
        self.go(self.at + 1)

    def go(self, at):
        self.pending.stop()
        at = max(0, min(len(STEPS) - 1, at))
        if at == self.at:
            return
        melt(self, 0)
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
        self.arrange()

    def answer(self, option):
        if option:
            self.extras.append((self.question[0], option))
            self.told()
        self.question = None
        self.arrange()

    # --- разметка ---
    def helper(self):
        return QRectF(14, self.height() - 218, self.width() - 28, 148)

    def flow(self, items, top, prefix):
        metrics, x, y = QFontMetricsF(face(13, 600)), 22.0, float(top)
        for words in items:
            w = min(self.width() - 44.0, metrics.horizontalAdvance(words) + 30)
            if x > 22 and x + w > self.width() - 22:
                x, y = 22.0, y + 42
            self.hits[prefix + words] = QRectF(x, y, w, 34)
            x += w + 8
        return y + 34

    def arrange(self):
        if not hasattr(self, "hits"):
            return
        key, _, _, most, _ = self.step()
        self.hits = {}
        low = 96
        if most:
            shown = list(self.options()) + [c for c in self.answers.get(key, []) if c not in self.options()]
            low = self.flow(shown, 96, "o:")
        elif key == "shape":
            for n, (name, *_) in enumerate(SLIDERS):
                self.hits["s:" + name] = QRectF(30, 108 + n * 66, self.width() - 60, 30)
            low = 108 + len(SLIDERS) * 66
        helper = self.helper()
        self.own.setGeometry(22, int(min(low + 12, helper.top() - 46)), self.width() - 44, 36)
        self.own.setVisible(key != "done" and key != "shape")
        if self.question:
            metrics, x = QFontMetricsF(face(12.5, 600)), helper.left() + 14
            y = helper.top() + 66
            for words in (*self.question[1], "Не надо"):
                w = metrics.horizontalAdvance(words) + 26
                if x > helper.left() + 14 and x + w > helper.right() - 14:
                    x, y = helper.left() + 14, y + 38
                self.hits["a:" + words] = QRectF(x, y, w, 32)
                x += w + 8
        self.help.setVisible(not self.question and not self.busy)
        self.help.setText("Помощник, спроси ещё" if self.asked else "Помощник, спроси меня")
        self.help.adjustSize()
        self.help.move(int(helper.left() + 14), int(helper.top() + 66))
        bottom = self.height() - 54
        self.back.setVisible(self.at > 0)
        self.back.move(16, bottom)
        self.next.setText("Скопировать промпт" if key == "done" else "Дальше")
        for item in (self.back, self.dice, self.next):
            item.adjustSize()
        self.next.move(self.width() - 16 - self.next.width(), bottom)
        self.dice.setVisible(key != "done")
        self.dice.move(self.next.x() - 10 - self.dice.width(), bottom)
        self.update()

    def resizeEvent(self, _):
        self.arrange()

    # --- мышь ---
    def under(self, at):
        return next((k for k, box in self.hits.items() if box.adjusted(-4, -4, 4, 4).contains(at)), "")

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
        elif key.startswith("s:"):
            self.dragging = key
            self.slide(event.position().x())

    def mouseReleaseEvent(self, _):
        self.dragging = ""

    # --- рисунок ---
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        key, ask, _, _, _ = self.step()
        text(p, QRectF(22, 14, 240, 18), "Конструктор персонажа", 12, T["mu"], 600, align=LEFT)
        for n in range(len(STEPS)):
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]) if n <= self.at else blend(cool(), T["fg"], .08))
            p.drawRoundedRect(QRectF(self.width() - 22 - (len(STEPS) - n) * 16 + (0 if n != self.at else -6), 20, 16 if n == self.at else 8, 8), 4, 4)
        text(p, QRectF(22, 46, self.width() - 44, 32), ask, 20, T["fg"], 800, align=LEFT, elide=True)
        chosen = self.answers.get(key, [])
        for name, box in self.hits.items():
            hot = name == self.hot
            if name.startswith(("o:", "a:")):
                on = name.startswith("o:") and name[2:] in chosen
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["ac"]) if on else blend(cool(), T["fg"], .09 if hot else 0))
                p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
                text(p, box, name[2:], 13 if name.startswith("o:") else 12.5, T["on"] if on else T["mu" if name == "a:Не надо" else "fg"], 600, elide=True)
            elif name.startswith("s:"):
                _, low, high, _ = next(s for s in SLIDERS if s[0] == name[2:])
                value = self.levels[name[2:]]
                text(p, QRectF(box.left(), box.top() - 16, box.width() / 2, 16), low, 12.5, T["fg"], 600, align=LEFT)
                text(p, QRectF(box.center().x(), box.top() - 16, box.width() / 2, 16), high, 12.5, T["fg"], 600, align=Qt.AlignRight | Qt.AlignVCenter)
                y = box.center().y() + 6
                p.setPen(QPen(blend(cool(), T["fg"], .1), 6, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(QPointF(box.left(), y), QPointF(box.right(), y))
                p.setPen(QPen(QColor(T["ac"]), 6, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(QPointF(box.left(), y), QPointF(box.left() + box.width() * value, y))
                p.setPen(QPen(QColor(T["ac"]), 3))
                p.setBrush(QColor(T["card"]))
                p.drawEllipse(QPointF(box.left() + box.width() * value, y), 11, 11)
        if key == "done":
            p.setPen(QColor(T["fg"]))
            p.setFont(face(14, 500))
            p.drawText(QRectF(22, 90, self.width() - 44, self.helper().top() - 100), Qt.TextWordWrap, self.describe() or "Пока пусто: вернись назад и выбери хоть что-нибудь.")
        helper = self.helper()
        soft = QColor(T["ac"])
        soft.setAlphaF(.09)
        p.setPen(Qt.NoPen)
        p.setBrush(soft)
        p.drawRoundedRect(helper, 18, 18)
        head = "Помощник думает…" if self.busy else self.question[0] if self.question else self.note or "Могу расспросить о деталях, с ними герой выйдет живее"
        p.setPen(QColor(T["fg"]))
        p.setFont(face(14, 700))
        p.drawText(helper.adjusted(14, 10, -14, -92), Qt.TextWordWrap | Qt.AlignVCenter, head)
        if self.question and self.note:
            text(p, QRectF(helper.left() + 14, helper.bottom() - 22, helper.width() - 28, 16), self.note, 11, T["mu"], 500, align=LEFT, elide=True)
