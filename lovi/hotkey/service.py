"""Служба HotKey: слушает клавиши, часы, папки и программы и проводит цепочку шагов в своём потоке."""
import ctypes
import fnmatch
import os
import sys
import threading
import time
from datetime import datetime

from PySide6.QtCore import QMimeData, QObject, QStandardPaths, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QGuiApplication

from .. import background, store, toolwork
from ..dictate import keys, typer
from . import ready, short, steps as nodes, system, undo
from .system import Trouble
from .. import journal

UNFINISHED = (".crdownload", ".part", ".partial", ".tmp", ".download", ".ytdl", ".!ut")
TONES = {"expand": "Expand the text with useful detail, about twice as long. Keep its language, facts and meaning; do not invent facts, names or numbers.",
         "formal": "Rewrite the text in a polite business tone. Keep its language, meaning, names and numbers.",
         "warm": "Rewrite the text in a warm, simple, human tone. Keep its language, meaning, names and numbers.",
         "reply": "Write a short polite reply to this message on behalf of its recipient, in the same language. Do not invent facts or promises; leave … where a detail is unknown.",
         "headline": "Suggest one short strong headline for the text, in its language.",
         "tags": "Give 8 relevant hashtags for the text, in one line, separated by spaces."}


class Done(Exception):
    """Цепочка закончилась раньше, и это не ошибка."""


class Stopped(Exception):
    """Человек остановил."""


