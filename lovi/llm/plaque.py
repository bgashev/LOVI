"""Плашка в разговоре по эталону «Линза», вариант «Полоса»: стеклянная карточка со значком шага,
тонкая полоса хода в цвете программы, цифры (процент, сколько прошло, сколько осталось) и готовые
файлы, где кнопки каждой строки лежат на общей капсуле."""
import math
import os
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (QColor, QDesktopServices, QFontMetrics, QPainter, QPainterPath,
                           QRadialGradient)
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .. import voiceparts
from ..widgets import T
from . import chips, dots, lens, miniplayer, resultparts
from .cards import kit
from .scan import ScanView

class Field(QWidget):
    """Пока инструмент работает — та же сетка точек, что у картинок и звука."""

    def __init__(self):
        super().__init__()
        self.value = 0.0
        self.born = time.monotonic()
        self.setFixedHeight(104)
        self.clock = QTimer(self)
        self.clock.setInterval(16)   # 60 к/с; точный таймер: обычный на Windows ходит шагами по ~15 мс
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.timeout.connect(self.update)

    def showEvent(self, event):
        self.clock.start()
        super().showEvent(event)

    def hideEvent(self, event):
        self.clock.stop()
        super().hideEvent(event)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        dots.paint(p, QRectF(self.rect()), self.value, time.monotonic() - self.born)


class SizeBar(QWidget):
    """Полоса «из чего состоит»: цветные куски по видам файлов."""

    def __init__(self, kinds):
        super().__init__()
        self.kinds = kinds
        self.setFixedHeight(10)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        total = sum(k[2] for k in self.kinds) or 1
        full = QRectF(self.rect())
        clip = QPainterPath()
        clip.addRoundedRect(full, 5, 5)
        p.setClipPath(clip)
        x = 0.0
        for _, color, size, _ in self.kinds:
            w = full.width() * size / total
            p.fillRect(QRectF(x, 0, max(w - 1, 1), full.height()), QColor(color))
            x += w


def disk_card(data, open_tool=None):
    from ..disk import scan as disk
    box = QWidget()
    lay = QVBoxLayout(box)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(6)
    head = QLabel(f"{os.path.basename(data['path'].rstrip(chr(92) + '/')) or data['path']} · "
                  f"{disk.human(data['size'])}, {data['files']} файлов")
    head.setStyleSheet("font-weight: 600;")
    head.setToolTip(data["path"])
    lay.addWidget(head)
    if data["kinds"]:
        lay.addWidget(SizeBar(data["kinds"]))
    for name, color, size, count in data["kinds"]:
        row = QHBoxLayout()
        row.setSpacing(8)
        dot = QLabel("●")
        dot.setStyleSheet(f"color: {color};")
        row.addWidget(dot)
        row.addWidget(QLabel(name), 1)
        row.addWidget(QLabel(disk.human(size)))
        lay.addLayout(row)
    for title, items in (("Тяжёлые папки", data.get("folders", [])),
                         ("Тяжёлые файлы", data.get("big", []))):
        if not items:
            continue
        cap = QLabel(title)
        cap.setObjectName("muted")
        lay.addWidget(cap)
        for path, size in items:
            row = QHBoxLayout()
            row.setSpacing(8)
            name = QLabel()
            name.setText(name.fontMetrics().elidedText(os.path.basename(path), Qt.ElideMiddle, 250))
            name.setToolTip(path)
            row.addWidget(name, 1)
            row.addWidget(QLabel(disk.human(size)))
            row.addWidget(lens.Round("folder", "Показать в папке",
                                     lambda _=False, p=path: QDesktopServices.openUrl(
                                         QUrl.fromLocalFile(p if os.path.isdir(p) else os.path.dirname(p))),
                                     28, "glass"))
            lay.addLayout(row)
    if "dupes" in data:
        lay.addWidget(resultparts.Dupes(data["dupes"]))
    elif os.path.isdir(data.get("path", "")):
        lay.addWidget(resultparts.FindDupes(data["path"], lambda g: data.__setitem__("dupes", g)))
    if data.get("denied"):
        lay.addWidget(QLabel(f"Не пустили в {data['denied']} мест: цифры могут быть чуть меньше"))
    if open_tool:
        lay.addWidget(lens.Capsule("Открыть LOVI Память", open_tool, "soft", "open"))
    return box


