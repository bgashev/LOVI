"""«Найти музыку» в левой панели Cut: поиск, настроения, прослушать, «плюс» кладёт под ролик."""
import math
import threading

from PySide6.QtCore import QElapsedTimer, QEvent, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainterPath, QPen
from PySide6.QtWidgets import QLineEdit, QVBoxLayout, QWidget

from ..hotkey import art
from ..hotkey.board import blend
from ..hotkey.panel import LEFT
from ..pace import tune
from ..studio import face, text
from ..toolparts import painter
from ..voiceparts import cool
from ..widgets import T, reduced_motion
from . import tunes
from .ribbon import tall_time
from .theme import radius, strict


class Ask(QLineEdit):
    """Поле поиска. Ищем по Enter или по лупе: каталог просит не частить."""

    def __init__(self, words):
        super().__init__(words)
        self.setPlaceholderText("Жанр, инструмент")
        self.setAccessibleName("Найти музыку")
        self.setFixedHeight(42)
        self.setFont(face(13, 600))
        self.setTextMargins(38, 0, 12, 0)
        self.setFrame(False)
        self.dress()

    def dress(self):
        self.setStyleSheet(f"QLineEdit{{background:{cool().name()};color:{T['fg']};border:0;border-radius:21px;selection-background-color:{T['ac']}}}")

    def paintEvent(self, event):
        super().paintEvent(event)
        art.sign(painter(self), "find", QRectF(14, 12, 18, 18), T["ac" if self.hasFocus() else "mu"], 2)

    def mousePressEvent(self, event):
        if event.position().x() < 38:
            return self.returnPressed.emit()
        super().mousePressEvent(event)


class Moods(QWidget):
    """Готовые запросы, рядами по ширине панели."""
    picked = Signal(str)
    MORE = "Ещё"

    def __init__(self, now):
        super().__init__()
        self.now, self.hot, self.boxes, self.rows, self.all = now, None, [], 2, False
        self.setMouseTracking(True)

    def lay(self):
        """Свёрнуто — одна-две строки и «Ещё», выбранное всегда впереди. Развёрнуто — всё."""
        metrics, x, y, self.boxes = QFontMetricsF(face(12, 600)), 0.0, 0.0, []
        names = [name for name, _ in tunes.MOODS]
        if self.now in names and not self.all:
            names = [self.now, *(name for name in names if name != self.now)]
        size = lambda name: metrics.horizontalAdvance(name) + 24
        for n, name in enumerate(names):
            last = not self.all and y >= 36 * (self.rows - 1)
            spare = size(self.MORE) + 6 if last and n < len(names) - 1 else 0
            if x and x + size(name) + spare > self.width():
                if last:
                    self.boxes.append((self.MORE, QRectF(x, y, size(self.MORE), 30)))
                    break
                x, y = 0.0, y + 36
            self.boxes.append((name, QRectF(x, y, size(name), 30)))
            x += size(name) + 6
        if self.height() != y + 34:
            self.setFixedHeight(round(y + 34))

    def resizeEvent(self, _):
        self.lay()

    def hit(self, at):
        return next((name for name, box in self.boxes if box.contains(at)), None)

    def mouseMoveEvent(self, event):
        hot = self.hit(event.position())
        if hot != self.hot:
            self.hot = hot
            self.setCursor(Qt.PointingHandCursor if hot else Qt.ArrowCursor)
            self.update()

    def leaveEvent(self, _):
        self.hot = None
        self.update()

    def mousePressEvent(self, event):
        hit = self.hit(event.position())
        if hit and event.button() == Qt.LeftButton:
            if hit == self.MORE:
                self.all = True
                self.lay()
                return self.update()
            self.picked.emit(hit)

    def fold(self, now):
        """Выбрали или ищут словами: строка настроений уступает место найденному."""
        self.now, self.rows, self.all = now, 1, False
        self.lay()
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        for name, box in self.boxes:
            on = name == self.now
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]) if on else blend(cool(), T["fg"], .08 if name == self.hot else 0))
            p.drawRoundedRect(box, radius(15), radius(15))
            text(p, box, name, 12, T["on"] if on else T["fg"], 600)


