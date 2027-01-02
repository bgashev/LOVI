"""Экран блокировки на всё окно: слева Face ID, справа клавиши PIN-кода. Отсюда же сброс PIN:
кодом восстановления или паролем своего LOVI ID."""
import math
import time

from PySide6.QtCore import QEasingCurve, QEvent, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QVBoxLayout, QWidget

from .. import pace, quiet, voiceparts
from ..account import api, later, session
from ..account.gate import style as field_style
from ..account.parts import Field, Go, Soft
from ..prefs import kit
from ..showcase import GlassSegmented
from ..studio import face as letters
from ..studio import text
from ..toolparts import painter
from ..typeface import DISPLAY
from ..widgets import T, animate, reduced_motion, window_shape
from . import intruders, camera, core, glow
from ..visor.drop import Drop
from .pad import PinPad

CHIME = .35                 # столько глаза должны быть закрыты, чтобы прозвучал сигнал «открывай»
RING = 200                  # диаметр круга с камерой
TICKS = 60                  # кольцо из штрихов; в строгой проверке каждое действие зажигает свою треть
COLUMN = 320
CAMERA_REST = 20.0          # секунд без лица — камеру гасим
WORDS = {"blink": ("Моргни разок", "Или прикрой глаза до сигнала"),
         "left": ("Поверни голову влево", "Чуть-чуть, потом обратно"),
         "right": ("Поверни голову вправо", "Чуть-чуть, потом обратно"),
         "mouth": ("Открой рот", "И сразу закрой"),
         "straight": ("Смотри прямо", "Ещё секунду")}
HINTS = {"lost": "Покажи лицо камере", "far": "Сядь поближе", "straight": "Смотри прямо", "open": "Открывай по сигналу"}
REASONS = {"stranger": "Не узнаю лицо", "nobody": "Не вижу лица", "lost": "Лицо пропало из кадра",
           "jump": "Картинка перескочила", "slow": "Не увидел моргания", "flat": "Похоже на фото, а не на живое лицо",
           "screen": "Похоже на экран или фото", "dark": "Темно для Face ID", "wrong": "Это не то движение"}
COUNTED = ("stranger", "flat", "jump", "screen", "wrong")     # это похоже на подмену: считаем попытки


def chime_sound():
    """Две мягкие ноты вверх — WAV в памяти."""
    from ..chat.effects import pack
    from ..lazynp import np
    rate = 16000
    notes = []
    for pitch in (660, 990):
        t = np.arange(int(rate * .11)) / rate
        notes.append(np.sin(2 * np.pi * pitch * t) * np.minimum(1, t * 120) * np.exp(-t * 22))
    return pack((np.concatenate(notes) * 12000).astype(np.int16).tobytes(), rate)