class Files:
    """Готовые файлы под плашкой: строки с кнопками, «до и после», «Послушать», заметки."""

    icons = False   # True: вместо капсул с подписью — круглые кнопки со значками

    def files_setup(self, box, compare=None, listen=None, disk_open=None, in_player=None):
        self.disk_open = disk_open
        self.in_player = in_player   # открыть файл в окне «LOVI Плеер»: in_player(путь, мс)
        self.players = {}
        self.listen = listen     # окно «Послушать»: listen([пути])
        self.compare = compare   # открыть окно «до / после»: compare(до, после)
        self.rows = QVBoxLayout()
        self.rows.setSpacing(6)
        box.addLayout(self.rows)
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setTextInteractionFlags(Qt.TextSelectableByMouse)
        box.addWidget(self.note)

    def show_files(self, made, state, error=True):
        while self.rows.count():
            self.rows.takeAt(0).widget().deleteLater()
        qr = made.get("qr") if state == "done" else None
        if qr and os.path.isfile(qr.get("png", "")):
            self.rows.addWidget(resultparts.QrCard(qr))   # код карточкой вместо трёх строк с файлами
        for path in [] if qr and os.path.isfile(qr.get("png", "")) else made.get("files", []):
            self.rows.addWidget(self.row(path))
            if path in self.players and state == "done":
                self.rows.addWidget(self.players[path])
        pair = made.get("compare")
        if pair and self.compare and state == "done" and all(os.path.exists(p) for p in pair):
            self.rows.addWidget(lens.Capsule("До и после", lambda: self.compare(*pair), "soft",
                                             "open"), 0, Qt.AlignLeft)
        if made.get("disk") and state == "done":
            self.rows.addWidget(disk_card(made["disk"], self.disk_open))
        tracks = [p for p in made.get("listen", []) if os.path.exists(p)]
        if tracks and self.listen and state == "done":
            self.rows.addWidget(lens.Capsule("Послушать", lambda: self.listen(tracks), "soft",
                                             "play"), 0, Qt.AlignLeft)
        text = "\n".join([*made.get("notes", []), made.get("error", "") if error else ""]).strip()
        self.note.setText(text)
        self.note.setVisible(bool(text))

    def row(self, path):
        there = os.path.exists(path)
        widget = QWidget()
        row = QHBoxLayout(widget)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        row.addWidget(chips.Badge(path))
        name = QLabel()
        name.setText(name.fontMetrics().elidedText(os.path.basename(path), Qt.ElideMiddle,
                                                   210 if self.icons else 240))
        name.setToolTip(path)
        row.addWidget(name, 1)
        if there and miniplayer.kind(path):   # слушать и смотреть прямо здесь
            row.addWidget(lens.Round("play", miniplayer.verb(path), lambda: self.watch(path), 30, "glass")
                          if self.icons else
                          lens.Capsule(miniplayer.verb(path), lambda: self.watch(path), "ink", "play"))
        if there:
            if self.icons:
                row.addWidget(lens.Round("open", "Открыть", lambda: self.reveal(path), 30, "glass"))
            elif not miniplayer.kind(path):
                row.addWidget(lens.Capsule("Открыть", lambda: self.reveal(path), "ink", "open"))
            row.addWidget(lens.Round("folder", "Показать в папке",
                                     lambda: self.reveal(os.path.dirname(path)), 30, "glass"))
        else:
            gone = QLabel("удалён")
            gone.setObjectName("muted")
            row.addWidget(gone)
        return widget

    def watch(self, path):
        """Плеер раскрывается под плашкой; ещё раз нажали — сворачивается."""
        old = self.players.pop(path, None)
        if old is not None:
            old.hide()
            old.deleteLater()
            return
        player = miniplayer.MiniPlayer(path, self.in_player)
        self.players[path] = player
        self.show_made(self.last)
        player.toggle()

    def reveal(self, path):
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))


def _size(path):
    try:
        size = os.path.getsize(path)
    except OSError:
        return ""
    for unit in ("Б", "КБ", "МБ", "ГБ"):
        if size < 1024 or unit == "ГБ":
            return f"{size:.0f} {unit}" if unit in ("Б", "КБ") else f"{size:.1f} {unit}".replace(".", ",")
        size /= 1024


def _clock(seconds):
    return kit.mmss(seconds)


