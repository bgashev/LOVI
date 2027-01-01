"""Темп: тянут ли окно прямо сейчас (тогда кадр и так рисуется целиком) и частота кадров."""
import time

from PySide6.QtCore import QObject, Qt
from PySide6.QtGui import QGuiApplication

CALM = .09   # секунд без нового размера: рука остановилась
_last = 0.0


def moved():
    global _last
    _last = time.monotonic()


def stretching() -> bool:
    return time.monotonic() - _last < CALM


# --- частота кадров -----------------------------------------------------------------------
SLOW, FAST = 16, 8    # мс на кадр: 60 и 120 в секунду
REST = 20.0           # столько секунд не пробуем быстрый кадр, если компьютер не успел


class _Beat(QObject):
    """Следит за своим таймером: не поспевает за быстрым кадром — возвращает обычный."""

    def __init__(self, timer):
        super().__init__(timer)
        self.timer, self.last, self.gap, self.until = timer, 0.0, 0.0, 0.0
        timer.timeout.connect(self.seen)

    def aim(self):
        fast = refresh() >= 100 and time.monotonic() >= self.until
        self.timer.setInterval(FAST if fast else SLOW)

    def seen(self):
        now = time.monotonic()
        gap, self.last = (now - self.last) * 1000, now
        if gap > 200:          # таймер стоял: это не нагрузка
            self.gap = 0.0
            if self.timer.interval() == SLOW:
                self.aim()
            return
        self.gap = gap if not self.gap else self.gap + (gap - self.gap) * .08
        if self.timer.interval() == FAST and self.gap > FAST * 1.45:
            self.until, self.gap = now + REST, 0.0
            self.timer.setInterval(SLOW)


def refresh() -> float:
    """Частота монитора; у нескольких берём самый быстрый."""
    try:
        return max((screen.refreshRate() for screen in QGuiApplication.screens()), default=60.0)
    except RuntimeError:        # монитор отключили прямо под руками
        return 60.0


def tune(timer):
    """Таймер анимации: 60 кадров в секунду, на быстром мониторе и компьютере — 120.

    Только для тех, кто считает движение по времени, а не по числу кадров."""
    beat = timer.findChild(_Beat)
    if beat is None:
        timer.setTimerType(Qt.PreciseTimer)   # обычный таймер на Windows ходит шагами по ~15 мс
        beat = _Beat(timer)
    beat.aim()
    return timer


def away() -> bool:
    """LOVI не на переднем плане: человек сидит в другой программе."""
    return QGuiApplication.applicationState() != Qt.ApplicationActive


def rest(timer, ms=200) -> bool:
    """Украшениям незачем крутиться, пока на них не смотрят. True — этот кадр пропустить.

    Только для окна самой LOVI: виджеты и Dock на рабочем столе живут, когда программа не активна."""
    if away():
        if not timer.property("resting"):
            timer.setProperty("resting", timer.interval())
        timer.setInterval(ms)
        return True
    was = timer.property("resting")
    if was:
        timer.setProperty("resting", 0)
        beat = timer.findChild(_Beat)
        if beat is not None:              # отдых — не нагрузка: замер темпа начинаем заново
            beat.gap, beat.last = 0.0, 0.0
            beat.aim()
        else:
            timer.setInterval(int(was))
    return False


def steady(timer):
    """Ровно 60: для движения, где шаг считается на кадр."""
    timer.setTimerType(Qt.PreciseTimer)
    timer.setInterval(SLOW)
    return timer
