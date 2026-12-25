"""Мастерская своего персонажа: идея, ответ ИИ, проявление, проверка всех состояний и «Выпустить на стол»."""
import math
import re

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QGuiApplication, QPainterPath, QPen
from PySide6.QtWidgets import QPlainTextEdit, QWidget

from ..hotkey import art
from ..hotkey.board import blend
from ..hotkey.panel import LEFT, Flat
from ..llm.smooth import SmoothInput, SmoothLine
from ..pace import tune
from ..smart import halt
from ..studio import face, text
from ..toolparts import painter
from ..voiceparts import cool
from ..widget.shop import Wide, scene
from ..widgets import T, animate, reduced_motion
from . import body, kin, looks, own, tell

GAP = 14
IDEAS = (("Дракончик", "Маленький дракон, который боится собственного огня"), ("Космонавт", "Космонавт, который соскучился по дому"),
         ("Чайник", "Ворчливый чайник, закипает по любому поводу"), ("Улитка", "Улитка, которая мечтает стать гонщиком"), ("Клякса", "Абстрактная клякса, которая меняет форму"))
STATES = (("walk", "Идёт", "mood:usual"), ("sit", "Стоит", "person"), ("dance", "Танцует", "music"), ("ball", "С мячом", "aim"), ("sleep", "Спит", "moon"), ("para", "Парашют", "chute"))
art.PATHS.setdefault("chute", "M3 12a9 8.5 0 0 1 18 0zM3 12l9 9l9-9M9 12l3 9l3-9")
GROUNDS = (("paper", "Твои обои"), ("light", "Светлый фон"), ("dark", "Тёмный фон"))


