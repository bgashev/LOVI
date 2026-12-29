"""Раздел «LOVI ID» в настройках: пропуск с аватаркой, имя, почта, пароль, выход."""
import math
import time

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, QSize, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QConicalGradient, QFont, QIcon, QPainter, QPen, QPixmap, QRadialGradient
from PySide6.QtWidgets import (QAbstractButton, QFileDialog, QGraphicsOpacityEffect, QHBoxLayout, QLineEdit, QVBoxLayout,
                               QWidget)

from .. import pace
from .. import tips, typeface, voiceparts
from ..llm import lens
from ..parts import font
from ..prefs import kit
from ..widgets import T, animate, label, reduced_motion
from . import PASSWORD, api, face, later, session
from .codeboxes import CodeBoxes
from .crop import CropVeil, load
from .gate import EMAIL

WIDTH = 560


class CardKey(QAbstractButton):
    """Круглая кнопка на пропуске: сфотографировать, убрать, переименовать."""

    def __init__(self, icon, tip, parent, slot):
        super().__init__(parent)
        self.icon_name = icon
        self.setFixedSize(40, 40)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.setToolTip(tip)
        tips.own(self)        # подсказка — аккуратная капсула, а не системный прямоугольник
        self.setAccessibleName(tip)
        self.clicked.connect(lambda _=False: slot())

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        hot = self.underMouse() or self.hasFocus()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 90, 99, 80) if hot and self.icon_name == "trash" else kit.ink("fg", .2 if hot else .08))
        p.drawEllipse(self.rect())
        lens.draw(p, self.icon_name, QPointF(20, 20), 17, kit.ink("fg", 1.0 if hot else .8))


class NameEdit(QLineEdit):
    """Имя правится прямо на пропуске: Enter или щелчок мимо сохраняют, Esc оставляет как было."""
    ended = Signal(bool)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            return self.ended.emit(False)
        super().keyPressEvent(event)