class Context:
    """Всё, что видит шаг: текст и файлы цепочки, буфер, вопросы человеку, инструменты LOVI."""

    def __init__(self, service, plan):
        self.service, self.plan = service, plan
        self.text, self.files, self.answer = "", [], ""
        self.kept, self.shared = {}, service.shared
        self.stop, self.again = threading.Event(), threading.Event()
        self.saved_clip = None
        self.window, self.program, self.title = None, "", ""
        self.asleep = {}                        # кого закрыл сценарий: {программа: путь}, чтобы разбудить потом
        self.acts, self.lost = [], []           # как всё это вернуть и чего вернуть нельзя
        if system.MAC:
            try:
                self.program = system.front_app()
            except Trouble:
                pass
        if system.WINDOWS:
            self.window = system.front()
            self.program = system.owner(self.window)
            title = ctypes.create_unicode_buffer(300)
            system.user.GetWindowTextW(self.window, title, 300)
            self.title = title.value

    # --- время ---
    def sleep(self, seconds):
        if self.stop.wait(max(0, seconds)):
            raise Stopped

    def finish(self, why=""):
        raise Done(why)

    def rest(self, line):
        """Ждём долго и молча: плашка скажет чего и уйдёт с экрана."""
        self.service.rests.emit(self.plan["id"], line)

    def second_press(self):
        self.service.waits.emit(self.plan["id"])
        while not self.again.wait(.2):
            if self.stop.is_set():
                raise Stopped
        self.again.clear()

    # --- откат ---
    def undo(self, op, **what):
        self.acts.append({"op": op, **what})

    def folder_made(self, path):
        """Создать папку и запомнить каждую новую по дороге."""
        fresh, at = [], os.path.abspath(path)
        while at and not os.path.exists(at) and os.path.dirname(at) != at:
            fresh.append(at)
            at = os.path.dirname(at)
        os.makedirs(path, exist_ok=True)
        for one in reversed(fresh):
            self.undo("folder", now=one)

    def touched(self):
        """Поменяли текст в чужом окне: оно вернёт его само по Ctrl+Z."""
        try:
            mark = system.front_mark()
        except Trouble:
            return
        last = self.acts[-1] if self.acts else {}
        if last.get("op") == "text" and last["window"] == mark:
            last.update(times=last["times"] + 1, at=time.time())
        else:
            self.undo("text", window=mark, times=1, at=time.time(), session=undo.SESSION)

    # --- буфер и ввод ---
    def gui(self, act):
        return self.service.on_main(act)

    def clipboard(self):
        return self.gui(lambda: QGuiApplication.clipboard().text())

    def copy(self, text):
        self.saved_clip = None                      # это результат: старое содержимое возвращать нельзя
        self.gui(lambda: QGuiApplication.clipboard().setText(text))

    def keep_clipboard(self):
        """Запомнить буфер целиком, с картинками и оформлением, чтобы вернуть в конце."""
        if self.saved_clip is None:
            def take():
                now, kept = QGuiApplication.clipboard().mimeData(), QMimeData()
                for kind in now.formats() if now else ():
                    kept.setData(kind, now.data(kind))
                return kept
            self.saved_clip = self.gui(take)

    def give_back(self):
        if self.saved_clip is not None:
            kept, self.saved_clip = self.saved_clip, None
            time.sleep(.25)                         # программа должна успеть вставить наш текст
            self.gui(lambda: QGuiApplication.clipboard().setMimeData(kept))

    def grab(self, read):
        """Ctrl+C в чужом окне и ожидание, пока буфер наполнится."""
        self.keep_clipboard()
        self.gui(lambda: QGuiApplication.clipboard().clear())
        system.hands_off()
        system.press("ctrl+c")
        for _ in range(24):
            self.sleep(.03)
            found = self.gui(read)
            if found:
                return found
        return None

    def selection(self):
        text = self.grab(lambda: QGuiApplication.clipboard().text())
        if not text:
            raise Trouble("сначала выдели текст")
        return text

    def picked_files(self):
        def read():
            urls = QGuiApplication.clipboard().mimeData().urls()
            return [u.toLocalFile() for u in urls if u.isLocalFile()]
        found = [p for p in self.grab(read) or [] if os.path.exists(p)]
        if not found:
            raise Trouble("сначала выдели файлы в Проводнике")
        return found

    def type(self, text):
        system.hands_off()
        self.gui(lambda: typer.put(text))
        self.touched()

    def paste(self, text):
        self.keep_clipboard()
        self.gui(lambda: QGuiApplication.clipboard().setText(text))
        system.hands_off()
        self.sleep(.04)
        system.press("ctrl+v")
        self.touched()
        self.sleep(.12)

    replace = paste             # выделенное стоит, поэтому вставка его заменяет

    # --- разговор с человеком ---
    def say(self, text):
        self.service.said.emit(self.plan["id"], text)

    def ask(self, question):
        got = self.service.ask(question)
        if got is None:
            raise Stopped
        self.back()
        return got

    def confirm(self, question):
        got = self.service.ask(question, choice=True)
        self.back()
        return bool(got)

    def back(self):
        """После нашего окошка фокус возвращается туда, где человек работал."""
        if system.WINDOWS and self.window:
            system.focus(self.window)
            self.sleep(.12)

    # --- LOVI ---
    def folder(self):
        host = self.service.host
        base = host.settings.get("folder") or QStandardPaths.writableLocation(QStandardPaths.DownloadLocation)
        path = os.path.join(base, "HotKey")
        os.makedirs(path, exist_ok=True)
        return path

    def skill(self, key, args):
        from ..llm import skills, store as models
        host = self.service.host
        if key == "to_phone":
            files = list(nodes.need_files(self))
            self.gui(lambda: host.to_phone(files))
            self.lost.append("отправленное на телефон")
            return files
        skill = skills.SKILLS[key]
        files = [p for p in self.files if skill.fits(p) and os.path.exists(p)]
        if skill.need_files and not files:
            raise Trouble("до этого шага не дошёл подходящий файл")
        context = {"folder": self.folder(), "settings": dict(host.settings), "store": models.Store(host.settings.get("llm_folder") or None), "notes": []}
        try:
            made = skill.run(files, args, lambda share, line="": self.service.share.emit(self.plan["id"], float(share), line or ""), self.stop.is_set, context)
        except toolwork.Cancelled:
            raise Stopped from None
        except toolwork.Failed as problem:
            raise Trouble(str(problem)) from None
        self.service.ours.update(os.path.abspath(p) for p in made)
        for name in made:
            if os.path.isfile(name):
                self.undo("made", now=os.path.abspath(name), mark=undo.mark(name))
        return list(made)

    def lovi_ai(self, how, text):
        from ..llm import engine
        from ..screentext import deeds, smart
        key, path = deeds.thinker(self.service.host.settings)
        if not key:
            raise Trouble("сначала скачай LOVI AI: этот шаг делает она")
        deeds.TASKS.update(TONES)
        try:
            return deeds.work(how, text, path, engine.shared(), lambda share, line: self.service.share.emit(self.plan["id"], float(share), line), self.stop.is_set)
        except smart.Busy:
            raise Trouble("LOVI AI сейчас занята, попробуй чуть позже") from None
        except deeds.Odd:
            raise Trouble("LOVI AI ответила не тем, текст не тронут") from None
        except engine.Cancelled:
            raise Stopped from None

    def wait_lovi(self):
        host = self.service.host
        while self.gui(lambda: bool([j for j in host.after.jobs()])) if getattr(host, "after", None) else False:
            self.sleep(2)

    def power(self, act):
        from ..timer import engine as timer
        names = {"sleep": "усыпить", "off": "выключить", "restart": "перезагрузить"}
        if self.service.countdown(f"Сейчас надо {names[act]} компьютер", 10):
            if not timer.perform(act):
                raise Trouble("система отказала")
        else:
            raise Stopped


