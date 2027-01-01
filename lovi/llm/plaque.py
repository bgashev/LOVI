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

from .. import pace
from .. import songname, voiceparts
from ..widgets import T
from . import chips, dots, lens, miniplayer, resultparts, roles, shots, trust
from .deed import Deed
from .diskcard import disk_card
from .cards import kit
from .scan import ScanView

# итог в заголовке готовой карточки: что получилось, а не что делалось
DONE = {
    "download": "Скачано", "convert": "Переведено", "compress": "Сжато", "trim": "Обрезано",
    "sound": "Звук обработан", "remove_voice": "Голос убран", "remove_background": "Фон убран",
    "upscale": "Увеличено", "erase_object": "Объект убран", "vectorize": "Вектор готов",
    "pdf_join": "PDF склеен", "pdf_split": "Листы достал", "pdf_pages": "Листы готовы",
    "pdf_rotate": "Листы повёрнуты", "pdf_stamp": "Надпись поставлена", "pdf_password": "Готово с паролем",
    "pdf_ocr": "Скан распознан", "scan_document": "Скан готов", "read_aloud": "Озвучено", "analyze_audio": "Звук разобран",
    "piano_notes": "Ноты готовы", "voice_style": "Голос обработан", "pdf_marks": "Листы оформлены", "make_qr": "QR-код готов", "draw": "Нарисовано",
    "video_edit": "Видео готово", "pack": "Запаковано", "unpack": "Распаковано",
    "transcribe": "Речь расшифрована", "photo_filter": "Фильтр наложен", "photo_adjust": "Фото поправлено",
    "doc_convert": "Документ готов", "edit_document": "Правки внесены", "make_document": "Документ готов",
    "cdr_export": "Вектор готов", "to_phone": "Отправлено", "clean_voice": "Голос чистый", "fill_photo": "Открыл Photo", "disk_usage": "Диск разобран",
}


class Field(QWidget):
    """Пока инструмент работает — та же сетка точек, что у картинок и звука."""

    def __init__(self):
        super().__init__()
        self.value = 0.0
        self.born = time.monotonic()
        self.setFixedHeight(104)
        self.clock = QTimer(self)
        pace.tune(self.clock)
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


class Files:
    """Готовые файлы под плашкой: строки с кнопками, «до и после», «Послушать», заметки."""

    icons = False   # True: вместо капсул с подписью — круглые кнопки со значками

    def files_setup(self, box, compare=None, listen=None, disk_open=None, in_player=None):
        self.disk_open = disk_open
        self.in_player = in_player   # открыть файл в окне «Плеер»: in_player(путь, мс)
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
            gone = self.rows.takeAt(0).widget()
            if isinstance(gone, Holder):
                gone.free()                    # плеер переживает перестройку строк
            gone.hide()
            gone.deleteLater()
        qr = made.get("qr") if state == "done" else None
        if qr and os.path.isfile(qr.get("png", "")):
            self.rows.addWidget(resultparts.QrCard(qr))   # код карточкой вместо трёх строк с файлами
        shutter = made.get("shutter")
        if shutter and state == "done" and all(os.path.exists(p) for p in shutter):
            from .erasecard import Shutter
            self.rows.addWidget(Shutter(*shutter))
        about = roles.of(made)
        for path in [] if qr and os.path.isfile(qr.get("png", "")) else made.get("files", []):
            line = self.row(path, about.get(path))
            if path in self.players and state == "done":
                line = Holder(line, self.players[path])     # плеер внутри своей строки: видно, что играет
            self.rows.addWidget(line)
        if made.get("trust") and state == "done":     # «Примерно» и «Придумано»; точное не помечаем
            self.rows.addWidget(trust.Badge(*made["trust"]))
        pair = made.get("compare")
        if pair and self.compare and state == "done" and all(os.path.exists(p) for p in pair):
            self.rows.addWidget(lens.Capsule("До и после", lambda: self.compare(*pair), "soft",
                                             "open"), 0, Qt.AlignLeft)
        if made.get("disk") and state == "done":
            self.rows.addWidget(disk_card(made["disk"], self.disk_open))
        text = "\n".join([*made.get("notes", []), made.get("error", "") if error else ""]).strip()
        self.note.setText(text)
        self.note.setVisible(bool(text))
        self.fit_note()

    def fit_note(self):
        """Многострочной подписи нужна своя высота, иначе нижние строки режутся краем плашки."""
        if self.note.text() and self.note.width() > 60:
            high = self.note.heightForWidth(self.note.width())
            if high != self.note.minimumHeight():
                self.note.setMinimumHeight(high)
        elif not self.note.text():
            self.note.setMinimumHeight(0)

    def pictures(self):
        return [p for p in (getattr(self, "last", None) or {}).get("files", []) if shots.shown(p)]

    def row(self, path, role=None):
        """Строка файла: значок, имя и размер, справа кнопки на одной капсуле.

        role — (значок, что это): тогда крупно написано «Только голос», а имя файла уходит в подпись."""
        there = os.path.exists(path)
        widget = Well()
        row = QHBoxLayout(widget)
        row.setContentsMargins(10, 6, 6, 6)
        row.setSpacing(10)
        if there and shots.shown(path):         # фото и видео показываем картинкой: нажал — открылось крупно
            row.addWidget(shots.Shot(path, 54, self.pictures, 13))
        else:
            row.addWidget(chips.Badge(path, icon=role[0] if role else None,
                                      quiet=bool(role) and role[1] == roles.ORIGINAL[1]))
        names = QVBoxLayout()
        names.setSpacing(0)
        size = _size(path) if there else "удалён"
        name = kit.Elide(role[1], 14, bold=True) if role else kit.FileName(songname.short(path), 13)
        name.setToolTip(path)
        names.addWidget(name)
        under = kit.Elide(f"{size} · {songname.short(path)}" if role else size, 11, muted=True)
        under.setToolTip(path)
        names.addWidget(under)
        widget.setAccessibleName(f"{role[1]}: {os.path.basename(path)}" if role else os.path.basename(path))
        row.addLayout(names, 1)
        if there:
            group = kit.Group()
            if miniplayer.kind(path):   # слушать и смотреть прямо здесь
                group.add(kit.Glyph("play", miniplayer.verb(path), lambda: self.watch(path), main=True))
            group.add(kit.Glyph("open", "Открыть", lambda: self.reveal(path)))
            group.add(kit.Glyph("folder", "Показать в папке", lambda: self.reveal(os.path.dirname(path))))
            row.addWidget(group)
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
        self.setFixedSize(52, 52)   # картинка 52×52 с тенью и шаром: целиком, без обрезки краёв
        self.glyph = "star"

    def set(self, glyph):
        if glyph != self.glyph:
            self.glyph = glyph
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawImage(QRectF(0, 0, 52, 52), voiceparts.badge(self.glyph))


