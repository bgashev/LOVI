"""«Диктовка везде»: хоткей → микрофон → распознавание → печать в чужое поле."""
import os
import sys
import threading
import time

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication

from ..llm import ears, hear
from ..llm import store as model_store
from . import capsule, keys, overlay, problems, typer

DEFAULTS = {"dictate_on": False, "dictate_key": "ctrl_space", "dictate_mode": "hold",
            "dictate_view": "plaque", "dictate_appear": "swarm", "dictate_mic": ""}
REST_MS = 10 * 60 * 1000   # столько без диктовки — и модель речи уходит из памяти
STUCK_MS = 25000   # дольше распознавание фразы не идёт даже на слабом ПК
SILENT = .002      # громче этого (RMS) шумит даже тихая комната; ниже — микрофон молчит
MAC = sys.platform == "darwin"


class Fetch(QObject):
    """Скачивание модели речи из капсулы: ход и итог приходят в главный поток сигналами."""
    moved = Signal(float, str)
    done = Signal(str)   # пусто — скачалась; иначе текст ошибки; "-" — остановили

    def __init__(self, parent=None):
        super().__init__(parent)
        self.stop = threading.Event()
        self.running = False

    def start(self, store):
        if self.running:
            return
        self.running, self.stop = True, threading.Event()
        stop = self.stop

        def work():
            try:
                store.download(hear.KEY, lambda share, line: self.moved.emit(float(share), str(line)),
                               stop.is_set)
                self.done.emit("")
            except Exception as error:   # Cancelled тоже сюда: отличаем по флагу
                self.done.emit("-" if stop.is_set() else (str(error) or "хранилище не ответило"))

        threading.Thread(target=work, daemon=True).start()

    def cancel(self):
        self.stop.set()

SAMPLE = "Завтра в десять созвон с командой, не забыть отправить макеты клиенту."


