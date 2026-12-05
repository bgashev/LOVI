"""«Островок задач» в правом нижнем углу: что сейчас делается в фоне и сколько осталось.

Задачи того экрана, что открыт, не показываются: там ход и так виден, а островок не закрывает
кнопки. Источники опрашиваются, так что инструментам ничего знать об островке не нужно."""
import math
import time

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QLinearGradient, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from .island import COMPRESSOR, CONVERTER, LOADER, REST, TOOLS
from .parts import font
from .toolparts import draw_icon, heading, painter

INK, LIGHT, DIM = "#1d1b18", "#f4f0e9", "#9b9388"
ACCENT, OK = "#ff5c39", "#3ddc97"
SMALL, WIDE = (196, REST[1]), 372  # в покое вровень с капсулой разделов
HEAD, ROW, MARGIN, PAD = 52, 58, 18, 8
PATIENCE = .8    # короткие дела не мелькают
LINGER = 12.0    # столько держится строка «Готово»
TOAST = 3.2
MOST = 5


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
        works = [(tool.work, "")]
        if getattr(tool, "job", None) is not None and hasattr(tool, "reply"):
            works.append((tool.reply, "gen"))
        for work, mark in works:
            if not work.running:
                continue
            name = {"image": "Рисую картинку", "video": "Делаю видео",
                    "voice": "Озвучиваю"}[tool.job["kind"]] if mark else tool.title.split(" · ")[0]
            if key == "llm" and not mark:
                name = "Скачиваю модель"
            job = Job((key, mark), name, key, work.share, getattr(work, "caption", ""),
                      work.cancel, open_tool(key), lambda work=work: work.outcome)
            found.append((job, home and page is tool))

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
            return "Готово · открыть"
        if self.state == "error":
            return "Не получилось · посмотреть"
        parts = [f"{self.job.share * 100:.0f}%", short(self.job.info, 26), self.eta(now)]
        return " · ".join(p for p in parts if p)


