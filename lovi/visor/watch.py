"""Что делать с лицом: ушёл, чужой за плечом, отвернулся, кивнул, повернулся ко второму монитору.
Без Qt, без камеры и без системы: на вход лица и время, на выход события. Всё проверяется на числах."""
import math

LOCK_AFTER, WARN = 30.0, 10.0          # без тебя столько до замка; из них столько идёт отсчёт
PEEK, CLEAR, SNOOZE = 1.0, 2.0, 60.0   # чужой взгляд: сколько держаться, сколько пропасть, сколько потом молчать
AWAY, BACK = 1.0, .6                   # отвернулся и вернулся: сколько держаться
TURNED, FRONT = .42, .25               # поворот головы: отвернулся / смотрит прямо
SIDE_ON, SIDE_OFF, SIDE_HOLD = .28, .14, .35      # поворот ко второму монитору
NOD, SHAKE, ASKING = .06, .12, 1.8     # размах кивка и поворота «нет», за сколько секунд


def turn(marks):
    """(поворот, наклон) головы по пяти точкам. Поворот > 0 — человек смотрит направо (кадр зеркальный)."""
    eyes, lips, nose = marks[0:2].mean(0), marks[3:5].mean(0), marks[2]
    across = max(math.hypot(*(marks[1] - marks[0])), 1e-6)
    down = max(float(lips[1] - eyes[1]), 1e-6)
    return float(nose[0] - eyes[0]) / across, float(nose[1] - eyes[1]) / down


def swings(values, size):
    """Сколько раз значение сходило туда-обратно с размахом не меньше size."""
    count, way, edge = 0, 0, values[0]
    for value in values[1:]:
        if way >= 0 and value < edge - size:
            count, way, edge = count + (way > 0), -1, value
        elif way <= 0 and value > edge + size:
            count, way, edge = count + (way < 0), 1, value
        elif (way > 0 and value > edge) or (way < 0 and value < edge):
            edge = value
    return count