class Scene(QWidget):
    """Большой предпросмотр: персонаж проявляется, а потом показывает всё, что умеет."""
    BIRTH = 2600

    def __init__(self, forge):
        super().__init__(forge)
        self.forge, self.clock, self.birth, self.anim, self.contour = forge, 0.0, None, None, None
        self.timer = QTimer(self)
        tune(self.timer)
        self.timer.timeout.connect(self.live)
        self.setAccessibleName("Предпросмотр персонажа")

    def showEvent(self, _):
        self.timer.start()

    def hideEvent(self, _):
        self.timer.stop()

    def live(self):
        if self.window().isMinimized() or reduced_motion():
            return
        self.clock += self.timer.interval() / 1000
        self.update()

    def appear(self):
        """Свет обводит контур, детали слетаются, персонаж открывает глаза."""
        halt(self.anim)
        self.contour, self.clock = kin.edge(self.forge.data), 0.0
        if reduced_motion() or not self.isVisible():
            self.birth = None
            return self.update()
        self.birth = 0.0
        self.anim = animate(self, 0.0, 1.0, self.BIRTH, self.grow, QEasingCurve.Linear, self.grown)

    def grow(self, value):
        self.birth = value
        self.update()

    def grown(self):
        self.birth, self.clock = None, 0.0
        self.update()

    def ground(self, p, box):
        kind = self.forge.ground
        if kind == "paper":
            return scene(p, box, self.forge.page.clear_paper(), 22)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#F1ECE4" if kind == "light" else "#1B1A20"))
        p.drawRoundedRect(box, 22, 22)

    def paintEvent(self, _):
        p, box, forge = painter(self), QRectF(self.rect()), self.forge
        self.ground(p, box)
        k = min(4.2, box.height() / 118, box.width() / 150)
        foot = QPointF(box.center().x(), box.top() + box.height() * .5 + 31 * k)
        shade = QColor(0, 0, 0, 34)
        p.setPen(Qt.NoPen)
        p.setBrush(shade)
        if forge.pose != "para" or self.birth is not None:
            p.drawEllipse(foot + QPointF(0, 1.5 * k), 17 * k, 2.6 * k)
        if forge.hero is None:
            return self.empty(p, box, foot, k)
        p.save()
        clip = QPainterPath()
        clip.addRoundedRect(box, 22, 22)
        p.setClipPath(clip)
        p.translate(foot)
        p.scale(k, k)
        if self.birth is not None:
            self.contour_light(p, k)
        forge.someone(p, self.clock, forge.pose if self.birth is None else "sit", forge.look, k * self.devicePixelRatioF(),
                      1.0 if self.birth is None else max(0.0, (self.birth - .26) / .74))
        p.restore()

    def contour_light(self, p, k):
        t = self.birth
        if self.contour is None or t > .86:
            return
        path, tone = self.contour, QColor(T["ac"])
        run, gone = 1 - (1 - min(1.0, t / .42)) ** 2, max(0.0, (t - .5) / .36)
        long = max(1.0, path.length())
        for wide, power in ((3.4, .18), (1.1, 1.0)):
            tone.setAlphaF(power * (1 - gone))
            pen = QPen(tone, wide, Qt.CustomDashLine, Qt.FlatCap)
            pen.setDashPattern([max(.01, long * run / wide), long * 2 / wide])
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
        if run < 1:
            spot = path.pointAtPercent(run)
            p.setPen(Qt.NoPen)
            for r, power in ((5, .16), (2.6, .35), (1.3, 1.0)):
                tone.setAlphaF(power)
                p.setBrush(tone)
                p.drawEllipse(spot, r, r)

    def empty(self, p, box, foot, k):
        """Пока никого нет: силуэты готовых сменяют друг друга вопросом «а кто будет у тебя?»."""
        turn, t = divmod(self.clock / 2.4, 1)
        n = (body.FIRST + int(turn) * 3) % body.READY
        force = 1.0 if reduced_motion() else min(1.0, t * 5, (1 - t) * 5)
        d = self.devicePixelRatioF()
        o = body.Hero(st="sit", t=1.0, sq=.9 + .1 * force, dir=1, ph=0, blink=1, vx=0, look=False, gz=(0, 0), flip=0.0, par=0.0, x=0, y=0)
        image = looks.pose(n, o, 1.0, k * d, "flat")
        ghost = looks.ring(image, 0, "#FFFFFF")
        p.setOpacity(.3 * force)
        p.drawImage(QRectF(foot.x() - looks.FOOT_X * k, foot.y() - looks.FOOT_Y * k, image.width() / d, image.height() / d), ghost)
        p.setOpacity(1)
        words = self.forge.bad or "Здесь появится твой персонаж"
        wide = min(box.width() - 40, QFontMetricsF(face(12.5, 600)).horizontalAdvance(words) + 58)
        note = QRectF(box.center().x() - wide / 2, box.bottom() - 52, wide, 36)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(20, 18, 17, 205))
        p.drawRoundedRect(note, 18, 18)
        art.sign(p, "x" if self.forge.bad else "tab:pet", QRectF(note.left() + 14, note.center().y() - 8, 16, 16), "#FFFFFF")
        text(p, QRectF(note.left() + 38, note.top(), wide - 50, 36), words, 12.5, "#FFFFFF", 600, align=LEFT, elide=True)


