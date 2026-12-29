"""Мастерская своего персонажа: идея, ответ ИИ, проявление, проверка всех состояний и «Выпустить на стол»."""
import math
import re
import sys
import time

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QGuiApplication, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QPlainTextEdit, QWidget

from ..hotkey import art
from ..hotkey.board import blend
from ..hotkey.panel import LEFT, Flat
from ..llm.smooth import SmoothInput, SmoothLine
from ..pace import tune
from ..smart import halt
from ..studio import face, text
from ..toolparts import painter
from ..voiceparts import Marked, cool
from ..widget import lesson
from ..widget import satellite
from ..widget.shop import Muse, Wide, Wish, scene
from ..widget.steps import CHATS, Bare, Half, Steps
from ..widgets import T, animate, reduced_motion
from .. import mirror
from . import body, builder, builds, dream, faces, kin, looks, own, rights, tell

GAP = 14
STATES = (("walk", "Идёт", "mood:usual"), ("sit", "Стоит", "person"), ("dance", "Танцует", "music"), ("ball", "С мячом", "aim"), ("sleep", "Спит", "moon"), ("para", "Парашют", "chute"))
art.PATHS["blank"] = "M0 0"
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
        if self.forge.teaches:
            if self.forge.scene_now()[0] != self.forge.shown:
                self.forge.shown = self.forge.scene_now()[0]
                self.forge.update()

    def appear(self):
        """Свет обводит контур, детали слетаются, персонаж открывает глаза."""
        halt(self.anim)
        self.contour, self.clock = kin.edge(builds.of(self.forge.data)), 0.0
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
        if forge.hero is None and forge.step == 0 and not (forge.bad or forge.banned):
            return satellite.stage(p, box, "pet", forge.idea.text())
        self.ground(p, box)
        if forge.teaches:                                  # выбирает чат: показываем, что там делать
            veil = QPainterPath()
            veil.addRoundedRect(box, 22, 22)
            p.fillPath(veil, QColor(14, 12, 18, 120))
            return lesson.draw(p, box, *forge.scene_now())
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
        if self.birth is not None and self.birth < .42:
            satellite.caught(p, box, self.birth / .42)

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
        words = self.forge.banned or self.forge.bad or "Здесь появится твой персонаж"
        wide = min(box.width() - 40, QFontMetricsF(face(12.5, 600)).horizontalAdvance(words) + 58)
        note = QRectF(box.center().x() - wide / 2, box.bottom() - 52, wide, 36)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(20, 18, 17, 205))
        p.drawRoundedRect(note, 18, 18)
        art.sign(p, "x" if self.forge.bad or self.forge.banned else "tab:pet", QRectF(note.left() + 14, note.center().y() - 8, 16, 16), "#FFFFFF")
        text(p, QRectF(note.left() + 38, note.top(), wide - 50, 36), words, 12.5, "#FFFFFF", 600, align=LEFT, elide=True)


class Idea(Wish):
    """Поле для идеи на несколько строк; Enter по-прежнему создаёт. taken — человек взялся за текст сам."""
    taken = Signal()

    def keyPressEvent(self, event):
        self.taken.emit()
        super().keyPressEvent(event)

    def mousePressEvent(self, event):
        self.taken.emit()
        super().mousePressEvent(event)


