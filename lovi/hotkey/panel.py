"""Боковые части HotKey: список сценариев слева, настройки узла справа и витрина шагов."""
import os
import re

from PySide6.QtCore import QEasingCurve, QEvent, QObject, QPoint, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QKeySequence, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QFileDialog, QFrame, QLabel, QLineEdit, QPlainTextEdit, QScrollArea, QVBoxLayout, QWidget

from ..dictate import keys
from ..smart import halt
from ..studio import drop_menu, face, text
from ..voiceparts import Marked, cool
from ..widgets import Knobs, T, animate, reduced_motion
from . import admin, art, choices, programs, ready, steps as nodes, system
from .board import blend
from .hud import tinted

LEFT = Qt.AlignLeft | Qt.AlignVCenter

def glass_switch(*args, **kwargs):
    """Переключатель из настроек. Берём, только когда рисуем: настройки тянут за собой пол-программы, а доку без LOVI нужна отсюда лишь мерка."""
    from ..prefs.kit import glass_switch as draw
    draw(*args, **kwargs)


def scroller(inner, parent):
    area = QScrollArea(parent)
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    area.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
    area.setWidget(inner)
    inner.installEventFilter(Fit(area))
    return area


class Fit(QObject):
    """Сверяет прокрутку с высотой содержимого. Qt иногда пропускает рост, случившийся прямо во время
    раскладки (первый показ вкладки): низ обрезан, а прокрутить нельзя."""

    def __init__(self, area):
        super().__init__(area)
        self.area = area

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Resize, QEvent.Show, QEvent.LayoutRequest):
            QTimer.singleShot(0, self, self.check)
        return False

    def check(self):
        inner, port, bar = self.area.widget(), self.area.viewport(), self.area.verticalScrollBar()
        if inner is None or not inner.isVisible():
            return
        high = max(inner.minimumHeight(), inner.minimumSizeHint().height(), port.height())
        if inner.height() != high:
            inner.resize(inner.width(), high)
        if bar.maximum() != high - port.height():
            bar.setRange(0, high - port.height())
            bar.setPageStep(port.height())


class Flat(QAbstractButton):
    """Кнопка-капсула: главная — цветом программы, обычная — на подложке. Можно только значок."""

    def __init__(self, words="", icon="", main=False, slot=None, high=38):
        super().__init__()
        self.icon_name, self.main = icon, main
        self.setText(words)
        self.setAccessibleName(words)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setFixedHeight(high)
        self.setAttribute(Qt.WA_Hover)
        self.setFixedWidth(self.needs(words) if words else high)
        if slot:
            self.clicked.connect(lambda _=False: slot())

    def needs(self, words):
        """Какая ширина нужна этим словам."""
        from PySide6.QtGui import QFontMetricsF
        return round(QFontMetricsF(face(13, 700)).horizontalAdvance(words) + (50 if self.icon_name else 34))

    def setText(self, words):
        """Новые слова: кнопка меняет ширину вслед за ними, если ширину ей не задали отдельно."""
        own = bool(self.text()) and self.width() == self.minimumWidth() == self.maximumWidth() == self.needs(self.text())
        super().setText(words)
        if own and words:
            self.setFixedWidth(self.needs(words))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        box, hot = QRectF(self.rect()), self.underMouse() or self.hasFocus()
        if not self.isEnabled():
            p.setOpacity(.4)
        p.setPen(Qt.NoPen)
        p.setBrush(blend(T["ac"], T["fg"], .12 if hot else 0) if self.main else blend(cool(), T["fg"], .08 if hot else 0))
        p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        ink = QColor("#FFFFFF") if self.main else QColor(T["fg"])
        if self.icon_name:
            side = 18
            x = 15 if self.text() else (box.width() - side) / 2
            art.sign(p, self.icon_name, QRectF(x, (box.height() - side) / 2, side, side), ink)
        if self.text():
            text(p, box.adjusted(37 if self.icon_name else 0, 0, -14 if self.icon_name else 0, 0), self.text(), 13, ink, 700)


class Fresh(Flat):
    """«Новый сценарий»: главным цветом, плюс поворачивается под мышью, а изредка по кнопке пробегает блик."""
    REST = 9000

    def __init__(self, words, icon, slot, high):
        super().__init__(words, icon, True, slot, high)
        self.setFixedWidth(round(QFontMetricsF(face(13.5, 700)).horizontalAdvance(words)) + 66)
        self.spin, self.shine, self.anim, self.wave = 0.0, 0.0, None, None
        self.clock = QTimer(self)
        self.clock.setInterval(self.REST)
        self.clock.timeout.connect(self.glint)

    def showEvent(self, _):
        self.clock.start()
        QTimer.singleShot(700, self, self.glint)

    def hideEvent(self, _):
        self.clock.stop()

    def glint(self):
        if not self.isVisible() or not self.isActiveWindow() or reduced_motion():
            return
        halt(self.wave)
        self.wave = animate(self, 0.0, 1.0, 1100, self.run, QEasingCurve.InOutSine)

    def run(self, value):
        self.shine = value
        self.update()

    def turn(self, value):
        self.spin = value
        self.update()

    def enterEvent(self, event):
        super().enterEvent(event)
        halt(self.anim)
        self.anim = animate(self, self.spin, 1.0, 320, self.turn, QEasingCurve.OutBack)

    def leaveEvent(self, event):
        super().leaveEvent(event)
        halt(self.anim)
        self.anim = animate(self, self.spin, 0.0, 220, self.turn, QEasingCurve.OutCubic)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        box = QRectF(self.rect())
        shape = QPainterPath()
        shape.addRoundedRect(box, box.height() / 2, box.height() / 2)
        p.fillPath(shape, blend(T["ac"], T["fg"], .12 * max(0.0, min(1.0, self.spin))))
        if 0 < self.shine < 1:
            x = -60 + (box.width() + 120) * self.shine
            band = QLinearGradient(x - 46, 0, x + 46, 34)
            for at, a in ((0, 0), (.5, .42), (1, 0)):
                band.setColorAt(at, QColor(255, 255, 255, round(255 * a)))
            p.fillPath(shape, band)
        ink = QColor(T["on"])
        p.save()
        p.translate(26, box.center().y())
        p.rotate(90 * self.spin)
        art.sign(p, self.icon_name, QRectF(-9.5, -9.5, 19, 19), ink, 2.3)
        p.restore()
        text(p, box.adjusted(42, 0, -14, 0), self.text(), 13.5, ink, 700)


