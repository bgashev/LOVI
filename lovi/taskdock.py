"""«Диспетчер»: капсула у логотипа со значками открытых инструментов и список под ней.

В списке всё, что открыто, что делается в фоне, готовое и «Не закончено» (черновики). Источники опрашиваются,
так что инструментам ничего знать о диспетчере не нужно. Капсула никого не теснит: ширину ей каждый миг даёт
шапка (fit), и лишние значки уходят в число у стрелки."""
import math
import os
import time

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from . import pace
from . import drafts as keep
from . import voiceparts
from .island import COMPRESSOR, CONVERTER, LOADER, TOOLS
from .opened import CARD, SECTIONS, Opened, memory
from .parts import font
from .widgets import T, reduced_motion
from .toolparts import draw_icon, painter

WIDE, ROW, HEAD, FOOT, SPLIT = 410, 56, 8, 58, 30
SLIM = 46                                  # строка без дел: только имя и файл
LOOK, SHOW = 330, .16                      # окошко с экраном инструмента: ширина и сколько подождать под мышью
PATIENCE = .8    # короткие дела не мелькают
LINGER = 600.0   # готовое ждёт в списке, пока не откроют
TOAST = 3.2
MOST = 5
CELL, TALL, CHEV, PAD = 34, 32, 26, 4      # капсула: значок, высота, стрелка, поля
ROUND = 18                                 # углы панели
GOING = "#3FB37F"                          # точка «работает само»
SLOW = .30       # с: появиться и пропасть
LEAVE = .46           # секунд уходит закрытая строка


class Job:
    def __init__(self, key, name, icon, share, info, cancel, open_, outcome):
        self.key, self.name, self.icon = key, name, icon
        self.share, self.info = share, info
        self.cancel, self.open, self.outcome = cancel, open_, outcome


def short(text, limit=60):
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[:limit - 1] + "…"


def units_share(units):
    done = [1.0 if u.state in ("done", "fail") else float(u.progress or 0) for u in units]
    return (sum(done) / len(done) if done else 0.0,
            f"{sum(u.state in ('done', 'fail') for u in units)} из {len(units)}")


def collect(host):
    """Все дела, что идут прямо сейчас: (задача, «видно ли её и так на экране»)."""
    found = []
    section = getattr(host, "section", LOADER)
    home = getattr(host, "state", "home") == "home"
    page = host.tools.page if section == TOOLS else None

    def go(index):
        def run():
            if host.state != "home":
                host.go_home()
            host.set_section(index)
        return run

    for task in getattr(host, "tasks", ()):
        if task.status == "run":
            job = Job(("load", id(task)), short(task.title), "loader", task.progress, task.detail,
                      task.stop, go(LOADER), lambda task=task: task.status)
            found.append((job, section == LOADER))
    for index, screen, stage, name, icon in (
            (CONVERTER, host.converter, "stage", "Конвертация", "convert"),
            (COMPRESSOR, host.compressor, "report", "Сжатие", "compress")):
        if screen.state == "work":
            share, info = units_share(getattr(screen, stage).units)
            job = Job((icon,), name, icon, share, info, screen.cancel, go(index),
                      lambda screen=screen: "done" if screen.state == "done" else "stopped")
            found.append((job, home and section == index))

    def open_tool(key):
        def run():
            go(TOOLS)()
            host.tools.open(key)
        return run

    for key, tool in list(host.tools.pages.items()):
        for work, mark in ((tool.work, ""),):
            if not work.running:
                continue
            name = tool.title.split(" · ")[0]
            if key == "llm":
                name = "Скачиваю модель"
            job = Job((key, mark), name, key, work.share, getattr(work, "caption", ""),
                      work.cancel, open_tool(key), lambda work=work: work.outcome)
            seen = page is tool
            if key == "llm" and page is None and section == TOOLS:   # загрузку и так видно в поле
                seen = getattr(getattr(host.tools, "ask", None), "mode", "") == "loading"
            found.append((job, home and seen))

    wish = getattr(host, "wish", None)
    if wish is not None and wish.running:                       # докачиваем то, что отметили в установщике
        found.append((Job(("wish", wish.key), "Скачиваю: " + wish.title, "llm", wish.share, "", wish.cancel, lambda: None,
                          lambda: wish.outcome or "stopped"), False))

    torrents = getattr(host, "torrents", None)
    if torrents is not None and getattr(torrents, "alive", False):
        window = getattr(host, "viewers", {}).get("torrent")
        seen = bool(window is not None and window.isActiveWindow())
        for item in torrents.items:
            if item.finished or item.paused or item.error or item.queued:
                continue
            speed = f"{item.down / 1048576:.1f} МБ/с".replace(".", ",")
            job = Job(("torrent", item.key), short(item.name), "viewtorrent", item.progress, speed,
                      lambda key=item.key: torrents.engine.pause(key),
                      lambda: host.tools.open("viewtorrent"),
                      lambda key=item.key: next(("done" for i in torrents.items
                                                 if i.key == key and i.finished), "stopped"))
            found.append((job, seen))
    return found


class Row:
    def __init__(self, job, now):
        self.job, self.born = job, now
        self.shown = job.share   # нарисованная доля плавно догоняет настоящую
        self.state = "run"       # run / done / error
        self.ended = 0.0
        self.first = (now, job.share)

    def eta(self, now):
        start, share = self.first
        passed, gained = now - start, self.job.share - share
        if passed < 4 or gained < .02:
            return ""
        left = passed / gained * (1 - self.job.share)
        return f"ещё {left / 60:.0f} мин" if left >= 90 else f"ещё {max(1, left):.0f} с"

    def line(self, now):
        if self.state == "done":
            return "Готово"
        if self.state == "error":
            return "Не получилось"
        parts = [f"{self.job.share * 100:.0f}%", short(self.job.info, 26), self.eta(now)]
        return " · ".join(p for p in parts if p)


def _sign(p, glyph, rect, colour):
    draw_icon(p, glyph[5:], rect.center(), rect.width() - 2, QColor(colour))


