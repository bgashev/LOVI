"""Окно входа «Пропуск»: слева живая карточка LOVI ID, справа форма."""
import re

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QFont, QColor, QDesktopServices, QFontMetricsF, QPainter
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from .. import terms, typeface
from ..parts import font
from ..widgets import T, Segmented, animate, label, window_shape
from . import CODE, PASSWORD, api, face, later, session
from .codeboxes import CodeBoxes

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
TITLES = {"reg": ("Создай LOVI STUDIO ID", "Один аккаунт для программы. Займёт минуту."),
          "login": ("С возвращением", "Войди в свой LOVI STUDIO ID."),
          "forgot": ("Новый пароль", "Пришлём код на почту.")}
WIDE = 820  # уже этого карточка слева не помещается


class Card(QWidget):
    """Пропуск: имя и почта появляются на нём, пока их набирают."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(380, 280)
        self.name, self.mail, self.ready, self.pop = "", "", False, 0.0
        self.pix = None
        self.timer = QTimer(self)
        self.timer.setInterval(50)
        self.timer.timeout.connect(self.update)

    def showEvent(self, event):
        self.timer.start()
        super().showEvent(event)

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    def show_who(self, name, mail):
        self.name, self.mail = name, mail
        self.update()

    def finish(self, pix=None):
        self.ready, self.pix = True, pix
        animate(self, 0.0, 1.0, 600, self._pop, QEasingCurve.OutBack)

    def reset(self):
        self.ready, self.pop, self.pix = False, 0.0, None
        self.update()

    def _pop(self, value):
        self.pop = value
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        rect = QRectF(0, 6, 380, 240)
        glow = QColor(T["ac"])
        p.setPen(Qt.NoPen)
        for i in range(10, 0, -1):  # мягкая тень акцентом
            glow.setAlpha(7)
            p.setBrush(glow)
            p.drawRoundedRect(rect.adjusted(24 - i * 2, 40 - i, i * 2 - 24, i * 2.6),
                              30 + i, 30 + i)
        p.setBrush(face.card_fill(rect))
        p.drawRoundedRect(rect, 30, 30)
        face.paint_shine(p, rect, 30)
        p.setPen(QColor("#FFFFFF"))
        p.setFont(typeface.display(14, QFont.Black))
        head = rect.adjusted(26, 22, -26, 0)
        p.drawText(head, Qt.AlignLeft | Qt.AlignTop, "LOVI STUDIO ID")
        p.drawText(head, Qt.AlignRight | Qt.AlignTop, "активен" if self.ready else "новый")
        face.paint_face(p, QRectF(rect.x() + 26, rect.y() + 78, 58, 58), self.name, self.pix)
        p.setPen(QColor("#FFFFFF"))
        for text, y, face_, alpha in ((self.name or "Твоё имя", 150, typeface.display(24, QFont.Black), 255),
                                      (self.mail or "твоя почта", 188, font(13, False), 190)):
            p.setFont(face_)
            p.setPen(QColor(255, 255, 255, alpha))
            cut = QFontMetricsF(face_).elidedText(text, Qt.ElideRight, 328)
            p.drawText(QRectF(rect.x() + 26, rect.y() + y, 328, 34), Qt.AlignLeft, cut)
        if self.pop > 0:
            face.paint_check(p, QPointF(rect.right() - 55, rect.y() + 107), 31 * self.pop)


class PassGate(QWidget):
    entered = Signal()   # вошёл
    skipped = Signal()   # нет сети, отложил
    refused = Signal()   # закрыть программу

    def __init__(self, parent, mode="reg", updated=False, grace=0):
        super().__init__(parent)
        self.mode, self.step = mode, "form"
        self.updated, self.grace = updated, grace
        self.busy = False
        self.values = {"name": "", "email": "", "pass": ""}
        self.fields = {}
        self.setAccessibleName("Вход в LOVI STUDIO ID")
        row = QHBoxLayout(self)
        row.setContentsMargins(24, 52, 24, 18)
        row.addStretch(2)
        self.card = Card()
        row.addWidget(self.card, 0, Qt.AlignVCenter)
        row.addStretch(2)
        column = QWidget()
        column.setFixedWidth(380)
        self.box = QVBoxLayout(column)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.box.setSpacing(0)
        row.addWidget(column)
        row.addStretch(3)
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
        self.fields, self.go, self.tabs = {}, None, None
        {"form": self._form, "code": self._code, "done": self._done}[self.step](box)
        self.skip = face.link("", self.skipped.emit)
        self.skip.setVisible(False)
        box.addWidget(self.skip, 0, Qt.AlignLeft)
        if self.step != "done":
            box.addWidget(face.link("Выйти из программы", self.refused.emit), 0, Qt.AlignLeft)
        box.addStretch()
        self._network(self.offline is not True, None)
        self.card.show_who(self.values["name"], self.values["email"])
        target = next(iter(self.fields.values()), None) or getattr(self, "boxes", None) or self.go
        self.target = target if self.step != "done" else self.go
        self.setFocusProxy(self.target)
        if self.isVisible() and self.target:
            self.target.setFocus()

    def _text(self, box, text, name="muted"):
        item = label(text, name)
        item.setWordWrap(True)
        box.addWidget(item)
        return item

    def _head(self, box, title, text):
        head = label(title, "title")
        head.setWordWrap(True)
        box.addWidget(head)
        self._text(box, text)

    def _error(self, box):
        self.error = label("", "bad")
        self.error.setWordWrap(True)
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
        self.card.show_who(self.values["name"], self.values["email"])

    def _form(self, box):
        mode = self.mode
        if self.updated:
            news = label("LOVI обновилась: теперь нужен аккаунт. Файлы и настройки на месте.",
                         "accent")
            news.setWordWrap(True)
            box.addWidget(news)
        self._head(box, *TITLES[mode])
        if mode != "forgot":
            self.tabs = Segmented([("reg", "Регистрация"), ("login", "Вход")], mode, 124, 36, True)
            self.tabs.changed.connect(lambda key: QTimer.singleShot(0, lambda: self.switch(key)))
            box.addWidget(self.tabs, 0, Qt.AlignLeft)
        if mode == "reg":
            self._field(box, "name", "Имя", "Как тебя зовут")
        self._field(box, "email", "Почта", "ты@почта.kz")
        if mode != "forgot":
            self._field(box, "pass", "Пароль",
                        f"не меньше {PASSWORD} знаков" if mode == "reg" else "твой пароль", True)
        self._error(box)
        self.go = face.ink("Войти" if mode == "login" else "Получить код", self.submit)
        box.addWidget(self.go, 0, Qt.AlignLeft)
        if mode == "login":
            box.addWidget(face.link("Забыл пароль", lambda: self.switch("forgot")), 0, Qt.AlignLeft)
        elif mode == "forgot":
            box.addWidget(face.link("Назад ко входу", lambda: self.switch("login")), 0,
                          Qt.AlignLeft)
        else:
            self._text(box, "Имя, почту и аватарку храним на сервере LOVI.")
            box.addWidget(face.link("Конфиденциальность", self.privacy), 0, Qt.AlignLeft)

    def _code(self, box):
        self._head(box, "Код из письма",
                   f"Отправили {CODE} цифр на {self.values['email'].strip()}. "
                   "Не видно письма — загляни в «Спам».")
        self.boxes = CodeBoxes()
        self.boxes.filled.connect(lambda _: None if self.mode == "forgot" else self.submit())
        box.addWidget(self.boxes, 0, Qt.AlignLeft)
        if self.mode == "forgot":
            self._field(box, "pass", "Новый пароль", f"не меньше {PASSWORD} знаков", True)
        self._error(box)
        self.go = face.ink("Сменить пароль" if self.mode == "forgot" else "Подтвердить",
                           self.submit)
        box.addWidget(self.go, 0, Qt.AlignLeft)
        box.addWidget(face.link("Отправить код ещё раз", self.again), 0, Qt.AlignLeft)
        box.addWidget(face.link("Изменить почту", self.back), 0, Qt.AlignLeft)

    def _done(self, box):
        name = session.who().get("name") or self.values["name"]
        word = "Готово" if self.mode == "reg" else "Вошли"
        self._head(box, f"{word}, {name}" if name else word,
                   "Дальше LOVI открывается сразу и работает как раньше.")
        self.go = face.ink("Начать пользоваться LOVI", self.entered.emit)
        box.addWidget(self.go, 0, Qt.AlignLeft)

    # --- действия ----------------------------------------------------------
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

    def privacy(self):
        QDesktopServices.openUrl(QUrl(f"{terms.SITE}privacy/?lang=ru"))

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
        if inside:
            self.card.finish()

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
        self.card.finish(face.picture())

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
    def resizeEvent(self, _):
        self.card.setVisible(self.width() >= WIDE)

    def showEvent(self, event):
        super().showEvent(event)
        if getattr(self, "target", None):
            self.target.setFocus()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillPath(window_shape(self.rect()), QColor(T["bg"]))

    def keyPressEvent(self, event):
        event.accept()  # клавиши не доходят до экрана под входом

    def mousePressEvent(self, event):
        if event.position().y() < 54:
            event.ignore()  # за верх окно по-прежнему перетаскивают
