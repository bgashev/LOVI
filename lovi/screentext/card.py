"""Карточка в углу: что прочиталось, что зашито в QR и что с этим сделать."""
import math

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QCursor, QDesktopServices, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton,
                               QVBoxLayout, QWidget)

from .. import voiceparts
from ..parts import font
from ..toolparts import heading
from ..widgets import T
from . import deeds, engine, glyphs

LIFE = 9.0      # столько карточка ждёт, пока её не трогают
WIDE, PAD = 380, 18


class Plate(QWidget):
    """Общая подложка: капсула или молочная плашка."""

    def __init__(self, radius=None, fill=None, edge=False):
        super().__init__()
        self.radius, self.fill, self.edge = radius, fill, edge

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(.8, .8, -.8, -.8)
        radius = rect.height() / 2 if self.radius is None else self.radius
        if self.edge:
            tone = QColor(T["ac"])
            tone.setAlpha(110)
            p.setPen(QPen(tone, 1.3))
            p.setBrush(Qt.NoBrush)
        else:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T[self.fill]) if self.fill else voiceparts.cool())
        p.drawRoundedRect(rect, radius, radius)


class Badge(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(46, 46)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawImage(QRectF(self.rect()), glyphs.art("scan"))


def elide(text, most=26):
    return text if len(text) <= most else text[:most - 1] + "…"


def action(kind, word, tip, run, dark=False):
    button = QPushButton(word)
    button.setCursor(Qt.PointingHandCursor)
    button.setToolTip(tip)
    button.setAccessibleName(tip)
    button.setIcon(glyphs.icon(kind, T["card" if dark else "fg"]))
    button.setIconSize(QSize(15, 15))
    button.setFixedHeight(30)
    if not word:
        button.setFixedWidth(34)
    base, over = (T["fg"], T["fg"]) if dark else ("transparent", T["card"])
    button.setStyleSheet(
        f"QPushButton {{ border: none; border-radius: 15px; padding: 0 {11 if word else 0}px; "
        f"background: {base}; color: {T['card' if dark else 'fg']}; font-size: 12px; font-weight: 700; }}"
        f"QPushButton:hover, QPushButton:focus {{ background: {over}; }}")
    button.clicked.connect(lambda _=False: run())
    return button


class Card(QWidget):
    """Вариант «A»: правый нижний угол, тает сама, если не трогать."""
    again = Signal()
    to_chat = Signal(str)
    closed = Signal()          # закрыли: идущее чтение больше не нужно
    want = Signal(str, str)    # готовое действие LOVI AI и текст, над которым его сделать
    halt = Signal()            # «Стоп» посреди действия

    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedWidth(WIDE + 2 * PAD)
        self.outer = QVBoxLayout(self)
        self.outer.setContentsMargins(PAD + 15, PAD + 15, PAD + 15, PAD + 15)
        self.body, self.edit, self.copied = None, None, True
        self.deed, self.waited = "", 0.0     # что сейчас делает LOVI AI и сколько уже ждём
        self.past, self.smart = "", {}       # текст до действия; что умеем: {"think", "refine"}
        self.foot, self.pure = None, ""      # нижние капсулы; текст, как его прочитали
        self.left, self.share = LIFE, 0.0
        self.busy, self.moved, self.grab = False, False, None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)

    # --- содержимое ---
    def rebuild(self):
        if self.body is not None:
            self.outer.removeWidget(self.body)
            self.body.hide()
            self.body.deleteLater()
        self.edit, self.foot, self.deed = None, None, ""
        self.body = QWidget()
        self.outer.addWidget(self.body)
        box = QVBoxLayout(self.body)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(11)
        return box

    def head(self, box, title, note):
        row = QHBoxLayout()
        row.setSpacing(11)
        row.addWidget(Badge())
        words = QVBoxLayout()
        words.setSpacing(1)
        words.addStretch(1)
        self.title, self.note = QLabel(title), QLabel(note)
        self.title.setFont(heading(14))
        self.title.setStyleSheet(f"color: {T['fg']}; font-size: 14px;")
        self.note.setFont(font(11, False))
        self.note.setStyleSheet(f"color: {T['mu']}; font-size: 11px;")
        words.addWidget(self.title)
        words.addWidget(self.note)
        words.addStretch(1)
        row.addLayout(words, 1)
        row.addWidget(action("close", "", "Закрыть", self.dismiss), 0, Qt.AlignVCenter)
        box.addLayout(row)

    def working(self, caption, share=0.0):
        """Пока читаем или качаем языки."""
        if self.busy:
            self.note.setText(f"{caption} · {share * 100:.0f}%" if share < 1 else caption)
            self.share = share
            self.update()
            return
        box = self.rebuild()
        self.head(box, "Секунду", caption)
        self.busy, self.share = True, share
        self.timer.stop()
        self.appear()

    def fail(self, reason):
        box = self.rebuild()
        self.head(box, "Не получилось", "")
        line = QLabel(reason[:1].upper() + reason[1:])
        line.setWordWrap(True)
        line.setStyleSheet(f"color: {T['fg']}; font-size: 13px;")
        box.addWidget(line)
        box.addLayout(self.capsule(action("again", "Ещё раз", "Обвести заново", self.redo)))
        self.finish_build()

    def result(self, text, codes, copy=True, smart=None):
        """smart: {"think": есть модель, "refine": "" | "go" | "глаз · 0,9 ГБ"}."""
        box = self.rebuild()
        self.smart, self.past, self.pure = smart or {}, "", text
        if text:
            title, note = ("Скопировано" if copy else "Прочитал"), self.lines(text)
        elif codes:
            title, note = "Нашёл QR-код", "вот что внутри"
        else:
            title, note = "Текста тут нет", "обведи пошире или покрупнее"
        self.head(box, title, note)
        self.copied = copy
        if text:
            plate = Plate(16)
            inner = QVBoxLayout(plate)
            inner.setContentsMargins(8, 6, 6, 6)
            self.edit = QPlainTextEdit()
            self.edit.setPlainText(text)
            self.edit.setFrameShape(QPlainTextEdit.NoFrame)
            self.ink()
            self.fit()
            self.edit.textChanged.connect(self.edited)
            inner.addWidget(self.edit)
            box.addWidget(plate)
            if copy:
                QApplication.clipboard().setText(text)
        for raw in codes:
            self.code(box, raw)
        self.text_found, self.codes_found = text, codes
        self.foot = QWidget()
        box.addWidget(self.foot)
        self.buttons()
        self.finish_build()

    @staticmethod
    def lines(text):
        n = len(text.splitlines())
        word = "строк" if n % 100 in (11, 12, 13, 14) else \
            {1: "строка", 2: "строки", 3: "строки", 4: "строки"}.get(n % 10, "строк")
        return f"{n} {word}"

    def ink(self, dim=False):
        self.edit.setStyleSheet(f"QPlainTextEdit {{ background: transparent; border: none; "
                                f"color: {T['mu' if dim else 'fg']}; font-size: 13px; }}")

    def fit(self):
        rows = sum(1 + len(line) // 44 for line in self.edit.toPlainText().splitlines())
        self.edit.setFixedHeight(min(190, max(1, rows) * 19 + 12))

    def code(self, box, raw):
        """Что зашито: вид кода и каждое поле со своей кнопкой копирования."""
        kind, rows, url = engine.explain(raw)
        plate = Plate(16, edge=True)
        inner = QVBoxLayout(plate)
        inner.setContentsMargins(13, 9, 9, 10)
        inner.setSpacing(5)
        top = QHBoxLayout()
        name = QLabel(f"В QR-коде: {kind}")
        name.setStyleSheet(f"color: {T['fg']}; font-size: 12px; font-weight: 800;")
        top.addWidget(name, 1)
        if url:
            top.addWidget(action("open", "Открыть", url,
                                 lambda: QDesktopServices.openUrl(QUrl(url))))
        top.addWidget(action("copy", "", "Копировать всё содержимое",
                             lambda: self.copy(raw, "Содержимое QR в буфере")))
        inner.addLayout(top)
        for label, value in rows:
            row = QHBoxLayout()
            row.setSpacing(8)
            what = QLabel(label)
            what.setFixedWidth(72)
            what.setStyleSheet(f"color: {T['mu']}; font-size: 11px;")
            shown = value if len(value) <= 160 else value[:159] + "…"
            said = QLabel(shown)
            said.setTextFormat(Qt.PlainText)
            said.setWordWrap(True)
            said.setTextInteractionFlags(Qt.TextSelectableByMouse)
            said.setStyleSheet(f"color: {T['fg']}; font-size: 12px;")
            said.setMinimumWidth(0)
            if " " not in shown:   # длинный адрес без пробелов тоже должен переноситься
                said.setText("​".join(shown[i:i + 34] for i in range(0, len(shown), 34)))
            row.addWidget(what, 0, Qt.AlignTop)
            row.addWidget(said, 1)
            if len(rows) > 1:
                row.addWidget(action("copy", "", f"Копировать: {label.lower()}",
                                     lambda v=value, l=label: self.copy(v, f"{l} в буфере")))
            inner.addLayout(row)
        box.addWidget(plate)

    # --- кнопки под текстом ---
    def capsule(self, *items):
        """Группа действий на общей подложке."""
        plate = Plate()
        row = QHBoxLayout(plate)
        row.setContentsMargins(4, 4, 4, 4)
        row.setSpacing(2)
        for item in items:
            row.addWidget(item)
        line = QHBoxLayout()
        line.setContentsMargins(0, 0, 0, 0)
        line.addWidget(plate)
        line.addStretch(1)
        return line

    def buttons(self, langs=False):
        """Нижняя часть: найденное, мгновенные действия и готовые действия LOVI AI."""
        if self.foot is None:
            return
        old, fresh = self.foot, QWidget()
        box = QVBoxLayout(fresh)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(7)
        text = self.edit.toPlainText() if self.edit is not None else ""
        if self.deed:
            box.addLayout(self.capsule(action("stop", "Стоп", "Оставить текст как был", self.halt.emit)))
        else:
            line, used = None, 0
            for kind, shown, url in deeds.finds(text):
                said = {"open": "Открыть", "mail": "Написать", "phone": "Позвонить"}[kind]
                pair = self.capsule(
                    action(kind, elide(shown), f"{said}: {shown}",
                           lambda u=url: QDesktopServices.openUrl(QUrl(u))),
                    action("copy", "", f"Копировать: {shown}", lambda v=shown: self.copy(v, "Скопировано")))
                size = min(26, len(shown))
                if line is not None and used + size <= 22:   # два коротких встают рядом
                    line.insertWidget(1, pair.takeAt(0).widget())
                    used = 99
                else:
                    line, used = pair, size
                    box.addLayout(line)
            first = []
            if text:
                first.append(action("copy", "Копия", "Скопировать текст",
                                    lambda: self.copy(self.edit.toPlainText(), "Текст в буфере"), dark=True))
                first.append(action("line", "В строку", "Склеить в одну строку", self.one_line))
            ready = self.smart.get("refine")
            if ready:
                first.append(action("sharp", "Точнее" if ready == "go" else ready,
                                    "LOVI AI внимательно перечитает этот же кусок" if ready == "go"
                                    else "Докачать LOVI AI «глаз», чтобы он видел картинки",
                                    lambda: self.ask("refine")))
            first.append(action("again", "" if text or self.codes_found else "Ещё раз", "Обвести заново", self.redo))
            if text or self.codes_found:
                first.append(action("chat", "", "Перенести в чат LOVI AI", self.send_chat))
            box.addLayout(self.capsule(*first))
            if text and self.smart.get("think"):
                box.addLayout(self.capsule(*(self.tongues(text) if langs else self.templates(text))))
        spot = self.body.layout().indexOf(old)
        self.body.layout().removeWidget(old)
        old.hide()
        old.deleteLater()
        self.body.layout().insertWidget(spot, fresh)
        self.foot = fresh
        fresh.show()

    def templates(self, text):
        row = [action("lang", "Перевести", "На русский, казахский или английский", lambda: self.relay(True)),
               action("pencil", "Исправить", "Убрать ошибки и опечатки", lambda: self.ask("fix"))]
        if len(text) >= deeds.BRIEF:
            row.append(action("brief", "Кратко", "Сжать до пары предложений", lambda: self.ask("brief")))
        if self.past:
            row.append(action("back", "", "Вернуть прежний текст", self.undo))
        return row

    def tongues(self, text):
        now = deeds.language(text)
        return [*(action("lang", name, f"Перевести: {name}", lambda c=code: self.ask("to:" + c))
                  for code, name, _ in deeds.LANGS if code != now),
                action("back", "", "Назад", lambda: self.relay(False))]

    def relay(self, langs=False):
        """Кнопки сменились: карточка подгоняет высоту."""
        self.left = LIFE
        self.buttons(langs)
        self.appear()

    # --- готовые действия LOVI AI ---
    def ask(self, kind):
        self.want.emit(kind, self.edit.toPlainText() if self.edit is not None else "")

    def begin(self, kind):
        """Модель работает: текст на месте, приглушён; что она пишет, не показываем."""
        self.deed, self.waited = kind, 0.0
        self.title.setText(deeds.NAMES[kind.split(":")[0]][0])
        self.note.setText("LOVI AI, на этом компьютере")
        if self.edit is not None:
            self.edit.setReadOnly(True)
            self.ink(dim=True)
        self.relay()

    def end(self, text="", said=""):
        """Готово: новый текст, либо прежний и причина."""
        kind, self.deed = self.deed, ""
        if self.edit is None:   # раньше текста не было вовсе
            if text:
                return self.result(text, self.codes_found, self.copied, self.smart)
        else:
            self.edit.setReadOnly(False)
            self.ink()
        if text:
            self.past = self.edit.toPlainText()
            self.swap(text)
            said = said or self.lines(text) + (", в буфере" if self.copied else "")
        self.title.setText(deeds.NAMES[kind.split(":")[0]][1] if text else "Оставил как было")
        self.note.setText(said)
        self.relay()

    def swap(self, text):
        self.edit.blockSignals(True)
        self.edit.setPlainText(text)
        self.edit.blockSignals(False)
        self.fit()
        if self.copied:
            QApplication.clipboard().setText(text)

    def polish(self, text):
        """Тихое уточнение: меняем, только если человек ещё ничего не трогал."""
        if self.edit is None or self.deed or self.past or self.edit.toPlainText() != self.pure \
                or not self.isVisible() or self.edit.hasFocus() \
                or (self.copied and QApplication.clipboard().text() != self.pure):
            return
        self.pure = text
        self.swap(text)
        self.note.setText(self.lines(text) + ", уточнено")
        self.relay()

    def undo(self):
        text, self.past = self.past, ""
        self.swap(text)
        self.title.setText("Вернул")
        self.note.setText(self.lines(text))
        self.relay()

    def finish_build(self):
        self.busy, self.left = False, LIFE
        self.appear()
        self.timer.start(100)

    # --- действия ---
    def copy(self, value, said):
        QApplication.clipboard().setText(value)
        self.note.setText(said)

    def edited(self):
        self.left = LIFE
        if self.copied:
            QApplication.clipboard().setText(self.edit.toPlainText())

    def one_line(self):
        self.past = self.edit.toPlainText()
        self.swap(" ".join(self.past.split()))
        self.copy(self.edit.toPlainText(), "Склеил и скопировал")
        self.relay()

    def send_chat(self):
        text = self.edit.toPlainText() if self.edit is not None else ""
        for raw in self.codes_found:
            kind, rows, _ = engine.explain(raw)
            text += f"\n\nВ QR-коде ({kind}):\n" + "\n".join(f"{a}: {b}" for a, b in rows)
        self.dismiss()
        self.to_chat.emit(text.strip())

    def redo(self):
        self.dismiss()
        self.again.emit()

    def dismiss(self):
        if self.isVisible() or self.busy:
            self.closed.emit()
        self.deed = ""
        self.timer.stop()
        self.busy, self.moved, self.grab = False, False, None
        self.hide()

    # --- окно ---
    def appear(self):
        # новое тело добавлено в уже видимое окно: Qt покажет его только в следующем
        # такте, и до этого раскладка его не считает. Тогда окно встаёт в угол маленьким,
        # а потом растёт вниз за край экрана. Показываем тело сразу.
        self.body.show()
        self.outer.activate()
        self.adjustSize()
        self.show()
        self.place()
        self.raise_()
        self.update()
        QTimer.singleShot(0, self.place)    # и ещё раз, когда размер окончательно устоится

    def area(self):
        """Рабочая область экрана без панели задач: где карточка, где обвели или где курсор."""
        if self.moved:
            screen = QGuiApplication.screenAt(self.geometry().center())
        else:
            spot = getattr(self, "spot", None)
            screen = QGuiApplication.screenAt(spot) if spot is not None else None
            screen = screen or QGuiApplication.screenAt(QCursor.pos())
        return (screen or QGuiApplication.primaryScreen()).availableGeometry()

    def place(self):
        """В правый нижний угол, а если двигали — там, где оставили; целиком на экране."""
        if not self.isVisible():
            return
        area, w, h = self.area(), self.width(), self.height()
        if self.moved:
            x, y = self.x(), self.y()
        else:
            x, y = area.right() - w + 1, area.bottom() - h + 1
        x = max(area.left(), min(x, area.right() - w + 1))
        y = max(area.top(), min(y, area.bottom() - h + 1))
        if (x, y) != (self.x(), self.y()):
            self.move(x, y)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.place()

    def mousePressEvent(self, event):
        """Карточку можно утащить за любое пустое место."""
        if event.button() != Qt.LeftButton:
            return super().mousePressEvent(event)
        self.moved = True
        handle = self.windowHandle()
        if handle is not None and handle.startSystemMove():
            self.grab = None
        else:
            self.grab = event.globalPosition().toPoint() - self.pos()
        event.accept()

    def mouseMoveEvent(self, event):
        if self.grab is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self.grab)
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self.grab is not None:
            self.grab = None
            self.place()
        super().mouseReleaseEvent(event)

    def resting(self):
        return not (self.underMouse() or (self.edit is not None and self.edit.hasFocus()))

    def tick(self):
        if self.deed:   # ждём LOVI AI: карточка не тает, секунды идут
            self.waited += .1
            if self.waited >= 1:
                self.note.setText(f"LOVI AI, {int(self.waited)} с")
            return self.update()
        if self.resting():
            self.left -= .1
        if self.left <= 0:
            return self.dismiss()
        self.update()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.dismiss()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        body = QRectF(self.rect()).adjusted(PAD, PAD, -PAD, -PAD)
        p.setPen(Qt.NoPen)
        for spread, alpha in ((14, 5), (9, 8), (4, 14)):
            p.setBrush(QColor(0, 0, 0, alpha))
            p.drawRoundedRect(body.adjusted(-spread, -spread + 4, spread, spread + 4),
                              28 + spread, 28 + spread)
        p.setBrush(QColor(T["card"]))
        p.setPen(QPen(QColor(T["line"]), 1))
        p.drawRoundedRect(body, 28, 28)
        if self.deed:   # сколько осталось, модель не знает: огонёк просто ходит
            at = (1 - math.cos(self.waited * 2.4)) / 2
            wide = (body.width() - 52) * .28
            x = body.left() + 26 + (body.width() - 52 - wide) * at
            p.setPen(QPen(QColor(T["ac"]), 2.6, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(int(x), int(body.bottom() - 2), int(x + wide), int(body.bottom() - 2))
            return
        share = self.share if self.busy else max(0.0, self.left / LIFE)
        p.setPen(QPen(QColor(T["ac"]), 2.6, Qt.SolidLine, Qt.RoundCap))
        wide = (body.width() - 52) * share
        if wide > 1:
            p.drawLine(int(body.left() + 26), int(body.bottom() - 2),
                       int(body.left() + 26 + wide), int(body.bottom() - 2))
