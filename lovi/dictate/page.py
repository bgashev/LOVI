"""Страница «Диктовка везде»: включить, выбрать клавишу, вид плашки и анимации ввода."""
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPainterPath, QRegion
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget

from .. import stats
from ..llm import hear
from ..llm import store as model_store
from ..parts import font
from ..studio import FullPage, drop_menu
from ..toolparts import draw_icon
from ..touchpad.page import Switch
from ..widgets import Segmented, T, button
from . import keys, overlay
from .service import SAMPLE, SPEEDS

SHOWN = ("dictate_view", "dictate_appear", "dictate_type", "dictate_speed")  # их выбор сразу показывается
NOTE = ("Работает в любом окне, пока запущен LOVI. Внутри LOVI AI клавиша включает обычную "
        "диктовку чата. Пароли и поля, куда нельзя печатать, программа не видит: текст уйдёт "
        "туда, где мигает курсор.")


class Head(QWidget):
    """Заголовок раздела: значок в плитке и название."""

    def __init__(self, icon, text):
        super().__init__()
        self.icon, self.text = icon, text
        self.setFixedHeight(34)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(QRectF(0, 2, 30, 30), 10, 10)
        draw_icon(p, self.icon, QPointF(15, 17), 18, QColor(T["ac"]))
        p.setPen(QColor(T["mu"]))
        face = font(11)
        face.setLetterSpacing(face.SpacingType.PercentageSpacing, 108)
        p.setFont(face)
        p.drawText(QRectF(42, 0, self.width() - 42, 34), Qt.AlignVCenter, self.text.upper())
        p.end()


class Stage(QWidget):
    """Живой пример: окно с заметкой, плашка и ввод слов с выбранными настройками."""

    def __init__(self, service):
        super().__init__()
        self.service, self.typed, self.words, self.run = service, "", [], 0
        self.setFixedHeight(250)
        self.screen = overlay.Overlay(self)
        self.loop = QTimer(self)
        self.loop.setSingleShot(True)
        self.loop.timeout.connect(self.play)

    def resizeEvent(self, _):
        self.screen.setGeometry(self.rect())
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(self.rect()), 22, 22)
        self.screen.setMask(QRegion(shape.toFillPolygon().toPolygon()))   # свечение не вылезает за углы

    def showEvent(self, _):
        QTimer.singleShot(250, self.play)

    def hideEvent(self, _):
        self.run += 1
        self.loop.stop()
        self.screen.leave()

    def window_rect(self):
        return QRectF(36, 14, self.width() - 72, 138)

    def caret(self):
        box = self.window_rect()
        face = font(15, False)
        return QPointF(box.left() + 22 + QFontMetrics(face).horizontalAdvance("Заметка: " + self.typed),
                       box.top() + 73)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(QRectF(self.rect()), 22, 22)
        box = self.window_rect()
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(box, 14, 14)
        p.setBrush(QColor(T["line"]))
        for i in range(3):
            p.drawEllipse(QPointF(box.left() + 18 + i * 16, box.top() + 16), 4.5, 4.5)
        p.setFont(font(15, False))
        p.setPen(QColor(T["mu"]))
        left = box.left() + 22
        p.drawText(QPointF(left, box.top() + 68), "Заметка: ")
        shift = QFontMetrics(font(15, False)).horizontalAdvance("Заметка: ")
        p.setPen(QColor(T["fg"]))
        p.drawText(QPointF(left + shift, box.top() + 68), self.typed)
        p.end()

    def play(self):
        """Показать всё сначала с тем, что выбрано сейчас."""
        self.run += 1
        mine = self.run
        service = self.service
        self.typed, self.words = "", SAMPLE.split(" ")[:7]
        screen = self.screen
        screen.view, screen.appear = service.get("dictate_view"), service.get("dictate_appear")
        screen.speed = SPEEDS.get(service.get("dictate_speed"), 1.0)
        screen.bits.clear()
        screen.begin()
        self.update()
        QTimer.singleShot(1500, lambda: mine == self.run and screen.work())
        QTimer.singleShot(2100, lambda: mine == self.run and (screen.typing(), self.next(mine)))

    def next(self, mine):
        if mine != self.run:
            return
        if not self.words:
            self.screen.leave()
            return self.loop.start(2200)
        word = self.words.pop(0)
        delay = self.screen.effect(self.service.get("dictate_type"), self.caret().toPoint(), word)

        def land():
            if mine == self.run:
                self.typed += word + " "
                self.update()
                self.next(mine)

        QTimer.singleShot(delay, land)