class IdCard(QWidget):
    """Пропуск: аватарка, имя и почта. Щелчок по фото меняет его, по имени — переименовывает.
    Свет на карточке тянется за курсором."""
    clicked = Signal()
    dropped = Signal()          # убрать фото
    named = Signal(str)
    HIGH, SPOT = 176, QRectF(38, 40, 96, 96)

    def __init__(self):
        super().__init__()
        self.name, self.email, self.pix = "", "", None
        self.old, self.mix = None, 1.0            # прежнее фото и ход смены
        self.lit, self.light, self.aim = 0.0, QPointF(68, 68), None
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
        self.clock = QTimer(self)
        pace.tune(self.clock)
        self.clock.timeout.connect(self.glide)
        self.stamp = 0.0
        self.aurora = QTimer(self)                 # сияние и кольцо живут, пока карточку видно
        pace.tune(self.aurora)
        self.aurora.timeout.connect(self.update)
        self.setFixedHeight(self.HIGH)
        self.setMouseTracking(True)
        self.edit = NameEdit(self)
        self.edit.setMaxLength(60)
        self.edit.setAccessibleName("Имя")
        self.edit.hide()
        self.edit.returnPressed.connect(lambda: self.finish(True))
        self.edit.editingFinished.connect(lambda: self.finish(True))
        self.edit.ended.connect(self.finish)
        self.photo = CardKey("camera", "Загрузить фото", self, self.clicked.emit)
        self.bin = CardKey("trash", "Удалить фото", self, self.dropped.emit)
        self.pen = CardKey("pencil", "Изменить имя", self, self.rename)

    def show_who(self, name, email, pix, before=None):
        """before — фото, что было на карточке до перестройки: новое проявится поверх него."""
        self.name, self.email, self.pix = name, email, pix
        self.bin.setVisible(pix is not None)
        same = (before is None) == (pix is None) and (
            pix is None or before.cacheKey() == pix.cacheKey())
        if same:
            self.mix = 1.0
        else:
            self.old, self.mix = before, 0.0
            self.fade.start()
        self.place()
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

    # --- имя ---
    def name_box(self):
        return QRectF(164, 58, self.width() - 164 - 176, 34)

    def rename(self):
        box = self.name_box().toRect()
        self.edit.setStyleSheet(f"QLineEdit {{ background: transparent; color: {T['fg']}; border: none; "
                                f"border-bottom: 2px solid {T['ac']}; border-radius: 0; padding: 0; "
                                f"font-family: '{typeface.DISPLAY}'; font-size: 22px; font-weight: 800; }}")
        self.edit.setText(self.name)
        self.edit.setGeometry(box)
        self.edit.show()
        self.edit.setFocus()
        self.edit.selectAll()
        self.pen.hide()
        self.update()

    def finish(self, keep):
        if self.edit.isHidden():
            return
        text = self.edit.text().strip()
        self.edit.hide()
        self.pen.show()
        if keep and text and text != self.name:
            self.name = text
            self.named.emit(text)
        self.place()
        self.update()

    # --- мышь и свет ---
    def place(self):
        y, right = (self.HIGH - 40) // 2, self.width() - 28 - 40
        self.bin.move(right, y)                  # без фото корзины нет: камера встаёт на её место
        right -= 48 if self.pix is not None else 0
        self.photo.move(right, y)
        self.pen.move(right - 48, y)

    def resizeEvent(self, _):
        self.place()

    def showEvent(self, event):
        if not reduced_motion():
            self.aurora.start()
        super().showEvent(event)

    def hideEvent(self, event):
        self.aurora.stop()
        super().hideEvent(event)

    def mouseMoveEvent(self, event):
        spot = event.position()
        self.aim = spot
        self.setCursor(Qt.PointingHandCursor if self.SPOT.contains(spot) else
                       Qt.IBeamCursor if self.name_box().contains(spot) else Qt.ArrowCursor)
        self.setToolTip("Загрузить фото" if self.SPOT.contains(spot) else "")
        self.wake()

    def leaveEvent(self, _):
        self.aim = None
        self.wake()

    def wake(self):
        if not reduced_motion() and not self.clock.isActive():
            self.stamp = time.monotonic()
            self.clock.start()

    def glide(self):
        now = time.monotonic()
        passed, self.stamp = min(.05, now - self.stamp), now
        goal = self.aim or self.SPOT.center()
        over = 1.0 if self.aim is not None and self.SPOT.contains(self.aim) else 0.0
        k = 1 - math.exp(-passed * 6)
        self.light += (goal - self.light) * k
        self.lit += (over - self.lit) * (1 - math.exp(-passed * 14))
        self.update()
        if (goal - self.light).manhattanLength() < .5 and abs(over - self.lit) < .01:
            self.light, self.lit = QPointF(goal), over
            self.clock.stop()

    def mouseReleaseEvent(self, event):
        if self.SPOT.contains(event.position()):
            self.clicked.emit()
        elif self.name_box().contains(event.position()):
            self.rename()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        card = QRectF(self.rect())
        p.setPen(Qt.NoPen)
        # «Аврора»: ровная карточка, по углам медленно плывёт цветное сияние, вокруг фото крутится кольцо (30 дек 2026)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(card, 30, 30)
        now = 0.0 if reduced_motion() else time.monotonic()
        drift = math.sin(now * .35)
        for centre, colour in ((QPointF(70 + 70 * drift, 6 + 30 * drift), QColor(143, 145, 255)),
                               (QPointF(card.right() - 80 - 70 * drift, card.bottom() + 16 - 30 * drift), QColor(255, 122, 168))):
            glow = QRadialGradient(centre, 260)
            for at, alpha in ((0, 100), (.5, 40), (1, 0)):
                colour.setAlpha(alpha)
                glow.setColorAt(at, colour)
            p.setBrush(glow)
            p.drawRoundedRect(card, 30, 30)
        ring = QConicalGradient(self.SPOT.center(), -(now % 6) * 60)
        for at, colour in ((0, "#8F91FF"), (.33, "#FF7AA8"), (.66, "#FFC06A"), (1, "#8F91FF")):
            ring.setColorAt(at, QColor(colour))
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(ring, 3))
        p.drawEllipse(self.SPOT.adjusted(-7, -7, 7, 7))
        p.setPen(Qt.NoPen)
        spot = self.SPOT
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
            halo = QColor(T["fg"])   # круг расходится от фото
            halo.setAlpha(int(110 * (1.0 - self.mix)))
            p.setPen(QPen(halo, 2))
            p.setBrush(Qt.NoBrush)
            spread = 6 * self.mix
            p.drawEllipse(spot.adjusted(-spread, -spread, spread, spread))
            p.setPen(Qt.NoPen)
        else:
            face.paint_face(p, spot, self.name, self.pix)
        if self.lit > .01:                       # под курсором фото темнеет и показывает камеру
            shade = QColor(0, 0, 0, round(120 * self.lit))
            if self.pix is None:                 # буква под камерой не просвечивает
                shade = kit.ink("soft", self.lit)
            p.setBrush(shade)
            p.drawEllipse(spot)
            p.setOpacity(self.lit)
            lens.draw(p, "camera", spot.center(), 24, QColor("#FFFFFF"))
            p.setOpacity(1.0)
        if self.turn.state() == QVariantAnimation.Running:
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["fg"]), 2.4, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(spot.adjusted(-13, -13, 13, 13), -int(self.turn.currentValue() * 16), 100 * 16)
        box = self.name_box()
        if self.edit.isHidden():
            p.setPen(QColor(T["fg"]))
            p.setFont(typeface.display(22, QFont.Black))
            p.drawText(box, Qt.AlignVCenter | Qt.AlignLeft,
                       p.fontMetrics().elidedText(self.name or "Без имени", Qt.ElideRight, int(box.width())))
        p.setFont(typeface.display(13, QFont.Bold))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(box.left(), box.bottom() + 2, box.width(), 22), Qt.AlignVCenter | Qt.AlignLeft,
                   p.fontMetrics().elidedText(self.email, Qt.ElideRight, int(box.width())))