class Service(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.hotkey = keys.Hotkey(self)
        self.hotkey.pressed.connect(self.on_press)
        self.hotkey.released.connect(self.on_release)
        self.ears = ears.Ears(self)
        self.ears.level.connect(self.on_level)
        self.ears.finished.connect(self.on_text)
        self.ears.words.connect(self.on_words)
        self.screen = self.card = None
        self.fetch = Fetch(self)
        self.fetch.moved.connect(self.on_fetch)
        self.fetch.done.connect(self.on_fetched)
        self.peak, self.began, self.ended = 0.0, 0.0, 0.0   # громкость и начало записи: ловим молчащий микрофон
        self.state, self.where, self.pressed_at = "idle", "world", 0.0
        self.pressed_before = 0.0   # когда начали прошлую диктовку
        self.words, self.demo_run, self.run = [], False, 0
        self.typed = 0   # сколько твёрдых слов уже напечатано по ходу диктовки
        self.rest = QTimer(self)
        self.rest.setSingleShot(True)
        self.rest.setInterval(REST_MS)
        self.rest.timeout.connect(self.doze)

    # --- настройки ----------------------------------------------------------------------
    def get(self, name):
        return self.window.settings.get(name, DEFAULTS[name])

    def put(self, name, value):
        self.window.set_option(name, value)
        if name == "dictate_key":
            self.hotkey.choose(value)

    def apply(self):
        screen = self.overlay()
        screen.view, screen.appear = self.get("dictate_view"), self.get("dictate_appear")

    def overlay(self):
        if self.screen is None:
            self.screen = overlay.Overlay()
            self.screen.cancelled.connect(self.cancel)      # крестик в плашке «Слушаю»
        return self.screen

    # --- капсула «что не так» -------------------------------------------------------------
    def capsule(self):
        if self.card is None:
            self.card = capsule.Capsule()
            self.card.acted.connect(self.act)
        return self.card

    def context(self, **extra):
        made = {"mac": MAC, "key": keys.label(self.get("dictate_key")), "mic": self.mic_name()}
        made.update(extra)
        return made

    def problem(self, kind, **extra):
        self.capsule().present(problems.describe(kind, **self.context(**extra)))

    def microphones(self):
        try:
            from PySide6.QtMultimedia import QMediaDevices
            return list(QMediaDevices.audioInputs())
        except ImportError:
            return []

    def microphone(self):
        """Выбранный в капсуле микрофон, если он ещё подключён; иначе None — возьмём системный."""
        wanted = self.get("dictate_mic")
        if not wanted:
            return None
        for device in self.microphones():
            if bytes(device.id()).hex() == wanted:
                return device
        return None

    def mic_name(self):
        device = self.microphone()
        if device is None:
            try:
                from PySide6.QtMultimedia import QMediaDevices
                device = QMediaDevices.defaultAudioInput()
            except ImportError:
                return ""
        return "" if device.isNull() else device.description()

    def act(self, action):
        """Кнопка в капсуле."""
        card = self.capsule()
        if action == "close":
            return card.leave()
        if action in ("download", "stop"):
            if action == "stop":
                self.fetch.cancel()
                return card.leave()
            chat = getattr(getattr(self.window, "tools", None), "pages", {}).get("llm")
            if chat is not None and getattr(getattr(chat, "fetching", None), "running", False):
                return self.problem("loading", line="Уже качается в LOVI AI, ход виден там", share=-1.0)
            self.fetch.start(self.store())
            return self.problem("loading", line="Узнаю размер", share=0.0)
        if action == "pick":
            devices = self.microphones()
            if not devices:
                return self.problem("nomic")
            wanted = self.get("dictate_mic")
            ids = [bytes(device.id()).hex() for device in devices]
            chosen = ids.index(wanted) if wanted in ids else next(
                (i for i, device in enumerate(devices) if device.isDefault()), 0)
            self.choices = ids
            return card.pick(problems.describe("pick", **self.context()),
                             [device.description() for device in devices], chosen)
        if action.startswith("chose:"):
            index = int(action.split(":", 1)[1])
            ids = getattr(self, "choices", [])
            if 0 <= index < len(ids):
                self.put("dictate_mic", ids[index])
            return self.problem("micset")
        if action.startswith("open:"):
            name = action.split(":", 1)[1]
            QDesktopServices.openUrl(QUrl(problems.link(name, MAC)))
            back = card.kind if card.kind and card.kind != "opened" else "denied"
            return self.problem("opened", back=back)
        if action.startswith("check:"):
            return self.check(action.split(":", 1)[1])
        if action == "key":
            card.leave()
            return self.bring(lambda: self.window.open_target("dictate"))
        if action == "update":
            card.leave()
            return self.bring(self.open_update)

    def bring(self, then):
        window = self.window
        if window.isMinimized():
            window.showNormal()
        window.show()
        window.raise_()
        window.activateWindow()
        then()

    def open_update(self):
        if hasattr(self.window, "open_settings"):
            self.window.open_settings()
        if hasattr(self.window, "app_button"):
            self.window.app_button()

    def check(self, kind):
        """«Проверить»: смотрим, ушла ли причина. Ушла — «можно говорить», нет — тот же случай."""
        if kind == "hotkey":
            self.hotkey.stop()
            self.hotkey.choose(self.get("dictate_key"))
            return self.problem("ready" if self.hotkey.start() else "hotkey")
        if kind == "denied":
            return ears.allowed(self, lambda ok: self.problem("ready" if ok else "denied"))
        if kind in ("nomic", "busy", "silent"):
            return self.problem(self.probe() or "ready")
        return self.problem("ready")

    def probe(self):
        """Микрофон на месте и открывается? None — да, иначе случай."""
        try:
            from PySide6.QtMultimedia import QAudioSource, QMediaDevices
        except ImportError:
            return None
        device = self.microphone() or QMediaDevices.defaultAudioInput()
        if device.isNull():
            return "nomic"
        source = QAudioSource(device, device.preferredFormat(), self)
        pipe = source.start()
        source.stop()
        source.deleteLater()
        return None if pipe is not None else "busy"

    def on_fetch(self, share, line):
        if self.card is not None and self.card.kind == "loading":
            self.problem("loading", line=line, share=share)

    def on_fetched(self, error):
        self.fetch.running = False
        self.store().refresh()
        if error == "-":
            return
        if not error and self.folder():
            self.warm()
            return self.problem("ready")
        kind, detail = problems.classify_download(error or "модель скачалась не целиком")
        self.problem(kind, detail=detail)

    def start(self):
        """Включить, если так сохранено; True, если клавиша слушается.
        Модель речи не грузим: она подгрузится по первому нажатию, запись при этом идёт сразу."""
        self.hotkey.choose(self.get("dictate_key"))
        if not self.get("dictate_on"):
            return False
        working = self.hotkey.start()
        if not working:   # человек нажмёт клавишу, и ничего не будет: скажем сразу, но не в первую секунду
            QTimer.singleShot(2500, self, self.key_trouble)
        return working

    def store(self):
        return model_store.Store(self.window.settings.get("llm_folder") or None)

    def folder(self):
        """Папка модели речи или None. Store.path отдаёт первый файл модели, а распознаванию нужна папка."""
        found = self.store().path(hear.KEY)
        return os.path.dirname(found) if found else None

    def warm(self):
        """Модель речи грузим заранее: первое нажатие не должно ждать полгигабайта с диска."""
        folder = self.folder()
        if folder:
            self.ears.warm(folder)
            self.rest.start()

    def doze(self):
        """Давно не диктовали — отдаём память; занята (идёт запись) — вернёмся позже."""
        if self.state != "idle" or any(item.busy or item.listening for item in ears.Ears._alive):
            return self.rest.start()
        self.ears.forget()

    def enable(self, on):
        self.put("dictate_on", bool(on))
        if on:
            self.warm()
            self.hotkey.choose(self.get("dictate_key"))
            working = self.hotkey.start()
            if not working:
                self.key_trouble()
            return working
        self.hotkey.stop()
        self.cancel()
        return False

    def key_trouble(self):
        if self.get("dictate_on") and not self.hotkey.working:
            self.problem("part" if getattr(self.hotkey, "missing", False) else "hotkey")

    def cancel(self):
        self.ears.cancel()
        self.state = "idle"
        self.words = []
        if self.screen:
            self.screen.leave()

    # --- где мы -------------------------------------------------------------------------
    def llm_page(self):
        tools = getattr(self.window, "tools", None)
        page = getattr(tools, "pages", {}).get("llm") if tools else None
        return page if page is not None and page.isVisible() else None

    def toggle(self):
        """Жест Visor: раз — слушаю, ещё раз — печатаю. Клавишу держать не надо."""
        self.on_press()
        if self.state == "app":
            self.state = "app-tap"

    # --- клавиша ------------------------------------------------------------------------
    def on_press(self):
        self.pressed_at = time.monotonic()
        if self.card is not None and self.card.kind and self.card.kind != "loading":
            self.card.leave()   # клавиша — тоже ответ: пробуем заново
        page = self.llm_page()
        if page is not None and QApplication.activeWindow() is not None:
            self.where = "app"           # внутри LOVI AI: своя диктовка с индиго-полем
            if page.ears.listening:
                if self.get("dictate_mode") == "tap" or self.state == "app-tap":
                    page.listen()
                return
            self.state = "app"
            return page.listen()
        self.where = "world"
        if self.state in ("app", "app-tap", "demo"):   # остаток от диктовки в LOVI AI или примера
            self.state, self.words, self.run = "idle", [], self.run + 1
        if self.state == "listen":       # режим «нажал и нажал»
            return self.finish()
        if self.state == "work" and time.monotonic() - self.pressed_before > STUCK_MS / 1000:
            self.unstick(self.run)
        if self.state != "idle":
            return
        self.pressed_before = self.pressed_at
        chat = getattr(getattr(self.window, "tools", None), "pages", {}).get("llm")
        if chat is not None and chat.ears.listening:
            return self.problem("chat")
        if self.fetch.running:   # модель ещё качается: показываем ход
            return self.problem("loading", line="Модель речи ещё скачивается", share=-1.0) \
                if self.card is None or self.card.kind != "loading" else None
        folder = self.folder()
        if not folder:
            return self.problem("nomodel", partial=self.store().partial(hear.KEY))
        ears.allowed(self, lambda ok: self.go(ok, folder))

    def go(self, granted, folder):
        if not granted:
            return self.problem("denied")
        self.apply()
        self.state, self.typed = "listen", 0
        self.peak, self.began, self.ended = 0.0, time.monotonic(), 0.0
        self.rest.start()
        self.overlay().begin()   # до start: если микрофон не откроется, плашка сразу уйдёт
        self.ears.start(folder, self.microphone())

    def on_release(self):
        if self.where == "app":
            page = self.llm_page()
            if page is not None and page.ears.listening and self.get("dictate_mode") == "hold":
                if time.monotonic() - self.pressed_at < .35:
                    self.state = "app-tap"       # короткое касание: говори, пока не нажмёшь снова
                else:
                    page.listen()
            return
        if self.state == "listen" and self.get("dictate_mode") == "hold":
            if time.monotonic() - self.pressed_at < .35:
                return                           # короткое касание: ждём второго нажатия
            self.finish()

    def finish(self):
        self.state, self.ended = "work", time.monotonic()
        self.run += 1
        mine = self.run
        self.ears.stop()
        self.overlay().work()
        QTimer.singleShot(STUCK_MS, self, lambda: self.unstick(mine))

    def unstick(self, mine):
        """Распознавание не вернулось: не держим клавишу мёртвой, следующее нажатие снова слушает."""
        if mine != self.run or self.state != "work":
            return
        self.ears.cancel()
        self.state, self.words = "idle", []
        if self.screen:
            self.screen.leave()
        self.problem("stuck")

    def on_level(self, level):
        if self.state == "listen":
            self.peak = max(self.peak, level)
        if self.screen and self.state == "listen":
            self.screen.hear(level)

    # --- печать -------------------------------------------------------------------------
    def on_words(self, firm, _draft):
        """Печатаем по ходу: каждое слово, которое распознавание уже не поменяет."""
        if self.where != "world" or self.state != "listen" or len(firm) <= self.typed:
            return
        if not self.hotkey.modifiers_up():   # зажат Ctrl или Alt: допечатаем, когда отпустят
            return
        typer.put(" ".join(firm[self.typed:]) + " ")
        self.typed = len(firm)

    def on_text(self, text, error):
        self.ears.close_microphone()
        self.rest.start()
        if self.where == "app" or self.state not in ("work", "listen"):
            return
        text = (text or "").strip()
        if error or not text:
            self.state = "idle"
            self.overlay().leave()
            if error:
                kind, detail = problems.classify(error)
                self.problem(kind, detail=detail)
            elif self.silent():
                self.problem("silent")
            return
        rest = text.split()[self.typed:]   # напечатанное по ходу не повторяем
        if not rest:
            self.state = "idle"
            return self.overlay().leave()
        self.type_out(" ".join(rest), True)

    def silent(self):
        """Говорили дольше секунды, а микрофон не дал ни звука: выключен, не тот вход или нет доступа."""
        spoke = (self.ended or time.monotonic()) - self.began
        return bool(self.began) and spoke > 1.2 and self.peak < SILENT

    def type_out(self, text, real):
        """Вставляем остаток фразы целиком обычным системным вводом: без анимаций и темпа."""
        self.state = "type"
        self.demo_run = not real
        self.words = [text]
        self.overlay().typing()
        self.land(0, self.run)

    def land(self, tries, mine):
        if self.state != "type" or mine != self.run or not self.words:
            return
        if not self.demo_run and not self.hotkey.modifiers_up() and tries < 60:
            return QTimer.singleShot(30, lambda: self.land(tries + 1, mine))   # ждём, пока отпустят Ctrl/Alt
        text = self.words.pop()
        if not self.demo_run:
            typer.put(text)
        self.state = "idle"
        if self.demo_run:   # пример: подпись «Печатаю…» видна полсекунды, потом плашка уходит
            return QTimer.singleShot(600, lambda: mine == self.run and self.state == "idle"
                                     and self.screen.leave())
        self.screen.leave()

    def demo(self):
        """Показать всё как есть, но ничего не печатать."""
        if self.state == "demo" or (self.state == "type" and self.demo_run):   # новый выбор: показываем заново
            self.words, self.state = [], "idle"
            self.demo_run = False
        if self.state != "idle":
            return
        self.apply()
        screen = self.overlay()
        screen.begin()
        self.state = "demo"
        self.run += 1
        mine = self.run
        QTimer.singleShot(1500, lambda: mine == self.run and self.state == "demo" and screen.work())
        QTimer.singleShot(2100, lambda: mine == self.run and self.state == "demo"
                          and self.type_out(SAMPLE, False))