class Ears(threading.Thread):
    """Горячие клавиши Windows через RegisterHotKey: система сама скажет, если сочетание занято."""

    def __init__(self, combos, fired):
        super().__init__(daemon=True)
        self.combos, self.fired = combos, fired            # {id: сочетание}
        self.taken, self.ready, self.thread_id = set(), threading.Event(), 0

    def run(self):
        from ctypes import wintypes
        user = system.user
        self.thread_id = system.kernel.GetCurrentThreadId()
        marks = {0x11: 2, 0x12: 1, 0x10: 4, 0x5B: 8}
        table = {}
        for number, (name, combo) in enumerate(self.combos.items(), 1):
            _, mods, main = keys.custom(combo)
            if user.RegisterHotKey(None, number, sum(marks[m] for m in mods) | 0x4000, main):
                table[number] = name
            else:
                self.taken.add(name)
        self.ready.set()
        message = wintypes.MSG()
        while user.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            if message.message == 0x0312 and message.wParam in table:
                self.fired(table[message.wParam])
        for number in table:
            user.UnregisterHotKey(None, number)

    def quit(self):
        if self.ready.wait(2):
            system.user.PostThreadMessageW(self.thread_id, 0x0012, 0, 0)
        self.join(1)


class MacEars:
    """То же на Mac: по слушателю на сочетание."""

    def __init__(self, combos, fired):
        self.taken, self.listeners = set(), []
        for name, combo in combos.items():
            ear = keys.Hotkey()
            ear.choose(combo)
            ear.pressed.connect(lambda name=name: fired(name))
            if ear.start():
                self.listeners.append(ear)
            else:
                self.taken.add(name)

    def start(self):
        pass

    def quit(self):
        for ear in self.listeners:
            ear.stop()