class Path(QAbstractButton):
    """Строка-кнопка: значок, что это и нынешнее значение, справа стрелка. Нажимается целиком."""

    def __init__(self, icon, name, value, slot, top=True, bad=False):
        super().__init__()
        self.icon_key, self.value, self.top, self.bad = icon, value, top, bad
        self.setText(name)
        self.setAccessibleName(f"{name}. {value}")
        self.setFixedHeight(62)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.lit, self.anim = 0.0, None
        self.clicked.connect(lambda _=False: slot())

    def light(self, on):
        if self.anim:
            try:
                self.anim.stop()
            except RuntimeError:
                pass
        self.anim = animate(self, self.lit, float(on), 180, self.shine)

    def shine(self, value):
        self.lit = value
        self.update()

    def enterEvent(self, _):
        self.light(True)

    def leaveEvent(self, _):
        self.light(False)

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.light(event.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason))

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.light(False)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        if self.top:
            line = kit.ink("fg", .09 * (1 - self.lit))
            p.fillRect(0, 0, self.width(), 1, line)
        if self.lit:                              # подсветка чуть шире строки
            p.setPen(Qt.NoPen)
            p.setBrush(kit.ink("bad" if self.bad else "fg", .07 * self.lit))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(0, 3, 0, -3), 16, 16)
        x = 8 * self.lit
        tone = QColor(T["bad"]) if self.bad else None
        p.setPen(Qt.NoPen)
        fill = QColor(tone) if tone else voiceparts.fill()
        if tone:
            fill.setAlphaF(.14)
        p.setBrush(fill)
        p.drawRoundedRect(QRectF(x, 14, 34, 34), 11, 11)
        kit.draw_icon(p, self.icon_key, x + 8.5, 22.5, 17, "bad" if self.bad else "fg")
        p.setPen(tone or QColor(T["fg"]))
        p.setFont(font(14))
        room = self.width() - 46 - 40
        two = bool(self.value)
        p.drawText(QRectF(x + 46, 11 if two else 0, room, 21 if two else self.height()), Qt.AlignLeft | Qt.AlignVCenter, self.text())
        if two:
            p.setPen(QColor(T["mu"]))
            p.setFont(font(12, False))
            p.drawText(QRectF(x + 46, 32, room, 18), Qt.AlignLeft | Qt.AlignVCenter,
                       p.fontMetrics().elidedText(self.value, Qt.ElideMiddle, int(room)))
        lens.draw(p, "right", QPointF(self.width() - 16 + 2 * self.lit, self.height() / 2), 15,
                  tone or kit.ink("fg", .35 + .5 * self.lit))


