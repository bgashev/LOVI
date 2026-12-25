"""«Задачи»: кнопка в шапке и панель под ней. Вкладка «Идёт» (что делается в фоне и готовое)
и «Не закончено» (черновики). Источники опрашиваются, так что инструментам ничего знать о
задачах не нужно. Задачи открытого экрана не показываются: там ход и так виден."""
import math
import os
import time

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QAbstractButton, QWidget

from . import pace
from . import drafts as keep
from . import voiceparts
from .island import COMPRESSOR, CONVERTER, LOADER, TOOLS
from .parts import font
from .widgets import T
from .toolparts import draw_icon, heading, painter

WIDE, ROW, HEAD = 440, 68, 62
PATIENCE = .8    # короткие дела не мелькают
LINGER = 600.0   # готовое ждёт в списке, пока не откроют
TOAST = 3.2
MOST = 5
FOOT = 30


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

    editor = getattr(host, "editor", None)
    if editor is not None and getattr(editor, "exporting", None):
        job = Job(("editor",), "Экспорт видео", "editor", getattr(editor, "share_out", 0.0), "",
                  editor.stop_export.set, editor.show,
                  lambda editor=editor: getattr(editor, "outcome", "done"))
        found.append((job, editor.isActiveWindow()))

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


class TaskButton(QAbstractButton):
    """Капсула в шапке: кольцо общего хода и число дел. В тесноте одно кольцо."""
    natural, slim = 58, 34

    def __init__(self, dock):
        super().__init__(dock.host)
        self.dock = dock
        self.setFixedSize(58, 34)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setToolTip("Задачи")
        self.clicked.connect(lambda _=False: dock.toggle())
        self.hide()

    def paintEvent(self, _):
        p = painter(self)
        now = time.monotonic()
        rows = self.dock.visible_rows(now)
        running = [r for r in rows if r.state == "run"]
        p.setPen(Qt.NoPen)
        p.setBrush(voiceparts.cool())
        p.drawRoundedRect(QRectF(self.rect()), 17, 17)
        ring = QRectF(6, 6, 22, 22)
        p.setBrush(Qt.NoBrush)
        if running:
            p.setPen(QPen(QColor(T["line"]), 2.6))
            p.drawEllipse(ring.adjusted(1.5, 1.5, -1.5, -1.5))
            p.setPen(QPen(QColor(T["ac"]), 2.6, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(ring.adjusted(1.5, 1.5, -1.5, -1.5), 90 * 16,
                      -int(360 * 16 * max(.03, self.dock.total(running))))
        elif rows:   # всё доделано: галочка
            p.setPen(QPen(QColor(T["ac"]), 2.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            c = ring.center()
            p.drawLine(c + QPointF(-6, 0), c + QPointF(-2, 4.5))
            p.drawLine(c + QPointF(-2, 4.5), c + QPointF(6.5, -4.5))
        else:        # только черновики: часы
            p.setPen(QPen(QColor(T["fg"]), 1.7, Qt.SolidLine, Qt.RoundCap))
            c = ring.center()
            p.drawEllipse(c, 8, 8)
            p.drawLine(c, c + QPointF(0, -4.5))
            p.drawLine(c, c + QPointF(3.5, 2))
        count = len(running) or len(rows) or len(self.dock.unfinished())
        p.setPen(QColor(T["fg"]))
        p.setFont(font(12))
        p.setOpacity(max(0.0, min(1.0, (self.width() - 44) / 14)))
        p.drawText(QRectF(30, 0, 22, 34), Qt.AlignCenter, str(count))


class Toast(QWidget):
    def __init__(self, host):
        super().__init__(host)
        self.text = ""
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.hide()

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 17, 17)
        p.setPen(QColor(T["fg"]))
        p.setFont(font(12))
        p.drawText(QRectF(self.rect()), Qt.AlignCenter, self.text)


class TaskDock(QWidget):
    """Панель задач: лежит на всё окно прозрачной, щелчок мимо карточки закрывает."""

    def __init__(self, host, sources=None, store=None):
        super().__init__(host)
        self.host = host
        self.sources = sources or (lambda: collect(host))
        self.store = store
        self.rows = {}       # ключ → Row
        self.opened = False
        self.grow = 0.0      # 0 — свёрнута, 1 — раскрыта
        self.tab = "run"
        self.toast, self.toast_at = "", -10.0
        self.looked = 0.0
        self.stamp = time.monotonic()
        self.hits = []       # (прямоугольник, действие, ключ)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.hide()
        self.button = TaskButton(self)
        self.pill = Toast(host)
        self.poll_timer = QTimer(self)
        self.poll_timer.timeout.connect(self.poll)
        self.poll_timer.start(200)
        self.frames = QTimer(self)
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
                    if not row.seen:
                        self.say(("Готово: " if outcome == "done" else "Не получилось: ")
                                 + short(row.job.name, 34), now)
                else:
                    del self.rows[key]
            elif row.state != "run" and (now - row.ended > LINGER and not self.opened or row.seen):
                del self.rows[key]
        for row in self.visible_rows(now):
            if row.state == "run" and not row.told:
                row.told = True
                self.say("Задача пошла в фоне — можно заниматься другим", now)
        if self.store is not None and now - self.looked > 1.5:
            self.looked = now
            self.look_drafts()
        self.refresh(now)

    def look_drafts(self):
        tools = getattr(self.host, "tools", None)
        if self.store is not None and tools is not None:
            self.store.look_at(tools.pages)

    def unfinished(self):
        """Черновики без того, что прямо сейчас открыт на экране."""
        if self.store is None:
            return []
        tools = getattr(self.host, "tools", None)
        page = tools.page if getattr(self.host, "section", None) == TOOLS and tools else None
        busy = ""
        if page is not None and page.key in keep.READ:
            found = keep.READ[page.key](page)
            busy = f"{page.key}|{found[0]}" if found else ""
        return [d for d in self.store.items if d["id"] != busy]

    def visible_rows(self, now):
        rows = [r for r in self.rows.values()
                if not r.seen and (r.state != "run" or now - r.born >= PATIENCE)]
        return sorted(rows, key=lambda r: (r.state == "run", r.born))[-MOST:]

    def say(self, text, now):
        self.toast, self.toast_at = text, now

    def total(self, rows):
        return sum(r.shown if r.state == "run" else 1.0 for r in rows) / len(rows) if rows else 1.0

    def refresh(self, now):
        home = getattr(self.host, "state", "home") == "home"
        bridge = getattr(self.host, "phone_page", None)
        home = home and (bridge is None or bridge.isHidden())  # поверх «Моста» не лезем
        want = home and bool(self.visible_rows(now) or self.unfinished() or self.opened)
        head = self.head()
        if head is None:
            self.button.setVisible(want)
        else:
            want = self.settle_button(head, want)
        if want:
            if head is None:
                self.place_button()
            self.button.raise_()
            running = sum(r.state == "run" for r in self.visible_rows(now))
            self.setAccessibleName(f"Задачи: идёт {running}" if running else "Задачи: всё готово")
            self.button.setAccessibleName(self.accessibleName())
            self.button.update()
        if self.opened and not home:
            self.close_panel()
        said = want and now - self.toast_at < TOAST and not self.opened
        if said:
            self.pill.text = self.toast
            wide = min(self.host.width() - 40, self.pill.fontMetrics().horizontalAdvance(
                self.toast) + 60)
            self.pill.setGeometry(self.button.geometry().right() - wide, 50, wide, 34)
            self.pill.raise_()
            self.pill.update()
        self.pill.setVisible(said)
        for row in self.rows.values():
            if not self.frames.isActive():
                row.shown = row.job.share
        if self.opened:
            self.place()
            self.update()

    def head(self):
        """Ряд шапки: капсула стоит в нём последней и едет вместе с соседями."""
        head = getattr(self.host, "head", None)
        return head if head is not None and self.button in head.slots else None

    def settle_button(self, head, want):
        """Показать или убрать капсулу. На другое место (в строку Drop) не прыгает: тает там и
        проступает тут. Возвращает, должна ли она сейчас быть видна."""
        slot, radar = head.slots[self.button], getattr(self.host, "radar", None)
        spot = None
        if radar is not None and not radar.isHidden():
            corner = radar.corner()
            spot = QPoint(corner.x() - self.button.width(), corner.y() - 16)
        if (spot is None) != (slot.spot is None) and slot.at:
            head.want(self.button, False)
            if slot.at:          # ещё тает на старом месте
                return False
        slot.spot = spot
        head.want(self.button, want)
        return want

    def follow(self):
        """Окно сменило размер: капсула и всплывашка сразу у своего края."""
        if self.button.isHidden():
            return
        was = self.button.x()
        head = self.head()
        if head is None:
            self.place_button()
        elif head.slots[self.button].spot is not None:
            self.settle_button(head, head.wanted(self.button))
        self.pill.move(self.pill.x() + self.button.x() - was, self.pill.y())

    def place_button(self):
        phone = getattr(self.host, "phone_btn", None)
        right = phone.x() if phone is not None else self.host.width() - 100
        for name in ("login_pill", "catcher", "update_line"):
            item = getattr(self.host, name, None)
            if item is not None and item.isVisible():
                right = min(right, item.x())
        top = 10
        radar = getattr(self.host, "radar", None)
        if radar is not None and not radar.isHidden():  # в Drop: правый край строки заголовка
            corner = radar.corner()
            right, top = corner.x() + 8, corner.y() - 16
        self.button.move(right - self.button.width() - 8, top)

    # --- открыть и закрыть ---
    def toggle(self):
        if self.opened:
            return self.close_panel()
        self.look_drafts()
        self.opened, self.grow = True, 0.0
        now = time.monotonic()
        self.tab = "run" if self.visible_rows(now) or not self.unfinished() else "draft"
        self.stamp = now
        self.place()
        self.show()
        self.raise_()
        self.button.raise_()
        self.pill.hide()
        self.setFocus()
        self.frames.start()

    def close_panel(self):
        self.opened = False
        self.frames.stop()
        self.hide()

    def step(self, now=None):
        now = time.monotonic() if now is None else now
        passed, self.stamp = min(.05, max(0.0, now - self.stamp)), now
        self.grow += (1.0 - self.grow) * (1 - math.exp(-passed * 15))
        for row in self.rows.values():
            row.shown += (row.job.share - row.shown) * (1 - math.exp(-passed * 3.5))
        self.update()

    def lines(self):
        if self.tab == "run":
            return self.visible_rows(time.monotonic())
        return self.unfinished()[:MOST]

    def place(self):
        self.setGeometry(self.host.rect())

    def body(self):
        count = max(1, len(self.lines()))
        high = HEAD + count * ROW + 8 + (FOOT if self.tab == "draft" else 0)
        right = min(self.width() - 14, self.button.geometry().right() + 70)
        return QRectF(right - WIDE, 52, WIDE, high)

    # --- мышь и клавиши ---
    def hit(self, point):
        for box, action, key in self.hits:
            if box.contains(point):
                return action, key
        return None, None

    def mouseMoveEvent(self, event):
        self.setCursor(Qt.PointingHandCursor if self.hit(event.position())[0] else Qt.ArrowCursor)

    def mousePressEvent(self, event):
        if not self.body().contains(event.position()):
            return self.close_panel()
        action, key = self.hit(event.position())
        self.act(action, key)

    def act(self, action, key):
        row = self.rows.get(key)
        if action in ("run", "draft"):
            self.tab = action
        elif action == "stop" and row:
            if row.state == "run":
                row.job.cancel()
            del self.rows[key]
        elif action == "open" and row:
            self.close_panel()
            row.job.open()
            if row.state != "run":
                del self.rows[key]
        elif action == "resume":
            self.close_panel()
            said = self.store.resume(key, self.open_tool)
            if said:
                self.say(said, time.monotonic())
        elif action == "forget":
            self.store.drop(key)
        self.poll()

    def open_tool(self, tool):
        host = self.host
        host.set_section(TOOLS)
        host.tools.open(tool)
        return host.tools.page

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.close_panel()
        elif event.key() in (Qt.Key_Left, Qt.Key_Right):
            self.tab = "draft" if self.tab == "run" else "run"
            self.update()
        else:
            super().keyPressEvent(event)

    # --- вид ---
    def paintEvent(self, _):
        p = painter(self)
        now = time.monotonic()
        come = max(0.0, min(1.0, self.grow if self.frames.isActive() else 1.0))
        p.setOpacity(.3 + .7 * come)
        p.translate(0, (come - 1) * 14)
        body = self.body()
        p.setPen(Qt.NoPen)
        for spread, alpha in ((10, 6), (6, 9), (3, 14)):   # мягкая тень
            p.setBrush(QColor(0, 0, 0, alpha))
            p.drawRoundedRect(body.adjusted(-spread, -spread + 5, spread, spread + 5),
                              28 + spread, 28 + spread)
        p.setBrush(QColor(T["card"]))
        p.setPen(QPen(QColor(T["line"]), 1))
        p.drawRoundedRect(body, 28, 28)
        clip = QPainterPath()
        clip.addRoundedRect(body, 28, 28)
        p.save()
        p.setClipPath(clip)
        glow = QRadialGradient(body.topRight(), 260)    # акцент светится из угла
        for at, alpha in ((0, 60), (1, 0)):
            colour = QColor(T["ac"])
            colour.setAlpha(alpha)
            glow.setColorAt(at, colour)
        p.fillRect(body, glow)
        p.restore()
        self.hits = []
        p.setPen(QColor(T["fg"]))
        p.setFont(heading(16))
        p.drawText(QRectF(body.left() + 20, body.top(), 120, HEAD), Qt.AlignLeft | Qt.AlignVCenter,
                   "Задачи")
        self.tabs(p, body, now)
        lines = self.lines()
        for i, item in enumerate(lines):
            box = QRectF(body.left() + 10, body.top() + HEAD + i * ROW, WIDE - 20, ROW - 6)
            if self.tab == "run":
                self.row(p, box, item, now)
            else:
                self.draft_row(p, box, item)
        if not lines:
            p.setPen(QColor(T["mu"]))
            p.setFont(font(12, False))
            p.drawText(QRectF(body.left(), body.top() + HEAD, WIDE, ROW - 6), Qt.AlignCenter,
                       "Тихо. Ничего не делается" if self.tab == "run"
                       else "Всё доделано. Подозрительно")
        if self.tab == "draft":
            p.setPen(QColor(T["mu"]))
            p.setFont(font(11, False))
            p.drawText(QRectF(body.left(), body.bottom() - FOOT - 4, WIDE, FOOT), Qt.AlignCenter,
                       "Черновик живёт 7 дней или до сохранения")

    def tabs(self, p, body, now):
        names = (("run", f"Идёт · {len(self.visible_rows(now))}"),
                 ("draft", f"Не закончено · {len(self.unfinished())}"))
        p.setFont(font(12))
        wides = [p.fontMetrics().horizontalAdvance(n) + 26 for _, n in names]
        left = body.right() - 16 - sum(wides) - 8
        p.setPen(Qt.NoPen)
        p.setBrush(voiceparts.cool())
        p.drawRoundedRect(QRectF(left, body.top() + 14, sum(wides) + 8, 34), 17, 17)
        x = left + 4
        for (key, name), wide in zip(names, wides):
            cell = QRectF(x, body.top() + 18, wide, 26)
            if key == self.tab:
                p.setPen(QPen(QColor(T["line"]), 1))
                p.setBrush(QColor(T["card"]))
                p.drawRoundedRect(cell, 13, 13)
            p.setPen(QColor(T["fg" if key == self.tab else "mu"]))
            p.drawText(cell, Qt.AlignCenter, name)
            self.hits.append((cell, key, None))
            x += wide

    def plate(self, p, box):
        p.setPen(Qt.NoPen)
        p.setBrush(voiceparts.cool())
        p.drawRoundedRect(box, 20, 20)

    def words(self, p, box, right, name, note):
        left = box.left() + 62
        wide = right - left - 8
        p.setPen(QColor(T["fg"]))
        p.setFont(font(13))
        p.drawText(QRectF(left, box.top() + 12, wide, 19), Qt.AlignLeft | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(name, Qt.ElideMiddle, int(wide)))
        p.setPen(QColor(T["mu"]))
        p.setFont(font(11, False))
        p.drawText(QRectF(left, box.top() + 32, wide, 17), Qt.AlignLeft | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(note, Qt.ElideRight, int(wide)))

    def buttons(self, p, box, key, items):
        """Общая капсула действий справа. items = (действие, значок, подпись)."""
        p.setFont(font(12))
        wides = [(p.fontMetrics().horizontalAdvance(word) + 24) if word else 32
                 for _, _, word in items]
        left = box.right() - 10 - sum(wides) - 6
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(QRectF(left, box.center().y() - 17, sum(wides) + 6, 34), 17, 17)
        x = left + 3
        for (action, icon, word), wide in zip(items, wides):
            cell = QRectF(x, box.center().y() - 14, wide, 28)
            if word:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["fg"]))
                p.drawRoundedRect(cell, 14, 14)
                p.setPen(QColor(T["card"]))
                p.drawText(cell, Qt.AlignCenter, word)
            else:
                glyph(p, icon, cell.center(), QColor(T["fg"]))
            self.hits.append((cell, action, key))
            x += wide
        return left

    def row(self, p, box, row, now):
        self.plate(p, box)
        done = row.state != "run"
        if not done:   # ход заливает саму плашку, по краю заливки тонкая черта
            clip = QPainterPath()
            clip.addRoundedRect(box, 20, 20)
            p.save()
            p.setClipPath(clip)
            edge = box.width() * max(.02, row.shown)
            tone = QColor(T["ac"])
            tone.setAlpha(46)
            p.fillRect(QRectF(box.left(), box.top(), edge, box.height()), tone)
            p.fillRect(QRectF(box.left() + edge - 2, box.top(), 2, box.height()), QColor(T["ac"]))
            p.restore()
        p.drawImage(QRectF(box.left() + 7, box.center().y() - 23, 46, 46), art(row.job.icon))
        items = ([("open", "", "Открыть" if row.state == "done" else "Посмотреть")] if done else [])
        left = self.buttons(p, box, row.job.key, items + [("stop", "close", "")])
        self.words(p, box, left, row.job.name, row.line(now))
        self.hits.append((box, "open", row.job.key))

    def draft_row(self, p, box, draft):
        self.plate(p, box)
        p.drawImage(QRectF(box.left() + 7, box.center().y() - 23, 46, 46), art(draft["tool"]))
        left = self.buttons(p, box, draft["id"], [("resume", "", "Продолжить"),
                                                  ("forget", "trash", "")])
        self.words(p, box, left, os.path.basename(draft["path"]),
                   f"{keep.NAMES[draft['tool']]} · {ago(draft['when'], time.time())}")
        self.hits.append((box, "resume", draft["id"]))
