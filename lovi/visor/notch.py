"""Чёлка вверху экрана: чисто чёрная, как вырез на старых телефонах. Слева рука точками в прямом эфире,
на распознанный жест поверх неё на миг вспыхивает его рисунок, справа пояснение, что сейчас происходит."""
import math
import time

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFontMetricsF, QGuiApplication, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from ..studio import face, menu, text
from ..toolparts import painter
from ..widgets import T, reduced_motion
from . import art

FLAGS = Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus
INK, DIM, FAINT = "#F6F4F1", "#9A938A", "#3A3632"
LEFT = Qt.AlignLeft | Qt.AlignVCenter
EAR, ROUND = 18, 24       # вогнутые «ушки» у кромки экрана и нижние углы
CURVE = .552              # управляющие точки, чтобы угол был круглым, а не заострённым
CALM = .3                 # «жду руку» должно продержаться столько: чёлка не дёргается на каждый промах камеры
QUIET_AFTER = {"lost": CALM, "rest": CALM, "face": .9}      # тихие состояния показываем, только если они не мимолётные
# чтобы чёлка не мельтешила: рука появляется после HAND_IN и держится ещё HAND_KEEP после пропажи,
# вторая рука так же, но строже; пропавший на миг поворот головы помним HEAD_KEEP
HAND_IN, HAND_KEEP = .2, .9
TWO_IN, TWO_KEEP = .6, .8
HEAD_KEEP = 1.0
FLASH = .98              # сколько секунд длится вспышка жеста вместе с возвратом точек
SHOWN, GONE = .55, .72   # рисунок виден, потом тает; точки возвращаются только после него
# состояние: заголовок, пояснение
WORDS = {"sleep": ("Сплю", "Покажи ладонь, чтобы разбудить"), "wake": ("Просыпаюсь", "Держи ладонь"),
         "move": ("Курсор", "Веду за указательным"), "click": ("Клик", "Щипок: левая кнопка"),
         "right": ("Правый клик", "Большой со средним"), "drag": ("Тащу", "Разожми, чтобы отпустить"),
         "scroll": ("Прокрутка", "Два пальца вверх или вниз"), "snipe": ("Снайпер", "В 4 раза точнее"),
         "pause": ("Пауза", "Ты взял мышь"), "lost": ("Жду руку", "Подними её в кадр"),
         "rest": ("Жду", "Подними указательный"), "tosleep": ("Засыпаю", "Держи кулак"),
         "off": ("Выключен", "Камера закрыта"), "shush": ("Тсс", "Держи палец у губ"),
         "dictate": ("Диктовка", "Держи «позвони»"),
         "face": ("Рука у лица", "Это не жест: не считаю"),
         "zoom": ("Масштаб", "Разводи или своди руки"), "volume": ("Громкость", "Крути кистью"),
         "play": ("Пауза или пуск", "Держи ладонь"), "played": ("Пауза или пуск", "Готово"),
         "like": ("Лайк", "Держи палец вверх"), "liked": ("Лайк", "Нажал на YouTube"),
         "dislike": ("Дизлайк", "Держи палец вниз"), "disliked": ("Дизлайк", "Нажал на YouTube"),
         "swipe_left": ("Назад", "5 секунд"), "swipe_right": ("Вперёд", "5 секунд"),
         "swipe_up": ("Следующее", "Взмах вверх"), "swipe_down": ("Предыдущее", "Взмах вниз"),
         "sent_left": ("Назад", "5 секунд"), "sent_right": ("Вперёд", "5 секунд"),
         "sent_down": ("Следующее", "Листаю дальше"), "sent_up": ("Предыдущее", "Листаю назад"),
         "muted": ("Без звука", "Ещё раз «тсс», чтобы вернуть"), "loud": ("Звук включён", "Слышно снова"),
         "custom": ("Свой жест", "Держи позу"), "did": ("Готово", "Свой жест"),
         "me": ("Это ты", "Жесты включены"), "stranger": ("Это не ты", "Чужие руки не слушаю"),
         "onlooker": ("Чужой взгляд", "Кивни, чтобы открыть экран"), "looked_away": ("Отвернулся", "Поставил на паузу"),
         "resumed": ("Снова тут", "Играю дальше"), "leaving": ("Тебя не видно", "Скоро замок"),
         "enroll": ("Запоминаю тебя", "Следуй за кольцом"), "yes": ("Кивок: да", "Открываю"),
         "no": ("Понял: нет", "Оставляю как есть"), "screen": ("Другой монитор", "Курсор переехал")}