class Flip(QAbstractButton):
    """Тумблер с подписью."""

    def __init__(self, words, on, slot):
        super().__init__()
        self.t = float(on)
        self.setText(words)
        self.setAccessibleName(words)
        self.setCheckable(True)
        self.setChecked(on)
        self.setFixedHeight(34)
        self.setCursor(Qt.PointingHandCursor)
        self.run = None
        self.toggled.connect(lambda value: (self.glide(self.t), slot(value)))

    def glide(self, start):
        """Ручка доезжает от start до нынешнего положения."""
        halt(self.run)
        self.t = start
        self.run = animate(self, start, float(self.isChecked()), 300, self.turn, QEasingCurve.InOutCubic)

    def turn(self, value):
        self.t = value
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        text(p, QRectF(2, 0, self.width() - 56, self.height()), self.text(), 12, T["fg"], 600, align=LEFT, elide=True)
        glass_switch(p, QRectF(self.width() - 46, 5, 42, 24), self.t, focus=self.hasFocus())


class Pick(QAbstractButton):
    """Поле-список: нынешний вариант и меню по нажатию."""

    def __init__(self, options, value, slot, icons=None):
        super().__init__()
        self.options, self.value, self.slot, self.icons = list(options), value, slot, icons or {}
        self.setFixedHeight(40)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover)
        self.clicked.connect(lambda _=False: self.open())

    def open(self):
        signs = {key: choices.painter(icon) for key, icon in self.icons.items()}
        self.list_ = drop_menu(self, [(name, lambda key=key: self.choose(key), *([signs[key]] if key in signs else []))
                                      for key, name in self.options])

    def choose(self, key):
        self.value = key
        self.update()
        self.slot(key)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.setPen(QPen(QColor(T["ac"]), 1.4) if self.hasFocus() else Qt.NoPen)
        p.setBrush(blend(cool(), T["fg"], .06 if self.underMouse() else 0))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 14, 14)
        text(p, QRectF(14, 0, self.width() - 44, self.height()), dict(self.options).get(self.value, "Выбрать"), 13, T["fg"], 600, align=LEFT, elide=True)
        p.setPen(QPen(QColor(T["mu"]), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        x, y = self.width() - 21, self.height() / 2
        p.drawPolyline([QPoint(round(x - 4), round(y - 2)), QPoint(round(x), round(y + 2)), QPoint(round(x + 4), round(y - 2))])


class Keys(QAbstractButton):
    """Поле, в которое нажимают сочетание."""
    caught = Signal(str)
    listening = Signal(bool)

    def __init__(self, combo):
        super().__init__()
        self.combo, self.on, self.held = combo, False, ""
        self.setFixedHeight(56)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.clicked.connect(lambda _=False: self.listen(True))

    def caps(self):
        found = keys.custom(self.combo)
        return found[0].split(" + ") if found else None

    def listen(self, on):
        if on != self.on:
            self.on, self.held = on, ""
            self.listening.emit(on)
            self.setFocus() if on else None
            self.update()

    def focusOutEvent(self, event):
        self.listen(False)
        super().focusOutEvent(event)

    def event(self, event):
        if self.on and event.type() == event.Type.ShortcutOverride:     # Alt+F4 и Tab во время записи — это клавиши, а не команды
            event.accept()
            return True
        if self.on and event.type() == event.Type.KeyPress:
            self.key(event)
            return True
        return super().event(event)

    def key(self, event):
        if event.key() == Qt.Key_Escape:
            return self.listen(False)
        code = event.nativeVirtualKey()                                 # буква по месту на клавиатуре, а не по раскладке
        key = Qt.Key(code) if system.WINDOWS and (65 <= code <= 90 or 48 <= code <= 57) else event.key()
        made = keys.from_qt(key, event.modifiers(), system.MAC)
        if made:
            self.combo = made
            self.listen(False)
            self.caught.emit(made)
        else:
            self.held = QKeySequence(event.modifiers().value).toString().strip("+").replace("+", " + ").replace("Meta", "Win")
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.setPen(QPen(QColor(T["ac"]), 1.8) if self.on else Qt.NoPen)
        p.setBrush(cool())
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 16, 16)
        found = self.caps()
        if self.on or not found:
            words = (self.held + " + …") if self.held else "Нажми сочетание" if self.on else "Задать клавиши"
            return text(p, self.rect(), words, 13, T["ac"] if self.on else T["mu"], 700)
        caps, size = found, face(13, 700)
        p.setFont(size)
        wides = [max(34, p.fontMetrics().horizontalAdvance(c) + 20) for c in caps]
        x = (self.width() - sum(wides) - 8 * (len(caps) - 1)) / 2
        for cap, wide in zip(caps, wides):
            box = QRectF(x, 12, wide, 31)
            p.setPen(Qt.NoPen)
            p.setBrush(blend(T["bg"], "#000000", .25))
            p.drawRoundedRect(box.translated(0, 2.5), 9, 9)
            p.setBrush(blend(T["card"], T["fg"], .06))
            p.drawRoundedRect(box, 9, 9)
            text(p, box, cap, 13, T["fg"], 700)
            x += wide + 8


class Panel(QWidget):
    """Настройки выбранного: сам сценарий, чем его запускать или один шаг."""
    edited = Signal()                   # поменяли, надо сохранить
    act = Signal(str)                   # copy, drop

    def __init__(self, service, parent):
        super().__init__(parent)
        self.service, self.one, self.what = service, None, None
        self.inner = QWidget()
        self.column = QVBoxLayout(self.inner)
        self.column.setContentsMargins(18, 18, 18, 18)
        self.column.setSpacing(8)
        self.area = scroller(self.inner, self)
        self.later = QTimer(self)
        self.later.setSingleShot(True)
        self.later.setInterval(350)
        self.later.timeout.connect(self.edited)

    def resizeEvent(self, _):
        self.area.setGeometry(self.rect())

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(QRectF(self.rect()), 26, 26)

    # --- детали ---
    def label(self, words, size=11, tone=None, bold=False):
        item = QLabel(words)
        item.setWordWrap(True)
        item.setStyleSheet(f"color: {tone or T['mu']}; font-size: {size}px; font-weight: {700 if bold else 500}; background: transparent;")
        self.column.addWidget(item)
        return item

    def put(self, widget, gap=0):
        self.column.addWidget(widget)
        if gap:
            self.column.addSpacing(gap)
        return widget

    def style(self, item, high=40):
        item.setStyleSheet(f"QLineEdit, QPlainTextEdit {{ background: {cool().name()}; color: {T['fg']}; border: 1.5px solid {cool().name()}; border-radius: 14px; padding: 0 12px; font-size: 13px; }}"
                           f"QLineEdit:focus, QPlainTextEdit:focus {{ border: 1.5px solid {T['ac']}; }} QPlainTextEdit {{ padding: 8px 8px; }}")
        item.setFixedHeight(high)
        return item

    def line(self, value, slot, hint=""):
        item = self.style(QLineEdit(str(value)))
        item.setPlaceholderText(hint)
        item.textEdited.connect(slot)
        return self.put(item)

    def clear(self):
        while self.column.count():
            item = self.column.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()

    def show_what(self, one, what):
        """what: None — сценарий, -1 — запуск, 0… — шаг."""
        self.one, self.what = one, what
        self.clear()
        if one is not None:
            self.scenario() if what is None else self.trigger() if what < 0 else self.step(one["steps"][what])
        self.column.addStretch()
        self.area.verticalScrollBar().setValue(0)

    def set(self, place, name, value):
        place[name] = value
        self.later.start()

    # --- сценарий ---
    def scenario(self):
        one = self.one
        self.label("Название")
        name = self.line(one["name"], lambda v: self.set(one, "name", v))
        name.setMaxLength(60)
        if one["note"]:
            self.label(one["note"])
        self.column.addSpacing(6)
        self.on_flip = Flip("Включён", one["on"], lambda v: self.set(one, "on", v))
        self.put(self.on_flip, 6)
        together = self.service.together
        cloud = together is not None and together.on and not one["local"]
        if together is not None:
            self.label("Где хранить")
            where = Marked((("here", "Только здесь", "pc"), ("cloud", "В облаке", "cloud")), "cloud" if cloud else "here", 126)
            where.setToolTip("Только здесь: сценарий не уходит с этого компьютера.\nВ облаке: появится на всех твоих компьютерах, где включено «На всех компьютерах».")
            where.changed.connect(lambda key: QTimer.singleShot(0, self, lambda: self.act.emit(key)))
            self.put(where, 6)
        if cloud and together.devices():
            self.label("Где работает")
            self.put(Places(together.places(one)), 6)
        else:
            self.label("Нажми на узел, чтобы настроить его. Узлы можно перетаскивать.")
        self.column.addSpacing(4)
        self.put(Flat("Сделать копию", "copy", slot=lambda: self.act.emit("copy")))
        self.put(Flat("Удалить", "bin", slot=lambda: self.act.emit("drop")))

    # --- чем запускать ---
    def trigger(self):
        one, when = self.one, self.one["when"]
        self.label("Если", 15, T["ac"], True)
        self.label("Что должно случиться, чтобы сценарий начался")
        kinds = (("keys", "Нажму клавиши"), ("time", "По времени"), ("file", "Файл появился в папке"), ("app", "Открылась программа"), ("words", "Только фразой в LOVI AI"))

        def switch(kind):
            fresh = {"keys": {"kind": "keys", "combo": ""}, "time": {"kind": "time", "at": "09:00", "days": [0, 1, 2, 3, 4]}, "file": {"kind": "file", "folder": "~/Downloads", "mask": "*.pdf"},
                     "app": {"kind": "app", "app": ""}, "words": {"kind": "words"}}[kind]
            if one["when"]["kind"] != kind:
                one["when"] = fresh
                self.edited.emit()
                QTimer.singleShot(0, self, lambda: self.show_what(one, -1))
        self.put(Pick(kinds, when["kind"], switch, {"keys": "key", "time": "clock", "file": "dir", "app": "app", "words": "sparkle"}), 6)
        if when["kind"] == "keys":
            field = self.put(Keys(when["combo"]))
            field.listening.connect(self.service.pause)

            def caught(combo):
                when["combo"] = combo
                self.service.pause(False)
                self.edited.emit()
                QTimer.singleShot(0, self, lambda: self.show_what(one, -1))
            field.caught.connect(caught)
            if one["id"] in self.service.taken:
                self.label("Это сочетание занял другой сценарий, Windows или программа. Выбери другое.", tone=T["bad"])
            else:
                self.label("Нажми на поле, потом сочетание. Esc отменяет.")
        elif when["kind"] == "time":
            self.label("Время, часы и минуты")

            def moved(value):
                got = ready.when_of({**when, "at": value.replace(".", ":").replace(" ", ":")})
                if got["kind"] == "time":
                    when["at"] = got["at"]
                    self.later.start()
            self.line(when["at"], moved, "09:00")
            self.label("Дни")
            self.put(Days(when["days"], lambda days: self.set(when, "days", days)))
            self.label("LOVI должна быть запущена, можно в трее.")
        elif when["kind"] == "file":
            self.label("Папка")
            self.path_field(when, "folder", True)
            self.label("Какие файлы")
            self.line(when["mask"], lambda v: self.set(when, "mask", v or "*"), "*.pdf, *.jpg")
            self.label("Уже лежащие файлы не тронет. Недокачанные подождёт.")
        elif when["kind"] == "app":
            self.app_field(when, "app")

    # --- шаг ---
    def step(self, step):
        kind = nodes.STEPS[step["do"]]
        self.label(nodes.link(self.one["steps"], self.what + 1), 15, T["ac"], True)
        self.label(kind.title, 15, T["fg"], True)
        self.label(kind.about[0].upper() + kind.about[1:])
        if kind.windows and not system.WINDOWS:
            self.label("Пока только на Windows: на Mac сценарий пропустит шаг и пойдёт дальше." if system.MAC else "Этот шаг работает только в Windows.")
        self.column.addSpacing(4)
        for name, title, sort, usual, *rest in kind.fields:
            value = step.get(name, usual)
            if sort == "toggle":
                if name == "admin" and not system.WINDOWS:
                    continue
                self.put(Flip(title, bool(value), lambda v, name=name: self.set(step, name, v)))
                continue
            self.label(title)
            if sort == "choice":
                self.put(Pick(rest[0], value, lambda v, name=name: self.set(step, name, v), choices.of(step["do"], name, rest[0])))
            elif sort == "app":
                self.app_field(step, name)
            elif sort == "apps":
                self.apps_field(step, name)
            elif sort in ("folder", "file"):
                self.path_field(step, name, sort == "folder")
            elif sort == "lines":
                item = self.style(QPlainTextEdit(str(value)), 110)
                item.textChanged.connect(lambda item=item, name=name: self.set(step, name, item.toPlainText()))
                self.put(item)
            elif sort == "layout":
                self.layout_field(step, name)
            elif sort in ("number", "seconds", "percent"):
                def number(v, name=name, sort=sort):
                    try:
                        got = float(v.replace(",", ".").replace(" ", ""))
                    except ValueError:
                        return
                    got = max(0.0, min(100.0, got)) if sort == "percent" else max(-100000.0, min(100000.0, got))
                    self.set(step, name, int(got) if got == int(got) else got)
                self.line(value, number)
            else:
                self.line(value, lambda v, name=name: self.set(step, name, v))
        if any(f[2] in ("text", "lines") for f in kind.fields) and step["do"] not in ("command", "swap", "keys", "if"):
            self.label("Можно вставлять: {дата}, {время}, {имя}, {ответ}, {текст}, {буфер}" + (", {номер}" if step["do"] == "rename" else ""))
        if step["do"] == "shut" and self.one["when"]["kind"] == "app":
            self.put(Flip("Вернуть после игры", any(s["do"] == "reopen" for s in self.one["steps"]), lambda on: self.act.emit("wake" if on else "sleep")))
            self.label("Закроешь программу из «Если», и всё закрытое само запустится снова, свёрнутым.")
        if step["do"] == "command":
            sign = "%{}%" if step.get("shell") == "cmd" else "$env:{}" if os.name == "nt" else "${}"
            self.label(f"Окно не появляется. Вывод идёт в следующий шаг как текст. Текст сценария лежит в {sign.format('LOVI_TEXT')}, файл в {sign.format('LOVI_FILE')}.")
            self.label("Команда выполняется с твоими правами. Вставляй только то, что понимаешь.", tone=T["bad"])
            if system.WINDOWS:
                self.admin_box(step)

    def admin_box(self, step):
        """Разрешение администратора: что сейчас и кнопка выдать или забрать."""
        note = self.label("")
        grant = self.put(Flat("Разрешить", "ok", True, lambda: act(True)))
        take = self.put(Flat("Забрать разрешение", "x", False, lambda: act(False)))
        scenario = self.one["id"]

        def live():
            return self.one["steps"][self.what]

        def show():
            now = live()
            on = bool(now.get("admin"))
            ok = bool(now.get("line", "").strip()) and admin.allowed(admin.name(scenario, now))
            note.setText("" if not on else
                         "Разрешено: запустится без вопроса. Вывод команды дальше не передаётся, LOVI_TEXT и LOVI_FILE не работают." if ok else
                         "Windows один раз спросит разрешение. Изменишь команду — спросит снова.")
            if on and re.search(r"\.(bat|cmd|ps1|vbs|py|exe|msi)\b", now.get("line", ""), re.I):
                note.setText(note.text() + " Внимание: кто подменит файл из команды, тот получит права админа.")
            note.setVisible(on)
            grant.setVisible(on and not ok and bool(now.get("line", "").strip()))
            take.setVisible(ok)

        def act(yes):
            try:
                if yes:
                    keep = [admin.name(scenario, s) for s in self.one["steps"] if s["do"] == "command" and s.get("admin")]
                    admin.grant(scenario, live(), keep)
                else:
                    admin.revoke(scenario)
            except system.Trouble as problem:
                note.setText(str(problem).capitalize())
                note.setVisible(True)
                return
            show()

        seen = [None]

        def tick():                             # команду печатают, тумблер щёлкают: следим сами
            now = live()
            mark = tuple(now.get(k) for k in ("admin", "line", "shell", "folder", "limit"))
            if mark != seen[0]:
                seen[0] = mark
                show()
        clock = QTimer(note)
        clock.timeout.connect(tick)
        clock.start(700)
        tick()

    def path_field(self, place, name, folder):
        def browse():
            start = os.path.expanduser(place.get(name) or "~")
            got = QFileDialog.getExistingDirectory(self.window(), "Папка", start) if folder else QFileDialog.getOpenFileName(self.window(), "Файл", start)[0]
            if got:
                field.setText(got)
                self.set(place, name, got)
        field = self.line(place.get(name, ""), lambda v: self.set(place, name, v), "не выбрано")
        self.put(Flat("Выбрать", "dir", slot=browse))
        self.elsewhere(place, name)

    def elsewhere(self, place, name):
        """Что в этой же настройке на других компьютерах: свой выбор их не меняет."""
        together = self.service.together
        if together is None or not together.on or self.one is None:
            return
        item = (together.state["items"].get(self.one["id"]) or {}).get("v") or {}
        shared = item.get("when", {}) if place is self.one["when"] else next((s for s in item.get("steps", []) if s.get("sid") == place.get("sid")), {})
        from .share import hint
        for title, value in hint(shared, name, together.devices(), together.here):
            self.label(f"На «{title}»: {value}")

    def now(self, place):
        """Пока открыт выбор, сценарий успел записаться и стал новым словарём: правим живой, а не прежний."""
        return self.one["when"] if "kind" in place else self.one["steps"][self.what]

    def again(self):
        QTimer.singleShot(0, self, lambda: self.show_what(self.one, self.what))

    def app_field(self, place, name):
        """Одна программа: строка со значком, по ней открывается выбор с поиском."""
        starts = "kind" in place                       # это «Открылась программа»: ждём её в списке запущенных
        empty = "Та, что в «Если»" if place.get("do") == "waitapp" and place.get("what") == "close" else "Активное окно" if place.get("do") in ("place", "focus", "pin", "close", "kill") else "Выбрать программу или игру"
        row = self.put(programs.AppRow(place.get(name, ""), empty))

        def took(one):
            self.set(self.now(place), name, one["path"] if place.get("do") == "app" else one["target"])
            self.again()
        row.clicked.connect(lambda: programs.Picker(self.parentWidget(), took, links=not starts))
        row.cleared.connect(lambda: (self.set(self.now(place), name, ""), self.again()))
        if starts:
            self.label("Здесь и программы, и игры. Нет нужной? Запусти её один раз или укажи файл.")
        self.elsewhere(place, name)

    def apps_field(self, step, name):
        """Несколько программ: каждая строкой, все сразу выбираются галочками."""
        mine = [str(v) for v in step.get(name) or []]

        def put(names):
            self.set(self.now(step), name, names)
            self.again()
        choose = lambda: programs.Picker(self.parentWidget(), lambda some: put([one["who"] for one in some]), True, mine, False)
        for one in mine:
            row = self.put(programs.AppRow(one, ""))
            row.clicked.connect(choose)
            row.cleared.connect(lambda one=one: put([v for v in mine if v != one]))
        self.put(Flat("Изменить список" if mine else "Выбрать программы и игры", "plus", not mine, choose))
        self.label("Закрываются полностью, вместе со значком у часов. Если программа спросит о сохранении, LOVI её не тронет.")

    def layout_field(self, step, name):
        note = self.label(f"Запомнено окон: {len(step.get(name) or [])}" if step.get(name) else "Расставь окна как любишь и нажми кнопку", tone=T["fg"])

        def remember():
            try:
                saved = [one for one in system.layout() if one[0] != "lovi"]
            except system.Trouble as problem:
                return note.setText(str(problem).capitalize())
            self.set(step, name, saved)
            note.setText(f"Запомнено окон: {len(saved)}")
        self.put(Flat("Запомнить окна", "wins", True, remember))


class Places(QWidget):
    """Компьютеры человека: на каком сценарий готов, а где чего-то не хватает."""

    def __init__(self, rows):
        super().__init__()
        self.rows = rows
        self.setFixedHeight(len(rows) * 50)
        self.setToolTip("\n".join(f"{name}: {line}" for name, _, line, _ in rows))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        for n, (name, os_, line, good) in enumerate(self.rows):
            box = QRectF(0, n * 50, self.width(), 44)
            p.setPen(Qt.NoPen)
            p.setBrush(cool())
            p.drawRoundedRect(box, 14, 14)
            art.sign(p, "pc", QRectF(12, box.center().y() - 9, 18, 18), T["fg"] if good else T["ac"])
            text(p, QRectF(40, box.top() + 5, box.width() - 104, 18), name, 12, T["fg"], 700, align=LEFT, elide=True)
            text(p, QRectF(40, box.top() + 22, box.width() - 50, 16), line, 11, T["mu"] if good else T["ac"], 500, align=LEFT, elide=True)
            text(p, QRectF(box.right() - 66, box.top() + 5, 56, 18), {"macOS": "Mac"}.get(os_, os_), 10, T["mu"], 600, align=Qt.AlignRight | Qt.AlignVCenter)


class Days(QWidget):
    def __init__(self, days, slot):
        super().__init__()
        self.days, self.slot = set(days), slot
        self.setFixedHeight(38)
        self.setCursor(Qt.PointingHandCursor)

    def cell(self, n):
        side = min(36.0, (self.width() - 6 * 4) / 7)
        return QRectF(n * (side + 4), 1, side, side)

    def mousePressEvent(self, event):
        for n in range(7):
            if self.cell(n).contains(event.position()):
                self.days ^= {n}
                self.days = self.days or {n}
                self.slot(sorted(self.days))
                self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        for n, name in enumerate(ready.DAYS):
            on = n in self.days
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]) if on else cool())
            p.drawEllipse(self.cell(n))
            text(p, self.cell(n), name, 11, "#FFFFFF" if on else T["mu"], 700)