def glyph(p, kind, c, colour):
    """Крестик и корзина: тонкие, одной толщины."""
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(colour, 1.7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    if kind == "close":
        p.drawLine(c + QPointF(-4, -4), c + QPointF(4, 4))
        p.drawLine(c + QPointF(-4, 4), c + QPointF(4, -4))
        return
    for a, b in (((-6, -4), (6, -4)), ((-2, -4), (-2, -6)), ((-2, -6), (2, -6)), ((2, -6), (2, -4)),
                 ((-4.5, -4), (-3.5, 6)), ((-3.5, 6), (3.5, 6)), ((3.5, 6), (4.5, -4))):
        p.drawLine(c + QPointF(*a), c + QPointF(*b))


def art(tool):
    """Иллюстрация по эталону: цветной шар под матовым стеклом со значком инструмента."""
    name = "task:" + tool
    voiceparts.EXTRA.setdefault(name, _sign)
    return voiceparts.badge(name)


def ago(when, now):
    passed = max(0, now - when)
    if passed < 3600:
        return f"{max(1, passed // 60):.0f} мин назад"
    if passed < 86400:
        return f"{passed // 3600:.0f} ч назад"
    return "вчера" if passed < 172800 else f"{passed // 86400:.0f} дн. назад"


def soft(t):
    """Плавно и в начале, и в конце."""
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def ease(t):
    return t * t * (3 - 2 * t)


def services(host):
    return (getattr(host, name, None) for name in ("hotkey", "dock", "desk"))


def icons(dock):
    return sum(i["k"] != "gap" for i in dock.state["items"])


def saved_widgets(desk):
    return len(desk.state.get("all") or ())


def pet_out(desk):
    return bool(desk.state.get("pet", {}).get("on"))


def background(host, key):
    """Что инструмент делает, пока на него не смотрят. Пусто — просто открыт."""
    hotkey, dock, desk = services(host)
    if key == "qwerty" and hotkey is not None and hotkey.guarding:
        day, whole = hotkey.counted()
        return f"Исправлено сегодня: {day} · всего: {whole}"
    if key == "hotkey" and hotkey is not None:
        on = sum(one["on"] for one in hotkey.all)
        return f"Сценариев включено: {on} из {len(hotkey.all)}" if on else ""
    if key == "dock" and dock is not None and dock.state["on"]:
        side = {"l": "слева", "t": "сверху", "r": "справа"}.get(dock.state.get("pos"), "снизу")
        hides = " · сам прячется" if dock.state.get("hide") else ""
        return f"На экране {side} · значков: {icons(dock)}{hides}"
    if key == "widget" and desk is not None:
        words = []
        if desk.state["on"] and desk.tiles:
            words.append(f"На столе виджетов: {len(desk.tiles)}")
        if pet_out(desk):
            words.append("персонаж на столе" if words else "Персонаж на столе")
        return " · ".join(words)
    return ""


def idle(host, key):
    """Что сказать об открытом инструменте, который сейчас ничего не делает."""
    hotkey, dock, desk = services(host)
    if key == "qwerty" and hotkey is not None:
        return f"Слежение выключено · исправлено всего: {hotkey.counted()[1]}"
    if key == "hotkey" and hotkey is not None:
        return f"Все сценарии выключены: {len(hotkey.all)}" if hotkey.all else "Сценариев пока нет"
    if key == "dock" and dock is not None:
        return f"Выключен · значков: {icons(dock)}"
    if key == "widget" and desk is not None:
        saved = saved_widgets(desk)
        if saved and not desk.state["on"]:
            return f"Виджеты скрыты · сохранено: {saved}"
        return f"Сохранено виджетов: {saved}" if saved else "На столе пусто"
    return "Открыт, ничего не делает"


class Entry:
    """Строка диспетчера и её значок. sort: tool, job, draft, title."""

    def __init__(self, key, sort, icon, name, note, share=None, mark=False, busy=False, go=None, close=None, sure=""):
        self.key, self.sort, self.icon, self.name, self.note = key, sort, icon, name, note
        self.share, self.mark, self.busy = share, mark, busy
        self.go, self.close, self.sure = go, close, sure     # sure — что переспросить перед закрытием
        self.live = busy                                    # работает в фоне: рядом пляшут полоски
        self.tall = SPLIT if sort == "title" else SLIM if sort == "draft" else ROW


class Living:
    """То, что плавно появляется и плавно пропадает: at — насколько оно уже тут."""

    def __init__(self, entry, at=0.0):
        self.entry, self.at, self.goal, self.wait = entry, at, 1.0, 0.0

    def step(self, passed):
        if self.wait > 0:                       # уходят не все разом, а друг за другом
            self.wait -= passed
            return
        if self.at != self.goal:
            by = passed / (SLOW if self.goal else LEAVE)
            self.at = min(self.goal, self.at + by) if self.goal > self.at else max(self.goal, self.at - by)


def ranked(entries, here):
    """Сверху то, что открыто сейчас, ниже то, что работает, дальше остальное такими же лентами."""
    now, runs, rest, drafts = [], [], [], []
    for one in entries:
        if one.sort != "title":
            (now if one.key == here else runs if one.busy or one.share is not None else drafts if one.sort == "draft" else rest).append(one)
    out = []
    for name, group in (("Сейчас", now), ("Работает", runs), ("Ещё открыто" if now or runs else "Открыто", rest), ("Не закончено", drafts)):
        if group:
            out += [Entry(("title", name.split()[-1].lower()), "title", "", name, ""), *group]
    return out


def merge(old, entries, calm=False):
    """Новый список на месте старого: ушедшие тают там, где стояли, новые проступают на своём месте."""
    have = {one.entry.key: one for one in old}
    out = []
    for entry in entries:
        one = have.pop(entry.key, None)
        if one is None:
            one = Living(entry, 1.0 if calm else 0.0)
        one.entry, one.goal, one.wait = entry, 1.0, 0.0
        out.append(one)
    before, turn = None, 0
    for one in old:
        if one.entry.key in have:
            if one.goal:
                one.wait, turn = turn * .055, turn + 1
            one.goal = 0.0
            if calm or one.at <= 0:
                continue
            out.insert(out.index(before) + 1 if before in out else 0, one)
        before = one
    return out


class Glance(QWidget):
    """Окошко под капсулой: экран инструмента, на чей значок навели. Мышь не ловит, имя подписано снизу."""

    def __init__(self, dock):
        super().__init__(dock.host)
        self.dock = dock
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.key, self.name, self.shot, self.anchor = None, "", None, 0.0
        self.show_at, self.goal, self.stamp = 0.0, 0.0, 0.0
        self.clock = QTimer(self)
        pace.tune(self.clock)
        self.clock.timeout.connect(self.step)
        self.hide()

    def ask(self, entry, anchor):
        """Навели на значок (entry) или увели мышь (None)."""
        key = entry.key[1] if entry is not None and entry.sort == "tool" else None
        if key is None:
            return self.drop()
        self.anchor, self.goal = anchor, 1.0
        if key == self.key:
            return self.clock.start()
        shot = self.dock.kept.shot(key)
        if shot is None or shot.isNull():
            return self.drop()
        ratio = self.devicePixelRatioF()
        self.shot = shot.scaledToWidth(round(LOOK * ratio), Qt.SmoothTransformation)
        self.shot.setDevicePixelRatio(ratio)
        self.key, self.name = key, entry.name
        if not self.isVisible():                       # чуть ждём: мимо проехавшая мышь ничего не открывает
            self.show_at, self.stamp = 0.0, time.monotonic() + SHOW
        self.place()
        self.clock.start()
        self.update()

    def drop(self):
        self.goal = 0.0
        if self.isVisible():
            self.stamp = time.monotonic()
            self.clock.start()
        else:
            self.key = None
            self.clock.stop()

    def place(self):
        high = min(LOOK * .72, self.shot.height() / self.shot.devicePixelRatio()) + 30
        x = max(12.0, min(self.anchor - LOOK / 2, self.dock.host.width() - LOOK - 12))
        self.setGeometry(round(x) - 14, TALL + 11 + 2, LOOK + 28, round(high) + 34)

    def step(self):
        now = time.monotonic()
        if now < self.stamp:
            return
        passed, self.stamp = min(.05, now - self.stamp), now
        if not self.isVisible() and self.goal:
            self.show()
            self.raise_()
        speed = passed / (.18 if self.goal else .14)
        self.show_at = min(1.0, self.show_at + speed) if self.goal else max(0.0, self.show_at - speed)
        if not self.goal and not self.show_at:
            self.key = None
            self.hide()
        if self.show_at == self.goal:
            self.clock.stop()
        self.update()

    def paintEvent(self, _):
        if self.shot is None:
            return
        p = painter(self)
        k = ease(self.show_at)
        p.setOpacity(k)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        box = QRectF(14, 8 - 8 * (1 - k), LOOK, self.height() - 34)
        p.setPen(Qt.NoPen)
        for spread, alpha in ((12, 8), (7, 12), (3, 16)):
            p.setBrush(QColor(0, 0, 0, alpha))
            p.drawRoundedRect(box.adjusted(-spread, -spread + 6, spread, spread + 6), 18 + spread, 18 + spread)
        shape = QPainterPath()
        shape.addRoundedRect(box, 18, 18)
        p.fillPath(shape, QColor(T["card"]))
        p.save()
        p.setClipPath(shape)
        screen = box.adjusted(0, 0, 0, -30)
        p.fillRect(screen, QColor(T["bg"]))
        tall = self.shot.height() / self.shot.devicePixelRatio()
        p.drawPixmap(QRectF(box.x(), box.y(), LOOK, tall).intersected(screen), self.shot,
                     QRectF(0, 0, self.shot.width(), min(1.0, screen.height() / tall) * self.shot.height()))
        p.restore()
        p.setPen(QColor(T["fg"]))
        p.setFont(font(12))
        p.drawText(QRectF(box.x(), box.bottom() - 30, LOOK, 30), Qt.AlignCenter, self.name)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(T["line"]), 1))
        p.drawPath(shape)


