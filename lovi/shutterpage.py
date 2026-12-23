"""Общий экран «Шторка»: фото слева, лента под ним, блок управления справа."""
from PySide6.QtCore import QRect, QRectF, Qt
from PySide6.QtWidgets import QWidget

from .cutoutparts import Go, Key
from .picturebatch import PicturePage
from .studio import SIDE, TOP
from .toolparts import painter
from .upscaleparts import PANEL, Empty, Shutter, clear_capsule, zoom_capsule
from .voiceparts import cool, flat, header, place_header


class Dock(QWidget):
    """Два значка на общей подложке — той же высоты, что и главная кнопка."""

    def __init__(self, parent, first, second):
        super().__init__(parent)
        self.setFixedSize(100, 52)
        self.keys = []
        for i, (glyph, tip, slot) in enumerate((first, second)):
            key = Key(glyph, tip, self, (44, 44), 19)
            key.move(4 + i * 48, 4)
            key.clicked.connect(lambda _=False, slot=slot: slot())
            self.keys.append(key)

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(cool())
        p.drawRoundedRect(QRectF(self.rect()), 26, 26)


class ShutterPage(PicturePage):
    """Наследник задаёт empty_title, labels, extra_key() и place_controls()."""

    empty_title, labels = "Брось сюда картинки", ("БЫЛО", "СТАНЕТ")
    dressed = False

    def dress(self):
        """Заменить общие виджеты пачки на детали эталона."""
        for old in (self.invite, self.view, self.run_btn, self.folder_btn, self.open_btn,
                    self.clear_btn, *self.zoom_btns):
            old.hide()
            old.deleteLater()
        self.actions.remove(self.clear_btn)
        self.invite = Empty(self.empty_title, self)
        self.invite.clicked.connect(lambda _=False: self.browse())
        self.view = Shutter(self, self.labels)
        self.clear_btn = clear_capsule(self, self.browse, self.clear)
        self.run_btn = Go()
        self.run_btn.setParent(self)
        self.run_btn.clicked.connect(lambda _=False: self.press())
        self.dock = Dock(self, self.extra_key(),
                         ("folder", "Куда класть", self.choose_folder))
        self.extra_btn, self.folder_btn = self.dock.keys
        self.open_btn = QWidget(self)             # база прячет и показывает; здесь не нужен
        self.open_btn.resize(0, 0)
        self.zoom_btns = [zoom_capsule(self, self.view)]
        self.dressed = True

    def press(self):
        self.work.cancel() if self.work.running else self.run()

    def show_state(self):
        super().show_state()
        if not self.dressed:
            return
        full, busy = bool(self.items), self.work.running
        self.stop_btn.hide()                      # отмена — на главной кнопке
        self.run_btn.setVisible(full)
        self.dock.setVisible(full and not busy)   # во время работы кнопка во всю ширину
        self.folder_btn.show()
        if not busy:
            self.view.set_sweep(None)
        self.folder_label(True)                   # путь — в подсказке
        self.arrange()

    def arrange(self):
        super().arrange()
        place_header(self, TOP, SIDE)
        if self.dressed:
            cap = self.clear_btn
            cap.move(self.nav_btn.x() - cap.width() - 4, TOP + 20 - cap.height() // 2)

    def layout_page(self, area):
        self.invite.setGeometry(area)
        if not self.dressed:
            return
        x, y, w, h = area.x(), area.y(), area.width(), area.height()
        self.panel = QRect(x + w - PANEL, y, PANEL, h)
        left = w - PANEL - 14
        self.view.setGeometry(x, y, left, h - 76)
        self.strip.setGeometry(x, y + h - 64, max(160, left - 236), 64)
        zoom = self.zoom_btns[0]
        zoom.move(x + left - zoom.width() - 4, y + h - 76 - zoom.height() - 4)
        zoom.raise_()
        px, pw = self.panel.x() + 14, PANEL - 28
        bottom = self.panel.bottom() - 13
        if self.work.running:
            self.run_btn.setGeometry(px, bottom - 52, pw, 52)
        else:
            self.dock.move(px, bottom - 52)
            self.run_btn.setGeometry(px + 108, bottom - 52, pw - 108, 52)
        self.place_controls(px, y + 14, pw)

    def paintEvent(self, _):
        p = painter(self)
        from .toolbox import SIDE as HEAD_SIDE, hub_room   # одно место шапки во всех режимах «LOVI Photo»
        header(p, self.title, self.status(), TOP, HEAD_SIDE, hub_room(self))
        if not self.items:
            return
        flat(p, self.panel, 26)
        self.paint_extra(p)

    def on_progress(self, share, caption):
        super().on_progress(share, caption)
        words = f"{caption} · {share * 100:.0f}%"
        self.run_btn.set_state("run", words, share)
        self.run_btn.caption = words
        self.view.set_sweep(share)

    def start_job(self, job, caption):
        super().start_job(job, caption)
        self.run_btn.set_state("run", caption, 0.0)