class Shelf(QWidget):
    """Список слева: свои сценарии и готовые, которые добавляются одним нажатием."""
    chosen = Signal(str)
    taken = Signal(str)
    flipped = Signal(str)
    dropped = Signal(str)

    def __init__(self, service):
        super().__init__()
        self.service, self.now, self.over = service, None, None
        self.knobs = Knobs(self)
        self.asks, self.ask_t, self.bin_t, self.at = None, 0.0, 0.0, ""       # у кого спрашиваем «Точно удалить?»
        self.ask_anim = self.bin_anim = None
        self.setMouseTracking(True)
        self.rows = []
        self.unfold, self.folds, self.veil = "", {}, {}       # какая полка открыта, насколько каждая раскрыта и до какой высоты видно её строки
        self.fold_anim = None
        service.changed.connect(self.refresh)
        service.began.connect(lambda *_: self.update())
        service.ended.connect(lambda *_: self.update())
        self.refresh()

    def refresh(self):
        """[(вид, ключ, место, данные)]"""
        self.rows, self.veil, y = [], {}, 0
        if self.service.all:
            self.rows.append(("head", "", QRectF(6, y, 220, 26), "Мои"))
            y += 28
            for one in self.service.all:
                self.rows.append(("mine", one["id"], QRectF(0, y, 0, 56), one))
                y += 62
            y += 8
        away = self.service.together.hidden() if getattr(self.service, "together", None) else []
        mine = {one["from"] for one in self.service.all}
        shelves = [("cloud", "В облаке, здесь убраны", "down", [("cloud:" + name, (one["name"], "вернуть на этот компьютер", one["icon"])) for name, one in away])]
        shelves += [(shelf, title, icon, [(r[1], (r[2], r[3], r[4])) for r in ready.READY if r[0] == shelf and r[1] not in mine]) for shelf, title, icon in ready.SHELVES]
        if any(fresh for *_, fresh in shelves):
            self.rows.append(("head", "", QRectF(6, y, 220, 26), "Готовые"))
            y += 28
        for shelf, title, icon, fresh in shelves:
            if not fresh:
                continue
            t = self.folds.get(shelf, 0.0)
            self.rows.append(("fold", shelf, QRectF(0, y, 0, 46), (title, len(fresh), icon)))
            y += 50
            if t > .001:
                end = y + (len(fresh) * 54 + 6) * t
                for n, (key, data) in enumerate(fresh):
                    self.rows.append(("ready", key, QRectF(10, y + n * 54 - (1 - t) * 22, 0, 50), data))
                    self.veil[key] = y, end, max(0.0, min(1.0, t * (1.5 + .12 * len(fresh)) - n * .12))
                y = end
        self.setFixedHeight(round(y + 10))
        self.update()

    def fold(self, shelf):
        """Раскрыть полку, прежнюю закрыть: на экране не больше одной."""
        self.unfold = "" if self.unfold == shelf else shelf
        start = dict(self.folds)
        goal = {k: float(k == self.unfold) for k in {*start, shelf}}
        halt(self.fold_anim)

        def step(v):
            self.folds = {k: start.get(k, 0.0) + (to - start.get(k, 0.0)) * v for k, to in goal.items()}
            self.refresh()
        if reduced_motion() or not self.isVisible():
            return step(1.0)
        self.fold_anim = animate(self, 0.0, 1.0, 320, step, QEasingCurve.OutQuint)

    def lives(self, one):
        """Пометка у тех, что не уходят в облако: видно, только когда облако включено."""
        together = getattr(self.service, "together", None)
        return "Только здесь · " if one["local"] and together is not None and together.on else ""

    def place(self, box):
        return QRectF(box.left(), box.top(), self.width() - box.left(), box.height())

    def parts(self, box):
        """Кнопки строки своего сценария."""
        y = box.center().y()
        return {"flip": QRectF(box.right() - 54, box.top(), 54, box.height()), "bin": QRectF(box.right() - 86, y - 15, 30, 30)}

    def answers(self, box):
        y = box.center().y()
        return {"no": QRectF(box.right() - 40, y - 15, 30, 30), "yes": QRectF(box.right() - 40 - 6 - 78, y - 16, 78, 32)}

    def question(self, name):
        """Строка сама спрашивает, точно ли удалить; None — передумали."""
        halt(self.ask_anim)
        if name:
            self.asks, self.ask_t = name, 0.0

        def step(value):
            self.ask_t = value
            self.update()

        def done():
            if not name:
                self.asks = None
                self.update()
        self.ask_anim = animate(self, self.ask_t, float(bool(name)), 200, step, QEasingCurve.OutCubic, done)

    def hit(self, at):
        for kind, key, box, _ in self.rows:
            box = self.place(box)
            if key in self.veil and not self.veil[key][0] <= at.y() < self.veil[key][1]:
                continue
            if kind != "head" and box.contains(at):
                if kind != "mine":
                    return kind, key, "open"
                rows = self.answers(box) if self.asks == key else self.parts(box)
                return kind, key, next((name for name, spot in rows.items() if spot.contains(at)), "" if self.asks == key else "open")
        return None

    def mouseMoveEvent(self, event):
        found = self.hit(event.position())
        self.setCursor(Qt.PointingHandCursor if found else Qt.ArrowCursor)
        part = found[2] if found else ""
        if part != self.at:
            self.at = part
            self.setToolTip({"bin": "Удалить", "no": "Оставить"}.get(part, ""))
            self.update()
        if (found and found[:2]) != self.over:
            self.over = found and found[:2]
            self.bin_t = 0.0
            halt(self.bin_anim)
            if self.over and self.over[0] == "mine":
                self.bin_anim = animate(self, 0.0, 1.0, 170, self.show_bin, QEasingCurve.OutCubic)
            self.update()

    def show_bin(self, value):
        self.bin_t = value
        self.update()

    def leaveEvent(self, _):
        self.over, self.at = None, ""
        self.update()

    def mouseReleaseEvent(self, event):
        found = self.hit(event.position())
        if found:
            kind, key, part = found
            if kind == "fold":
                self.question(None) if self.asks else None
                return self.fold(key)
            if kind == "ready":
                self.question(None) if self.asks else None
                return self.taken.emit(key)
            if part == "bin":
                return self.question(key)
            if self.asks:
                self.question(None)
            if part == "yes":
                self.asks = None
                return self.dropped.emit(key)
            if part in ("flip", "open"):
                (self.flipped if part == "flip" else self.chosen).emit(key)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        for kind, key, where, data in self.rows:
            box = self.place(where)
            if kind == "head":
                text(p, box, data, 11, T["mu"], 700, align=LEFT)
                continue
            if kind == "fold":
                self.fold_row(p, box, data, self.folds.get(key, 0.0), self.over == (kind, key))
                continue
            p.setClipping(False)
            p.setOpacity(1.0)
            if key in self.veil:                       # строки полки выезжают из-под её заголовка
                top, end, seen = self.veil[key]
                p.setClipRect(QRectF(0, top, self.width(), end - top))
                p.setOpacity(seen)
            lit, mine = self.over == (kind, key), kind == "mine"
            on = mine and data["on"]
            p.setBrush(blend(T["card"], T["fg"], .05 if lit else 0))
            p.setPen(QPen(tinted(T["ac"], .6), 1.6) if self.now == key and mine else Qt.NoPen)
            p.drawRoundedRect(box.adjusted(1, 1, -1, -1), 18, 18)
            if mine and self.asks == key:
                self.ask(p, box)
                if self.ask_t > .98:
                    continue
                p.setOpacity(1 - self.ask_t)
            bin_ = mine and lit and self.asks != key
            room = 30 if bin_ else 0
            name, note, icon = (data["name"], self.lives(data) + ready.when_text(data["when"]), data["icon"]) if mine else data
            art.sign(p, icon, QRectF(box.left() + 15, box.center().y() - 10, 20, 20), T["ac"] if on or not mine else T["mu"])
            text(p, QRectF(box.left() + 46, box.center().y() - 19, box.width() - 104 - room, 19), name, 13, T["fg"] if on or not mine else T["mu"], 700, align=LEFT, elide=True)
            bad = mine and data["on"] and key in self.service.taken
            text(p, QRectF(box.left() + 46, box.center().y(), box.width() - (104 if mine else 86) - room, 17), "Клавиши заняты" if bad else note, 11, T["bad"] if bad else T["mu"], 500, align=LEFT, elide=True)
            if mine:
                glass_switch(p, QRectF(box.right() - 48, box.center().y() - 11, 38, 22), self.knobs.at(key, data["on"]))
                if bin_:
                    spot, near = self.parts(box)["bin"], self.at == "bin"
                    p.setOpacity(self.bin_t)
                    if near:
                        p.setPen(Qt.NoPen)
                        p.setBrush(blend(T["card"], T["fg"], .13))
                        p.drawEllipse(spot)
                    art.sign(p, "bin", spot.adjusted(7, 7, -7, -7), T["fg"] if near else T["mu"])
                p.setOpacity(1.0)
            else:
                art.sign(p, "plus", QRectF(box.right() - 32, box.center().y() - 9, 18, 18), T["ac"] if lit else T["mu"])


    def fold_row(self, p, box, data, t, lit):
        """Полка готовых: значок, имя, сколько внутри и стрелка."""
        title, many, icon = data
        p.setClipping(False)
        p.setOpacity(1.0)
        p.setPen(Qt.NoPen)
        p.setBrush(blend(T["card"], T["fg"], .05 if lit else .02 * t))
        p.drawRoundedRect(box.adjusted(1, 1, -1, -1), 17, 17)
        art.sign(p, icon, QRectF(box.left() + 15, box.center().y() - 9, 18, 18), T["ac"])
        text(p, box.adjusted(46, 0, -70, 0), title, 13, T["fg"], 700, align=LEFT, elide=True)
        text(p, QRectF(box.right() - 72, box.top(), 32, box.height()), str(many), 12, T["mu"], 600, align=Qt.AlignRight | Qt.AlignVCenter)
        p.save()
        p.translate(box.right() - 22, box.center().y())
        p.rotate(180 * t)
        art.sign(p, "down1", QRectF(-7, -7, 14, 14), T["fg"] if lit else T["mu"], 2.2)
        p.restore()

    def ask(self, p, box):
        """«Точно удалить?» прямо в строке."""
        t, spots = self.ask_t, self.answers(box)
        p.setOpacity(t)
        shift = (1 - t) * 14
        yes, no = spots["yes"].translated(shift, 0), spots["no"].translated(shift, 0)
        text(p, QRectF(box.left() + 16 + shift, box.top(), yes.left() - box.left() - 22, box.height()), "Точно удалить?", 13, T["fg"], 700, align=LEFT)
        p.setPen(Qt.NoPen)
        p.setBrush(blend(T["ac"], T["fg"], .12 if self.at == "yes" else 0))
        p.drawRoundedRect(yes, 16, 16)
        text(p, yes, "Удалить", 12.5, T["on"], 700)
        p.setPen(Qt.NoPen)
        p.setBrush(blend(cool(), T["fg"], .1 if self.at == "no" else 0))
        p.drawEllipse(no)
        art.sign(p, "x", no.adjusted(9, 9, -9, -9), T["fg"])
        p.setOpacity(1.0)