class Mark(kit.Tile):
    """Иллюстрация шага в шапке: шар цвета программы под матовым стеклом."""

    def __init__(self):
        super().__init__("star")
        self.setFixedSize(44, 44)
        self.glyph = "star"

    def set(self, glyph):
        if glyph != self.glyph:
            self.glyph = glyph
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawImage(QRectF(-4, -4, 52, 52), voiceparts.badge(self.glyph))


class Bar(QWidget):
    """Полоса хода: тонкая дорожка и заливка цвета программы. Без ручки на конце — её не тянут,
    там только мягкое свечение. Пока процента нет, по дорожке бежит короткий блик."""

    def __init__(self):
        super().__init__()
        self.value = self.shown = 0.0
        self.born = time.monotonic()
        self.setFixedHeight(14)
        self.clock = QTimer(self)
        self.clock.setInterval(33)
        self.clock.timeout.connect(self.tick)

    def set(self, share):
        self.value = max(0.0, min(1.0, share))

    def tick(self):
        self.shown += (self.value - self.shown) * .18   # заливка догоняет плавно
        self.update()

    def showEvent(self, event):
        self.clock.start()
        super().showEvent(event)

    def hideEvent(self, event):
        self.clock.stop()
        super().hideEvent(event)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        track = QRectF(4, 4, self.width() - 8, 6)
        p.setPen(Qt.NoPen)
        p.setBrush(voiceparts.cool())
        p.drawRoundedRect(track, 3, 3)
        accent = QColor(T["ac"])
        t = time.monotonic() - self.born
        if self.shown < .005:   # ждём первый процент: блик бегает туда-сюда
            run = (t * .6) % 2
            x = track.left() + track.width() * (run if run < 1 else 2 - run) * .75
            soft = QColor(accent)
            soft.setAlphaF(.55)
            p.setBrush(soft)
            p.drawRoundedRect(QRectF(x, track.top(), track.width() * .25, 6), 3, 3)
            return
        end = track.left() + max(6.0, track.width() * self.shown)
        p.setBrush(accent)
        p.drawRoundedRect(QRectF(track.left(), track.top(), end - track.left(), 6), 3, 3)
        sheen = QColor(255, 255, 255, int(70 + 40 * (1 + math.sin(t * 3)) / 2))
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(track.left(), track.top(), end - track.left(), 6), 3, 3)
        p.save()
        p.setClipPath(clip)
        p.setBrush(sheen)
        p.drawRect(QRectF(track.left(), track.top(), end - track.left(), 2))
        p.restore()
        glow = QRadialGradient(QPointF(end - 2, track.center().y()), 9)
        halo = QColor(accent)
        halo.setAlphaF(.45)
        glow.setColorAt(0, halo)
        halo.setAlphaF(0)
        glow.setColorAt(1, halo)
        p.setBrush(glow)
        p.drawEllipse(QPointF(end - 2, track.center().y()), 9, 7)


class Facts(QWidget):
    """Цифры хода на одной капсуле: процент, сколько прошло, сколько примерно осталось."""

    def __init__(self):
        super().__init__()
        self.parts = []
        self.setFixedHeight(28)
        self.hide()

    def say(self, parts):
        if parts != self.parts:
            self.parts = parts
            wide = 20 + sum(QFontMetrics(lens.font(12, i == 0)).horizontalAdvance(text) + 22
                            for i, text in enumerate(parts)) if parts else 0
            self.setFixedWidth(max(0, wide))
            self.setVisible(bool(parts))
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        box = QRectF(self.rect())
        p.setPen(Qt.NoPen)
        p.setBrush(voiceparts.cool())
        p.drawRoundedRect(box, 14, 14)
        x = 12.0
        for index, text in enumerate(self.parts):
            if index:
                dot = QColor(T["mu"])
                dot.setAlphaF(.6)
                p.setPen(Qt.NoPen)
                p.setBrush(dot)
                p.drawEllipse(QPointF(x - 6, box.center().y()), 1.5, 1.5)
            font = lens.font(12, index == 0)
            p.setFont(font)
            p.setPen(QColor(T["fg" if index == 0 else "mu"]))
            wide = p.fontMetrics().horizontalAdvance(text)
            p.drawText(QRectF(x, 0, wide + 2, box.height()), Qt.AlignVCenter | Qt.AlignLeft, text)
            x += wide + 22