class Forge(QWidget):
    done = Signal(str)
    left_ = Signal()

    def __init__(self, room):
        super().__init__(room)
        self.room, self.page = room, room.page
        self.data = self.hero = None
        self.edits, self.bad, self.faults, self.raw, self.sent = "", "", [], "", ""
        self.pose, self.look, self.ground, self.hot, self.fresh, self.glow, self.glow_anim, self.styles = "sit", room.kept["look"], "paper", "", False, 0.0, None, {}
        self.setMouseTracking(True)
        self.setAccessibleName("Мастерская своего персонажа")
        self.idea = SmoothLine(self)
        self.idea.setPlaceholderText("Например: сова, которая вечно не выспалась")
        self.idea.returnPressed.connect(self.copy_task)
        self.idea.typed.connect(self.weigh)
        self.make = Wide("Создать через ИИ", "ai", True, self.copy_task)
        self.code = SmoothInput(self)
        self.code.setPlaceholderText("Вставь сюда ответ, который прислал ИИ")
        self.code.setLineWrapMode(QPlainTextEdit.WidgetWidth)
        self.paste = Wide("Вставить ответ", "paste", False, self.paste_code)
        self.wish = SmoothLine(self)
        self.wish.setPlaceholderText("Что поправить? Например: шляпу побольше")
        self.wish.returnPressed.connect(self.copy_wish)
        self.mend = Wide("Скопировать правку для ИИ", "copy", False, self.copy_wish)
        self.anew = Flat("Заменить", "paste", slot=self.start_over, high=34)
        self.back = Flat("К персонажам", "back", slot=self.left_.emit, high=38)
        self.go = Flat("Выпустить на стол", "ok", True, self.finish, 44)
        self.fix = Flat("Переделать через ИИ", "copy", slot=self.copy_fix, high=44)
        self.fond = Flat("", "sun", slot=self.next_ground, high=38)
        self.scene = Scene(self)
        for item in (self.make, self.paste, self.mend, self.anew, self.back, self.go, self.fix, self.fond):
            item.setParent(self)
        self.clock = QTimer(self)
        self.clock.setSingleShot(True)
        self.clock.setInterval(350)
        self.clock.timeout.connect(self.take)
        self.code.textChanged.connect(self.clock.start)
        QGuiApplication.clipboard().dataChanged.connect(self.sniff)
        QGuiApplication.instance().applicationStateChanged.connect(lambda _: self.sniff())
        self.dress()
        self.weigh()
        self.sniff()
        self.fond.raise_()
        self.next_ground(True)
        self.sync()

    def dress(self):
        base = cool().name()
        for field in (self.idea, self.wish):
            field.setStyleSheet(f"QPlainTextEdit {{ background: {base}; color: {T['fg']}; border: 1.5px solid {base}; border-radius: 16px; padding: 0; font-size: 13.5px; }} QPlainTextEdit:focus {{ border-color: {T['ac']}; }}")
        self.code.setStyleSheet(f"QPlainTextEdit {{ background: {base}; color: {T['fg']}; border: 1.5px solid {base}; border-radius: 16px; padding: 10px 8px; font-family: Consolas, Menlo, monospace; font-size: 12px; }}"
                                f"QPlainTextEdit:focus {{ border-color: {T['ac']}; }}")

    # --- разметка ---
    def resizeEvent(self, _):
        w, h = self.width(), self.height()
        self.left = l = min(410, round(w * .37))
        self.back.move(0, 0)
        self.top = t = 52
        self.idea.setGeometry(18, t + 68, l - 36, 46)
        self.make.setGeometry(18, t + 166, l - 36, 46)
        self.ask_box = QRectF(0, t, l, 230)
        self.code_box = QRectF(0, self.ask_box.bottom() + GAP, l, h - self.ask_box.bottom() - GAP)
        self.right = QRectF(l + GAP, t, w - l - GAP, h - t)
        self.sync()

    def rows(self, items, wide, x0, y):
        """Фишки по строкам: {ключ: место}, низ."""
        out, x, metrics = {}, x0, QFontMetricsF(face(12, 600))
        for key, words, icon in items:
            w = metrics.horizontalAdvance(words) + (44 if icon else 24)
            if x > x0 and x + w > x0 + wide:
                x, y = x0, y + 36
            out[key] = QRectF(x, y, w, 30)
            x += w + 6
        return out, y + 30

    def idea_chips(self):
        found, _ = self.rows([(n, n, "") for n, _ in IDEAS], self.left - 36, 18, self.top + 124)
        return {k: b for k, b in found.items() if b.top() < self.top + 130}

    def shows(self):
        acts = [(f"own{n}", a["name"], f"act:{self.hero.key}{n}") for n, a in enumerate(self.data["acts"])] if self.data else []
        return list(STATES) + acts

    def chips(self):
        if not self.data:
            return {}
        x, wide = self.right.left() + 18, self.right.width() - 36
        found, low = self.rows(self.shows(), wide, 0, 0)
        shift = self.right.bottom() - 74 - low
        return {k: b.translated(x, shift) for k, b in found.items()}

    def sync(self):
        if not hasattr(self, "right"):
            return
        good, l, top, bottom = self.data is not None, self.left, round(self.code_box.top()), self.height() - 18
        for item in (self.wish, self.mend, self.anew):
            item.setVisible(good)
        self.anew.move(l - 18 - self.anew.width(), top + 14)
        self.code.setVisible(not good)
        self.paste.setVisible(not good)
        self.code.setGeometry(18, top + 54, l - 36, max(36, bottom - top - 54 - 56))
        for item in (self.paste, self.mend):
            item.setGeometry(18, bottom - 46, l - 36, 46)
        self.wish.setGeometry(18, bottom - 102, l - 36, 46)
        self.go.setVisible(good)
        self.go.setText("Обновить на столе" if self.edits else "Выпустить на стол")
        self.fix.setVisible(bool(self.faults or self.bad and self.raw))
        x = round(self.right.right()) - 18
        for item in (self.go, self.fix):
            if not item.isHidden():
                x -= item.width()
                item.move(x, self.height() - 60)
                x -= 8
        self.words_room = x
        chips = self.chips()
        low = min((b.top() for b in chips.values()), default=self.right.bottom() - 98) - 12
        self.scene.setGeometry(round(self.right.left()) + 10, self.top + 10, round(self.right.width()) - 20, max(120, round(low) - self.top - 10))
        self.fond.move(self.scene.x() + 12, self.scene.y() + 12)
        self.update()
        self.scene.update()

    # --- мышь ---
    def where(self, at):
        for tag, boxes in (("i", self.idea_chips()), ("s", self.chips()), ("l", self.styles if self.data else {})):
            for name, box in boxes.items():
                if box.contains(at):
                    return tag + name
        return ""

    def mouseMoveEvent(self, event):
        hot = self.where(event.position())
        if hot != self.hot:
            self.hot = hot
            self.setCursor(Qt.PointingHandCursor if hot else Qt.ArrowCursor)
            self.update()

    def leaveEvent(self, _):
        self.hot = ""
        self.update()

    def mousePressEvent(self, event):
        key = self.where(event.position())
        if key[:1] == "i":
            self.idea.setText(dict(IDEAS)[key[1:]])
            self.idea.setFocus()
        elif key[:1] == "s":
            self.pose, self.scene.clock = key[1:], 0.0
        elif key[:1] == "l":
            self.look = key[1:]
        self.update()

    def next_ground(self, stay=False):
        names = [k for k, _ in GROUNDS]
        if not stay:
            self.ground = names[(names.index(self.ground) + 1) % 3]
        self.fond.icon_name = {"paper": "image", "light": "sun", "dark": "moon"}[self.ground]
        self.fond.setToolTip(dict(GROUNDS)[self.ground])
        self.fond.setAccessibleName(dict(GROUNDS)[self.ground])
        self.fond.update()
        self.scene.update()

    # --- задание и ответ ---
    def weigh(self, *_):
        good = len(re.findall(r"\w{2,}", self.idea.text())) >= 2
        self.make.allow(good)
        self.make.setToolTip("" if good else "Сначала опиши персонажа, хватит двух-трёх слов")

    def send(self, words):
        self.sent = words
        QGuiApplication.clipboard().setText(words)

    def copy_task(self):
        if not self.make.isEnabled():
            return self.idea.setFocus()
        self.send(tell.rules(self.idea.text()))
        self.make.tell("Скопировано, вставь в любой ИИ")

    def copy_wish(self):
        if not self.wish.text().strip():
            self.wish.setFocus()
            return self.mend.tell("Сначала напиши, что поправить", "text")
        self.send(tell.tweak(self.data, self.wish.text()))
        self.mend.tell("Скопировано, вставь в тот же чат")

    def copy_fix(self):
        self.send(tell.mend(tell.pack(self.data) if self.data else self.raw, self.bad or ", ".join(self.faults)))
        self.fix.setText("Скопировано")
        self.fix.icon_name = "ok"
        QTimer.singleShot(2600, self.fix, lambda: (self.fix.setText("Переделать через ИИ"), setattr(self.fix, "icon_name", "copy"), self.sync()))
        self.sync()

    def sniff(self):
        try:
            words = QGuiApplication.clipboard().text()
        except RuntimeError:
            return
        good = words != self.sent and not tell.ours(words) and own.looks_like(words) and words != self.raw
        if good != self.fresh:
            self.fresh = self.paste.main = good
            self.paste.usual = ("Ответ уже в буфере, вставить", "paste") if good else ("Вставить ответ", "paste")
            self.paste.back.stop()
            self.paste.say(*self.paste.usual)
            halt(self.glow_anim)
            self.glow_anim = animate(self, self.glow, float(good), 420, self.shine, QEasingCurve.OutCubic)

    def shine(self, value):
        self.glow = value
        self.update()

    def paste_code(self):
        words = QGuiApplication.clipboard().text()
        if not words.strip() or tell.ours(words):
            return self.paste.tell("Скопируй сначала ответ ИИ", "text")
        self.code.setPlainText(words[:own.HEAVY + 1])

    def start_over(self):
        if self.fresh:
            return self.paste_code()
        self.code.clear()
        self.data = self.hero = None
        self.bad, self.faults, self.raw = "", [], ""
        self.sync()
        self.code.setFocus()

    def take(self):
        """Ответ в поле: разобрать, найти огрехи, проявить."""
        words = self.code.toPlainText()
        if words == self.raw and (self.data or self.bad):
            return
        if not words.strip():
            if not self.data:
                self.bad, self.raw = "", ""
                self.sync()
            return
        self.raw, self.bad, self.faults, self.data, self.hero = words, "", [], None, None
        try:
            self.open(own.read(words))
        except kin.Bad as error:
            self.bad = str(error)
        self.sniff()
        self.sync()

    def open(self, data):
        from . import signs
        self.data, self.hero, self.faults, self.pose = data, kin.hero("own-try", data), kin.flaws(data), "sit"
        signs.hang(self.hero)
        self.sync()
        self.scene.appear()

    def change(self, key):
        """Готовый свой персонаж: открыть, чтобы поправить словами."""
        one = next(h for h in own.mine() if h.key == key)
        self.edits, self.bad = key, ""
        self.raw = tell.pack(one.data)
        self.clock.stop()
        self.code.blockSignals(True)
        self.code.setPlainText(self.raw)
        self.code.blockSignals(False)
        self.open(one.data)

    def clean(self):
        """Начать с чистого листа."""
        self.edits = ""
        self.idea.setText("")
        self.wish.setText("")
        self.code.clear()
        self.data = self.hero = None
        self.bad, self.faults, self.raw = "", [], ""
        self.sync()

    def finish(self):
        if not self.data:
            return
        try:
            key = own.put(self.data, self.edits)
        except (kin.Bad, OSError) as error:
            self.faults = [str(error) if isinstance(error, kin.Bad) else "не записалось на диск"]
            return self.sync()
        self.clean()
        self.done.emit(key)

    # --- вид ---
    def someone(self, p, t, st, look, ratio, born=1.0):
        """Тот, кого примеряем: в списке героев его ещё нет."""
        par, state = 0.0, st
        if st == "para":
            state, par = "air", 1.0
        o = body.Hero(st=state, t=1.0, sq=1.0, dir=1, ph=t * 8, blink=-1 if math.sin(t * 1.3) > .985 else 1, vx=0, look=True, gz=(math.sin(t) * 2, -.4), flip=0.0, par=par, x=0, y=0, born=born)
        body.HEROES.append(self.hero)
        try:
            looks.draw(p, len(body.HEROES) - 1, o, t, look if born >= 1 else "flat", ratio)
        finally:
            body.HEROES.pop()

    def verdict(self):
        if self.bad:
            return "Не получилось прочитать", self.bad, True
        if self.faults:
            return "Можно лучше", (self.data["name"] + " " + ", ".join(self.faults)), True
        return self.data["name"], self.data["note"], False

    def paintEvent(self, _):
        if not hasattr(self, "right"):
            return
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        for box in (self.ask_box, self.code_box, self.right):
            p.drawRoundedRect(box, 26, 26)
        if self.glow > .01 and not self.data:
            tone = QColor(T["ac"])
            tone.setAlphaF(.09 * self.glow)
            p.setBrush(tone)
            p.drawRoundedRect(self.code_box, 26, 26)
        text(p, QRectF(20, self.top + 16, self.left - 40, 22), "1. Опиши персонажа", 15, T["fg"], 700, align=LEFT)
        text(p, QRectF(20, self.top + 39, self.left - 40, 18), "Соберу задание для ChatGPT, Claude или другого ИИ", 12, T["mu"], 500, align=LEFT, elide=True)
        for name, box in self.idea_chips().items():
            p.setPen(Qt.NoPen)
            p.setBrush(blend(cool(), T["fg"], .08 if self.hot == "i" + name else 0))
            p.drawRoundedRect(box, 15, 15)
            text(p, box, name, 12, T["fg" if self.hot == "i" + name else "mu"], 600)
        top = self.code_box.top()
        text(p, QRectF(20, top + 19, self.left - (150 if self.data else 40), 24), "2. Ответ" if self.data else "2. Вставь ответ", 15, T["fg"], 700, align=LEFT)
        if self.data:
            self.receipt(p, top)
        for key, box in self.chips().items():
            words, icon = next((w, i) for k, w, i in self.shows() if k == key)
            on, hot = key == self.pose, self.hot == "s" + key
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]) if on else blend(cool(), T["fg"], .08 if hot else 0))
            p.drawRoundedRect(box, 15, 15)
            ink = T["on"] if on else T["fg"]
            art.sign(p, icon, QRectF(box.left() + 11, box.center().y() - 8, 16, 16), ink, 2)
            text(p, box.adjusted(33, 0, -8, 0), words, 12, ink, 600, align=LEFT, elide=True)
        x, y = self.right.left() + 24, self.height() - 60
        if not self.data and not self.bad:
            text(p, QRectF(x, y - 18, self.right.width() - 48, 22), "3. Посмотри, что он умеет, и выпусти на стол", 15, T["fg"], 700, align=LEFT, elide=True)
            text(p, QRectF(x, y + 8, self.right.width() - 48, 18), "Ходить, спать, танцевать и прыгать с парашютом он научится сам, четыре стиля тоже подхватит", 12.5, T["mu"], 500, align=LEFT, elide=True)
            return
        title, note, sad = self.verdict()
        spot = QRectF(x, y + 5, 34, 34)
        soft = QColor(T["ac"])
        soft.setAlphaF(.16)
        p.setPen(Qt.NoPen)
        p.setBrush(soft)
        p.drawEllipse(spot)
        art.sign(p, "eye" if sad else "ok", spot.adjusted(8.5, 8.5, -8.5, -8.5), T["ac"], 2.1)
        room = self.words_room - spot.right() - 20
        text(p, QRectF(spot.right() + 12, y + 1, room, 21), title, 15, T["ac"] if sad else T["fg"], 700, align=LEFT, elide=True)
        text(p, QRectF(spot.right() + 12, y + 22, room, 18), note, 12.5, T["mu"], 500, align=LEFT, elide=True)

    def receipt(self, p, top):
        """Карточка: четыре стиля разом, щёлкни любой."""
        area = QRectF(18, top + 56, self.left - 36, self.wish.y() - 12 - top - 56)
        if area.height() < 56:
            return
        size = min((area.width() - 18) / 4, area.height() - 20)
        self.styles.clear()
        for n, (key, name) in enumerate(looks.LOOKS):
            box = QRectF(area.left() + n * (size + 6), area.top(), size, min(size + 20, area.height()))
            self.styles[key] = box
            on = key == self.look
            p.setBrush(cool())
            p.setPen(QPen(QColor(T["ac"]), 1.8) if on else Qt.NoPen)
            p.drawRoundedRect(box.adjusted(1, 1, -1, -1), 16, 16)
            p.save()
            k = size / 78
            p.translate(box.center().x(), box.top() + size * .82)
            p.scale(k, k)
            self.someone(p, 2.0, "sit", key, k * self.devicePixelRatioF())
            p.restore()
            if box.height() > size + 12:
                text(p, QRectF(box.left(), box.bottom() - 21, box.width(), 16), name, 10.5, T["fg" if on else "mu"], 600, elide=True)