SHELVES = {"text": "text", "look": "bold", "sign": "quote", "list": "count", "ai": "ai", "window": "wins", "sound": "vol", "power": "pc", "file": "dir", "run": "app", "flow": "fork", "lovi": "bolt"}


class Glass(QWidget):
    """Лупа внутри поля поиска."""

    def __init__(self, field):
        super().__init__(field)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setGeometry(14, 10, 18, 18)

    def paintEvent(self, _):
        art.sign(QPainter(self), "find", QRectF(self.rect()), T["mu"])


class Store(QWidget):
    """Витрина шагов: поиск и разделы. Открывается поверх полотна."""
    chosen = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self.group, self.over, self.asks = "text", None, "То: что сделать?"
        self.search = QLineEdit(self)
        self.search.setPlaceholderText("Найти действие")
        self.glass = Glass(self.search)
        self.search.textChanged.connect(lambda _: self.fill())
        self.inner = Cells(self)
        self.area = scroller(self.inner, self)
        self.back = Flat("К сценарию", "back", slot=self.hide, high=40)
        self.back.setParent(self)
        self.back.setToolTip("Esc")
        self.setMouseTracking(True)
        self.hide()

    def open(self, first=True):
        self.asks = "То: что сделать?" if first else "Потом: что сделать?"
        self.search.setStyleSheet(f"background: {cool().name()}; color: {T['fg']}; border: 0; border-radius: 19px; padding: 0 16px 0 40px; font-size: 13px;")
        self.search.clear()
        self.setGeometry(self.parentWidget().rect())
        self.arrange()
        self.fill()
        self.show()
        self.raise_()
        self.search.setFocus()

    def arrange(self):
        self.back.move(18, 16)
        self.search.setGeometry(18, 68, 222, 38)
        self.area.setGeometry(258, 68, self.width() - 258 - 16, self.height() - 84)

    def resizeEvent(self, _):
        self.arrange()
        self.fill()

    def fill(self):
        asked = self.search.text().strip().lower()
        self.inner.put([s for s in nodes.STEPS.values() if (asked in f"{s.title} {s.about} {' '.join(str(o[1]) for f in s.fields if f[2] == 'choice' for o in f[4])}".lower() if asked else s.group == self.group) and not (system.MAC and s.key in nodes.NOT_ON_MAC)])
        self.update()

    def tab(self, n):
        step = max(28.0, min(38.0, (self.height() - 116 - 10) / len(nodes.GROUPS)))          # в низком окне строки сходятся, но видны все
        return QRectF(18, 116 + n * step, 222, step - 4)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.hide()

    def mouseMoveEvent(self, event):
        over = next((k for n, (k, _) in enumerate(nodes.GROUPS) if self.tab(n).contains(event.position())), None)
        self.setCursor(Qt.PointingHandCursor if over else Qt.ArrowCursor)
        if over != self.over:
            self.over = over
            self.update()

    def mousePressEvent(self, event):
        found = next((k for n, (k, _) in enumerate(nodes.GROUPS) if self.tab(n).contains(event.position())), None)
        if found:
            self.group = found
            self.search.clear()
            self.fill()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(QRectF(self.rect()), 26, 26)
        text(p, QRectF(258, 16, self.width() - 280, 40), self.asks, 16, T["fg"], 800, True, LEFT)
        for n, (key, name) in enumerate(nodes.GROUPS):
            box, on = self.tab(n), key == self.group and not self.search.text()
            if on or self.over == key:
                p.setPen(Qt.NoPen)
                p.setBrush(tinted(T["ac"], .16) if on else tinted(T["fg"], .05))
                p.drawRoundedRect(box, 17, 17)
            ink = T["fg"] if on else T["mu"]
            art.sign(p, SHELVES.get(key, "bolt"), QRectF(box.left() + 13, box.center().y() - 9, 18, 18), T["ac"] if on else ink)
            text(p, box.adjusted(41, 0, -8, 0), name, 13, ink, 700, align=LEFT)