class TaskDock(QWidget):
    def __init__(self, host, sources=None):
        super().__init__(host)
        self.host = host
        self.sources = sources or (lambda: collect(host))
        self.rows = {}       # ключ → Row
        self.opened = False
        self.grow = 0.0      # 0 — пилюля, 1 — список
        self.come = 0.0      # появление
        self.toast, self.toast_at = "", -10.0
        self.stamp = time.monotonic()
        self.hits = []       # (прямоугольник, действие, ключ)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setMouseTracking(True)
        self.hide()
        self.poll_timer = QTimer(self)
        self.poll_timer.timeout.connect(self.poll)
        self.poll_timer.start(200)
        self.frames = QTimer(self)
        self.frames.setInterval(16)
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
        self.refresh(now)

    def visible_rows(self, now):
        rows = [r for r in self.rows.values()
                if not r.seen and (r.state != "run" or now - r.born >= PATIENCE)]
        return sorted(rows, key=lambda r: (r.state == "run", r.born))[-MOST:]

    def say(self, text, now):
        self.toast, self.toast_at = text, now

    def total(self, rows):
        return sum(r.shown if r.state == "run" else 1.0 for r in rows) / len(rows) if rows else 1.0

    def refresh(self, now):
        want = bool(self.visible_rows(now)) and getattr(self.host, "state", "home") == "home"
        if want and not self.isVisible():
            self.come, self.grow, self.opened = 0.0, 0.0, False
            self.stamp = now
            self.place()
            self.show()
            self.raise_()
            above = getattr(self.host, "phone_page", None)
            if above is not None:  # настройки, история и окна входа остаются поверх
                self.stackUnder(above)
        if self.isVisible():
            self.wanted = want
            if not self.frames.isActive():
                self.frames.start()
            rows = self.visible_rows(now)
            running = sum(r.state == "run" for r in rows)
            self.setAccessibleName(f"Задачи: идёт {running}" if running else "Задачи: всё готово")

    # --- движение ---
    def step(self, now=None):
        now = time.monotonic() if now is None else now
        passed, self.stamp = min(.05, max(0.0, now - self.stamp)), now
        pull = 1 - math.exp(-passed * 13)
        self.come += ((1.0 if self.wanted else 0.0) - self.come) * pull
        self.grow += ((1.0 if self.opened else 0.0) - self.grow) * pull
        for row in self.rows.values():
            row.shown += (row.job.share - row.shown) * (1 - math.exp(-passed * 3.5))
        if not self.wanted and self.come < .02:
            self.frames.stop()
            self.hide()
            return
        self.place()
        self.update()

    def size_now(self):
        rows = max(1, len(self.visible_rows(time.monotonic())))
        high = HEAD + rows * ROW + 8
        return (SMALL[0] + (WIDE - SMALL[0]) * self.grow,
                SMALL[1] + (high - SMALL[1]) * self.grow)

    def place(self):
        wide, high = self.size_now()
        toast = 46 if time.monotonic() - self.toast_at < TOAST else 0
        outer = max(wide, 360 if toast else 0)
        total_w, total_h = int(outer + 2 * PAD), int(high + toast + 2 * PAD)
        right_edge = self.host.width() - MARGIN
        tools = getattr(self.host, "tools", None)
        page = getattr(tools, "page", None) if getattr(self.host, "section", None) == TOOLS else None
        panel = getattr(page, "panel", None)
        if isinstance(panel, QRect) and panel.width() and getattr(page, "full", False):
            # справа у инструмента панель с кнопками: островок встаёт левее неё
            right_edge = page.mapTo(self.host, panel.topLeft()).x() - 8
        x = right_edge - int(outer) - PAD
        bottom = self.host.height() - MARGIN + PAD
        capsule = getattr(self.host, "island", None)
        if capsule is not None and capsule.isVisible():
            # капсула разделов шире своего вида на мягкую тень — берём только середину
            right = capsule.geometry().right() - 12
            if right > self.host.width() - MARGIN - wide - 6:
                bottom = capsule.geometry().top() + 8
        self.setGeometry(x, bottom - total_h, total_w, total_h)

    # --- мышь ---
    def body(self):
        wide, high = self.size_now()
        return QRectF(self.width() - PAD - wide, self.height() - PAD - high, wide, high)

    def hit(self, point):
        for box, action, key in self.hits:
            if box.contains(point):
                return action, key
        return None, None

    def mousePressEvent(self, event):
        if not self.body().contains(event.position()):
            return event.ignore()
        action, key = self.hit(event.position())
        row = self.rows.get(key)
        if action == "stop" and row:
            if row.state == "run":
                row.job.cancel()
            del self.rows[key]
        elif action == "open" and row:
            row.job.open()
            if row.state != "run":
                del self.rows[key]
            self.opened = False
        else:
            self.opened = not self.opened
        self.poll()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.opened = not self.opened
        elif event.key() == Qt.Key_Escape and self.opened:
            self.opened = False
        else:
            super().keyPressEvent(event)

    # --- вид ---
    def paintEvent(self, _):
        p = painter(self)
        now = time.monotonic()
        rows = self.visible_rows(now)
        come = max(0.0, min(1.0, self.come))
        p.setOpacity(come)
        p.translate(0, (1 - come) * 24)
        body = self.body()
        radius = 26 + 2 * self.grow
        p.setPen(Qt.NoPen)
        for spread, alpha in ((7, 10), (4, 16), (2, 24)):  # мягкая тень
            p.setBrush(QColor(0, 0, 0, alpha))
            p.drawRoundedRect(body.adjusted(-spread, -spread + 3, spread, spread + 3),
                              radius + spread, radius + spread)
        p.setBrush(QColor(INK))
        p.setPen(QPen(QColor(255, 255, 255, 26), 1))
        p.drawRoundedRect(body, radius, radius)
        self.hits = []
        running = [r for r in rows if r.state == "run"]
        head = QRectF(body.left(), body.top(), body.width(), HEAD)
        # пилюля ниже шапки списка: в покое всё сидит плотнее и по центру
        lift = (HEAD - SMALL[1]) / 2 * (1 - max(0.0, min(1.0, self.grow)))
        ring = QRectF(head.right() - 44, head.top() + 9 - lift, 34, 34)
        self.ring(p, ring, self.total(rows), bool(running))
        p.setPen(QColor(LIGHT))
        p.setFont(heading(13))
        p.drawText(QRectF(head.left() + 20, head.top() + 8 - lift, 160, 20),
                   Qt.AlignLeft | Qt.AlignVCenter, "Задачи")
        p.setPen(QColor(DIM))
        p.setFont(font(11, False))
        p.drawText(QRectF(head.left() + 20, head.top() + 27 - lift, 160, 16),
                   Qt.AlignLeft | Qt.AlignVCenter,
                   f"Идёт: {len(running)}" if running else "Всё готово")
        if self.grow > .05:
            clip = QPainterPath()
            clip.addRoundedRect(body, radius, radius)
            p.save()
            p.setClipPath(clip)
            p.setOpacity(come * max(0.0, min(1.0, (self.grow - .35) / .6)))
            for i, row in enumerate(rows):
                self.row(p, QRectF(body.left() + 10, body.top() + HEAD + i * ROW,
                                   WIDE - 20, ROW - 4), row, now)
            p.restore()
        left = TOAST - (now - self.toast_at)
        if left > 0 and self.toast:
            p.setOpacity(come * min(1.0, left / .4, (TOAST - left) / .25))
            p.setFont(font(12))
            wide = min(self.width() - 2 * PAD, p.fontMetrics().horizontalAdvance(self.toast) + 34)
            box = QRectF(self.width() - PAD - wide, body.top() - 42, wide, 34)
            p.setPen(QPen(QColor(255, 255, 255, 26), 1))
            p.setBrush(QColor(INK))
            p.drawRoundedRect(box, 17, 17)
            p.setPen(QColor(LIGHT))
            p.drawText(box, Qt.AlignCenter, self.toast)

    def ring(self, p, box, share, busy):
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 34), 4))
        p.drawEllipse(box.adjusted(2, 2, -2, -2))
        p.setPen(QPen(QColor(ACCENT if busy else OK), 4, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(box.adjusted(2, 2, -2, -2), 90 * 16, -int(360 * 16 * max(.01, share)))
        p.setPen(QColor(LIGHT))
        p.setFont(font(9))
        p.drawText(box, Qt.AlignCenter, f"{share * 100:.0f}" if busy else "✓")

    def row(self, p, box, row, now):
        done = row.state != "run"
        icon = QRectF(box.left() + 4, box.center().y() - 18, 36, 36)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(OK if row.state == "done" else ACCENT if done else "#322e29"))
        p.drawRoundedRect(icon, 12, 12)
        if row.state == "done":
            p.setPen(QPen(QColor(INK), 2.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            c = icon.center()
            p.drawLine(c + QPointF(-6, 0), c + QPointF(-2, 5))
            p.drawLine(c + QPointF(-2, 5), c + QPointF(7, -5))
        else:
            draw_icon(p, row.job.icon, icon.center(), 19, QColor(INK if done else LIGHT))
        left, wide = icon.right() + 11, box.right() - icon.right() - 48
        p.setPen(QColor(LIGHT))
        p.setFont(font(12))
        name = p.fontMetrics().elidedText(row.job.name, Qt.ElideRight, int(wide))
        p.drawText(QRectF(left, box.top() + 5, wide, 17), Qt.AlignLeft | Qt.AlignVCenter, name)
        p.setPen(QColor(OK if row.state == "done" else DIM))
        p.setFont(font(11, False))
        p.drawText(QRectF(left, box.top() + 22, wide, 15), Qt.AlignLeft | Qt.AlignVCenter,
                   row.line(now))
        if not done:
            track = QRectF(left, box.top() + 42, wide, 5)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 30))
            p.drawRoundedRect(track, 2.5, 2.5)
            fill = QRectF(track.left(), track.top(), max(5.0, track.width() * row.shown), 5)
            p.setBrush(QColor(ACCENT))
            p.drawRoundedRect(fill, 2.5, 2.5)
            # блик идёт по кругу за одно и то же время: при росте полоски он не прыгает
            x = fill.left() - 60 + (now / 1.7 % 1) * (fill.width() + 60)
            shine = QLinearGradient(x, 0, x + 60, 0)
            for at, alpha in ((0, 0), (.5, 140), (1, 0)):
                shine.setColorAt(at, QColor(255, 255, 255, alpha))
            p.setBrush(shine)
            p.drawRoundedRect(fill, 2.5, 2.5)
        cross = QRectF(box.right() - 30, box.center().y() - 13, 26, 26)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 22))
        p.drawEllipse(cross)
        p.setPen(QPen(QColor(DIM), 1.8, Qt.SolidLine, Qt.RoundCap))
        c = cross.center()
        p.drawLine(c + QPointF(-4, -4), c + QPointF(4, 4))
        p.drawLine(c + QPointF(-4, 4), c + QPointF(4, -4))
        key = row.job.key
        if self.opened:
            self.hits.append((cross, "stop", key))
            self.hits.append((box, "open", key))
