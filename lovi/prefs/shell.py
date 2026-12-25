"""Окно настроек: матовая колонка разделов, крупный заголовок с рисунком и прокрутка."""
import math
import time

from PySide6.QtCore import (QEasingCurve, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer,
                            QVariantAnimation)
from PySide6.QtGui import (QColor, QFontMetricsF, QPainter, QPainterPath, QPen, QPixmap,
                           QRadialGradient, QRegion)
from PySide6.QtWidgets import (QAbstractButton, QFrame, QGraphicsOpacityEffect, QHBoxLayout,
                               QLabel, QLayout, QScrollArea, QSpacerItem, QVBoxLayout, QWidget)

from .. import pace
from ..typeface import DISPLAY
from ..parts import font
from .. import voiceparts
from ..signature import Signature
from ..widgets import T, animate, button, window_shape
from . import kit

NAV, LEFT, TOP = 212, 264, 198
ART = 150   # большой бейдж раздела слева от заголовка: главный элемент шапки
HEAD = LEFT + ART + 26   # заголовок и подпись стоят правее бейджа
OPEN_MS, CLOSE_MS = 240, 180
# название раздела: значок, заголовок, подзаголовок
PAGES = {
    "LOVI ID": ("user", "LOVI ID", "Один аккаунт на все программы LOVI."),
    "Тема": ("theme", "Внешний вид", "Тема, цвет программы и значки файлов."),
    "Папка": ("folder", "Куда складывать", "Всё скачанное и сделанное ложится сюда."),
    "Трей": ("tray", "Всегда под рукой", "LOVI живёт у часов и замечает ссылки и скриншоты."),
    "Drop": ("drop", "Drop", "Быстрая отправка из любого места, пока LOVI запущена."),
    "AI Модели": ("box", "AI Модели", "Что скачано на этот компьютер и сколько весит."),
    "Система": ("system", "Система", "Версия программы, загрузчики и то, как она работает."),
}