class Bar(QWidget):
    """Полоса хода: тонкая дорожка и заливка цвета программы. Без ручки на конце — её не тянут,
    там только мягкое свечение. Пока процента нет, по дорожке бежит короткий блик."""

    def __init__(self):
        super().__init__()
        self.value = self.shown = 0.0
        self.born = time.monotonic()
        self.setFixedHeight(14)
        self.clock = QTimer(self)
        pace.tune(self.clock)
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
        self.marks = set()   # какие доли уже приходили: по двум-трём ступенькам срок не угадать
        old = self.tile
        old.hide()                 # старая плитка не успевает нарисоваться до удаления
        self.tile = Mark()
        self.head.replaceWidget(old, self.tile)
        old.deleteLater()
        self.stop = kit.Glyph("stop", "Остановить", lambda: self.act.emit("stop"))
        self.acts = self.actions(self.stop)
        self.line = QWidget()
        meter = QVBoxLayout(self.line)
        meter.setContentsMargins(0, 2, 0, 0)
        meter.setSpacing(8)
        self.deed = Deed()      # ход работы на самом файле; нечего показать — обычная полоса
        meter.addWidget(self.deed)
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
        self.bar.setVisible(not (made.get("state", "run") == "run" and self.deed.begin(made.get("key", ""), made.get("src", ""))))
        self.deed.setVisible(not self.bar.isVisibleTo(self.line))
        self.show_made(made)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit_note()

    def look(self, made):
        """Значок шага берём у «Нити»: у неё на каждый инструмент свой."""
        from . import chain
        key = made.get("key") or next((entry.get("key") for entry in made.get("chain") or [] if entry.get("key")), None)
        if not key and made.get("plan"):
            key = made["plan"][0][0]
        return chain.look(key)[1] if key else "star"

    def progress(self, share, caption="", made=None):
        if made:
            self.title.put(made.get("title", ""))
        self.share = max(0.0, min(1.0, share))
        self.marks.add(round(self.share, 3))
        self.caption = caption.rstrip(" ·")
        self.bar.set(self.share)
        self.deed.set(self.share)
        self.scan.set(self.share)
        self.count()

    def count(self):
        if (self.last or {}).get("state", "run") != "run":
            return
        spent = time.monotonic() - self.began
        parts = [f"{self.share * 100:.0f}%"] if self.share > 0 else []
        parts.append(f"прошло {_clock(spent)}")
        if .03 < self.share < 1 and spent > 3 and len(self.marks) > 3:
            parts.append(f"осталось ~{_clock(spent * (1 - self.share) / self.share)}")
        self.facts.say(parts)
        self.sub.put(self.caption or "Работаю")

    def show_made(self, made):
        self.last = made
        state = made.get("state", "run")
        self.tile.set(self.look(made))
        title = made.get("title", "")
        if state == "done":
            title = DONE.get(made.get("key", ""), title)
            last = [step.get("key") for step in made.get("chain") or [] if step.get("state") == "done"]
            if len(last) > 1:            # цепочка: итог — это последний шаг, а не первый
                title = DONE.get(last[-1], title)
        self.title.put(title)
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

class Well(QWidget):
    """Светлый «колодец» под строкой файла."""
    bare = False

    def paintEvent(self, _):
        if self.bare:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(kit.inner())
        p.drawRoundedRect(QRectF(self.rect()), 16, 16)


class Holder(Well):
    """Строка файла вместе с раскрытым плеером."""

    def __init__(self, line, player):
        super().__init__()
        self.player = player
        line.bare = True
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 10)
        box.setSpacing(2)
        box.addWidget(line)
        box.addWidget(player, 0, Qt.AlignHCenter)
        player.show()

    def free(self):
        self.layout().removeWidget(self.player)
        self.player.setParent(None)