class Plaque(Files, kit.Card):
    """Плашка одного шага. progress() — ход работы, show_made() — состояние и файлы."""

    act = Signal(str)   # "stop" — остановить работу

    def __init__(self, made, compare=None, listen=None, disk_open=None, in_player=None):
        super().__init__("star", made.get("title", ""))
        self.last = made
        self.began = time.monotonic()
        self.share, self.caption = 0.0, ""
        old = self.tile
        self.tile = Mark()
        self.head.replaceWidget(old, self.tile)
        old.deleteLater()
        self.stop = kit.Glyph("stop", "Остановить", lambda: self.act.emit("stop"))
        self.acts = self.actions(self.stop)
        self.line = QWidget()
        meter = QVBoxLayout(self.line)
        meter.setContentsMargins(0, 2, 0, 0)
        meter.setSpacing(8)
        self.bar = Bar()
        meter.addWidget(self.bar)
        self.facts = Facts()
        meter.addWidget(self.facts, 0, Qt.AlignLeft)
        self.body.addWidget(self.line)
        self.scan = ScanView()
        self.body.addWidget(self.scan)
        self.clock = QTimer(self)   # «прошло» тикает и без новых процентов
        self.clock.setInterval(1000)
        self.clock.timeout.connect(self.count)
        self.files_setup(self.body, compare, listen, disk_open, in_player)
        self.show_made(made)

    def look(self, made):
        """Значок шага берём у «Нити»: у неё на каждый инструмент свой."""
        from . import chain
        key = next((entry.get("key") for entry in made.get("chain") or [] if entry.get("key")), None)
        if not key and made.get("plan"):
            key = made["plan"][0][0]
        return chain.look(key)[1] if key else "star"

    def progress(self, share, caption="", made=None):
        if made:
            self.title.put(made.get("title", ""))
        self.share = max(0.0, min(1.0, share))
        self.caption = caption.rstrip(" ·")
        self.bar.set(self.share)
        self.scan.set(self.share)
        self.count()

    def count(self):
        if (self.last or {}).get("state", "run") != "run":
            return
        spent = time.monotonic() - self.began
        parts = [f"{self.share * 100:.0f}%"] if self.share > 0 else []
        parts.append(f"прошло {_clock(spent)}")
        if .03 < self.share < 1 and spent > 3:
            parts.append(f"осталось ~{_clock(spent * (1 - self.share) / self.share)}")
        self.facts.say(parts)
        self.sub.put(self.caption or "Работаю")

    def show_made(self, made):
        self.last = made
        state = made.get("state", "run")
        self.tile.set(self.look(made))
        self.title.put(made.get("title", ""))
        scanning = state == "run" and bool(made.get("scan"))
        self.line.setVisible(state == "run" and not scanning)
        self.scan.setVisible(scanning)
        self.acts.setVisible(state == "run")
        if state == "run":
            self.clock.start()
            self.count()
        else:
            self.clock.stop()
            took = made.get("time", "")
            self.sub.put({"done": (f"Готово за {took}" if took else "Готово") + " · всё на этом компьютере",
                          "stop": "Остановил"}.get(state, "Не вышло"))
        self.show_files(made, state)
        self.note.setStyleSheet(f"color: {T['bad']};" if state == "fail" else "")

    def row(self, path):
        """Строка файла: значок, имя и размер, справа кнопки на одной капсуле."""
        there = os.path.exists(path)
        widget = Well()
        row = QHBoxLayout(widget)
        row.setContentsMargins(10, 6, 6, 6)
        row.setSpacing(10)
        row.addWidget(chips.Badge(path))
        names = QVBoxLayout()
        names.setSpacing(0)
        name = kit.Elide(os.path.basename(path), 13, True)
        name.setToolTip(path)
        names.addWidget(name)
        names.addWidget(kit.Elide(_size(path) if there else "удалён", 11, muted=True))
        row.addLayout(names, 1)
        if there:
            group = kit.Group()
            if miniplayer.kind(path):   # слушать и смотреть прямо здесь
                group.add(kit.Glyph("play", miniplayer.verb(path), lambda: self.watch(path), main=True))
            group.add(kit.Glyph("open", "Открыть", lambda: self.reveal(path)))
            group.add(kit.Glyph("folder", "Показать в папке", lambda: self.reveal(os.path.dirname(path))))
            row.addWidget(group)
        return widget


class Well(QWidget):
    """Светлый «колодец» под строкой файла."""

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(kit.inner())
        p.drawRoundedRect(QRectF(self.rect()), 16, 16)