class Rows(QWidget):
    """Найденное. Щелчок слушает, «плюс» кладёт на ленту."""
    TALL = 54
    GHOSTS = 5

    def __init__(self, finder):
        super().__init__()
        self.finder, self.hot, self.plus = finder, None, False
        self.setMouseTracking(True)
        self.clock = QTimer(self)
        tune(self.clock)
        self.clock.timeout.connect(self.update)
        self.time = QElapsedTimer()             # всё движение считаем по времени: на любом мониторе одинаково ровно
        self.time.start()
        self.was, self.rings = 0.0, {}          # прошлый кадр; песня -> [видимость кольца, показанная доля, угол]
        self.shown = 0.0                        # насколько проявился список после поиска

    def waiting(self):
        """Первая страница ещё ищется: на месте песен дышат их заготовки."""
        return self.finder.busy and not self.finder.found

    def fresh(self):
        self.shown = 1.0 if reduced_motion() else 0.0
        self.wake()

    def fit(self):
        rows = self.GHOSTS if self.waiting() else len(self.finder.found)
        self.setFixedHeight(max(1, rows * self.TALL + (44 if self.finder.more else 0)))
        self.wake()
        self.update()

    def wake(self):
        """Кадры нужны, пока что-то играет или качается."""
        busy = self.isVisible() and (self.finder.playing() or self.finder.buffering() or bool(self.finder.loading) or bool(self.rings)
                                     or self.finder.busy or bool(self.finder.found) and self.shown < 1)
        self.clock.start() if busy and not self.clock.isActive() else self.clock.stop() if not busy else None

    def showEvent(self, _):
        self.wake()

    def hideEvent(self, _):
        self.clock.stop()

    def box(self, n):
        return QRectF(0, n * self.TALL, self.width(), self.TALL - 4)

    def hit(self, at):
        n = int(at.y() // self.TALL)
        return n if 0 <= n < len(self.finder.found) + bool(self.finder.more) else None

    def mouseMoveEvent(self, event):
        n = self.hit(event.position())
        plus = n is not None and n < len(self.finder.found) and event.position().x() > self.width() - 42
        if (n, plus) != (self.hot, self.plus):
            self.hot, self.plus = n, plus
            self.setCursor(Qt.PointingHandCursor if n is not None else Qt.ArrowCursor)
            one = self.finder.found[n] if n is not None and n < len(self.finder.found) else None
            self.setToolTip("" if one is None else "Положить под ролик" if plus else one["name"] + ("\nВ описании ролика нужна подпись автора" if one["kind"] == "by" else "\nПодпись автора не нужна"))
            self.update()

    def leaveEvent(self, _):
        self.hot, self.plus = None, False
        self.update()

    def mouseReleaseEvent(self, event):
        n = self.hit(event.position())
        if n is None or event.button() != Qt.LeftButton:
            return
        if n >= len(self.finder.found):
            return self.finder.next()
        track = self.finder.found[n]
        at = event.position()
        if self.finder.now == track["id"] and at.y() > self.box(n).bottom() - 11 and 44 <= at.x() <= self.width() - 42:
            return self.finder.seek((at.x() - 50) / max(1, self.width() - 94))         # щелчок по полоске перематывает
        self.finder.add(track) if event.position().x() > self.width() - 42 else self.finder.listen(track)

    def paintEvent(self, event):
        p, seen, finder = painter(self), QRectF(event.rect()), self.finder
        now = self.time.elapsed() / 1000
        step, self.was = min(.05, max(0.0, now - self.was)), now
        if self.waiting():
            return self.paint_ghosts(p, now)
        if self.shown < 1:
            self.shown = min(1.0, self.shown + step / .5)
        for n, one in enumerate(finder.found):
            box = self.box(n)
            if not box.intersects(seen):
                continue
            hot, on = n == self.hot, finder.now == one["id"]
            p.setOpacity(1.0)
            if self.shown < 1:                  # найденное проявляется строка за строкой
                come = max(0.0, min(1.0, self.shown * 1.8 - min(n, 8) * .1))
                come = 1 - (1 - come) ** 3
                p.setOpacity(come)
                box.translate(0, (1 - come) * 10)
            if hot or on:
                p.setPen(Qt.NoPen)
                p.setBrush(blend(cool(), T["fg"], .05 if hot else 0))
                p.drawRoundedRect(box, radius(14), radius(14))
            spot = QRectF(8, box.center().y() - 16, 32, 32)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]) if on else blend(cool(), T["fg"], .10))
            share = finder.loading.get(one["id"])
            if share is None and on and finder.buffering():
                share = 0.0
            ring = self.ring(one["id"], share, step)
            inset = 3.5 * ring                  # кружок чуть отступает, кольцо проходит вокруг него
            p.drawEllipse(spot.adjusted(inset, inset, -inset, -inset))
            if ring > 0:
                self.paint_ring(p, spot, one["id"], ring, now)
            ink = QColor(T["on"] if on else T["fg"])
            c = spot.center()
            p.setPen(Qt.NoPen)
            p.setBrush(ink)
            if on and finder.playing():
                for x in (-5, 1.5):
                    p.drawRoundedRect(QRectF(c.x() + x, c.y() - 5.5, 3.5, 11), radius(1.2), radius(1.2))
            else:
                way = QPainterPath()
                way.moveTo(c.x() - 3.6, c.y() - 5.6)
                way.lineTo(c.x() + 5.6, c.y())
                way.lineTo(c.x() - 3.6, c.y() + 5.6)
                way.closeSubpath()
                p.drawPath(way)
            room = box.width() - 50 - 44
            text(p, QRectF(50, box.top() + 7, room, 18), one["name"], 12.5, T["fg"], 700, align=LEFT, elide=True)
            under = " · ".join(q for q in (tall_time(one["length"]) if one["length"] else "", one["who"]) if q)
            text(p, QRectF(50, box.top() + 26, room, 16), under, 11, T["mu"], 500, align=LEFT, elide=True)
            if on and finder.length() and share is None:
                line = QRectF(50, box.bottom() - 4, room, 2)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["line"]))
                p.drawRoundedRect(line, radius(1), radius(1))
                p.setBrush(QColor(T["ac"]))
                p.drawRoundedRect(QRectF(line.x(), line.y(), line.width() * min(1.0, finder.at() / finder.length()), 2), radius(1), radius(1))
            add = QRectF(box.right() - 37, box.center().y() - 14, 28, 28)
            if hot and self.plus:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["ac"]))
                p.drawEllipse(add)
            art.sign(p, "plus", add.adjusted(6, 6, -6, -6), T["on"] if hot and self.plus else T["fg" if hot else "mu"], 2.2)
        if finder.more:
            words = "Ищу" if finder.busy else "Показать ещё"
            wide = min(self.width(), QFontMetricsF(face(12.5, 700)).horizontalAdvance(words) + 36)
            box = QRectF((self.width() - wide) / 2, len(finder.found) * self.TALL + 4, wide, 36)
            p.setPen(Qt.NoPen)
            p.setBrush(blend(cool(), T["fg"], .08 if self.hot == len(finder.found) else 0))
            p.drawRoundedRect(box, radius(18), radius(18))
            if finder.busy:
                return self.paint_wave(p, box.center(), now, T["fg"])
            text(p, box, words, 12.5, T["fg"], 700)

    def ring(self, name, share, step):
        """Кольцо загрузки плавно приходит и уходит, а доля догоняет настоящую без рывков. Отдаёт видимость."""
        kept = self.rings.get(name)
        if kept is None:
            if share is None:
                return 0.0
            kept = self.rings[name] = [0.0, 0.0]
        still = reduced_motion()
        goal = 0.0 if share is None else 1.0
        kept[0] = goal if still else kept[0] + (goal - kept[0]) * (1 - math.exp(-step * (9 if goal else 7)))
        part = 1.0 if share is None and kept[1] > 0 else share or 0.0      # докачали: кольцо замыкается и тает
        kept[1] += (part - kept[1]) * (1.0 if still else 1 - math.exp(-step * 6))
        if share is None and kept[0] < .02:
            del self.rings[name]
            return 0.0
        return kept[0]

    def paint_ring(self, p, spot, name, seen, now):
        whole, part = p.opacity(), self.rings[name][1]
        line = spot.adjusted(.5, .5, -.5, -.5)
        p.setBrush(Qt.NoBrush)
        p.setOpacity(whole * seen * .22)
        p.setPen(QPen(QColor(T["ac"]), 2))
        p.drawEllipse(line)
        known = min(1.0, part * 8)                                   # пока доля неизвестна, дуга бежит; дальше перетекает в долю
        breath = .5 - .5 * math.cos(now * 2.6)
        long = (70 + 110 * breath) * (1 - known) + 360 * part * known
        start = 90 - ((now * 250 + 55 * math.sin(now * 2.6)) % 360) * (1 - known)
        p.setOpacity(whole * seen)
        p.setPen(QPen(QColor(T["ac"]), 2, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(line, round(start * 16), round(-long * 16))
        p.setOpacity(whole)

    def paint_wave(self, p, c, now, ink, bars=5, high=14):
        """Столбики звука, что ходят волной."""
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(ink))
        for n in range(bars):
            tall = high * (.55 if reduced_motion() else .28 + .72 * (.5 + .5 * math.sin(now * 5.2 - n * .75)) ** 1.4)
            p.drawRoundedRect(QRectF(c.x() + (n - (bars - 1) / 2) * 5.5 - 1.5, c.y() - tall / 2, 3, tall), 1.5, 1.5)

    def paint_ghosts(self, p, now):
        """Заготовки песен: по ним проходит мягкий свет, в первом кружке ходит звук."""
        still = reduced_motion()
        for n in range(self.GHOSTS):
            box = self.box(n)
            glow = 0.0 if still else max(0.0, math.sin(now * 2.4 - n * .55)) ** 2
            p.setOpacity(1 - n * .17)
            p.setPen(Qt.NoPen)
            p.setBrush(blend(cool(), T["fg"], .07 + .07 * glow))
            p.drawEllipse(QRectF(8, box.center().y() - 16, 32, 32))
            room = box.width() - 94
            p.drawRoundedRect(QRectF(50, box.top() + 11, room * (.74, .56, .82, .5, .66)[n % 5], 11), 5.5, 5.5)
            p.setBrush(blend(cool(), T["fg"], .05 + .05 * glow))
            p.drawRoundedRect(QRectF(50, box.top() + 30, room * (.38, .46, .3, .42, .34)[n % 5], 8), 4, 4)
            if n == 0:
                self.paint_wave(p, QRectF(8, box.center().y() - 16, 32, 32).center(), now, blend(cool(), T["fg"], .75))
        p.setOpacity(1)


class Note(QWidget):
    """Строки под списком: что случилось или откуда музыка."""

    def __init__(self):
        super().__init__()
        self.words = ""

    def tell(self, words):
        self.words = words
        self.fit()
        self.update()

    def resizeEvent(self, _):
        self.fit()

    def fit(self):
        high = QFontMetricsF(face(11.5, 500)).boundingRect(QRectF(0, 0, max(60, self.width() - 6), 400), Qt.TextWordWrap, self.words).height() if self.words else 0
        self.setFixedHeight(round(high) + 8)

    def paintEvent(self, _):
        text(painter(self), QRectF(3, 2, self.width() - 6, self.height()), self.words, 11.5, T["mu"], 500, align=Qt.AlignLeft | Qt.TextWordWrap)


class Finder(QWidget):
    """Весь поиск. Живёт у страницы, пока открыт Cut: вернулся к вкладке — найденное на месте."""
    came = Signal(int, object, object)          # номер поиска, (находки, есть ли ещё) или None, беда
    loaded = Signal(str, object, object)        # какая песня, путь или None, беда
    told = Signal(str, float)
    FROM = "Музыка: Openverse (Jamendo, Freesound, Викисклад) и Kevin MacLeod, incompetech.com. Это не музыка LOVI, лицензии указали авторы."

    def __init__(self, page):
        super().__init__()
        self.page, self.query, self.mood = page, "", ""
        self.found, self.more, self.sheet, self.turn, self.busy = [], False, 0, 0, False
        self.now, self.loading, self.want = "", {}, None          # что играет; что качается; какую поставить на ленту
        self.track = None                                         # песня, что звучит прямо из сети
        self.player = self.audio = None
        self.gone = threading.Event()
        body = QVBoxLayout(self)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(8)
        self.ask, self.moods, self.rows, self.note = Ask(""), Moods(""), Rows(self), Note()
        for one in (self.ask, self.moods, self.rows, self.note):
            body.addWidget(one)
        body.addStretch()
        self.note.tell(self.FROM)
        self.ask.returnPressed.connect(lambda: self.look(self.ask.text()))
        self.moods.picked.connect(self.feel)
        self.came.connect(self.got)
        self.loaded.connect(self.have)
        self.told.connect(self.part)

    def changeEvent(self, event):
        if event.type() == QEvent.PaletteChange:
            self.ask.dress()
        super().changeEvent(event)

    # --- поиск ---
    def feel(self, name):
        self.ask.clear()
        self.moods.fold(name)
        self.start(dict(tunes.MOODS)[name])

    def look(self, words):
        if words.strip():
            self.moods.fold("")
            self.start(words)

    def start(self, query):
        self.stop()
        self.query, self.found, self.more, self.sheet = query, [], False, 0
        self.rows.fit()
        self.next()

    def next(self):
        if self.busy and self.sheet:
            return
        self.turn += 1
        self.busy, self.sheet = True, self.sheet + 1
        turn, query, sheet = self.turn, self.query, self.sheet
        if sheet == 1:
            self.note.tell("")
        self.rows.fit()

        def run():
            try:
                answer, trouble = tunes.search(query, sheet), None
            except tunes.Trouble as error:
                answer, trouble = None, str(error)
            self.send(self.came, turn, answer, trouble)
        threading.Thread(target=run, daemon=True).start()

    def send(self, signal, *what):
        try:
            if not self.gone.is_set():
                signal.emit(*what)
        except RuntimeError:                                    # Cut закрыли, пока качалось
            pass

    def got(self, turn, answer, trouble):
        if turn != self.turn:
            return
        self.busy = False
        if trouble:
            self.sheet -= 1
            self.note.tell(trouble)
        else:
            if not self.found:
                self.rows.fresh()
            have = {one["id"] for one in self.found}
            self.found += [one for one in answer[0] if one["id"] not in have]
            self.more = answer[1]
            self.note.tell(self.FROM if self.found else "Ничего не нашлось. Попробуй проще: «фортепиано», «бодрая»")
        self.rows.fit()

    # --- послушать и взять ---
    def playing(self):
        return self.player is not None and self.player.playbackState() == self.player.PlaybackState.PlayingState

    def at(self):
        return self.player.position() / 1000 if self.player is not None else 0.0

    def length(self):
        return self.player.duration() / 1000 if self.player is not None else 0.0

    def listen(self, track):
        """Играет сразу: из файла, если уже скачана, иначе прямо из сети. Скачиваем только по «плюсу»."""
        if self.now == track["id"] and self.player is not None and self.player.source().isValid():
            self.player.pause() if self.playing() else self.sound()
            return self.rows.wake() or self.rows.update()
        self.stop()
        self.now = track["id"]
        path = tunes.place(track)
        if path.exists():
            self.open(QUrl.fromLocalFile(str(path)))
        else:
            self.track = track
            self.open(QUrl(track["link"]))

    def open(self, source):
        if self.player is None:
            from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
            self.player, self.audio = QMediaPlayer(self), QAudioOutput(self)
            self.player.setAudioOutput(self.audio)
            self.player.playbackStateChanged.connect(lambda _: (self.rows.wake(), self.rows.update()))
            self.player.mediaStatusChanged.connect(lambda _: (self.rows.wake(), self.rows.update()))
            self.player.errorOccurred.connect(self.broke)
        self.player.setSource(source)
        self.sound()

    def buffering(self):
        """Песня из сети ещё набирает запас: крутим колечко."""
        if self.player is None or self.track is None:
            return False
        status = self.player.mediaStatus()
        return status in (status.LoadingMedia, status.StalledMedia) or status == status.BufferingMedia and not self.player.position()

    def broke(self, *_):
        """Из сети не пошла (сайт не отдаёт потоком): качаем целиком и играем из файла."""
        track, self.track = self.track, None
        if track and self.now == track["id"]:
            self.player.stop()
            self.load(track)

    def seek(self, share):
        if self.length():
            self.player.setPosition(int(self.player.duration() * max(0.0, min(1.0, share))))
            self.rows.update()

    def sound(self):
        self.page.engine.pause()
        self.player.play()

    def add(self, track):
        self.want = track["id"]
        self.load(track)

    def load(self, track):
        name = track["id"]
        if name in self.loading:
            return
        self.loading[name] = 0.0
        self.rows.wake()

        def run():
            try:
                path, trouble = tunes.fetch(track, lambda share: self.send(self.told, name, share), self.gone.is_set), None
            except tunes.Trouble as error:
                path, trouble = None, str(error)
            self.send(self.loaded, name, path, trouble)
        threading.Thread(target=run, daemon=True).start()

    def part(self, name, share):
        if name in self.loading:
            self.loading[name] = share

    def have(self, name, path, trouble):
        self.loading.pop(name, None)
        if trouble:
            self.page.say(trouble)
            self.now, self.want = "" if self.now == name else self.now, None if self.want == name else self.want
        elif path:
            if self.want == name:
                self.want = None
                self.stop()
                self.page.take([path], ("sound", 0.0))
                QTimer.singleShot(900, self, lambda: self.page.say("Песня под роликом. Подпись автора — кнопкой «Скопировать подписи»") if tunes.credits([path]) else None)
            elif self.now == name and self.isVisible():
                self.open(QUrl.fromLocalFile(path))
        self.rows.wake()
        self.rows.update()

    def stop(self):
        self.now, self.track = "", None
        if self.player is not None:
            self.player.stop()
            self.player.setSource(QUrl())
        self.rows.wake()
        self.rows.update()

    def hideEvent(self, event):
        self.stop()
        super().hideEvent(event)

    def leave(self):
        self.gone.set()
        self.stop()


strict(Ask, Moods, Rows, Note)
