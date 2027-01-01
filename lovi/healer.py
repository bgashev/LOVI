"""Самолечение: загрузчики обновляются сами, без новой версии LOVI.

Два повода: плановая проверка в фоне и сбой, похожий на то, что площадка что-то поменяла."""
import threading
import time

from . import engine, prober, updater

PAUSE = 600  # после сбоев не дёргаем PyPI чаще раза в десять минут


class Healer:
    def __init__(self):
        self.enabled = False   # включает окно: тумблер и только собранная программа
        self.checked = float("-inf")
        self.pending = ""      # скачано и проверено, ждёт конца загрузок
        self.fresh = ""        # что поставили последним, для строки в настройках
        self._one = threading.Lock()

    def heal(self, force=False, report=lambda text: None, planned=False) -> str:
        """Версии, если поставили новое, иначе пусто. force — кнопка «Обновить», planned — проверка по расписанию:
        она идёт и при выключенном самолечении."""
        with self._one:
            if self.pending:
                return self._apply()
            if not force:
                if not (self.enabled or planned) or time.monotonic() - self.checked < PAUSE:
                    return ""
                if not updater.outdated():
                    self.checked = time.monotonic()
                    return ""
            versions = updater.fetch(report)
            report("Проверяю…")
            updater.verify(updater.fresh_dir())
            self.checked = time.monotonic()
            self.pending = versions
            return self._apply()

    def _apply(self) -> str:
        def change():
            prober.drop()  # запасной процесс держит старые файлы
            updater.swap()
            updater.reload()

        if not engine.gate.alone(change):
            return ""  # идут загрузки: поставим, когда закончатся
        self.fresh, self.pending = self.pending, ""
        return self.fresh

    def quiet(self, report=lambda text: None, planned=False) -> str:
        """То же, но без ошибок наружу: лечение не должно ничего ломать."""
        try:
            return self.heal(False, report, planned)
        except Exception:
            self.checked = time.monotonic()
            return ""


healer = Healer()


def probe(url, settings) -> dict:
    """prober.probe, но после «протухшего» сбоя обновляемся и пробуем ещё раз."""
    try:
        return prober.probe(url, settings)
    except engine.Failure as exc:
        if not (exc.stale and healer.quiet()):
            raise
    return prober.probe(url, settings)


def run(job) -> list:
    """job.run с одной повторной попыткой после обновления."""
    try:
        return job.run()
    except engine.Failure as exc:
        if not (exc.stale and healer.enabled):
            raise
        job.on_update({"state": "Лечусь", "detail": "обновляю загрузчик", "progress": None})
        healed = healer.quiet()
        if job.cancel.is_set():
            raise engine.Cancelled() from None
        if not healed:
            raise
    job.note = ""
    return job.run()
