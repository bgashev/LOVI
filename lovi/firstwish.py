"""Умные функции, которые человек отметил в установщике: качаем их сами, пока он осматривается.

Установщик кладёт рядом с настройками firstwish.json. Скачалось — вычёркиваем, пропал интернет или программу закрыли —
продолжим при следующем запуске. Файл пустой — удаляем."""
import json
import threading

from PySide6.QtCore import QObject, QTimer, Signal

from . import store
from .toolwork import Cancelled
from . import journal

NAMES = {"cutout": "Убрать фон с фото", "upscale": "Увеличить фото", "erase": "Стереть лишнее", "voice": "Отделить голос", "notes": "Распознать ноты",
         "analysis": "Разобрать песню", "speech": "Речь в текст", "llm": "LOVI AI"}
LATER = 6000            # мс после запуска: сперва окно, потом загрузки
RETRY = 5 * 60 * 1000


def place():
    return store.data_dir() / "firstwish.json"


def read():
    """Что ещё не скачано: [ключ]. Чужое и лишнее пропускаем."""
    try:
        data = json.loads(place().read_text(encoding="utf-8"))
        want = [k for k in data.get("want") or [] if k in NAMES and k != "llm"]
        return list(dict.fromkeys(want)) + ["llm"] * (data.get("llm") is True)
    except (OSError, ValueError, AttributeError, TypeError):
        return []


def write(left):
    try:
        if left:
            place().write_text(json.dumps({"want": [k for k in left if k != "llm"], "llm": "llm" in left}), encoding="utf-8")
        else:
            place().unlink(missing_ok=True)
    except OSError:
        pass


def loaders(key, settings):
    """[(готово ли уже, чем качать)] — качать(ход, прервано ли)."""
    from . import toolwork, voice
    if key == "cutout":
        return [(toolwork.model_ready, toolwork.fetch_model)]
    if key == "upscale":
        from .neural import upscaler
        return [(lambda: upscaler.ready(upscaler.DEFAULT), lambda p, c: upscaler.prepare(upscaler.DEFAULT, p, c))]
    if key == "erase":
        from .neural import inpaint
        return [(inpaint.ready, inpaint.prepare)]
    if key == "voice":
        return [(voice.ready, voice.fetch)]
    if key == "notes":
        from .omr import reading
        return [(reading.ready, reading.prepare)]
    if key == "analysis":
        from .analysis import beatnet, chordnet, notenet, pianonet, songnet
        return [(one.ready, one.fetch) for one in (beatnet, chordnet, notenet, pianonet, songnet)]
    from .llm import catalog
    from .llm import store as shop
    models = shop.Store(settings.get("llm_folder") or None)
    if key == "speech":
        from .analysis import words
        return [(lambda one=one: bool(models.path(one)), lambda p, c, one=one: models.download(one, p, c)) for one in words.needed("ru")]
    import psutil
    best = catalog.starter(psutil.virtual_memory().total / 2 ** 30, shop.fit)
    return [(lambda: bool(models.path(best)), lambda p, c: models.download(best, p, c))]


class Wish(QObject):
    moved = Signal(str, float)
    ended = Signal(str, bool)

    def __init__(self, host):
        super().__init__(host)
        self.host, self.left, self.key, self.share, self.running, self.outcome = host, read(), "", 0.0, False, ""
        self.stop = threading.Event()
        self.moved.connect(self.step)
        self.ended.connect(self.finished)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.start)
        if self.left:
            self.timer.start(LATER)

    @property
    def title(self):
        return NAMES.get(self.key, "")

    def start(self):
        if self.running or not self.left:
            return
        self.key, self.share, self.running, self.outcome = self.left[0], 0.0, True, ""
        threading.Thread(target=self.work, args=(self.key,), daemon=True).start()

    def work(self, key):
        good = False
        try:
            jobs = loaders(key, self.host.settings)
            for n, (ready, fetch) in enumerate(jobs):
                if not ready():
                    fetch(lambda share, *_, n=n: self.moved.emit(key, (n + float(share or 0)) / len(jobs)), self.stop.is_set)
            good = True
        except Cancelled:
            pass
        except Exception:                   # интернет пропал или место кончилось: попробуем позже, человеку не мешаем
            journal.note()
        try:
            self.ended.emit(key, good)
        except RuntimeError:
            pass                            # программу уже закрыли

    def step(self, key, share):
        self.share = share

    def finished(self, key, good):
        self.running, self.outcome = False, "done" if good else "stopped"
        if self.stop.is_set():
            return
        if good:
            self.left = [k for k in self.left if k != key]
            write(self.left)
        elif self.left and self.left[0] == key and len(self.left) > 1:
            self.left.append(self.left.pop(0))
        if self.left:
            self.timer.start(400 if good else RETRY)

    def cancel(self):
        """Крестик в списке дел: эту функцию больше сами не качаем, она спросит, когда понадобится."""
        gone = self.key
        self.stop.set()
        self.left = [k for k in self.left if k != gone]
        write(self.left)
        self.stop = threading.Event()

    def shutdown(self):
        self.stop.set()
        self.timer.stop()
