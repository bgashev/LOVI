"""Темп проекта: окно «Темп» и автоопределение по звуку.

Определение берёт тот же слух, что и «Анализ звука» (удары по низу и всей полосе, самоподобие пульса),
только на смешанных дорожках проекта и без нейросетей: быстро, секунды на несколько минут звука.
"""
import threading
import time

import numpy as np
from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import QApplication, QDialog, QDoubleSpinBox, QHBoxLayout, QLabel, QVBoxLayout

from ..analysis import dsp, rhythm
from ..parts import font
from ..widgets import T, button

LOW, HIGH = 30.0, 300.0
LISTEN = 150            # хватает первых двух с половиной минут
DEFAULT = 120.0


class TooShort(Exception):
    pass


def detect(audio):
    """audio — (2, N) при 44100 Гц. Вернёт (темп, [другие вероятные: вдвое медленнее и вдвое быстрее])."""
    if audio is None or audio.shape[-1] < 8 * dsp.RATE:
        raise TooShort("нужно хотя бы 8 секунд звука")
    mono = audio[:, :LISTEN * dsp.RATE].mean(axis=0).astype(np.float32)
    if np.abs(mono).max() < 1e-3:
        raise TooShort("в дорожках тишина")
    env, thump = dsp.onsets(dsp.halve(mono))
    bpm, other, _, _ = rhythm.tempo(env)
    bpm = round(float(bpm), 1)
    alts = []
    for value in (other, bpm / 2, bpm * 2):
        if value is not None and LOW <= value <= HIGH and abs(value - bpm) > bpm * .03 \
                and all(abs(value - x) > x * .03 for x in alts):
            alts.append(round(float(value), 1))
    return bpm, sorted(alts)


class Finder(QObject):
    """Слушает в фоновом потоке, чтобы окно не замирало."""
    done = Signal(object, str)

    def start(self, source):
        threading.Thread(target=self.work, args=(source,), daemon=True, name="tempo").start()

    def work(self, source):
        try:
            answer = (detect(source()), "")
        except TooShort as why:
            answer = (None, str(why))
        except Exception:
            answer = (None, "не удалось определить темп")
        try:
            self.done.emit(*answer)
        except RuntimeError:        # окно уже закрыли
            pass


def text(value):
    return f"{value:.1f}".replace(".", ",").rstrip("0").rstrip(",")


