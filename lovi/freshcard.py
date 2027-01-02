"""Карточка версии в «Свежести»: крупный номер слева, справа круглая кнопка с кольцом хода.

Ничего не переключается рывком: цвет, кольцо, значок, строка под номером, свет и отклик на мышь доезжают из того
положения, где были, в любое новое — даже если оно сменилось на полпути."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QAbstractButton

from . import pace
from .brand import NAME
from .parts import font
from .toolparts import heading
from .widgets import T, reduced_motion

WIDE, LOW = 430, 116
LINE = 16               # на столько карточка подрастает, когда строке под номером нужны две
TEXT_WIDE = WIDE - 139  # от точки до круглой кнопки
BUTTON = {"offer": "Скачать обновление", "load": "Качаю…", "ready": "Установить и перезапустить",
          "install": "Обновляю…", "error": "Повторить обновление"}
HEADS = {"offer": "Вышла", "load": "Качаю обновление", "ready": "Всё скачано",
         "install": "Перезапускаюсь", "error": "Не получилось"}
ROLL, PROUD = .65, 2.4      # сколько крутятся цифры и сколько держится зелёная галочка
SWAP = .3                   # за сколько сменяются значок и строка
HOME = QPointF(WIDE - 56, LOW / 2)      # где лежит свет, когда мыши на карточке нет
TAB = 104                               # длина плашки, что выдвигается из-за кнопки
WORDS = {"offer": "Скачать", "ready": "Обновить"}


def out(t):
    return 1 - (1 - max(0.0, min(1.0, t))) ** 4


def mix(a, b, t):
    a, b = QColor(a), QColor(b)
    return QColor(*(round(x + (y - x) * t) for x, y in zip((a.red(), a.green(), a.blue()), (b.red(), b.green(), b.blue()))))


def thin(colour, alpha):
    colour = QColor(colour)
    colour.setAlpha(max(0, min(255, round(alpha))))
    return colour


class VersionCard(QAbstractButton):
    def __init__(self, current):
        super().__init__()
        self.current, self.version, self.stage = current, "", ""
        self.note, self.progress, self.busy = f"Сейчас стоит {current}", 0.0, False
        self.shown = 0.0            # кольцо догоняет загрузку плавно
        self.number, self.was = current, current
        self.rolled = self.proud = -10.0
        self.light = QPointF(HOME)
        self.near = QPointF(HOME)   # куда свет едет
        # то, что видно сейчас и доезжает до нужного
        self.hover = self.press = self.ok = self.calm = self.bad = self.wave = self.tab = self.tall = self.glow = 0.0
        self.word = WORDS["offer"]                        # что написано на плашке: и пока она уезжает
        self.spin, self.speed = 0.0, 0.0                  # поворот стрелки и его скорость, градусы
        self.start, self.span, self.ring = 90.0, 0.0, 0.0  # кольцо: начало, длина, видимость
        self.faces = [("check", -10.0), ("check", -10.0)]  # значок до и значок сейчас: (какой, когда пришёл)
        self.lines = None                                  # строка до и сейчас: [(что это, текст), когда сменилась]
        self.ticked = time.monotonic()
        self.setFixedSize(WIDE, LOW)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover)
        self.setMouseTracking(True)
        self.frames = QTimer(self)
        self.frames.setTimerType(Qt.PreciseTimer)
        self.frames.timeout.connect(self.tick)
        pace.tune(self.frames)              # на быстром мониторе — 120 кадров
        self.name_it()

    def name_it(self):
        text = (f"{HEADS[self.stage]}: {self.version}. {BUTTON[self.stage]}. {self.note}"
                if self.stage else f"Проверить версию {NAME}. {self.note}")
        self.setAccessibleName(text)
        self.setText(BUTTON[self.stage] if self.stage else f"Проверить версию {NAME}")

    def say(self, note, busy=False):
        """Спокойное состояние: что ответила проверка."""
        if self.busy and not busy and note.endswith("самая свежая"):
            self.proud = time.monotonic()
        self.note, self.busy = note, busy
        if not self.stage:
            self.name_it()
        self.wake()

    def offer(self, stage, version, note="", progress=0.0):
        if stage == "load" and self.stage != "load":
            self.shown = 0.0
        self.stage, self.version, self.note = stage, version, note
        self.word = WORDS.get(stage, self.word)
        self.progress, self.busy = progress, False
        self.roll(version or self.current)
        self.setEnabled(stage not in ("load", "install"))
        self.name_it()
        self.wake()

    def roll(self, number):
        if number != self.number:
            self.was, self.number, self.rolled = self.number, number, time.monotonic()

    # --- движение ---
    def fresh(self, now):
        return not self.stage and not self.busy and now - self.proud < PROUD

    def sign(self, now):
        if self.stage in ("offer", "load"):
            return "down"
        if self.stage == "ready":
            return "up"             # скачана, но ещё не стоит: галочка тут обманывала бы
        if self.fresh(now):
            return "done"
        return "check"

    def goals(self, now):
        """Куда всё должно приехать: {имя: значение}."""
        hover = float(self.underMouse() and self.isEnabled())
        ringed = self.busy or self.stage in ("load", "ready", "install") or self.fresh(now)
        quiet = not self.stage and not self.busy
        return {"hover": hover, "press": float(self.isDown()), "ring": float(ringed),
                "ok": float(self.fresh(now) or self.stage == "ready"),            # зелёная: горит галочка или пора обновиться
                "glow": float(self.stage == "ready"),                             # всё скачано: карточка мягко светится
                "calm": float(self.fresh(now) or self.stage == "ready"
                              or (quiet and self.note.endswith("самая свежая"))),   # точка — пока ответ в силе
                "bad": float(self.stage == "error"), "wave": float(self.stage == "offer"), "tab": float(self.stage in WORDS),
                "tall": float(len(self.rows(self.words())) > 1)}

    def rows(self, words):
        """Строка под номером в одну или две. Что не вошло и в две — многоточием."""
        metrics = QFontMetricsF(font(12, False))
        rows = [""]
        for word in words.split():
            longer = f"{rows[-1]} {word}".lstrip()
            if rows[-1] and len(rows) < 2 and metrics.horizontalAdvance(longer) > TEXT_WIDE:
                rows.append(word)
            else:
                rows[-1] = longer
        return [metrics.elidedText(row, Qt.ElideRight, TEXT_WIDE) for row in rows]

    def fit(self):
        high = LOW + round(LINE * self.tall)
        if high != self.height():
            self.setFixedSize(WIDE, high)

    def settle(self, dt):
        """Один шаг к цели. True — ещё не доехали."""
        now, still = time.monotonic(), reduced_motion()
        k = 1.0 if still else 1 - math.exp(-dt * 20)
        moving = False
        for name, goal in self.goals(now).items():
            have = getattr(self, name)
            left = goal - have
            step = k if name != "tab" or still else 1 - math.exp(-dt * 11)     # плашка выезжает чуть мягче остального
            setattr(self, name, goal if abs(left) < .004 else have + left * step)
            moving |= abs(left) >= .004
        self.fit()
        gap = self.near - self.light
        if gap.manhattanLength() > .5:
            self.light += gap * (1.0 if still else 1 - math.exp(-dt * 20))
            moving = True
        else:
            self.light = QPointF(self.near)
        self.shown += (self.progress - self.shown) * k
        moving |= abs(self.progress - self.shown) > .002

        want = 440.0 if self.busy and not still else 0.0                  # стрелка разгоняется и докручивает до конца
        self.speed += (want - self.speed) * (1.0 if still else 1 - math.exp(-dt * 6))
        if self.busy:
            self.spin = (self.spin + self.speed * dt) % 360
        else:
            self.speed = 0.0
            rest = 0.0 if self.spin == 0 else 360.0
            left = rest - self.spin
            self.spin = 0.0 if abs(left) < 1 or still else self.spin + left * (1 - math.exp(-dt * 7))
            moving |= self.spin != 0

        if self.busy:                                                     # дуга бежит, дышит и потом дорастает в кольцо
            if not still:
                self.start = (self.start - 330 * dt) % 360
            self.span += (70 + 50 * math.sin(now * 4) - self.span) * k
        elif self.stage in ("load", "ready", "install") or self.fresh(now):
            share = max(0.0, min(1.0, self.shown)) if self.stage == "load" else 1.0
            turn = (90 - self.start + 180) % 360 - 180 if self.stage else 0.0
            self.start = (self.start + turn * k) % 360
            self.span += (360 * share - self.span) * k
            moving |= abs(360 * share - self.span) > .5
        elif self.ring == 0:
            self.start, self.span = 90.0, 0.0

        sign = self.sign(now)
        if sign != self.faces[1][0]:
            self.faces = [self.faces[1], (sign, now)]
        self.note_line(now)
        moving |= now - self.faces[1][1] < SWAP or now - self.lines[1][2] < SWAP
        return moving

    def note_line(self, now):
        """Строка под номером: новая выезжает снизу, прежняя тает. Проценты загрузки меняются на месте."""
        kind, words = (self.stage, self.busy), self.words()
        if not self.stage:
            kind = (self.stage, self.busy, words)
        if self.lines is None:
            self.lines = [(kind, words, -10.0), (kind, words, -10.0)]
        elif kind != self.lines[1][0]:
            self.lines = [self.lines[1], (kind, words, now)]
        else:
            self.lines[1] = (kind, words, self.lines[1][2])

    def lively(self):
        """То, что движется само по себе, без цели."""
        now = time.monotonic()
        if self.busy or self.stage in ("load", "install"):
            return True
        if reduced_motion():
            return False
        return self.stage in ("offer", "ready") or now - self.rolled < ROLL + .4 or now - self.proud < PROUD

    def tick(self):
        now = time.monotonic()
        dt, self.ticked = min(.05, now - self.ticked), now
        moving = self.settle(dt)
        self.update()
        if not moving and not self.lively():
            self.frames.stop()

    def wake(self):
        if not self.isVisible():
            self.rest()
        elif not self.frames.isActive():
            self.ticked = time.monotonic()
            self.note_line(self.ticked)
            self.frames.start(16)
        self.update()

    def rest(self):
        """Невидимая карточка встаёт в конечное положение сразу."""
        now = time.monotonic()
        for name, goal in self.goals(now).items():
            setattr(self, name, goal)
        self.fit()
        if not reduced_motion():
            self.tab = 0.0                  # плашка выезжает на глазах, а не стоит уже готовой
        self.light, self.near, self.shown = QPointF(HOME), QPointF(HOME), self.progress
        self.spin = self.speed = 0.0
        if self.stage in ("load", "ready", "install") or self.fresh(now):
            self.start, self.span = 90.0, 360 * (self.progress if self.stage == "load" else 1.0)
        self.faces = [(self.sign(now), -10.0), (self.sign(now), -10.0)]
        self.lines = None
        self.note_line(now)

    def showEvent(self, _):
        self.rest()
        self.wake()

    def hideEvent(self, _):
        self.frames.stop()

    def enterEvent(self, event):
        self.wake()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.near = QPointF(HOME)
        self.wake()
        super().leaveEvent(event)

    def mouseMoveEvent(self, event):
        self.near = event.position()
        self.wake()
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event):
        super().mousePressEvent(event)
        self.wake()

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        self.wake()

    def keyPressEvent(self, event):
        super().keyPressEvent(event)
        self.wake()

    def keyReleaseEvent(self, event):
        super().keyReleaseEvent(event)
        self.wake()

    def words(self):
        """Строка под номером."""
        if self.stage == "offer":
            return f"Вышла новая · у тебя {self.current}"
        if self.stage == "load":
            return " · ".join(filter(None, (f"Качаю {self.progress * 100:.0f}%", self.note)))
        if self.stage == "ready":
            return "Всё скачано. Нажми: установить и перезапустить"
        if self.stage == "install":
            return "Перезапускаюсь…"
        if self.stage == "error":
            return self.note or "Не получилось. Нажми, чтобы повторить"
        said = self.note.removeprefix(f"{self.current}: ")
        return said[:1].upper() + said[1:]

    def swap(self, now):
        """Смена строки: (насколько ушла прежняя, насколько пришла новая). Сначала уходит прежняя,
        потом приходит новая, поэтому две строки не ложатся друг на друга."""
        if reduced_motion():
            return 1.0, 1.0
        t = (now - self.lines[1][2]) / SWAP
        return out(t / .4), out((t - .4) / .6)

    def breath(self, now):
        """Ровное «дыхание» свечения готового обновления: от 0 до 1 за 2,4 секунды туда и обратно."""
        return .5 if reduced_motion() else .5 - .5 * math.cos(now * 2 * math.pi / 2.4)

    def ink(self):
        """Цвет значка и слов на кнопке: на зелёном всегда белый, так читается в обеих темах."""
        return mix(T["on"], "#FFFFFF", self.glow)

    # --- рисование ---
    def tone(self):
        """Цвет кнопки и точки: фирменный, зелёный, когда свежо, красный при ошибке."""
        return mix(mix(T["ac"], T["ok"], self.ok), T["bad"], self.bad)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        now = time.monotonic()
        if self.lines is None:
            self.note_line(now)
        body = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        shape = QPainterPath()
        shape.addRoundedRect(body, 28, 28)
        p.fillPath(shape, QColor(T["card"]))
        orb = QRectF(body.right() - 88, body.center().y() - 34, 68, 68)
        shine = QRadialGradient(self.light, 190)
        shine.setColorAt(0, thin(self.tone(), 30 + 16 * self.hover + self.glow * (22 + 14 * self.breath(now))))
        shine.setColorAt(1, thin(self.tone(), 0))
        p.fillPath(shape, shine)
        edge = QLinearGradient(body.topLeft(), body.bottomLeft())      # свет сверху: кромка объёмнее
        top = QColor(T["fg"] if self.hasFocus() else T["soft"])
        edge.setColorAt(0, mix(top, self.tone(), min(1.0, .22 * self.hover + .55 * self.glow)))
        edge.setColorAt(1, QColor(T["fg"]) if self.hasFocus() else mix(thin(T["soft"], 140), self.tone(), .35 * self.glow))
        p.setPen(QPen(edge, 1))
        p.setBrush(Qt.NoBrush)
        p.drawPath(shape)

        caps = font(10)
        caps.setLetterSpacing(caps.SpacingType.AbsoluteSpacing, 1.6)
        p.setFont(caps)
        p.setPen(QColor(T["mu"]))
        p.drawText(QPointF(24, 27), NAME.upper())
        self.paint_number(p, now)

        p.setPen(Qt.NoPen)
        dot = mix(mix(T["ac"], T["ok"], self.calm), T["bad"], self.bad)
        if self.glow > .01:
            p.setBrush(thin(dot, self.glow * (40 + 50 * self.breath(now))))
            p.drawEllipse(QPointF(28, 98), 7, 7)
        p.setBrush(dot)
        p.drawEllipse(QPointF(28, 98), 3.5, 3.5)
        p.setFont(font(12, False))
        going, coming = self.swap(now)
        for (_, words, _), seen, lift in ((self.lines[0], 1 - going, -9 * going), (self.lines[1], coming, 9 * (1 - coming))):
            if seen > .01:
                p.setOpacity(seen)
                p.setPen(QColor(T["mu"]))
                for n, row in enumerate(self.rows(words)):
                    p.drawText(QPointF(39, 102 + n * LINE + lift), row)
        p.setOpacity(1)
        self.paint_tab(p, orb)
        self.paint_orb(p, orb, now)

    def paint_tab(self, p, orb):
        """Из-за круглой кнопки выдвигается плашка «Скачать» или «Обновить», а нажатая втягивается в неё.
        Край повторяет круг кнопки: прямого среза нигде нет, слова гаснут раньше, чем доедут до круга."""
        t = self.tab
        if t < .01:
            return
        high = 28 + 12 * t
        wide = high + (TAB - high) * t                                  # в конце пути это капля под кнопкой
        hidden, shown = orb.center().x() + 14, orb.left() - 4           # правый край: спрятана и выехала
        right = hidden + (shown - hidden) * t
        spot = QRectF(right - wide, orb.center().y() - high / 2, wide, high)
        pill, hole = QPainterPath(), QPainterPath()
        pill.addRoundedRect(spot, high / 2, high / 2)
        hole.addEllipse(orb.adjusted(-2, -2, 2, 2))
        p.save()
        p.setOpacity(min(1.0, t * 3))
        p.setPen(Qt.NoPen)
        if self.glow > .01:                                             # зелёный ореол вокруг плашки
            now = time.monotonic()
            for grow, alpha in ((9, 12), (6, 20), (3, 32)):
                halo = QPainterPath()
                halo.addRoundedRect(spot.adjusted(-grow, -grow, grow, grow), high / 2 + grow, high / 2 + grow)
                p.setBrush(thin(self.tone(), self.glow * alpha * (.6 + .6 * self.breath(now))))
                p.drawPath(halo.subtracted(hole))
        p.setBrush(mix(self.tone(), "#FFFFFF", .10 * self.hover))
        p.drawPath(pill.subtracted(hole))
        words = (t - .7) / .25
        if words > 0:
            p.setOpacity(min(1.0, words))
            p.setPen(self.ink())
            p.setFont(font(14))
            p.drawText(spot, Qt.AlignCenter, self.word)
        p.restore()

    def paint_number(self, p, now):
        """Номер версии: меняющиеся цифры прокручиваются, как на счётчике."""
        p.setFont(heading(44))
        metrics = QFontMetricsF(p.font())
        step = max(metrics.horizontalAdvance(d) for d in "0123456789")
        window = QRectF(20, 34, 300, 52)
        p.save()
        p.setClipRect(window)
        p.setPen(QColor(T["fg"]))
        x, old = 24.0, self.was.rjust(len(self.number))
        for n, sign in enumerate(self.number):
            wide = step if sign.isdigit() else metrics.horizontalAdvance(sign)
            t = 1.0 if reduced_motion() else out((now - self.rolled - n * .07) / ROLL)
            before = old[n] if n < len(old) else " "
            if before != sign and t < 1:
                p.drawText(QRectF(x, window.top() - 52 * t, wide, 52), Qt.AlignCenter, before)
                p.drawText(QRectF(x, window.top() + 52 * (1 - t), wide, 52), Qt.AlignCenter, sign)
            else:
                p.drawText(QRectF(x, window.top(), wide, 52), Qt.AlignCenter, sign)
            x += wide
        p.restore()

    def paint_orb(self, p, orb, now):
        accent = self.tone()
        core = orb.adjusted(8, 8, -8, -8)
        grow = 1.6 * self.hover * (1 - self.press) - 2.5 * self.press
        core = core.adjusted(-grow, -grow, grow, grow)

        lit = self.glow * self.breath(now)
        halo = QRadialGradient(orb.center(), 50 + 6 * self.hover + 6 * lit)      # мягкое свечение под кнопкой
        halo.setColorAt(.45, thin(accent, 46 + 40 * self.hover + self.glow * 34 + 40 * lit))
        halo.setColorAt(1, thin(accent, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(halo)
        p.drawEllipse(orb.center(), 56 + 6 * lit, 56 + 6 * lit)

        ring = orb.adjusted(2, 2, -2, -2)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(T["soft"]), 2))
        p.drawEllipse(ring)
        if self.ring > .01 and self.span > .5:
            p.setPen(QPen(thin(accent, 255 * self.ring), 2.6, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(ring, int(self.start * 16), int(-min(360.0, self.span) * 16))

        p.setPen(Qt.NoPen)
        if self.wave > .01 and not reduced_motion():     # волна: есть что скачать
            run = now % 1.6 / 1.6
            p.setBrush(thin(accent, 110 * (1 - run) * self.wave))
            p.drawEllipse(core.adjusted(-12 * run, -12 * run, 12 * run, 12 * run))
        face = QLinearGradient(core.topLeft(), core.bottomLeft())
        face.setColorAt(0, mix(accent, "#FFFFFF", .16 + .08 * self.hover))
        face.setColorAt(1, accent)
        p.setBrush(face)
        p.drawEllipse(core)

        t = 1.0 if reduced_motion() else out((now - self.faces[1][1]) / SWAP)
        for (name, _), seen, size, turn in ((self.faces[0], 1 - t, 1 - .45 * t, 70 * t), (self.faces[1], t, .55 + .45 * t, -70 * (1 - t))):
            if seen > .01:
                self.paint_sign(p, orb.center(), now, name, seen, size, turn)
        p.setOpacity(1)

    def paint_sign(self, p, centre, now, name, seen, size, turn):
        """Значок в круге: проверить, галочка, скачать или обновить."""
        p.save()
        p.setOpacity(seen)
        p.translate(centre)
        p.scale(size, size)
        p.rotate(turn)
        p.setPen(QPen(self.ink(), 2.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        if name == "down":
            if self.stage == "load" and not reduced_motion():     # стрелка падает снова и снова
                step = now % 1.1 / 1.1
                p.translate(0, -6 + 11 * step * step)
                p.setOpacity(seen * max(0.0, min(1.0, step / .35, (1 - step) / .3)))
            p.drawLine(QPointF(0, -9), QPointF(0, 8))
            p.drawPolyline([QPointF(-7, 1), QPointF(0, 8), QPointF(7, 1)])
        elif name == "up":
            p.drawLine(QPointF(0, 9), QPointF(0, -8))
            p.drawPolyline([QPointF(-7, -1), QPointF(0, -8), QPointF(7, -1)])
        elif name == "done":
            p.drawPolyline([QPointF(-9, 0), QPointF(-3, 6), QPointF(9, -7)])
        else:
            p.rotate(self.spin + 60 * self.hover)
            round_ = QRectF(-9, -9, 18, 18)
            arrow = QPainterPath()
            arrow.arcMoveTo(round_, 0)
            arrow.arcTo(round_, 0, -315)
            arrow.lineTo(9, -4)
            p.drawPath(arrow)
            p.drawPolyline([QPointF(9, -9), QPointF(9, -4), QPointF(4, -4)])
        p.restore()