class Columns(QVBoxLayout):
    """Строки настроек сверху вниз; на широком окне — в два столбца, а не во всю ширину монитора.
    Порядок сохраняется: первая половина слева, вторая справа; рвём по промежуткам между блоками."""
    WIDE, GAP, ONE = 980, 40, 900   # от какой ширины два столбца, зазор, предел одиночного блока

    def items(self):
        return [self.itemAt(i) for i in range(self.count())]

    def two(self, width):
        real = [i for i in self.items() if not isinstance(i, QSpacerItem)]
        return width >= self.WIDE and len(real) > 1

    def high(self, item, width):
        if item.hasHeightForWidth():
            return item.heightForWidth(width)
        return item.sizeHint().height()

    def split(self, width):
        """(слева, справа) — списки элементов; индекс разрыва выбираем по высоте."""
        items = self.items()
        heights = [self.high(i, width) for i in items]
        total, run, best, mark = sum(heights), 0, 0, None
        cuts = []
        for n, h in enumerate(heights):
            run += h
            gap = isinstance(items[n], QSpacerItem) or isinstance(items[min(n + 1, len(items) - 1)],
                                                                  QSpacerItem)
            cuts.append((abs(run - total / 2), n + 1, gap))
        near = [c for c in cuts if c[2] and c[0] < total * .22] or cuts
        cut = min(near)[1]
        return items[:cut], items[cut:]

    def column(self, items, x, width, top):
        y = top
        for item in items:
            h = self.high(item, width)
            w = width
            if item.alignment() & Qt.AlignHCenter:
                w = min(width, item.sizeHint().width())
                item.setGeometry(QRect(x + (width - w) // 2, y, w, h))
            else:
                if item.alignment() & Qt.AlignLeft:
                    w = min(width, item.sizeHint().width())
                item.setGeometry(QRect(x, y, w, h))
            y += h + self.spacing()
        return y - top

    def setGeometry(self, rect):
        QLayout.setGeometry(self, rect)
        width = rect.width()
        if not self.two(width):
            real = [i for i in self.items() if not isinstance(i, QSpacerItem)]
            if len(real) == 1 and width > self.ONE:   # один длинный блок: не растягиваем до края
                width = self.ONE
            self.column(self.items(), rect.x(), width, rect.y())
            return
        each = (width - self.GAP) // 2
        left, right = self.split(each)
        self.column(left, rect.x(), each, rect.y())
        self.column(right, rect.x() + each + self.GAP, each, rect.y())

    known = None

    def invalidate(self):
        self.known = None
        super().invalidate()

    def heightForWidth(self, width):
        """Qt спрашивает высоту десятки раз за один размер окна: считаем раз, пока строки те же."""
        if self.known is None:
            self.known = {}
        if width not in self.known:
            if len(self.known) > 40:
                self.known.clear()
            self.known[width] = self.measure(width)
        return self.known[width]

    def measure(self, width):
        if not self.two(width):
            return sum(self.high(i, min(width, self.ONE) if self.count() < 3 else width)
                       + self.spacing() for i in self.items())
        each = (width - self.GAP) // 2
        left, right = self.split(each)
        return max(sum(self.high(i, each) + self.spacing() for i in side) for side in (left, right))

    def hasHeightForWidth(self):
        return True

    def minimumHeightForWidth(self, width):
        return self.heightForWidth(width)

    def sizeHint(self):
        return QSize(320, sum(i.sizeHint().height() + self.spacing() for i in self.items()))

    def minimumSize(self):
        return QSize(320, 0)


class NavItem(QAbstractButton):
    def __init__(self, icon, name, parent):
        super().__init__(parent)
        self.icon_key, self.status = icon, lambda: ""
        self.setText(name)
        self.setAccessibleName(name)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Up, Qt.Key_Down):
            event.ignore()  # стрелки листают разделы
        else:
            super().keyPressEvent(event)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing
                         | QPainter.SmoothPixmapTransform)
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if self.isChecked():   # выбранный: светлая плашка и тонкий контур вполсилы акцента
            glass = QColor(T["card"])
            glass.setAlphaF(.7)
            p.setPen(voiceparts.pick())
            p.setBrush(glass)
            p.drawRoundedRect(box, 14, 14)
        elif self.underMouse() or self.hasFocus():
            p.setPen(QPen(QColor(T["fg"]), 1.5) if self.hasFocus() else Qt.NoPen)
            p.setBrush(kit.ink("fg", .05))
            p.drawRoundedRect(box, 14, 14)
        # значок раздела: матовое стекло, уменьшенное до 31 px; чуть сдвигается под мышью
        shift = 1.5 if self.isChecked() or self.underMouse() else 0.0
        # в меню — только стеклянная плашка: цветные кружки у семи строк подряд рябили
        side = 37
        plate = QRectF(12 - shift, (self.height() - side) / 2 + shift / 2, side, side)
        p.setPen(QPen(kit.ink("fg", .26), 1.7))   # только контур, без заливки: тоньше не видно
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(plate, 12, 12)
        kit.draw_icon(p, self.icon_key, plate.x() + 9, plate.y() + 9, 19, "fg")
        status = self.status()
        room = self.width() - 65
        p.setPen(QColor(T["fg"]))
        p.setFont(font(13))
        metrics = QFontMetricsF(p.font())
        p.drawText(QPointF(60, 22 if status else 30), metrics.elidedText(self.text(), Qt.ElideRight, room))
        if status:
            p.setPen(QColor(T["mu"]))
            p.setFont(font(11, False))
            p.drawText(QPointF(60, 38), QFontMetricsF(p.font()).elidedText(status, Qt.ElideRight, room))


