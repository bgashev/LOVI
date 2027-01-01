"""Выбор программы: одно окно с поиском и значками. Сверху то, что открыто сейчас, ниже всё, что установлено."""
import os
import sys
import threading

from PySide6.QtCore import QEasingCurve, QEvent, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QFileDialog, QLineEdit, QScrollArea, QWidget

from ..smart import halt
from ..studio import text
from ..voiceparts import cool
from ..widgets import T, animate, reduced_motion
from . import art, system
from .board import blend

LEFT = Qt.AlignLeft | Qt.AlignVCenter
ROW, HEAD = 48, 34
_album = None
_found = []                                           # установленные: читаем «Пуск» один раз за запуск


def album():
    global _album
    if _album is None:
        from ..dock.faces import Album
        _album = Album()
    return _album


def nice(road):
    from ..dock.bar import Bar
    return Bar.nice(road.replace("\\", "/"))


def entry(title, path, open_=False):
    """path — чем открывать, who — как называется в списке запущенных."""
    target = path
    if system.WINDOWS and path.lower().endswith(".lnk"):
        system.program(path)                          # заодно узнаёт, куда ведёт ярлык
        target = system._links.get(path) or path
    who = system.program(path)
    return {"title": title, "path": path, "target": target, "who": who, "open": open_}


def installed():
    if not _found:
        _found.extend(entry(title, path) for title, path in system.installed())
    return list(_found)


def running():
    """То, что открыто: окна и значки у часов."""
    out = {}
    if system.WINDOWS:
        from ..dock import win
        try:
            for _, _, road in win.opened():
                one = entry(nice(road), road, True)
                out.setdefault(one["who"], one)
        except OSError:
            pass
    try:
        now = system.processes()
    except Exception:
        now = set()
    home = os.environ.get("WINDIR", "\0").lower()
    for one in installed():
        if one["who"] in now and not one["target"].lower().startswith(home):
            out.setdefault(one["who"], {**one, "open": True})
    return sorted((one for name, one in out.items() if name and name not in system.SACRED and name != "applicationframehost"), key=lambda one: one["title"].lower())


def hidden(seen):
    """Фоновые процессы: программы человека без окна. Служебные Windows сюда не попадают."""
    home, own = os.environ.get("WINDIR", "\0").lower(), os.path.basename(sys.executable).lower().split(".exe")[0]
    try:
        found = system.roads()
    except Exception:
        found = {}
    if not system.WINDOWS:
        found = {name: road for name, road in found.items() if road.startswith("/Applications/")}
    return sorted((entry(nice(road), road, "back") for name, road in found.items() if name not in seen and name not in system.SACRED and name != own and not road.lower().startswith(home) and "defender" not in road.lower()),
                  key=lambda one: one["title"].lower())


def known(value):
    """Сохранённое в сценарии → что показать: имя и значок."""
    if not value:
        return None
    who = system.program(value)
    one = next((one for one in _found if value in (one["path"], one["target"]) or one["who"] == who), None)
    if one:
        return one
    title = nice(value)
    return {"title": title, "path": value, "target": value, "who": who, "open": False}


def sign(p, box, one):
    """Значок программы, а пока его нет — плитка с первой буквой. False: ещё ждём."""
    road = one["target"] if os.path.exists(one["target"]) else one["path"]
    pix = album().get({"id": "m:" + one["who"], "k": "app", "path": road, "target": road, "name": one["title"]}) if os.path.exists(road) else None
    if pix is not None:
        p.drawPixmap(box, pix, QRectF(pix.rect()))
        return True
    p.setPen(Qt.NoPen)
    p.setBrush(blend(cool(), T["ac"], .28))
    p.drawRoundedRect(box, box.width() * .28, box.width() * .28)
    text(p, box, one["title"][:1].upper(), box.width() * .46, T["fg"], 700)
    return False


class Icons:
    """Значки приходят со стороны: пока кто-то ждёт, перерисовываемся."""

    def wait_icons(self):
        self.icons = QTimer(self)
        self.icons.setInterval(60)
        self.icons.timeout.connect(self.bring)
        self.icons.start()

    def bring(self):
        if album().work():
            self.update()
        if not album().waits():
            self.icons.stop()


