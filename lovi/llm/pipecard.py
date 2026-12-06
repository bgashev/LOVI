"""Карточка задачи из нескольких этапов: сначала план, который можно править, потом конвейер."""
import math
import os
import random
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QFontMetrics, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QLineEdit, QMenu, QVBoxLayout,
                               QWidget)

from ..parts import font
from ..widgets import T
from . import lens, planner
from .plaque import Field

WIDTH = 420
ICON = {"text": "text", "voice": "voice", "image": "image", "pack": "pack"}


def ease(x):
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


class PipeView(QWidget):
    """Конвейер: узлы-этапы на линии, искры текут к текущему, у него кольцо хода."""
    H = 150
    MARGIN = 30
    R = 20

    def __init__(self, made):
        super().__init__()
        self.made = made
        self.setFixedSize(WIDTH, self.H)
        n = len(made["steps"])
        self.act, self.done, self.link = [0.0] * n, [0.0] * n, [0.0] * n
        self.ring = [0.0] * n
        self.flow, self.sparks, self.bursts = [], [], []
        self.last, self.finished = time.monotonic(), False
        self.clock = QTimer(self)
        self.clock.setInterval(16)
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.timeout.connect(self.tick)

    def showEvent(self, event):
        self.last = time.monotonic()
        self.clock.start()
        super().showEvent(event)

    def hideEvent(self, event):
        self.clock.stop()
        super().hideEvent(event)

    def centre(self, i):
        n = len(self.made["steps"])
        span = (self.width() - 2 * self.MARGIN) / n
        return QPointF(self.MARGIN + span * (i + .5), 36)

    def state(self):
        made = self.made
        if made["state"] == "done":
            return len(made["steps"])
        return made.get("stage", 0) if made["state"] == "run" else -1

    def tick(self):
        now = time.monotonic()
        dt = min(now - self.last, .05)
        self.last = now
        stage = self.state()
        n = len(self.made["steps"])
        for i in range(n):
            goal_act = 1.0 if i == stage else 0.0
            goal_done = 1.0 if stage > i else 0.0
            self.act[i] += (goal_act - self.act[i]) * min(1, dt * 9)
            before = self.done[i]
            self.done[i] += max(-dt * 3, min(dt * 2.2, goal_done - self.done[i]))
            if before < .02 <= self.done[i] and self.made["state"] != "edit":
                self.burst(i, 14)
            goal_ring = 1.0 if stage > i else (self.made.get("share", 0.0) if i == stage else 0.0)
            self.ring[i] += (goal_ring - self.ring[i]) * min(1, dt * 7)
            goal_link = 1.0 if stage >= i and self.made["state"] != "edit" else 0.0
            self.link[i] += max(-dt * 2, min(dt * 1.6, goal_link - self.link[i]))
        if 0 <= stage < n and self.made["state"] == "run":
            a = QPointF(self.centre(stage).x() - (self.centre(1).x() - self.centre(0).x() if n > 1 else 60), 36)
            start = a.x() + self.R if stage else 14
            end = self.centre(stage).x() - self.R - 3
            if random.random() < dt * 55:
                self.flow.append([start, 36 + random.uniform(-2.5, 2.5), random.uniform(90, 190),
                                  random.uniform(.8, 1.9), end])
        for f in self.flow:
            f[0] += f[2] * dt
        self.flow = [f for f in self.flow if f[0] < f[4]]
        for b in self.bursts:
            b[0] += b[2] * dt
            b[1] += b[3] * dt
            b[3] += 60 * dt
            b[4] -= dt * 1.4
        self.bursts = [b for b in self.bursts if b[4] > 0]
        if self.made["state"] == "done" and not self.finished:
            self.finished = True
            for i in range(n):
                self.burst(i, 22)
        self.update()

    def burst(self, i, count):
        c = self.centre(i)
        for _ in range(count):
            a, v = random.uniform(0, 6.28), random.uniform(30, 120)
            self.bursts.append([c.x(), c.y(), math.cos(a) * v, math.sin(a) * v, 1.0,
                                random.uniform(.8, 1.9)])

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        made, n, now = self.made, len(self.made["steps"]), time.monotonic()
        ac, ac2 = QColor(T["ac"]), QColor(T["ac2"])
        stage = self.state()
        # линия: серая основа, поверх — цвет по мере прохождения
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["fg"]))
        p.drawEllipse(QPointF(14, 36), 4, 4)
        for i in range(n):
            left = self.centre(i - 1).x() + self.R + 3 if i else 22
            right = self.centre(i).x() - self.R - 3
            p.setBrush(lens.tint("soft", 1))
            p.drawRoundedRect(QRectF(left, 34.5, right - left, 3), 1.5, 1.5)
            if self.link[i] > .01:
                g = QLinearGradient(left, 0, right, 0)
                g.setColorAt(0, ac)
                g.setColorAt(1, ac2)
                p.setBrush(g)
                p.drawRoundedRect(QRectF(left, 34.5, (right - left) * ease(self.link[i]), 3), 1.5, 1.5)
        # поток искр по связке
        for x, y, v, size, end in self.flow:
            k = max(.2, 1 - abs(x - (end - 20)) / 160)
            glow = QColor(ac)
            glow.setAlphaF(.22 * k)
            p.setBrush(glow)
            p.drawEllipse(QPointF(x, y), size * 3, size * 3)
            hot = QColor(255, int(100 + 90 * (1 - k)), 70)
            hot.setAlphaF(k)
            p.setBrush(hot)
            p.drawEllipse(QPointF(x, y), size, size)
        for i, step in enumerate(made["steps"]):
            self.node(p, i, step, now, ac)
        for x, y, vx, vy, life, size in self.bursts:
            c = QColor(255, int(110 + 80 * life), 70)
            c.setAlphaF(max(0, life))
            p.setBrush(c)
            p.drawEllipse(QPointF(x, y), size * life + .3, size * life + .3)
        self.focus(p, stage, now)

    def node(self, p, i, step, now, ac):
        c, R = self.centre(i), self.R
        act, done = ease(self.act[i]), ease(self.done[i])
        scale = 1 + .12 * act
        r = R * scale
        waiting = made_wait = self.state() != -1 and i > self.state()
        if act > .02:   # тень и кольцо хода
            shadow = QColor(0, 0, 0, int(34 * act))
            p.setPen(Qt.NoPen)
            p.setBrush(shadow)
            p.drawEllipse(QPointF(c.x(), c.y() + 5), r + 1, r + 1)
        fill = QColor(T["soft"])
        fill.setAlphaF(.9)
        if done > .02:
            fill = QColor(ac)
            fill.setAlphaF(.16 * done + (.9 * (1 - done)) * 0)
        p.setPen(Qt.NoPen)
        p.setBrush(fill)
        p.drawEllipse(c, r, r)
        if act > .02:
            ink = QColor(T["fg"])
            ink.setAlphaF(act)
            p.setBrush(ink)
            p.drawEllipse(c, r, r)
        edge = r + 5
        if self.ring[i] > .005 and (act > .05 or done > .05):
            pen = QPen(QColor(T["soft"]), 2.2)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            if act > .05 and done < .5:
                p.drawEllipse(c, edge, edge)
            pen = QPen(ac, 2.4, Qt.SolidLine, Qt.RoundCap)
            p.setPen(pen)
            p.drawArc(QRectF(c.x() - edge, c.y() - edge, edge * 2, edge * 2), 90 * 16,
                      int(-360 * 16 * min(1, self.ring[i])))
        # значок или галочка
        if done > .5:
            lens.draw(p, "check", c, 22, ac, 2.2)
        else:
            colour = QColor(T["card"]) if act > .5 else QColor(T["mu"])
            if waiting:
                colour.setAlphaF(.7)
            lens.draw(p, ICON[step["kind"]], c, 20, colour, 1.8)
        if act > .05:   # орбита искр вокруг текущего
            for k in range(12):
                a = now * (1.4 if k % 2 else -1.1) + k * .52
                rr = R + 12 + math.sin(now * 2.4 + k) * 2.5
                colour = QColor(ac)
                colour.setAlphaF(act * (.25 + .5 * abs(math.sin(a * 2 + k))))
                p.setPen(Qt.NoPen)
                p.setBrush(colour)
                p.drawEllipse(QPointF(c.x() + math.cos(a) * rr, c.y() + math.sin(a) * rr * .92),
                              1.2 + (k % 3) * .45, 1.2 + (k % 3) * .45)
        # подписи под узлом
        title = QColor(T["fg"] if act > .3 or done > .3 else T["mu"])
        p.setPen(title)
        p.setFont(font(11, act > .5))
        box = QRectF(c.x() - 34, c.y() + R + 14, 68, 16)
        p.drawText(box, Qt.AlignHCenter | Qt.AlignVCenter, planner.TITLES[step["kind"]])
        sub = self.made.get("results", [])
        word = sub[i] if i < len(sub) and done > .5 else ("работаю…" if act > .5 else "ждёт")
        low = QColor(T["mu"])
        low.setAlphaF(.55 if word == "ждёт" else 1)
        p.setPen(low)
        p.setFont(font(10))
        p.drawText(QRectF(c.x() - 34, c.y() + R + 30, 68, 14), Qt.AlignHCenter | Qt.AlignVCenter, word)

    def focus(self, p, stage, now):
        """Нижняя полоса: что делается прямо сейчас."""
        box = QRectF(18, 102, self.width() - 36, 40)
        p.setPen(Qt.NoPen)
        p.setBrush(lens.tint("soft", .55))
        p.drawRoundedRect(box, 14, 14)
        made = self.made
        if made["state"] == "done":
            text = made.get("sum", "Готово")
        elif made["state"] in ("fail", "stop"):
            text = made.get("error") or "Остановлено"
        elif 0 <= stage < len(made["steps"]):
            kind = made["steps"][stage]["kind"]
            text = planner.WORKING[kind] + "…"
            if kind == "text" and made.get("live"):
                text = "…" + made["live"].replace("\n", " ")[-70:]
        else:
            return
        dot = QColor(T["ac"])
        dot.setAlphaF(.4 + .6 * (math.sin(now * 5) * .5 + .5) if made["state"] == "run" else 1)
        p.setBrush(dot)
        p.drawEllipse(QPointF(box.left() + 16, box.center().y()), 3, 3)
        p.setPen(QColor(T["mu"] if made["state"] == "run" else T["fg"]))
        p.setFont(font(12))
        metrics = QFontMetrics(font(12))
        shown = metrics.elidedText(text, Qt.ElideLeft if text.startswith("…") else Qt.ElideRight,
                                   int(box.width() - 40))
        p.drawText(QRectF(box.left() + 30, box.top(), box.width() - 40, box.height()),
                   Qt.AlignVCenter | Qt.AlignLeft, shown)
        if made["state"] == "run":
            share = made.get("share", 0.0)
            bar = QRectF(box.left() + 14, box.bottom() - 5, (box.width() - 28) * share, 2)
            g = QLinearGradient(bar.left(), 0, bar.right() + 1, 0)
            g.setColorAt(0, QColor(T["ac"]))
            g.setColorAt(1, QColor(T["ac2"]))
            p.setBrush(g)
            p.drawRoundedRect(bar, 1, 1)


