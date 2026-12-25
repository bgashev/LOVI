"""Окно входа в LOVI STUDIO ID «Половины».

Слева регистрация, вход и код из письма, справа рой из LOVI AI: иногда он складывается в то,
что умеет программа. После входа форма растворяется, а рой перелетает на своё место в чате."""
import math
import re
import time

from PySide6.QtCore import QEasingCurve, QPoint, QPointF, Qt, QTimer, Signal
from PySide6.QtGui import QPainter, QPixmap, QRegion
from PySide6.QtWidgets import (QApplication, QGraphicsOpacityEffect, QHBoxLayout, QWidget)
from shiboken6 import isValid

from .. import legal
from ..llm.swarm import Cloud
from ..showcase import GlassSegmented
from ..widgets import T, animate, label, window_shape
from . import CODE, PASSWORD, api, face, half, later, session
from .codeboxes import CodeBoxes
from .flight import FLIGHT, Flight
from .parts import Check, Field, Fold, Go, Soft, Title, stack

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
ASKED = {"reg": ("name", "email", "pass"), "login": ("email", "pass"), "forgot": ("email",)}
FIELDS = {"name": ("user", "Имя"), "email": ("mail", "Почта"), "pass": ("lock", "Пароль")}
HELLO = "Привет! Это LOVI Studio"
KEEP = "Имя, почту и аватарку храним на сервере LOVI"
RESEND = 30      # секунд до повторной отправки кода
TOP = 54         # шапка окна: за неё перетаскивают


def style():
    return face.sheet() + f"""
QLineEdit {{ background: transparent; border: none; color: {T['fg']}; font-size: 15px;
  font-weight: 600; padding: 0; selection-background-color: {T['ac']}; }}
QPushButton#idlink {{ padding: 4px 6px 4px 1px; font-size: 13px; }}
"""