class Service(QObject):
    changed = Signal()                      # список сценариев или занятые клавиши
    began = Signal(str)                     # сценарий пошёл
    stepped = Signal(str, int)              # начался шаг
    share = Signal(str, float, str)         # ход шага
    rests = Signal(str, str)                # ждёт долго: чего
    waits = Signal(str)                     # ждёт второго нажатия
    said = Signal(str, str)
    ended = Signal(str, str, bool)          # сценарий, что сказать, всё ли хорошо
    press = Signal(str)
    edited = Signal()                       # человек поменял сценарии или сокращения
    call = Signal(object)

    def __init__(self, host):
        super().__init__(host)
        self.host, self.all, self.short = host, ready.load(), short.load()
        if ready.part(self.all, host.settings):
            ready.save(self.all)
        self.journal = undo.Journal()
        self.running, self.shared, self.ours = {}, {}, set()
        self.ears, self.taken, self.fired_at = None, set(), {}
        self.trying = False                 # печатают в поле пробы: там правит сама страница
        self.quiet = False                  # записывают новое сочетание: старые молчат
        self.over = threading.Event()
        self.press.connect(self.pressed)
        self.call.connect(lambda act: act())
        if nodes.sleeping():
            threading.Thread(target=self.resume, daemon=True).start()
        self.clock = QTimer(self)
        self.clock.setInterval(10_000)
        self.clock.timeout.connect(self.tick)
        self.guard = None
        self.hud = None
        self.together = None                        # общий набор с другими компьютерами
        self.layout, self.drop_ = None, None        # сторож раскладки и его капля

    def resume(self):
        def sleep(seconds):
            if self.over.wait(seconds):
                raise Stopped
        try:
            nodes.resume(sleep)
        except (Stopped, Trouble, OSError):
            pass

    # --- сторож раскладки ---
    @property
    def guarding(self):
        return bool(self.host.settings.get("hotkey_layout", False))

    def watch_layout(self, on):
        """Включает только человек: без него клавиатуру никто не слушает."""
        self.host.settings["hotkey_layout"] = bool(on)
        store.save_settings(self.host.settings)
        self.sync_layout()

    @property
    def white(self):
        """Белый список: слова, которые не исправляем."""
        return [str(w) for w in self.host.settings.get("layout_white") or []]

    @property
    def apps(self):
        """Программы со своим правилом: {имя: {"title", "path", "mode"}}. off — молчать, calm — править только явное."""
        kept = self.host.settings.get("layout_apps")
        return {str(k): v for k, v in kept.items() if isinstance(v, dict) and v.get("mode") in ("off", "calm")} if isinstance(kept, dict) else {}

    def keep_apps(self, apps):
        self.host.settings["layout_apps"] = dict(list(apps.items())[:60])
        self.keep_smart()

    def smart(self, key):
        """typos — чинить опечатки; learn — запоминать свои слова (None — ещё не спрашивали); flip — чем перевернуть слово; show — как показать починку."""
        return self.host.settings.get("layout_" + key, {"typos": True, "learn": None, "flip": "shift", "show": "wave"}[key])

    def set_smart(self, key, value):
        self.host.settings["layout_" + key] = value
        self.keep_smart()

    def keep_smart(self):
        store.save_settings(self.host.settings)
        self.tune_layout()
        self.changed.emit()

    def tune_layout(self):
        one = self.layout
        if one is not None:
            one.typos, one.learn, one.flipkey = bool(self.smart("typos")), bool(self.smart("learn")), self.smart("flip")
            one.apps = {name: app["mode"] for name, app in self.apps.items()}
            one.known = None

    def drip(self, was, now):
        """Капля рядом с курсором: когда слово накрыть нельзя или так выбрали."""
        if self.host.settings.get("layout_show", "wave"):
            self.drop_.play(was, now, self.veil.spot if self.veil is not None else None)

    def flip_chosen(self):
        """Перевернуть выделенное. Зовёт сторож из своего потока."""
        from .spell import flip
        context = Context(self, {"id": "", "name": "Раскладка", "steps": []})
        try:
            text = context.selection()
            if text and len(text) < 20000:
                context.paste(flip(text, bool(self.layout and self.layout.kazakh)))
        except (Stopped, Trouble):
            pass
        finally:
            context.give_back()

    def keep_white(self, words):
        from .guard import plain
        words = list({plain(w): w.strip()[:40] for w in reversed(words) if plain(w)}.values())[::-1][:400]
        self.host.settings["layout_white"] = words
        store.save_settings(self.host.settings)
        if self.layout is not None:
            self.layout.leave = {plain(w) for w in words}
        self.changed.emit()

    def spare(self, word):
        """Слово вернули клавишей Backspace уже второй раз: в белый список."""
        self.keep_white([word, *self.white])

    @property
    def mine(self):
        """Слова, которые человек вписал сам или решил оставить: их убрать не предлагаем."""
        return {str(w) for w in self.host.settings.get("layout_mine") or []}

    def keep_mine(self, words):
        from .guard import plain
        self.host.settings["layout_mine"] = sorted(self.mine | {plain(w) for w in words if plain(w)})[-400:]
        store.save_settings(self.host.settings)
        self.changed.emit()

    def suspects(self):
        """{слово из белого списка: почему оно похоже на мусор}. Только предлагаем: сами не стираем."""
        words = self.white
        if not words:
            return {}
        from .guard import plain
        from .spell import junk
        mine = self.mine
        return {w: why for w in words if plain(w) not in mine and (why := junk(w))}

    def counted(self):
        """(сегодня, всего) — сколько слов исправили."""
        kept = self.host.settings.get("layout_count") or {}
        return int(kept.get("day", 0)) if kept.get("date") == time.strftime("%Y-%m-%d") else 0, int(kept.get("all", 0))

    def count(self, more):
        day, whole = self.counted()
        self.host.settings["layout_count"] = {"date": time.strftime("%Y-%m-%d"), "day": max(0, day + more), "all": max(0, whole + more)}
        store.save_settings(self.host.settings)
        self.changed.emit()

    def live_short(self):
        return [one for one in self.short if one["on"] and not short.why_not(one, self.short)]

    def sync_layout(self):
        """Клавиатуру слушаем, только если человек включил починку раскладки или завёл сокращения."""
        live = [] if self.quiet else self.live_short()
        if (self.guarding or live) and self.layout is None:
            from .guard import Guard
            from .hud import Drop
            self.layout, self.drop_ = Guard(self), Drop()
            from .morph import Veil
            self.veil = None if system.MAC else Veil(lambda: self.host.settings)     # накрывать слово умеем только на Windows
            self.layout.veil = self.veil
            self.layout.bare.connect(self.drip)
            self.layout.fixed.connect(lambda was, _: self.count(len(was.split())))
            self.layout.spared.connect(self.spare)
            self.layout.returned.connect(lambda _: self.count(-1))
            from .guard import plain
            self.layout.leave = {plain(w) for w in self.white}
            self.layout.expand, self.layout.choose = self.expand, self.flip_chosen
            self.layout.learned.connect(lambda word: self.keep_white([word, *self.white]))
            self.tune_layout()
        if self.layout is not None:
            self.layout.layout, self.layout.short = self.guarding, live
            self.layout.start() if self.guarding or live else self.layout.stop()

    # --- сокращения ---
    def put_short(self, one):
        one = short.tidy(one)
        old = next((o for o in self.short if o["id"] == one["id"]), None)
        if old is None:
            self.short.insert(0, one)
        else:
            self.short[self.short.index(old)] = one
        self.keep_short()
        return one

    def drop_short(self, name):
        self.short = [o for o in self.short if o["id"] != name]
        self.keep_short()

    def keep_short(self):
        short.save(self.short)
        self.sync_layout()
        self.changed.emit()
        self.edited.emit()

    def expand(self, one, end=""):
        """Вставить полный текст там, где человек печатает. Зовёт сторож из своего потока."""
        context = Context(self, {"id": "", "name": one["key"], "steps": []})
        try:
            text = one["text"]
            if "{ответ}" in text:
                context.answer = context.ask(one["note"] and f"{one['note']}: что подставить?" or "Что подставить?")
            text = nodes.fill(text, context) + end
            before, spot, after = text.partition("{курсор}")
            text = before + after
            context.paste(text) if len(text) > 40 or "\n" in text else context.type(text)
            for _ in range(min(400, len(after)) if spot else 0):
                system.press("left")
        except (Stopped, Trouble):
            pass
        finally:
            context.give_back()

    # --- откат ---
    def take_back(self, asker=None):
        if any(c is not asker for c in self.running.values()):
            raise Trouble("сначала дождись, пока закончится сценарий")
        return self.journal.back()

    def undo_last(self):
        """Кнопкой в окне. Возвращает строку человеку."""
        try:
            line = self.take_back()
        except Trouble as problem:
            line = str(problem)
        self.changed.emit()
        return line[:1].upper() + line[1:]

    # --- список ---
    def find(self, name):
        return next((one for one in self.all if one["id"] == name), None)

    def put(self, one):
        """Новый или изменённый сценарий."""
        one = ready.tidy(one)
        old = self.find(one["id"])
        if old is None:
            self.all.insert(0, one)
        else:
            self.all[self.all.index(old)] = one
        self.keep()
        return one

    def drop(self, name):
        self.all = [one for one in self.all if one["id"] != name]
        self.halt(name)
        self.keep()

    def keep(self):
        ready.save(self.all)
        self.listen()
        self.edited.emit()

    # --- запуск ---
    def listen(self):
        """Перечитать, чего ждём. Пока включённых сценариев нет, не слушаем ничего."""
        if self.ears:
            self.ears.quit()
            self.ears = None
        live = [] if self.quiet else [one for one in self.all if one["on"] and one["steps"]]
        combos, seen, self.taken = {}, {}, set()
        for one in live:
            combo = one["when"].get("combo") if one["when"]["kind"] == "keys" else ""
            if combo and combo in seen:
                self.taken.add(one["id"])
            elif combo:
                seen[combo] = combos[one["id"]] = combo
        if combos and sys.platform in ("win32", "darwin"):
            self.ears = (Ears if system.WINDOWS else MacEars)(combos, self.press.emit)
            self.ears.start()
            if system.WINDOWS:
                self.ears.ready.wait(2)
            self.taken |= self.ears.taken
        if any(one["when"]["kind"] == "time" for one in live):
            self.clock.start()
        else:
            self.clock.stop()
        if any(one["when"]["kind"] in ("file", "app") for one in live) and not (self.guard and self.guard.is_alive()):
            self.guard = threading.Thread(target=self.watch, daemon=True)
            self.guard.start()
        self.changed.emit()

    def tick(self):
        now = datetime.now()
        stamp = now.strftime("%Y-%m-%d %H:%M")
        for one in list(self.all):
            when = one["when"]
            if one["on"] and when["kind"] == "time" and when["at"] == now.strftime("%H:%M") and now.weekday() in when["days"] and self.fired_at.get(one["id"]) != stamp:
                self.fired_at[one["id"]] = stamp
                self.go(one)

    def watch(self):
        """Папки и программы смотрим раз в пару секунд: это почти ничего не стоит и не пропускает сетевые диски."""
        known, sizes, before = {}, {}, None
        while not self.over.wait(2.0):
            live = [] if self.quiet else [one for one in list(self.all) if one["on"] and one["steps"]]
            for one in live:
                if one["when"]["kind"] != "file":
                    continue
                home, mask = os.path.expanduser(one["when"]["folder"]), one["when"]["mask"].lower()
                try:
                    now = {e.path for e in os.scandir(home) if e.is_file() and not e.name.startswith(("~$", "."))} if home else set()
                except OSError:
                    continue
                place = (one["id"], home, mask)
                if place not in known:
                    known[place] = now              # то, что уже лежало, не трогаем
                    continue
                known[place] &= now
                for path in now - known[place]:
                    if path.lower().endswith(UNFINISHED):
                        continue
                    try:
                        size = os.path.getsize(path)
                    except OSError:
                        continue
                    if not size or sizes.get(path) != size:
                        sizes[path] = size          # ещё пишется: подождём, пока размер замрёт
                        continue
                    known[place].add(path)
                    if any(fnmatch.fnmatch(os.path.basename(path).lower(), m.strip()) for m in mask.split(",")) and os.path.abspath(path) not in self.ours:
                        self.call.emit(lambda one=one, path=path: self.go(one, files=[path]))
            wanted = [one for one in live if one["when"]["kind"] == "app" and one["when"]["app"]]
            if wanted:
                try:
                    now = system.processes()
                except Exception:
                    continue
                for one in wanted:
                    name = system.program(one["when"]["app"])
                    fresh = {p for p in now if name and name in p}
                    if before is not None and fresh and not any(name in p for p in before):
                        self.call.emit(lambda one=one: self.go(one))
                before = now
            else:
                before = None
            if not live:
                known.clear()

    def pressed(self, name):
        one = self.find(name)
        if one is None:
            return
        busy = self.running.get(name)
        if busy:
            busy.again.set()            # второе нажатие: узел «Ждать второго нажатия» идёт дальше
        else:
            self.go(one)

    def go(self, one, files=(), text=""):
        """Провести сценарий. files и text — с чем он начинает."""
        if one["id"] in self.running or not one["steps"]:
            return False
        try:
            context = Context(self, one)
        except Trouble as problem:
            self.ended.emit(one["id"], str(problem), False)
            return False
        context.files, context.text = list(files), text
        self.running[one["id"]] = context
        from .. import stats
        stats.track("tool.hotkey")
        self.show_hud()
        self.began.emit(one["id"])
        threading.Thread(target=self.work, args=(one, context), daemon=True).start()
        return True

    def work(self, one, context):
        line, good = "", True
        try:
            for number, step in enumerate(one["steps"]):
                if context.stop.is_set():
                    raise Stopped
                self.stepped.emit(one["id"], number)
                if nodes.STEPS[step["do"]].windows and not system.WINDOWS:      # сценарий с Windows на Mac: этот шаг просто пропускаем
                    continue
                nodes.STEPS[step["do"]].run(context, step)
        except Done as end:
            line = str(end)
        except Stopped:
            line = "Остановлено"
        except Trouble as problem:
            line, good = str(problem), False
        except Exception as problem:            # чужая программа может всё: сценарий падает один, LOVI живёт
            line, good = f"не вышло: {str(problem)[:90] or type(problem).__name__}", False
        try:
            context.give_back()
        except Exception:
            journal.note()
        self.journal.add(one["name"], context.acts, context.lost)
        if not self.over.is_set():              # остановили сами: будить уже некого. Закрыли LOVI — разбудим после запуска
            nodes.forget(one["id"])
        self.call.emit(lambda: self.close(one["id"], line, good))

    def close(self, name, line, good):
        self.running.pop(name, None)
        self.ended.emit(name, line, good)

    def halt(self, name=None):
        for key, context in list(self.running.items()):
            if name in (None, key):
                context.stop.set()

    # --- главный поток для шагов ---
    def on_main(self, act):
        if threading.current_thread() is threading.main_thread():
            return act()
        box, done = {}, threading.Event()

        def run():
            try:
                box["got"] = act()
            except Exception as problem:
                box["bad"] = problem
            done.set()
        self.call.emit(run)
        while not done.wait(.5):
            if self.over.is_set():
                raise Stopped
        if "bad" in box:
            raise box["bad"]
        return box.get("got")

    def ask(self, question, choice=False, seconds=0):
        """Окошко с вопросом поверх всего. None — закрыли."""
        from .hud import Question
        box, done = {}, threading.Event()

        def show():
            box["window"] = Question(question, choice, seconds)
            box["window"].answered.connect(lambda got: (box.update(got=got), done.set()))
            box["window"].appear()
        self.on_main(show)
        while not done.wait(.2):
            if self.over.is_set():
                return None
        return box.get("got")

    def countdown(self, question, seconds):
        return self.ask(question, True, seconds) is True

    def show_hud(self):
        if self.hud is None:
            from .hud import Hud
            self.hud = Hud(self)

    def pause(self, on):
        """Пока записывают новое сочетание, старые не срабатывают."""
        if on != self.quiet:
            self.quiet = on
            self.listen()
            self.sync_layout()

    def hand_over(self):
        """Клавиши и раскладку отдаём другой копии LOVI. Начатые сценарии не обрываем."""
        self.clock.stop()
        self.quiet = True                   # папки и программы больше не запускают новое
        if self.layout is not None:
            self.layout.stop()
        if self.ears:
            self.ears.quit()
            self.ears = None

    def shutdown(self):
        self.over.set()
        if self.layout is not None:
            self.layout.stop()
        self.halt()
        if self.ears:
            self.ears.quit()
            self.ears = None


def shared(host):
    if getattr(host, "hotkey", None) is None:
        background.takeover(host)
        host.hotkey = Service(host)
        from . import share
        share.wake(host.hotkey)
    return host.hotkey


def needed(settings):
    return bool(settings.get("hotkey_layout") or settings.get("hotkey_share") or any(one["on"] for one in (*ready.load(), *short.load())))


def wake(host):
    """При запуске программы: службу поднимаем, только если ей есть что делать."""
    if needed(host.settings):
        mine = shared(host)
        mine.listen()
        mine.sync_layout()
