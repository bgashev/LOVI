"""«Диктовка везде»: хоткей → микрофон → распознавание → печать в чужое поле."""
import time

from PySide6.QtCore import QObject, QTimer
from PySide6.QtWidgets import QApplication

from ..llm import ears, hear
from ..llm import store as model_store
from . import keys, overlay, typer

DEFAULTS = {"dictate_on": False, "dictate_key": "ctrl_space", "dictate_mode": "hold",
            "dictate_view": "plaque", "dictate_appear": "swarm"}
STUCK_MS = 25000   # дольше распознавание фразы не идёт даже на слабом ПК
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
        self.screen = None
        self.state, self.where, self.pressed_at = "idle", "world", 0.0
        self.pressed_before = 0.0   # когда начали прошлую диктовку
        self.words, self.demo_run, self.run = [], False, 0
        self.typed = 0   # сколько твёрдых слов уже напечатано по ходу диктовки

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
        return self.screen

    def start(self):
        """Включить, если так сохранено; True, если клавиша слушается."""
        self.hotkey.choose(self.get("dictate_key"))
        if self.get("dictate_on"):
            self.warm()
        return self.hotkey.start() if self.get("dictate_on") else False

    def warm(self):
        """Модель речи грузим заранее: первое нажатие не должно ждать полгигабайта с диска."""
        folder = model_store.Store(self.window.settings.get("llm_folder") or None).path(hear.KEY)
        if folder:
            self.ears.warm(folder)

    def enable(self, on):
        self.put("dictate_on", bool(on))
        if on:
            self.warm()
            self.hotkey.choose(self.get("dictate_key"))
            return self.hotkey.start()
        self.hotkey.stop()
        self.cancel()
        return False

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

    # --- клавиша ------------------------------------------------------------------------
    def on_press(self):
        self.pressed_at = time.monotonic()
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
            return self.overlay().notice("Уже слушаю в чате", True)
        folder = model_store.Store(self.window.settings.get("llm_folder") or None).path(hear.KEY)
        if not folder:
            return self.overlay().notice("Нужна модель речи: нажми микрофон в LOVI AI", True)
        ears.allowed(self, lambda ok: self.go(ok, folder))

    def go(self, granted, folder):
        if not granted:
            return self.overlay().notice("Нет доступа к микрофону", True)
        self.apply()
        self.state, self.typed = "listen", 0
        self.ears.start(folder)
        self.overlay().begin()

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
        self.state = "work"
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
        self.overlay().notice("Не расслышал, попробуй ещё раз", True)

    def on_level(self, level):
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
        if self.where == "app" or self.state not in ("work", "listen"):
            return
        text = (text or "").strip()
        if error or not text:
            self.state = "idle"
            self.overlay().leave()
            if error:
                self.overlay().notice(error, True)
            return
        rest = text.split()[self.typed:]   # напечатанное по ходу не повторяем
        if not rest:
            self.state = "idle"
            return self.overlay().leave()
        self.type_out(" ".join(rest), True)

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