class PassGate(QWidget):
    entered = Signal()   # вошёл
    skipped = Signal()   # нет сети, отложил
    refused = Signal()   # закрыть программу

    def __init__(self, parent, mode="reg", updated=False, grace=0, consent=False):
        super().__init__(parent)
        self.mode, self.step = mode, "form"
        self.updated, self.grace = updated, grace
        self.busy = False
        self.consent, self.agreed, self.agree, self.legal = consent, False, None, None
        self.values = {"name": "", "email": "", "pass": ""}
        self.setAccessibleName("Вход в LOVI STUDIO ID")
        self.cloud, self.typed, self.half = Cloud(600), 0.0, half.Half()
        self.flight, self.picture = None, None
        self.body, self.boxes, self.resend_at = None, None, 0.0
        self.pin, self.held = None, None  # место роя и размер окна перед перелётом
        self.clock = QTimer(self)
        self.clock.setInterval(16)   # 60 к/с; точный таймер: обычный на Windows ходит шагами по ~15 мс
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.timeout.connect(self.tick)
        self.setStyleSheet(style())
        self.offline = None
        self.build()
        if grace:
            later.run(self, api.online, self._network)

    # --- размеры -------------------------------------------------------------
    def home(self):
        """Где рой на экране входа: центр и радиус."""
        if self.pin is not None:  # окно растёт под чат, а рой не должен прыгать
            return self.pin
        return half.seat(self.width(), self.height())

    def arrange(self):
        if self.body is not None:
            left, wide = half.column(self.width())
            self.body.setGeometry(left, TOP, wide, max(200, self.height() - TOP - 14))

    # --- сборка шага -----------------------------------------------------
    def build(self):
        if self.step == "done":
            self._keep_picture()
        old = self.body
        self.fields, self.rows, self.folds = {}, {}, {}
        self.go = self.agree = self.boxes = self.resend_btn = self.switcher = None
        self.body = QWidget(self)
        box = stack(self.body)
        box.addStretch(1)
        self.title = Title(size=27)
        self.title.resize(half.column(self.width())[1], self.title.height())
        self.error = label("", "muted")
        self.error.setWordWrap(True)
        self.error.setMinimumHeight(22)
        self.skip = face.link("", self.skip_now)
        self.skip.hide()
        {"form": self._form, "code": self._code, "new": self._new}.get(self.step, self._done)(box)
        box.addSpacing(12)
        box.addWidget(self.error)
        box.addWidget(self.skip, 0, Qt.AlignLeft)
        box.addStretch(1)
        self.arrange()
        self.say("")
        self._network(self.offline is not True, None)
        self.target = self.boxes or next((item for key, item in self.fields.items()
                                          if key in self.asked() and not self.values[key]),
                                         next(iter(self.fields.values()), None))
        self.setFocusProxy(self.target)
        if old is not None:
            old.hide()
            old.deleteLater()
        if self.step != "done":
            self.body.show()
            self._appear()
            if self.isVisible() and self.target:
                self.target.setFocus()

    def asked(self):
        """Какие поля сейчас спрашиваем."""
        return ("pass",) if self.step == "new" else ASKED[self.mode] if self.step == "form" else ()

    def _appear(self):
        """Новый шаг всплывает снизу и проявляется."""
        body = self.body
        effect = QGraphicsOpacityEffect(body)
        effect.setOpacity(0.0)
        body.setGraphicsEffect(effect)

        def step(value):
            if isValid(body) and isValid(effect):
                effect.setOpacity(value)
                body.move(body.x(), TOP + round(16 * (1 - value)))

        def done():
            if isValid(body):
                body.setGraphicsEffect(None)  # без эффекта поле печатает без лишней работы

        animate(body, 0.0, 1.0, 340, step, QEasingCurve.OutCubic, done)

    def _head(self, box, text, note=""):
        self.title.set_text(text)
        box.addWidget(self.title)
        self.note = label(note, "muted")
        self.note.setWordWrap(True)
        if note:
            box.addSpacing(5)
            box.addWidget(self.note)
        box.addSpacing(18)

    def _field(self, key, placeholder=""):
        kind, name = FIELDS[key]
        row = Field(kind, placeholder or name, self.values[key], key == "pass",
                    60 if key == "name" else 120)
        row.input.textChanged.connect(lambda text, key=key: self._typed(key, text))
        row.input.returnPressed.connect(lambda key=key: self._next(key))
        self.rows[key], self.fields[key] = row, row.input
        return row

    def _next(self, key):
        """Enter ведёт к следующему пустому полю, а когда всё заполнено — дальше."""
        for other in self.asked():
            if other != key and not self.values[other].strip():
                return self.fields[other].setFocus()
        self.submit()

    def _typed(self, key, text):
        self.values[key] = text
        self.typed = time.monotonic()  # рой слушает
        if self.rows[key].wrong:
            self.rows[key].mark(False)
            self.say("")
        if key == "name" and self.mode == "reg":
            self.title.set_text(self.greeting())

    def greeting(self):
        """Имя появляется в приветствии прямо во время набора."""
        name = " ".join(self.values["name"].split())
        return f"Привет, {name}!" if name else HELLO

    def _form(self, box):
        if self.mode == "forgot":
            self._head(box, "Восстановим доступ", "Пришлём код на почту.")
            box.addWidget(self._field("email"))
            box.addSpacing(18)
            self.go = Go("Прислать код", self.submit)
            box.addWidget(self.go)
            box.addSpacing(10)
            box.addWidget(Soft("", "Назад ко входу", self._later(lambda: self.switch("login"))),
                          0, Qt.AlignLeft)
            return
        reg = self.mode == "reg"
        self._head(box, self.greeting() if reg else "С возвращением",
                   "LOVI обновилась: теперь нужен аккаунт. Файлы и настройки на месте."
                   if self.updated else "")
        self.switcher = GlassSegmented([("reg", "Регистрация"), ("login", "Вход")], self.mode, 118, 40)
        self.switcher.changed.connect(self.switch)
        box.addWidget(self.switcher, 0, Qt.AlignLeft)
        box.addSpacing(14)
        self.folds["name"] = Fold(self._field("name"))
        box.addWidget(self.folds["name"])
        for key in ("email", "pass"):
            box.addWidget(self._field(key))
            box.addSpacing(9)
        self.folds["agree"] = Fold(self._consent(), 0)
        self.folds["forgot"] = Fold(self._lost(), 0)
        box.addWidget(self.folds["agree"])
        box.addWidget(self.folds["forgot"])
        box.addSpacing(9)
        self.go = Go("", self.submit)
        box.addWidget(self.go)
        self._shape(False)

    def _shape(self, soft):
        """Регистрация и вход — одна форма: лишние строки сворачиваются на месте."""
        reg = self.mode == "reg"
        self.folds["name"].turn(reg, soft)
        self.folds["agree"].turn(self._needs_consent(), soft)
        self.folds["forgot"].turn(not reg, soft)
        self.go.say("Создать аккаунт" if reg else "Войти")
        self.fields["pass"].setPlaceholderText(f"Пароль, от {PASSWORD} знаков" if reg else "Пароль")

    @staticmethod
    def _later(work):
        """Из обработчика кнопки, которая сейчас исчезнет, — отложенно."""
        return lambda: QTimer.singleShot(0, work)

    def _lost(self):
        row = QWidget()
        row.setMinimumHeight(34)
        line = QHBoxLayout(row)
        line.setContentsMargins(0, 0, 0, 0)
        line.addWidget(face.link("Забыл пароль", self._later(lambda: self.switch("forgot"))))
        line.addStretch()
        return row

    def _needs_consent(self):
        """Регистрация — всегда с согласием; вход и сброс — пока условия не приняты."""
        return self.mode == "reg" or self.consent

    def _consent(self):
        holder = QWidget()
        holder.setMinimumHeight(38)
        row = QHBoxLayout(holder)
        row.setContentsMargins(1, 0, 0, 0)
        row.setSpacing(10)
        self.agree = Check(self.agreed)
        self.agree.toggled.connect(self._agreed)
        row.addWidget(self.agree, 0, Qt.AlignVCenter)
        link = f"<a style='color:{T['fg']}; text-decoration:none; font-weight:700' href="
        words = label(f"Принимаю {link}'offer'>оферту</a>, {link}'privacy'>политику</a> "
                      f"и {link}'rules'>правила</a>", "muted")
        words.setTextFormat(Qt.RichText)
        words.setTextInteractionFlags(Qt.LinksAccessibleByMouse | Qt.LinksAccessibleByKeyboard)
        words.linkActivated.connect(self.read)
        row.addWidget(words)
        row.addStretch()
        return holder

    def _agreed(self, on):
        self.agreed = on
        if on:
            self.say("")

    def read(self, key):
        self.legal = legal.LegalSheet(self, key)

    def _code(self, box):
        self._head(box, "Код из письма", f"Отправили на {self.values['email'].strip()}")
        wide = half.column(self.width())[1]
        self.boxes = CodeBoxes(min(50, (wide - 16 - 8 * (CODE - 1)) // CODE), 8)
        self.boxes.changed.connect(self._coded)
        self.boxes.filled.connect(lambda _: self.submit())
        box.addWidget(self.boxes, 0, Qt.AlignLeft)
        box.addSpacing(16)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(Soft("paste", "Вставить", self.paste))
        self.resend_btn = Soft("again", "Отправить ещё раз", self.again)
        row.addWidget(self.resend_btn)
        row.addStretch()
        box.addLayout(row)
        box.addSpacing(8)
        box.addWidget(face.link("Изменить почту", self._later(self.back)), 0, Qt.AlignLeft)
        self.resend_at = time.monotonic() + RESEND
        self._countdown()

    def _new(self, box):
        self._head(box, "Новый пароль", "Код подошёл. Придумай новый пароль.")
        box.addWidget(self._field("pass", f"Новый пароль, от {PASSWORD} знаков"))
        box.addSpacing(18)
        self.go = Go("Сохранить и войти", self.submit)
        box.addWidget(self.go)

    def _coded(self, code):
        self.typed = time.monotonic()
        if code:
            self.say("")

    def paste(self):
        if self.boxes and not self.busy:
            self.boxes.setFocus()
            if not self.boxes.paste() and self.boxes and not self.boxes.code:
                self.say("В буфере нет кода")

    def _countdown(self):
        if self.resend_btn is None:
            return
        left = math.ceil(self.resend_at - time.monotonic())
        self.resend_btn.say(f"Ещё раз через {left} с" if left > 0 else "Отправить ещё раз")
        self.resend_btn.setEnabled(left <= 0 and not self.busy)

    def _done(self, box):
        """Вошли: сразу говорим окну, дальше рой летит в чат."""
        QTimer.singleShot(0, self.entered.emit)

    # --- действия ----------------------------------------------------------
    def skip_now(self):
        if self.consent and not self.agreed:
            if self.agree is None:   # галочка живёт на форме
                self.mode, self.step = "reg", "form"
                self.build()
            return self.say("Отметь, что принимаешь условия", True)
        self.skipped.emit()

    def switch(self, mode):
        if self.busy:
            if self.switcher is not None and self.switcher.key() != self.mode:
                self.switcher.select(self.mode)
            return
        if mode == self.mode and self.step == "form":
            return
        soft = self.step == "form" and "forgot" not in (mode, self.mode)
        self.mode, self.step, self.code = mode, "form", ""
        self.verified = None
        if not soft:
            self.values["pass"] = ""
            return self.build()
        if self.switcher.key() != mode:
            self.switcher.select(mode)
        for row in self.rows.values():
            row.mark(False)
        self._shape(True)
        self.title.set_text(self.greeting() if mode == "reg" else "С возвращением")
        self.say("")
        self.fields["name" if mode == "reg" and not self.values["name"] else "email"].setFocus()

    def back(self):
        """К форме, откуда отправляли код."""
        if not self.busy:
            self.step = "form"
            self.build()
            self.fields["email"].setFocus()
            self.fields["email"].selectAll()

    def say(self, text, bad=None):
        """Строка под формой: подсказка или то, что не так."""
        bad = bool(text) if bad is None else bad
        if not text and self.step == "form" and self.mode == "reg":
            text, bad = KEEP, False
        self.error.setText(text)
        self.error.setStyleSheet(f"color: {T['bad' if bad else 'mu']}")
        if bad:
            self._shake()

    def _shake(self):
        body = self.body
        if body is None or not self.isVisible() or body.graphicsEffect():
            return
        left = half.column(self.width())[0]

        def step(value):
            if isValid(body):
                body.move(left + round(7 * math.sin(value * math.pi * 5) * (1 - value)), body.y())

        animate(body, 0.0, 1.0, 340, step)

    def _check(self, key) -> str:
        if key == "name" and not self.values["name"].strip():
            return "Напиши имя"
        if key == "email" and not EMAIL.match(self.values["email"].strip()):
            return "Проверь почту"
        if key == "pass":
            if self.mode == "login" and not self.values["pass"]:
                return "Введи пароль"
            if self.mode != "login" and len(self.values["pass"]) < PASSWORD:
                return f"Пароль короче {PASSWORD} знаков"
        return ""

    def trouble(self):
        """(поле, что не так) или ("", "")."""
        for key in self.asked():
            wrong = self._check(key)
            if wrong:
                return key, wrong
        if self.step == "form" and self._needs_consent() and not self.agreed:
            return "", "Отметь, что принимаешь условия"
        if self.step == "code" and len(self.boxes.code) < CODE:
            return "", f"Нужны все {CODE} цифр"
        return "", ""

    def problem(self) -> str:
        return self.trouble()[1]

    def _busy(self, on):
        self.busy = on
        if self.go is not None and isValid(self.go):
            self.go.setEnabled(not on)
            self.go.spin(on)
        for item in self.fields.values():
            if isValid(item):
                item.setReadOnly(on)
        if self.boxes is not None and isValid(self.boxes):
            self.boxes.locked = on

    def _run(self, work, done):
        if self.busy:
            return
        self.say("Проверяю…" if self.step == "code" else "", False)
        self._busy(True)

        def finish(value, error):
            self._busy(False)
            done(value, error)

        later.run(self, work, finish)

    def submit(self):
        if self.step == "done" or self.busy:
            return
        key, wrong = self.trouble()
        if wrong:
            if key:
                self.rows[key].mark(True)
                self.fields[key].setFocus()
            return self.say(wrong)
        name, email = self.values["name"].strip(), self.values["email"].strip()
        password, mode = self.values["pass"], self.mode
        if self.step == "form":
            if mode == "login":
                def work():
                    session.keep(api.login(email, password))
                    self._pull()
                return self._run(work, self._logged)
            if mode == "forgot":
                return self._run(lambda: api.recover(email), self._sent)

            def work():
                answer = api.signup(name, email, password)
                if answer:
                    session.keep(answer)
                return bool(answer)
            return self._run(work, self._signed)
        if self.step == "new":
            def work():
                answer = self.verified
                api.update(answer["access_token"], password=password)
                session.keep(answer)
                self._pull()
            return self._run(work, self._confirmed)
        code = self.boxes.code
        if mode == "forgot":
            return self._run(lambda: api.verify("recovery", email, code), self._recovered)

        def work():
            session.keep(api.verify("signup", email, code))
            self._pull()
        self._run(work, self._confirmed)

    verified = None  # код сброса принят: повторно его сервер не примет

    def _recovered(self, answer, error):
        if error or not answer:
            return self._refused(error)
        self.verified, self.step = answer, "new"
        self.values["pass"] = ""
        self.build()

    def _refused(self, error):
        self.boxes.refuse()
        self.boxes.setFocus()
        self.say(str(error) if error else "Код не подошёл")

    @staticmethod
    def _pull():
        try:
            session.sync()
        except api.Failure:
            pass  # аватарку подтянем позже

    def _logged(self, _, error):
        if error and error.code == "email_not_confirmed":
            email = self.values["email"].strip()
            self.mode = "reg"
            self.step = "code"
            self.build()
            return self._run(lambda: api.resend("signup", email), self._resent)
        self._confirmed(_, error)

    def _sent(self, _, error):
        if error:
            return self.say(str(error))
        self.values["pass"], self.step, self.verified = "", "code", None
        self.build()

    def _signed(self, inside, error):
        if error:
            return self.say(str(error))
        self.step = "done" if inside else "code"
        self.build()

    def _confirmed(self, _, error):
        if error:
            if self.step == "code":
                return self._refused(error)
            return self.say(str(error))
        who = session.who()
        self.values.update(name=who.get("name") or self.values["name"],
                           email=who.get("email") or self.values["email"], **{"pass": ""})
        self.verified, self.step = None, "done"
        self.build()

    def again(self):
        email = self.values["email"].strip()
        work = (lambda: api.recover(email)) if self.mode == "forgot" else \
            (lambda: api.resend("signup", email))
        self.resend_at = time.monotonic() + RESEND
        self._countdown()
        self._run(work, self._resent)

    def _resent(self, _, error):
        self.say(str(error) if error else "Отправили новый код", bool(error))

    def _network(self, online, error):
        if error is None and self.offline is None and not online:
            self.offline = True
        if self.grace and self.offline and self.step != "done":
            self.skip.setText(f"Нет сети: продолжить, спросим позже (осталось дней: {self.grace})")
            self.skip.setVisible(True)

    # --- переход в чат ---------------------------------------------------------
    def _keep_picture(self):
        """Снимок формы: после последнего шага растворяется он, а не живые поля."""
        if not self.isVisible() or self.body is None:
            return
        picture = QPixmap(self.size() * self.devicePixelRatioF())
        picture.setDevicePixelRatio(self.devicePixelRatioF())
        picture.fill(Qt.transparent)
        self.body.render(picture, self.body.pos(), QRegion(), QWidget.DrawChildren)
        self.picture = picture

    def hold(self):
        """Запомнить, где рой, до того как окно начнёт менять размер."""
        self.pin = self.home()
        self.cloud.sign, self.half.quiet, self.held = "", True, self.size()

    def fly(self, target, done):
        """«Сквозь рой»: ныряем внутрь, искры собираются в орбиты и садятся в target
        (виджет Swarm в чате; None — пустого чата нет), потом done()."""
        self.body.hide()
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        if target is not None:
            target.ghost = True
            target.update()
        self.flight = Flight(self.cloud, self.home(), self.size(), self.devicePixelRatioF(),
                             lambda: self._landing(target), target is not None)

        def step(value):
            self.flight.step(value)
            self.update()

        def finish():
            if target is not None and isValid(target):
                target.cloud = self.cloud  # тот же рой в той же фазе: без скачка
                target.ghost = False
                target.update()
            done()

        animate(self, 0.0, 1.0, FLIGHT, step, QEasingCurve.Linear, finish)

    def _landing(self, target):
        """Куда садится рой: центр и радиус."""
        if target is None or not isValid(target):
            return QPointF(self.width() / 2, self.height() * .4), 72.0
        zoom = target.zoom
        spot = target.mapToGlobal(QPoint(round(120 * zoom), round(105 * zoom)))
        return QPointF(self.mapFromGlobal(spot)), 72 * zoom

    # --- окно -------------------------------------------------------------
    def mood(self):
        if self.flight is not None:
            return "idle"
        if self.busy:
            return "think"
        return "hear" if time.monotonic() - self.typed < .9 else "idle"

    def tick(self):
        if self.held is None:
            self.cloud.sign = self.half.shape()
        self.cloud.advance(self.mood())
        if self.flight is not None:
            return  # кадры перелёта рисует его анимация
        self._countdown()
        self.update(half.panel(self.width(), self.height()))   # форма слева стоит: её не трогаем

    def showEvent(self, event):
        super().showEvent(event)
        self.arrange()
        self.clock.start()
        if getattr(self, "target", None):
            self.target.setFocus()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.flight is None:
            half.ground(p, self.rect())
            half.head(p, half.column(self.width())[0])
            self.half.paint(p, self.held or self.size(), self.devicePixelRatioF(), self.cloud)
            return
        p.setClipPath(window_shape(self.rect()))
        self.flight.paint_under(p, self.rect())
        left = self.flight.form_left()
        if left > 0:  # форма и плашка тают в самом начале
            p.setOpacity(left)
            half.head(p, half.column(self.width())[0])
            self.half.paint(p, self.held or self.size(), self.devicePixelRatioF())
            if self.picture is not None:
                p.drawPixmap(0, 0, self.picture)
            p.setOpacity(1.0)
        self.flight.paint(p)

    def hideEvent(self, event):
        self.clock.stop()
        super().hideEvent(event)

    def keyPressEvent(self, event):
        event.accept()  # клавиши не доходят до экрана под входом

    def mousePressEvent(self, event):
        if event.position().y() < TOP:
            event.ignore()  # за верх окно по-прежнему перетаскивают
