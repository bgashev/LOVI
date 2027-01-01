"""Обучение: по шагу на жест, всё на учебном поле внутри окна. Настоящая мышь не двигается —
жесты идут сюда, а курсор на поле ведёт та же пружина, что и настоящий.

Practice считает задания (проверяется без окна), Lesson рисует и слушает камеру."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from ..studio import face, text
from ..toolparts import painter
from ..widgets import T, reduced_motion
from . import art
from .mover import Glide

# ключ жеста, заголовок, что сделать
STEPS = (("wake", "Разбуди Visor", "Покажи камере открытую ладонь и подержи секунду"),
         ("move", "Веди курсор", "Подними указательный палец и собери три кружка"),
         ("click", "Щёлкни", "Наведи на кружок и соедини большой с указательным"),
         ("right", "Правый клик", "На карточке соедини большой со средним, остальные раскрой"),
         ("drag", "Перетащи", "Щипни файл и, не разжимая пальцев, донеси до папки"),
         ("scroll", "Прокрути", "Два пальца вверх или вниз: найди строку со звездой"),
         ("zoom", "Две руки", "Щипни обеими руками и разведи их, чтобы увеличить картинку"),
         ("snipe", "Прицелься", "Отведи большой палец: курсор замедлится. Задержись на точке"),
         ("shush", "Тсс", "Приложи указательный палец к губам и замри: так выключается звук"),
         ("dictate", "Продиктуй", "Отогни большой и мизинец, как «позвони», и подержи: так начинается диктовка"),
         ("sleep", "Отпусти", "Сожми кулак на секунду, и Visor уснёт"))
SPOTS = ((.2, .34), (.74, .24), (.56, .74))
TINY = ((.68, .36), (.3, .68))
ROWS, STAR, ROW = 24, 17, 46        # список прокрутки: строк, где звезда, высота строки
CHEER, PATIENCE = 1.0, 25.0         # сколько длится «получилось» и когда предложить пропустить


class Practice:
    """Учебное поле одного шага: где цели и выполнено ли задание."""

    def __init__(self, size=(900, 460)):
        self.size = size
        self.at = (size[0] / 2, size[1] / 2)
        self.begin(0)

    def begin(self, step):
        self.step, self.key = step, STEPS[step][0]
        self.count, self.stay, self.done = 0, 0.0, False
        self.was_awake, self.carried, self.menu, self.offset = False, None, None, 0.0
        self.scale = 1.0
        width, height = self.size
        self.file = [width * .2, height * .52]

    def spot(self):
        """Текущая цель: (x, y, радиус) или None."""
        width, height = self.size
        if self.key in ("move", "click") and self.count < 3:
            x, y = SPOTS[self.count]
            return x * width, y * height, 34
        if self.key == "snipe" and self.count < 2:
            x, y = TINY[self.count]
            return x * width, y * height, 7
        return None

    def card(self):
        width, height = self.size
        return QRectF(width / 2 - 130, height / 2 - 70, 260, 140)

    def folder(self):
        width, height = self.size
        return QRectF(width * .78 - 62, height * .52 - 52, 124, 104)

    def near(self, x, y, radius):
        return math.hypot(self.at[0] - x, self.at[1] - y) <= radius

    def limit(self):
        return max(0.0, ROWS * ROW - self.size[1] + 24)

    def star(self):
        """Середина строки со звездой на поле."""
        return 12 + STAR * ROW + ROW / 2 - self.offset

    def act(self, action):
        """Действие жеста: down, up, click или scroll."""
        kind = action[0]
        if kind == "scroll":
            self.offset = min(max(self.offset - action[2], 0.0), self.limit())
        if self.done:
            return
        if kind == "zoom" and self.key == "zoom":
            self.scale = min(max(self.scale * 1.12 ** action[1], .6), 2.4)
            self.done = self.scale >= 1.6
        elif kind == "down" and self.key == "click":
            spot = self.spot()
            if spot and self.near(spot[0], spot[1], spot[2] + 6):
                self.count += 1
                self.done = self.count == 3
        elif kind == "custom" and action[1] == "dictate" and self.key == "dictate":
            self.done = True        # в уроке настоящую диктовку не запускаем
        elif kind == "mute" and self.key == "shush":
            self.done = True        # в уроке звук не трогаем
        elif kind == "click" and action[1] == "right" and self.key == "right":
            if self.card().contains(QPointF(*self.at)):
                self.menu = self.at
                self.done = True
        elif self.key == "drag":
            if kind == "down" and self.near(self.file[0], self.file[1], 56):
                self.carried = (self.file[0] - self.at[0], self.file[1] - self.at[1])
            elif kind == "up" and self.carried:
                self.carried = None
                if self.folder().adjusted(-24, -24, 24, 24).contains(QPointF(*self.file)):
                    self.done = True
                else:
                    self.file = [self.size[0] * .2, self.size[1] * .52]      # мимо: файл вернулся

    def tick(self, dt, at, state, awake):
        """Шаг времени. state — что сейчас делает рука по мнению Visor."""
        self.at = at
        if self.carried:
            self.file = [at[0] + self.carried[0], at[1] + self.carried[1]]
        if self.done:
            return True
        if self.key == "wake":
            self.done = awake
        elif self.key == "sleep":
            self.was_awake = self.was_awake or awake
            self.done = self.was_awake and not awake
        elif self.key in ("move", "snipe") and self.spot():
            x, y, radius = self.spot()
            on = self.near(x, y, radius + 9) and (self.key == "move" or state == "snipe")
            self.stay = self.stay + dt if on else max(0.0, self.stay - dt * 2)
            if self.stay >= (.25 if self.key == "move" else .6):
                self.count, self.stay = self.count + 1, 0.0
                self.done = self.spot() is None
        elif self.key == "scroll":
            on = abs(self.star() - self.size[1] / 2) < ROW * 1.2
            self.stay = self.stay + dt if on else max(0.0, self.stay - dt * 2)
            self.done = self.stay >= .7
        return self.done


class Field:
    """Мышь учебного поля: то, что умеет настоящая, для пружины курсора."""

    def __init__(self, practice):
        self.practice = practice
        width, height = practice.size
        self.spot = [width / 2, height / 2]

    def screen(self):
        return 0, 0, *self.practice.size

    def where(self):
        return tuple(self.spot)

    def to(self, x, y):
        self.spot = [x, y]
        self.practice.at = (x, y)

    def do(self, action):
        self.practice.act(action)


class Lesson(QWidget):
    """Поверх страницы Visor: вступление, по шагу на жест и «готово»."""

    def __init__(self, parent, engine, finished):
        super().__init__(parent)
        self.engine, self.finished = engine, finished
        self.setAccessibleName("Обучение Visor")
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.stage, self.step = "intro", 0          # intro → steps → done
        self.kept = "pad"
        self.practice, self.field, self.glide = Practice(), None, None
        self.shot, self.points, self.gauge = None, None, art.Gauge()
        self.began, self.cheered, self.over = time.monotonic(), 0.0, ""
        self.ticked, self.started_here = self.began, False
        self.clock = QTimer(self)
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.setInterval(16)
        self.clock.timeout.connect(self.tick)
        engine.seen.connect(self.take)
        self.listening = True
        self.clock.start()

    # --- раскладка ---
    def board(self):
        """Учебное поле на экране."""
        return QRectF(300, 116, max(300, self.width() - 324), max(240, self.height() - 190))

    def buttons(self):
        """Что можно нажать настоящей мышью: ключ → прямоугольник."""
        width, height = self.width(), self.height()
        out = {}
        if self.stage == "intro":
            out["start"] = QRectF(width / 2 - 110, height / 2 + 112, 220, 46)
            out["later"] = QRectF(width / 2 - 60, height / 2 + 170, 120, 30)
        elif self.stage == "done":
            out["finish"] = QRectF(width / 2 - 110, height / 2 + 112, 220, 46)
        else:
            out["later"] = QRectF(width - 128, 20, 104, 34)
            if time.monotonic() - self.began > PATIENCE and not self.cheered:
                out["skip"] = QRectF(width - 224, height - 54, 200, 34)
        return out

    # --- ход урока ---
    def start(self):
        """Включить камеру и увести жесты на учебное поле."""
        self.started_here = not self.engine.on
        if not self.engine.on:
            self.engine.start()
        if not self.engine.on:          # камеры нет или нет разрешения: причину покажет страница
            return self.quit()
        self.kept = self.engine.settings()["mode"]
        board = self.board()
        self.practice = Practice((int(board.width()), int(board.height())))
        self.stage = "steps"
        self.go(0)
        if self.engine.settings()["mode"] == "media":
            self.engine.apply("mode", "pad")          # учим жестам мыши; пульт после урока вернётся
        self.engine.practise(Pupil(self))
        if self.engine.brain:
            self.engine.brain.sleep()   # урок начинается с пробуждения

    def go(self, step):
        self.step = step
        self.practice.begin(step)
        self.field = Field(self.practice)
        if self.glide is not None:
            self.field.spot = [self.glide.x, self.glide.y]
        self.practice.at = self.field.where()
        stiff = self.engine.mover.glide.stiff if self.engine.mover else 36.0
        self.glide = Glide(self.field, stiff)
        self.began, self.cheered = time.monotonic(), 0.0

    def skip(self):
        self.advance()

    def advance(self):
        step = self.step + 1
        if step < len(STEPS) and STEPS[step][0] == "shush" and not self.engine.settings()["shush"]:
            step += 1               # жест выключен в настройках: не учим
        if step < len(STEPS):
            self.go(step)
        else:
            self.stage, self.began = "done", time.monotonic()
            self.engine.practise(None)
            if self.engine.brain:
                self.engine.brain.sleep()
            self.engine.set("taught", True)

    def take(self, shot):
        if self.stage != "steps" or "actions" not in shot:
            return
        self.shot = shot
        now = time.monotonic()
        for action in shot["actions"]:
            self.glide.push(action)
        self.glide.frame(now)

    def tick(self):
        now = time.monotonic()
        dt, self.ticked = min(now - self.ticked, .05), now
        if self.stage == "steps" and self.shot is not None:
            self.gauge.feed(self.shot)
            self.gauge.step(now)
            goal = self.shot["points"]
            self.points = (None if goal is None else goal.copy() if self.points is None
                           else self.points + (goal - self.points) * min(1.0, dt * 30))
            if not self.cheered:
                self.glide.tick(now, dt)
                if self.practice.tick(dt, self.field.where(), self.shot["state"], self.shot["awake"]):
                    self.cheered = now
            elif now - self.cheered >= CHEER:
                self.advance()
        self.update()

    def shutdown(self):
        """Убрать урок: мышь вернуть, камеру — как было."""
        self.clock.stop()
        if self.engine.brain and self.stage != "intro":
            self.engine.brain.settings.update(mode=self.kept)
        if self.listening:
            self.listening = False
            self.engine.seen.disconnect(self.take)
        if self.engine.school is not None:
            self.engine.practise(None)

    def quit(self):
        """«Позже»: закрыть. Включённое ради урока выключаем."""
        self.shutdown()
        if self.started_here and self.stage == "steps" and self.engine.on:
            self.engine.stop()
        self.finished(False)

    def finish(self):
        self.shutdown()
        self.finished(True)

    # --- настоящая мышь и клавиши ---
    def at_button(self, at):
        return next((key for key, box in self.buttons().items() if box.contains(at)), "")

    def mouseMoveEvent(self, event):
        self.over = self.at_button(event.position())
        if self.over:
            self.setCursor(Qt.PointingHandCursor)
        else:
            self.unsetCursor()

    def mousePressEvent(self, event):
        key = self.at_button(event.position()) if event.button() == Qt.LeftButton else ""
        if key:
            {"start": self.start, "later": self.quit, "skip": self.skip, "finish": self.finish}[key]()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.quit()

    # --- рисунок ---
    def paintEvent(self, _):
        p = painter(self)
        p.fillRect(self.rect(), QColor(T["bg"]))
        since = time.monotonic() - self.began
        appear = 1.0 if reduced_motion() else 1 - (1 - min(since / .4, 1)) ** 3
        p.setOpacity(appear)
        if self.stage == "intro":
            self.middle(p, "wake", "Научу управлять рукой",
                        "Все жесты за пару минут. Настоящая мышь в это время не двигается.", appear)
            self.big(p, "start", "Начать обучение")
            self.quiet(p, "later", "Позже")
        elif self.stage == "done":
            self.confetti(p, since)
            self.middle(p, "wake", "Готово, ты всё умеешь",
                        "Visor сейчас спит: покажи ладонь, и начнём. Esc или два кулака выключают его.", appear)
            self.big(p, "finish", "Пользоваться")
        else:
            self.lesson(p, appear)

    def middle(self, p, key, title, line, appear):
        cx, cy = self.width() / 2, self.height() / 2 - 70 + 18 * (1 - appear)
        halo = QColor(T["ac"])
        for radius, alpha in ((96, 22), (74, 34)):
            halo.setAlpha(alpha)
            p.setPen(Qt.NoPen)
            p.setBrush(halo)
            breathe = 0 if reduced_motion() else 3 * math.sin(self.ticked * 1.8 + radius)
            p.drawEllipse(QPointF(cx, cy), radius + breathe, radius + breathe)
        art.hand(p, key, QRectF(cx - 56, cy - 56, 112, 112), None if reduced_motion() else self.ticked,
                 with_badge=False)
        text(p, QRectF(0, cy + 108, self.width(), 34), title, 24, None, 800, True)
        text(p, QRectF(20, cy + 146, self.width() - 40, 20), line, 13, T["mu"], 500, elide=True)

    def big(self, p, key, words):
        box = self.buttons()[key]
        if self.over == key:
            box = box.adjusted(-3, -2, 3, 2)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        text(p, box, words, 14, T["on"], 800)

    def quiet(self, p, key, words):
        box = self.buttons().get(key)
        if box is None:
            return
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft" if self.over == key else "card"]))
        p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        text(p, box, words, 12, T["fg" if self.over == key else "mu"], 700)

    def lesson(self, p, appear):
        key, title, how = STEPS[self.step]
        slide = 24 * (1 - appear)
        # точки шагов: пройденные сплошные, нынешняя вытянута
        x = 24.0
        for i in range(len(STEPS)):
            wide = 26 if i == self.step else 8
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"] if i <= self.step else T["soft"]))
            p.drawRoundedRect(QRectF(x, 33, wide, 8), 4, 4)
            x += wide + 7
        text(p, QRectF(x + 8, 27, 120, 20), f"{self.step + 1} из {len(STEPS)}", 11, T["mu"], 700,
             align=Qt.AlignLeft | Qt.AlignVCenter)
        text(p, QRectF(24 + slide, 56, self.width() - 48, 30), title, 22, None, 800, True,
             align=Qt.AlignLeft | Qt.AlignVCenter)
        text(p, QRectF(24 + slide, 86, self.width() - 48, 20), how, 13, T["mu"], 500,
             align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        self.quiet(p, "later", "Позже")
        self.guide(p, key)
        board = self.board()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(board, 24, 24)
        p.save()
        clip = QPainterPath()
        clip.addRoundedRect(board, 24, 24)
        p.setClipPath(clip)
        p.translate(board.topLeft())
        self.targets(p, key)
        if self.shot is not None and self.shot["awake"]:
            self.pointer(p)
        p.restore()
        self.status(p, board)
        self.quiet(p, "skip", "Не получается? Пропустить")

    def guide(self, p, key):
        """Слева: как выглядит жест и что сейчас видит камера."""
        high = self.board().height()
        card = QRectF(24, 116, 260, high - 160)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(card, 24, 24)
        side = min(132, card.height() - 40)
        art.hand(p, key, QRectF(card.center().x() - side / 2, card.center().y() - side / 2, side, side),
                 self.ticked)
        view = QRectF(24, card.bottom() + 12, 260, 148)
        p.setBrush(QColor("#201d1a"))
        p.drawRoundedRect(view, 20, 20)
        if self.shot is None:
            text(p, view, "Открываю камеру…", 12, "#99F4F0E9", 600)
            return
        image = self.engine.preview or self.shot["image"]
        k = max(view.width() / image.width(), view.height() / image.height())
        frame = QRectF(view.center().x() - image.width() * k / 2, view.center().y() - image.height() * k / 2,
                       image.width() * k, image.height() * k)
        p.save()
        clip = QPainterPath()
        clip.addRoundedRect(view, 20, 20)
        p.setClipPath(clip)
        p.drawImage(frame, image)
        if self.points is not None:
            place = lambda x, y: (frame.left() + x * frame.width(), frame.top() + y * frame.height())
            art.skeleton(p, self.points, place, .6)
            if self.shot.get("other") is not None:
                art.skeleton(p, self.shot["other"], place, .6)
        p.restore()

    def status(self, p, board):
        if self.shot is None:
            return
        state, awake = self.shot["state"], self.shot["awake"]
        if self.cheered:
            words, colour = "Получилось!", T["ok"]
        elif self.shot["points"] is None:
            words, colour = "Не вижу руку: подними её в кадр", T["mu"]
        elif not awake and STEPS[self.step][0] not in ("wake", "sleep"):
            words, colour = "Visor уснул: покажи ладонь на секунду", T["ac"]
        else:
            words = {"wake": "Держи ладонь…", "tosleep": "Держи кулак…", "move": "Вижу: ведёшь курсор",
                     "click": "Вижу щипок", "drag": "Тащишь", "scroll": "Вижу: прокрутка",
                     "snipe": "Снайпер включён", "right": "Вижу правый щипок",
                     "face": "Рука у лица: вынеси её чуть вперёд",
                     "rest": "Подними кисть пальцами вверх", "zoom": "Вижу два щипка"}.get(state, "Вижу руку")
            colour = T["fg"]
            if state == "shush":
                words = "Держи палец у губ…"
        p.setFont(face(12, 800))
        wide = p.fontMetrics().horizontalAdvance(words) + 40
        pill = QRectF(board.center().x() - wide / 2, self.height() - 54, wide, 34)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(pill, 17, 17)
        text(p, pill, words, 12, colour, 800)
        if self.gauge.value and not self.cheered:
            art.ring(p, board.center(), 46, self.gauge.value, 7, T["soft"])

    def targets(self, p, key):
        practice, t = self.practice, self.ticked
        width, height = practice.size
        mid = QPointF(width / 2, height / 2)
        if key in ("wake", "sleep", "shush"):
            art.hand(p, key, QRectF(mid.x() - 80, mid.y() - 80, 160, 160), None, with_badge=False)
            if self.cheered:
                self.tick_mark(p, mid)
            return
        if key in ("move", "click", "snipe"):
            spot = practice.spot()
            total = 2 if key == "snipe" else 3
            text(p, QRectF(0, 14, width, 20), f"{practice.count} из {total}", 13, T["mu"], 800)
            done = TINY if key == "snipe" else SPOTS
            for x, y in done[:practice.count]:
                self.tick_mark(p, QPointF(x * width, y * height), 16)
            if spot:
                x, y, radius = spot
                pulse = 0 if reduced_motion() else math.sin(t * 4)
                glow = QColor(T["ac"])
                glow.setAlpha(50)
                p.setPen(Qt.NoPen)
                p.setBrush(glow)
                p.drawEllipse(QPointF(x, y), radius + 10 + 4 * pulse, radius + 10 + 4 * pulse)
                p.setBrush(QColor(T["ac"]))
                p.drawEllipse(QPointF(x, y), radius, radius)
                if practice.stay:
                    art.ring(p, QPointF(x, y), radius + 8, min(practice.stay / (.6 if key == "snipe" else .25), 1), 4,
                             T["soft"])
        elif key == "right":
            card = practice.card()
            p.setPen(QPen(QColor(T["ac"]), 2, Qt.DashLine))
            p.setBrush(QColor(T["soft"]))
            p.drawRoundedRect(card, 20, 20)
            text(p, card, "Правый клик здесь", 15, None, 800)
            if practice.menu:
                grow = 1 if reduced_motion() else 1 - (1 - min((time.monotonic() - self.cheered) / .25, 1)) ** 3
                menu = QRectF(practice.menu[0], practice.menu[1], 170 * grow, 108 * grow)
                p.setPen(QPen(QColor(T["line"]), 1))
                p.setBrush(QColor(T["card"]))
                p.drawRoundedRect(menu, 14, 14)
                if grow > .9:
                    for i, words in enumerate(("Открыть", "Переименовать", "Удалить")):
                        text(p, QRectF(menu.left() + 16, menu.top() + 10 + i * 30, 150, 28), words, 13, None, 700,
                             align=Qt.AlignLeft | Qt.AlignVCenter)
        elif key == "drag":
            folder = practice.folder()
            inside = folder.adjusted(-24, -24, 24, 24).contains(QPointF(*practice.file))
            tone = QColor(T["ok"] if self.cheered or inside else T["ac"])
            p.setPen(Qt.NoPen)
            p.setBrush(tone.darker(125))
            p.drawRoundedRect(QRectF(folder.left(), folder.top(), 56, 30), 10, 10)
            p.setBrush(tone)
            p.drawRoundedRect(folder.adjusted(0, 16, 0, 0), 14, 14)
            if self.cheered:
                self.tick_mark(p, folder.center() + QPointF(0, 8))
            else:
                x, y = practice.file
                lift = 8 if practice.carried else 0
                sheet = QRectF(x - 30, y - 38 - lift, 60, 76)
                p.setBrush(QColor(0, 0, 0, 60))
                p.drawRoundedRect(sheet.translated(0, 4 + lift), 10, 10)
                p.setBrush(QColor("#F4F0E9"))
                p.drawRoundedRect(sheet, 10, 10)
                p.setPen(QPen(QColor(T["ac"]), 4, Qt.SolidLine, Qt.RoundCap))
                for i in range(3):
                    p.drawLine(QPointF(sheet.left() + 13, sheet.top() + 24 + i * 14),
                               QPointF(sheet.right() - (13 if i < 2 else 26), sheet.top() + 24 + i * 14))
        elif key == "zoom":
            side = 130 * practice.scale
            art.hand(p, "zoom", QRectF(mid.x() - side / 2, mid.y() - side / 2, side, side), None, with_badge=False)
            text(p, QRectF(0, 14, width, 20), f"{round(practice.scale * 100)}%", 13, T["mu"], 800)
            if self.cheered:
                self.tick_mark(p, mid + QPointF(side * .42, -side * .42), 18)
        elif key == "scroll":
            for i in range(ROWS):
                y = 12 + i * ROW - practice.offset
                if y + ROW < 0 or y > height:
                    continue
                row = QRectF(width / 2 - 200, y + 4, 400, ROW - 8)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["ac"] if i == STAR else T["soft"]))
                p.drawRoundedRect(row, 12, 12)
                if i == STAR:
                    text(p, row, "★  вот эта строка", 14, T["on"], 800)
                else:
                    p.setBrush(QColor(T["line"]))
                    p.drawRoundedRect(QRectF(row.left() + 16, row.center().y() - 4, 90 + (i * 47) % 200, 8), 4, 4)
            away = practice.star() - height / 2
            if abs(away) > ROW * 1.2:
                text(p, QRectF(width - 90, height / 2 - 20, 74, 40), "ниже ↓" if away > 0 else "выше ↑", 13,
                     T["ac"], 800)
            if practice.stay:
                art.ring(p, QPointF(width / 2 + 240, practice.star()), 14, min(practice.stay / .7, 1), 4, T["soft"])

    def tick_mark(self, p, at, radius=30):
        grow = 1.0
        if self.cheered and not reduced_motion():
            u = min((time.monotonic() - self.cheered) / .35, 1)
            grow = 1 + 2.4 * (u - 1) ** 3 + 1.4 * (u - 1) ** 2      # с лёгким перелётом
        r = radius * max(grow, 0)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ok"]))
        p.drawEllipse(at, r, r)
        p.setPen(QPen(QColor("#ffffff"), max(2.0, r * .16), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        p.drawPolyline([at + QPointF(-r * .42, 0), at + QPointF(-r * .1, r * .32), at + QPointF(r * .44, -r * .3)])

    def pointer(self, p):
        """Учебный курсор: стрелка и кольцо, которое сжимается на щипке."""
        x, y = self.field.where()
        state = self.shot["state"]
        pinch = state in ("click", "drag", "right") or self.glide.held
        colour = QColor(T["ac"])
        fill = QColor(colour)
        fill.setAlpha(70 if pinch else 0)
        p.setPen(QPen(colour, 3 if pinch else 1.8))
        p.setBrush(fill)
        radius = 11 if pinch else 24 if state == "snipe" else 17
        p.drawEllipse(QPointF(x, y), radius, radius)
        arrow = QPainterPath(QPointF(x, y))
        for dx, dy in ((0, 19), (4.6, 14.8), (8, 22), (11.6, 20.4), (8.2, 13.4), (14, 13)):
            arrow.lineTo(x + dx, y + dy)
        arrow.closeSubpath()
        p.setPen(QPen(QColor("#1b1917"), 1.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(QColor("#ffffff"))
        p.drawPath(arrow)

    def confetti(self, p, since):
        if reduced_motion() or since > 2.2:
            return
        colours = (T["ac"], T["ac2"], T["ok"], "#F6AA28")
        p.save()
        p.setOpacity(max(0.0, 1 - since / 2.2))
        p.setPen(Qt.NoPen)
        for i in range(70):
            angle, speed = i * 2.399963, 120 + (i * 53) % 260
            x = self.width() / 2 + math.cos(angle) * speed * since
            y = self.height() / 2 - 70 + math.sin(angle) * speed * since + 190 * since * since
            p.setBrush(QColor(colours[i % 4]))
            p.drawEllipse(QPointF(x, y), 3 + i % 3, 3 + i % 3)
        p.restore()


class Pupil:
    """То, что движку нужно знать об ученике: размер поля и где учебный курсор."""

    def __init__(self, lesson):
        self.size = lesson.practice.size
        self.lesson = lesson

    @property
    def at(self):
        glide = self.lesson.glide
        return glide.tx, glide.ty
