"""Раздел настроек «Блокировка»: PIN-код, Lovi Face ID и когда запираться."""
import sys

from PySide6.QtCore import QEasingCurve, QEvent, QObject, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .. import prefs, typeface, voiceparts
from ..account.parts import Go, Soft
from ..studio import face as letters
from ..studio import text
from ..toolparts import painter
from ..widgets import T, animate, label, reduced_motion, window_shape
from . import core, intruders
from .pad import PinPad

HONEST = ("Face ID проверяет моргание, действия и не экран ли перед камерой. Это не гарантия: обычную камеру "
          "умелая подделка обмануть может. Если это важно, открывай PIN-кодом.")


class Section(QObject):
    """Карточки раздела и всё, что по ним происходит."""
    changed = Signal()

    def __init__(self, window, page):
        super().__init__(window)
        self.window_ = window
        self.ritual = self.faceid = self.eye = self.log = None
        tone = prefs.kit.TONES["lock"]

        self.pin_card = prefs.Card("lock", "PIN-код", "Выключен", tone)
        self.set_btn = Soft("lock", "Задать PIN-код", self.create)
        self.change_btn = Soft("edit", "Сменить", self.change)
        self.off_btn = Soft("power", "Выключить", self.switch_off)
        self.pin_card.add(prefs.Row("lock", "Замок на LOVI", "Спрашивать PIN при запуске",
                                    self.set_btn, self.change_btn, self.off_btn, top=False))
        self.code_btn = Soft("again", "Новый код", self.renew)
        self.code_row = prefs.Row("key", "Код восстановления", "Если забудешь PIN", self.code_btn)
        self.pin_card.add(self.code_row)
        self.now_btn = Soft("lock", "Заблокировать", self.lock_now)
        self.now_row = prefs.Row("shield", "Закрыть сейчас", f"Или {'⌘L' if sys.platform == 'darwin' else 'Ctrl+L'} из любого места в LOVI", self.now_btn)
        self.pin_card.add(self.now_row)
        self.message = label("", "muted")
        self.message.setWordWrap(True)
        self.message.hide()
        self.pin_card.add(self.message)
        page.addWidget(self.pin_card)

        self.face_card = prefs.Card("face", "Lovi Face ID", "Открывать по лицу", tone)
        self.enroll_btn = Soft("face", "Запомнить меня", self.enroll)
        self.forget_btn = Soft("trash", "Забыть", self.forget)
        self.face_row = prefs.Row("face", "Твоё лицо", "Хранятся только числа, без снимков", top=False)
        self.face_card.gap(8)                    # под шапкой нужен воздух
        self.face_card.add(self.face_row)
        buttons = QHBoxLayout()                  # две короткие кнопки в один ряд, ровно под подписью
        # где начинается подпись строки: значок и отступ после него
        buttons.setContentsMargins(self.face_row.layout().itemAt(0).widget().sizeHint().width()
                                   + self.face_row.layout().spacing(), 2, 0, 14)
        buttons.setSpacing(8)
        for button in (self.enroll_btn, self.forget_btn):
            buttons.addWidget(button)
        buttons.addStretch()
        holder = QWidget()
        holder.setLayout(buttons)
        self.face_card.add(holder)
        honest = QLabel(HONEST)
        honest.setObjectName("muted")
        honest.setWordWrap(True)
        self.strict_switch = prefs.SwitchRow("shield", "Строгая проверка", "Моргнуть и два действия наугад",
                                             core.option("strict"))
        self.learn_switch = prefs.SwitchRow("brain", "Учиться на мне", "После PIN запоминает новый вид",
                                            core.option("learn"))
        self.snap_switch = prefs.SwitchRow("cam", "Снимать чужих", "Фото, когда лицо не пустило",
                                           core.option("snapshots"))
        for switch, name in ((self.strict_switch, "strict"), (self.learn_switch, "learn"), (self.snap_switch, "snapshots")):
            switch.toggled.connect(lambda on, name=name: core.set_option(name, on))
            self.face_card.add(switch)
        self.snap_switch.toggled.connect(lambda _on: self.refresh())
        self.log_btn = Soft("eye", "Показать", self.show_log)
        self.log_row = prefs.Row("clock", "Кто пытался войти", "Снимки только на этом компьютере", self.log_btn)
        self.face_card.add(self.log_row)
        self.face_card.gap(4)
        self.face_card.add(honest)
        self.face_card.gap(10)
        page.addWidget(self.face_card)

        self.when_card = prefs.Card("clock", "Когда закрывать", "При запуске — всегда", tone)
        self.tray_switch = prefs.SwitchRow("tray", "Когда прячу в трей", "Крестик прячет окно и запирает",
                                           core.option("tray"), top=False)
        self.tray_switch.toggled.connect(lambda on: core.set_option("tray", on))
        self.when_card.add(self.tray_switch)
        self.system_switch = prefs.SwitchRow("power", "Вместе с компьютером",
                                             "После Win+L и сна" if sys.platform == "win32" else "После сна", core.option("system"))
        self.system_switch.toggled.connect(lambda on: core.set_option("system", on))
        self.when_card.add(self.system_switch)
        self.idle = voiceparts.Segments([("0", "Нет"), ("1", "1 мин"), ("5", "5 мин"), ("15", "15 мин")],
                                        str(core.option("idle")), 62, 34)
        self.idle.changed.connect(lambda value: core.set_option("idle", int(value)))
        self.when_card.add(prefs.Row("clock", "Без мыши и клавиш", None, self.idle))
        page.addWidget(self.when_card)
        self.signin = None
        if sys.platform == "win32":
            from ..signin import prefs as signin_prefs
            self.signin = signin_prefs.Section(window, page, tone, self)
        self.refresh()

    # --- что показать ---
    def status(self):
        if not core.enabled():
            return "Выключена"
        return "Лицо и PIN" if core.face()[0] else "PIN-код"

    def refresh(self):
        on, known = core.enabled(), bool(core.face()[0])
        self.pin_card.set_note("Включён" if on else "Выключен")
        self.set_btn.setVisible(not on)
        for widget in (self.change_btn, self.off_btn, self.code_row, self.now_row):
            widget.setVisible(on)
        self.when_card.setVisible(on)
        self.face_card.set_note("Открывать по лицу" if known else "Сначала задай PIN-код" if not on else "Лицо не записано")
        self.enroll_btn.setEnabled(on)
        self.enroll_btn.say("Записать заново" if known else "Запомнить меня")
        self.forget_btn.setVisible(known)
        for switch, name in ((self.strict_switch, "strict"), (self.learn_switch, "learn"), (self.snap_switch, "snapshots")):
            switch.setVisible(known)
            switch.blockSignals(True)
            switch.setChecked(core.option(name))
            switch.t = float(core.option(name))
            switch.blockSignals(False)
            switch.update()
        self.log_row.setVisible(on and (core.option("snapshots") or intruders.count() > 0))
        if on:
            self.tray_switch.blockSignals(True)
            self.tray_switch.setChecked(core.option("tray"))
            self.tray_switch.t = float(core.option("tray"))
            self.tray_switch.blockSignals(False)
            self.tray_switch.update()
            self.system_switch.blockSignals(True)
            self.system_switch.setChecked(core.option("system"))
            self.system_switch.t = float(core.option("system"))
            self.system_switch.blockSignals(False)
            self.system_switch.update()
            self.idle.index = self.idle.keys.index(str(core.option("idle")))      # без сигнала: уже сохранено
            self.idle.pos_ = float(self.idle.index)
            self.idle._mark()
            self.idle.update()
        self.changed.emit()

    def say(self, words):
        self.message.setText(words)
        self.message.setVisible(bool(words))

    # --- действия ---
    def show_log(self):
        # снимки показываем только после PIN: за открытой программой может сидеть кто угодно
        self.ask(Ritual(self.window_.sheet, "verify", self._log, "Чтобы посмотреть снимки"))

    def _log(self):
        from .intrudersview import Log
        sheet = self.window_.sheet
        self.log = Log(sheet, self._log_closed)
        self.log.setGeometry(sheet.rect())
        sheet.installEventFilter(self)
        self.log.show()
        self.log.raise_()
        self.log.setFocus()

    def _log_closed(self):
        widget, self.log = self.log, None
        if widget is not None:
            widget.hide()
            widget.deleteLater()
        self.window_.sheet.removeEventFilter(self)
        self.window_.sheet.setFocus()
        self.refresh()

    def ask(self, ritual):
        if self.ritual is not None:
            return
        self.say("")
        self.ritual = ritual
        ritual.closed.connect(self._closed)
        ritual.open()

    def _closed(self):
        self.ritual = None
        self.refresh()

    def create(self):
        self.ask(Ritual(self.window_.sheet, "create"))

    def change(self):
        self.ask(Ritual(self.window_.sheet, "change"))

    def switch_off(self):
        def off():
            core.remove()
            self.say("Замок выключен, лицо забыто.")
        self.ask(Ritual(self.window_.sheet, "verify", off, "Чтобы выключить замок"))

    def renew(self):
        self.ask(Ritual(self.window_.sheet, "renew"))

    def lock_now(self):
        self.window_.sheet.set_open(False)
        self.window_.guard.lock()

    def forget(self):
        def gone():
            core.forget_face()
            self.say("Лицо забыто, открываю только по PIN.")
        self.ask(Ritual(self.window_.sheet, "verify", gone, "Чтобы забыть лицо"))

    def enroll(self):
        # без PIN лицо не записать: иначе любой за открытой программой добавит своё
        self.ask(Ritual(self.window_.sheet, "verify", self._record, "Чтобы записать лицо"))

    def _record(self):
        if self.faceid is not None:
            return
        from ..visor.faceid import FaceID
        from . import camera
        sheet = self.window_.sheet
        self.eye = camera.Eye(self.window_, self)
        self.eye.seen.connect(self._seen)
        self.faceid = FaceID(sheet, self.eye, self._recorded)
        self.faceid.setGeometry(sheet.rect())
        sheet.installEventFilter(self)
        self.faceid.show()
        self.faceid.raise_()
        self.faceid.setFocus()

    def _seen(self, shot):
        if shot.get("enrolled") and self.eye is not None and self.eye.on:
            core.set_face(shot["enrolled"], shot.get("views") or [])

    def _recorded(self):
        widget, self.faceid = self.faceid, None
        eye, self.eye = self.eye, None
        self.window_.sheet.removeEventFilter(self)
        if eye is not None:
            eye.stop()
            eye.deleteLater()
        if widget is not None:
            widget.hide()
            widget.deleteLater()
        self.window_.sheet.setFocus()
        self.refresh()

    def cancel(self):
        """Настройки закрылись или программа заперлась: камеру и окошки убираем."""
        if self.signin is not None:
            self.signin.cancel()
        if self.log is not None:
            self.log.quit()
        if self.faceid is not None:
            self.faceid.quit()
        if self.ritual is not None:
            self.ritual.close_()

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Resize and (self.faceid or self.log):
            (self.faceid or self.log).setGeometry(watched.rect())
        elif event.type() == QEvent.Hide and watched is self.window_.sheet:
            self.cancel()
        return False


