"""Окно входа в LOVI STUDIO ID «Наполнение».

Один вопрос на экране, коралловая жидкость прибывает с каждым шагом, справа живёт рой из
LOVI AI. После входа форма растворяется, а рой перелетает на своё место в чате."""
import math
import re
import time

from PySide6.QtCore import QEasingCurve, QPoint, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen, QPixmap, QRegion
from PySide6.QtWidgets import (QAbstractButton, QApplication, QGraphicsOpacityEffect,
                               QHBoxLayout, QLineEdit, QVBoxLayout, QWidget)
from shiboken6 import isValid

from .. import legal, typeface
from ..llm.swarm import Cloud, paint_halo
from ..widgets import T, animate, button, label, window_shape
from . import CODE, PASSWORD, api, backdrop, face, later, session
from .codeboxes import CodeBoxes
from .flight import FLIGHT, Flight

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
STEPS = {"reg": ("name", "email", "pass"), "login": ("email", "pass"), "forgot": ("email",)}
# (режим, поле): вопрос, пояснение, подсказка в поле
ASK = {
    ("reg", "name"): ("Как тебя зовут?", "Так LOVI будет обращаться к тебе.", "Имя"),
    ("reg", "email"): ("Куда прислать код?", "Почта нужна для входа и восстановления.",
                       "ты@почта.kz"),
    ("reg", "pass"): ("Придумай пароль", f"Не меньше {PASSWORD} знаков.", "пароль"),
    ("login", "email"): ("С возвращением. Твоя почта?", "Вход в LOVI STUDIO ID.", "ты@почта.kz"),
    ("login", "pass"): ("И пароль", "Тот, что придумывал при регистрации.", "пароль"),
    ("forgot", "email"): ("Новый пароль", "Пришлём код на почту.", "ты@почта.kz"),
}
RESEND = 30      # секунд до повторной отправки кода
TOP = 54         # шапка окна: за неё перетаскивают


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


class Arrow(QAbstractButton):
    """Круглая кнопка «дальше»."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(54, 54)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName("Дальше")

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        hot = self.isEnabled() and (self.underMouse() or self.hasFocus())
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac" if hot else "fg" if self.isEnabled() else "line"]))
        p.drawEllipse(QRectF(1, 1, 52, 52))
        ink = QColor("#FFFFFF" if hot else T["bg"])
        p.setPen(QPen(ink, 2.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawLine(QPointF(18, 27), QPointF(36, 27))
        p.drawPolyline([QPointF(29, 20), QPointF(36, 27), QPointF(29, 34)])


class Capsule(QAbstractButton):
    """Белая капсула: «Уже есть аккаунт? Войти»."""

    def __init__(self, question, action):
        super().__init__()
        self.question, self.action = question, action
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName(f"{question} {action}")
        self.setFixedSize(self.sizeHint())

    @staticmethod
    def _font():
        return typeface.display(13)

    def sizeHint(self):
        metrics = QFontMetricsF(self._font())
        wide = metrics.horizontalAdvance(f"{self.question}  {self.action}")
        return QSize(math.ceil(wide) + 44, 42)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        dark = QColor(T["bg"]).lightness() < 128
        hot = self.underMouse() or self.hasFocus()
        p.setPen(QPen(QColor(T["ac" if hot else "line"]), 1))
        p.setBrush(QColor(T["card"] if dark else "#FFFFFF"))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 20.5, 20.5)
        p.setFont(self._font())
        metrics = QFontMetricsF(self._font())
        x, base = 22.0, (self.height() + metrics.ascent() - metrics.descent()) / 2
        p.setPen(QColor(T["mu"]))
        p.drawText(QPointF(x, base), self.question)
        p.setPen(QColor(T["ac"]))
        p.drawText(QPointF(x + metrics.horizontalAdvance(f"{self.question}  "), base),
                   self.action)


def style():
    return face.sheet() + f"""
QLabel#ask {{ color: {T['fg']}; font-family: '{typeface.DISPLAY}'; font-weight: 800; }}
QLineEdit#bigfield {{ background: transparent; border: none; color: {T['fg']};
  font-family: '{typeface.DISPLAY}'; font-size: 28px; font-weight: 800; padding: 0; }}