class Strip(QWidget):
    """Капсула у логотипа. Шире, чем дала шапка, не бывает: лишнее уходит в число у стрелки."""

    def __init__(self, dock):
        super().__init__(dock.host)
        self.dock = dock
        self.beads, self.at, self.goal, self.room = [], 0.0, 0.0, 10000.0
        self.words, self.told, self.hot, self.more, self.boxes = "", 0.0, None, 0, []
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.resize(1, TALL)
        self.hide()

    # --- сколько места ---
    def least(self):
        """Меньше уже никак: стрелка с числом."""
        return 2 * PAD + CHEV + 14

    def text_wide(self):
        return QFontMetricsF(font(12)).horizontalAdvance(self.words) + 16 if self.words else 0.0

    def chosen(self):
        """Какие значки показать: последние открытые, а текущий всегда."""
        alive = [b for b in self.beads if b.wanted]
        fit = len(alive)
        if 2 * PAD + CHEV + fit * CELL > self.room:
            fit = max(0, int((self.room - 2 * PAD - CHEV - 16) // CELL))
        if fit >= len(alive):
            return alive, 0
        current = next((b for b in alive if b.entry.key == self.dock.here), None)
        shown = alive[len(alive) - fit:] if fit else []
        if fit and current is not None and current not in shown:
            shown = [current, *shown[1:]]
        return shown, len(alive) - len(shown)

    def put(self, entries, calm):
        self.beads = merge(self.beads, entries, calm)
        keys = {e.key for e in entries}
        for bead in self.beads:
            bead.wanted = bead.entry.key in keys
        self.plan()

    def plan(self):
        shown, self.more = self.chosen()
        for bead in self.beads:
            bead.goal = 1.0 if bead in shown else 0.0

    def wide(self):
        wide = 2 * PAD + CHEV + sum(CELL * ease(b.at) for b in self.beads) + (16 if self.more else 0)
        spare = max(0.0, self.room - wide)
        text = self.text_wide() * ease(self.told)
        return wide + (min(text, spare) if spare >= 70 else 0.0)

    def fit(self, room):
        """Шапка сказала, сколько места есть прямо сейчас."""
        if room != self.room:
            self.room = room
            self.plan()
        if self.wide() > room:                 # места не стало: не доигрываем, а сразу уступаем
            self.told = 0.0
            for bead in self.beads:
                bead.at = min(bead.at, bead.goal)
        self.lay()

    def lay(self):
        wide = max(1, round(min(self.wide(), max(self.room, 1.0))))
        if self.width() != wide:
            self.setFixedWidth(wide)
        alive = self.at > 0 and self.room >= self.least()
        if alive == self.isHidden():
            self.setVisible(alive)
        # шапка зовёт сюда на каждом кадре окна: без перемен перерисовываемся не чаще пяти раз в секунду
        now, seen = time.monotonic(), (wide, self.width(), self.room, self.at, self.told, self.more,
                                       tuple((b.entry.key, b.at) for b in self.beads))
        if seen != getattr(self, "seen", None) or now - getattr(self, "painted", 0.0) >= .2:
            self.seen, self.painted = seen, now
            self.update()

    def moving(self):
        return self.at != self.goal or any(b.at != b.goal for b in self.beads) or self.told != (1.0 if self.words else 0.0)

    def step(self, passed):
        by = passed / SLOW
        self.at = min(self.goal, self.at + by) if self.goal > self.at else max(self.goal, self.at - by)
        want = 1.0 if self.words else 0.0
        self.told = min(want, self.told + by) if want > self.told else max(want, self.told - by)
        for bead in self.beads:
            bead.step(passed)
        self.beads = [b for b in self.beads if b.wanted or b.at > 0]

    # --- мышь и клавиши ---
    def hit(self, at):
        return next((bead for box, bead in self.boxes if box.contains(at)), None)

    def tip_rect(self):
        box = next((box for box, bead in self.boxes if bead is self.hot), None)
        return box.toRect() if box is not None else self.rect()

    def mouseMoveEvent(self, event):
        hot = self.hit(event.position())
        if hot is not self.hot:
            self.hot = hot
            box = next((box for box, bead in self.boxes if bead is hot), None)
            peek = self.dock.glimpse
            if not self.dock.opened:
                peek.ask(hot.entry if hot else None, self.x() + box.center().x() if box is not None else 0)
            # у инструмента имя написано прямо в окошке, второе всплывающее не нужно
            self.setToolTip("" if peek.key else hot.entry.name if hot else "Открытые инструменты")
            self.update()

    def leaveEvent(self, _):
        self.hot = None
        self.dock.glimpse.drop()
        self.update()

    def mouseReleaseEvent(self, event):
        self.dock.glimpse.drop()
        bead = self.hit(event.position())
        if not self.rect().contains(event.position().toPoint()):
            return
        if event.button() == Qt.MiddleButton and bead:
            return self.dock.shut(bead.entry)
        if event.button() != Qt.LeftButton:
            return
        if bead:
            self.dock.go(bead.entry)
        else:
            self.dock.toggle()

    def contextMenuEvent(self, event):
        bead = self.hit(QPointF(event.pos()))
        if bead is None:
            return
        from .hotkey import art as signs
        from .studio import menu
        entry = bead.entry
        sign = lambda name: (lambda p, rect, colour: signs.sign(p, name, rect, colour))
        rows = [("Открыть", lambda: self.dock.go(entry), sign("app"))]
        if entry.close:
            rows.append((entry.sure or "Закрыть", lambda: self.dock.shut(entry, True), sign("x")))
        menu(self.window(), rows).popup(event.globalPos())

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space, Qt.Key_Down):
            return self.dock.toggle()
        super().keyPressEvent(event)

    # --- вид ---
    def paintEvent(self, _):
        p = painter(self)
        p.setOpacity(ease(self.at))
        box = QRectF(self.rect())
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#000000") if QColor(T["bg"]).lightness() < 128 else voiceparts.cool())   # как у переключателя посередине
        p.drawRoundedRect(box, TALL / 2, TALL / 2)
        self.boxes = []
        x = float(PAD)
        for bead in self.beads:
            k = ease(bead.at)
            if k <= 0:
                continue
            cell = QRectF(x, 0, CELL * k, TALL)
            self.boxes.append((cell, bead))
            self.bead(p, bead, cell, k)
            x += CELL * k
        room = box.width() - PAD - CHEV - (16 if self.more else 0) - x
        if self.told > 0 and room > 24:
            p.setOpacity(ease(self.at) * ease(self.told))
            p.setFont(font(12))
            p.setPen(QColor(T["fg"]))
            p.drawText(QRectF(x + 6, 0, room - 6, TALL), Qt.AlignLeft | Qt.AlignVCenter, p.fontMetrics().elidedText(self.words, Qt.ElideRight, int(room - 6)))
        p.setOpacity(ease(self.at))
        c = QPointF(box.right() - PAD - CHEV / 2, TALL / 2)
        if self.more:
            p.setFont(font(12))
            p.setPen(QColor(T["fg"]))
            p.drawText(QRectF(c.x() - 34, 0, 24, TALL), Qt.AlignCenter, str(self.more) if not self.boxes else f"+{self.more}")
        p.setPen(QPen(QColor(T["fg" if self.underMouse() and self.hot is None or self.dock.opened else "mu"]), 1.9, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        by = 2.4 * (1 - 2 * self.dock.grow)
        p.drawPolyline([c + QPointF(-4.6, -by), c + QPointF(0, by), c + QPointF(4.6, -by)])

    def bead(self, p, bead, cell, k):
        from .home import dark_theme, draw_thing
        entry = bead.entry
        p.setOpacity(ease(self.at) * k)
        c = cell.center()
        here = entry.key == self.dock.here
        if here or bead is self.hot:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["card" if QColor(T["bg"]).lightness() > 128 else "soft"]))
            p.drawRoundedRect(QRectF(c.x() - 16 * k, 3, 32 * k, TALL - 6), 13, 13)
        size = 21 * (.4 + .6 * k)
        draw_thing(p, entry.icon, QRectF(c.x() - size / 2, c.y() - size / 2, size, size))
        if entry.busy or entry.share is not None:
            line = QRectF(c.x() - 11, TALL - 4.2, 22, 2.4)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["line"]))
            p.drawRoundedRect(line, 1.2, 1.2)
            p.setBrush(QColor(T["ac"]))
            share = 1.0 if entry.share is None else max(.08, min(1.0, entry.share))
            p.drawRoundedRect(QRectF(line.x(), line.y(), line.width() * share, line.height()), 1.2, 1.2)
        elif entry.mark:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]))
            p.drawEllipse(QPointF(c.x() + 11, 7), 3, 3)


