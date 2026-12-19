"""Фоновая отрисовка листов PDF.

Тяжёлый лист (чертёж, тысячи векторных значков) разбирается долю секунды и больше. Раньше его рисовали прямо
в окне, и интерфейс замирал при каждой прокрутке и шаге масштаба. Теперь листы рисует отдельный поток со своей
копией документа, окно пока показывает то, что уже есть (прежняя картинка листа, растянутая под размер).

Очередь «новое — первым»: при быстрой прокрутке сперва рисуется то, что на экране, а не то, мимо чего пролетели.
Если поток не заработал (нет QtPdf, ошибка), Renderer сам переходит на рисование в окне, как раньше.
"""
import threading
from collections import deque

from PySide6.QtCore import QObject, QSize, Signal

BUDGET = 220 * 1024 * 1024      # сколько памяти держим под готовые картинки
QUEUE = 24                      # длиннее очередь не копим: самое старое выбрасывается


class Renderer(QObject):
    arrived = Signal(int)       # лист нарисован (в главном потоке)
    _back = Signal(object)      # из рабочего потока в главный

    def __init__(self, parent=None, main_doc=None, make_doc=None):
        super().__init__(parent)
        self.main_doc = main_doc
        self.make_doc = make_doc or self.default_doc
        self.path, self.version = "", 0
        self.cache, self.bytes = {}, 0      # (лист, ширина, высота, ratio·100) → QImage, по давности
        self.pending, self.busy = set(), None
        self.jobs = deque()
        self.cond = threading.Condition()
        self.alive, self.thread, self.failures = True, None, 0
        self._back.connect(self._arrive)

    @staticmethod
    def default_doc():
        from PySide6.QtPdf import QPdfDocument
        return QPdfDocument()

    @property
    def broken(self):
        return self.failures >= 2

    def reset(self, path, version):
        """Другой файл или новые правки: старые картинки и очередь не годятся."""
        with self.cond:
            self.jobs.clear()
            self.path, self.version = path, version
        self.pending.clear()
        self.cache.clear()
        self.bytes = 0

    def close(self):
        with self.cond:
            self.alive = False
            self.cond.notify_all()

    # --- запросы ---
    def get(self, page, width, height, ratio=1.0, low=False):
        """Готовая картинка точно такого размера или None (тогда она заказана, придёт сигналом arrived)."""
        key = (page, int(width), int(height), round(ratio * 100))
        image = self.cache.get(key)
        if image is not None:
            self.cache[key] = self.cache.pop(key)       # недавно нужное уходит в конец очереди на выброс
            return image
        if self.broken and self.main_doc is not None:
            image = self.main_doc.render(page, QSize(key[1], key[2]))
            self.store(key, image)
            return image
        self.ask(key, low)
        return None

    def stale(self, page):
        """Любая готовая картинка этого листа (другого размера): сгодится, пока резкая рисуется."""
        for key in reversed(list(self.cache)):
            if key[0] == page:
                return self.cache[key]
        return None

    def ask(self, key, low=False):
        with self.cond:
            if key == self.busy:
                return
            if key in self.pending:
                try:
                    self.jobs.remove(key)
                except ValueError:
                    return
            self.pending.add(key)
            (self.jobs.appendleft if low else self.jobs.append)(key)
            while len(self.jobs) > QUEUE:
                self.pending.discard(self.jobs.popleft())
            self.cond.notify()
        if self.thread is None:
            self.thread = threading.Thread(target=self.run, daemon=True, name="pdf-render")
            self.thread.start()

    # --- рабочий поток ---
    def run(self):
        doc, loaded = None, None
        while True:
            with self.cond:
                while not self.jobs and self.alive:
                    self.cond.wait()
                if not self.alive:
                    return
                key = self.jobs.pop()               # самое новое — первым
                self.busy = key
                path, version = self.path, self.version
            image = None
            try:
                if doc is None:
                    doc = self.make_doc()
                if loaded != (path, version):
                    doc.close()
                    doc.load(path)
                    loaded = (path, version)
                image = doc.render(key[0], QSize(key[1], key[2]))
            except Exception:
                image = None
            self._back.emit((key, version, image))

    # --- главный поток ---
    def _arrive(self, packet):
        key, version, image = packet
        self.pending.discard(key)
        if self.busy == key:
            self.busy = None
        if version != self.version:
            return
        if image is None or image.isNull():
            self.failures += 1
            if self.broken:
                self.arrived.emit(key[0])       # пусть окно перерисуется и возьмёт рисование на себя
            return
        self.failures = 0
        self.store(key, image)
        self.arrived.emit(key[0])

    def store(self, key, image):
        image.setDevicePixelRatio(key[3] / 100)
        self.cache[key] = image
        self.bytes += image.sizeInBytes()
        while self.bytes > BUDGET and len(self.cache) > 1:
            oldest = next(iter(self.cache))
            self.bytes -= self.cache.pop(oldest).sizeInBytes()
