"""«Слушать из зала»: сцена с роялем, струнными и певцами, которые играют эти самые ноты.

Рисует страница lovi/hall (three.js, собирается из web/hall). Звук остаётся в плеере нот и идёт из
своего потока, поэтому картинка его не тормозит: сцена лишь узнаёт, какую секунду сейчас слышно."""
import json
from pathlib import Path

import numpy as np
from PySide6.QtCore import QEvent, Qt, QTimer, QUrl, Signal
from PySide6.QtWidgets import QVBoxLayout, QWidget

from .score import piano, strings

PAGE = Path(__file__).resolve().parents[1] / "hall" / "index.html"
FPS = 40


def ready():
    return PAGE.exists() and (PAGE.parent / "hall.js").exists()


def swell(wave, begin, seconds):
    """Громкость дорожки 40 раз в секунду, 0…1 относительно громких мест. wave — (N, 2) int16."""
    step = piano.RATE // FPS
    part = wave[int(begin * piano.RATE):]
    count = min(len(part) // step, int(seconds * FPS))
    if count < 2:
        return np.zeros(2, np.float32)
    out = np.empty(count, np.float32)
    for n in range(0, count, 2000):             # кусками: длинная песня не занимает лишнюю память
        block = part[n * step:min(count, n + 2000) * step].astype(np.float32)
        out[n:n + len(block) // step] = np.sqrt((block.reshape(-1, step * 2) ** 2).mean(axis=1))
    top = np.percentile(out, 96) if out.max() > 0 else 1
    return np.clip(out / max(top, 1e-6), 0, 1.2)


def pitch(wave, begin, seconds):
    """Высота голоса раз в 0.1 с, midi; nan — не поёт. Простая автокорреляция: нужен только голос, не ноты."""
    step, size = piano.RATE // 10, 4096
    mono = wave[int(begin * piano.RATE):int((begin + seconds) * piano.RATE)].astype(np.float32).mean(axis=1)[::2]
    step, rate = step // 2, piano.RATE / 2
    count = (len(mono) - size) // step
    out = np.full(max(0, count), np.nan, np.float32)
    if count < 10:
        return out
    loud = np.array([np.abs(mono[k * step:k * step + size:8]).mean() for k in range(count)])
    edge = np.percentile(loud, 90) * .22
    low, high = int(rate / 900), int(rate / 75)
    window = np.hanning(size).astype(np.float32)
    for k in np.flatnonzero(loud > edge):
        piece = mono[k * step:k * step + size]
        spec = np.fft.rfft((piece - piece.mean()) * window, 2 * size)
        line = np.fft.irfft(np.abs(spec) ** 2)[:high]
        if line[0] <= 0:
            continue
        line = line / line[0]
        best = low + int(np.argmax(line[low:] * np.linspace(1, .85, high - low)))
        if line[best] > .42:
            out[k] = 69 + 12 * np.log2(rate / best / 440)
    return out


WOMAN = 60.0                 # медиана голоса выше до первой октавы — скорее женский
WHO = {"auto": "Авто", "him": "Он", "her": "Она", "duet": "Дуэт", "trio": "Трио"}


def singers(wave, begin, seconds, who="auto"):
    """Кто поёт: [{"woman", "level": [40 раз в секунду]}]. wave — дорожка голоса (N, 2) int16.

    Дуэт слышен по высоте: фразы делятся на два далёких регистра, и у каждого певца свои фразы.
    Подпевка слышна по ширине: ведущий голос стоит посередине, хор — по бокам. Высокого тенора от женского голоса
    по высоте не отличить, поэтому who — кого поставил сам человек (ключ WHO)."""
    level = swell(wave, begin, seconds)
    heard = pitch(wave, begin, seconds)
    voiced = heard[~np.isnan(heard)]
    if not len(voiced):
        return []
    middle = float(np.median(voiced))
    # фразы: подряд звучащие места с короткими паузами
    phrases, start = [], None
    quiet = 0
    for k in range(len(heard) + 1):
        on = k < len(heard) and not np.isnan(heard[k])
        if on:
            start = k if start is None else start
            quiet = 0
        elif start is not None:
            quiet += 1
            if quiet > 5 or k == len(heard):
                row = heard[start:k + 1]
                row = row[~np.isnan(row)]
                if len(row) >= 5:
                    phrases.append((start, k - quiet + 1, float(np.median(row)), len(row)))
                start, quiet = None, 0
    two = None
    if len(phrases) >= 6:
        marks = np.repeat([p[2] for p in phrases], [p[3] for p in phrases])
        a, b = np.percentile(marks, 15), np.percentile(marks, 85)
        for _ in range(12):
            near = np.abs(marks - a) < np.abs(marks - b)
            if near.all() or not near.any():
                break
            a, b = marks[near].mean(), marks[~near].mean()
        share = float((np.abs(marks - a) < np.abs(marks - b)).mean())
        spread = np.mean(np.minimum(np.abs(marks - a), np.abs(marks - b)))
        if b - a > 8.5 and .18 < share < .82 and spread < (b - a) * .27:
            two = (float(a), float(b))
            # один певец с большим диапазоном поёт куплет низко, припев высоко; двое сменяют друг друга часто
            turns = [abs(p[2] - a) < abs(p[2] - b) for p in phrases]
            if who == "auto" and sum(x != y for x, y in zip(turns, turns[1:])) < len(turns) * .4:
                two = None
    side = (wave[:, 0].astype(np.int32) - wave[:, 1])[::16].astype(np.float32)
    mid = (wave[:, 0].astype(np.int32) + wave[:, 1])[::16].astype(np.float32)
    wide = float((side ** 2).mean() / max(1e-6, (mid ** 2).mean()))
    if two and who in ("auto", "duet"):
        out = []
        for low in (True, False):
            mask = np.zeros(len(level), np.float32)
            for start, end, high, _ in phrases:
                if (abs(high - two[0]) < abs(high - two[1])) == low:
                    mask[max(0, start * 4 - 4):end * 4 + 4] = 1
            out.append({"woman": (two[0] if low else two[1]) > WOMAN, "level": level * mask})
        if who == "duet":
            out[0]["woman"], out[1]["woman"] = False, True
        return out
    lead = {"woman": who == "her" or who != "him" and middle > WOMAN, "level": level}
    extra = {"him": 0, "her": 0, "duet": 1, "trio": 2}.get(who, 2 if wide > .16 else 0)
    # подпевают в громких местах — там, где бока и слышны
    soft = np.convolve(level, np.ones(61) / 61, "same")
    chorus = level * np.clip((soft - np.percentile(soft, 55)) / max(.05, float(np.ptp(soft)) * .3), 0, 1)
    return [lead] + [{"woman": not lead["woman"] if who == "duet" else bool(n % 2 == 0) or lead["woman"], "level": chorus} for n in range(extra)]


def scene(score, live, begin=0.0, voice=None, title="", artist="", who="auto"):
    """Всё, что нужно сцене. Секунды — те же, что в дорожках плеера."""
    notes, starts = [], None
    for hand, only in ((0, (True, False)), (1, (False, True))):
        line, starts = piano.events(score, live or None, only)
        notes += [(round(at + begin, 3), round(long, 3), midi, hand, round(loud, 2)) for at, long, midi, loud in line]
    if score.hall:              # педаль тянет звук, а пальцы уже ушли: держим клавишу не дольше доли
        most = 60 / score.bpm * 1.15
        notes = [(a, min(b, most), c, d, e) for a, b, c, d, e in notes]
    length = starts[-1] + begin + 1.5
    band = []
    if score.strings:
        when, _ = piano.clock(score, live or score.live)
        for key, line in strings.played(score, score.strings, when).items():
            part = next(p for p in score.strings if p.key == key)
            band.append({"key": key, "count": part.count,
                         "notes": [(round(a + begin, 3), round(b, 3), c, round(d, 2), int(e)) for a, b, c, d, e in line]})
    energy = np.zeros(int(length * FPS) + 2, np.float32)
    for at, _, _, _, loud in notes:
        k = int(at * FPS)
        if k < len(energy):
            energy[k] += loud
    energy = np.convolve(energy, np.hanning(2 * FPS + 1) / FPS, "same")
    energy = np.clip(energy / max(1e-6, np.percentile(energy, 95)), 0, 1)
    people = []
    if voice is not None:
        length = max(length, len(voice) / piano.RATE)
        people = [{"woman": bool(p["woman"]), "level": [round(float(v), 2) for v in p["level"]]}
                  for p in singers(voice, 0, len(voice) / piano.RATE, who)]
    return {"length": round(length, 2), "title": title, "artist": artist, "piano": sorted(notes), "band": band,
            "singers": people, "who": who if voice is not None else "", "energy": [round(float(v), 2) for v in energy]}


class Hall(QWidget):
    """Окно в зал поверх всего окна программы."""
    asked = Signal(str)         # play, close, seek=12.3
    failed = Signal(str)

    def __init__(self, parent, now):
        """now() → (секунда, играет ли)."""
        super().__init__(parent)
        from PySide6.QtWebEngineCore import QWebEngineSettings
        from PySide6.QtWebEngineWidgets import QWebEngineView
        self.now, self.data, self.alive = now, None, False
        self.setAttribute(Qt.WA_StyledBackground)
        self.setStyleSheet("background: #050304;")
        self.view = QWebEngineView(self)
        page = self.view.page()
        page.setBackgroundColor(Qt.black)
        page.settings().setAttribute(QWebEngineSettings.LocalContentCanAccessFileUrls, True)
        page.settings().setAttribute(QWebEngineSettings.WebGLEnabled, True)
        self.view.setContextMenuPolicy(Qt.NoContextMenu)
        self.view.titleChanged.connect(self.heard)
        page.renderProcessTerminated.connect(lambda *_: self.failed.emit("сцена закрылась сама: не хватило видеопамяти"))
        row = QVBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.view)
        self.beat = QTimer(self)
        self.beat.setInterval(200)
        self.beat.timeout.connect(self.tick)
        self.guard = QTimer(self)
        self.guard.setSingleShot(True)
        self.guard.setInterval(20000)
        self.guard.timeout.connect(lambda: self.alive or self.failed.emit("сцена не открылась на этой видеокарте"))
        parent.installEventFilter(self)

    def open(self, data):
        self.alive = False
        self.beat.stop()
        self.data = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        self.setGeometry(self.parent().rect())
        self.view.load(QUrl.fromLocalFile(str(PAGE)))
        self.show()
        self.raise_()
        self.view.setFocus()
        self.guard.start()

    def eventFilter(self, item, event):
        if item is self.parent() and event.type() == QEvent.Resize:
            self.setGeometry(item.rect())
        return False

    def heard(self, title):
        """Страница говорит с нами заголовком: так не нужен отдельный мост."""
        if not title.startswith("lovi:"):
            return
        word = title[5:].rpartition(":")[0]
        if word == "loaded":
            self.view.page().runJavaScript(f"show({self.data})")
            self.data = None
        elif word == "ready":
            self.alive = True
            self.beat.start()
            self.tick()
        elif word == "nogl":
            self.failed.emit("на этом компьютере выключена трёхмерная графика")
        else:
            self.asked.emit(word)

    def tick(self):
        at, on = self.now()
        self.view.page().runJavaScript(f"tick({at:.3f},{'true' if on else 'false'})")

    def leave(self):
        self.beat.stop()
        self.guard.stop()
        self.parent().removeEventFilter(self)
        self.hide()
        self.view.setPage(None)
        self.view.deleteLater()
        self.deleteLater()
