"""«Мост» прямо в разговоре: код для телефона, что отдаём и что уже пришло."""
import os
import time

from PySide6.QtCore import QRectF, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QFileDialog, QWidget
from shiboken6 import isValid

from ..parts import font
from ..widgets import T
from . import lens, dots

WIDE, TALL = 460, 262


class BridgeCard(QWidget):
    """Показывает тот же мост, что и окно «Мост»: окно просто остаётся убранным."""

    def __init__(self, host, files, start, take=None):
        super().__init__()
        self.host, self.take = host, take
        self.files = [p for p in files if os.path.isfile(p)]
        self.born = time.monotonic()
        self.setFixedSize(WIDE, TALL)
        self.setMouseTracking(True)
        self.open_btn = lens.Capsule("Открыть мост", self.begin, "ink", "open")
        self.full_btn = lens.Capsule("Окно", self.full)
        self.add_btn = lens.Capsule("Файл…", self.add_files, "", "open")
        self.folder_btn = lens.Capsule("Папка", self.show_folder, "", "folder")
        self.rows = []   # (прямоугольник, путь): по строке пришедшего файла можно щёлкнуть
        self.close_btn = lens.Capsule("Закрыть", self.end, "", "close")
        self.chat_btn = lens.Capsule("В чат", self.to_chat, "ink", "open")
        self.allow_btn = lens.Capsule("Разрешить доступ", self.allow, "ink")
        for item in (self.open_btn, self.full_btn, self.close_btn, self.allow_btn, self.add_btn,
                     self.folder_btn, self.chat_btn):
            item.setParent(self)
        self.mine = None  # мост, который открыла эта плашка
        self.clock = QTimer(self)
        self.clock.setInterval(120)
        self.clock.timeout.connect(self.tick)
        if start:
            self.begin()
        self.tick()

    def page(self):
        return getattr(self.host, "phone_page", None)

    def hub(self):
        page = self.page()
        hub = page.hub if page and isValid(page) else None
        return hub if hub and hub is self.mine and not hub.closed.is_set() else None

    def begin(self):
        page = self.page()
        if page is None:
            return
        shown = not page.isHidden()
        page.start(os.path.join(self.host.settings["folder"], "С телефона"), self.files)
        if not shown:
            page.tuck()
        self.mine = page.hub
        self.tick()

    def end(self):
        if self.hub():
            self.page().shut()
        self.tick()

    def add_files(self):
        hub = self.hub()
        if not hub:
            return
        names, _ = QFileDialog.getOpenFileNames(self.window(), "Что отправить на телефон")
        if names:
            hub.add(names)
            self.files += [p for p in names if p not in self.files]
        self.tick()

    def arrived(self):
        hub = self.hub()
        got = hub.snapshot()["received"] if hub else []
        return [i["path"] for i in got if i["done"] and os.path.isfile(i.get("path", ""))]

    def to_chat(self):
        """Пришедшее с телефона — сразу во вложения разговора."""
        paths = self.arrived()
        if paths and self.take:
            self.take(paths)

    def show_folder(self):
        folder = os.path.join(self.host.settings["folder"], "С телефона")
        os.makedirs(folder, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    def mousePressEvent(self, event):
        for rect, path in self.rows:
            if rect.contains(event.position()) and os.path.exists(path):
                return QDesktopServices.openUrl(QUrl.fromLocalFile(path))
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        over = any(r.contains(event.position()) for r, _ in self.rows)
        self.setCursor(Qt.PointingHandCursor if over else Qt.ArrowCursor)
        super().mouseMoveEvent(event)

    def full(self):
        self.host.to_phone(self.files)

    def allow(self):
        self.page().allow_access()

    def showEvent(self, event):
        self.clock.start()
        super().showEvent(event)

    def hideEvent(self, event):
        self.clock.stop()
        super().hideEvent(event)

    def tick(self):
        live = self.hub() is not None
        needs = live and self.page().needs_access()
        self.open_btn.setVisible(not live)
        self.full_btn.setVisible(live)
        self.close_btn.setVisible(live)
        self.allow_btn.setVisible(needs)
        self.add_btn.setVisible(live)
        self.folder_btn.setVisible(live)
        self.chat_btn.setVisible(bool(self.take and self.arrived()))
        if not self.chat_btn.isHidden():
            self.chat_btn.adjustSize()
            self.chat_btn.move(WIDE - 16 - self.chat_btn.width(), 14)
        x = WIDE - 16
        for item in (self.close_btn, self.full_btn, self.folder_btn, self.add_btn, self.allow_btn,
                     self.open_btn):
            if not item.isHidden():
                item.adjustSize()
                x -= item.width()
                item.move(x, TALL - 14 - item.height())
                x -= 6
        self.update()

    def line(self, p, rect, text, size, colour, bold=False):
        p.setFont(font(size, bold))
        p.setPen(QColor(colour))
        text = QFontMetricsF(p.font()).elidedText(text, Qt.ElideMiddle, rect.width())
        p.drawText(rect, Qt.AlignLeft | Qt.AlignVCenter, text)

    def badge(self, p, rect, name):
        """Значок файла: плитка с расширением."""
        ext = os.path.splitext(name)[1][1:5].upper() or "—"
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(rect, 9, 9)
        p.setFont(font(8, True))
        p.setPen(QColor(T["ac"]))
        p.drawText(rect, Qt.AlignCenter, ext)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor(T["card"]))
        p.setPen(QPen(QColor(T["line"]), 1))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 26, 26)
        hub, page = self.hub(), self.page()
        shot = hub.snapshot() if hub else {"shared": [], "received": [], "online": False}
        moving = [i for i in shot["shared"] if i["active"]] \
            + [i for i in shot["received"] if not i["done"] and not i.get("failed")]
        done = [i for i in shot["received"] if i["done"]]
        phone = shot.get("device") or shot.get("phone") or ""
        phone = f" · {phone}" if isinstance(phone, str) and phone and shot["online"] else ""
        state = "мост закрыт" if not hub else "идёт передача" if moving else \
            f"телефон подключён{phone}" if shot["online"] else "наведи камеру телефона на код"
        self.line(p, QRectF(18, 14, 300, 20), "LOVI Drop", 15, T["fg"], True)
        self.line(p, QRectF(18, 35, WIDE - 36, 18), state, 12, T["ac"] if hub else T["mu"])
        square = QRectF(18, 62, 150, 150)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#ffffff" if hub else T["soft"]))
        p.drawRoundedRect(square, 16, 16)
        if hub and page.matrix:  # код всегда тёмный на светлом: так его читает любая камера
            cells = len(page.matrix)
            cell = 134 / cells
            p.setBrush(QColor("#1d1b18"))
            for row, values in enumerate(page.matrix):
                for column, dark in enumerate(values):
                    if dark:
                        p.drawRect(QRectF(26 + column * cell, 70 + row * cell, cell + .4, cell + .4))
        y = 62
        if moving:
            share = sum(i.get("sent", i.get("got", 0)) / max(i.get("size") or 1, 1)
                        for i in moving) / len(moving)
            dots.paint(p, QRectF(182, y, WIDE - 198, 62), min(share, 1.0),
                       time.monotonic() - self.born)
            y += 72
        names = [(i["name"], "ушёл на телефон" if i["done"] else "ждёт", "") for i in shot["shared"]] \
            if hub else [(os.path.basename(path), "", "") for path in self.files]
        names += [(i["name"], "с телефона · клик открывает", i.get("path", ""))
                  for i in done]
        self.rows = []
        if not names:
            self.line(p, QRectF(182, y, WIDE - 198, 20), "С телефона можно прислать файлы", 12, T["mu"])
        for name, note, path in names[-(3 if moving else 4):]:
            if path:
                self.rows.append((QRectF(182, y, WIDE - 198, 34), path))
            self.badge(p, QRectF(182, y + 2, 30, 30), name)
            self.line(p, QRectF(220, y, WIDE - 236, 18), name, 13, T["fg"], True)
            if note:
                self.line(p, QRectF(220, y + 17, WIDE - 236, 16), note, 11, T["mu"])
            y += 36
        p.end()
