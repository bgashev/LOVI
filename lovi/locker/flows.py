"""Разговоры с человеком поверх страницы: первый PIN и код восстановления, забытый PIN, настройки."""
from pathlib import Path

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPen
from PySide6.QtWidgets import QApplication, QCheckBox, QFileDialog, QLineEdit, QVBoxLayout, QWidget

from ..lock import core as lovi_lock
from ..studio import text
from ..toolparts import painter
from ..widgets import T, button
from . import guard, keys
from .parts import Lock, Option, PinCard, Sheet
from .vault import Refused


class Code(QWidget):
    """Код восстановления: шесть четвёрок в клетках."""

    def __init__(self, code):
        super().__init__()
        self.parts = code.split("-")
        self.setFixedSize(312, 92)

    def paintEvent(self, _):
        p = painter(self)
        for i, part in enumerate(self.parts):
            box = QRectF((i % 3) * 106, (i // 3) * 48, 100, 42)
            p.setPen(QPen(QColor(T["line"]), 1))
            p.setBrush(QColor(T["soft"]))
            p.drawRoundedRect(box, 13, 13)
            text(p, box, part, 17, T["fg"], 800, True)


def setup(page, done, cancelled=lambda: None):
    """Первый PIN, затем код восстановления. Ключи пишутся только после «Сохранил»."""
    vault = page.vault
    lovi = lovi_lock.enabled()
    sheet = Sheet(page, 360)
    state = {"first": None}

    def check(pin):
        if lovi:
            if not lovi_lock.check(pin):
                wait = lovi_lock.wait_left()
                raise keys.Wait(wait) if wait else Refused("Это не PIN-код LOVI")
            return pin
        if not keys.good_pin(pin):
            raise Refused("От 4 до 8 цифр")
        if state["first"] is None:
            state["first"] = pin
            card.pad.clear()
            card.title.setText("Ещё раз тот же PIN")
            card.say("Чтобы не ошибиться в цифрах")
            return None
        if pin != state["first"]:
            state["first"] = None
            card.title.setText("Придумай PIN для Locker")
            raise Refused("Не совпало: набери заново")
        return pin

    def got(pin):
        try:
            code, private, data = vault.keys.make(pin)
        except Refused as error:
            page.say(str(error))
            return
        state["pin_done"] = True
        show_code(page, code, lambda: (vault.keys.write(data), done(private, pin, code)), cancelled)

    title = "PIN-код от LOVI" if lovi else "Придумай PIN для Locker"
    words = "Locker будет открываться им же" if lovi else "От 4 до 8 цифр, потом галочка. Надёжнее шесть и больше"
    card = PinCard(sheet, title, words, check, got)

    def entered(pin, original=card.enter):
        # первый из двух наборов не закрывает карточку
        if not lovi and state["first"] is None:
            try:
                check(pin)
            except Refused as error:
                card.pad.refuse()
                card.say(str(error), True)
            return
        original(pin)

    card.pad.done.disconnect()
    card.pad.done.connect(entered)
    sheet.closed.connect(lambda: state.get("pin_done") or cancelled())
    sheet.open()
    card.pad.setFocus()


def show_code(page, code, saved, cancelled=lambda: None):
    sheet = Sheet(page, 372, keep=True)
    sheet.label("Код восстановления", 18, weight=800)
    sheet.label("Забудешь PIN — откроешь этим кодом. Он открывает запертые файлы даже после переустановки Windows. "
                "Потеряешь и PIN, и код — вернуть файлы не сможет никто, и я тоже.", 12, "mu")
    sheet.add(Code(code))
    told = sheet.label("Запиши на бумагу или сохрани не на этом компьютере", 11, "mu")

    def copy():
        QApplication.clipboard().setText(code)
        told.setText("Скопирован. Вставь в надёжное место и очисти буфер")

    def save():
        path, _ = QFileDialog.getSaveFileName(page.window(), "Куда сохранить код",
                                              str(Path.home() / "LOVI Locker — код восстановления.txt"), "Текст (*.txt)")
        if path:
            try:
                Path(path).write_text(f"LOVI Locker, код восстановления:\n{code}\n", encoding="utf-8")
                told.setText("Сохранён. Лучше перенеси файл на флешку или телефон")
            except OSError:
                told.setText("Сюда записать не получилось")

    sheet.buttons(("Скопировать", "soft", copy), ("В файл", "soft", save))
    sure = QCheckBox("Я сохранил код")
    sure.setStyleSheet(f"QCheckBox {{ color: {T['fg']}; font-size: 13px; font-weight: 700; spacing: 8px; }}")
    sheet.add(sure)

    def go():
        sheet.close_()
        saved()

    def postpone():
        sheet.close_()
        cancelled()

    later, ready = sheet.buttons(("Позже", "soft", postpone), ("Готово", "go", go))
    ready.setEnabled(False)
    sure.toggled.connect(ready.setEnabled)
    sheet.open()


def ask_code(page, title, words, check, done, new_pin=False):
    """check(code) или check(code, pin) → ответ или Refused."""
    sheet = Sheet(page, 372)
    sheet.add(Lock(56))
    sheet.label(title, 17, weight=800)
    note = sheet.label(words, 12, "mu")
    code = QLineEdit()
    code.setPlaceholderText("XXXX-XXXX-XXXX-XXXX-XXXX-XXXX")
    code.setAlignment(Qt.AlignCenter)
    sheet.add(code, center=False)
    pin = None
    if new_pin:
        pin = QLineEdit()
        pin.setPlaceholderText("Новый PIN: от 4 до 8 цифр")
        pin.setEchoMode(QLineEdit.Password)
        pin.setMaxLength(8)
        pin.setAlignment(Qt.AlignCenter)
        sheet.add(pin, center=False)

    def go():
        try:
            value = check(code.text(), pin.text()) if pin else check(code.text())
        except Refused as error:
            note.setText(str(error))
            note.setStyleSheet(f"color: {T['bad']}; font-size: 12px; font-weight: 600; background: transparent;")
            sheet.place()
            return
        sheet.close_()
        done(value)

    code.returnPressed.connect(go)
    sheet.buttons(("Отмена", "soft", sheet.close_), ("Открыть", "go", go))
    sheet.open()
    code.setFocus()


def ask_pin(page, title, words, check, done, face=None, forgot=None, icon=None):
    sheet = Sheet(page, 340)
    card = PinCard(sheet, title, words, check, done, face=face, host=page.box.host, forgot=forgot, icon=icon)
    sheet.open()
    card.pad.setFocus()
    return card


def settings(page):
    vault = page.vault
    sheet = Sheet(page, 380)
    sheet.add(Lock(56))
    sheet.label("Настройки Locker", 17, weight=800)
    sheet.layout_.addWidget(Option("clock", "Открытое запирается само",
                                   "И когда закрываешь LOVI или блокируешь экран"))
    from ..showcase import GlassSegmented
    now = page.minutes()
    pick = GlassSegmented((("5", "5 мин"), ("10", "10 мин"), ("30", "30 мин"), ("60", "1 час")),
                          str(now) if str(now) in ("5", "10", "30", "60") else "10", 76, 32)
    pick.changed.connect(lambda key: page.set_minutes(int(key)))
    sheet.add(pick)

    def face():
        sheet.close_()
        if vault.keys.face:
            vault.keys.set_face(None)
            if guard.installed():
                _ask_guard_face(page, "")
            page.say("Вход по лицу в Locker выключен")
            return
        if not lovi_lock.face()[0]:
            page.say("Сначала запиши лицо: Настройки LOVI → Блокировка")
            return

        def enable(pin):
            private = vault.keys.open_pin(pin)
            import secrets
            token = secrets.token_hex(32)
            if guard.installed():
                guard.ask("face", pin=pin, new=token)
            vault.keys.set_face(private, token)
            return True

        ask_pin(page, "Открывать лицом", "Подтверди PIN-кодом Locker", enable,
                lambda _: page.say("Теперь Locker открывается и лицом"))

    def change():
        sheet.close_()
        old = {}

        def first(pin):
            vault.keys.open_pin(pin)
            old["pin"] = pin
            return True

        def fresh(_):
            def apply(pin):
                if not keys.good_pin(pin):
                    raise Refused("От 4 до 8 цифр")
                if guard.installed():
                    guard.ask("set", pin=old["pin"], new=pin)
                vault.keys.change_pin(old["pin"], pin)
                return True
            ask_pin(page, "Новый PIN", "От 4 до 8 цифр, потом галочка", apply, lambda _: page.say("PIN сменён"))

        ask_pin(page, "Старый PIN", "Сначала прежний", first, fresh)

    def open_box():
        sheet.close_()
        page.browse()

    def drop_guard():
        sheet.close_()

        def remove(pin):
            vault.keys.open_pin(pin)
            guard.uninstall(pin=pin)
            return True

        ask_pin(page, "Убрать защиту программ", "Все замки с программ снимутся, служба удалится", remove,
                lambda _: (page.say("Защита программ убрана"), page.reload()))

    rows = QVBoxLayout()
    rows.setSpacing(2)
    rows.addWidget(Option("face", "Открывать лицом", "Удобно, но слабее PIN: у обычной камеры нет настоящей глубины",
                          face, on=bool(vault.keys.face)))
    rows.addWidget(Option("pin", "Сменить PIN", "Сначала спрошу прежний", change))
    rows.addWidget(Option("search", "Найти .lovilock", "Вернуть в список запертый файл или папку", open_box))
    if guard.installed():
        rows.addWidget(Option("shield", "Убрать службу", "Снимет замки со всех программ", drop_guard))
    sheet.layout_.addSpacing(4)
    sheet.layout_.addLayout(rows)
    sheet.buttons(("Готово", "go", sheet.close_))
    sheet.open()


def _ask_guard_face(page, token):
    ask_pin(page, "Подтверди PIN", "Чтобы служба замка забыла лицо",
            lambda pin: guard.ask("face", pin=pin, new=token), lambda _: None)


def forgot(page, done):
    """Забытый PIN: код восстановления ставит новый (и в службе замка на программы тоже)."""
    def check(code, pin):
        if not keys.good_pin(pin):
            raise Refused("Новый PIN — от 4 до 8 цифр")
        private = page.vault.keys.reset_pin(code, pin)
        if guard.installed():
            guard.ask("set", code=code, new=pin)
        return private

    ask_code(page, "Забыл PIN", "Введи код восстановления и придумай новый PIN", check, done, new_pin=True)
