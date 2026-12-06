"""Раздел «LOVI ID» в настройках: пропуск с аватаркой, имя, почта, пароль, выход."""
from PySide6.QtCore import QEasingCurve, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QFont, QColor, QPainter, QPen
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QSizePolicy, QVBoxLayout, QWidget

from .. import typeface
from ..widgets import T, label
from . import PASSWORD, api, face, later, session
from .codeboxes import CodeBoxes
from .crop import CropVeil, load
from .gate import EMAIL

WIDTH = 560


class StatTile(QWidget):
    """Плитка с числом: сколько чатов, фактов в памяти и так далее."""

    def __init__(self, value, caption):
        super().__init__()
        self.value, self.caption = str(value), caption
        self.setFixedHeight(74)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        box = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(box, 20, 20)
        p.setPen(QColor(T["fg"]))
        p.setFont(typeface.display(22, QFont.Black))
        p.drawText(QRectF(16, 10, box.width() - 24, 34), Qt.AlignVCenter | Qt.AlignLeft, self.value)
        p.setPen(QColor(T["mu"]))
        p.setFont(typeface.display(11, QFont.Bold))
        p.drawText(QRectF(16, 44, box.width() - 24, 20), Qt.AlignVCenter | Qt.AlignLeft,
                   p.fontMetrics().elidedText(self.caption, Qt.ElideRight, int(box.width() - 28)))


def ai_numbers():
    """Что LOVI AI знает на этом компьютере: чаты, сообщения, факты памяти."""
    from .. import store as appstore
    chats = [c for c in appstore._read("llm_chats.json", []) if isinstance(c, dict) and c.get("messages")]
    memory = appstore._read("llm_memory.json", {})
    items = [i for i in memory.get("items", []) if isinstance(i, dict) and i.get("text")]
    return {"chats": len(chats), "messages": sum(len(c["messages"]) for c in chats),
            "facts": len(items), "auto": bool(memory.get("auto", True)), "smart": bool(memory.get("smart", True))}


def set_memory_flag(name, value, live=None):
    """Тумблеры памяти: если LOVI AI открыта, меняем её живую память, иначе файл."""
    from ..llm import persona
    memory = live if live is not None else persona.Memory()
    setattr(memory, name, bool(value))
    memory.save()


class IdCard(QWidget):
    """Маленький пропуск: аватарка, имя и почта. Щелчок меняет фото."""
    clicked = Signal()

    def __init__(self):
        super().__init__()
        self.name, self.email, self.pix = "", "", None
        self.old, self.mix, self.spin = None, 1.0, None   # прежнее фото, ход смены, кольцо ожидания
        self.fade = QVariantAnimation(self)
        self.fade.setDuration(620)
        self.fade.setEasingCurve(QEasingCurve.OutCubic)
        self.fade.setStartValue(0.0)
        self.fade.setEndValue(1.0)
        self.fade.valueChanged.connect(self.moved)
        self.turn = QVariantAnimation(self)
        self.turn.setDuration(1100)
        self.turn.setStartValue(0.0)
        self.turn.setEndValue(360.0)
        self.turn.setLoopCount(-1)
        self.turn.valueChanged.connect(lambda _: self.update())
        self.setFixedHeight(112)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Загрузить фото")

    def show_who(self, name, email, pix, before=None):
        """before — фото, что было на карточке до перестройки: новое проявится поверх него."""
        self.name, self.email, self.pix = name, email, pix
        same = (before is None) == (pix is None) and (
            pix is None or before.cacheKey() == pix.cacheKey())
        if same:
            self.mix = 1.0
        else:
            self.old, self.mix = before, 0.0
            self.fade.start()
        self.update()

    def moved(self, value):
        self.mix = float(value)
        self.update()

    def waiting(self, on):
        """Пока фото уходит на сервер, вокруг аватарки бежит тонкое кольцо."""
        if on:
            self.turn.start()
        else:
            self.turn.stop()
        self.update()

    def mouseReleaseEvent(self, event):
        if self.rect().contains(event.position().toPoint()):
            self.clicked.emit()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        card = QRectF(self.rect())
        p.setPen(Qt.NoPen)
        p.setBrush(face.card_fill(card))
        p.drawRoundedRect(card, 24, 24)
        spot = QRectF(18, 18, 68, 68)
        if self.mix < 1.0:   # прежнее гаснет, новое вырастает из чуть меньшего и проявляется
            p.setOpacity(1.0 - self.mix)
            face.paint_face(p, spot, self.name, self.old)
            grow = .86 + .14 * self.mix
            p.setOpacity(self.mix)
            p.save()
            p.translate(spot.center())
            p.scale(grow, grow)
            p.translate(-spot.center())
            face.paint_face(p, spot, self.name, self.pix)
            p.restore()
            p.setOpacity(1.0)
            halo = QColor(255, 255, 255, int(150 * (1.0 - self.mix)))   # круг расходится от фото
            p.setPen(QPen(halo, 2))
            p.setBrush(Qt.NoBrush)
            spread = 6 * self.mix
            p.drawEllipse(spot.adjusted(-spread, -spread, spread, spread))
            p.setPen(Qt.NoPen)
        else:
            face.paint_face(p, spot, self.name, self.pix)
        if self.turn.state() == QVariantAnimation.Running:
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(255, 255, 255, 230), 2.4, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(spot.adjusted(-5, -5, 5, 5), -int(self.turn.currentValue() * 16), 100 * 16)
            p.setPen(Qt.NoPen)
        p.setPen(QColor("#FFFFFF"))
        p.setFont(typeface.display(19, QFont.Black))
        width = self.width() - 124
        p.drawText(QRectF(104, 26, width, 28), Qt.AlignVCenter | Qt.AlignLeft,
                   p.fontMetrics().elidedText(self.name or "Без имени", Qt.ElideRight, width))
        p.setFont(typeface.display(12, QFont.Bold))
        p.setPen(QColor(255, 255, 255, 190))
        p.drawText(QRectF(104, 56, width, 20), Qt.AlignVCenter | Qt.AlignLeft,
                   p.fontMetrics().elidedText(self.email, Qt.ElideRight, width))