class Cells(QWidget):
    """Плитки шагов."""

    def __init__(self, store):
        super().__init__()
        self.store, self.items, self.over = store, [], None
        self.setMouseTracking(True)

    def columns(self):
        return max(1, min(3, self.width() // 210))

    def put(self, items):
        self.items = items
        self.resizeEvent(None)

    def resizeEvent(self, _):
        self.setFixedHeight(max(60, -(-len(self.items) // self.columns()) * 70 + 8))
        self.update()

    def cell(self, n):
        cols = self.columns()
        wide = (self.width() - 12 - (cols - 1) * 8) / cols
        return QRectF(n % cols * (wide + 8), n // cols * 70, wide, 62)

    def mouseMoveEvent(self, event):
        over = next((n for n in range(len(self.items)) if self.cell(n).contains(event.position())), None)
        self.setCursor(Qt.PointingHandCursor if over is not None else Qt.ArrowCursor)
        if over != self.over:
            self.over = over
            self.update()

    def leaveEvent(self, _):
        self.over = None
        self.update()

    def mouseReleaseEvent(self, event):
        found = next((s for n, s in enumerate(self.items) if self.cell(n).contains(event.position())), None)
        if found:
            self.store.hide()
            self.store.chosen.emit(found.key)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        if not self.items:
            text(p, QRectF(0, 16, self.width() - 12, 24), "Такого действия нет, попробуй другое слово", 13, T["mu"], 600)
        for n, one in enumerate(self.items):
            box, lit = self.cell(n), self.over == n
            p.setPen(Qt.NoPen)
            p.setBrush(blend(cool(), T["ac"], .16 if lit else 0))
            p.drawRoundedRect(box, 18, 18)
            art.sign(p, one.icon, QRectF(box.left() + 15, box.center().y() - 11, 22, 22), T["ac"])
            text(p, QRectF(box.left() + 48, box.center().y() - 19, box.width() - 58, 19), one.title, 13, T["fg"], 700, align=LEFT, elide=True)
            about = "Пока только на Windows" if one.windows and not system.WINDOWS else one.about
            text(p, QRectF(box.left() + 48, box.center().y(), box.width() - 58, 17), about, 11, T["mu"], 500, align=LEFT, elide=True)
