"""Карточка «Вход в Windows по лицу» в настройках блокировки: пароль, запись лица, два жеста, включение."""
import math
import sys
import threading
import time

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from .. import prefs
from ..lock import glow
from ..account.parts import Field, Soft
from ..studio import face as letters
from ..toolparts import painter
from ..widgets import T, animate, label
from . import gestures, setup, store

ABOUT = ("На экране блокировки появится плитка «Вход по лицу». Пароль и PIN Windows остаются как были. "
         "Обычная камера отсеивает фото и видео, но не так надёжно, как инфракрасная.")
WORDS = {"blink": ("Моргни", "Двумя глазами или одним, как удобно"),
         "mouth": ("Открой рот", "Сначала закрой, потом открой пошире"),
         "done": ("Готово", "Сейчас Windows спросит разрешение"),
         "failed": ("Не получилось", "Проверь камеру и попробуй ещё раз")}


class Gestures(QWidget):
    """Два шага после записи лица: круг с камерой и что сделать."""

    def __init__(self, page, eye, closed):
        super().__init__(page)
        self.eye, self.closed = eye, closed
        self.steps, self.ok, self.over = gestures.Steps(), False, None
        self.born, self.shown, self.fill = time.monotonic(), 0.0, 0.0
        self.shine, self.ticked = glow.Shine(self), self.born
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Моргнуть и открыть рот")
        self.cancel = Soft("x", "Отмена", self.quit)
        self.cancel.setParent(self)
        self.cancel.adjustSize()
        self.choice = glow.Choice(self.shine.light, self)
        self.wide = 640
        self.zoom, self.aim = None, None       # что из кадра показываем в круге: x, y, сторона (точки кадра)
        eye.seen.connect(self.seen)
        eye.broke.connect(self.broke)
        self.clock = QTimer(self)
        self.clock.setInterval(16)
        self.clock.timeout.connect(self.tick)
        self.clock.start()
        eye.task = None
        eye.start()

    def stage(self):
        return "failed" if self.over and not self.ok else self.steps.stage

    def seen(self, shot):
        skin, image = shot.get("skin"), shot.get("image")
        if self.over or image is None:
            return
        self.wide = image.width()
        if skin is None:
            return self.shine.see(image, None)          # в темноте лица может и не быть видно
        points = skin * (image.width(), image.height())
        (left, top), (right, bottom) = points.min(0), points.max(0)
        side = min(max(right - left, bottom - top) * 1.7, image.width(), image.height())
        self.aim = (min(max((left + right) / 2, side / 2), image.width() - side / 2),
                    min(max((top + bottom) / 2, side / 2), image.height() - side / 2), side)
        self.shine.see(image, (left, top, right - left, bottom - top))
        if self.steps.update(points, shot.get("eyes")) == "done":
            self.ok, self.over = True, time.monotonic()

    def broke(self, _words):
        if not self.over:
            self.over = time.monotonic()

    def tick(self):
        now = time.monotonic()
        self.shown = min(self.shown + .06, 1.0)
        self.setAttribute(Qt.WA_OpaquePaintEvent, self.shown >= 1)
        if self.aim is not None:
            share = 1 - math.exp(-min(now - self.ticked, .1) * 7)
            self.zoom = self.aim if self.zoom is None else tuple(a + (b - a) * share for a, b in zip(self.zoom, self.aim))
        self.shine.tick(min(now - self.ticked, .1), not self.over)
        self.ticked = now
        goal = {"blink": 0.0, "mouth": .5, "done": 1.0}[self.steps.stage]
        self.fill += (goal - self.fill) * .15
        if not self.over and now - self.born > 40:
            self.over = now
        if self.over and self.ok and now - self.over > 1.1:
            return self.quit()
        self.update()

    def quit(self):
        if self.closed is None:
            return
        self.clock.stop()
        self.shine.off()
        self.eye.seen.disconnect(self.seen)
        self.eye.broke.disconnect(self.broke)
        closed, self.closed = self.closed, None
        closed(self.ok)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.quit()

    def circle(self):
        side = min(max(self.height() - 220, 180), 320, self.width() - 100)
        return QRectF((self.width() - side) / 2, max((self.height() - side - 160) / 2, 30), side, side)

    def resizeEvent(self, _):
        box = self.circle()
        x = (self.width() - self.choice.width() - 10 - self.cancel.width()) / 2
        y = min(box.bottom() + 100, self.height() - 48)
        self.choice.move(int(x), int(y + (40 - self.choice.height()) / 2))
        self.cancel.move(int(x + self.choice.width() + 10), int(y + (40 - self.cancel.height()) / 2))

    def paintEvent(self, _):
        p = painter(self)
        p.setOpacity(self.shown)
        p.fillRect(self.rect(), QColor(T["bg"]))
        box = self.circle()
        inner = box.adjusted(24, 24, -24, -24)
        round_ = QPainterPath()
        round_.addEllipse(inner)
        p.save()
        p.setClipPath(round_)
        p.fillPath(round_, QColor(T["card"]))
        frame = self.eye.preview
        if frame is not None:
            # кадр для сетей уже окна, поэтому точки лица переводим в точки кадра на экране
            k = frame.width() / self.wide
            if self.zoom is None:
                side = min(frame.width(), frame.height())
                x, y = frame.width() / 2, frame.height() / 2
            else:
                x, y, side = (v * k for v in self.zoom)
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.drawImage(inner, frame, QRectF(x - side / 2, y - side / 2, side, side))
        p.restore()
        stage = self.stage()
        good, idle = QColor("#5fd38d"), QColor(T["soft"])
        p.translate(box.center())
        radius = box.width() / 2
        for i in range(48):
            p.save()
            p.rotate(i * 7.5)
            colour = QColor("#ff8a70") if stage == "failed" else good if i < round(self.fill * 48) else idle
            p.setPen(QPen(colour, 3, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(0, -radius + 2), QPointF(0, -radius + 14))
            p.restore()
        p.resetTransform()
        title, under = WORDS[stage]
        wide = QRectF(16, box.bottom() + 16, self.width() - 32, 30)
        p.setPen(QColor(T["fg"]))
        p.setFont(letters(18, 800))
        p.drawText(wide, Qt.AlignCenter, title)
        p.setPen(QColor(T["mu"]))
        p.setFont(letters(12, 500))
        p.drawText(wide.translated(0, 34).adjusted(0, 0, 0, 10), Qt.AlignHCenter | Qt.TextWordWrap, under)


class Section(QObject):
    answered = Signal(str)          # ответ настройки с правами администратора

    def __init__(self, host, page, tone, parent=None):
        super().__init__(parent)
        self.window_ = host
        self.eye = self.over = None
        self.job, self.busy = None, False
        self.card = prefs.Card("face", "Вход в Windows по лицу", "Выключен", tone)
        self.card.gap(12)                # под шапкой нужен воздух, иначе поле прилипает к значку
        self.password = Field("lock", "Пароль учётной записи Windows", secret=True)
        self.password.input.returnPressed.connect(self.enable)
        self.card.add(self.password)
        self.card.gap(8)
        self.enable_btn = Soft("lock", "Проверить и включить", self.enable)
        self.card.add(self.enable_btn, Qt.AlignLeft)
        self.again_btn = Soft("face", "Записать заново", self.again)
        self.off_btn = Soft("trash", "Отключить", self.disable)
        self.row = prefs.Row("shield", "Плитка на экране блокировки", "Пароль и PIN работают как раньше", top=False)
        self.card.add(self.row)
        self.old_box = QWidget()
        column = QVBoxLayout(self.old_box)
        column.setContentsMargins(0, 10, 0, 0)
        column.setSpacing(8)
        old = label("На экране входа осталась прошлая версия LOVI", "muted")
        old.setWordWrap(True)
        column.addWidget(old)
        self.fresh_btn = Soft("again", "Обновить экран входа", self.update_copy)
        column.addWidget(self.fresh_btn, 0, Qt.AlignLeft)
        self.card.add(self.old_box)
        self.card.gap(14)                # кнопка не должна касаться линии следующей строки
        self.strict = store.strict()
        self.strict_row = prefs.SwitchRow("shield", "Строгая проверка", "Моргнуть и два действия наугад", self.strict)
        self.strict_row.toggled.connect(self.set_strict)
        self.card.add(self.strict_row)
        self.buttons = QWidget()
        pair = QHBoxLayout(self.buttons)
        pair.setContentsMargins(0, 8, 0, 0)
        pair.setSpacing(8)
        pair.addWidget(self.again_btn)
        pair.addWidget(self.off_btn)
        pair.addStretch(1)
        self.card.add(self.buttons)
        self.card.gap(8)
        self.message = label("", "muted")
        self.message.setWordWrap(True)
        self.message.hide()
        self.card.add(self.message)
        note = label(ABOUT, "muted")
        note.setWordWrap(True)
        self.card.gap(4)
        self.card.add(note)
        self.card.gap(10)
        page.addWidget(self.card)
        self.answered.connect(self._answer)
        self.retype = False
        self.refresh()

    def refresh(self):
        on = store.enabled()
        self.card.set_note("Включён" if on else "Выключен")
        self.row.setVisible(on and not self.retype)
        self.buttons.setVisible(on and not self.retype)
        stale = on and not self.retype and store.stale()
        self.old_box.setVisible(stale)
        self.password.setVisible(not on or self.retype)
        self.enable_btn.setVisible(not on or self.retype)
        for item in (self.enable_btn, self.again_btn, self.off_btn, self.strict_row, self.fresh_btn):
            item.setEnabled(not self.busy)

    def set_strict(self, on):
        """Пока вход выключен, выбор просто ждёт включения; у включённого меняем запись (нужны права)."""
        self.strict = on
        if store.enabled() and not self.retype and not self.busy:
            self._send({"action": "strict", "strict": on}, "Меняю. Windows попросит разрешение…")

    def _show_strict(self, on):
        row = self.strict_row
        row.blockSignals(True)
        row.setChecked(on)
        row.t = float(on)
        row.blockSignals(False)
        row.update()

    def say(self, words):
        self.message.setText(words)
        self.message.setVisible(bool(words))

    def again(self):
        """Лицо записывается заново вместе с паролем: он нужен, чтобы настройка сохранилась."""
        self.retype = True
        self.refresh()
        self.password.input.setFocus()

    def enable(self):
        if self.busy or self.over is not None:
            return
        secret = self.password.input.text()
        try:
            user = setup.account()
            good = bool(secret) and setup.check_password(user, secret)
        except (OSError, AttributeError):
            return self.say("Не получилось проверить пароль на этом компьютере.")
        self.password.mark(not good)
        if not good:
            return self.say("Это не пароль учётной записи Windows. PIN-код здесь не подойдёт." if secret
                            else "Введи пароль учётной записи Windows.")
        self.say("")
        from ..visor import engine as visor
        self.job = {"action": "on", "user": user, "password": secret,
                    "camera": visor.settings_of(self.window_)["camera"], "strict": self.strict}
        self._record()

    # --- запись лица и два жеста ---
    def _show(self, widget):
        sheet = self.window_.sheet
        self.over = widget
        widget.setGeometry(sheet.rect())
        sheet.installEventFilter(self)
        widget.show()
        widget.raise_()
        widget.setFocus()

    def _record(self):
        from ..lock import camera
        from ..visor.faceid import FaceID
        self.eye = camera.Eye(self.window_, self)
        self.eye.seen.connect(self._seen)
        self._show(FaceID(self.window_.sheet, self.eye, self._recorded))

    def _seen(self, shot):
        if shot.get("enrolled") and self.job is not None:
            self.job.update(owner=shot["enrolled"], views=shot.get("views") or [])

    def _recorded(self):
        self._drop()
        if self.job is None or "owner" not in self.job:
            return self.cancel()
        self.eye.stop()
        self._show(Gestures(self.window_.sheet, self.eye, self._gestured))

    def _gestured(self, ok):
        self._drop()
        job = self.job
        self.cancel()
        if ok and job is not None:
            self._send(job, "Включаю. Windows попросит разрешение…")

    def _drop(self):
        widget, self.over = self.over, None
        self.window_.sheet.removeEventFilter(self)
        if widget is not None:
            widget.hide()
            widget.deleteLater()
        self.window_.sheet.setFocus()

    def cancel(self):
        if self.over is not None:
            widget = self.over
            self.job = None
            widget.quit()
        eye, self.eye = self.eye, None
        if eye is not None:
            eye.stop()
            eye.deleteLater()
        self.job = None

    def update_copy(self):
        if not self.busy:
            self._send({"action": "refresh"}, "Обновляю. Windows попросит разрешение…")

    def disable(self):
        if not self.busy:
            self._send({"action": "off"}, "Отключаю. Windows попросит разрешение…")

    def _send(self, job, words):
        self.busy = True
        self.say(words)
        self.refresh()
        self.last = job["action"]

        def work():
            try:
                answer = setup.elevate(job)
            except Exception as error:
                answer = str(error)
            self.answered.emit(answer)
        threading.Thread(target=work, daemon=True).start()

    def _answer(self, words):
        self.busy = False
        if self.last == "strict":
            if words:                       # не вышло: тумблер возвращается как было
                self.strict = store.strict()
                self._show_strict(self.strict)
            else:
                words = "Готово."
        elif self.last == "refresh":
            words = words or "Готово: экран входа обновлён."
        elif not words:
            self.retype = False
            self.password.input.clear()
            words = ("Готово. Заблокируй компьютер (Win+L), нажми любую клавишу и посмотри в камеру."
                     if self.last == "on" else "Отключено, плитки на экране блокировки больше нет.")
        self.say(words)
        self.refresh()

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Resize and self.over is not None:
            self.over.setGeometry(obj.rect())
        return False