class AccountPage(QWidget):
    sign_in = Signal()   # открыть окно входа
    left = Signal()      # вышли или удалили аккаунт
    open_memory = Signal()   # показать «Память» в LOVI AI
    open_models = Signal()   # перейти к списку моделей
    live_memory = None       # функция: живая память открытой LOVI AI или None
    models_size = None       # функция: строка вроде «13,8 ГБ»

    def __init__(self):
        super().__init__()
        self.setFixedWidth(WIDTH)
        self.setFixedHeight(620)
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.body, self.flow, self.busy = None, "", False
        self.shown = face.picture()   # какое фото сейчас на карточке: новое проявится плавно
        self.message = ""
        self.setStyleSheet(face.sheet())
        self.build()

    def showEvent(self, event):
        self.setStyleSheet(face.sheet())  # тему могли сменить в соседнем разделе
        super().showEvent(event)

    def refresh(self):
        self.setStyleSheet(face.sheet())
        self.flow, self.message, self.busy = "", "", False
        self.build()

    def build(self):
        if self.body is not None:
            self.body.hide()
            self.body.deleteLater()
        self.body = QWidget()
        self.box.addWidget(self.body)
        box = QVBoxLayout(self.body)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(10)
        self.fields, self.card, self.codes = {}, None, []
        who = session.who()
        if not who:
            text = label("Ты пока не вошёл. Аккаунт один на все программы LOVI.", "muted")
            text.setWordWrap(True)
            box.addWidget(text)
            box.addWidget(face.ink("Войти или зарегистрироваться", self.sign_in.emit), 0,
                          Qt.AlignLeft)
        else:
            {"": self._main, "email": self._email, "email_code": self._email_code,
             "pass": self._pass, "delete": self._delete}[self.flow](box, who)
        self.state = label(self.message, "muted")
        self.state.setWordWrap(True)
        box.addWidget(self.state)
        box.addStretch()
        self.setFixedHeight(max(380, box.sizeHint().height() + 12))

    def _row(self, box, *items):
        row = QHBoxLayout()
        row.setSpacing(8)
        for item in items:
            row.addWidget(item) if isinstance(item, QWidget) else row.addStretch()
        box.addLayout(row)

    def _glass(self, text, slot):
        item = face.link(text, slot)
        item.setObjectName("glass")
        return item

    def _field(self, box, key, placeholder, secret=False, text=""):
        item = face.field(placeholder, secret)
        item.setText(text)
        box.addWidget(item)
        self.fields[key] = item
        return item

    def _section(self, box, title, gap=10):
        box.addSpacing(gap)
        caption = label(title, "muted")
        caption.setStyleSheet(f"font-size: 11px; font-weight: 800; letter-spacing: 1px; color: {T['mu']};"
                              " background: transparent;")
        box.addWidget(caption)

    def _line(self, box, title, value, button_text, slot):
        """Строка «что · значение · кнопка» для почты и пароля."""
        holder = QWidget()
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)
        column = QVBoxLayout()
        column.setSpacing(0)
        column.addWidget(label(title, "plain"))
        column.addWidget(label(value, "muted"))
        row.addLayout(column)
        row.addStretch()
        row.addWidget(self._glass(button_text, slot))
        box.addWidget(holder)

    def _main(self, box, who):
        from ..prefs.kit import SwitchRow
        self.card = IdCard()
        now = face.picture()
        self.card.show_who(who.get("name") or "", who.get("email") or "", now, self.shown)
        self.shown = now
        self.card.clicked.connect(self.pick)
        box.addWidget(self.card)
        drop = self._glass("Удалить фото", lambda: self.picture(None))
        self._row(box, self._glass("Загрузить фото", self.pick), drop, None)
        drop.setVisible(face.picture() is not None)  # только после вставки: без родителя это было бы окно
        self._section(box, "ПРОФИЛЬ")
        name = face.field("Имя", False, 60)
        name.setText(who.get("name") or "")
        name.returnPressed.connect(self.save_name)
        self.fields["name"] = name
        self._row(box, name, self._glass("Сохранить", self.save_name))
        self._section(box, "ВХОД И ЗАЩИТА")
        self._line(box, "Почта", who.get("email") or "", "Сменить", lambda: self.go("email"))
        self._line(box, "Пароль", "Код придёт на почту", "Сменить", self.start_password)
        self._section(box, "LOVI AI")
        data = ai_numbers()
        size = self.models_size() if callable(self.models_size) else ""
        tiles = QHBoxLayout()
        tiles.setSpacing(8)
        for value, caption in ((data["chats"], "чатов"), (data["messages"], "сообщений"),
                               (data["facts"], "фактов в памяти"), (size or "—", "модели на диске")):
            tiles.addWidget(StatTile(value, caption))
        box.addLayout(tiles)
        live = self.live_memory() if callable(self.live_memory) else None
        auto = SwitchRow("memory", "Запоминать из разговоров", "LOVI AI сама сохраняет важное о тебе",
                         data["auto"], top=False)
        smart = SwitchRow("brain", "Умная память", "Подбирать факты под вопрос, а не читать всё подряд",
                          data["smart"])
        auto.toggled.connect(lambda on: set_memory_flag("auto", on, live))
        smart.toggled.connect(lambda on: set_memory_flag("smart", on, live))
        box.addWidget(auto)
        box.addWidget(smart)
        self._row(box, self._glass("Открыть память", self.open_memory.emit),
                  self._glass("Модели", self.open_models.emit), None)
        box.addSpacing(6)
        self._row(box, face.link("Выйти из аккаунта", self.sign_out),
                  face.link("Удалить аккаунт", lambda: self.go("delete")), None)

    def _title(self, box, title, text):
        box.addWidget(label(title, "title"))
        hint = label(text, "muted")
        hint.setWordWrap(True)
        box.addWidget(hint)

    def _finish_row(self, box, text, slot):
        self._row(box, face.ink(text, slot), face.link("Отмена", lambda: self.go("")), None)

    def _email(self, box, who):
        self._title(box, "Новая почта", "Пришлём код для подтверждения.")
        self._field(box, "email", "новая@почта.kz").returnPressed.connect(self.send_email)
        self._finish_row(box, "Получить код", self.send_email)

    def _email_code(self, box, who):
        self._title(box, "Коды из писем",
                    f"Сначала код с новой почты {self.new_email}. Если письмо пришло и на "
                    "старую, введи и его.")
        for caption in ("С НОВОЙ ПОЧТЫ", "СО СТАРОЙ, ЕСЛИ ПРИШЁЛ"):
            box.addWidget(label(caption, "day"))
            codes = CodeBoxes()
            box.addWidget(codes, 0, Qt.AlignLeft)
            self.codes.append(codes)
        self._finish_row(box, "Подтвердить", self.confirm_email)

    def _pass(self, box, who):
        self._title(box, "Новый пароль", f"Код отправили на {who.get('email')}.")
        codes = CodeBoxes()
        box.addWidget(codes, 0, Qt.AlignLeft)
        self.codes.append(codes)
        self._field(box, "pass", f"не меньше {PASSWORD} знаков", True)
        self._finish_row(box, "Сменить пароль", self.confirm_password)

    def _delete(self, box, who):
        self._title(box, "Удалить аккаунт",
                    "Имя, почта и аватарка сотрутся с сервера насовсем. Файлы на компьютере "
                    "останутся. Для подтверждения введи пароль.")
        self._field(box, "pass", "пароль", True).returnPressed.connect(self.delete)
        self._finish_row(box, "Удалить навсегда", self.delete)

    # --- действия ----------------------------------------------------------
    def go(self, flow, message=""):
        self.flow, self.message = flow, message
        self.build()

    def say(self, text):
        self.message = text
        self.state.setText(text)

    def run(self, work, done):
        """work() в фоне; done() только если получилось, иначе показываем причину."""
        if self.busy:
            return
        self.busy = True
        if self.card is not None:
            self.card.waiting(True)
        self.say("Секунду…")

        def finish(value, error):
            self.busy = False
            if self.card is not None:
                self.card.waiting(False)
            if error and error.code == "signed_out":
                self.refresh()
                return self.left.emit()
            if error:
                return self.say(str(error))
            self.say("")
            done(value)

        later.run(self, work, finish)

    def pick(self):
        path, _ = QFileDialog.getOpenFileName(self.window(), "Фото для аватарки", "",
                                              "Картинки (*.jpg *.jpeg *.png *.webp *.bmp)")
        if not path:
            return
        image = load(path)
        if image.isNull():
            return self.say("Эту картинку открыть не получилось.")
        veil = CropVeil(self.window(), image)
        veil.done.connect(lambda data: data and self.picture(data))

    def picture(self, data):
        self.run(lambda: session.set_avatar(data),
                 lambda _: self.go("", "Фото обновлено." if data else "Фото удалено."))

    def save_name(self):
        name = self.fields["name"].text().strip()
        if not name:
            return self.say("Имя не может быть пустым.")
        self.run(lambda: session.set_name(name), lambda _: self.go("", "Имя сохранено."))

    new_email = ""

    def send_email(self):
        email = self.fields["email"].text().strip()
        if not EMAIL.match(email):
            return self.say("Это не похоже на почту.")
        self.new_email = email
        self.run(lambda: api.update(session.token(), email=email),
                 lambda _: self.go("email_code"))

    def confirm_email(self):
        old = session.who().get("email")
        pairs = [(email, boxes.code) for email, boxes in zip((self.new_email, old), self.codes)
                 if len(boxes.code) == 6]
        if not pairs:
            return self.say("Введи код из письма.")

        def work():
            for email, code in pairs:
                answer = api.verify("email_change", email, code)
                if answer:
                    session.keep(answer)
            session.sync()

        def done(_):
            changed = session.who().get("email", "").lower() == self.new_email.lower()
            self.go("" if changed else "email_code",
                    "Почта изменена." if changed else "Нужен ещё код со второй почты.")

        self.run(work, done)

    def start_password(self):
        email = session.who().get("email")
        self.run(lambda: api.recover(email), lambda _: self.go("pass"))

    verified = None  # код принят: повторно сервер его не примет

    def confirm_password(self):
        code, password = self.codes[0].code, self.fields["pass"].text()
        if len(code) < 6 and not self.verified:
            return self.say("Нужны все 6 цифр кода.")
        if len(password) < PASSWORD:
            return self.say(f"Пароль короче {PASSWORD} знаков.")
        email = session.who().get("email")

        def work():
            self.verified = self.verified or api.verify("recovery", email, code)
            api.update(self.verified["access_token"], password=password)
            session.keep(self.verified)

        def done(_):
            self.verified = None
            self.go("", "Пароль изменён.")

        self.run(work, done)

    def sign_out(self):
        def done(_):
            self.refresh()
            self.left.emit()

        self.run(session.sign_out, done)

    def delete(self):
        password = self.fields["pass"].text()
        if not password:
            return self.say("Введи пароль.")

        def done(_):
            self.refresh()
            self.left.emit()

        self.run(lambda: session.delete(password), done)