class StepRow(QWidget):
    """Одна строка плана: значок, что делать, вверх, вниз, убрать."""

    def __init__(self, card, number, step, count, flaw):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        mark = QLabel(str(number + 1))
        mark.setFixedSize(26, 26)
        mark.setAlignment(Qt.AlignCenter)
        mark.setStyleSheet(f"background:{lens.rgba('ac', .16)};color:{T['ac']};border-radius:13px;"
                           "font-weight:700;")
        row.addWidget(mark)
        box = QVBoxLayout()
        box.setSpacing(1)
        name = QLabel(planner.TITLES[step["kind"]])
        name.setStyleSheet("font-weight:700;")
        box.addWidget(name)
        self.edit = QLineEdit(step["prompt"])
        self.edit.setPlaceholderText(planner.HINTS[step["kind"]])
        self.edit.setFrame(False)
        self.edit.setStyleSheet(f"background:{lens.rgba('soft', .7)};border-radius:9px;padding:5px 9px;")
        self.edit.textEdited.connect(lambda text, n=number: card.edited(n, text))
        box.addWidget(self.edit)
        if flaw:
            note = QLabel(flaw)
            note.setStyleSheet(f"color:{T['bad']};font-size:11px;")
            box.addWidget(note)
        row.addLayout(box, 1)
        for icon, tip, slot, on in (("up", "Выше", lambda n=number: card.move(n, -1), number > 0),
                                    ("down", "Ниже", lambda n=number: card.move(n, 1),
                                     number < count - 1),
                                    ("close", "Убрать этап", lambda n=number: card.drop(n), True)):
            button = lens.Round(icon, tip, slot, 26)
            button.setEnabled(on)
            row.addWidget(button)