class LockScreen(QWidget):
    opened = Signal()           # открыли: face или pin
    reset = Signal()            # PIN сброшен: замка больше нет
    takes_keys = True

    def __init__(self, window):
        super().__init__(window)
        self.window_ = window
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.setAccessibleName("LOVI заблокирована")
        self.alpha, self.fade = 0.0, None
        self.leaving = False
        self.stage, self.action, self.hint = "off", "", ""      # что говорит Face ID
        self.reason = ""
        self.ring_done, self.ticked, self.born = 0.0, time.monotonic(), time.monotonic()
        self.progress = 0.0
        self.crop = None
        self.light = glow.Light()        # подсветка экраном в темноте
        self.veil = glow.Veil(self.light)    # рисуется по краям всего монитора
        self.goal, self.painted, self.frame = None, 0.0, None
        self.seen_at = 0.0
        self.near, self.near_at = [], 0.0      # неузнанный вид: вдруг это хозяин в новых очках
        self.auto = True                # камеру включить самим, как только экран видно
        self.still, self.broken = None, ""
        self.player = None
        self.message, self.bad = "", False
        self.panel = None
        self.with_face = bool(core.face()[0])
        self.eye = camera.Eye(window, self)
        self.eye.seen.connect(self._seen)
        self.eye.broke.connect(self._broke)
        self.pad = PinPad(core.length(), self)
        self.pad.done.connect(self._pin)
        self.again = Soft("again", "Попробовать лицом", self.look_again)
        self.again.setParent(self)
        self.again.hide()
        self.choice = glow.Choice(self.light, self)
        self.choice.hide()
        self.forgot = Soft("key", "Забыл PIN-код", self.show_reset)
        self.forgot.setParent(self)
        self.clock = QTimer(self)
        pace.tune(self.clock)
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.timeout.connect(self.tick)
        self.setGeometry(window.rect())
        window.installEventFilter(self)
        self.hide()

    # --- показ ---
    def open(self):
        self.show()
        self.raise_()
        self.setGeometry(self.window_.rect())
        if reduced_motion():
            self.alpha = 1.0
        else:
            self.fade = animate(self, 0.0, 1.0, 220, self._alpha, QEasingCurve.OutCubic)
        self.pad.setFocus()
        self.clock.start()
        self.arrange()

    def _alpha(self, value):
        self.alpha = value
        for child in (self.pad, self.again, self.forgot, self.choice):
            child.setVisible(value > .6 and self._wanted(child))
        self.arrange()
        self.update()

    def _wanted(self, child):
        if self.panel is not None:
            return False
        if child is self.choice:
            return self.two()
        if child is self.again:
            return self.with_face and self.stage in ("off", "failed") and core.face_allowed()
        return True

    def watching(self):
        """Экран видно и на него смотрят: только тогда включаем камеру."""
        window = self.window_
        return (self.isVisible() and window.isVisible() and not window.isMinimized()
                and not getattr(window, "intro", None) and self.panel is None and not self.leaving)

    def look_again(self):
        if not core.face_allowed():
            return
        known, views = core.face()
        self.stage, self.action, self.hint, self.reason = "find", "", "", ""
        self.ring_done, self.seen_at, self.crop, self.goal = 0.0, time.monotonic(), None, None
        self.progress = 0.0
        self.again.hide()
        self.arrange()
        self.eye.verify(known, views)

    def rest(self):
        """Камера выключена; лицо можно попробовать снова кнопкой."""
        self.eye.stop()
        if self.stage not in ("failed", "done"):
            self.stage = "off"
        self.again.setVisible(self._wanted(self.again))
        self.arrange()
        self.update()

    def tick(self):
        now = time.monotonic()
        dt, self.ticked = min(now - self.ticked, .1), now
        ease = 1 - math.exp(-dt * 10)
        goal = 1.0 if self.stage == "done" else self.progress if self.stage == "act" else 0.0
        self.ring_done += (goal - self.ring_done) * ease
        looking = self.eye.on and self.panel is None and not self.leaving
        self.light.step(dt, looking)
        if not looking:
            self.light.seen = None
        if self.goal is not None:             # лицо в круге едет по времени, а не рывками по разборам
            share = 1 - math.exp(-dt * 7)
            self.crop = self.goal if self.crop is None else tuple(a + (b - a) * share
                                                                  for a, b in zip(self.crop, self.goal))
        self.veil.follow(self.window_.screen())
        if self.with_face and not self.leaving:
            if not self.watching():
                if self.eye.on:
                    self.eye.stop()
                    self.stage, self.born = "off", now
                    self.auto = True
            elif (not self.eye.on and self.stage == "off" and self.auto and core.face_allowed()
                    and self.window_.isActiveWindow() and quiet.idle_seconds() < 15):
                self.auto = False
                self.look_again()
            elif self.eye.on and self.stage == "find" and now - self.seen_at > CAMERA_REST:
                self.rest()
        left = core.wait_left()
        if left:
            self.say(f"Слишком много ошибок. Подожди {left} с", True)
            if not self.pad.locked:
                self.pad.lock(True)
        elif self.pad.locked:
            self.pad.lock(False)
            self.say("")
        self.repaint_due(now)

    def repaint_due(self, now):
        """Новый кадр камеры перерисовывает только круг; весь экран (фон плывёт медленно) — реже."""
        if self.panel is not None or now - self.painted > 1 / 20 or self.stage == "done" or not self.two():
            self.painted = now
            self.update()
        elif self.eye.preview is not self.frame or self.stage == "act":
            self.update(self.circle().adjusted(-60, -60, 60, 60).toAlignedRect())
        self.frame = self.eye.preview

    # --- Face ID ---
    def _seen(self, shot):
        got = shot.get("check")
        if got is None or self.leaving or not self.eye.on:      # кадр из очереди после выключения
            return
        begun = self.stage == "act"            # лицо уже узнал, ждал моргания
        heard = self.hint
        self.stage, self.action, self.hint = got["stage"], got["action"], got["hint"]
        self.progress = got.get("progress", 0.0)
        if self.hint == "open" and heard != "open":
            QTimer.singleShot(int(CHIME * 1000), self.chime)
        image, box = shot.get("image"), got["box"]
        if image is not None:
            self.light.see(glow.brightness(image, box))
        if box is not None and image is not None:
            self.seen_at = time.monotonic()
            left, top, width, height = box
            goal = ((left + width / 2) / image.width(), (top + height * .47) / image.height(),
                    max(width, height) * 1.8 / image.height())
            self.goal = goal
        if self.stage == "done":
            core.face_result(True)
            self.still = self.eye.preview
            self.eye.stop()
            self.pad.accept()
            self.say("")
            self._leave()
        elif self.stage == "failed":
            self.reason = got["reason"]
            if self.reason in ("stranger", "nobody", "slow") and got.get("near"):
                self.near, self.near_at = got["near"], time.monotonic()
            if self.reason in COUNTED and core.option("snapshots"):
                intruders.add(self.eye.preview, self.reason)
            if begun or self.reason in COUNTED:
                core.face_result(False)
            self.still = self.eye.preview
            self.rest()

    def _broke(self, words):
        self.stage, self.reason = "failed", ""
        self.broken = words
        self.again.setVisible(self._wanted(self.again))
        self.arrange()
        self.update()

    def chime(self):
        """Глаза закрыты — надпись не прочитать, поэтому «открывай» говорим звуком."""
        if self.hint != "open" or not self.isVisible() or self.leaving:
            return
        from ..chat.sound import Player
        if self.player is None:
            self.player = Player(self)
        self.player.stop()
        self.player.toggle("open", chime_sound())

    def face_words(self):
        if self.stage == "off":
            if not core.face_allowed():
                return "Только PIN-код", "Лицо снова заработает после него"
            return "Face ID отдыхает", "Камера выключена"
        if self.stage == "find":
            return "Смотрю на тебя", HINTS.get(self.hint, "Лицо в круге")
        if self.stage == "act":
            title, note = WORDS[self.action]
            return title, HINTS.get(self.hint, note)
        if self.stage == "done":
            return "Это ты", "Открываю"
        note = "Введи PIN-код" if not core.face_allowed() else "Попробуй ещё раз или введи PIN"
        return REASONS.get(self.reason) or self.broken or "Не получилось", note

    # --- PIN ---
    def say(self, words, bad=False):
        if (words, bad) != (self.message, self.bad):
            self.message, self.bad = words, bad
            self.update()

    def _pin(self, pin):
        if core.check(pin):
            if self.near and time.monotonic() - self.near_at < 60:
                core.learn(self.near)
            self.eye.stop()
            self.pad.accept()
            self.say("")
            self._leave()
        else:
            self.pad.refuse()
            if not core.wait_left():
                self.say("Неверный PIN-код", True)
            elif core.option("snapshots"):
                intruders.add(self.still, "pin")

    def _leave(self):
        """Зелёный миг, потом экран растворяется."""
        self.leaving = True
        self.again.hide()
        QTimer.singleShot(520 if self.stage == "done" else 180, self, self._dissolve)

    def _dissolve(self):
        self.pad.hide()
        self.forgot.hide()
        self.choice.hide()
        self.veil.dismiss()
        if reduced_motion():
            return self._gone()
        self.fade = animate(self, 1.0, 0.0, 260, self._alpha_out, QEasingCurve.InCubic, self._gone)

    def _alpha_out(self, value):
        self.alpha = value
        self.update()

    def _gone(self):
        self.shutdown()
        self.opened.emit()

    def shutdown(self):
        self.clock.stop()
        self.veil.dismiss(delete=True)
        self.eye.stop()
        self.window_.removeEventFilter(self)
        self.hide()
        self.deleteLater()

    # --- сброс PIN ---
    def show_reset(self):
        if self.panel is not None or self.leaving:
            return
        self.eye.stop()
        self.stage = "off"
        self.panel = Reset(self)
        self.panel.back.connect(self.close_reset)
        self.panel.passed.connect(self._reset_passed)
        for child in (self.pad, self.again, self.forgot, self.choice):
            child.hide()
        self.panel.show()
        self.arrange()
        self.panel.first()
        self.update()

    def close_reset(self):
        panel, self.panel = self.panel, None
        if panel is not None:
            panel.hide()
            panel.deleteLater()
        self.auto = True
        self.pad.show()
        self.forgot.show()
        self.choice.setVisible(self.two())
        self.again.setVisible(self._wanted(self.again))
        self.pad.setFocus()
        self.arrange()
        self.update()

    def _reset_passed(self):
        self.leaving = True
        self.eye.stop()
        if self.panel is not None:
            self.panel.hide()
        self.shutdown()
        self.reset.emit()

    # --- раскладка и рисунок ---
    def two(self):
        return self.with_face and self.panel is None and self.width() >= 700

    def places(self):
        """(середина левой колонки, середина правой, верх содержимого)"""
        mid = self.width() / 2
        if self.two():
            return mid - 180, mid + 180, max((self.height() - self.pad.height() - 120) / 2 + 20, 74)
        return mid, mid, max((self.height() - self.pad.height() - 120) / 2 + 20, 74)

    def arrange(self):
        _left, right, top = self.places()
        self.pad.move(int(right - self.pad.width() / 2), int(top + 82))
        bottom = self.pad.y() + self.pad.height()
        self.forgot.move(int(right - self.forgot.width() / 2), int(min(bottom + 14, self.height() - 46)))
        left = self.places()[0]
        # подсветка и «Попробовать лицом» стоят в один ряд
        row = [self.choice] + ([self.again] if self._wanted(self.again) else [])
        x = max(24, left - (sum(item.width() for item in row) + 10 * (len(row) - 1)) / 2)   # к краю не липнет
        for item in row:
            item.move(int(x), int(self.circle().bottom() + 92 + (40 - item.height()) / 2))
            x += item.width() + 10
        if self.panel is not None:
            high = self.panel.sizeHint().height()
            self.panel.setGeometry(int(self.width() / 2 - COLUMN / 2), int(max((self.height() - high) / 2, 56)),
                                   COLUMN, high)

    def circle(self):
        left, _right, top = self.places()
        return QRectF(left - RING / 2, top + 82 + 8, RING, RING)

    def resizeEvent(self, _):
        self.arrange()

    def eventFilter(self, watched, event):
        if watched is self.window_ and event.type() == QEvent.Resize:
            self.setGeometry(self.window_.rect())
        return False

    def event(self, event):
        if event.type() == QEvent.ShortcutOverride:       # горячие клавиши программы под замком молчат
            event.accept()
            return True
        return super().event(event)

    def focusNextPrevChild(self, forward):
        return super().focusNextPrevChild(forward) if self.panel is not None else False

    def keyPressEvent(self, event):
        if self.panel is None and not self.leaving:
            self.pad.keyPressEvent(event)
        elif event.key() == Qt.Key_Escape and self.panel is not None:
            self.close_reset()
        event.accept()

    def mousePressEvent(self, event):
        handle = self.window_.windowHandle()
        if event.button() == Qt.LeftButton and event.position().y() < 56 and handle:
            handle.startSystemMove()
        elif self.panel is None:
            self.pad.setFocus()
        event.accept()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton and event.position().y() < 56:
            self.window_.toggle_max()
        event.accept()

    def wheelEvent(self, event):
        event.accept()

    def paintEvent(self, _):
        p = painter(self)
        p.setClipPath(window_shape(self.rect()))
        p.setOpacity(self.alpha)
        self.backdrop(p)
        left, right, top = self.places()
        if self.panel is not None:
            return
        if self.two():
            self.head(p, left, top, "Lovi Face ID")
            self.face(p)
            title, note = self.face_words()
            box = self.circle()
            text(p, QRectF(left - 170, box.bottom() + 34, 340, 24), title, 16,
                 T["ok"] if self.stage == "done" else T["bad"] if self.stage == "failed" else None, 800, True)
            text(p, QRectF(left - 170, box.bottom() + 60, 340, 18), note, 12, T["mu"], 600)
        self.head(p, right, top, "PIN-код" if self.two() else "LOVI закрыта")
        note = self.message or ("Введи его, чтобы открыть" if self.pad.length else "Введи и нажми галочку")
        text(p, QRectF(right - 170, top + 48, 340, 18), note, 12, T["bad" if self.bad and self.message else "mu"], 600)

    def backdrop(self, p):
        p.fillRect(self.rect(), QColor(T["bg"]))
        drift = 0.0 if reduced_motion() else time.monotonic() - self.born
        for x, y, strength, speed in ((60, self.height() - 80, .22, .45), (self.width() - 90, 40, .14, .33)):
            spot = QPointF(x + 18 * math.sin(drift * speed), y + 14 * math.cos(drift * speed))
            glow = QRadialGradient(spot, 300)
            for at, share in ((0, 1.0), (.45, .45), (1, 0.0)):
                colour = QColor(T["ac"])
                colour.setAlphaF(strength * share)
                glow.setColorAt(at, colour)
            p.fillRect(self.rect(), glow)
        p.setPen(QColor(T["fg"]))
        brand = letters(16, 800, True)
        brand.setFamilies([DISPLAY, *brand.families()])
        p.setFont(brand)
        p.drawText(QPointF(28, 40), "LOVI")

    def head(self, p, centre, top, title):
        text(p, QRectF(centre - 170, top + 16, 340, 28), title, 20, None, 800, True)

    def face(self, p):
        box = self.circle()
        centre = box.center()
        image = self.eye.preview if self.eye.on else self.still if self.stage == "done" else None
        seen = image is not None and self.crop is not None
        drop = Drop(box, self.crop, (image.width(), image.height())) if seen else Drop(box)
        shape = drop.path()
        p.save()
        p.setClipPath(shape, Qt.IntersectClip)
        p.fillRect(box.adjusted(-box.width(), 0, box.width(), 0), voiceparts.cool())
        if seen:
            p.drawImage(drop.frame, image)
        else:
            kit.draw_icon(p, "face", centre.x() - 34, centre.y() - 34, 68, "mu")
        if self.stage == "done":
            shade = QColor(T["bg"])
            shade.setAlphaF(.55)
            p.fillPath(shape, shade)
        p.restore()
        self.ring(p, drop)
        if self.stage == "done":
            p.setPen(QPen(QColor(T["ok"]), 9, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPolyline([centre + QPointF(-28, 2), centre + QPointF(-8, 22), centre + QPointF(30, -18)])

    def ring(self, p, drop):
        idle = QColor(T["mu"])
        idle.setAlpha(80)
        tone = QColor(T["bad" if self.stage == "failed" else "ok" if self.stage == "done" else "ac"])
        now = time.monotonic()
        busy = self.stage == "find" and not reduced_motion()
        for i in range(TICKS):
            share = i / TICKS
            angle = share * 2 * math.pi - math.pi / 2
            lit = self.stage == "failed" or share < self.ring_done
            wave = max(0.0, math.cos((share - now * .6) * 2 * math.pi)) ** 6 if busy else 0.0
            colour = tone if lit else idle
            if wave > .05:
                colour = QColor(T["ac"])
                colour.setAlphaF(.35 + .65 * wave)
            length = 8 + 6 * wave + (7 if lit else 0)
            p.setPen(QPen(colour, 3, Qt.SolidLine, Qt.RoundCap))
            at, out = drop.edge(angle, 9)
            p.drawLine(at, at + out * length)


class Reset(QWidget):
    """«Забыл PIN-код»: код восстановления или пароль LOVI ID. Оба снимают замок целиком."""
    back = Signal()
    passed = Signal()

    def __init__(self, screen):
        super().__init__(screen)
        self.mail = core.account()
        self.mode, self.busy = "code", False
        self.words, self.bad = "", False
        self.setStyleSheet(field_style())
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(10)
        box.addSpacing(92)               # заголовок и подсказка рисуются
        if self.mail:
            self.tabs = GlassSegmented([("code", "Код"), ("id", "Пароль LOVI ID")], "code", 150, 40)
            self.tabs.changed.connect(self.switch)
            box.addWidget(self.tabs, 0, Qt.AlignHCenter)
        self.code = Field("lock", "XXXX-XXXX-XXXX", limit=20)
        self.password = Field("lock", "Пароль от LOVI ID", secret=True)
        self.password.hide()
        for field in (self.code, self.password):
            field.input.returnPressed.connect(self.submit)
            field.input.textChanged.connect(lambda _: self.say(""))
            box.addWidget(field)
        self.go = Go("Сбросить PIN", self.submit)
        box.addWidget(self.go)
        row = Soft("back", "Назад к PIN-коду", lambda: self.back.emit())
        box.addWidget(row, 0, Qt.AlignHCenter)

    def first(self):
        (self.password if self.mode == "id" else self.code).setFocus()

    def switch(self, mode):
        self.mode = mode
        self.code.setVisible(mode == "code")
        self.password.setVisible(mode == "id")
        self.say("")
        self.first()

    def say(self, words, bad=True):
        self.words, self.bad = words, bad
        self.update()

    def submit(self):
        if self.busy:
            return
        left = core.wait_left()
        if left:
            return self.say(f"Слишком много ошибок. Подожди {left} с")
        if self.mode == "code":
            if core.recover(self.code.input.text()):
                return self.passed.emit()
            return self.say("Этот код не подошёл")
        secret, mail = self.password.input.text(), self.mail
        if not secret:
            return self.say("Впиши пароль")
        self.busy = True
        self.go.spin(True)

        def work():
            session.keep(api.login(mail, secret))

        def done(_, error):
            self.busy = False
            self.go.spin(False)
            if error:
                return self.say(str(error))
            core.remove()
            self.passed.emit()

        later.run(self, work, done)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.back.emit()
        event.accept()

    def paintEvent(self, _):
        p = painter(self)
        text(p, QRectF(0, 6, self.width(), 28), "Сброс PIN-кода", 22, None, 800, True)
        note = "Код восстановления показывался, когда ты задавал PIN" if self.mode == "code" else self.mail
        p.setFont(letters(12, 600))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(10, 40, self.width() - 20, 34), Qt.AlignHCenter | Qt.TextWordWrap, note)
        if self.words:
            text(p, QRectF(0, 72, self.width(), 16), self.words, 12, T["bad" if self.bad else "mu"], 700)
