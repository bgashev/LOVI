"""HotKey: большое окно инструмента. Полотно «Нити», рядом раздел «Мои клавиши», внизу строка «опиши словами»."""
import threading

from PySide6.QtCore import QPoint, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QCursor, QPen
from PySide6.QtWidgets import QLineEdit

from .. import alone, haze, voiceparts
from ..llm.edges import Edges
from ..sidegrip import SideGrip
from ..studio import TOP, FullPage, menu, text
from ..toolparts import painter
from ..voiceparts import header, place_header
from ..widgets import T
from . import art, ready, service, share, steps as nodes, system, words
from .board import Board
from .keyboard import Keyboard
from .panel import Flat, Flip, Fresh, Panel, Shelf, Store, scroller
from .shortpage import Shorts

SIDE, LIST, INFO = 22, 262, 276
AIR, BAR = 9, 7                 # воздух между плитками и ползунком; сам ползунок


class HotKeyPage(FullPage):
    key, title, empty = "hotkey", "HotKey", ""
    want, least = (1240, 780), (1020, 660)
    thought = Signal(object, str)

    def __init__(self, box):
        super().__init__(box)
        self.consent.hide()
        self.service = service.shared(box.host)
        self.now, self.where, self.busy, self.stop = None, "threads", False, threading.Event()
        self.shelf = Shelf(self.service)
        self.list = scroller(self.shelf, self)
        self.list.viewport().setGraphicsEffect(Edges(self.list, 54))         # края списка тают, а не режут плитку
        self.grip = SideGrip(self, LIST, lambda: (236, min(440, self.width() - 2 * SIDE - SideGrip.WIDE - AIR - BAR - INFO - 14 - 400)))
        self.grip.value = int(box.host.settings.get("hotkey_list", LIST) or LIST)
        self.grip.moved.connect(lambda _: self.arrange())
        self.grip.settled.connect(lambda wide: box.host.set_option("hotkey_list", wide))
        self.board = Board(self.service, self)
        self.keyboard = Keyboard(self.service, self)
        self.panel = Panel(self.service, self)
        self.shorts = Shorts(self.service, self)
        self.store = Store(self.board)
        self.back_btn.clicked.disconnect()                # стрелка в шапке тоже сначала закрывает витрину, а потом уже инструмент
        self.back_btn.clicked.connect(lambda _=False: self.store.hide() if self.store.isVisible() else self.box.back())
        self.together = share.wake(self.service)
        self.tabs = voiceparts.Marked((("threads", "Нити", "threads"), ("keyboard", "Мои клавиши", "key"), ("shorts", "Сокращения", "short")), "threads", 124)
        self.tabs.setParent(self)
        self.tabs.changed.connect(self.turn)
        self.alone = alone.Chip(self, "hotkey")
        self.new = Fresh("Новый сценарий", "plus", self.fresh, 42)
        self.try_ = Flat("Проба", "play", True, self.trial, 42)
        self.undo_ = Flat("Вернуть", "undo", slot=self.take_back, high=42)
        self.everywhere = Flip("На всех компьютерах", self.together.on, self.spread)
        self.everywhere.setToolTip("Сценарии и сокращения появятся на каждом твоём компьютере, где ты вошёл в LOVI ID и включил это.\nWindows и Mac поймут друг друга. Не держи в сокращениях пароли.")
        for item in (self.new, self.try_, self.undo_, self.everywhere):
            item.setParent(self)
        self.ask = QLineEdit(self)
        self.ask.setPlaceholderText("Опиши словами: «скачай песню и сделай минус по Ctrl+Alt+M»")
        self.ask.returnPressed.connect(self.describe)
        self.send = Flat("", "up", True, self.describe, 38)
        self.send.setParent(self)
        self.shelf.chosen.connect(self.open)
        self.shelf.taken.connect(self.adopt)
        self.shelf.flipped.connect(self.flip)
        self.shelf.dropped.connect(self.drop_one)
        self.board.chosen.connect(self.pick)
        self.board.moved.connect(self.swap_steps)
        self.board.placed.connect(self.keep)
        self.board.remove.connect(self.remove)
        self.board.add.connect(self.open_store)
        self.store.chosen.connect(self.append)
        self.panel.edited.connect(self.keep)
        self.panel.act.connect(self.scenario_act)
        self.keyboard.open.connect(lambda name: (self.tabs.select("threads"), self.turn("threads"), self.open(name)))
        self.keyboard.free.connect(self.on_key)
        self.service.began.connect(lambda *_: self.sync())
        self.service.ended.connect(self.told)
        self.thought.connect(self.made)
        self.together.turned.connect(self.arrived)
        self.service.changed.connect(self.sync_undo)
        self.note = ""
        first = self.service.all[0]["id"] if self.service.all else None
        self.open(first)
        self.dress()

    # --- разметка ---
    def arrange(self):
        if not hasattr(self, "send"):
            return
        place_header(self, TOP, SIDE)
        alone.place(self)
        w, h = self.width(), self.height()
        top, low = TOP + 58, h - 84
        self.tabs.move((w - self.tabs.width()) // 2, TOP + 1)
        self.new.move(SIDE, top)
        wide_ = self.grip.fit(self.grip.value)
        edge = SIDE + wide_ + AIR + BAR
        self.list.setGeometry(SIDE, top + 54, wide_ + AIR + BAR, low - top - 54)
        self.shelf.setFixedWidth(wide_)
        self.grip.setGeometry(edge, top, SideGrip.WIDE, low - top)
        edge += SideGrip.WIDE
        shown = self.now is not None
        self.board.setGeometry(edge, top, w - SIDE - edge - (INFO + 14 if shown else 0), low - top)
        self.store.setGeometry(self.board.rect())
        self.panel.setGeometry(w - SIDE - INFO, top, INFO, low - top)
        self.keyboard.setGeometry(SIDE, top, w - 2 * SIDE, low - top)
        self.shorts.setGeometry(SIDE, top, w - 2 * SIDE, low - top)
        self.everywhere.setGeometry(SIDE + 6, h - 60, wide_ - 6, 34)
        left = edge                     # строка просьбы стоит под полотном, справа от неё «Вернуть» и «Проба»
        right = w - SIDE - self.try_.width() - 8 - self.undo_.width() - 16
        wide = min(620, right - left)
        self.field = QRectF(left + (right - left - wide) / 2, h - 68, wide, 50)
        self.ask.setGeometry(round(self.field.left()) + 48, h - 68, wide - 48 - 54, 50)
        self.send.move(round(self.field.right()) - 44, h - 62)
        self.try_.move(w - SIDE - self.try_.width(), h - 64)
        self.undo_.move(w - SIDE - self.undo_.width() - (self.try_.width() + 8 if self.try_.isVisibleTo(self) else 0), h - 64)

    def dress(self):
        self.ask.setStyleSheet(f"background: transparent; border: 0; color: {T['fg']}; font-size: 14px; padding: 0;")

    def retheme(self):
        super().retheme()
        self.dress()
        self.shorts.dress()
        self.panel.show_what(self.now, self.panel.what if self.now else None)

    def paintEvent(self, _):
        p = painter(self)
        header(p, self.title, self.status(), TOP, SIDE, max(120, self.tabs.x() - SIDE - 70))
        if hasattr(self, "field") and self.where != "shorts":
            p.setPen(QPen(QColor(T["line"]), 1.2))
            p.setBrush(QColor(T["card"]))
            p.drawRoundedRect(self.field, 25, 25)
            art.sign(p, "ai", QRectF(self.field.left() + 17, self.field.center().y() - 10, 20, 20), T["ac"])

    def status(self):
        if self.note:
            return self.note
        on = sum(one["on"] for one in self.service.all)
        if self.where == "shorts":
            return "Пишешь коротко, вставляется целиком" if self.service.live_short() else "Клавиатуру сейчас никто не слушает"
        return f"Включено сценариев: {on}" if on else "Одно нажатие, цепочка дел"

    def refresh(self):
        super().refresh()
        self.together.glance()
        self.sync()

    def sync(self):
        threads = self.where == "threads"
        for item in (self.list, self.board, self.new, self.grip):
            item.setVisible(threads)
        self.panel.setVisible(threads and self.now is not None)
        self.keyboard.setVisible(self.where == "keyboard")
        self.shorts.setVisible(self.where == "shorts")
        for item in (self.ask, self.send):
            item.setVisible(self.where != "shorts")
        self.sync_undo()
        running = self.now is not None and self.now["id"] in self.service.running
        self.try_.setVisible(threads and self.now is not None)
        self.try_.icon_name = "stop" if running else "play"
        self.try_.setText("Стоп" if running else "Проба")
        self.try_.setEnabled(bool(self.now and self.now["steps"]))
        self.arrange()
        self.update()

    def sync_undo(self):
        run = self.service.journal.last()
        self.undo_.setVisible(run is not None and self.where != "shorts")
        self.undo_.setToolTip(f"Вернуть, что сделал «{run['name']}»" if run else "")

    def take_back(self):
        self.note = self.service.undo_last()
        self.sync()

    # --- общий набор ---
    def spread(self, on):
        if on == self.together.on:
            return
        if not self.together.turn(on):
            self.note = "Сначала войди в LOVI ID в настройках"
            self.everywhere.setChecked(False)
            self.update()

    def arrived(self):
        """Набор обновился: переоткрыть то, что на экране, если сценарий на месте."""
        self.everywhere.setChecked(self.together.on)
        if self.together.line:
            self.note = self.together.line
        name = self.now and self.now["id"]
        fresh = self.service.find(name) if name else None
        if fresh is None or fresh is not self.now and fresh != self.now:
            focus = self.focusWidget()
            if not (isinstance(focus, QLineEdit) and focus is not self.ask):
                self.open(fresh["id"] if fresh else self.service.all[0]["id"] if self.service.all else None)
        self.sync()

    def turn(self, where):
        if where != self.where:
            voiceparts.melt(self, TOP + 50)
        self.where = where
        self.store.hide()
        self.sync()

    # --- сценарии ---
    def open(self, name):
        self.now = self.service.find(name) if name else None
        self.shelf.now = name
        self.shelf.update()
        self.board.show_one(self.now)
        self.panel.show_what(self.now, None)
        self.note = ""
        self.store.hide()
        self.sync()

    def add_one(self, one):
        """Новый сценарий в списке. Занятое сочетание не перехватываем: оставляем пустым."""
        combo = one["when"].get("combo")
        if combo and combo == ready.spoken(self.service.host.settings) or combo and any(o["when"].get("combo") == combo and o["id"] != one["id"] for o in self.service.all):
            one["when"] = ready.by_keys("")
        one = self.service.put(one)
        self.turn("threads")
        self.tabs.select("threads")
        self.open(one["id"])
        when = one["when"]
        if one["steps"] and (when["kind"] == "keys" and not when["combo"] or when["kind"] == "app" and not when["app"]):
            self.pick(-1)
        return one

    def adopt(self, key):
        if key.startswith("cloud:"):
            self.together.bring(key[6:])
            return self.open(key[6:])
        self.add_one(ready.template(key))

    def fresh(self):
        self.add_one(ready.blank())
        self.store.open()

    def on_key(self, combo):
        one = ready.blank()
        one["when"] = {"kind": "keys", "combo": combo}
        self.add_one(one)
        self.store.open()

    def flip(self, name):
        one = self.service.find(name)
        one["on"] = not one["on"]
        self.service.put(one)
        if self.now and self.now["id"] == name:
            self.open(name)
            self.panel.on_flip.glide(float(not one["on"]))      # панель собрана заново: тумблер в ней тоже доезжает

    def keep(self):
        if self.now is None:
            return
        saved = self.service.put(self.now)
        self.now.clear()
        self.now.update(saved)
        self.service.all[self.service.all.index(saved)] = self.now       # панель и полотно держат этот самый словарь
        if self.panel.what is not None and self.panel.what >= 0:
            self.rebind()
        self.board.update()
        self.sync()

    def rebind(self):
        """После сохранения шаги — новые словари: панель должна править их, а не старые копии."""
        focus = self.focusWidget()
        if isinstance(focus, QLineEdit) and focus is not self.ask or type(focus).__name__ == "QPlainTextEdit":
            self.panel.one = self.now
            return                      # человек печатает: поле не трогаем, пересоберём, когда уйдёт
        self.panel.show_what(self.now, self.panel.what)

    def pick(self, what):
        self.board.pick = what
        self.panel.show_what(self.now, what)
        self.board.wake()

    def move_step(self, was, to):
        steps = self.now["steps"]
        steps.insert(to, steps.pop(was))
        self.board.pick = to
        self.panel.show_what(self.now, to)
        self.panel.later.start()

    def swap_steps(self, one, two):
        """Плашку бросили на другую: шаги меняются местами."""
        steps = self.now["steps"]
        steps[one], steps[two] = steps[two], steps[one]
        self.board.pick = two
        self.panel.show_what(self.now, two)
        self.panel.later.start()

    def remove(self, number):
        self.now["steps"].pop(number)
        self.board.close_up(number + 1)
        self.board.pick = None
        self.panel.show_what(self.now, None)
        self.keep()
        self.board.wake()

    def open_store(self, place):
        """Плюс у плашки: новый шаг встанет именно там."""
        self.place = place
        self.store.open(not place)

    def append(self, key):
        if self.now is None or len(self.now["steps"]) >= 20:
            return
        first = not self.now["steps"] and self.now["name"] == "Мой сценарий"
        steps, place = self.now["steps"], getattr(self, "place", None)
        place = len(steps) if place is None or place > len(steps) else place
        steps.insert(place, nodes.STEPS[key].start())
        self.place = None
        self.board.make_room(place + 1)
        if first:
            self.now["name"], self.now["icon"] = nodes.STEPS[key].title, nodes.STEPS[key].icon
        self.keep()
        self.pick(place)
        if place == len(steps) - 1:
            self.board.scroll = max(0, self.board.tall() - self.board.height())

    def scenario_act(self, what):
        if what in ("here", "cloud"):
            name = self.now["id"]
            if not self.together.place(name, what == "cloud"):
                self.note = "Облако заработает после входа в LOVI ID"
            else:
                self.note = "Останется только на этом компьютере" if what == "here" else "Появится на остальных компьютерах"
            note = self.note
            self.everywhere.setChecked(self.together.on)
            self.open(name)
            self.note = note
            return self.update()
        if what in ("wake", "sleep"):                  # «Вернуть после игры»: дописать в конец ожидание и возврат или убрать их
            steps = [s for s in self.now["steps"] if s["do"] != "reopen" and not (s["do"] == "waitapp" and s.get("what") == "close" and not s.get("app"))]
            if what == "wake":
                steps += [{**ready.nodes.STEPS["waitapp"].start(), "what": "close"}, ready.nodes.STEPS["reopen"].start()]
            self.now["steps"][:] = steps
            return self.keep()
        if what == "drop":
            return self.drop_one(self.now["id"])
        twin = ready.tidy({**self.now, "id": "", "from": "", "name": self.now["name"][:52] + " копия", "when": ready.by_keys("")})
        self.add_one(twin)

    def drop_one(self, name):
        """Удалить сценарий; открытый на полотне меняем, только если удалили его."""
        one = self.service.find(name)
        if one is None:
            return
        same = self.now is not None and self.now["id"] == name
        after = lambda: self.open(self.service.all[0]["id"] if self.service.all else None) if same else self.sync()
        def melt(act):
            box = next((self.shelf.place(b) for kind, key, b, _ in self.shelf.rows if kind == "mine" and key == name), None)
            act() if box is None else haze.remove(self.shelf, box, act)
        if self.together.on and not one["local"] and len(self.together.devices()) > 1:
            self.choice = menu(self, [("Убрать только отсюда", lambda: melt(lambda: (self.together.hide(name), self.shelf.refresh(), after())), lambda p, box, ink: art.sign(p, "pc", box, ink)),
                                      ("Удалить на всех компьютерах", lambda: melt(lambda: (self.service.drop(name), after())), lambda p, box, ink: art.sign(p, "bin", box, ink))])
            return self.choice.popup(QCursor.pos())
        melt(lambda: (self.service.drop(name), after()))

    # --- проба ---
    def trial(self):
        if self.now["id"] in self.service.running:
            return self.service.halt(self.now["id"])
        needs = {"accent", "take", "look", "change", "swap", "wrap", "count", "percent", "collect", "measure", "picked", "place", "pin", "plain", "type", "invent"}
        if any(one["do"] in needs for one in self.now["steps"]) and system.WINDOWS:       # шагам нужно чужое окно
            self.note = "Перейди в нужную программу, выдели текст или файлы. Запущу через 4 секунды"
            self.update()
            one = self.now
            from PySide6.QtCore import QTimer
            return QTimer.singleShot(4000, self, lambda: self.service.go(one))
        self.service.go(self.now)

    def told(self, name, line, good):
        if self.now and name == self.now["id"]:
            self.note = "" if good else f"Не вышло: {line}"
        self.sync()

    # --- словами ---
    def describe(self, words_=None):
        asked = (words_ or self.ask.text()).strip()
        if not asked or self.busy:
            return
        found = words.build(asked)
        if found:
            self.ask.clear()
            self.add_one(found)
            self.note = "Собрал. Проверь узлы и нажми «Проба»"
            return self.update()
        self.busy, self.note = True, "Продумываю сценарий"
        self.stop.clear()
        self.update()
        settings = dict(self.box.host.settings)

        def work():
            try:
                made, why = words.think(asked, settings, stopped=self.stop.is_set), ""
            except Exception as problem:
                made, why = None, str(problem)[:80]
            try:
                self.thought.emit(made, why)
            except RuntimeError:
                pass
        threading.Thread(target=work, daemon=True).start()

    def made(self, one, _):
        self.busy = False
        if one:
            self.ask.clear()
            self.add_one(one)
            self.note = "Собрала LOVI AI. Проверь узлы и нажми «Проба»"
        else:
            self.note = "Не понял. Скажи проще: что сделать и с чем"
        self.update()

    # --- общее у инструментов ---
    def add(self, paths):
        pass

    def clear(self):
        pass

    def browse(self):
        pass

    def loaded(self):
        return bool(self.service.running)

    def shutdown(self):
        self.stop.set()             # сами сценарии живут и без окна
