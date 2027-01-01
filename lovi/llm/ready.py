"""LOVI AI и память: в фоне ничего не висит.

По умолчанию модель грузится только по делу (человек пишет вопрос, инструмент зовёт LOVI AI),
через две минуты без дела выгружается, а свернули или спрятали окно в трей — сразу.

Настройка «Держать LOVI AI готовым» (выключена): память 16 ГБ и больше — модель тихо грузится
заранее и держится полчаса; меньше — только заранее читаем её файл в кэш системы."""
import os
import threading
import time

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtGui import QCursor

from . import catalog, engine, store

KEY = "llm_ready"      # настройка «Держать LOVI AI готовым», по умолчанию выключена
BOOT = 90              # секунд после запуска: окно и автозапуск уже успокоились
SETTLE = 15            # секунд после запуска программа принадлежит человеку: модель не грузим
CALM = 1.2             # и дальше начинаем, только когда мышь на миг затихла
SLEEP = 30 * 60        # секунд без LOVI AI — модель уходит из памяти, если держать готовой
IDLE = engine.IDLE     # и без этой настройки
STRONG = 14.4          # ГБ: компьютер «на 16 ГБ» система показывает меньше, часть забирает встроенная видеокарта
REREAD = 20 * 60       # файл, прочитанный недавно, ещё лежит в кэше


def holds(ram, gb):
    """Можно ли держать модель в памяти: ПК от 16 ГБ и модель не больше половины памяти."""
    return ram >= STRONG and 0 < gb <= ram * .52


HISTORY = 6000      # столько токенов должно оставаться разговору, когда модели отданы полный каталог и все действия


def tight(ctx):
    """Полные подсказки не оставят разговору места (или не влезут вовсе): даём выжимку и только подходящие действия."""
    import json

    from . import engine, page, skills
    full = engine.tokens("\n\n".join((page.SYSTEM, skills.ABOUT, skills.IN_CHAT, page.TABLES)))
    return ctx - engine.ANSWER - full - engine.tokens(json.dumps(skills.schemas(), ensure_ascii=False)) < HISTORY


def opening(slow=False, ctx=None):
    """Начало любого разговора слово в слово: по нему движок узнаёт, что уже читал."""
    from . import page, persona, skills
    if slow:
        return persona.BRIEF
    about = skills.BRIEF if ctx and tight(ctx) else skills.ABOUT
    return "\n\n".join((page.SYSTEM, about, page.TABLES))


def fits_cache(ram, gb):
    """Прочитать файл заранее имеет смысл, если он не вытеснит из кэша всё остальное."""
    return 0 < gb <= max(ram, 1) * .5


def file_gb(path):
    try:
        return os.path.getsize(path) / 1024 ** 3
    except (OSError, TypeError):
        return 0.0