class TaskDock(QWidget):
    """Диспетчер: капсула в шапке и список под ней. Лежит на всё окно прозрачным, щелчок мимо закрывает."""

    def __init__(self, host, sources=None, store=None):
        super().__init__(host)
        self.host = host
        self.sources = sources or (lambda: collect(host))
        self.store = store
        self.kept = Opened(host)
        self.rows = {}       # ключ → Row: дела в фоне и готовое
        self.living = []     # строки списка вместе с теми, что ещё тают
        self.here = ""       # что открыто сейчас
        self.opened, self.grow = False, 0.0
        self.toast, self.toast_at = "", -10.0
        self.looked, self.weighed, self.weight = 0.0, -10.0, 0
        self.stamp = time.monotonic()
        self.hits, self.hot, self.scroll = [], None, 0.0
        self.ask, self.ask_at = None, 0.0     # какую строку переспросили
        self.lit = {}                         # ключ → насколько проступил крестик
        self.shots, self.view, self.view_at, self.over, self.spot = {}, [], 0.0, None, None     # снимки; окошко: что в нём, насколько видно; над чем мышь; где стоит
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.setAccessibleName("Открытые инструменты")
        self.hide()
        self.strip = self.button = Strip(self)
        self.glimpse = Glance(self)          # окошко с экраном под значком капсулы
        self.poll_timer = QTimer(self)
        self.poll_timer.timeout.connect(self.poll)
        self.poll_timer.start(200)
        self.frames = QTimer(self)
        self.frames.setTimerType(Qt.PreciseTimer)
        pace.tune(self.frames)
        self.frames.timeout.connect(self.step)

    # --- данные ---
    def poll(self, now=None):
        now = time.monotonic() if now is None else now
        found = self.sources()
        alive = {job.key for job, _ in found}
        for job, seen in found:
            row = self.rows.get(job.key)
            if row is None or row.state != "run":
                row = self.rows[job.key] = Row(job, now)
                row.told = False
            row.job, row.seen = job, seen
        for key, row in list(self.rows.items()):
            if row.state == "run" and key not in alive:
                outcome = row.job.outcome()
                if outcome in ("done", "error") and now - row.born >= PATIENCE:
                    row.state, row.ended = outcome, now
                    row.job.share = row.shown = 1.0
                    if outcome == "error":
                        from .llm import notebook
                        notebook.error(f"{short(row.job.name, 60)}: не получилось")
                    if not row.seen:
                        self.say(("Готово: " if outcome == "done" else "Не получилось: ") + short(row.job.name, 34), now)
                else:
                    del self.rows[key]
            elif row.state != "run" and (now - row.ended > LINGER and not self.opened or row.seen):
                del self.rows[key]
        for row in self.visible_rows(now):
            if row.state == "run" and not row.told:
                row.told = True
                self.say("Идёт в фоне", now)
        if self.store is not None and now - self.looked > 1.5:
            self.looked = now
            self.look_drafts()
        self.kept.look()
        self.refresh(now)

    def look_drafts(self):
        tools = getattr(self.host, "tools", None)
        if self.store is not None and tools is not None:
            self.store.look_at(tools.pages)

    def unfinished(self):
        """Черновики без тех, что лежат в открытых инструментах: те и так в списке."""
        if self.store is None:
            return []
        busy = set()
        for page in getattr(getattr(self.host, "tools", None), "pages", {}).values():
            read = keep.READ.get(page.key)
            found = read(page) if read and page.key in self.kept.keys else None
            if found:
                busy.add(f"{page.key}|{found[0]}")
        return [d for d in self.store.items if d["id"] not in busy][:MOST]

    def visible_rows(self, now):
        rows = [r for r in self.rows.values() if not r.seen and (r.state != "run" or now - r.born >= PATIENCE)]
        return sorted(rows, key=lambda r: (r.state == "run", r.born))[-MOST:]

    def say(self, text, now):
        self.toast, self.toast_at = text, now

    def entries(self, now):
        """Всё для списка: открытое, дела без открытого инструмента, черновики."""
        out, jobs = [], self.visible_rows(now)
        for key in self.kept.keys:
            state, icon = self.kept.state(key), self.kept.card(key)
            mine = [r for r in jobs if r.job.icon in (key, icon) and r.job.key[0] != "load"]
            note, share = state.note, state.share
            if mine:                                       # дело этого инструмента — в его же строке
                jobs = [r for r in jobs if r not in mine]
                share = sum(r.shown for r in mine) / len(mine) if any(r.state == "run" for r in mine) else None
                note = mine[0].line(now) if len(mine) == 1 else f"Идёт {len(mine)}"
            if share is not None and "%" not in note:
                note = " · ".join(q for q in (note, f"{share * 100:.0f}%") if q)
            running = "" if state.busy or share is not None else background(self.host, key)
            note = running or note or idle(self.host, key)
            out.append(Entry(("tool", key), "tool", icon, self.kept.name(key), note, share, state.unsaved or state.draft, state.busy,
                             lambda key=key: self.kept.go(key), lambda key=key: self.kept.close(key),
                             "Остановить?" if state.busy else "Без сохранения?" if state.unsaved else ""))
            out[-1].live = bool(running) or state.busy or share is not None
        for row in jobs:
            running = row.state == "run"
            out.append(Entry(("job", row.job.key), "job", row.job.icon, row.job.name, row.line(now), row.shown if running else None, False, running,
                             lambda row=row: self.open_job(row), lambda row=row: self.drop_job(row), "Остановить?" if running else ""))
        drafts = self.unfinished()
        for draft in drafts:
            out.append(Entry(("draft", draft["id"]), "draft", self.kept.card(draft["tool"]), os.path.basename(draft["path"]),
                             f"{keep.NAMES[draft['tool']]} · {ago(draft['when'], time.time())}", None, False, False,
                             lambda draft=draft: self.resume(draft["id"]), lambda draft=draft: self.store.drop(draft["id"]), "Удалить?"))
        return out

    # --- что показать ---
    def allowed(self):
        """Стоит ли сейчас в шапке логотип, рядом с которым живёт капсула."""
        host, head = self.host, getattr(self.host, "head", None)
        if getattr(host, "state", "home") != "home":
            return False
        if self.covered() is not None:
            return False
        for name in ("phone_page",):
            page = getattr(host, name, None)
            if page is not None and not page.isHidden():
                return False
        if getattr(host, "peek", False) or getattr(host, "intro", None) or getattr(host, "gate", None) is not None:
            return False
        return head is None or (head.only is None and head.wanted(host.caption))

    def covered(self):
        """Окно поверх всей программы (настройки, «О программе», вход): капсуле там не место."""
        for name in ("sheet", "about", "logins"):
            page = getattr(self.host, name, None)
            if page is not None and (getattr(page, "opened", False) is True or getattr(page, "shown", False) is True):
                return page
        return None

    def refresh(self, now):
        ok = self.allowed()
        entries = self.entries(now) if ok else []
        here = self.kept.current()
        self.here = ("tool", here) if here else ""
        want = ok and bool(entries or self.opened)
        calm = reduced_motion() or not self.host.isVisible()
        if ok:
            icons = [e for e in entries if e.sort in ("tool", "job")] or [e for e in entries if e.sort == "draft"][:1]
            self.strip.put(icons, calm or self.strip.at <= 0)
            self.living = merge(self.living, ranked(entries, self.here), calm or not self.opened)
        self.strip.words = self.toast if now - self.toast_at < TOAST and not self.opened else ""
        self.strip.goal = 1.0 if want else 0.0
        count = len([e for e in entries if e.sort != "title"])
        self.strip.setAccessibleName(f"Открыто: {count}")
        if calm:
            self.strip.at, self.strip.told = self.strip.goal, 1.0 if self.strip.words else 0.0
            for bead in self.strip.beads:
                bead.at = bead.goal
        if self.opened and not ok:
            self.close_panel()
        if (not ok or self.opened) and self.glimpse.key:
            self.glimpse.drop()
        if self.ask and now - self.ask_at > 3:
            self.ask = None
        if self.opened and now - self.weighed > 2:
            self.weighed, self.weight = now, memory()
        self.adapt()
        over = self.covered()
        if over is not None:                   # поверх уже настройки: прячемся сразу, а не доигрываем уход над ними
            self.strip.stackUnder(over)
        elif want:
            self.strip.raise_()
        if self.busy() and not self.frames.isActive():
            self.stamp = time.monotonic()
            self.frames.start()
        if self.opened:
            self.place()
            self.update()

    bare = 0.0

    def busy(self):
        return bool(self.opened and self.bare) or self.strip.moving() or any(one.at != one.goal for one in self.living) or self.opened and self.grow < .999 or not self.opened and self.grow > 0

    # --- место в шапке: соседи главнее ---
    def left(self):
        caption = getattr(self.host, "caption", None)
        return caption.geometry().right() + 11 if caption is not None else 158

    def wanted(self):
        return self.strip.goal > 0 or self.strip.at > 0

    def adapt(self):
        """Спросить у шапки, сколько места до соседа справа, и уложиться в него. Зовётся на каждом кадре."""
        host, head = self.host, getattr(self.host, "head", None)
        self.strip.move(self.left(), 11)
        if head is None:
            return self.strip.fit(max(0.0, host.width() - self.left() - 40.0))
        edge = min(head.edge, *(slot.tx for slot in head.row() if head.here(slot) and slot.x is not None), host.width() - 150.0) \
            if any(head.here(s) and s.x is not None for s in head.row()) else host.width() - 150.0
        if head.centre is not None and not head.centre.isHidden() and head.cx is not None:
            edge = min(edge, head.cx, head.tcx)
        rail = self.rail()
        self.strip.fit(edge - 8 - self.left() - (rail.width() + 6 if rail else 0))
        if rail:
            rail.move(round(self.left() + self.strip.width() + 6) if self.strip.isVisible() else 162, rail.y())

    def rail(self):
        """Капсула чата (история, новый разговор): в LOVI AI стоит сразу за нами."""
        tools = getattr(self.host, "tools", None)
        page = tools.page if tools is not None and getattr(self.host, "section", None) == TOOLS else None
        rail = getattr(page, "rail", None) if page is not None and page.key == "llm" else None
        return rail if rail is not None and not rail.isHidden() else None

    def taken(self):
        """Докуда шапка занята слева, даже если мы сожмёмся до предела."""
        rail = self.rail()
        right = self.left() - 11
        if self.wanted():
            right = self.left() + self.strip.least()
        return right + (rail.width() + 6 if rail else 0)

    def follow(self):
        self.adapt()

    # --- открыть и закрыть ---
    def toggle(self):
        if self.opened:
            return self.close_panel()
        self.look_drafts()
        self.opened, self.scroll = True, 0.0
        now = time.monotonic()
        self.stamp, self.weighed, self.weight = now, now, memory()
        here = self.kept.current()
        self.here = ("tool", here) if here else ""
        self.living = merge([], ranked(self.entries(now), self.here), True)
        self.shots.clear()
        self.place()
        self.show()
        self.raise_()
        self.strip.raise_()
        self.setFocus()
        self.frames.start()
        self.refresh(now)

    def close_panel(self):
        self.opened, self.ask, self.over = False, None, None
        if self.isHidden() or reduced_motion() or not self.host.isVisible():
            self.grow = 0.0
            self.hide()
        else:
            self.setAttribute(Qt.WA_TransparentForMouseEvents)
            self.frames.start()

    def step(self, now=None):
        now = time.monotonic() if now is None else now
        passed, self.stamp = min(.05, max(0.0, now - self.stamp)), now
        if self.opened:
            self.grow += (1.0 - self.grow) * (1 - math.exp(-passed * 15))
            self.grow = 1.0 if self.grow > .999 else self.grow
            self.setAttribute(Qt.WA_TransparentForMouseEvents, False)
            if self.living and not any(one.goal for one in self.living):
                self.bare = now + 1.0           # закрыли последний: скажем об этом и уйдём сами
            elif self.living:
                self.bare = 0.0
            elif self.bare and now > self.bare:
                self.bare = 0.0
                self.close_panel()
        elif self.grow > 0:
            self.grow = max(0.0, self.grow - passed / .24)
            if not self.grow:
                self.hide()
        for row in self.rows.values():
            row.shown += (row.job.share - row.shown) * (1 - math.exp(-passed * 3.5))
        for one in self.living:
            one.step(passed)
        self.living = [one for one in self.living if one.at > 0 or one.goal > 0]
        self.strip.step(passed)
        self.glance(now, passed)
        self.adapt()
        self.update()
        if not self.busy() and not (self.opened and self.glancing()) and not (self.opened and any(r.state == "run" for r in self.rows.values())):
            self.frames.stop()

    # --- действия ---
    def go(self, entry):
        self.close_panel()
        entry.go()
        self.poll()

    def shut(self, entry, sure=False):
        """Закрыть. Идёт работа или пропадёт несделанное — сначала переспросить в самой строке."""
        if not entry.close:
            return
        now = time.monotonic()
        if entry.sure and not sure and self.ask != entry.key:
            self.ask, self.ask_at = entry.key, now
            return self.toggle() if not self.opened else self.update()
        self.ask = None
        entry.close()
        self.poll()

    def spare(self):
        """Лишние: открыты, но ничего не делают, всё сохранено и это не текущий."""
        return [one.entry for one in self.living if one.goal and one.entry.sort == "tool" and not one.entry.busy and not one.entry.mark
                and one.entry.share is None and one.entry.key != self.here and self.kept.state(one.entry.key[1]).note != "Играет"]

    def shut_spare(self):
        for entry in self.spare():
            entry.close()
        self.poll()

    def open_job(self, row):
        row.job.open()
        if row.state != "run":
            self.rows.pop(row.job.key, None)

    def drop_job(self, row):
        if row.state == "run":
            row.job.cancel()
        self.rows.pop(row.job.key, None)

    def resume(self, key):
        said = self.store.resume(key, self.open_tool)
        if said:
            self.say(said, time.monotonic())

    def open_tool(self, tool):
        host = self.host
        host.set_section(TOOLS)
        host.tools.open(tool)
        return host.tools.page

    # --- размеры списка ---
    def place(self):
        if self.geometry() != self.host.rect():
            self.setGeometry(self.host.rect())

    @staticmethod
    def high(one):
        whole = one.entry.tall
        # сначала строка отъезжает, и только потом под ней плавно смыкается место
        return whole * (ease(one.at) if one.goal else soft(one.at / .72))

    def body(self):
        rows = max(ROW, sum(map(self.high, self.living)))         # пустая панель той же высоты: в конце ничего не подпрыгивает
        most = self.height() - 56 - 16 - HEAD - FOOT
        wide = min(WIDE, self.width() - 32)
        return QRectF(min(self.left(), self.width() - wide - 16), 52, wide, HEAD + min(rows, max(most, ROW)) + FOOT)

    def hidden_part(self):
        return max(0.0, sum(map(self.high, self.living)) - (self.body().height() - HEAD - FOOT))

    # --- мышь и клавиши ---
    def hit(self, point):
        return next(((action, one) for box, action, one in self.hits if box.contains(point)), (None, None))

    def mouseMoveEvent(self, event):
        action, one = self.hit(event.position())
        hot = (action, one.key if isinstance(one, Entry) else None)
        self.setCursor(Qt.PointingHandCursor if action else Qt.ArrowCursor)
        if hot != self.hot:
            self.hot = hot
            self.look_at(one if isinstance(one, Entry) and one.sort == "tool" else None)
            self.update()

    def leaveEvent(self, _):
        self.hot = None
        self.look_at(None)
        self.update()

    def look_at(self, entry):
        """Мышь на строке: чуть погодя рядом появится экран этого инструмента."""
        key = entry.key if entry else None
        if key != (self.over[0] if self.over else None):
            self.over = (key, time.monotonic()) if key else None
        if not self.frames.isActive():
            self.stamp = time.monotonic()
            self.frames.start()

    def glance(self, now, passed):
        """Окошко с экраном: один кадр его жизни."""
        key = self.over[0] if self.over and self.opened else None
        if key and (now - self.over[1] >= SHOW or self.view_at > .3):
            if key not in self.shots:
                shot = self.kept.shot(key[1])
                k = self.devicePixelRatioF()
                self.shots[key] = shot.scaledToWidth(round(LOOK * k), Qt.SmoothTransformation) if shot is not None and not shot.isNull() else None
            if self.shots[key] is not None and (not self.view or self.view[-1][0] != key):
                self.view = [*self.view[-1:], [key, 0.0]]
        shown = bool(key and self.shots.get(key) is not None and self.view and self.view[-1][0] == key)
        self.view_at = min(1.0, self.view_at + passed / .2) if shown else max(0.0, self.view_at - passed / .16)
        for one in self.view:
            one[1] = min(1.0, one[1] + passed / .2)
        if self.view and self.view[-1][1] >= 1:
            del self.view[:-1]
        if not self.view_at and not shown:
            self.view, self.spot = [], None
        lit = self.hot[1] if self.hot else None
        for name in {*self.lit, *([lit] if lit else [])}:
            at = self.lit.get(name, 0.0)
            at = min(1.0, at + passed / .14) if name == lit else at - passed / .14
            if at > 0:
                self.lit[name] = at
            else:
                self.lit.pop(name, None)

    def glancing(self):
        """Есть ли чему двигаться: крестики, окошко, ожидание под мышью."""
        lit = self.hot[1] if self.hot else None
        key = self.over[0] if self.over else None
        waits = key and self.shots.get(key, 1) is not None and not (self.view and self.view[-1][0] == key and self.view_at >= 1 and self.view[-1][1] >= 1)
        return bool(waits or not key and self.view_at > 0 or any(at < 1 or name != lit for name, at in self.lit.items()) or lit and lit not in self.lit)

    def mousePressEvent(self, event):
        if not self.body().contains(event.position()):
            return self.close_panel()
        action, entry = self.hit(event.position())
        if action == "go":
            self.go(entry)
        elif action == "shut":
            self.shut(entry)
        elif action == "spare":
            self.shut_spare()

    def wheelEvent(self, event):
        if self.coast is None:
            from .coast import Coast
            self.coast = Coast(self, lambda: self.scroll, self.slide_to, lambda: (0, self.hidden_part()))
        self.coast.wheel(event, 96)

    coast = None

    def slide_to(self, value):
        self.scroll = value
        self.update()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            return self.close_panel()
        super().keyPressEvent(event)

    # --- вид ---
    def paintEvent(self, _):
        p = painter(self)
        come = max(0.0, min(1.0, self.grow if self.opened else soft(self.grow)))
        p.setOpacity(come)
        body = self.body()
        p.translate(body.left() + 40, body.top())               # растёт из своей кнопки и туда же уходит
        p.scale(.965 + .035 * come, .965 + .035 * come)
        p.translate(-body.left() - 40, -body.top() + (come - 1) * 10)
        self.scroll = min(self.scroll, self.hidden_part())
        p.setPen(Qt.NoPen)
        for spread, alpha in ((12, 8), (7, 12), (3, 16)):   # мягкая тень
            p.setBrush(QColor(0, 0, 0, alpha))
            p.drawRoundedRect(body.adjusted(-spread, -spread + 6, spread, spread + 6), ROUND + spread, ROUND + spread)
        p.setBrush(QColor(T["card"]))
        p.setPen(QPen(QColor(T["line"]), 1))
        p.drawRoundedRect(body, ROUND, ROUND)
        self.hits = []
        area = QRectF(body.left(), body.top() + HEAD, body.width(), body.height() - HEAD - FOOT)
        p.save()
        p.setClipRect(area, Qt.IntersectClip)
        y = area.top() - self.scroll
        for one in self.living:
            high = self.high(one)
            if y + high > area.top() and y < area.bottom() and high > 0:
                self.row(p, QRectF(body.left() + 10, y, body.width() - 20, high), one, come, area)
            y += high
        p.restore()
        p.setOpacity(come)
        bare = 1 - min(1.0, sum(soft(one.at * 1.4) for one in self.living))
        if bare > .01:                                          # проступает, пока уходит последняя строка
            words = "Всё закрыто"
            p.setOpacity(come * bare)
            p.setFont(font(13))
            wide = p.fontMetrics().horizontalAdvance(words)
            x, y = area.center().x() - (wide + 34) / 2, area.center().y() + (1 - bare) * 8
            tone = QColor(T["ac"])
            tone.setAlphaF(.18)
            p.setPen(Qt.NoPen)
            p.setBrush(tone)
            p.drawEllipse(QPointF(x + 12, y), 12, 12)
            tick = QPainterPath(QPointF(x + 7.5, y + .5))
            tick.lineTo(x + 10.8, y + 3.8)
            tick.lineTo(x + 16.8, y - 3)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["ac"]), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPath(tick)
            p.setPen(QColor(T["mu"]))
            p.drawText(QRectF(x + 34, y - 12, wide + 6, 24), Qt.AlignLeft | Qt.AlignVCenter, words)
            p.setOpacity(come)
        self.foot(p, body)
        if self.view and self.view_at > 0:
            self.window_(p, body, come)

    def window_(self, p, body, come):
        """Окошко рядом со списком: экран инструмента, как его оставили. Едет следом за строкой."""
        k = ease(self.view_at)
        k_ = self.devicePixelRatioF()
        shot = self.shots[self.view[-1][0]]
        after, ahead = self.width() - body.right() - 26, body.left() - 26
        right = after >= ahead
        wide = min(LOOK, max(after, ahead))
        if wide < 180:
            return                                              # узкое окно: места рядом нет, список не закрываем
        part = wide / LOOK
        high = min(wide * .72, shot.height() / k_ * part)
        x = body.right() + 12 if right else body.left() - 12 - wide
        row = next((box for box, action, one in self.hits if action == "go" and one.key == self.view[-1][0]), None)
        if row is not None:
            want = max(body.top(), min(row.center().y() - high / 2, self.height() - high - 16))
            self.spot = want if self.spot is None else self.spot + (want - self.spot) * .3
        box = QRectF(x + (1 - k) * (-10 if right else 10), self.spot if self.spot is not None else body.top(), wide, high)
        p.setOpacity(come * k)
        p.setPen(Qt.NoPen)
        for spread, alpha in ((12, 8), (7, 12), (3, 16)):
            p.setBrush(QColor(0, 0, 0, alpha))
            p.drawRoundedRect(box.adjusted(-spread, -spread + 6, spread, spread + 6), 18 + spread, 18 + spread)
        shape = QPainterPath()
        shape.addRoundedRect(box, 18, 18)
        p.fillPath(shape, QColor(T["bg"]))
        p.save()
        p.setClipPath(shape, Qt.IntersectClip)
        for key, at in self.view:
            pix = self.shots.get(key)
            if pix is not None:
                p.setOpacity(come * k * ease(at))
                p.drawPixmap(QRectF(box.x(), box.y(), wide, pix.height() / k_ * part), pix, QRectF(pix.rect()))
        p.restore()
        p.setOpacity(come * k)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(T["line"]), 1))
        p.drawPath(shape)

    def row(self, p, box, one, come, area):
        from .home import draw_thing
        entry, k = one.entry, ease(one.at) if one.goal else soft((one.at - .4) / .6)
        p.setOpacity(come * k * k)
        whole = entry.tall
        away = 14 * (k - 1) if one.goal else 46 * (1 - k)       # новая приходит слева, ненужная уезжает вправо
        box = QRectF(box.left() + away, (box.center().y() if one.goal else box.top() + box.height() / 2) - whole / 2, box.width(), whole)
        if entry.sort == "title":
            p.setPen(QColor(T["mu"]))
            p.setFont(font(11))
            words = entry.name
            if words == "Открыто":
                words += f": {sum(o.entry.sort == 'tool' and bool(o.goal) for o in self.living)}"
            head = box.adjusted(12, 4, -12, 0)
            p.drawText(head, Qt.AlignLeft | Qt.AlignVCenter, words)
            if one is next((o for o in self.living if o.entry.sort == "title"), None):
                alive = sum(bool(o.entry.live and o.goal) for o in self.living)
                if alive:                                       # справа от первого заголовка: сколько трудится само
                    p.drawText(head, Qt.AlignRight | Qt.AlignVCenter, f"в фоне: {alive}")
            return
        action, key = self.hot or (None, None)
        lit = key == entry.key
        big = whole > SLIM
        plate = box.adjusted(0, 2, 0, -2)
        here = entry.key == self.here
        p.setPen(Qt.NoPen)
        if lit or here:
            p.setBrush(voiceparts.cool())
            p.drawRoundedRect(plate, 10, 10)
        if here:                                                # открытый сейчас — короткая черта у края
            p.setBrush(QColor(T["ac"]))
            p.drawRoundedRect(QRectF(plate.left(), plate.center().y() - 9, 3, 18), 1.5, 1.5)
        side = 36 if big else 24                                # тот же рисунок и размер, что в разделе «Инструменты»
        draw_thing(p, entry.icon, QRectF(box.left() + 29 - side / 2, box.center().y() - side / 2, side, side))
        asked = self.ask == entry.key
        p.setFont(font(12))
        wide = p.fontMetrics().horizontalAdvance(entry.sure) + 26 if asked else 30
        cross = QRectF(box.right() - 10 - wide, box.center().y() - 15, wide, 30)
        if entry.close:
            hot = lit and action == "shut"
            if asked or hot:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["ac"] if asked else T["soft"]))
                p.drawRoundedRect(cross, 15, 15)
            if asked:
                p.setPen(QColor(T["on"]))
                p.drawText(cross, Qt.AlignCenter, entry.sure)
            else:
                seen = self.lit.get(entry.key, 0.0)             # крестик проступает под мышью, а не стоит у каждой строки
                if seen > .01:
                    was = p.opacity()
                    p.setOpacity(was * ease(seen))
                    glyph(p, "close", cross.center(), QColor(T["fg" if hot else "mu"]))
                    p.setOpacity(was)
        left = box.left() + (60 if big else 54)
        room = cross.left() - 10 - left
        line = entry.share is not None
        if entry.live and big and not asked:                    # работает само: тихая метка справа
            words = "идёт" if entry.share is not None or entry.busy else "в фоне"
            p.setFont(font(11, False))
            wide = p.fontMetrics().horizontalAdvance(words) + 28
            tag = QRectF(cross.left() - 4 - wide, box.center().y() - 11, wide, 22)
            p.setPen(QPen(QColor(T["line"]), 1))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(tag, 11, 11)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(GOING))
            p.drawEllipse(QPointF(tag.left() + 11, tag.center().y()), 3, 3)
            p.setPen(QColor(T["mu"]))
            p.drawText(tag.adjusted(19, 0, -6, 0), Qt.AlignLeft | Qt.AlignVCenter, words)
            room = tag.left() - 8 - left
        p.setPen(QColor(T["fg"]))
        p.setFont(font(13))
        metrics, middle = p.fontMetrics(), box.center().y()
        dim = QColor(T["ac" if entry.mark else "mu"])
        if big:
            top = middle - (22 if line else 19) if entry.note else middle - 10
            p.drawText(QRectF(left, top, room, 19), Qt.AlignLeft | Qt.AlignVCenter, metrics.elidedText(entry.name, Qt.ElideMiddle, int(room)))
            p.setPen(dim)
            p.setFont(font(11, False))
            p.drawText(QRectF(left, middle - (4 if line else 0), room, 17), Qt.AlignLeft | Qt.AlignVCenter, p.fontMetrics().elidedText(entry.note, Qt.ElideRight, int(room)))
        else:                                                   # имя, а за ним в ту же строку файл
            name = metrics.elidedText(entry.name, Qt.ElideMiddle, int(room * (.62 if entry.note else 1)))
            used = metrics.horizontalAdvance(name) + 12
            p.drawText(QRectF(left, middle - 12, room, 24), Qt.AlignLeft | Qt.AlignVCenter, name)
            p.setPen(dim)
            p.setFont(font(11, False))
            p.drawText(QRectF(left + used, middle - 11, max(0.0, room - used), 24), Qt.AlignLeft | Qt.AlignVCenter, p.fontMetrics().elidedText(entry.note, Qt.ElideRight, max(0, int(room - used))))
        if line:
            track = QRectF(left, box.center().y() + 17, room, 3)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["line"]))
            p.drawRoundedRect(track, 1.5, 1.5)
            p.setBrush(QColor(T["ac"]))
            p.drawRoundedRect(QRectF(track.x(), track.y(), max(3.0, track.width() * min(1.0, entry.share)), 3), 1.5, 1.5)
        if one.goal:
            if entry.close:
                self.hits.append((cross & area, "shut", entry))
            self.hits.append((plate & area, "go", entry))

    def foot(self, p, body):
        line = QRectF(body.left() + 22, body.bottom() - FOOT, body.width() - 44, FOOT)
        p.setPen(QPen(QColor(T["line"]), 1))
        p.drawLine(QPointF(body.left() + 1, line.top() + 1), QPointF(body.right() - 1, line.top() + 1))
        if self.weight:
            size = self.weight / 2 ** 20
            words = f"{size / 1024:.1f} ГБ".replace(".", ",") if size >= 1000 else f"{size:.0f} МБ"
            p.setPen(QColor(T["mu"]))
            p.setFont(font(12, False))
            label = "Память "
            p.drawText(line, Qt.AlignLeft | Qt.AlignVCenter, label)
            used = p.fontMetrics().horizontalAdvance(label)
            p.setPen(QColor(T["fg"]))
            p.setFont(font(13))
            p.drawText(line.adjusted(used, 0, 0, 0), Qt.AlignLeft | Qt.AlignVCenter, words)
        spare = self.spare()
        if spare:
            p.setFont(font(12))
            text = f"Закрыть лишние · {len(spare)}"
            wide = p.fontMetrics().horizontalAdvance(text) + 48          # слева место под метлу
            box = QRectF(body.right() - 14 - wide, line.center().y() - 16, wide, 32)
            hot = bool(self.hot) and self.hot[0] == "spare"
            p.setPen(QPen(QColor(T["line"]), 1))
            p.setBrush(QColor(T["soft"]) if hot else Qt.NoBrush)
            p.drawRoundedRect(box, 9, 9)
            from .hotkey import art as art_
            art_.sign(p, "broom", QRectF(box.left() + 12, box.center().y() - 8, 16, 16), T["fg"], 1.7)
            p.setPen(QColor(T["fg"]))
            p.drawText(box.adjusted(34, 0, -14, 0), Qt.AlignLeft | Qt.AlignVCenter, text)
            self.hits.append((box, "spare", None))