# состояния, где вместо руки показываем голову, и как она на них смотрит
FACES = {"me": "", "stranger": "wow", "onlooker": "wow", "looked_away": "", "resumed": "", "leaving": "sad",
         "enroll": "", "yes": "", "no": "", "screen": ""}
# что вспыхивает, когда состояние началось
FLASHES = {"click": "click", "right": "right", "drag": "drag", "scroll": "scroll", "snipe": "snipe",
           "muted": "shush", "loud": "shush", "zoom": "zoom", "volume": "volume", "played": "play", "liked": "like",
           "disliked": "dislike", "sent_left": "seek", "sent_right": "seek", "sent_up": "feed", "sent_down": "feed"}
SMALL = ("sleep", "lost", "off", "pause")        # тут чёлка поменьше


def approach(value, goal, rate, dt):
    return value + (goal - value) * (1.0 if reduced_motion() else 1 - math.exp(-rate * dt))


def spring(value, speed, goal, stiff, dt):
    """Пружина без перелёта: трогается и встаёт мягко, скорость не скачет. Работает и с числом, и с точками."""
    if reduced_motion():
        return goal, speed * 0
    left = dt
    while left > 1e-6:
        h = min(1 / 240, left)
        left -= h
        speed = speed + (stiff * stiff * (goal - value) - 2 * stiff * speed) * h
        value = value + speed * h
    return value, speed