class TempoDialog(QDialog):
    """Крупное число, шаги ±1, ½ и ×2, «Тап» и «Определить по звуку»."""

    def __init__(self, parent, bpm, source=None):
        super().__init__(parent)
        self.setWindowTitle("Темп")
        self.setStyleSheet(f"QDialog {{ background: {T['bg']}; }}")
        self.setFixedWidth(400)
        self.source, self.taps, self.found = source, [], None
        self.finder = Finder(self)
        self.finder.done.connect(self.heard)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 22, 26, 22)
        lay.setSpacing(14)
        caption = QLabel("УДАРОВ В МИНУТУ")
        caption.setAlignment(Qt.AlignCenter)
        caption.setFont(font(11, True))
        caption.setStyleSheet(f"color: {T['mu']}; letter-spacing: 2px; background: transparent;")
        lay.addWidget(caption)

        row = QHBoxLayout()
        row.setSpacing(10)
        self.minus = button("−", "soft", lambda: self.step(-1))
        self.plus = button("+", "soft", lambda: self.step(1))
        for item in (self.minus, self.plus):
            item.setFixedSize(46, 46)
            item.setFont(font(20, True))
        self.spin = QDoubleSpinBox()
        self.spin.setRange(LOW, HIGH)
        self.spin.setDecimals(1)
        self.spin.setValue(bpm)
        self.spin.setButtonSymbols(QDoubleSpinBox.NoButtons)
        self.spin.setAlignment(Qt.AlignCenter)
        self.spin.setFont(font(46, True))
        self.spin.setStyleSheet(f"QDoubleSpinBox {{ background: {T['card']}; border: 1.5px solid {T['line']}; "
                                f"border-radius: 18px; color: {T['fg']}; padding: 4px 10px; }}"
                                f"QDoubleSpinBox:focus {{ border: 1.5px solid {T['ac']}; }}")
        self.spin.setFixedHeight(76)
        row.addWidget(self.minus)
        row.addWidget(self.spin, 1)
        row.addWidget(self.plus)
        lay.addLayout(row)

        quick = QHBoxLayout()
        quick.setSpacing(8)
        self.half = button("½", "soft", lambda: self.scale(.5))
        self.twice = button("×2", "soft", lambda: self.scale(2))
        self.tap = button("Тап", "soft", self.tapped)
        self.auto = button("Определить по звуку", "soft", self.listen)
        for item in (self.half, self.twice, self.tap):
            item.setFixedHeight(38)
            quick.addWidget(item, 1)
        lay.addLayout(quick)
        self.auto.setFixedHeight(42)
        lay.addWidget(self.auto)

        self.note = QLabel("")
        self.note.setWordWrap(True)
        self.note.setMinimumHeight(40)
        self.note.setFont(font(12, False))
        self.note.setStyleSheet(f"color: {T['mu']}; background: transparent;")
        lay.addWidget(self.note)
        self.offers = QHBoxLayout()
        self.offers.setSpacing(8)
        lay.addLayout(self.offers)

        foot = QHBoxLayout()
        foot.setSpacing(10)
        cancel = button("Отмена", "soft", self.reject)
        ok = button("Готово", "acc", self.accept)
        for item in (cancel, ok):
            item.setFixedHeight(42)
        foot.addWidget(cancel, 1)
        foot.addWidget(ok, 1)
        lay.addLayout(foot)

        if source is None:
            self.auto.setEnabled(False)
            self.note.setText("Добавь звук в дорожки, и темп определится сам. Пока можно ввести его или отстучать «Тапом».")
        else:
            QTimer.singleShot(0, lambda: self.listen(first=True))
        self.spin.selectAll()

    def value(self):
        return round(self.spin.value(), 1)

    def put(self, value):
        self.spin.setValue(max(LOW, min(HIGH, value)))

    def step(self, delta):
        self.put(self.value() + delta)

    def scale(self, factor):
        value = self.value() * factor
        if LOW <= value <= HIGH:
            self.put(value)

    def tapped(self):
        """Отстукай пульс: темп считается по последним ударам."""
        now = time.monotonic()
        if self.taps and now - self.taps[-1] > 2.5:
            self.taps = []
        self.taps = (self.taps + [now])[-8:]
        if len(self.taps) >= 2:
            self.put(60 / ((self.taps[-1] - self.taps[0]) / (len(self.taps) - 1)))
            self.note.setText(f"Тап: {len(self.taps)} · продолжай, пока цифра не успокоится")

    # --- определение по звуку ---
    def listen(self, first=False):
        self.first = first
        self.auto.setEnabled(False)
        self.auto.setText("Слушаю…")
        self.note.setText("Слушаю дорожки…")
        self.finder.start(self.source)

    def heard(self, found, problem):
        self.auto.setEnabled(True)
        self.auto.setText("Определить по звуку")
        self.clear_offers()
        if found is None:
            self.note.setText(problem.capitalize() + ". Введи темп или отстучи «Тапом».")
            return
        bpm, alts = found
        self.found = bpm
        if self.first and abs(self.value() - DEFAULT) < .05:
            self.put(bpm)                    # темп ещё не трогали: подставляем найденный
            self.note.setText(f"Определил по звуку: {text(bpm)}. Если кажется, что вдвое быстрее или медленнее, "
                              "выбери ниже.")
        else:
            self.note.setText(f"По звуку вышло {text(bpm)}.")
            self.offer(bpm)
        for value in alts:
            self.offer(value)

    def offer(self, value):
        chip = button(text(value), "soft", lambda value=value: self.put(value))
        chip.setFixedHeight(34)
        chip.setToolTip("Взять этот темп")
        self.offers.addWidget(chip)

    def clear_offers(self):
        while self.offers.count():
            item = self.offers.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()

    def done(self, result):
        self.finder.blockSignals(True)
        super().done(result)
