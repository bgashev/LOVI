"""Страница «большого» инструмента и поле «Брось сюда». Берутся по-прежнему из studio."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QFileDialog

from . import toolbox
from .rail import NoNav
from .studio import EDGE, HEAD, SIDE, TOP, sheet, text
from .toolparts import DropZone, paint_field, draw_name, painter
from .widgets import T, button


class FullPage(toolbox.Page):
    full = True
    want = (1040, 720)     # до такого размера окно подрастает при открытии
    least = (880, 640)     # меньше нельзя, пока инструмент открыт
    masks = "Все файлы (*)"
    many = False           # берёт ли несколько файлов сразу

    def __init__(self, box):
        super().__init__(box)
        self.zone.hide()
        self.go_btn.hide()
        self.dest.hide()
        self.another.hide()
        self.nav_btn = NoNav(self)
        self.nav_btn.hide()
        self.actions = []  # кнопки в шапке справа, левее «Разделов»
        self.setStyleSheet(sheet())

    def action_button(self, text, slot, kind="soft"):
        item = button(text, kind, slot)
        item.setParent(self)
        self.actions.append(item)
        return item

    def heading_text(self):
        return self.title

    def body(self):
        """Всё место под шапкой."""
        top = TOP + HEAD
        return self.rect().adjusted(SIDE, top, -SIDE, -EDGE)

    def browse(self):
        start = self.box.host.settings.get("folder", "")
        if self.many:
            paths, _ = QFileDialog.getOpenFileNames(self.window(), self.empty, start, self.masks)
        else:
            path, _ = QFileDialog.getOpenFileName(self.window(), self.empty, start, self.masks)
            paths = [path] if path else []
        if paths:
            self.box.take(paths)

    def refresh(self):
        self.arrange()
        self.update()

    def arrange(self):
        if not self.back_btn.isHidden():
            self.back_btn.setGeometry()
        x = self.width() - SIDE
        # бывшая «Разделы» (NoNav) скрыта, но остаётся точкой у правого края: от неё страницы
        # отсчитывают свои кнопки. Без этого она стоит в x=0, и кнопки уезжают за левый край
        self.nav_btn.setGeometry(x, TOP + 4, 0, 44)
        for item in [self.nav_btn, *reversed(self.actions)]:
            if item.isHidden():
                continue
            item.adjustSize()
            x -= item.width()
            item.setGeometry(x, TOP + 4, item.width(), 44)
            x -= 8
        self.head_edge = x
        self.layout_page(self.body())

    def layout_page(self, area):
        pass

    def resizeEvent(self, _):
        self.arrange()
        self.consent.setGeometry(self.rect())

    def retheme(self):
        self.setStyleSheet(sheet())
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(QColor(T["fg"]))
        left = SIDE + (0 if self.back_btn.isHidden() else 50)
        wide = max(60, getattr(self, "head_edge", self.width()) - left)
        named = draw_name(p, QRectF(left, TOP + 4, wide, 26), self.heading_text(), 19)
        if self.key == "llm":  # фирменная точка после «AI», без анимации
            metrics = p.fontMetrics()
            base = TOP + 17 + (metrics.ascent() - metrics.descent()) / 2
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]))
            p.drawEllipse(QRectF(left + named + 3, base - 5, 5, 5))
        wide = max(60, getattr(self, "head_edge", self.width()) - left)
        text(p, QRectF(left, TOP + 30, wide, 18), self.status(), 12, T["mu"], 500,
             align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)


class Invite(DropZone):
    """То же поле «Брось сюда», которое умеет показать ход работы."""

    def __init__(self, parent, title, note, clicked, glyph="bars"):
        super().__init__("", title, parent)
        self.note, self.glyph = note, glyph
        self.share, self.step, self.problem = None, "", ""
        self.clicked.connect(lambda _=False: self.share is None and clicked())

    def busy(self, share, step=""):
        self.share, self.step = share, step
        self.setCursor(Qt.ArrowCursor if share is not None else Qt.PointingHandCursor)
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        w, middle = self.width(), self.height() / 2
        busy = self.share is not None
        paint_field(p, self, self.glyph, self.title if not busy else self.step or "Работаю",
                    "или нажми, чтобы выбрать" if not busy else f"{self.share * 100:.0f}%",
                    "" if busy else self.note, 1.0 if busy else self.heat, self.march)
        if busy:
            bar = QRectF(w / 2 - 190, middle + 78, 380, 8)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            p.drawRoundedRect(bar, 4, 4)
            bar.setWidth(max(8.0, 380 * self.share))
            p.setBrush(QColor(T["ac"]))
            p.drawRoundedRect(bar, 4, 4)
        text(p, QRectF(20, middle + 96, w - 40, 22), self.problem, 12, T["bad"], 700)