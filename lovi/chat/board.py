"""Доска правок: тычешь в снимок — пишешь замечание, отправляешь вместе с фото."""
import os
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QPainterPath, QPen
from PySide6.QtWidgets import QLineEdit, QWidget

from ..studio import face, text
from ..toolparts import painter
from ..widgets import T
from . import marks
from .draw import Round, icon, mix, square

SIDE, TOP, ROW, LIMIT, LETTERS = 286, 64, 52, 30, 300
BACK = "#151210"


class Board(QWidget):
    def __init__(self, page):
        super().__init__(page)
        self.page, self.shot, self.path = page, None, ""
        self.marks, self.pick, self.edit, self.born = [], None, None, {}
        self.drafts = {}                      # путь → незаотправленные точки: закрыл и вернулся
        self.grab, self.moved, self.scroll = None, False, 0
        self.zoom, self.goal = (1.0, .5, .5), (1.0, .5, .5)
        self.began = 0.0
        self.setMouseTracking(True)
        self.field = QLineEdit(self)
        self.field.setPlaceholderText("Что поправить? Enter — готово")
        self.field.setAccessibleName("Текст правки")
        self.field.setMaxLength(LETTERS)
        self.field.returnPressed.connect(self.commit)
        self.field.installEventFilter(self)
        self.field.hide()
        self.send_btn = Round(self, "up", "Отправить с правками", self.send, 38, "ac", "on", "Отправить с правками")
        self.open_btn = Round(self, "folder", "Открыть файл", self.outside, 30, "soft", "fg", "Открыть файл")
        self.shut = Round(self, "x", "Закрыть", self.close_, 32)
        self.trash = Round(self, "trash", "Убрать точку", self.remove, 28)
        self.pencil = Round(self, "doc", "Изменить текст", lambda: self.write(self.pick), 28)
        self.clock = QTimer(self)
        self.clock.setInterval(16)
        self.clock.timeout.connect(self.tick)
        self.hide()

    # --- открыть и закрыть ---
    def present(self, path, existing=(), my_message=False):
        shot = marks.load(path)
        if shot is None:
            self.page.say("Этот формат не открывается для правок")
            return False
        self.path, self.shot = path, shot
        # «mine» в точке значит «поставил автор сообщения»: переводим в «поставил я»
        self.marks = [dict(m, mine=bool(m.get("mine")) == my_message) for m in existing]
        for extra in self.drafts.get(path, ()):
            self.marks.append(dict(extra))
        self.pick = self.edit = None
        self.born, self.scroll, self.began = {}, 0, time.monotonic()
        self.zoom = self.goal = (1.0, .5, .5)
        self.field.hide()
        self.fill()
        self.arrange()
        self.show()
        self.raise_()
        self.setFocus()
        self.clock.start()
        return True

    def fill(self):
        """Под верхней панелью окна: её не перекрываем."""
        self.setGeometry(self.page.rect().adjusted(8, 48, -8, -8))

    def fresh(self):
        return [m for m in self.marks if m.get("new")]

    def close_(self):
        self.commit()
        self.drafts[self.path] = self.fresh()
        self.clock.stop()
        self.hide()

    def send(self):
        self.commit()
        if not self.fresh():
            return
        peer = self.page.peer()
        if not peer or not peer.online:
            return self.page.say("Отправить можно, когда он в сети")
        ready = [{"x": m["x"], "y": m["y"], "t": m["t"], "mine": m["mine"]} for m in self.marks]
        if self.page.engine.send_marks(peer.id, self.path, ready):
            self.drafts.pop(self.path, None)
            self.clock.stop()
            self.hide()
        self.page.reload()

    def outside(self):
        if os.path.exists(self.path):
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.path))

    # --- точки ---
    def write(self, n):
        if n is None or not self.marks[n].get("new"):
            return
        self.edit = self.pick = n
        self.field.setText(self.marks[n]["t"])
        self.field.show()
        self.place()
        self.field.setFocus()

    def commit(self):
        """Принять набранное; пустая точка исчезает."""
        n, self.edit = self.edit, None
        if n is None or n >= len(self.marks):
            return
        words = self.field.text().strip()
        self.field.hide()
        if words:
            self.marks[n]["t"] = words
        else:
            del self.marks[n]
            self.pick = None
        self.arrange()

    def remove(self):
        if self.pick is None or not self.marks[self.pick].get("new"):
            return
        del self.marks[self.pick]
        self.pick = self.edit = None
        self.field.hide()
        self.goal = (1.0, .5, .5)
        self.arrange()

    def add(self, x, y):
        if len(self.marks) >= LIMIT:
            return self.page.say(f"Больше {LIMIT} точек на одном фото не ставим")
        self.marks.append({"x": x, "y": y, "t": "", "mine": True, "new": True})
        self.born[len(self.marks) - 1] = time.monotonic()
        self.write(len(self.marks) - 1)
        self.update()

    # --- геометрия ---
    def stage(self):
        return QRectF(24, TOP, self.width() - SIDE - 48, self.height() - TOP - 24)

    def picture(self):
        """Где сейчас снимок на экране с учётом приближения."""
        base = marks.fit(self.stage(), self.shot)
        scale, cx, cy = self.zoom
        w, h = base.width() * scale, base.height() * scale
        share = min(1.0, max(0.0, scale - 1))
        centre = self.stage().center()
        x = base.x() * (1 - share) + (centre.x() - cx * w) * share
        y = base.y() * (1 - share) + (centre.y() - cy * h) * share
        return QRectF(x, y, w, h)

    def point(self, n):
        at = self.picture()
        return QPointF(at.x() + self.marks[n]["x"] * at.width(), at.y() + self.marks[n]["y"] * at.height())

    def pin_at(self, spot):
        for n in reversed(range(len(self.marks))):
            if square(self.point(n).x(), self.point(n).y(), 30).contains(spot):
                return n
        return None

    def rows(self):
        left = self.width() - SIDE
        return [QRectF(left + 14, TOP + 34 + n * (ROW + 6) - self.scroll, SIDE - 28, ROW) for n in range(len(self.marks))]

    def list_box(self):
        return QRectF(self.width() - SIDE, TOP + 30, SIDE, self.height() - TOP - 30 - 118)

    def place(self):
        if self.edit is None:
            return
        at, stage = self.point(self.edit), self.stage()
        wide = 260
        x = min(max(at.x() - wide / 2, stage.x()), stage.right() - wide)
        y = at.y() + 22 if at.y() + 70 < stage.bottom() else at.y() - 62
        self.field.setGeometry(int(x), int(y), wide, 40)

    def arrange(self):
        left = self.width() - SIDE
        count = len(self.fresh())
        self.send_btn.move(int(left + (SIDE - self.send_btn.width()) / 2), self.height() - 100)
        self.send_btn.setVisible(count > 0)
        self.open_btn.move(int(left + (SIDE - self.open_btn.width()) / 2), self.height() - 52)
        self.shut.move(self.width() - 46, 16)
        own = self.pick is not None and self.pick < len(self.marks) and self.marks[self.pick].get("new")
        for button, shift in ((self.pencil, 66), (self.trash, 34)):
            button.setVisible(bool(own))
            if own:
                row = self.rows()[self.pick]
                button.move(int(row.right()) - shift, int(row.center().y() - 14))
                button.setVisible(self.list_box().contains(row.center()))
        self.place()
        self.update()

    def tick(self):
        if self.zoom != self.goal:
            self.zoom = tuple(g if abs(g - v) < .002 else v + (g - v) * .22 for v, g in zip(self.zoom, self.goal))
            self.place()
        self.send_btn.setVisible(bool(self.fresh()))
        self.update()

    def resizeEvent(self, _):
        if self.shot:
            self.arrange()

    # --- мышь и клавиши ---
    def mousePressEvent(self, event):
        spot = event.position()
        if event.button() != Qt.LeftButton:
            return
        if spot.x() >= self.width() - SIDE:
            for n, row in enumerate(self.rows()):
                if row.contains(spot) and self.list_box().contains(spot):
                    self.commit()
                    if n < len(self.marks):
                        self.pick = n
                        self.goal = (2.2, self.marks[n]["x"], self.marks[n]["y"])      # подлетаем к месту
                    return self.arrange()
            return
        if self.edit is not None:
            return self.commit()
        n = self.pin_at(spot)
        if n is not None:
            self.pick, self.grab, self.moved = n, n, False
            return self.arrange()
        if self.goal[0] > 1 or self.pick is not None:           # сначала выходим из приближения
            self.pick, self.goal = None, (1.0, .5, .5)
            return self.arrange()
        at = self.picture()
        if at.contains(spot):
            self.add((spot.x() - at.x()) / at.width(), (spot.y() - at.y()) / at.height())

    def mouseMoveEvent(self, event):
        spot = event.position()
        if self.grab is not None and self.marks[self.grab].get("new"):
            at = self.picture()
            if not self.moved and (spot - self.point(self.grab)).manhattanLength() < 6:
                return
            self.moved = True
            self.marks[self.grab].update(x=min(1.0, max(0.0, (spot.x() - at.x()) / at.width())),
                                         y=min(1.0, max(0.0, (spot.y() - at.y()) / at.height())))
            return self.update()
        over = self.pin_at(spot) is not None
        self.setCursor(Qt.PointingHandCursor if over else Qt.CrossCursor if self.picture().contains(spot)
                       and self.goal[0] == 1 else Qt.ArrowCursor)

    def mouseReleaseEvent(self, _):
        self.grab = None

    def wheelEvent(self, event):
        spare = max(0, len(self.marks) * (ROW + 6) - int(self.list_box().height()))
        self.scroll = max(0, min(spare, self.scroll - event.angleDelta().y() // 2))
        self.arrange()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            if self.goal[0] > 1:
                self.pick, self.goal = None, (1.0, .5, .5)
                return self.arrange()
            return self.close_()
        if event.key() in (Qt.Key_Delete, Qt.Key_Backspace):
            self.remove()

    def eventFilter(self, item, event):
        if item is self.field and event.type() == event.Type.KeyPress and event.key() == Qt.Key_Escape:
            self.field.setText(self.marks[self.edit]["t"] if self.edit is not None else "")
            self.commit()
            self.setFocus()
            return True
        return super().eventFilter(item, event)

    # --- рисунок ---
    def paintEvent(self, _):
        p = painter(self)
        now = time.monotonic()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(BACK))
        p.drawRoundedRect(QRectF(self.rect()), 24, 24)
        text(p, QRectF(24, 16, 300, 22), "Правки на фото", 17, "#FFFFFF", 900, align=Qt.AlignLeft | Qt.AlignVCenter)
        text(p, QRectF(24, 38, 420, 16), "Ткни в место, которое нужно поправить · точку можно перетащить", 11,
             "#A89F97", 600, align=Qt.AlignLeft | Qt.AlignVCenter)
        stage, at = self.stage(), self.picture()
        p.save()
        clip = QPainterPath()
        clip.addRoundedRect(stage, 18, 18)
        p.setClipPath(clip)
        grow = .96 + .04 * min(1.0, (now - self.began) / .25)
        p.translate(stage.center())
        p.scale(grow, grow)
        p.translate(-stage.center())
        p.drawPixmap(at, self.shot, QRectF(self.shot.rect()))
        for n, mark in enumerate(self.marks):
            age = now - self.born.get(n, 0)
            drop = max(0.0, 1 - age / .3)                      # новая точка падает и расходится кольцом
            spot = self.point(n)
            tone = marks.MINE if mark["mine"] else marks.THEIRS
            if age < .7:
                ring = QColor(tone)
                ring.setAlphaF(.8 * (1 - age / .7))
                p.setPen(QPen(ring, 2.5))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(square(spot.x(), spot.y(), 26 + age * 70))
            if n == self.pick:
                p.setPen(QPen(QColor(tone), 2, Qt.DashLine))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(square(spot.x(), spot.y(), 44))
            marks.pin(p, spot - QPointF(0, drop * drop * 40), n + 1, tone, 26, drop * 14)
        p.restore()
        if self.pick is not None and self.edit is None and self.pick < len(self.marks) and self.marks[self.pick]["t"]:
            self.bubble(p, self.pick)
        self.side(p)

    def bubble(self, p, n):
        """Крупная плашка у выбранной точки."""
        from .view import lines
        mark, spot, stage = self.marks[n], self.point(n), self.stage()
        tone = marks.MINE if mark["mine"] else marks.THEIRS
        body = lines(mark["t"], face(13, 700), 252)
        high = body[2] + 46
        x = min(max(spot.x() - 140, stage.x()), stage.right() - 280)
        y = spot.y() + 30 if spot.y() + 40 + high < stage.bottom() else spot.y() - 30 - high
        box = QRectF(x, y, 280, high)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 90))
        p.drawRoundedRect(box.translated(0, 6), 18, 18)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(box, 18, 18)
        p.setBrush(QColor(tone))
        p.drawRoundedRect(QRectF(box.x(), box.y() + 14, 4, box.height() - 28), 2, 2)
        who = "Ты" if mark["mine"] else (self.page.peer().name if self.page.peer() else "Собеседник")
        text(p, QRectF(box.x() + 16, box.y() + 11, 240, 16), f"{n + 1} · {who}", 11, tone, 800,
             align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        p.setPen(QColor(T["fg"]))
        for layout, top in body[0]:
            layout.draw(p, QPointF(box.x() + 16, box.y() + 32 + top))

    def side(self, p):
        left = self.width() - SIDE
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(QRectF(left, TOP, SIDE - 10, self.height() - TOP - 10), 22, 22)
        text(p, QRectF(left + 18, TOP + 8, 200, 20), f"Замечания · {len(self.marks)}", 12, T["mu"], 800,
             align=Qt.AlignLeft | Qt.AlignVCenter)
        if not self.marks:
            middle = left + (SIDE - 10) / 2
            p.setBrush(mix(T["card"], T["ac"], .12))
            p.drawRoundedRect(square(middle, TOP + 110, 64), 22, 22)
            icon(p, "pin", square(middle, TOP + 110, 30), T["ac"], 2)
            text(p, QRectF(left, TOP + 154, SIDE - 10, 18), "Пока чисто", 13, T["fg"], 800)
            text(p, QRectF(left, TOP + 174, SIDE - 10, 16), "Ткни прямо в картинку", 11, T["mu"], 600)
            return
        p.save()
        p.setClipRect(self.list_box())
        for n, (mark, row) in enumerate(zip(self.marks, self.rows())):
            row = row.adjusted(0, 0, -10, 0)
            tone = marks.MINE if mark["mine"] else marks.THEIRS
            p.setPen(QPen(QColor(tone), 1.5) if n == self.pick else Qt.NoPen)
            p.setBrush(mix(T["card"], tone, .10) if n == self.pick else QColor(T["soft"]))
            p.drawRoundedRect(row, 15, 15)
            marks.pin(p, QPointF(row.x() + 22, row.center().y()), n + 1, tone, 22)
            room = row.width() - 50 - (66 if n == self.pick and mark.get("new") else 8)
            words = mark["t"] or "пишешь…"
            text(p, QRectF(row.x() + 42, row.y(), room, row.height()), words, 12, T["fg" if mark["t"] else "mu"], 700,
                 align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        p.restore()