class AccountPage(QWidget):
    sign_in = Signal()   # открыть окно входа
    left = Signal()      # вышли или удалили аккаунт
    open_models = Signal()   # перейти к списку моделей
    open_devices = Signal()  # «Удалённое управление»
    devices_now = None       # функция: строка вроде «3, на связи 2»
    make_pin = Signal()      # задать или сменить PIN
    remote = None            # функция: служба удалённого управления или None
    leaving = None           # что сделать на сервере до выхода (из фона)
    models_size = None       # функция: строка вроде «13,8 ГБ»

    def __init__(self):
        super().__init__()
        self.setFixedWidth(WIDTH)
        self.setFixedHeight(682)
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

    models_row = None

    def models_counted(self):
        """Модели посчитаны: строка показывает настоящий вес, а не тот, что был до подсчёта."""
        try:
            self.models_row.value = self.models_size() or "Пока нет"
            self.models_row.setAccessibleName(f"{self.models_row.text()}. {self.models_row.value}")
            self.models_row.update()
        except (AttributeError, RuntimeError):          # раздел ещё не собран или уже пересобран
            pass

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

    def _main(self, box, who):
        box.setSpacing(12)
        self.card = IdCard()
        now = face.picture()
        self.card.show_who(who.get("name") or "", who.get("email") or "", now, self.shown)
        self.shown = now
        self.card.clicked.connect(self.pick)
        self.card.dropped.connect(lambda: self.picture(None))
        self.card.named.connect(self.save_name)
        box.addWidget(self.card)
        safe = kit.Card("shield", "", header=False)
        safe.add(Path("mail", "Почта", who.get("email") or "", lambda: self.go("email"), top=False))
        safe.add(Path("key", "Пароль", "Код для смены придёт на почту", self.start_password))
        size = self.models_size() if callable(self.models_size) else ""
        self.models_row = Path("chip", "AI Модели", size or "Пока нет", self.open_models.emit)
        safe.add(self.models_row)
        box.addWidget(safe)
        self._remote(box)
        leave = kit.Card("exit", "", header=False)
        leave.add(Path("exit", "Выйти из аккаунта", "", self.sign_out, top=False))
        leave.add(Path("bin", "Удалить аккаунт", "", lambda: self.go("delete"), bad=True))
        box.addWidget(leave)

    @staticmethod
    def _sign(name):
        """Значок для кнопки переключателя."""
        from ..hotkey import art
        shot = QPixmap(56, 56)
        shot.fill(Qt.transparent)
        p = QPainter(shot)
        p.setRenderHint(QPainter.Antialiasing)
        if name in art.PATHS:
            art.sign(p, name, QRectF(4, 4, 48, 48), T["fg"], 2.2)
        else:
            kit.draw_icon(p, name, 4, 4, 48, "fg")
        p.end()
        return shot

    def _remote(self, box):
        """Удалённое управление: PIN, когда его спрашивать и пускает ли этот компьютер."""
        service = self.remote() if callable(self.remote) else None
        if service is None or not service.devices:
            return
        card = kit.Card("pc", "", header=False)
        card.add(Path("pin", "PIN удалённого управления", "Задан, действует на всех твоих компьютерах" if service.gate else "Не задан. Создай, чтобы видеть другие компьютеры и управлять ими", self.make_pin.emit, top=False))
        if service.gate:
            ask = voiceparts.Segments([("0", "Каждый раз"), ("15", "15 мин"), ("x", "После выхода")], str(service.host.settings.get("remote_ask", "15")), 112, 34, True)
            ask.changed.connect(lambda key: service.host.set_option("remote_ask", key))
            for item, icon in zip(ask.buttons, ("again", "clock", "exit")):      # значок слева от слов
                item.setIcon(QIcon(self._sign(icon)))
                item.setIconSize(QSize(14, 14))
            card.add(kit.Row("clock", "Спрашивать", None, ask))
            allow = kit.SwitchRow("shield", "Этим компьютером можно управлять", "Выключишь, и другие увидят только статус", service.allowed)
            allow.toggled.connect(service.allow)
            card.add(allow)
            line = self.devices_now() if callable(self.devices_now) else ""
            card.add(Path("pc", "Мои компьютеры", line, self.open_devices.emit))
        box.addWidget(card)

    def _step(self, box, icon, title, text, tone=None):
        """Шаг (почта, пароль, удаление): та же плашка, что в остальных настройках."""
        card = kit.Card(icon, title, text, tone)
        card.body.setContentsMargins(18, 14, 18, 18)
        card.body.setSpacing(12)
        box.addWidget(card)
        return card.body

    def _finish_row(self, box, text, slot):
        self._row(box, face.ink(text, slot), self._glass("Отмена", lambda: self.go("")), None)

    def _email(self, box, who):
        box = self._step(box, "mail", "Новая почта", "Пришлём код для подтверждения.")
        self._field(box, "email", "новая@почта.kz").returnPressed.connect(self.send_email)
        self._finish_row(box, "Получить код", self.send_email)

    def _email_code(self, box, who):
        box = self._step(box, "mail", "Коды из писем", f"Код с новой почты {self.new_email}. Пришло и на старую — введи оба.")
        for caption in ("С новой почты", "Со старой, если пришёл"):
            box.addWidget(label(caption, "muted"))
            codes = CodeBoxes()
            box.addWidget(codes, 0, Qt.AlignLeft)
            self.codes.append(codes)
        self._finish_row(box, "Подтвердить", self.confirm_email)

    def _pass(self, box, who):
        box = self._step(box, "key", "Новый пароль", f"Код отправили на {who.get('email')}.")
        codes = CodeBoxes()
        box.addWidget(codes, 0, Qt.AlignLeft)
        self.codes.append(codes)
        self._field(box, "pass", f"не меньше {PASSWORD} знаков", True)
        self._finish_row(box, "Сменить пароль", self.confirm_password)

    def _delete(self, box, who):
        box = self._step(box, "bin", "Удалить аккаунт", "Имя, почта и аватарка сотрутся с сервера насовсем. "
                         "Файлы на компьютере останутся.", T["bad"])
        self._field(box, "pass", "Пароль для подтверждения", True).returnPressed.connect(self.delete)
        self._finish_row(box, "Удалить навсегда", self.delete)

    # --- действия ----------------------------------------------------------
    def go(self, flow, message=""):
        moved = flow != self.flow
        self.flow, self.message = flow, message
        self.build()
        if moved and self.isVisible() and not reduced_motion():
            self.arrive()

    def arrive(self):
        """Новый шаг проступает снизу, а не выскакивает."""
        body = self.body
        veil = QGraphicsOpacityEffect(body)
        veil.setOpacity(0.0)
        body.setGraphicsEffect(veil)
        home = body.pos()

        def step(value):
            if self.body is body:
                veil.setOpacity(value)
                body.move(home.x(), home.y() + round(16 * (1 - value)))

        def done():
            if self.body is body:
                body.setGraphicsEffect(None)
                body.move(home)

        self.coming = animate(self, 0.0, 1.0, 300, step, done=done)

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

    def save_name(self, name):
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

        def work():
            if callable(self.leaving):
                self.leaving()
            session.sign_out()

        self.run(work, done)

    def delete(self):
        password = self.fields["pass"].text()
        if not password:
            return self.say("Введи пароль.")

        def done(_):
            self.refresh()
            self.left.emit()

        self.run(lambda: session.delete(password), done)