class Notch(QWidget):
    def __init__(self, engine, open_page):
        super().__init__(None, FLAGS | Qt.NoDropShadowWindowHint)
        self.engine, self.open_page = engine, open_page
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Открыть Visor · правая кнопка: выключить")
        self.setAccessibleName("Чёлка Visor")
        self.setFixedSize(500, 108)
        self.clock = QTimer(self)
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.setInterval(16)
        self.clock.timeout.connect(self.step)
        self.reset()

    def reset(self):
        self.state, self.previous, self.since = "sleep", "", 0.0
        self.wide, self.high = 120.0, 4.0      # растёт из кромки экрана
        self.wide_speed = self.high_speed = 0.0
        self.goal = None            # свежие точки руки в долях чёлки
        self.points = None
        self.speeds = None
        self.alpha = 0.0            # насколько виден скелет
        self.seen_dots = 1.0        # точки гаснут на время вспышки
        self.lamp = QColor("#6E675F")
        self.old = None             # прежняя надпись, пока тает
        self.asked, self.asked_at = "", 0.0
        self.gauge, self.shown_hold = art.Gauge(), 0.0
        self.side, self.place_ = 0.0, 0.0        # где стоит главная рука: 0 слева, 1 справа
        self.goal2, self.points2, self.speeds2, self.alpha2 = None, None, None, 0.0
        self.flash, self.flashed = "", 0.0
        self.extra = ""             # пояснение, которое меняется на ходу: отсчёт, сколько снимков
        self.head_goal, self.head_at, self.head_speed, self.head_alpha = None, np.zeros(3), np.zeros(3), 0.0
        self.hand_since, self.hand_seen = None, -1e9      # с какого мига рука в кадре и когда видели в последний раз
        self.two_since, self.two_seen, self.head_seen = None, -1e9, -1e9
        self.text_in = 1.0
        self.ticked = time.monotonic()

    def place(self):
        screen = QGuiApplication.primaryScreen().availableGeometry()
        self.move(screen.center().x() - self.width() // 2, screen.top())

    def showEvent(self, event):
        self.ticked = time.monotonic()
        self.clock.start()
        super().showEvent(event)

    def hideEvent(self, event):
        self.clock.stop()
        super().hideEvent(event)

    # --- что пришло с кадра ---
    @staticmethod
    def fit(points, aspect):
        """Точки кадра → квадрат 0..1: рука всегда по центру и одного размера, как бы близко ни была."""
        p = np.array(points, np.float64)
        p[:, 1] /= aspect
        low, high = p.min(0), p.max(0)
        palm = max(float(np.linalg.norm(p[9] - p[0])), 1e-6)
        side = max(float((high - low).max()), palm * 2.1)
        centre = (low + high) / 2
        return (p - centre) / side + .5

    def take(self, shot, now=None):
        """Что пришло с кадра. Камера то видит руку, то нет, а чёлка должна стоять спокойно: один вид
        за раз, появление и уход с задержкой."""
        now = time.monotonic() if now is None else now
        state = shot["state"] if shot["state"] in WORDS else "move"
        image = shot.get("image")
        aspect = image.width() / image.height() if image is not None and image.height() else 4 / 3
        # рука у самого лица (чешет глаз, поправляет волосы) — это не жест, и рисовать её незачем
        points = None if state == "face" else shot.get("points")
        other = None if points is None else shot.get("other")
        if points is not None:
            if now - self.hand_seen > .3:
                self.hand_since = now
            self.hand_seen = now
            if self.goal is not None or now - self.hand_since >= HAND_IN:
                self.goal = self.fit(points, aspect)
                if shot.get("right") is not None and self.goal2 is None:
                    right = float(shot["right"])
                    if right > .65 or right < .35:          # «не понять, какая» сторону не меняет
                        self.side = float(right > .5)
        elif now - self.hand_seen > HAND_KEEP:
            self.goal = None
        if other is not None:
            if now - self.two_seen > .3:
                self.two_since = now
            self.two_seen = now
            if self.goal is not None and (self.goal2 is not None or now - self.two_since >= TWO_IN):
                self.goal2 = self.fit(other, aspect)
                self.side = float(np.mean(points[:, 0]) > np.mean(other[:, 0]))     # каждая на своей стороне кадра
        elif now - self.two_seen > TWO_KEEP:
            self.goal2 = None
        if self.goal is None:
            self.goal2 = None
        self.gauge.feed(shot)
        head = shot.get("face")
        if head is not None and (state != "face" or self.head_goal is None):
            # пока рука закрывает лицо, поворот по нему врёт: держим прежний
            self.head_goal, self.head_seen = np.clip(np.array(head, np.float64), -1.0, 1.0), now
        elif head is not None:
            self.head_seen = now
        elif now - self.head_seen > HEAD_KEEP:
            self.head_goal = None
        self.extra = shot.get("note") or ""
        self.show_state(state, now)

    def show_state(self, state, now=None):
        now = time.monotonic() if now is None else now
        if state == self.state:
            self.asked = ""
            return
        if state in QUIET_AFTER and self.state not in ("sleep", "off"):
            if state != self.asked:
                self.asked, self.asked_at = state, now
            if now - self.asked_at < QUIET_AFTER[state]:
                return
        self.asked = ""
        if self.text_in > .5:
            self.old = self.lines()
        self.previous, self.state = self.state, state
        self.since = now
        self.text_in = 0.0
        key = FLASHES.get(state)
        if self.previous == "wake" and state not in ("sleep", "off"):
            key = "wake"
        elif self.previous == "tosleep" and state == "sleep":
            key = "sleep"
        elif self.previous == "click" and state == "drag":
            key = None                  # рисунок щипка уже на экране
        if key:
            self.pop(key)

    def pop(self, key):
        now = time.monotonic()
        if key == self.flash and now - self.flashed < SHOWN:
            return                      # тот же жест только что вспыхнул: не начинаем заново
        self.flash, self.flashed = key, now

    def lines(self):
        """(заголовок, пояснение) нынешнего состояния."""
        title, note = WORDS[self.state]
        return title, self.extra or note

    def size_goal(self):
        title, note = self.lines()
        words = max(QFontMetricsF(face(14, 800)).horizontalAdvance(title) + 22,
                    QFontMetricsF(face(11, 600)).horizontalAdvance(note))
        more = 70 if self.goal2 is not None else 0
        if self.state in SMALL:
            return min(max(66 + words + 44, 282), 410) + more * .6, 60.0
        return min(max(108 + words + 38, 340), 420) + more, 82.0

    def step(self):
        now = time.monotonic()
        dt, self.ticked = min(max(now - self.ticked, 0.0), .05), now
        wide, high = self.size_goal()
        self.wide, self.wide_speed = spring(self.wide, self.wide_speed, wide, 18, dt)
        self.high, self.high_speed = spring(self.high, self.high_speed, high, 18, dt)
        self.text_in = min(1.0, self.text_in + dt / .24)
        self.shown_hold = self.gauge.step(now)
        self.place_ = approach(self.place_, self.side, 12, dt)
        if self.goal2 is None:
            self.alpha2 = approach(self.alpha2, 0.0, 8, dt)
        else:
            if self.points2 is None or self.alpha2 < .02:
                self.points2, self.speeds2 = self.goal2.copy(), self.goal2 * 0
            else:
                self.points2, self.speeds2 = spring(self.points2, self.speeds2, self.goal2, 30, dt)
            self.alpha2 = approach(self.alpha2, 1.0, 14, dt)
        if self.head_goal is None:
            self.head_alpha = approach(self.head_alpha, 0.0, 8, dt)
        else:           # голова идёт пружиной, как рука: быстрой, но без рывков между кадрами
            self.head_at, self.head_speed = spring(self.head_at, self.head_speed, self.head_goal, 24, dt)
            self.head_alpha = approach(self.head_alpha, 1.0, 10, dt)
        lamp = QColor({"stranger": T["ac"], "onlooker": T["ac"], "leaving": "#E8B64C", "pause": "#E8B64C", "sleep": "#6E675F", "off": "#6E675F", "lost": "#6E675F"}.get(self.state, "#43BC88"))
        k = 1 - math.exp(-dt * 10)
        self.lamp = QColor.fromRgbF(*(a + (b - a) * k for a, b in zip(self.lamp.getRgbF()[:3], lamp.getRgbF()[:3])))
        age = now - self.flashed
        target = self.dots(age if self.flash and age < FLASH else None)
        self.seen_dots = approach(self.seen_dots, target, 40, dt)     # новая вспышка поверх старой не мигает
        if self.goal is None:
            self.alpha = approach(self.alpha, 0.0, 8, dt)
        else:
            if self.points is None or self.alpha < .02:
                self.points, self.speeds = self.goal.copy(), self.goal * 0
            else:                # точки идут пружиной: камера даёт 15–30 кадров, на экране ровные 60
                self.points, self.speeds = spring(self.points, self.speeds, self.goal, 30, dt)
            self.alpha = approach(self.alpha, 1.0, 14, dt)
        self.update()

    # --- рисунок ---
    def body(self):
        x = (self.width() - self.wide) / 2
        return QRectF(x, 0, self.wide, max(self.high, 1))

    def shape(self, box):
        """Чёрная капля от верхней кромки: вогнутые «ушки» сверху, круглые углы снизу."""
        ear = min(EAR, box.height() * .42)
        r = min(ROUND, box.height() - ear)
        left, right, bottom = box.left(), box.right(), box.bottom()
        e, c = ear * (1 - CURVE), r * (1 - CURVE)
        path = QPainterPath(QPointF(left - ear, 0))
        path.cubicTo(left - e, 0, left, e, left, ear)
        path.lineTo(left, bottom - r)
        path.cubicTo(left, bottom - c, left + c, bottom, left + r, bottom)
        path.lineTo(right - r, bottom)
        path.cubicTo(right - c, bottom, right, bottom - c, right, bottom - r)
        path.lineTo(right, ear)
        path.cubicTo(right, e, right + e, 0, right + ear, 0)
        path.closeSubpath()
        return path

    def stage(self, box, place=None):
        """Место руки: левая стоит слева, правая справа, посередине переезжает."""
        side = max(box.height() - 16, 1)
        place = self.place_ if place is None else place
        x = box.left() + 18 + (box.width() - 36 - side) * place
        return QRectF(x, box.top() + 6, side, side)

    def paintEvent(self, _):
        p = painter(self)
        box = self.body()
        outline = self.shape(box)
        p.fillPath(outline, QColor("#000000"))
        p.setClipPath(outline)
        now = time.monotonic()
        age = now - self.flashed
        flashing = self.flash and age < FLASH
        hand = self.stage(box)
        # голова вместо руки: когда говорим о лице или руки в кадре нет
        if self.head_alpha > .02 and (self.state in FACES or (self.points is None or self.alpha < .02) and not flashing):
            art.head(p, hand, *(float(v) for v in self.head_at), now, FACES.get(self.state, ""),
                     self.head_alpha * (.45 if self.state in ("sleep", "pause") else 1.0))
        else:
            self.hand(p, hand, now, age if flashing else None)
        if self.points2 is not None and self.alpha2 > .02:
            self.draw_dots(p, self.stage(box, 1.0 - round(self.side)), self.points2, self.alpha2)
        self.words(p, box, hand)
        if self.shown_hold > 0:
            line = QRectF(box.left() + 26, box.bottom() - 6, box.width() - 52, 3)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(FAINT))
            p.drawRoundedRect(line, 1.5, 1.5)
            p.setBrush(QColor(T["ac"]))
            p.drawRoundedRect(QRectF(line.left(), line.top(), line.width() * min(self.shown_hold, 1), 3), 1.5, 1.5)

    @staticmethod
    def dots(age):
        """Насколько видны точки: пока на их месте рисунок жеста, их нет совсем — никакого наслоения."""
        if age is None:
            return 1.0
        if age < GONE:
            return max(0.0, 1 - age / .07)
        return min(1.0, (age - GONE) / (FLASH - GONE))

    def draw_dots(self, p, area, points, alpha):
        """Кисть точками внутри квадрата area."""
        spots = [QPointF(area.left() + 4 + x * (area.width() - 8), area.top() + 4 + y * (area.height() - 8))
                 for x, y in points]
        k = max(area.height() / 66, .6)
        p.setOpacity(alpha * (.35 if self.state in ("sleep", "pause") else 1.0))
        p.setPen(QPen(QColor(255, 255, 255, 70), 1.4 * k, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        for chain in art.BONES:
            for a, b in zip(chain, chain[1:]):
                p.drawLine(spots[a], spots[b])
        p.setPen(Qt.NoPen)
        for i, spot in enumerate(spots):
            tip = i in (4, 8, 12, 16, 20)
            p.setBrush(QColor(T["ac"] if tip else INK))
            size = (2.6 if tip else 1.7) * k
            p.drawEllipse(spot, size, size)
        p.setOpacity(1)

    def hand(self, p, area, now, age):
        dots = self.seen_dots
        if self.points is None or self.alpha < .02:
            if age is None:                                       # руки нет: тихо дышит ладонь
                p.setOpacity(.55 + .25 * math.sin(now * 2.4))
                art.hand(p, "wake", area.adjusted(area.width() * .2, area.height() * .2, -area.width() * .2,
                                                  -area.height() * .2), with_badge=False)
                p.setOpacity(1)
        elif dots > 0:
            self.draw_dots(p, area, self.points, self.alpha * dots)
        if age is None or age >= GONE:
            return
        # волна расходится вокруг рисунка, а не поверх него
        t = age / .55
        if t <= 1:
            colour = QColor(T["ac"])
            colour.setAlphaF(.85 * (1 - t))
            p.setPen(QPen(colour, 2.4 * (1 - t) + .6))
            p.setBrush(Qt.NoBrush)
            radius = area.width() * (.44 + .2 * (1 - (1 - t) ** 3))
            p.drawEllipse(area.center(), radius, radius)
        # рисунок жеста выпрыгивает на место руки и тает
        grow = min(age / .22, 1.0)
        over = 1 + 2.6 * (grow - 1) ** 3 + 1.6 * (grow - 1) ** 2      # чуть перелетает и садится
        fade = 1.0 if age < SHOWN else max(0.0, 1 - (age - SHOWN) / (GONE - SHOWN))
        side = area.width() * .74 * (.45 + .55 * over)
        if side > 1:
            icon = QRectF(area.center().x() - side / 2, area.center().y() - side / 2, side, side)
            p.setOpacity(fade * min(age / .09, 1.0))
            art.hand(p, self.flash, icon, with_badge=False)
            p.setOpacity(1)

    def words(self, p, box, hand):
        # слова — там, где нет руки; пока рука переезжает на другую сторону, они гаснут
        stage = max(box.height() - 16, 1)
        two = self.alpha2 if self.points2 is not None else 0.0
        right = self.place_ >= .5
        x = box.left() + 22 if right and two < .5 else box.left() + 18 + stage + 14
        end = box.right() - 18 - stage - 14 if right or two >= .5 else box.right() - 18
        room = end - x
        if room < 30:
            return
        sliding = min(1.0, abs(self.place_ - .5) * 3)
        mid = box.center().y() - (2 if self.state in art.HOLDS else 0)
        # старая надпись уходит вверх и тает, новая поднимается снизу: без мигания
        leaving = max(0.0, 1 - self.text_in / .4)
        coming = max(0.0, (self.text_in - .3) / .7)
        coming = 1 - (1 - coming) ** 3
        layers = [(self.lines(), coming, (1 - coming) * 8)]
        if self.old and leaving > 0:
            layers.append((self.old, leaving, -(1 - leaving) * 6))
        for (title, note), alpha, rise in layers:
            p.setOpacity(alpha * sliding)
            text(p, QRectF(x, mid - 19 + rise, room - 14, 20), title, 14, INK, 800, align=LEFT)
            text(p, QRectF(x, mid + 2 + rise, room, 17), note, 11, DIM, 600, align=LEFT, elide=True)
        p.setOpacity(1)
        # огонёк камеры, как у телефона: зелёный — вижу и веду, янтарный — пауза, серый — сплю
        p.setPen(Qt.NoPen)
        p.setBrush(self.lamp)
        # огонёк уходит туда, где нет руки
        spot = (QPointF(box.right() - 12, box.top() + 14) if two >= .5 else
                QPointF(box.right() - 20 if not right else box.left() + 14, mid - 10))
        p.drawEllipse(spot, 3.2, 3.2)
        shown = min(max((box.height() - 64) / 16, 0.0), 1.0)       # режим проступает, когда чёлка выросла
        if shown:
            mode = {"media": "пульт"}.get(self.engine.settings()["mode"], "тачпад")
            p.setOpacity(shown)
            text(p, QRectF(x, box.bottom() - 23, room - 6, 14), mode, 9, "#5E5851", 800,
                 align=Qt.AlignRight | Qt.AlignVCenter)
            p.setOpacity(1)

    def mousePressEvent(self, event):
        if not self.body().contains(event.position()):
            return
        if event.button() == Qt.RightButton:
            box = menu(self, [("Открыть Visor", self.open_page), ("Выключить Visor", self.engine.stop)])
            box.popup(self.mapToGlobal(event.position().toPoint()))
        else:
            self.open_page()