class Forge(Steps, QWidget):
    done = Signal(str)
    left_ = Signal()
    head = 52
    TITLE, KIND = ("Кого", "создаём?"), "pet"

    def __init__(self, room):
        super().__init__(room)
        self.room, self.page = room, room.page
        self.data = self.hero = None
        self.edits, self.bad, self.faults, self.raw, self.sent, self.typing = "", "", [], "", "", None
        self.pose, self.look, self.ground, self.hot, self.fresh, self.glow, self.glow_anim, self.styles = "sit", room.kept["look"], "paper", "", False, 0.0, None, {}
        self.raw_open, self.banned = False, ""      # banned — почему такого не создаём
        self.start_steps()
        self.setMouseTracking(True)
        self.setAccessibleName("Мастерская своего персонажа")
        self.idea = Idea(self)
        self.idea.setPlaceholderText("Например: лис, который варит кофе и ворчит по утрам")
        self.idea.returnPressed.connect(self.copy_task)
        self.idea.typed.connect(self.weigh)
        self.idea.limit = 1500                              # подробное описание — точнее персонаж
        self.idea.typed.connect(self.stretch)
        self.make = Wide("Скопировать промпт", "copy", True, self.copy_task)
        self.was_solo, self.chips_at, self.title_y = False, None, 0
        self.catching, self.beacon, self.track_y = False, QRectF(), 0   # ответ пойман и вот-вот соберётся; где маяк и шаги
        self.picks = builder.Picks()                        # что выбрано наклейками и в шторке: по желанию
        self.stickers = builder.Stickers(self, self.picks)
        self.stickers.changed.connect(self.picked)
        self.prev = Bare("Назад", "back", slot=lambda: self.open_step(0), high=34)
        self.prev.setParent(self)
        self.visit = Wide("Открыть ChatGPT", "pc:out", True, lambda: self.browse(self.asked or self.ai))
        self.visit.setParent(self)
        self.dream, self.writing = dream.Dream(), None
        self.muse = Muse(self.invent)
        self.again = Half("Задание ещё раз", "copy", -1, self.copy_again)
        self.again.setParent(self)
        self.hand = Half("Вставить вручную", "code", 1, self.flip_raw)
        self.hand.setParent(self)

        self.muse.setParent(self)
        self.idea.taken.connect(lambda: self.hush())
        self.code = SmoothInput(self)
        self.code.setPlaceholderText("Вставь сюда ответ, который прислал ИИ")
        self.code.setLineWrapMode(QPlainTextEdit.WidgetWidth)
        self.paste = Wide("Вставить ответ", "paste", False, self.paste_code)
        self.wish = SmoothLine(self)
        self.wish.setPlaceholderText("Что поправить? Например: шляпу побольше")
        self.wish.returnPressed.connect(self.copy_wish)
        self.mend = Wide("Скопировать правку для ИИ", "copy", False, self.copy_wish)
        self.anew = Flat("Заменить", "paste", slot=self.start_over, high=34)
        self.faces = Marked([(k, "", "face:" + k) for k, _ in faces.KINDS], room.kept["face"], 34, 34)
        self.faces.setParent(self)
        for part, (_, words) in zip(self.faces.buttons, faces.KINDS):
            part.setToolTip(words)
            part.setAccessibleName(words)
        self.faces.changed.connect(lambda key: self.wear("face", key))
        self.builds = Marked([(k, "", "build:" + k) for k, _ in builds.NAMES], room.kept["build"], 34, 34)
        self.builds.setParent(self)
        for part, (_, words) in zip(self.builds.buttons, builds.NAMES):
            part.setToolTip(words)
            part.setAccessibleName(words)
        self.builds.changed.connect(lambda key: self.wear("build", key))
        self.back = Flat("К персонажам", "back", slot=self.left_.emit, high=38)
        self.go = Flat("Выпустить на стол", "ok", True, self.finish, 44)
        self.fix = Flat("Переделать через ИИ", "copy", slot=self.copy_fix, high=44)
        self.show_ai = Flat("Показать ИИ", "image", slot=self.copy_shot, high=44)
        self.show_ai.setToolTip("Снимок всех поз и занятий. Вставь его в тот же чат: ИИ увидит, что вышло, и сам исправит")
        self.fond = Flat("", "sun", slot=self.next_ground, high=38)
        self.scene = Scene(self)
        for item in (self.make, self.paste, self.mend, self.anew, self.back, self.go, self.fix, self.show_ai, self.fond):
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
        self.left, self.top = min(430, round(w * .38)), self.head
        halt(self.flow_anim)
        self.flow = None
        self.back.move(0, 0)
        self.right = QRectF(self.left + GAP, self.top, w - self.left - GAP, h - self.top)
        self.sync()

    def solo(self):
        """Героя ещё нет: всё по центру одной колонкой, без панелей и сцены."""
        return self.data is None and self.step < 2

    # Steps зовёт «сырым» открытое поле для ручной вставки; у персонажа raw — принятые слова
    def chat_chips(self):
        if self.solo():
            if self.step or self.chips_at is None:
                return {}
            x, y = self.chips_at
            return {name: QRectF(x + n * 128, y + 1, 124, 44) for n, (name, *_) in enumerate(CHATS)}
        return {} if self.raw_open else super().chat_chips()

    def back_spot(self):
        return QRectF() if self.solo() else super().back_spot()

    def keep_time(self):
        if not self.solo():
            return super().keep_time()
        if self.step == 1 and not self.raw_field() and not self.catching and not reduced_motion():
            if not self.clockwork.isActive():
                self.clockwork.start()                      # расходятся круги маяка
        else:
            self.clockwork.stop()

    def tock(self):
        if not self.solo():
            return super().tock()
        if self.isVisible() and not self.window().isMinimized():
            self.update(self.beacon.toAlignedRect().adjusted(-4, -4, 4, 4))

    def has_answer(self):
        return self.data is not None

    def scene_now(self):
        """На втором шаге справа показываем, что делать в чате."""
        if reduced_motion():
            return 1, .66
        n, t = divmod((time.monotonic() - self.born) / lesson.LONG, 1)
        return (1, 2)[int(n) % 2], t

    @property
    def teaches(self):
        return self.step == 1 and self.data is None and not self.bad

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

    def raw_field(self):
        return self.raw_open or bool(self.bad)

    def sync(self):
        if not hasattr(self, "right"):
            return
        solo = self.solo()
        if solo != self.was_solo:                           # вкладки и нижняя строка на этом экране не нужны
            self.was_solo = solo
            arrange = getattr(self.room.page, "arrange", None)
            if arrange:
                arrange()
        if solo:
            return self.lay_solo()
        for item in (self.stickers, self.prev, self.visit):
            item.hide()
        self.back.show()
        self.again.bare = self.hand.bare = False
        good, l, (first, chat, last) = self.data is not None, self.left, self.cards()
        fits = lambda item, box: item.geometry().top() >= box.top() + 50 and item.geometry().bottom() <= box.bottom() - 6
        put = lambda item, on, box: item.setVisible(on and fits(item, box))
        self.lay_start()
        low = round(chat.bottom()) - 18
        self.lay_answer(low)
        self.code.setGeometry(18, round(chat.top()) + 68, l - 36, max(40, low - round(chat.top()) - 172))
        for n, item in enumerate((self.again, self.hand)):
            item.setFixedWidth((l - 40) // 2)
        for item, on in ((self.paste, True), (self.again, True), (self.hand, True), (self.code, self.raw_open or bool(self.bad))):
            put(item, self.step == 1 and on, chat)
        low = round(last.bottom()) - 18
        self.anew.move(l - 18 - self.anew.width(), round(last.top()) + 62)
        self.name_mend()
        self.mend.setGeometry(18, low - 46, l - 36, 46)
        self.wish.setGeometry(18, low - 102, l - 36, 46)
        hint = "Что поправить? Например: шляпу побольше"            # подсказка целиком или короткая: в две строки она обрезалась
        fits_line = self.wish.fontMetrics().horizontalAdvance(hint) <= l - 36 - 44
        self.wish.setPlaceholderText(hint if fits_line else "Что поправить?")
        theirs = good and bool(self.data.get("free"))       # старый «как есть» или из картинки: через ИИ такое больше не переделываем
        for item, on in ((self.wish, not theirs), (self.mend, not theirs), (self.anew, True)):
            put(item, self.step == 2 and good and on, last)
        self.go.setVisible(good)
        self.go.setText("Обновить на столе" if self.edits else "Выпустить на стол")
        self.fix.setVisible(bool(self.faults or self.bad and self.raw))
        self.show_ai.setVisible(good and not theirs)
        x = round(self.right.right()) - 18
        for item in (self.go, self.fix, self.show_ai):
            if not item.isHidden():
                x -= item.width()
                item.move(x, self.height() - 60)
                x -= 8
        self.words_room = x
        chips = self.chips()
        low = min((b.top() for b in chips.values()), default=self.right.bottom() - 98) - 12
        self.scene.setGeometry(round(self.right.left()) + 10, self.top + 10, round(self.right.width()) - 20, max(120, round(low) - self.top - 10))
        self.fond.move(self.scene.x() + 12, self.scene.y() + 12)
        self.scene.setVisible(True)
        self.fond.setVisible(self.data is not None)
        right = self.scene.x() + self.scene.width() - 12
        for item, name in ((self.faces, "face"), (self.builds, "build")):       # в углу предпросмотра: видно сразу, что изменилось
            item.setVisible(good and not self.data.get("free"))
            item.move(right - item.width(), self.scene.y() + 12)
            item.raise_()
            right -= item.width() + 8
            if item.key() != self.room.kept[name]:
                item.select(self.room.kept[name])
        self.keep_time()
        self.update()
        self.scene.update()

    # --- чистый экран: одна колонка ---
    def lay_solo(self):
        w, h = self.width(), self.height()
        wide = min(540, w - 32)
        x0, mid = (w - wide) // 2, w // 2
        first = self.step == 0
        for item in (self.scene, self.fond, self.faces, self.builds, self.wish, self.mend, self.anew, self.go, self.show_ai):
            item.hide()
        for item in (self.idea, self.make, self.muse, self.stickers, self.ready):
            item.setVisible(first)
        raw = not first and self.raw_field()
        wait = not first and not self.catching                  # поймали: кнопки больше не нужны
        self.back.setVisible(first)                             # на втором экране слева «Назад»
        self.prev.setVisible(not first)
        for item in (self.paste, self.hand):
            item.setVisible(wait)
        self.again.setVisible(wait and bool(self.sent))
        self.visit.setVisible(wait and not raw and bool(self.sent))
        self.fix.setVisible(wait and bool(self.bad and self.raw))
        self.code.setVisible(raw and wait)
        if first:
            self.idea.setViewportMargins(0, 0, 52, 0)
            tall = self.field_tall(h - 340)
            top = max(4, (h - (66 + tall + 28 + builder.STUCK + 10 + 46 + 10 + 34)) // 2)
            self.title_y = top
            self.idea.setGeometry(x0, top + 66, wide, tall)
            self.muse.setText("")
            self.muse.setFixedSize(40, 40)
            self.muse.move(x0 + wide - 47, top + 66 + tall - 47)
            self.muse.raise_()
            y = top + 66 + tall + 28
            self.stickers.setGeometry(x0, y, wide, builder.STUCK)
            y += builder.STUCK + 10
            need = round(QFontMetricsF(face(13.5, 700)).horizontalAdvance(self.make.text())) + 86
            row = 252 + 12 + need
            self.chips_at = mid - row // 2, y
            self.make.setGeometry(mid - row // 2 + 264, y, need, 46)
            y += 56
            self.ready.move(mid - self.ready.width() // 2, y)
        else:
            self.lay_wait(raw)
        self.keep_time()
        self.update()

    def lay_wait(self, raw):
        """Второй экран: маяк, что происходит, шаги и две кнопки. Для ручной вставки вместо маяка поле."""
        w, h = self.width(), self.height()
        wide, mid = min(540, w - 32), w // 2
        self.prev.move(0, 2)
        round_ = 0 if raw else max(64, min(128, h - 300))
        deep = max(60, min(200, h - 230)) if raw else 0
        block = (deep if raw else round_ + 14) + 58 + (16 if raw else 68) + 46 + 10 + 34
        top = max(40, (h - block) // 2)
        self.beacon = QRectF(mid - round_ / 2, top, round_, round_)
        self.title_y = top + (round_ + 14 if not raw else 0)
        y = self.title_y + 58
        if raw:
            self.code.setGeometry(mid - wide // 2, y + 10, wide, deep)
            y += deep + 22
        else:
            self.track_y = y + 18
            y += 68
        self.visit.usual = f"Открыть {self.asked or self.ai}", "pc:out"
        self.visit.say(*self.visit.usual)
        self.visit.main = not self.fresh                        # ответ уже в буфере: главной становится «Вставить»
        main = [item for item in (self.visit, self.paste, self.fix) if not item.isHidden()]
        letters = QFontMetricsF(face(13.5, 700))
        for item in (self.visit, self.paste):
            item.setFixedSize(round(letters.horizontalAdvance(item.text())) + 74, 44)
        x = mid - (sum(item.width() for item in main) + 10 * (len(main) - 1)) // 2
        for item in main:
            item.move(x, y)
            x += item.width() + 10
        y += 54
        links = [item for item in (self.again, self.hand) if not item.isHidden()]
        for item in links:
            item.bare = True
            item.setFixedWidth(item.needs(item.text()))
        x = mid - (sum(item.width() for item in links) + 8 * (len(links) - 1)) // 2
        for item in links:
            item.move(x, y)
            x += item.width() + 8

    def paint_wait(self, p):
        wide, y, who = self.width(), self.title_y, self.asked or self.ai
        done, raw = self.catching, self.raw_field()
        if done or not raw:
            self.paint_beacon(p, done)
        if done:
            first, second, line = "Поймал!", "Собираю героя", "Через секунду он выйдет на сцену."
        elif self.bad:
            first, second, line = "Не получилось", "прочитать", self.bad
        elif raw:
            first, second, line = "Вставь ответ", "вручную", "Весь ответ ИИ целиком, вместе с кодом."
        elif self.sent:
            first, second = "Жду ответ из", who
            line = "Скопируй ответ целиком и вернись сюда: заберу сам." if sys.platform == "darwin" else "Как только скопируешь ответ, заберу его сам."
        else:
            first, second, line = "Жду", "ответ ИИ", "Скопируй ответ целиком, и я его заберу."
        metrics = QFontMetricsF(face(26, 800, True))
        a, b = metrics.horizontalAdvance(first + " "), metrics.horizontalAdvance(second)
        x = (wide - a - b) / 2
        text(p, QRectF(x, y, a + 6, 34), first, 26, T["fg"], 800, True, LEFT)
        text(p, QRectF(x + a, y, b + 12, 34), second, 26, T["ac"], 800, True, LEFT)
        text(p, QRectF(16, y + 36, wide - 32, 20), line, 13, T["mu"], 500, elide=True)
        if done or not raw:
            self.paint_track(p, done)

    def paint_beacon(self, p, done):
        c, r = self.beacon.center(), self.beacon.width() / 2
        if not r:
            return
        tone = QColor(T["ok" if done else "ac"])
        if not done:
            p.setBrush(Qt.NoBrush)
            for n in range(3):                                  # круги расходятся по очереди
                v = .45 if reduced_motion() else ((time.monotonic() - self.born) / 2.4 + n / 3) % 1
                ring = QColor(tone)
                ring.setAlphaF(.75 * (1 - v))
                p.setPen(QPen(ring, 1.5))
                k = r * (.45 + .55 * v)
                p.drawEllipse(c, k, k)
        p.setPen(Qt.NoPen)
        p.setBrush(tone)
        core = r * .47
        p.drawEllipse(c, core, core)
        art.sign(p, "ok" if done else "paste", QRectF(c.x() - core * .48, c.y() - core * .48, core * .96, core * .96), T["on"], 2.1)

    def paint_track(self, p, done):
        """Три шага: что уже сделано, чего ждём и что будет."""
        names = ["Задание скопировано" if self.sent else "Задание у ИИ", "Ответ из чата", "Твой герой"]
        now = 2 if done else 1
        metrics = QFontMetricsF(face(12.5, 600))
        widths = [32 + metrics.horizontalAdvance(n) for n in names]
        bar = max(14.0, min(44.0, (self.width() - 24 - sum(widths)) / 2 - 20))
        x, y = (self.width() - sum(widths) - 2 * (bar + 20)) / 2, self.track_y
        soft = QColor(T["ok"])
        soft.setAlphaF(.2)
        halo = QColor(T["ac"])
        halo.setAlphaF(.2)
        for n, name in enumerate(names):
            p.setPen(Qt.NoPen)
            if n:
                p.setBrush(QColor(T["ok"]) if n <= now else cool())
                p.drawRoundedRect(QRectF(x + 10, y - 1.5, bar, 3), 1.5, 1.5)
                x += bar + 20
            dot = QRectF(x, y - 12, 24, 24)
            passed, here = n < now, n == now
            if here:
                p.setBrush(halo)
                p.drawEllipse(dot.adjusted(-5, -5, 5, 5))
            p.setBrush(QColor(T["ac"]) if here else soft if passed else cool())
            p.drawEllipse(dot)
            if passed:
                art.sign(p, "ok", dot.adjusted(6, 6, -6, -6), T["ok"], 2.4)
            else:
                text(p, dot, str(n + 1), 11.5, T["on"] if here else T["mu"], 800)
            text(p, QRectF(x + 32, y - 11, widths[n] - 26, 22), name, 12.5, T["fg" if here else "mu"], 600, align=LEFT)
            x += widths[n]

    def paint_solo(self, p):
        wide, y = self.width(), self.title_y
        if self.step == 0:
            first, second = self.TITLE
            metrics = QFontMetricsF(face(30, 800, True))
            a, b = metrics.horizontalAdvance(first + " "), metrics.horizontalAdvance(second)
            x = (wide - a - b) / 2
            text(p, QRectF(x, y, a + 6, 40), first, 30, T["fg"], 800, True, LEFT)
            text(p, QRectF(x + a, y, b + 12, 40), second, 30, T["ac"], 800, True, LEFT)
            text(p, QRectF(0, y + 40, wide, 20), "Можно копировать хоть сейчас." if self.lucky() else "Напиши пару слов, этого хватит.", 13, T["mu"], 500)
            lucky = self.lucky()
            text(p, QRectF(0, self.stickers.y() - 24, wide, 20), lucky or "или приклей идею", 12.5 if lucky else 12, T["ac" if lucky else "mu"], 600 if lucky else 500, elide=True)
            return self.chips_painted(p)
        self.paint_wait(p)

    def picked(self):
        """Наклейку приклеили или сняли: кнопка просыпается."""
        self.weigh()
        self.sync()

    def lucky(self):
        """Строка под полем: выбрана только наклейка, так что герой выйдет случайным."""
        if not self.picks.kind or self.idea.text().strip():
            return ""
        said, mine = builder.LUCKY[self.picks.kind]
        return f"{said}. Напиши пару слов, чтобы задать {mine}"

    def words(self):
        """Что уйдёт в задание: своими словами и всё выбранное."""
        own_words, chosen = self.idea.text().strip(), self.picks.describe()
        if own_words and chosen and own_words[-1] not in ".!?…":
            own_words += "."
        lucky = "Кто именно это будет, придумай сам и каждый раз по-новому." if self.lucky() else ""
        return " ".join(filter(None, (own_words, chosen, lucky)))[:1800]

    # --- мышь ---
    def where(self, at):
        if self.step and self.back_spot().contains(at):
            return self.back_to()
        for tag, boxes in (("c", self.chat_chips()), ("s", self.chips()), ("l", self.styles if self.data and self.step == 2 else {})):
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
        if key[:1] == "s":
            self.pose, self.scene.clock = key[1:], 0.0
        elif key[:1] == "l":
            self.look = key[1:]
        elif key[:1] == "c":
            self.open_chat(key[1:])
        elif key[:1] == "g":
            self.open_step(int(key[1:]))
        self.update()

    def wear(self, name, key):
        """Лицо и телосложение выбирают прямо здесь: они же будут и на столе."""
        if key != self.room.kept[name]:
            self.room.desk.pet_set(**{name: key})
        self.update()
        self.scene.update()

    def next_ground(self, stay=False):
        names = [k for k, _ in GROUNDS]
        if not stay:
            self.ground = names[(names.index(self.ground) + 1) % 3]
        self.fond.icon_name = {"paper": "image", "light": "sun", "dark": "moon"}[self.ground]
        self.fond.setToolTip(dict(GROUNDS)[self.ground])
        self.fond.setAccessibleName(dict(GROUNDS)[self.ground])
        self.fond.update()
        self.scene.update()

    # --- придумать ---
    def invent(self):
        """Новая идея пишется в поле буква за буквой, прежняя уже не нужна."""
        words = self.dream.next()
        self.muse.roll()
        self.hush()
        if reduced_motion() or not self.isVisible():
            return self.idea.setText(words)
        self.writing = words
        self.typing = animate(self, 0.0, 1.0, 260 + 9 * len(words), self.write, QEasingCurve.InOutSine, self.hush)

    def write(self, value):
        if self.writing:
            self.idea.setText(self.writing[:max(1, round(len(self.writing) * value))])

    def hush(self):
        """Дописать сразу: ждать букв никто не обязан."""
        words, self.writing = self.writing, None
        halt(self.typing)
        if words and self.idea.text() != words:
            self.idea.setText(words)

    # --- задание и ответ ---
    def weigh(self, *_):
        self.banned = rights.words(self.idea.text())
        good = not self.banned and (len(re.findall(r"\w{2,}", self.idea.text())) >= 2 or bool(self.picks.describe()))
        self.make.allow(good)
        self.make.say("Такого не делаем" if self.banned else "Скопировать промпт", "x" if self.banned else "copy")
        self.make.setToolTip(self.banned or ("" if good else "Напиши пару слов или приклей наклейку"))
        if hasattr(self, "scene"):
            self.scene.update()
        self.update()                                       # строка под полем зависит от того, есть ли свои слова

    def send(self, words):
        self.sent = words
        QGuiApplication.clipboard().setText(words)

    def have_code(self):
        """Ответ получен заранее: берём из буфера, а если там другое — открываем пустое поле."""
        self.hush()
        self.edits, self.asked, self.bad, words = "", "", "", QGuiApplication.clipboard().text()
        self.open_step(1)
        if own.looks_like(words) and not tell.ours(words):
            return self.paste_code()
        if not self.raw_open:
            self.flip_raw()
        self.code.clear()
        self.code.setFocus()

    def copy_task(self):
        self.hush()
        if not self.make.isEnabled():
            return self.idea.setFocus()
        self.edits, self.raw_open, self.bad = "", False, ""
        self.send(self.task())
        self.open_step(1)
        self.show_chat(self.ai)

    def task(self):
        return tell.rules(self.words())

    def copy_again(self):
        self.send(self.task())
        self.again.setText("Скопировано")
        QTimer.singleShot(1800, self.again, lambda: (self.again.setText("Задание ещё раз"), self.sync()))
        self.sync()

    def flip_raw(self):
        self.raw_open = not self.raw_open
        self.hand.setText("Как было" if self.raw_open else "Вставить вручную")
        self.hand.icon_name = "undo" if self.raw_open else "code"
        self.sync()

    def copy_wish(self):
        if rights.found(self.wish.text()):
            return self.mend.tell("Чужих персонажей не делаем", "x")
        if not self.wish.text().strip():
            self.wish.setFocus()
            return self.mend.tell("Сначала напиши, что поправить", "text")
        self.carry(tell.tweak(self.data, self.wish.text()))
        self.mend.tell("Скопировано: вставь в чат, ответ подхвачу")

    def copy_fix(self):
        self.carry(tell.mend(tell.pack(self.data) if self.data else self.raw, self.bad or ", ".join(self.faults)))
        self.fix.setText("Скопировано")
        self.fix.icon_name = "ok"
        QTimer.singleShot(2600, self.fix, lambda: (self.fix.setText("Переделать через ИИ"), setattr(self.fix, "icon_name", "copy"), self.sync()))
        self.sync()

    def shot(self, pose, t, ground, k=2.4):
        """Один кадр для снимка: персонаж на светлом или тёмном столе."""
        image = QImage(230, 230, QImage.Format_RGB32)
        image.fill(QColor(ground))
        p = QPainter(image)
        p.translate(115, 196)
        p.scale(k, k)
        self.someone(p, t, pose, "flat", k)
        p.end()
        return image

    def portrait(self):
        """Лист для ИИ: позы на двух фонах и каждое занятие в трёх мгновениях."""
        light, dark, acts = "#F1ECE4", "#1B1A20", self.data["acts"]
        rows = [[(name, self.shot(key, 2.0, light if n % 2 == 0 else dark, 1.6 if key == "para" else 2.4)) for n, (name, key) in enumerate((("standing", "sit"), ("standing, dark", "sit"), ("walking", "walk"), ("sleeping", "sleep"), ("dancing", "dance"), ("parachute", "para")))]]
        cells = [(f"{act['name']} {n + 1}/3", self.shot(f"own{i}", act["loop"] * at, light, 1.75)) for i, act in enumerate(acts) for n, at in enumerate((.18, .5, .8))]
        return mirror.sheet(tell.LOOK, rows + [cells[i:i + 6] for i in range(0, len(cells), 6)])

    def copy_shot(self):
        """ИИ рисует вслепую: показываем ему, что вышло."""
        self.sent, self.waiting = "", True
        worn = faces.chosen, builds.chosen                     # ИИ должен видеть то, что нарисовал сам, без выбранных лица и сложения
        faces.use("usual")
        builds.use("puffy")
        try:
            QGuiApplication.clipboard().setImage(self.portrait())
        finally:
            faces.use(worn[0])
            builds.use(worn[1])
        if self.asked:
            self.open_step(1)
            self.show_chat(self.asked)
        self.show_ai.setText("Снимок скопирован")
        self.show_ai.icon_name = "ok"
        QTimer.singleShot(2600, self.show_ai, lambda: (self.show_ai.setText("Показать ИИ"), setattr(self.show_ai, "icon_name", "image"), self.sync()))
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
            if self.solo():
                self.sync()                                 # у кнопки другие слова, а значит, и ширина
            if good and self.isVisible() and (self.step == 1 and self.data is None or self.waiting):      # ждали именно его: подхватываем сами
                self.paste.say("Поймал ответ", "ok")
                self.catching = True
                QTimer.singleShot(650, self, self.catch)
                self.sync()

    def catch(self):
        self.catching = False
        if self.fresh and (self.step == 1 and self.data is None or self.waiting):
            self.waiting = False
            self.paste_code()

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
        self.raw_open = True
        self.open_step(1)
        self.show_chat(self.asked or self.ai)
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
            data = own.read(words)
            self.open(data)
            self.raw_open = False
            self.open_step(2)
        except kin.Bad as error:
            self.bad = str(error)
            self.open_step(1)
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
        self.open_step(2)

    def clean(self):
        """Начать с чистого листа."""
        self.edits = ""
        self.writing = None
        self.picks.clear()
        self.sent, self.catching = "", False
        self.idea.setText("")
        self.wish.setText("")
        self.code.clear()
        self.data = self.hero = None
        self.bad, self.faults, self.raw, self.asked, self.waiting, self.raw_open = "", [], "", "", False, False
        self.open_step(0)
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
        if self.solo():
            return self.paint_solo(p)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(self.right, 26, 26)
        for n, box in enumerate(self.cards()):
            self.frame_card(p, n, box)
            if n != self.step or box.height() < 120:
                continue
            p.save()
            p.setClipRect(box.adjusted(0, 56, 0, -8), Qt.IntersectClip)
            if n == 2 and self.data:
                self.receipt(p, box.top() + 50)
            p.restore()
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
        """Карточка: стили разом, щёлкни любой."""
        text(p, QRectF(20, top + 12, self.left - 60 - self.anew.width(), 34), "Стиль", 13, T["mu"], 600, align=LEFT)
        area = QRectF(18, top + 56, self.left - 36, self.wish.y() - 12 - top - 56)
        if area.height() < 56:
            return
        if self.data.get("free"):
            self.styles.clear()
            text(p, QRectF(area.left(), area.top(), area.width(), 20), "Обведено с картинки" if self.data.get("traced") else "Нарисовано ИИ как есть", 13, T["fg"], 700, align=LEFT)
            return text(p, QRectF(area.left(), area.top() + 22, area.width(), 18), "Стиль, лицо и сложение не меняются", 12, T["mu"], 500, align=LEFT, elide=True)
        across, gap = 3, 10.0                       # по три в ряд: крупные, чтобы разглядеть
        lines = math.ceil(len(looks.LOOKS) / across)
        wide = (area.width() - gap * (across - 1)) / across
        high = min(wide * 1.12, (area.height() - gap * (lines - 1)) / lines)
        self.styles.clear()
        for n, (key, name) in enumerate(looks.LOOKS):
            box = QRectF(area.left() + n % across * (wide + gap), area.top() + n // across * (high + gap), wide, high)
            self.styles[key] = box
            on = key == self.look
            p.setBrush(cool())
            p.setPen(QPen(QColor(T["ac"]), 2) if on else Qt.NoPen)
            p.drawRoundedRect(box.adjusted(1, 1, -1, -1), 20, 20)
            named = high >= 66
            room = high - (26 if named else 6)
            p.save()
            k = min(wide / max(78, kin.bounds(builds.of(self.data)).height() * 1.24), room / max(62, kin.bounds(builds.of(self.data)).height() * 1.12))
            p.translate(box.center().x(), box.top() + 3 + room * .9)
            p.scale(k, k)
            self.someone(p, 2.0, "sit", key, k * self.devicePixelRatioF())
            p.restore()
            if named:
                text(p, QRectF(box.left(), box.bottom() - 24, box.width(), 18), name, 12.5, T["fg" if on else "mu"], 700 if on else 600, elide=True)

