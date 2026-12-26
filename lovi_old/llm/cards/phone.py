"""Телефон в разговоре: веб-камера и тачпад на одной плашке. Сервер, QR и разрешения —
от тех же страниц инструментов, только без открытия окна."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPainterPath
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ...widgets import T
from .. import lens
from . import kit

TOOL = {"cam": "webcam", "pad": "touchpad"}


class Code(QWidget):
    """QR-код на белой плитке (так его читает камера и в тёмной теме)."""

    def __init__(self):
        super().__init__()
        self.matrix = None
        self.setFixedSize(128, 128)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("white") if self.matrix else kit.inner())     # белым только сам код
        p.drawRoundedRect(QRectF(self.rect()), 16, 16)
        if not self.matrix:
            lens.draw(p, "phone", QRectF(self.rect()).center(), 40, "#9a948c", 1.4)
            return
        cell = 108 / len(self.matrix)
        p.setRenderHint(QPainter.Antialiasing, False)
        p.setBrush(QColor("#111111"))
        for y, row in enumerate(self.matrix):
            for x, dark in enumerate(row):
                if dark:
                    p.drawRect(QRectF(10 + x * cell, 10 + y * cell, cell + .4, cell + .4))


class View(QWidget):
    """Картинка с камеры телефона."""

    def __init__(self):
        super().__init__()
        self.image = None
        self.setFixedHeight(176)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        box = QRectF(self.rect())
        clip = QPainterPath()
        clip.addRoundedRect(box, 18, 18)
        p.setClipPath(clip)
        p.fillRect(box, QColor("#151312"))
        image = self.image
        if image is None or image.isNull():
            p.setPen(QColor("#c9c4bd"))
            p.setFont(lens.font(12, False))
            p.drawText(box, Qt.AlignCenter, "Картинка сейчас появится")
            return
        size = image.size().scaled(box.size().toSize(), Qt.KeepAspectRatio)
        p.drawImage(QRectF((box.width() - size.width()) / 2, (box.height() - size.height()) / 2,
                           size.width(), size.height()), image)


class PhoneCard(kit.Card):
    def __init__(self, made, page, fresh):
        super().__init__("phone", "Телефон")
        self.made, self.page = made, page
        self.host = page.box.host
        self.mode = made.get("mode", "cam")
        self.tools = {}
        self.switch = kit.Switch([("cam", "camera", "Камера"), ("pad", "touch", "TouchPad")], self.mode)
        self.switch.picked.connect(self.choose)
        self.head.addWidget(self.switch)
        self.head.addWidget(kit.Glyph("open", "Все настройки", lambda: self.host.open_target(TOOL[self.mode])))

        self.wait = QWidget()
        row = QHBoxLayout(self.wait)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(14)
        self.code = Code()
        row.addWidget(self.code, 0, Qt.AlignTop)
        words = QVBoxLayout()
        words.setSpacing(8)
        self.head_line = kit.Elide("", 13, True)
        words.addWidget(self.head_line)
        from PySide6.QtWidgets import QLabel
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        self.hint.setStyleSheet(f"color: {T['mu']}; background: transparent; font-size: 12px;")
        words.addWidget(self.hint)
        self.link_key = lens.Capsule("Ссылка", self.copy, "bare", "copy")
        self.on_key = lens.Capsule("Включить", self.start, "ink", "phone")
        self.yes_key = lens.Capsule("Разрешить", lambda: self.answer(True), "ink", "check")
        self.no_key = lens.Capsule("Нет", lambda: self.answer(False), "bare", "close")
        keys = QHBoxLayout()
        keys.addWidget(kit.Group(self.link_key, self.on_key, self.no_key, self.yes_key))
        keys.addStretch()
        words.addLayout(keys)
        words.addStretch()
        row.addLayout(words, 1)
        self.body.addWidget(self.wait)

        self.view = View()
        self.body.addWidget(self.view)
        self.flip_key = kit.Glyph("swap", "Передняя или задняя камера", lambda: self.cam("flip"))
        self.mirror_key = kit.Glyph("flip", "Отразить", lambda: self.cam("mirror"))
        self.turn_key = kit.Glyph("rotate", "Повернуть", lambda: self.cam("rotate"))
        self.shot_key = kit.Glyph("image", "Снимок", self.shot)
        self.cam_keys = kit.Group(self.flip_key, self.mirror_key, self.turn_key, self.shot_key)
        self.speed = kit.Slide(5, 35, 10, "Скорость курсора", 130)
        self.speed.moved.connect(self.set_speed)
        self.speed_box = kit.Group(kit.Glyph("touch", "Скорость курсора"), self.speed)
        self.note = kit.Elide("", 11, muted=True)
        self.off_key = lens.Capsule("Отключить", self.stop, "bare", "close")
        row = self.row(self.cam_keys, self.speed_box)
        row.addWidget(self.note, 1)
        row.addWidget(self.off_key)
        self.shown = None
        self.watch = kit.every(self, 100, self.sync)
        self.sync()
        if fresh:
            self.start()

    def tool(self, create=False):
        if self.mode not in self.tools and (create or TOOL[self.mode] in self.host.tools.pages):
            try:
                self.tools[self.mode] = self.host.tools.screen(TOOL[self.mode])
            except Exception:
                self.note.put("Инструмент не запустился")
        return self.tools.get(self.mode)

    def choose(self, mode):
        self.mode = self.made["mode"] = mode
        self.shown = None
        self.note.put("")
        if not (self.tool() and self.tool().hub):
            self.start()
        self.sync()

    def start(self):
        tool = self.tool(True)
        if tool and not tool.hub:
            tool.start()
        self.shown = None
        self.sync()

    def stop(self):
        tool = self.tool()
        if tool and tool.hub:
            tool.stop()
            tool.problem = "Выключен"
            tool.sync()
        self.shown = None
        self.sync()

    def answer(self, yes):
        tool = self.tool()
        if tool and tool.hub and tool.hub.asking:
            tool.answer(yes)

    def copy(self):
        tool = self.tool()
        if tool and tool.hub:
            QGuiApplication.clipboard().setText(tool.hub.url)
            self.note.put("Ссылка скопирована")

    def cam(self, what):
        tool = self.tool()
        if tool:
            getattr(tool, what)()

    def shot(self):
        tool = self.tool()
        if tool:
            tool.snapshot()
            self.note.put("Снимок — в папке загрузок" if tool.hub and tool.hub.active else "Картинки ещё нет")

    def set_speed(self, value):
        tool = self.tool()
        if tool:
            tool.set("speed", value / 10)

    def state(self):
        tool = self.tool()
        hub = tool.hub if tool else None
        if not hub:
            return "off"
        return "ask" if hub.asking else "on" if hub.active else "wait"

    def sync(self):
        tool, state, cam = self.tool(), self.state(), self.mode == "cam"
        if state == "on" and cam and tool.view.image is not self.view.image:
            self.view.image = tool.view.image
            self.view.update()
        key = (self.mode, state)
        if key == self.shown:
            return
        self.shown = key
        on = state == "on"
        self.wait.setVisible(not (on and cam))
        self.view.setVisible(on and cam)
        self.cam_keys.setVisible(on and cam)
        self.speed_box.setVisible(not cam and state != "off" and tool is not None)
        if not cam and tool is not None:
            self.speed.set(round(tool.settings.get("speed", 1) * 10))
        self.off_key.setVisible(state != "off")
        self.note.setVisible(state != "off")
        self.code.matrix = tool.code.matrix if tool and state in ("wait", "ask") else None
        self.code.update()
        self.link_key.setVisible(state == "wait")
        self.on_key.setVisible(state == "off")
        self.yes_key.setVisible(state == "ask")
        self.no_key.setVisible(state == "ask")
        name = tool.hub.asking.name if state == "ask" else ""
        head, hint, sub = {
            "off": ("Телефон не подключён", (tool.problem if tool else "") or "Нажми «Включить» — появится код.",
                    "выключено"),
            "wait": ("Наведи камеру телефона на код", "Телефон и компьютер в одной сети Wi-Fi. "
                     "Приложение не нужно.", "жду телефон"),
            "ask": (f"{name} просит доступ", "Разрешай, только если это твой телефон.", "ждёт разрешения"),
            "on": ("Телефон управляет мышью", "Води пальцем по экрану телефона — это тачпад.",
                   "подключён")}[state]
        self.head_line.put(head)
        self.hint.setText(hint)
        self.sub.put(sub[0].upper() + sub[1:])     # что за режим, видно по переключателю
        self.updateGeometry()