class BackButton(QAbstractButton):
    """«Назад к программе» над списком разделов: единственный выход из настроек."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setText("Назад к программе")
        self.setAccessibleName("Назад к программе")
        self.setToolTip("Esc")
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover)
        self.nudge = 0.0
        self.move_to = QVariantAnimation(self)
        self.move_to.setDuration(220)
        self.move_to.setEasingCurve(QEasingCurve.OutCubic)
        self.move_to.valueChanged.connect(self.step)

    def step(self, value):
        self.nudge = value
        self.update()

    def enterEvent(self, event):
        self.move_to.stop()
        self.move_to.setStartValue(self.nudge)
        self.move_to.setEndValue(1.0)
        self.move_to.start()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.move_to.stop()
        self.move_to.setStartValue(self.nudge)
        self.move_to.setEndValue(0.0)
        self.move_to.start()
        super().leaveEvent(event)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        box = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        p.setPen(QPen(QColor(T["fg"]), 1.5) if self.hasFocus() else Qt.NoPen)
        p.setBrush(kit.ink("fg", .12 if self.underMouse() else .07))
        p.drawRoundedRect(box, 12, 12)
        x = 18 - 3 * self.nudge
        p.setPen(QPen(QColor(T["fg"]), 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPolyline([QPointF(x + 5, self.height() / 2 - 6), QPointF(x, self.height() / 2),
                        QPointF(x + 5, self.height() / 2 + 6)])
        p.drawLine(QPointF(x, self.height() / 2), QPointF(x + 12, self.height() / 2))
        p.setPen(QColor(T["fg"]))
        p.setFont(font(13))
        p.drawText(QRectF(42, 0, self.width() - 46, self.height()), Qt.AlignVCenter, self.text())


class PrefsWindow(QWidget):
    """Настройки на всё окно программы, раскрываются кругом из шестерёнки."""

    def __init__(self, parent, on_close=None):
        super().__init__(parent)
        self.opened, self.progress, self.index = False, 0.0, 0
        self.anim = self.page_anim = self.glow_anim = None
        self.source = QPointF(105, 27)    # центр шестерёнки
        self.on_close = on_close
        self.pages, self.items, self.keys = [], [], []
        self.drawn, self.glow_at, self.ticks = 1.0, 0.0, 0
        self.snap = None
        self.heading = QLabel(self)
        self.heading.setObjectName("prefsHead")
        self.under = QLabel(self)
        self.under.setObjectName("muted")
        self.under.setWordWrap(True)
        self.under.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.close_btn = BackButton(self)
        self.close_btn.clicked.connect(lambda: self.set_open(False))
        self.version = Signature(self)  # внизу колонки
        self.clock = QTimer(self)
        pace.tune(self.clock)
        self.clock.setTimerType(Qt.PreciseTimer)
        self.last = 0.0
        self.clock.timeout.connect(self.tick)
        self.setFocusPolicy(Qt.StrongFocus)
        self.hide()

    # --- разделы ---
    def add_page(self, name):
        """Новый раздел; возвращает колонку, куда складывать содержимое."""
        icon = PAGES[name][0]
        area = QScrollArea(self)
        area.setObjectName("prefsArea")
        area.setFrameShape(QFrame.NoFrame)
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        area.setStyleSheet("QScrollArea#prefsArea, QWidget#prefsPage {background: transparent;}")
        area.viewport().setAutoFillBackground(False)
        page = QWidget()
        page.setObjectName("prefsPage")
        column = QVBoxLayout(page)
        column.setContentsMargins(0, 0, 6, 0)
        column.setSpacing(0)
        content = Columns()
        content.setSpacing(12)   # между карточками-блоками
        column.addLayout(content)
        column.addStretch()
        area.setWidget(page)
        area.hide()
        item = NavItem(icon, name, self)
        item.clicked.connect(lambda _=False, i=len(self.pages): self.show_page(i))
        self.pages.append(area)
        self.items.append(item)
        self.keys.append(name)
        self.close_btn.raise_()
        return content

    def set_status(self, name, status):
        self.items[self.keys.index(name)].status = status

    def refresh(self):
        for item in self.items:
            item.update()

    def head(self):
        _, heading, under = PAGES[self.keys[self.index]]
        self.heading.setText(heading)
        self.under.setText(under)

    def settle(self):
        if self.page_anim:
            try:
                self.page_anim.stop()
            except RuntimeError:  # уже отыграла и удалена
                pass
            self.page_anim = None
        for i, (page, item) in enumerate(zip(self.pages, self.items)):
            page.setVisible(i == self.index)
            page.setGraphicsEffect(None)
            item.setChecked(i == self.index)
        self.head()
        self.pages[self.index].setGeometry(self.stage())
        self.drawn = 1.0
        self.update()

    def show_page(self, index):
        if self.snap is not None:  # настройки ещё раскрываются
            return
        was = self.index
        self.index = index
        self.settle()
        self.drawn = 0.0
        page = self.pages[index]
        page.verticalScrollBar().setValue(0)
        effect = QGraphicsOpacityEffect(page)
        effect.setOpacity(0)
        page.setGraphicsEffect(effect)

        def step(v):
            effect.setOpacity(v)
            page.setGeometry(self.stage().translated(0, int(12 * (1 - v))))
            self.glow_at = was + (index - was) * v

        def done():
            page.setGraphicsEffect(None)
            page.setGeometry(self.stage())

        step(0.0)
        self.page_anim = animate(self, 0.0, 1.0, 420, step, QEasingCurve.OutCubic, done)
        self.refresh()
        self.close_btn.raise_()

    def tick(self):
        """Рисунок справа сверху бежит по времени, а не по счёту кадров: ровно при любой нагрузке.
        Перерисовывается только он; пятна фона плывут медленно, им хватает каждого третьего кадра."""
        now = time.monotonic()
        dt = min(.1, now - self.last) if self.last else .016
        self.last = now
        before = int(self.ticks / 20)
        self.ticks += dt * 20
        self.drawn = min(1.0, self.drawn + .9 * dt)
        self.frame = getattr(self, "frame", 0) + 1
        if self.frame % 3 == 0:
            self.update()
        else:
            self.update(self.art_rect())
        if int(self.ticks / 20) != before:
            self.refresh()

    def art_rect(self):
        return QRect(LEFT - 20, 12, ART + 44, ART + 44)

    # --- открыть и закрыть ---
    def chrome(self):
        return [*self.items, self.heading, self.under, self.close_btn, self.version,
                self.pages[self.index]]

    def set_open(self, opened):
        if opened == self.opened:
            return
        self.opened = opened
        if self.anim:
            self.anim.stop()
        if opened and self.snap is None:
            self.setGeometry(self.parentWidget().rect())
            self.version.setChecked(False)
            self.version.anim.stop()
            self.version._step(0.0)
            self.index, self.glow_at = 0, 0.0
        if self.snap is None:
            self.settle()
            for widget in self.chrome():
                widget.show()
            self.show()
            self.raise_()
            self.layout_all()
            ratio = self.devicePixelRatioF()
            pix = QPixmap(round(self.width() * ratio), round(self.height() * ratio))
            pix.setDevicePixelRatio(ratio)
            pix.fill(Qt.transparent)
            self.render(pix, QPoint(), QRegion(), QWidget.DrawWindowBackground
                        | QWidget.DrawChildren)
            self.snap = pix
            for widget in self.chrome():
                widget.hide()
        self.clock.stop()
        if opened:
            self.setFocus()
        goal = 1.0 if opened else 0.0
        self.anim = QVariantAnimation(self)
        self.anim.setStartValue(float(self.progress))
        self.anim.setEndValue(goal)
        self.anim.setDuration(max(1, int((OPEN_MS if opened else CLOSE_MS)
                                         * abs(goal - self.progress))))
        self.anim.setEasingCurve(QEasingCurve.InOutCubic)
        self.anim.valueChanged.connect(self._step)
        self.anim.finished.connect(self._finished)
        self.anim.start()
        if not opened and self.on_close:
            self.on_close()

    def _step(self, value):
        self.progress = value
        self.update()

    def _finished(self):
        self.snap = None
        if self.opened:
            self.progress = 1.0
            for widget in self.chrome():
                widget.show()
            self.settle()
            self.drawn = 0.0
            self.last = 0.0
            self.clock.start()
            self.close_btn.raise_()
        else:
            self.progress = 0.0
            self.hide()
        self.update()

    def hideEvent(self, event):
        self.clock.stop()
        super().hideEvent(event)

    def showEvent(self, event):
        if self.opened and self.snap is None:
            self.clock.start()
        super().showEvent(event)

    # --- раскладка ---
    def right(self):
        return 44 if self.width() >= 820 else 22

    def stage(self):
        return self.rect().adjusted(LEFT, TOP, -self.right() + 6, -20)

    def layout_all(self):
        high = self.height()
        for i, item in enumerate(self.items):
            item.setGeometry(22, 116 + i * 52, NAV - 20, 50)
        self.version.move(28, high - 22 - self.version.height())
        room = self.width() - LEFT - self.right()
        wide = max(200, room - ART - 26)
        self.heading.setGeometry(HEAD, 58, wide, 48)   # по центру бейджа 30…180
        self.under.setGeometry(HEAD, 110, wide, 44)
        self.close_btn.setGeometry(22, 62, NAV - 20, 40)
        for page in self.pages:
            page.setGeometry(self.stage())

    def resizeEvent(self, _):
        self.layout_all()
        if self.snap is not None:  # окно изменили на ходу: доводим анимацию сразу
            self.anim.stop()
            self._finished()

    def keyPressEvent(self, event):
        # клавиши не должны доходить до главного экрана (иначе Ctrl+V начнёт загрузку)
        if event.key() == Qt.Key_Escape:
            self.set_open(False)
        elif event.key() in (Qt.Key_Up, Qt.Key_Down):
            step = -1 if event.key() == Qt.Key_Up else 1
            self.show_page((self.index + step) % len(self.pages))

    # --- краски ---
    def paint_back(self, p):
        dark = QColor(T["bg"]).lightness() < 128
        p.fillRect(self.rect(), QColor(T["bg"]))
        # два мягких пятна акцента: живут медленно, от раздела к разделу чуть смещаются
        drift = self.ticks / 20
        for x, y, strength, speed in ((-40, 460, .26, .45), (self.width() - 76, -70, .15, .33)):
            sign = 1 if x < 0 else -1
            spot = QPointF(x + sign * self.glow_at * 14 + 16 * math.sin(drift * speed),
                           y + sign * self.glow_at * 15 + 12 * math.cos(drift * speed))
            glow = QRadialGradient(spot, 260)
            for at, share in ((0, 1.0), (.45, .45), (1, 0.0)):
                colour = QColor(T["ac"])
                colour.setAlphaF(strength * share)
                glow.setColorAt(at, colour)
            p.fillRect(self.rect(), glow)
        frost = QColor("#ffffff")
        frost.setAlphaF(.045 if dark else .55)
        edge = QColor("#ffffff")
        edge.setAlphaF(.09 if dark else .9)
        p.setPen(QPen(edge, 1))
        p.setBrush(frost)
        p.drawRoundedRect(QRectF(12.5, 12.5, NAV - 1, self.height() - 25), 20, 20)
        p.setPen(QColor(T["fg"]))
        brand = font(16)
        brand.setFamilies([DISPLAY, *brand.families()])
        p.setFont(brand)
        p.drawText(QPointF(32, 48), "LOVI")
        wide = p.fontMetrics().horizontalAdvance("LOVI")
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(QRectF(39 + wide, 34, 52, 17), 8, 8)
        p.setPen(QColor(T["on"]))   # по яркости акцента: на светлых цветах тёмный текст
        p.setFont(font(10))
        p.drawText(QRectF(39 + wide, 34, 52, 17), Qt.AlignCenter, "Studio")

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        shape = window_shape(self.rect())
        if self.snap is not None:  # снимок настроек мягко проявляется и чуть всплывает
            p.setClipPath(shape)
            p.setOpacity(min(1.0, max(0.0, self.progress)))
            p.drawPixmap(0, int(10 * (1 - self.progress)), self.snap)
            return
        p.setClipPath(shape)
        self.paint_back(p)
        if self.pages:
            self.paint_art(p)

    def paint_art(self, p):
        """Большой бейдж раздела: всплывает с лёгким перелётом, без размытия —
        матовое стекло под размытием рисуется с полосами, поэтому только сдвиг и прозрачность."""
        key = PAGES[self.keys[self.index]][0]
        t = min(1.0, self.drawn * 2.2)
        back = 1 + 2.2 * (t - 1) ** 3 + 1.2 * (t - 1) ** 2 if t < 1 else 1.0   # OutBack
        size = ART * (.82 + .18 * back)
        rect = QRectF(LEFT - 4, 30 + 12 * (1 - back), size, size)   # растёт от левого верхнего угла
        p.save()
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setOpacity(min(1.0, t * 1.6))
        p.drawImage(rect, kit.badge(key, kit.TONES.get(key)))
        p.restore()


class Confirm(QWidget):
    """«Удалить X?»: карточка поверх приглушённых настроек, со списком последствий."""

    def __init__(self, parent, heading, lines, yes):
        super().__init__(parent)
        self.setGeometry(parent.rect())
        self.card = QFrame(self)
        self.card.setObjectName("prefsCard")
        box = QVBoxLayout(self.card)
        box.setContentsMargins(24, 22, 24, 20)
        box.setSpacing(8)
        head = QLabel(heading)
        head.setObjectName("head")
        head.setWordWrap(True)
        box.addWidget(head)
        for text in lines:
            item = kit.note("−  " + text)
            box.addWidget(item)
        row = QHBoxLayout()
        row.setContentsMargins(0, 10, 0, 0)
        row.addStretch()
        row.addWidget(button("Оставить", "soft", self.close_me))
        row.addWidget(button("Да, удалить", "go", lambda: (self.close_me(), yes())))
        box.addLayout(row)
        self.card.setFixedWidth(400)
        self.card.adjustSize()
        self.card.move((self.width() - 400) // 2, (self.height() - self.card.height()) // 2)
        self.setFocusPolicy(Qt.StrongFocus)
        self.show()
        self.raise_()
        self.setFocus()

    def close_me(self):
        self.hide()
        self.deleteLater()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.close_me()

    def mousePressEvent(self, event):
        if not self.card.geometry().contains(event.position().toPoint()):
            self.close_me()

    def paintEvent(self, _):
        QPainter(self).fillPath(window_shape(self.rect()), QColor(20, 16, 12, 110))