class Ritual(QWidget):
    """Карточка поверх настроек: проверить PIN, придумать новый дважды, показать код восстановления."""
    closed = Signal()
    W = 360

    def __init__(self, host, kind, then=None, why=""):
        super().__init__(host)
        self.kind, self.then, self.why = kind, then, why
        self.first = ""
        self.code = ""
        self.words, self.bad = "", False
        self.t = 0.0
        self.pad = self.copy = self.ready = None
        self.cancel = Soft("x", "Отмена", self.close_)
        self.cancel.setParent(self)
        self.setFocusPolicy(Qt.StrongFocus)
        host.installEventFilter(self)
        self.hide()

    def open(self):
        self.setGeometry(self.parent().rect())
        self.show()
        self.raise_()
        if self.kind == "create":
            self.step("new")
        else:
            self.step("current")
        if reduced_motion():
            self.t = 1.0
        else:
            animate(self, 0.0, 1.0, 240, self._fade, QEasingCurve.OutCubic)
        self.arrange()

    def _fade(self, value):
        self.t = value
        self.arrange()
        self.update()

    def step(self, name):
        self.name = name
        if self.pad is not None:
            self.pad.hide()
            self.pad.deleteLater()
        length = {"current": core.length(), "repeat": len(self.first)}.get(name, 0)
        self.pad = PinPad(length, self)
        self.pad.done.connect(self.entered)
        self.pad.show()
        self.pad.setFocus()
        if name == "current" and core.wait_left():
            self.wait()
        self.arrange()
        self.update()

    def title(self):
        if self.name == "current":
            return "Текущий PIN-код" if self.kind == "change" else "Введи PIN-код"
        if self.name == "code":
            return "Код восстановления"
        return "Повтори PIN-код" if self.name == "repeat" else "Придумай PIN-код"

    def note(self):
        if self.words:
            return self.words
        if self.name == "current":
            return self.why or "Чтобы продолжить"
        if self.name == "new":
            return "От 4 до 8 цифр, потом галочка"
        if self.name == "repeat":
            return "Ещё раз, чтобы не ошибиться"
        return "Запиши и спрячь: показываю один раз"

    def say(self, words, bad=True):
        self.words, self.bad = words, bad
        self.update()

    def wait(self):
        self.pad.lock(True)
        left = core.wait_left()
        if not left:
            self.pad.lock(False)
            return self.say("")
        self.say(f"Слишком много ошибок. Подожди {left} с")
        from PySide6.QtCore import QTimer
        QTimer.singleShot(1000, self, lambda: self.name == "current" and self.wait())

    def entered(self, pin):
        if self.name == "current":
            if not core.check(pin):
                self.pad.refuse()
                if core.wait_left():
                    return self.wait()
                return self.say("Неверный PIN-код")
            self.pad.accept()
            self.say("")
            if self.kind == "change":
                return self.later(lambda: self.step("new"))
            if self.kind == "renew":
                self.code = core.renew_code()
                return self.later(self.show_code)
            then = self.then

            def go():
                self.close_()
                then()
            return self.later(go)
        if self.name == "new":
            self.first = pin
            self.pad.accept()
            self.say("")
            return self.later(lambda: self.step("repeat"))
        if pin != self.first:
            self.pad.refuse()
            self.say("Не совпало, придумай заново")
            return self.later(lambda: self.step("new"), 480)
        self.pad.accept()
        if self.kind == "change":
            core.change(pin)
            return self.later(self.close_)
        self.code = core.create(pin, self.mail())
        self.later(self.show_code)

    def mail(self):
        from ..account import session
        return str(session.who().get("email") or "")

    def later(self, work, wait=260):
        from PySide6.QtCore import QTimer
        QTimer.singleShot(wait, self, work)

    def show_code(self):
        self.name, self.words = "code", ""
        self.pad.hide()
        self.cancel.hide()
        self.copy = Soft("paste", "Скопировать", self.copied)
        self.copy.setParent(self)
        self.copy.show()
        self.ready = Go("Записал, готово", self.close_)
        self.ready.setParent(self)
        self.ready.setFixedSize(220, 46)
        self.ready.show()
        self.setFocus()
        self.arrange()
        self.update()

    def copied(self):
        QGuiApplication.clipboard().setText(self.code)
        self.copy.say("Скопировано")
        self.arrange()

    def close_(self):
        self.parent().removeEventFilter(self)
        self.hide()
        self.deleteLater()
        self.closed.emit()

    def card(self):
        high = 344 if getattr(self, "name", "") == "code" else 504
        return QRectF((self.width() - self.W) / 2, (self.height() - high) / 2 + (1 - self.t) * 14, self.W, high)

    def arrange(self):
        c = self.card()
        if self.name == "code":
            self.copy.move(int(c.center().x() - self.copy.width() / 2), int(c.top() + 190))
            self.ready.move(int(c.center().x() - self.ready.width() / 2), int(c.bottom() - 70))
            return
        if self.pad is not None:
            self.pad.move(int(c.center().x() - self.pad.width() / 2), int(c.top() + 92))
        self.cancel.move(int(c.center().x() - self.cancel.width() / 2), int(c.bottom() - 58))

    def paintEvent(self, _):
        p = painter(self)
        p.setOpacity(self.t)
        p.fillPath(window_shape(self.rect()), QColor(20, 16, 12, 130))
        c = self.card()
        p.setPen(Qt.NoPen)
        for grow in range(16, 0, -1):
            p.setBrush(QColor(0, 0, 0, 1 + (16 - grow) // 5))
            p.drawRoundedRect(c.adjusted(-grow, -grow + 6, grow, grow + 6), 28 + grow, 28 + grow)
        p.setBrush(QColor(T["card"]))
        p.setPen(QPen(QColor(T["line"]), 1.3))
        p.drawRoundedRect(c, 28, 28)
        text(p, QRectF(c.left(), c.top() + 26, self.W, 28), self.title(), 20, None, 800, True)
        text(p, QRectF(c.left() + 10, c.top() + 58, self.W - 20, 18), self.note(), 12,
             T["bad" if self.bad and self.words else "mu"], 600)
        if self.name == "code":
            box = QRectF(c.left() + 30, c.top() + 98, self.W - 60, 72)
            p.setPen(Qt.NoPen)
            p.setBrush(voiceparts.cool())
            p.drawRoundedRect(box, 20, 20)
            p.setFont(typeface.display(24))
            p.setPen(QColor(T["fg"]))
            p.drawText(box, Qt.AlignCenter, self.code)
            p.setFont(letters(12, 600))
            p.setPen(QColor(T["mu"]))
            p.drawText(QRectF(c.left() + 30, c.top() + 234, self.W - 60, 36), Qt.AlignHCenter | Qt.TextWordWrap,
                       "Ещё PIN можно сбросить паролем своего LOVI ID." if core.account() else
                       "Без LOVI ID это единственный способ сбросить PIN.")

    def mousePressEvent(self, event):
        event.accept()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            if self.name != "code":        # код показывается один раз: случайным Esc не закрыть
                self.close_()
        elif self.pad is not None and self.pad.isVisible():
            self.pad.keyPressEvent(event)
        event.accept()

    def event(self, event):
        if event.type() == QEvent.ShortcutOverride:
            event.accept()
            return True
        return super().event(event)

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Resize and watched is self.parent():
            self.setGeometry(watched.rect())
            self.arrange()
        return False