QWidget#line {{ border: none; border-bottom: 3px solid {T['fg']}; }}
QWidget#line[hot="true"] {{ border-bottom: 3px solid {T['ac']}; }}
QPushButton#chip {{ background: {T['card']}; color: {T['fg']}; border: 1px solid {T['line']};
  border-radius: 15px; min-height: 28px; max-height: 28px; padding: 0 13px; font-size: 12px;
  font-weight: 700; }}
QPushButton#chip:hover {{ border-color: {T['ac']}; }}
"""


class PassGate(QWidget):
    entered = Signal()   # вошёл
    skipped = Signal()   # нет сети, отложил
    refused = Signal()   # закрыть программу

    def __init__(self, parent, mode="reg", updated=False, grace=0, consent=False):
        super().__init__(parent)
        self.mode, self.step, self.index = mode, "form", 0
        self.updated, self.grace = updated, grace
        self.busy = False
        self.consent, self.agreed, self.agree, self.legal = consent, False, None, None
        self.values = {"name": "", "email": "", "pass": ""}
        self.fields = {}
        self.setAccessibleName("Вход в LOVI STUDIO ID")
        self.born = time.monotonic()
        self.cloud, self.typed = Cloud(600), 0.0
        self.level, self.goal = 0.0, 0.0
        self.flight, self.picture = None, None
        self.body, self.foot, self.boxes, self.go = None, None, None, None
        self.resend_btn, self.resend_at = None, 0.0
        self.pin, self.title = None, None  # место роя перед перелётом; крупный вопрос
        self.clock = QTimer(self)  # волны и рой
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
        radius = min(124.0, self.width() * .115)
        return QPointF(self.width() * .79, self.height() * .41), radius

    def column(self):
        """Левый край и ширина колонки с вопросом."""
        left = max(48, round(self.width() * .073))
        centre, radius = self.home()
        return left, max(360, min(570, round(centre.x() - radius - 22) - left))

    def arrange(self):
        if self.body is None:
            return
        if self.title is not None and isValid(self.title):
            self.title.setStyleSheet(f"font-size: {40 if self.width() >= 900 else 32}px;")
        left, wide = self.column()
        self.body.setGeometry(left, TOP + 8, wide, max(200, self.height() - TOP - 82))
        self.foot.setGeometry(left - 4, self.height() - 66,
                              self.width() - 2 * left + 8, 46)

    # --- сборка шага -----------------------------------------------------
    def build(self):
        if self.step == "done":
            self._keep_picture()
        self.title = None
        for old in (self.body, self.foot):
            if old is not None:
                old.hide()
                old.deleteLater()
        self.fields, self.go, self.agree, self.boxes, self.resend_btn = {}, None, None, None, None
        self.body, self.foot = QWidget(self), QWidget(self)
        box = QVBoxLayout(self.body)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(12)
        box.addStretch(2)
        self.skip = face.link("", self.skip_now)
        if self.step == "form":
            self._form(box)
        elif self.step == "code":
            self._code(box)
        else:
            self._done(box)
        self.skip.setVisible(False)
        box.addWidget(self.skip, 0, Qt.AlignLeft)
        box.addStretch(3)
        self._footer()
        self.arrange()
        self.goal = self._goal()
        self._network(self.offline is not True, None)
        target = next(iter(self.fields.values()), None) if self.step == "form" else self.boxes
        self.target = target
        self.setFocusProxy(target)
        if self.step != "done":
            self.body.show()
            self.foot.show()
            self._appear()
            if self.isVisible() and target:
                target.setFocus()

    def _appear(self):
        """Новый шаг всплывает снизу и проявляется."""
        body = self.body
        effect = QGraphicsOpacityEffect(body)
        effect.setOpacity(0.0)
        body.setGraphicsEffect(effect)
        home = body.pos()

        def step(value):
            if isValid(body) and isValid(effect):
                effect.setOpacity(value)
                body.move(home.x(), home.y() + round(24 * (1 - value)))

        def done():
            if isValid(body):
                body.setGraphicsEffect(None)  # без эффекта поле печатает без лишней работы

        animate(body, 0.0, 1.0, 460, step, QEasingCurve.OutCubic, done)

    def _goal(self):
        if self.step == "done":
            return 1.9
        if self.step == "code":
            return .85
        return (self.index + .4) / (len(STEPS[self.mode]) + 1)

    def _footer(self):
        row = QHBoxLayout(self.foot)
        row.setContentsMargins(4, 0, 4, 0)
        if self.mode == "reg":
            capsule, to = Capsule("Уже есть аккаунт?", "Войти"), "login"
        else:
            capsule, to = Capsule("Нет аккаунта?", "Создать"), "reg"
        capsule.clicked.connect(lambda _=False: QTimer.singleShot(0, lambda: self.switch(to)))
        self.capsule = capsule
        row.addWidget(capsule)
        row.addStretch()
        row.addWidget(face.link("Выйти из программы", self.refused.emit))

    def _text(self, box, text, name="muted"):
        item = label(text, name)
        item.setWordWrap(True)
        box.addWidget(item)
        return item

    def _head(self, box, title, text):
        head = self.title = label(title, "ask")
        head.setWordWrap(True)
        box.addWidget(head)
        self._text(box, text)

    def _error(self, box):
        self.error = label("", "bad")
        self.error.setWordWrap(True)
        self.error.setMinimumHeight(18)
        box.addWidget(self.error)

    def _line(self, box, key, placeholder, arrow=True):
        """Крупное поле с чертой; у пароля — «показать», справа круглая «дальше»."""
        line = QWidget()
        line.setObjectName("line")
        line.setAttribute(Qt.WA_StyledBackground)
        line.setProperty("hot", False)
        row = QHBoxLayout(line)
        row.setContentsMargins(0, 0, 0, 10)
        row.setSpacing(12)
        item = Field(line)
        item.setObjectName("bigfield")
        item.setPlaceholderText(placeholder)
        item.setAccessibleName(placeholder)
        item.setMaxLength(60 if key == "name" else 120)
        item.setFixedHeight(52)
        item.setText(self.values[key])
        item.textChanged.connect(lambda text, key=key: self._typed(key, text))
        item.returnPressed.connect(self.submit)
        row.addWidget(item, 1)
        if key == "pass":
            item.setEchoMode(QLineEdit.Password)

            def peek():
                hidden = item.echoMode() == QLineEdit.Password
                item.setEchoMode(QLineEdit.Normal if hidden else QLineEdit.Password)
                eye.setText("скрыть" if hidden else "показать")
                item.setFocus()

            eye = face.link("показать", peek)
            row.addWidget(eye)
        if arrow:
            self.go = Arrow()
            self.go.clicked.connect(lambda _=False: self.submit())
            row.addWidget(self.go)
        box.addWidget(line)
        self.fields[key] = item

    def _typed(self, key, text):
        self.values[key] = text
        self.typed = time.monotonic()  # рой слушает

    def _form(self, box):
        mode = self.mode
        key = STEPS[mode][self.index]
        if self.index:
            chips = QHBoxLayout()
            chips.setSpacing(8)
            for number, name in enumerate(STEPS[mode][:self.index]):
                text = self.values[name].strip()
                text = text if len(text) <= 26 else text[:25] + "…"
                chips.addWidget(button("✓  " + text.replace("&", "&&"), "chip",
                                       lambda number=number: QTimer.singleShot(
                                           0, lambda: self.jump(number))))
            chips.addStretch()
            box.addLayout(chips)
        if self.updated and not self.index:
            self._text(box, "LOVI обновилась: теперь нужен аккаунт. Файлы и настройки на месте.",
                       "accent")
        title, note, placeholder = ASK[(mode, key)]
        self._head(box, title, note)
        self._line(box, key, placeholder)
        self._error(box)
        last = self.index == len(STEPS[mode]) - 1
        if last and self._needs_consent():
            self._consent(box)
        if last and mode == "login":
            box.addWidget(face.link("Забыл пароль", lambda: QTimer.singleShot(
                0, lambda: self.switch("forgot"))), 0, Qt.AlignLeft)
        elif mode == "forgot":
            box.addWidget(face.link("Назад ко входу", lambda: QTimer.singleShot(
                0, lambda: self.switch("login"))), 0, Qt.AlignLeft)
        elif mode == "reg" and key == "email":
            self._text(box, "Имя, почту и аватарку храним на сервере LOVI.")

    def _needs_consent(self):
        """Регистрация — всегда с согласием; вход и сброс — пока условия не приняты."""
        return self.mode == "reg" or self.consent

    def _consent(self, box):
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)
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
        self._head(box, "Лови код",
                   f"Отправили {CODE} цифр на {self.values['email'].strip()}. "
                   "Не видно письма — загляни в «Спам».")
        wide = self.column()[1]
        cell = min(72, (wide - 8 - 10 * (CODE - 1)) // CODE)
        self.boxes = CodeBoxes(cell, 10)
        self.boxes.changed.connect(self._coded)
        self.boxes.filled.connect(lambda _: None if self.mode == "forgot" else self.submit())
        box.addWidget(self.boxes, 0, Qt.AlignLeft)
        if self.mode == "forgot":
            self._text(box, f"Новый пароль, не меньше {PASSWORD} знаков")
            self._line(box, "pass", "новый пароль", arrow=False)
        self._error(box)
        self.go = face.ink("Сменить пароль" if self.mode == "forgot" else "Подтвердить",
                           self.submit)
        box.addWidget(self.go, 0, Qt.AlignLeft)
        links = QHBoxLayout()
        links.setSpacing(10)
        links.addWidget(face.link("Вставить из буфера", self.paste))
        self.resend_btn = face.link("", self.again)
        links.addWidget(self.resend_btn)
        links.addWidget(face.link("Изменить почту", lambda: QTimer.singleShot(0, self.back)))
        links.addStretch()
        box.addLayout(links)
        self.resend_at = time.monotonic() + RESEND
        self._countdown()

    def _coded(self, _):
        self.typed = time.monotonic()

    def paste(self):
        if self.boxes and not self.busy:
            self.boxes.set(QApplication.clipboard().text())
            self.boxes.setFocus()

    def _countdown(self):
        if self.resend_btn is None:
            return
        left = math.ceil(self.resend_at - time.monotonic())
        text = f"Ещё раз через {left} с" if left > 0 else "Отправить код ещё раз"
        if self.resend_btn.text() != text:
            self.resend_btn.setText(text)
            self.resend_btn.setEnabled(left <= 0 and not self.busy)

    def _done(self, box):
        """Вошли: сразу говорим окну, дальше рой летит в чат."""
        self.error = label("", "bad")
        QTimer.singleShot(0, self.entered.emit)

    # --- действия ----------------------------------------------------------
    def skip_now(self):
        if self.consent and not self.agreed:
            # галочка живёт на последнем шаге — ведём туда
            self.index = len(STEPS[self.mode]) - 1
            self.step = "form"
            self.build()
            return self.say("Отметь, что принимаешь оферту и политику.")
        self.skipped.emit()

    def switch(self, mode):
        if self.busy:
            return
        self.mode, self.step, self.index = mode, "form", 0
        self.values["pass"] = ""
        self.build()

    def jump(self, index):
        if self.busy:
            return
        self.index = index
        self.values["pass"] = ""
        self.build()

    def back(self):
        if self.busy:
            return
        self.step = "form"
        self.index = STEPS[self.mode].index("email")
        self.values["pass"] = ""
        self.build()

    def say(self, text):
        self.error.setText(text)
        if text:
            self._shake()

    def _shake(self):
        body = self.body
        if body is None or not self.isVisible() or body.graphicsEffect():
            return
        left = self.column()[0]

        def step(value):
            if isValid(body):
                body.move(left + round(10 * math.sin(value * math.pi * 6) * (1 - value)), body.y())

        animate(body, 0.0, 1.0, 380, step)

    def _check(self, key) -> str:
        if key == "name" and not self.values["name"].strip():
            return "Напиши, как тебя зовут."
        if key == "email" and not EMAIL.match(self.values["email"].strip()):
            return "Это не похоже на почту."
        if key == "pass":
            if self.mode == "login" and not self.values["pass"]:
                return "Введи пароль."
            if self.mode != "login" and len(self.values["pass"]) < PASSWORD:
                return f"Пароль короче {PASSWORD} знаков."
        return ""

    def problem(self) -> str:
        """Что не так на этом шаге; пустая строка, если всё в порядке."""
        if self.step == "form":
            wrong = self._check(STEPS[self.mode][self.index])
            if not wrong and self.index == len(STEPS[self.mode]) - 1 \
                    and self._needs_consent() and not self.agreed:
                wrong = "Отметь, что принимаешь оферту и политику."
            return wrong
        if len(self.boxes.code) < CODE:
            return f"Нужны все {CODE} цифр кода."
        return self._check("pass") if self.mode == "forgot" else ""

    def _busy(self, on):
        self.busy = on
        for item in (self.go, getattr(self, "capsule", None)):
            if item is not None and isValid(item):
                item.setEnabled(not on)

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
        if self.step == "form" and self.index < len(STEPS[self.mode]) - 1:
            self.index += 1  # следующий вопрос; из обработчика поля — отложенно
            return QTimer.singleShot(0, self.build)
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
        self.resend_at = time.monotonic() + RESEND
        self._countdown()
        self._run(work, self._resent)

    def _resent(self, _, error):
        self.say(str(error) if error else "Отправили новый код.")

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
        for part in (self.body, self.foot):
            part.render(picture, part.pos(), QRegion(), QWidget.DrawChildren)
        self.picture = picture

    def hold(self):
        """Запомнить, где рой, до того как окно начнёт менять размер."""
        self.pin = self.home()

    def fly(self, target, done):
        """«Сквозь рой»: ныряем внутрь, искры собираются в орбиты и садятся в target
        (виджет Swarm в чате; None — пустого чата нет), потом done()."""
        for part in (self.body, self.foot):
            part.hide()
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
        self.cloud.advance(self.mood())
        self.level += (self.goal - self.level) * .09
        if self.flight is not None:
            return  # кадры перелёта рисует его анимация
        self._countdown()
        focus = QApplication.focusWidget()
        for item in self.fields.values():
            if isValid(item):
                line, hot = item.parentWidget(), item is focus
                if line.property("hot") != hot:
                    line.setProperty("hot", hot)
                    line.style().unpolish(line)
                    line.style().polish(line)
        self.update()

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
        p.setClipPath(window_shape(self.rect()))
        if self.flight is None:
            self._scene(p)
            centre, radius = self.home()
            paint_halo(p, centre, radius * 104 / 72)
            self.cloud.paint(p, centre, radius, math.sqrt(radius / 72))
            return
        self.flight.paint_under(p, self.rect())
        left = self.flight.form_left()
        if left > 0:  # форма и жидкость тают в самом начале
            p.setOpacity(left)
            self._scene(p)
            if self.picture is not None:
                p.drawPixmap(0, 0, self.picture)
            p.setOpacity(1.0)
        self.flight.paint(p)

    def _scene(self, p):
        backdrop.paint(p, self.width(), self.height(), time.monotonic() - self.born, self.level)
        font = typeface.logo(17, QFont.ExtraBold)
        p.setFont(font)
        left = self.column()[0]
        p.setPen(QColor(T["fg"]))
        p.drawText(QPointF(left, 34), "LOVI")
        p.setPen(QColor(T["ac"]))
        p.drawText(QPointF(left + QFontMetricsF(font).horizontalAdvance("LOVI "), 34), "ID")

    def hideEvent(self, event):
        self.clock.stop()
        super().hideEvent(event)

    def keyPressEvent(self, event):
        event.accept()  # клавиши не доходят до экрана под входом

    def mousePressEvent(self, event):
        if event.position().y() < TOP:
            event.ignore()  # за верх окно по-прежнему перетаскивают


class Field(QLineEdit):
    """Поле без рамки: черту под ним рисует строка."""

    def keyPressEvent(self, event):
        super().keyPressEvent(event)
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            event.accept()