class DictatePage(FullPage):
    key, title, empty = "dictate", "Диктовка везде", ""
    want, least = (900, 720), (780, 620)

    def __init__(self, box):
        super().__init__(box)
        self.consent.hide()
        self.service = box.host.dictate
        self.body_widget = QWidget(self)
        self.build()

    def label(self, text, name="muted"):
        item = QLabel(text)
        item.setObjectName(name)
        item.setWordWrap(True)
        return item

    def row(self, column, title, hint, control):
        line = QHBoxLayout()
        text = QVBoxLayout()
        text.setSpacing(1)
        text.addWidget(self.label(title, "head"))
        if hint:
            text.addWidget(self.label(hint))
        line.addLayout(text, 1)
        line.addWidget(control, 0, Qt.AlignRight | Qt.AlignVCenter)
        column.addLayout(line)

    def picker(self, name, options):
        """Выпадающий список из нескольких вариантов."""
        names = dict(options)
        item = button(names.get(self.service.get(name), options[0][1]), "chip", lambda: None)

        def choose(key):
            self.service.put(name, key)
            item.setText(names[key])
            self.service.apply()
            if name in SHOWN:
                self.stage.play()

        item.clicked.disconnect()
        item.clicked.connect(lambda: drop_menu(item, [(text, lambda key=key: choose(key))
                                                      for key, text in options]))
        return item

    def seg(self, name, options, width):
        item = Segmented(options, self.service.get(name), width)
        item.changed.connect(lambda key: (self.service.put(name, key), self.service.apply(),
                                      self.stage.play() if name in SHOWN else None))
        return item

    def build(self):
        scroll = QScrollArea(self.body_widget)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        holder = QWidget()
        stack = QVBoxLayout(holder)
        stack.setContentsMargins(0, 0, 8, 0)
        stack.setSpacing(12)
        outer = QVBoxLayout(self.body_widget)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

        def card(icon, name):
            frame = QFrame()
            frame.setObjectName("panel")
            inner = QVBoxLayout(frame)
            inner.setContentsMargins(20, 14, 20, 16)
            inner.setSpacing(12)
            inner.addWidget(Head(icon, name))
            stack.addWidget(frame)
            return inner

        self.stage = Stage(self.service)
        stack.addWidget(self.stage)

        column = card("dkeys", "Запуск")
        self.power = Switch("Диктовка везде включена")
        self.power.setChecked(bool(self.service.get("dictate_on")))
        self.power.toggled.connect(self.toggle)
        column.addWidget(self.power)
        self.state = self.label("")
        column.addWidget(self.state)
        self.row(column, "Клавиша", "Зажми и говори, отпусти: текст напечатается",
                 self.picker("dictate_key", [(k, v[0]) for k, v in keys.COMBOS.items()]))
        self.row(column, "Режим", "«Нажать»: одно нажатие начинает, второе заканчивает",
                 self.seg("dictate_mode", [("hold", "Держать"), ("tap", "Нажать")], 90))
        self.row(column, "Если идёт созвон с ИИ", "Микрофон один, делить его нельзя",
                 self.seg("dictate_call", [("pause", "Пауза созвона"), ("guard", "Созвон главнее")], 128))

        column = card("dlook", "Что видно, пока слушаю")
        self.row(column, "Вид", "Плашка, свечение по краям экрана или аврора сверху",
                 self.picker("dictate_view", list(overlay.VIEWS)))
        self.row(column, "Как появляется плашка", "Только для вида «Плашка»",
                 self.picker("dictate_appear", list(overlay.APPEARS)))

        column = card("dtype", "Как печатается текст")
        self.row(column, "Анимация ввода", "Слова прилетают к курсору в любом приложении",
                 self.picker("dictate_type", list(overlay.TYPES)))
        self.row(column, "Скорость", "", self.seg(
            "dictate_speed", [("calm", "Спокойно"), ("normal", "Обычно"), ("fast", "Быстро")], 92))
        row = QHBoxLayout()
        row.addWidget(button("Показать на всём экране", "soft", self.service.demo))
        row.addStretch()
        column.addLayout(row)

        stack.addWidget(self.label(NOTE))
        stack.addStretch()
        scroll.setWidget(holder)
        self.paint_style()

    def toggle(self, on):
        stats.track("tool.dictate")
        self.service.enable(on)
        self.sync()

    def sync(self):
        on = bool(self.service.get("dictate_on"))
        model = bool(model_store.Store(self.window_settings().get("llm_folder") or None).path(hear.KEY))
        if not on:
            text = "Выключена"
        elif not self.service.hotkey.working:
            text = "Клавиша не запустилась: на Mac нужен доступ в «Универсальный доступ»"
        elif not model:
            text = "Не хватает модели речи: нажми микрофон в LOVI AI и согласись скачать"
        else:
            text = "Готова: " + keys.COMBOS[self.service.get("dictate_key")][0]
        self.state.setText(text)

    def window_settings(self):
        return self.box.host.settings

    def paint_style(self):
        self.body_widget.setStyleSheet(f"""
QFrame#panel {{ background: {T['card']}; border: 1px solid {T['line']}; border-radius: 22px; }}
QFrame#panel QLabel {{ border: none; background: transparent; }}
""")

    def retheme(self):
        super().retheme()
        self.paint_style()

    def layout_page(self, area):
        self.body_widget.setGeometry(area)

    def status(self):
        return "Говори в любое поле: клавиша, голос, текст"

    def refresh(self):
        super().refresh()
        self.sync()

    def add(self, paths):
        pass

    def clear(self):
        pass

    def browse(self):
        pass