class Keeper(QObject):
    """Живёт в главном окне с самого запуска, даже если LOVI AI ещё ни разу не открывали."""

    used = Signal()         # к модели обратились (из любого потока и любого инструмента)

    def __init__(self, host):
        super().__init__(host)
        self.host, self.born = host, time.monotonic()
        self.spot = None        # где была мышь, когда проверяли в прошлый раз
        self.soon = QTimer(self)
        self.soon.setSingleShot(True)
        self.soon.timeout.connect(self.prepare)
        try:
            self.ram = store.memory_gb() or 0
        except Exception:
            self.ram = 0
        self.server = engine.shared()
        self.server.opening = opening
        self.sleep = QTimer(self)
        self.sleep.setSingleShot(True)
        self.sleep.timeout.connect(self.doze)
        self.used.connect(self.touch)
        self.server.touched = self.used.emit
        threading.Thread(target=self.server.tidy, daemon=True).start()
        self.reading = None     # (путь, отмена) идущего чтения файла
        self.read_at = {}       # путь -> когда файл прочитан целиком
        QTimer.singleShot(BOOT * 1000, self, lambda: self.prepare())

    # --- что и где ---
    def on(self):
        return bool(self.host.settings.get(KEY, False))

    def page(self):
        find = getattr(self.host, "llm_page", None)
        return find() if find else None

    def model(self):
        """Файл модели чата: выбранная, иначе первая скачанная; None — нечего готовить."""
        page = self.page()
        if page is not None:
            return page.models.path(page.model) if page.model else None
        settings = self.host.settings
        models = store.Store(settings.get("llm_folder") or None)
        key = settings.get("llm_model", "")
        path = models.path(key) if key else None
        if path:
            return path
        for model in catalog.models():
            path = models.path(model["key"])
            if path:
                return path
        return None

    def busy(self):
        page = self.page()
        return bool(page is not None and (page.reply.running or page.work.running
                                          or page.task or page.loading))

    def strong(self, path):
        return holds(self.ram, file_gb(path))

    def idle_seconds(self, path=None):
        """Сколько модель лежит в памяти без дела, прежде чем уйти."""
        path = path or self.server.model
        return SLEEP if self.on() and path and self.strong(path) else IDLE

    # --- подготовка ---
    def patience(self):
        """Сколько ещё подождать с фоновой загрузкой: запуск и движения человека важнее.

        На мышь смотрим раз в CALM и только пока ждём. Фильтр событий на всю программу здесь нельзя:
        он гонит через Python каждое событие, и окна открываются втрое дольше."""
        settle = self.born + SETTLE - time.monotonic()
        if settle > 0:
            return settle
        before, self.spot = self.spot, QCursor.pos()
        if before != self.spot:
            return CALM
        self.spot = None
        return 0

    def prepare(self):
        """Тихо подготовить модель: запуск программы, открыли LOVI AI, включили настройку."""
        if not self.on() or self.busy():
            return
        path = self.model()
        if not path:
            return
        wait = self.patience()
        if wait > 0:
            return self.soon.start(int(wait * 1000) + 50)
        if self.strong(path):
            self.server.warm(path, gentle=True)
            self.touch()
        elif fits_cache(self.ram, file_gb(path)) and not (self.server.alive and
                                                          self.server.model == path):
            self.read_ahead(path)

    def read_ahead(self, path):
        """Слабый ПК: файл модели в кэш системы, без загрузки в память движка."""
        if self.reading or time.monotonic() - self.read_at.get(path, -REREAD) < REREAD:
            return
        flag = threading.Event()
        self.reading = (path, flag)
        size = os.path.getsize(path)

        def job():
            try:
                if engine.prefetch(path, flag.is_set) >= size:
                    self.read_at[path] = time.monotonic()
            finally:
                self.reading = None

        threading.Thread(target=job, daemon=True).start()

    def stop_reading(self):
        reading = self.reading
        if reading:
            reading[1].set()

    # --- выгрузка ---
    def touch(self):
        """LOVI AI пользовались: отсчёт до выгрузки начинается заново."""
        if self.server.alive or self.server.warming():
            self.sleep.start(self.idle_seconds() * 1000)

    def doze(self):
        if self.busy() or self.server.busy():
            return self.touch()
        page = self.page()
        if page is not None:
            return page.unload()
        server = self.server

        def job():
            server.cool()
            with server.lock:
                if server.wire is None:
                    server.stop()

        threading.Thread(target=job, daemon=True).start()

    def away(self):
        """Окно свернули или спрятали в трей: модели в памяти делать нечего."""
        if self.on():
            return
        self.soon.stop()
        self.stop_reading()
        page = self.page()
        call = getattr(page, "call", None)
        if call is not None and call.clock.isActive():   # созвон с LOVI AI идёт и при свёрнутом окне
            return
        ears = getattr(page, "ears", None)
        if ears is not None and not self.host.settings.get("dictate_on"):   # и модели речи тоже
            ears.forget()
        if self.server.alive or self.server.warming():
            self.doze()

    def switched(self, on):
        """Переключатель в настройках: включили — готовим сразу, выключили — не держим."""
        if on:
            QTimer.singleShot(1500, self, self.prepare)
        else:
            self.stop_reading()
            if self.server.alive and not self.busy():
                self.sleep.start(IDLE * 1000)


def note(ram):
    """Подпись под переключателем: что именно он делает на этом компьютере."""
    if ram and ram < STRONG:
        return "Памяти меньше 16 ГБ: заранее читаю модель с диска, ждать 1–2 с"
    return "Включено: модель ждёт в памяти полчаса. Выключено: 2 минуты после ответа"