class AppRow(QAbstractButton, Icons):
    """Выбранная программа строкой: значок, имя и крестик, а пустая зовёт выбрать."""
    cleared = Signal()

    def __init__(self, value, empty, can_clear=True):
        super().__init__()
        self.one, self.empty, self.can_clear, self.near = known(value), empty, can_clear, False
        self.setFixedHeight(50)
        self.setCursor(Qt.PointingHandCursor)
        self.setMouseTracking(True)
        self.setAccessibleName(self.one["title"] if self.one else empty)
        self.setToolTip(value if value and os.path.dirname(value) else "")
        self.wait_icons()

    def cross(self):
        return QRectF(self.width() - 40, 10, 30, 30) if self.one and self.can_clear else QRectF()

    def mouseMoveEvent(self, event):
        near = self.cross().contains(event.position())
        if near != self.near:
            self.near = near
            self.update()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.near = False
        self.update()

    def mouseReleaseEvent(self, event):
        if self.isDown() and self.cross().contains(event.position()):
            self.setDown(False)
            return self.cleared.emit()
        super().mouseReleaseEvent(event)

    def enterEvent(self, event):
        super().enterEvent(event)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(QPen(QColor(T["ac"]), 1.5) if self.hasFocus() else Qt.NoPen)
        p.setBrush(blend(cool(), T["fg"], .07 if self.underMouse() else 0))
        p.drawRoundedRect(box, 15, 15)
        spot = QRectF(box.left() + 11, box.center().y() - 14, 28, 28)
        if self.one:
            sign(p, spot, self.one)
        else:
            art.sign(p, "app", spot.adjusted(4, 4, -4, -4), T["ac"], 2)
        text(p, box.adjusted(50, 0, -42, 0), self.one["title"] if self.one else self.empty, 13.5, T["fg"], 600, align=LEFT, elide=True)
        cross = self.cross()
        if cross.isEmpty():
            p.save()
            p.translate(box.right() - 20, box.center().y())
            p.rotate(-90)
            art.sign(p, "down1", QRectF(-7, -7, 14, 14), T["mu"], 2.2)
            p.restore()
        else:
            if self.near:
                p.setPen(Qt.NoPen)
                p.setBrush(blend(cool(), T["fg"], .16))
                p.drawEllipse(cross)
            art.sign(p, "x", cross.adjusted(9, 9, -9, -9), T["fg"] if self.near else T["mu"])


class Rows(QWidget, Icons):
    """Сам список. Рисуем и просим значки только для видимых строк."""
    picked = Signal(object)

    def __init__(self, many):
        super().__init__()
        self.many, self.items, self.rows, self.hot, self.taken, self.key = many, [], [], None, {}, None
        self.setMouseTracking(True)
        self.wait_icons()

    def put(self, items, word=""):
        self.items, y, self.rows = items, 4.0, []
        low = word.lower().strip()
        fits = [one for one in items if not low or low in one["title"].lower() or low in one["who"]]
        fits.sort(key=lambda one: (not one["title"].lower().startswith(low)) if low else 0)
        for title, some in (("Сейчас открыты", [o for o in fits if o["open"] is True]), ("Работают в фоне", [o for o in fits if o["open"] == "back"]), ("Все программы и игры", [o for o in fits if not o["open"]])):
            if not some:
                continue
            self.rows.append((title, QRectF(14, y, 300, HEAD)))
            y += HEAD
            for one in some:
                self.rows.append((one, QRectF(6, y, 0, ROW)))
                y += ROW
            y += 6
        self.key = next((n for n, (one, _) in enumerate(self.rows) if isinstance(one, dict)), None) if low else None
        self.setFixedHeight(round(y + 4))
        self.update()

    def spot(self, box):
        return QRectF(box.left(), box.top(), self.width() - 12, box.height())

    def at(self, point):
        return next((n for n, (one, box) in enumerate(self.rows) if isinstance(one, dict) and self.spot(box).contains(point)), None)

    def mouseMoveEvent(self, event):
        hot = self.at(event.position())
        if hot != self.hot:
            self.hot = hot
            self.setCursor(Qt.PointingHandCursor if hot is not None else Qt.ArrowCursor)
            self.update()

    def leaveEvent(self, _):
        self.hot = None
        self.update()

    def mouseReleaseEvent(self, event):
        n = self.at(event.position())
        if n is not None and event.button() == Qt.LeftButton:
            self.take(n)

    def take(self, n):
        one = self.rows[n][0]
        if self.many:
            if one["who"] in self.taken:
                del self.taken[one["who"]]
            else:
                self.taken[one["who"]] = one
            self.update()
        self.picked.emit(one)

    def step(self, by):
        able = [n for n, (one, _) in enumerate(self.rows) if isinstance(one, dict)]
        if able:
            at = able.index(self.key) + by if self.key in able else 0
            self.key = able[max(0, min(len(able) - 1, at))]
            self.update()
            return self.rows[self.key][1]
        return None

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        seen, wait = QRectF(event.rect()), False
        for n, (one, box) in enumerate(self.rows):
            if box.bottom() < seen.top() or box.top() > seen.bottom():
                continue
            if isinstance(one, str):
                text(p, box, one, 11.5, T["mu"], 700, align=LEFT)
                continue
            box, on = self.spot(box), one["who"] in self.taken
            if on or n in (self.hot, self.key):
                p.setPen(Qt.NoPen)
                tone = QColor(T["ac"])
                tone.setAlphaF(.16)
                p.setBrush(tone if on else blend(T["card"], T["fg"], .07))
                p.drawRoundedRect(box.adjusted(2, 1, -2, -1), 14, 14)
            wait |= not sign(p, QRectF(box.left() + 12, box.center().y() - 15, 30, 30), one)
            text(p, box.adjusted(54, 0, -46, 0), one["title"], 13.5, T["fg"], 600, align=LEFT, elide=True)
            if self.many:
                spot = QRectF(box.right() - 36, box.center().y() - 10, 20, 20)
                p.setPen(Qt.NoPen if on else QPen(QColor(T["mu"]), 1.6))
                p.setBrush(QColor(T["ac"]) if on else Qt.NoBrush)
                p.drawRoundedRect(spot, 7, 7)
                if on:
                    art.sign(p, "ok", spot.adjusted(3.5, 3.5, -3.5, -3.5), T["on"], 3)
        if wait and album().waits():
            self.icons.start()