class Watch:
    def __init__(self):
        self.seen = None                 # когда в последний раз видели тебя (лицо или руку)
        self.locked = False
        self.veil = False
        self.peek_since = self.clear_since = None
        self.snooze = -1e9
        self.paused = False              # видео остановили мы
        self.away_since = self.back_since = None
        self.base = None                 # как голова стоит, когда смотрят в главный монитор
        self.level = None                # обычный наклон головы
        self.side, self.side_want, self.side_since = 0, 0, 0.0
        self.trail = []                  # (когда, поворот, наклон) для кивка
        self.yaw = self.pitch = 0.0
        self.countdown = None
        self.there = False
        self.last = None

    def dismiss(self, now):
        """Хозяин сам открыл экран: помолчать минуту."""
        self.snooze = now + SNOOZE
        was, self.veil = self.veil, False
        self.peek_since = None
        return was

    def update(self, faces, now, hand=False, idle=None, settings=None, screens=None, playing=None, others=False):
        """faces — все лица, крупные первыми (главное — твоё); hand — рука в кадре; idle — сколько секунд не трогали
        мышь и клавиши; screens — стороны лишних мониторов {-1, 1}; playing() — играет ли звук;
        others — главное лицо чужое. Возвращает события по порядку."""
        settings = settings or {}
        events = []
        dt = min(max(now - self.last, 0.0), .5) if self.last is not None else 0.0
        self.last = now
        main = faces[0] if faces else None
        self.there = main is not None
        if main is not None:
            yaw, pitch = turn(main["marks"])
            if self.base is None:
                self.base, self.level = max(-.2, min(.2, yaw)), pitch
            if abs(yaw - self.base) < .15:             # привыкаем к тому, как стоит камера
                self.base += (yaw - self.base) * min(dt / 8, 1)
                self.level += (pitch - self.level) * min(dt / 8, 1)
            self.yaw, self.pitch = yaw - self.base, pitch - self.level
            self.trail.append((now, yaw, pitch))
        self.trail = [p for p in self.trail if now - p[0] <= ASKING]
        self._gone(events, main, hand, now, idle, settings, playing)
        self._peek(events, faces, now, settings, others)
        self._screens(events, main, now, idle, settings, screens or set())
        self._away(events, main, hand, now, settings, screens or set(), playing)
        if self.veil:
            self._answer(events, now)
        return events

    def _gone(self, events, main, hand, now, idle, settings, playing):
        if main is not None or hand:
            self.seen, self.locked = now, False
        self.countdown = None
        if not settings.get("lock") or self.seen is None or self.locked:
            return
        gone = now - self.seen
        if idle is not None:                  # печатает или водит мышью: он здесь, даже если лица не видно
            gone = min(gone, idle)
        if gone >= LOCK_AFTER:
            self.locked = True
            if playing is not None and playing() and not self.paused:
                events.append(("pause",))
            self.paused = False               # после замка само не заиграет
            events.append(("lock",))
        elif gone >= LOCK_AFTER - WARN:
            self.countdown = max(1, math.ceil(LOCK_AFTER - gone))

    def _peek(self, events, faces, now, settings, others):
        peeking = False
        if settings.get("blur") and len(faces) > 1:
            wide = faces[0]["box"][2]
            peeking = any(f["box"][2] >= .3 * wide and abs(turn(f["marks"])[0]) < .45 for f in faces[1:])
        if peeking:
            self.clear_since = None
            self.peek_since = now if self.peek_since is None else self.peek_since
            if not self.veil and now >= self.snooze and now - self.peek_since >= PEEK:
                self.veil = True
                self.trail = self.trail[-1:]           # кивок до вопроса ответом не считается
                events.append(("veil", True))
        else:
            self.peek_since = None
            if self.veil:
                self.clear_since = now if self.clear_since is None else self.clear_since
                if now - self.clear_since >= CLEAR or not settings.get("blur"):
                    self.veil = False
                    events.append(("veil", False))

    def _screens(self, events, main, now, idle, settings, screens):
        if not settings.get("screens") or main is None or not screens:
            self.side_want = self.side
            return
        want = self.side
        if self.yaw > SIDE_ON and 1 in screens:
            want = 1
        elif self.yaw < -SIDE_ON and -1 in screens:
            want = -1
        elif abs(self.yaw) < SIDE_OFF:
            want = 0
        if want != self.side_want:
            self.side_want, self.side_since = want, now
        if want != self.side and now - self.side_since >= SIDE_HOLD:
            self.side = want
            if idle is None or idle > 1.0:       # пока сам водит мышью, курсор не выхватываем
                events.append(("screen", want))

    def _away(self, events, main, hand, now, settings, screens, playing):
        if not settings.get("pause") or playing is None:
            self.away_since = self.back_since = None
            return
        turned = main is not None and abs(self.yaw) > TURNED
        if turned and settings.get("screens") and (1 if self.yaw > 0 else -1) in screens:
            turned = False                              # смотрит в другой монитор: он не отвернулся
        lost = main is None and not hand and self.seen is not None and now - self.seen > .8
        if turned or lost:
            self.back_since = None
            self.away_since = now if self.away_since is None else self.away_since
            if not self.paused and now - self.away_since >= AWAY and playing():
                self.paused = True
                events.append(("pause",))
        elif main is not None and abs(self.yaw) < FRONT:
            self.away_since = None
            if self.paused:
                self.back_since = now if self.back_since is None else self.back_since
                if now - self.back_since >= BACK:
                    self.paused, self.back_since = False, None
                    events.append(("resume",))

    def _answer(self, events, now):
        """Пока экран размыт, Visor спрашивает: кивок открывает, поворот «нет» оставляет."""
        if len(self.trail) < 6:
            return
        yaws, pitches = [p[1] for p in self.trail], [p[2] for p in self.trail]
        wide, high = max(yaws) - min(yaws), max(pitches) - min(pitches)
        if wide < .2 and swings(pitches, NOD) >= 2:
            self.trail = []
            self.dismiss(now)
            events += [("yes",), ("veil", False)]
        elif high < .2 and swings(yaws, SHAKE) >= 2:
            self.trail = []
            events.append(("no",))
