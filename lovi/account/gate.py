"""Окно входа в LOVI STUDIO ID: форма по центру на живом матовом фоне."""
import re
import time

from PySide6.QtCore import QEasingCurve, QPointF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QVBoxLayout, QWidget

from .. import legal
from ..widgets import T, Segmented, animate, label, window_shape
from . import CODE, PASSWORD, api, backdrop, face, later, session
from .codeboxes import CodeBoxes

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
TITLES = {"reg": ("Создай LOVI STUDIO ID", "Один аккаунт для программы. Займёт минуту."),
          "login": ("С возвращением", "Войди в свой LOVI STUDIO ID."),
          "forgot": ("Новый пароль", "Пришлём код на почту.")}


class Check(QWidget):
    """Галочка «получилось» над последним шагом."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(80, 80)
        self.pop = 0.0
        animate(self, 0.0, 1.0, 600, self._pop, QEasingCurve.OutBack)

    def _pop(self, value):
        self.pop = value
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.pop > 0:
            glow = QColor(T["ac"])
            glow.setAlpha(46)
            p.setPen(Qt.NoPen)
            p.setBrush(glow)
            p.drawEllipse(QPointF(40, 40), 37 * self.pop, 37 * self.pop)
            face.paint_check(p, QPointF(40, 40), 30 * self.pop)


class Agree(QAbstractButton):
    """Кружок согласия с галочкой."""

    def __init__(self, on=False):
        super().__init__()
        self.setCheckable(True)
        self.setChecked(on)
        self.setFixedSize(22, 22)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Принимаю оферту и политику конфиденциальности")

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        centre = QPointF(11, 11)
        p.setPen(QPen(QColor(T["ac" if self.isChecked() or self.hasFocus() else "mu"]), 1.5))
        p.setBrush(QColor(T["ac" if self.isChecked() else "card"]))
        p.drawEllipse(centre, 9, 9)
        if self.isChecked():
            p.setPen(QPen(QColor("#FFFFFF"), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPolyline([QPointF(7, 11.4), QPointF(10, 14.2), QPointF(15.4, 8.4)])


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
        self.fields = {}
        self.setAccessibleName("Вход в LOVI STUDIO ID")
        self.born = time.monotonic()
        self.clock = QTimer(self)  # живой фон
        self.clock.setInterval(40)
        self.clock.timeout.connect(self.update)
        row = QHBoxLayout(self)
        row.setContentsMargins(24, 52, 24, 18)
        row.addStretch()
        column = QWidget()
        column.setFixedWidth(380)
        self.box = QVBoxLayout(column)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.box.setSpacing(0)
        row.addWidget(column)
        row.addStretch()
        self.body = None
        self.setStyleSheet(face.sheet())
        self.offline = None
        self.build()
        if grace:
            later.run(self, api.online, self._network)

    # --- сборка шага -----------------------------------------------------
    def build(self):
        if self.body is not None:
            self.body.hide()
            self.body.deleteLater()
        self.body = QWidget()
        self.box.addWidget(self.body)
        box = QVBoxLayout(self.body)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(10)
        box.addStretch()
        self.fields, self.go, self.tabs, self.agree = {}, None, None, None
        {"form": self._form, "code": self._code, "done": self._done}[self.step](box)
        self.skip = face.link("", self.skip_now)
        self.skip.setVisible(False)
        box.addWidget(self.skip, 0, Qt.AlignHCenter)
        if self.step != "done":
            box.addWidget(face.link("Выйти из программы", self.refused.emit), 0, Qt.AlignHCenter)
        box.addStretch()
        self._network(self.offline is not True, None)
        target = next(iter(self.fields.values()), None) or getattr(self, "boxes", None) or self.go
        self.target = target if self.step != "done" else self.go
        self.setFocusProxy(self.target)
        if self.isVisible() and self.target:
            self.target.setFocus()

    def _text(self, box, text, name="muted"):
        item = label(text, name)
        item.setWordWrap(True)
        item.setAlignment(Qt.AlignHCenter)
        box.addWidget(item)
        return item

    def _head(self, box, title, text):
        head = label(title, "title")
        head.setWordWrap(True)
        head.setAlignment(Qt.AlignHCenter)
        box.addWidget(head)
        self._text(box, text)

    def _error(self, box):
        self.error = label("", "bad")
        self.error.setWordWrap(True)
        self.error.setAlignment(Qt.AlignHCenter)
        self.error.setMinimumHeight(18)
        box.addWidget(self.error)

    def _field(self, box, key, caption, placeholder, secret=False):
        cap = label(caption.upper(), "day")
        cap.setContentsMargins(6, 0, 0, 0)
        box.addWidget(cap)
        item = face.field(placeholder, secret, 60 if key == "name" else 120)
        item.setText(self.values[key])
        item.textChanged.connect(lambda text, key=key: self._typed(key, text))
        item.returnPressed.connect(self.submit)
        box.addWidget(item)
        self.fields[key] = item

    def _typed(self, key, text):
        self.values[key] = text

    def _form(self, box):
        mode = self.mode
        if self.updated:
            news = label("LOVI обновилась: теперь нужен аккаунт. Файлы и настройки на месте.",
                         "accent")
            news.setWordWrap(True)
            news.setAlignment(Qt.AlignHCenter)
            box.addWidget(news)
        self._head(box, *TITLES[mode])
        if mode != "forgot":
            self.tabs = Segmented([("reg", "Регистрация"), ("login", "Вход")], mode, 124, 36, True)
            self.tabs.changed.connect(lambda key: QTimer.singleShot(0, lambda: self.switch(key)))
            box.addWidget(self.tabs, 0, Qt.AlignHCenter)
        if mode == "reg":
            self._field(box, "name", "Имя", "Как тебя зовут")
        self._field(box, "email", "Почта", "ты@почта.kz")
        if mode != "forgot":
            self._field(box, "pass", "Пароль",
                        f"не меньше {PASSWORD} знаков" if mode == "reg" else "твой пароль", True)
        if self._needs_consent():
            self._consent(box)
        self._error(box)
        self.go = face.ink("Войти" if mode == "login" else "Получить код", self.submit)
        box.addWidget(self.go, 0, Qt.AlignHCenter)
        if mode == "login":
            box.addWidget(face.link("Забыл пароль", lambda: self.switch("forgot")), 0, Qt.AlignHCenter)
        elif mode == "forgot":
            box.addWidget(face.link("Назад ко входу", lambda: self.switch("login")), 0, Qt.AlignHCenter)
        else:
            self._text(box, "Имя, почту и аватарку храним на сервере LOVI.")

    def _needs_consent(self):
        """Регистрация — всегда с согласием; вход и сброс — пока условия не приняты."""
        return self.mode == "reg" or self.consent

    def _consent(self, box):
        row = QHBoxLayout()
        row.setContentsMargins(0, 4, 0, 0)
        row.setSpacing(10)
        row.addStretch()
        self.agree = Agree(self.agreed)
        self.agree.toggled.connect(self._agreed)
        row.addWidget(self.agree, 0, Qt.AlignVCenter)
        link = f"<a style='color:{T['ac']}; text-decoration:none' href="
        words = label(f"Принимаю {link}'offer'>оферту</a>, {link}'privacy'>политику "
                      f"конфиденциальности</a><br>и {link}'rules'>правила</a>", "muted")
        words.setTextFormat(Qt.RichText)
        words.setTextInteractionFlags(Qt.LinksAccessibleByMouse | Qt.LinksAccessibleByKeyboard)
        words.linkActivated.connect(self.read)
        row.addWidget(words)
        row.addStretch()
        box.addLayout(row)

    def _agreed(self, on):
        self.agreed = on
        if on:
            self.say("")

    def read(self, key):
        self.legal = legal.LegalSheet(self, key)

    def _code(self, box):
        self._head(box, "Код из письма",
                   f"Отправили {CODE} цифр на {self.values['email'].strip()}. "
                   "Не видно письма — загляни в «Спам».")
        self.boxes = CodeBoxes()
        self.boxes.filled.connect(lambda _: None if self.mode == "forgot" else self.submit())
        box.addWidget(self.boxes, 0, Qt.AlignHCenter)
        if self.mode == "forgot":
            self._field(box, "pass", "Новый пароль", f"не меньше {PASSWORD} знаков", True)
        self._error(box)
        self.go = face.ink("Сменить пароль" if self.mode == "forgot" else "Подтвердить",
                           self.submit)
        box.addWidget(self.go, 0, Qt.AlignHCenter)
        box.addWidget(face.link("Отправить код ещё раз", self.again), 0, Qt.AlignHCenter)
        box.addWidget(face.link("Изменить почту", self.back), 0, Qt.AlignHCenter)

    def _done(self, box):
        name = session.who().get("name") or self.values["name"]
        word = "Готово" if self.mode == "reg" else "Вошли"
        box.addWidget(Check(), 0, Qt.AlignHCenter)
        self._head(box, f"{word}, {name}" if name else word,
                   "Дальше LOVI открывается сразу и работает как раньше.")
        self.go = face.ink("Начать пользоваться LOVI", self.entered.emit)
        box.addWidget(self.go, 0, Qt.AlignHCenter)

    # --- действия ----------------------------------------------------------
    def skip_now(self):
        if self.consent and not self.agreed:
            return self.say("Отметь, что принимаешь оферту и политику.")
        self.skipped.emit()

    def switch(self, mode):
        if self.busy:
            return
        self.mode, self.step = mode, "form"
        self.values["pass"] = ""
        self.build()

    def back(self):
        self.step = "form"
        self.values["pass"] = ""
        self.build()

    def say(self, text):
        self.error.setText(text)

    def problem(self) -> str:
        """Что не так с формой; пустая строка, если всё в порядке."""
        if self.step == "form":
            if self.mode == "reg" and not self.values["name"].strip():
                return "Напиши, как тебя зовут."
            if not EMAIL.match(self.values["email"].strip()):
                return "Это не похоже на почту."
            if self.mode == "login" and not self.values["pass"]:
                return "Введи пароль."
            if self._needs_consent() and not self.agreed:
                return "Отметь, что принимаешь оферту и политику."
        elif len(self.boxes.code) < CODE:
            return f"Нужны все {CODE} цифр кода."
        new = (self.mode, self.step) in (("reg", "form"), ("forgot", "code"))
        if new and len(self.values["pass"]) < PASSWORD:
            return f"Пароль короче {PASSWORD} знаков."
        return ""

    def _busy(self, on):
        self.busy = on
        if self.go:
            self.go.setEnabled(not on)
        if self.tabs:
            self.tabs.setEnabled(not on)

    def _run(self, work, done):
        if self.busy:
            return
        self._busy(True)
        self.say("")

        def finish(value, error):
            self._busy(False)
            done(value, error)

        later.run(self, work, finish)

    def submit(self):
        if self.step == "done" or self.busy:
            return
        wrong = self.problem()
        if wrong:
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
        code = self.boxes.code
        if mode == "forgot":
            def work():
                answer = api.verify("recovery", email, code) if not self.verified else self.verified
                self.verified = answer
                api.update(answer["access_token"], password=password)
                session.keep(answer)
                self._pull()
        else:
            def work():
                session.keep(api.verify("signup", email, code))
                self._pull()
        self._run(work, self._confirmed)

    verified = None  # код сброса принят: повторно его сервер не примет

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
        self.step, self.verified = "code", None
        self.build()

    def _signed(self, inside, error):
        if error:
            return self.say(str(error))
        self.step = "done" if inside else "code"
        self.build()

    def _confirmed(self, _, error):
        if error:
            if self.step == "code" and not self.verified:
                self.boxes.set("")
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
        self._run(work, self._resent)

    def _resent(self, _, error):
        self.say(str(error) if error else "Отправили новый код.")

    def _network(self, online, error):
        if error is None and self.offline is None and not online:
            self.offline = True
        if self.grace and self.offline and self.step != "done":
            self.skip.setText(f"Нет сети: продолжить, спросим позже (осталось дней: {self.grace})")
            self.skip.setVisible(True)

    # --- окно -------------------------------------------------------------
    def showEvent(self, event):
        super().showEvent(event)
        self.clock.start()
        if getattr(self, "target", None):
            self.target.setFocus()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setClipPath(window_shape(self.rect()))
        backdrop.paint(p, self.width(), self.height(), time.monotonic() - self.born)

    def hideEvent(self, event):
        self.clock.stop()
        super().hideEvent(event)

    def keyPressEvent(self, event):
        event.accept()  # клавиши не доходят до экрана под входом

    def mousePressEvent(self, event):
        if event.position().y() < 54:
            event.ignore()  # за верх окно по-прежнему перетаскивают