class Picker(QWidget):
    """Окно выбора поверх страницы. many — можно отметить несколько."""
    arrived = Signal(object)
    WIDE, HIGH = 440, 560

    def __init__(self, host, done, many=False, taken=(), links=True):
        super().__init__(host)
        from .panel import Flat
        self.done, self.many, self.links, self.t, self.anim = done, many, links, 0.0, None
        self.near = False
        self.setMouseTracking(True)
        self.setGeometry(host.rect())
        host.installEventFilter(self)
        self.find = QLineEdit(self)
        self.find.setPlaceholderText("Найти программу или игру")
        self.find.setStyleSheet(f"QLineEdit {{ background: {cool().name()}; color: {T['fg']}; border: 0; border-radius: 15px; padding: 0 14px 0 42px; font-size: 14px; }}")
        self.find.textChanged.connect(self.search)
        Lens(self.find)
        self.find.installEventFilter(self)
        self.rows = Rows(many)
        self.rows.taken = {system.program(v): known(v) for v in taken}
        self.rows.picked.connect(self.took)
        self.area = QScrollArea(self)
        self.area.setWidgetResizable(True)
        self.area.setFrameShape(QScrollArea.NoFrame)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.area.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        self.area.setWidget(self.rows)
        self.file = Flat("Указать файл", "dir", slot=self.browse, high=42)
        self.ok = Flat("Готово", "ok", True, self.finish, 42)
        for item in (self.file, self.ok):
            item.setParent(self)
        self.ok.setVisible(many)
        self.items, self.loading = [], True
        self.arrived.connect(self.fill)
        def read():
            now = running()
            return now + (hidden({one["who"] for one in now}) if self.many else []), installed()
        if _found:
            self.fill(read())
        else:                                         # первый раз «Пуск» читаем в стороне
            def look():
                made = read()
                try:
                    self.arrived.emit(made)
                except RuntimeError:
                    pass
            threading.Thread(target=look, daemon=True).start()
        self.lay()
        self.show()
        self.raise_()
        self.find.setFocus()
        if reduced_motion():
            self.go(1.0)
        else:
            self.anim = animate(self, 0.0, 1.0, 240, self.go, QEasingCurve.OutQuint)

    def fill(self, made):
        now, rest = made
        here = {one["who"] for one in now}
        seen, others = set(here), []
        for one in rest:
            mark = one["who"] if self.many else one["path"]
            if one["who"] in system.SACRED and self.many or one["path"].lower().endswith(".url") and not self.links or one["who"] in here or mark in seen:
                continue
            seen.add(mark)
            others.append(one)
        lost = [one for who, one in self.rows.taken.items() if who not in here and who not in {o["who"] for o in others}]
        self.items, self.loading = [*now, *lost, *others], False
        self.search()

    def search(self, *_):
        self.rows.put(self.items, self.find.text())
        self.area.verticalScrollBar().setValue(0)
        self.tell()

    def tell(self):
        n = len(self.rows.taken)
        self.ok.setText(f"Готово · {n}" if n else "Готово")
        self.lay()
        self.update()

    def card(self):
        w, h = min(self.WIDE, self.width() - 40), min(self.HIGH, self.height() - 60)
        return QRectF((self.width() - w) / 2, (self.height() - h) / 2 + (1 - self.t) * 16, w, h)

    def lay(self):
        box = self.card()
        x, y, w = round(box.left()), round(box.top()), round(box.width())
        self.find.setGeometry(x + 16, y + 58, w - 32, 44)
        low = round(box.bottom()) - 58
        self.area.setGeometry(x + 10, y + 110, w - 16, low - 8 - y - 110)
        self.file.move(x + 16, low)
        self.ok.move(x + w - 16 - self.ok.width(), low)

    def go(self, value):
        self.t = value
        self.lay()
        self.update()

    def eventFilter(self, who, event):
        if who is self.parentWidget() and event.type() == QEvent.Resize:
            self.setGeometry(who.rect())
            self.lay()
        elif who is self.find and event.type() == QEvent.KeyPress:
            if event.key() in (Qt.Key_Down, Qt.Key_Up):
                box = self.rows.step(1 if event.key() == Qt.Key_Down else -1)
                if box is not None:
                    self.area.ensureVisible(10, round(box.center().y()), 0, ROW)
                return True
            if event.key() in (Qt.Key_Return, Qt.Key_Enter):
                if self.rows.key is not None:
                    self.rows.take(self.rows.key)
                elif self.many:
                    self.finish()
                return True
            if event.key() == Qt.Key_Escape:
                self.close_()
                return True
        return False

    def mousePressEvent(self, event):
        event.accept()
        if not self.card().contains(event.position()) or self.cross().contains(event.position()):
            self.close_()

    def cross(self):
        box = self.card()
        return QRectF(box.right() - 48, box.top() + 14, 32, 32)

    def wheelEvent(self, event):
        event.accept()

    def mouseMoveEvent(self, event):
        near = self.cross().contains(event.position())
        if near != self.near:
            self.near = near
            self.setCursor(Qt.PointingHandCursor if near else Qt.ArrowCursor)
            self.update()

    def leaveEvent(self, _):
        self.near = False
        self.update()

    def took(self, one):
        if self.many:
            return self.tell()
        self.close_()
        self.done(one)

    def finish(self):
        self.close_()
        self.done(list(self.rows.taken.values()))

    def browse(self):
        got = QFileDialog.getOpenFileName(self.window(), "Программа", os.environ.get("PROGRAMFILES", "") or os.path.expanduser("~"))[0]
        if not got:
            return
        one = entry(nice(got), got)
        if self.many:
            self.rows.taken[one["who"]] = one
            self.items.insert(0, one)
            return self.search()
        self.took(one)

    def close_(self):
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        halt(self.anim)
        if reduced_motion():
            return self.gone()
        self.anim = animate(self, self.t, 0.0, 140, self.go, QEasingCurve.OutCubic, self.gone)

    def gone(self):
        self.hide()
        self.deleteLater()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.fillRect(self.rect(), QColor(0, 0, 0, round(120 * self.t)))
        box = self.card()
        path = QPainterPath()
        path.addRoundedRect(box, 26, 26)
        p.fillPath(path, QColor(T["card"]))
        text(p, QRectF(box.left() + 22, box.top() + 14, box.width() - 80, 34), "Какие закрыть" if self.many else "Программа или игра", 17, T["fg"], 800, True, LEFT)
        p.setPen(Qt.NoPen)                            # кнопка, а не голый крестик: кружок и отклик под мышью
        p.setBrush(blend(T["card"], T["fg"], .18 if self.near else .08))
        p.drawEllipse(self.cross())
        art.sign(p, "x", self.cross().adjusted(9, 9, -9, -9), T["fg"] if self.near else T["mu"], 2.2)
        if self.loading or not self.rows.rows:
            text(p, QRectF(self.area.geometry()), "Смотрю, что установлено" if self.loading else "Ничего не нашлось", 13, T["mu"], 600)


class Lens(QWidget):
    """Лупа поверх поля поиска."""

    def __init__(self, field):
        super().__init__(field)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setGeometry(14, 12, 20, 20)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(T["mu"]), 2, Qt.SolidLine, Qt.RoundCap))
        p.drawEllipse(QRectF(2, 2, 11, 11))
        p.drawLine(12, 12, 17, 17)
