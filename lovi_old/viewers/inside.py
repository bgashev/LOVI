"""Просмотрщики внутри программы: тот же экран, что и отдельное окно, но страницей инструмента.

Правило одно: откуда открыл, там и работаешь. Из программы — здесь, файл из системы — отдельным окном."""
import importlib
import os

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainterPath
from PySide6.QtWidgets import QWidget

from .. import viewers
from ..studio import EDGE, HEAD, SIDE, TOP, FullPage
from ..toolparts import painter
from ..widgets import T
from .base import IconButton

ROUND = 24


class Corners(QWidget):
    """Скругляет чёрное видео и фото: закрашивает уголки цветом программы."""

    def __init__(self, page):
        super().__init__(page)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def paintEvent(self, _):
        p = painter(self)
        box = QRectF(self.rect())
        whole, hole = QPainterPath(), QPainterPath()
        whole.addRect(box)
        hole.addRoundedRect(box, ROUND, ROUND)
        p.fillPath(whole.subtracted(hole), QColor(T["bg"]))


class InsidePage(FullPage):
    kind = ""
    many = True
    want, least = (1100, 760), (880, 660)

    def __init__(self, box):
        super().__init__(box)
        self.consent.hide()
        self.came = None                # откуда пришли: ключ инструмента или номер раздела
        self.viewer = importlib.import_module("." + self.kind, __package__).Viewer(box.host, self)
        self.work = getattr(self.viewer, "work", None) or self.work     # плеер слушает речь в фоне: видно в списке задач
        self.corners = Corners(self)
        self.out_btn = IconButton("popout", "В отдельное окно", "", self.out)
        self.out_btn.setParent(self)
        self.actions = [self.out_btn]
        if not self.viewer.floating:
            self.viewer.header.setParent(self)
            self.viewer.header.show()
        self.setFocusProxy(self.viewer)
        self.arrange()

    # --- вид ---
    def arrange(self):
        if hasattr(self, "viewer"):
            super().arrange()

    def layout_page(self, _):
        self.out_btn.move(self.out_btn.x(), TOP + 26 - self.out_btn.height() // 2)
        area = self.rect().adjusted(SIDE, TOP + HEAD, -SIDE, -EDGE)
        self.viewer.setGeometry(area)
        self.corners.setGeometry(area)
        self.corners.setVisible(self.viewer.floating)
        self.corners.raise_()
        if not self.viewer.floating:
            head = self.viewer.header
            wide = head.sizeHint().width()
            head.setGeometry(self.head_edge - wide, TOP + 2, wide, 48)
            self.head_edge -= wide + 10

    def status(self):
        path, note = self.viewer.path, self.viewer.about if isinstance(self.viewer.about, str) else ""
        return " · ".join(x for x in (os.path.basename(path) if path else self.idle, note) if x)

    idle = "Брось файл или открой"

    def retheme(self):
        super().retheme()
        if hasattr(self.viewer, "retheme"):
            self.viewer.retheme()
        for item in self.viewer.findChildren(QWidget):
            item.update()

    # --- файлы ---
    @property
    def path(self):
        return self.viewer.path or ""

    def loaded(self):
        return bool(self.viewer.path)

    def add(self, paths):
        fit = [p for p in paths if viewers.kind_of(p) == self.kind]
        if fit:
            self.viewer.take_files(fit)

    def browse(self):
        self.viewer.browse()

    def clear(self):
        pass

    def refresh(self):
        super().refresh()
        self.viewer.present()

    def busy(self):
        """Занят ли чем-то, что нельзя бросить (распаковка архива)."""
        return bool(getattr(self.viewer, "busy", lambda: False)())

    def playing(self):
        """Музыка идёт дальше, даже когда человек в другом инструменте."""
        player = getattr(self.viewer, "player", None)
        return player is not None and player.playbackState() == player.PlaybackState.PlayingState

    # --- уйти и вернуться ---
    def leave(self):
        """«Назад»: туда, откуда файл открыли, а не всегда на витрину. True — ушли сами."""
        came, self.came = self.came, None
        if came is None:
            return False
        host = self.box.host
        self.box.back(False)
        if isinstance(came, int):
            host.set_section(came)
        else:
            before = getattr(self.box.pages.get(came), "came", None)
            self.box.open(came)
            if before is not None:              # цепочка: чат → архив → фото и обратно тем же путём
                self.box.page.came = before
        return True

    def escape(self):
        return self.viewer.escape_inside()

    def hideEvent(self, event):
        super().hideEvent(event)
        if hasattr(self, "viewer"):
            self.viewer.left()

    # --- в отдельное окно и обратно ---
    def out(self, full=False):
        if self.busy():
            return self.viewer.say("Сначала закончу, потом вынесу")
        kept = self.viewer.hand()
        self.viewer.shutdown()
        host = self.box.host
        if not self.leave():
            self.box.back()
        window = viewers.open_viewer(host, self.kind)
        window.take(kept)
        window.returning = full
        if full:
            window.toggle_full()
        return window

    def shutdown(self):
        self.viewer.shutdown()


def page(kind, key, title, idle="Брось файл или открой"):
    return type(kind.capitalize() + "Page", (InsidePage,), {"kind": kind, "key": key, "title": title, "idle": idle})


PlayerPage = page("player", "viewplayer", "Плеер", "Видео и музыка")
CdrPage = page("cdr", "viewcdr", "CDR", "Макеты CorelDRAW")
ArchivePage = page("archive", "viewarchive", "Архив", "ZIP, 7z, RAR")
TorrentPage = page("torrent", "viewtorrent", "Торрент", "Загрузки")
PhotoPage = page("photo", "lookphoto", "Фото", "Просмотр")