class PlanCard(QFrame):
    """Весь жизненный путь задачи: думает → план для правки → идёт → готово."""

    def __init__(self, made, page):
        super().__init__()
        self.made, self.page = made, page
        self.setFixedWidth(WIDTH)
        self.setObjectName("bare")
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(8)
        head = QHBoxLayout()
        head.setSpacing(8)
        self.title = QLabel()
        self.title.setStyleSheet("font-weight:700;font-size:14px;")
        self.state = QLabel()
        self.state.setObjectName("muted")
        self.stop = lens.Round("stop", "Остановить", lambda: page.plan_stop(), 28, "glass")
        head.addWidget(self.title)
        head.addWidget(self.state)
        head.addStretch()
        head.addWidget(self.stop)
        self.lay.addLayout(head)
        self.body = QVBoxLayout()
        self.body.setSpacing(8)
        self.lay.addLayout(self.body)
        self.clock = QTimer(self)
        self.clock.setInterval(500)
        self.clock.timeout.connect(self.caption)
        self.refresh()

    # --- состояния -------------------------------------------------------------------
    def clear(self):
        while self.body.count():
            item = self.body.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
            elif item.layout():
                self.wipe(item.layout())

    def wipe(self, lay):
        while lay.count():
            item = lay.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                self.wipe(item.layout())

    def refresh(self):
        made = self.made
        state = made["state"]
        self.clear()
        self.stop.setVisible(state in ("think", "run"))
        self.title.setText(made.get("title") or "Задача из нескольких этапов")
        self.clock.start() if state == "run" else self.clock.stop()
        if state == "think":
            self.body.addWidget(Field())
            self.state.setText("составляю план…")
        elif state == "edit":
            self.edit_view()
        elif state == "cancel":
            self.state.setText("не запускал")
            line = QLabel("План не запущен. Напиши задачу ещё раз, если она снова нужна.")
            line.setObjectName("muted")
            line.setWordWrap(True)
            self.body.addWidget(line)
        else:
            self.body.addWidget(PipeView(made))
            self.caption()
            if state == "done":
                self.files_view()
            elif state in ("fail", "stop") and made.get("steps"):
                self.again_view()

    def caption(self):
        made = self.made
        if made["state"] == "run":
            n = len(made["steps"])
            took = time.monotonic() - made.get("began", time.monotonic())
            self.state.setText(f"этап {min(made.get('stage', 0) + 1, n)} из {n} · {took:.0f} с")
        elif made["state"] == "done":
            self.state.setText(f"{len(made['steps'])} этапа · {made.get('time', '')}".strip(" ·"))
        elif made["state"] == "fail":
            self.state.setText("не получилось")
        elif made["state"] == "stop":
            self.state.setText("остановлено")

    # --- правка плана ------------------------------------------------------------------
    def edit_view(self):
        made = self.made
        self.state.setText(f"{len(made['steps'])} этапа · проверь и запускай")
        flaws = {}
        for number, text in planner.missing(made["steps"], self.page.plan_has):
            flaws.setdefault(number, text)
        for number, step in enumerate(made["steps"]):
            self.body.addWidget(StepRow(self, number, step, len(made["steps"]), flaws.get(number)))
        row = QHBoxLayout()
        row.setSpacing(8)
        if len(made["steps"]) < planner.LIMIT:
            add = lens.Capsule("Этап", self.add_menu, "soft", "plus")
            row.addWidget(add)
        row.addStretch()
        row.addWidget(lens.Capsule("Отмена", lambda: self.page.plan_cancel(self.made), "soft"))
        go = lens.Capsule("Запустить", lambda: self.page.plan_go(self.made), "ink", "send")
        go.setEnabled(not flaws and len(made["steps"]) >= 1)
        row.addWidget(go)
        self.body.addLayout(row)

    def add_menu(self):
        menu = QMenu(self)
        for kind in planner.KINDS:
            menu.addAction(planner.TITLES[kind], lambda k=kind: self.add(k))
        menu.exec(self.cursor().pos())

    def edited(self, number, text):
        self.made["steps"][number]["prompt"] = text.strip()

    def add(self, kind):
        steps = self.made["steps"]
        at = len(steps) - 1 if steps and steps[-1]["kind"] == "pack" and kind != "pack" else len(steps)
        steps.insert(at, {"kind": kind, "prompt": ""})
        self.refresh()

    def move(self, number, shift):
        steps = self.made["steps"]
        target = number + shift
        if 0 <= target < len(steps):
            steps[number], steps[target] = steps[target], steps[number]
            self.refresh()

    def drop(self, number):
        steps = self.made["steps"]
        if len(steps) > 1:
            steps.pop(number)
            self.refresh()

    # --- итог ------------------------------------------------------------------------
    def files_view(self):
        row = QHBoxLayout()
        row.setSpacing(8)
        files = [p for p in self.made.get("files", []) if os.path.isfile(p)]
        for path in files[:3] + files[-1:] * (len(files) > 3):
            row.addWidget(lens.Capsule(os.path.basename(path)[:22],
                                       lambda _=False, p=path: QDesktopServices.openUrl(
                                           QUrl.fromLocalFile(p)), "soft", "file"))
        row.addStretch()
        if files:
            row.addWidget(lens.Capsule("В папке", lambda: QDesktopServices.openUrl(
                QUrl.fromLocalFile(os.path.dirname(files[-1]))), "ink", "folder"))
        self.body.addLayout(row)

    def again_view(self):
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(lens.Capsule("Править план", lambda: self.page.plan_reopen(self.made),
                                   "soft", "pencil"))
        self.body.addLayout(row)
