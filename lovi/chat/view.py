"""Холсты «Messenger»: список людей и переписка. Всё рисуется само, пузыри — по размеру содержимого."""
import math
import os
import random
import time

from PySide6.QtCore import QPointF, QRectF, QSize, QTimer, Qt, Signal
from PySide6.QtGui import (QLinearGradient, QColor, QFont, QFontMetricsF, QImageReader, QPainter, QPainterPath, QPen, QPixmap, QTextCharFormat, QTextLayout, QTextOption)
from PySide6.QtWidgets import QWidget

from .. import pace
from ..haze import puff
from ..home import draw_thing
from . import article, marks, picker, polls, spoil, stick, stickers, todo
from . import fmt, links
from . import reel
from ..convert import AUDIO_TYPES as AUDIO, VIDEO_TYPES as VIDEO
from ..studio import face, text
from ..toolparts import painter
from ..widgets import T
from .draw import icon, mix, square
from .engine import REACTIONS
from .sound import bars

ROW = 56
GLYPHS = "▚▞◆◇0123456789ABCDEF#%&"


CLOSE = .65     # секунд: пауза под дымок и съезжание


def clock(ts):
    return time.strftime("%H:%M", time.localtime(ts))


def rect_path(box):
    path = QPainterPath()
    path.addRect(box)
    return path


def weight(size):
    for unit in ("Б", "КБ", "МБ"):
        if size < 1024:
            return f"{size:.0f} {unit}" if unit != "МБ" or size >= 10 else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} ГБ"


def left(seconds):
    """Сколько осталось качать."""
    seconds = int(seconds) + 1
    if seconds < 60:
        return f"{seconds} с"
    return f"{seconds // 60} мин" if seconds < 3600 else f"{seconds // 3600} ч {seconds % 3600 // 60} мин"


def about_review(message):
    name = message.get("name", "")
    return "Правки по звуку" if name == "Голосовое" or name.lower().endswith(AUDIO) else "Правки по видео"


def brief(message):
    """Строка под именем в списке."""
    if not message:
        return "Пока пусто"
    kind = message["kind"]
    if kind == "notice":
        if message["side"] == "key":
            return "Новый ключ: сверь значки"
        return f"Исчезают {message['text']}" if message["side"] == "burn" and message["text"] != "выключены" else (
            "Больше не исчезают" if message["side"] == "burn" else "Нужно обновление")
    if message.get("spoiler"):
        return ("Вы: " if message["me"] else "") + "Спойлер"
    said = spoil.mask(message.get("text", ""))
    site = kind == "text" and links.only(message.get("text", ""))
    if site:
        return ("Вы: " if message["me"] else "") + f"Ссылка · {site}"
    if message.get("marks"):
        return ("Вы: " if message["me"] else "") + f"Правки на фото · {len(message['marks'])}"
    words = {"text": said.replace("\n", " "), "voice": "Голосовое", "photo": "Фото",
             "sticker": "Стикер",
             "list": "Чек-лист: " + message.get("title", ""),
             "poll": "Опрос: " + message.get("title", ""),
             "review": f"{about_review(message)} · {len(message.get('items', ()))}",
             "article": "Статья: " + article.parts(said)[0] if kind == "article" else "",
             "file": message.get("name", "Файл"), "tool": message.get("title", "Инструмент")}[kind]
    who = "Вы: " if message["me"] else message["who"] + ": " if message.get("who") else ""
    return who + words


def quoted(message):
    """Что показать в цитате."""
    if not message:
        return "Сообщение удалено"
    if message["kind"] == "sticker" and not message.get("spoiler"):
        return "Стикер · " + stickers.name(message.get("sticker", ""))
    return brief(dict(message, me=False))


def device(name):
    return "lap" if any(w in name.lower() for w in ("book", "laptop", "ноут")) else "desk"


def my_photo():
    """Своё фото из LOVI ID или None: тогда на плитке значок компьютера."""
    try:
        from ..account import face as photos, session
        return photos.picture() if session.signed_in() else None
    except Exception:                                        # профиль не прочитался: просто значок
        return None


def avatar(p, box, name, online, ground, group=False, photo=None):
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(T["soft"]))
    p.drawRoundedRect(box, 14, 14)
    if photo is not None and not photo.isNull():
        shape = QPainterPath()
        shape.addRoundedRect(box, 14, 14)
        p.save()
        p.setClipPath(shape)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        draw = p.drawPixmap if isinstance(photo, QPixmap) else p.drawImage
        side = min(photo.width(), photo.height())            # квадрат из середины, чтобы лицо не растянуть
        draw(box, photo, QRectF((photo.width() - side) / 2, (photo.height() - side) / 2, side, side))
        p.restore()
    else:
        icon(p, "users" if group else device(name), square(box.center().x(), box.center().y(), 21), T["fg" if online else "mu"])
    if online:
        p.setPen(QPen(QColor(ground), 2.5))
        p.setBrush(QColor(T["ok"]))
        p.drawEllipse(square(box.right() - 2, box.bottom() - 2, 11))


class People(QWidget):
    picked = Signal(str)
    asked = Signal(str, object)          # правая кнопка по собеседнику
    manual = Signal()                    # «Подключить по IP» на пустом списке

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.rows, self.places, self.current, self.over = [], [], None, None
        self.muted, self.teams = set(), set()
        self.go, self.hot = QRectF(), False
        self.clock = QTimer(self)
        self.clock.setInterval(50)
        self.clock.timeout.connect(lambda: pace.rest(self.clock, 250) or self.update())

    def seeking(self):
        return [r[0] for r in self.rows] == ["seek"]

    def fill(self):
        """Высота: по строкам; пока ищем, во всё окно списка."""
        if self.seeking():
            room = self.parentWidget().height() if self.parentWidget() else 0
            return self.setFixedHeight(max(250, room))
        self.setFixedHeight(sum(26 if r[0] == "head" else ROW for r in self.rows) + 4)

    def showEvent(self, _):
        if self.seeking():
            self.clock.start()

    def hideEvent(self, _):
        self.clock.stop()

    def show_rows(self, rows, current):
        """rows: ("head", подпись) или ("peer", id, имя, в сети, строка, время, непрочитанные) или ("old", имя)."""
        self.rows, self.current = rows, current
        self.fill()
        if self.seeking() and self.isVisible():
            self.clock.start()
        elif not self.seeking():
            self.clock.stop()
            self.go, self.hot = QRectF(), False
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        y, self.places = 2, []
        if self.seeking():
            return self.paint_seek(p)
        for row in self.rows:
            if row[0] == "head":
                text(p, QRectF(10, y + 4, self.width() - 20, 20), row[1], 11, T["mu"], 700,
                     align=Qt.AlignLeft | Qt.AlignVCenter)
                y += 26
                continue
            box = QRectF(1, y + 1, self.width() - 2, ROW - 2)
            y += ROW
            if row[0] == "old":
                p.setOpacity(.55)
                avatar(p, QRectF(box.x() + 8, box.y() + 7, 40, 40), row[1], False, T["card"])
                wide = box.width() - 66
                text(p, QRectF(box.x() + 58, box.y() + 9, wide, 18), row[1], 13, T["fg"], 700,
                     align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
                text(p, QRectF(box.x() + 58, box.y() + 28, wide, 16), "Старая LOVI: пусть обновится", 11,
                     T["mu"], 500, align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
                p.setOpacity(1)
                continue
            _, pid, name, online, line, when, unread = row
            self.places.append((box, pid))
            if pid == self.current:
                edge = QColor(T["ac"])
                edge.setAlphaF(.55)
                p.setPen(QPen(edge, 1.6))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(box, 15, 15)
            elif pid == self.over:
                p.setPen(Qt.NoPen)
                p.setBrush(mix(T["card"], T["soft"], .55))
                p.drawRoundedRect(box, 15, 15)
            p.setOpacity(1 if online else .55)
            avatar(p, QRectF(box.x() + 8, box.y() + 7, 40, 40), name, online, T["card"], pid in self.teams)
            wide = box.width() - 108
            text(p, QRectF(box.x() + 58, box.y() + 9, wide - (16 if pid in self.muted else 0), 18), name, 13, T["fg"], 700,
                 align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
            if pid in self.muted:
                gap = min(wide - 12, QFontMetricsF(face(13, 700)).horizontalAdvance(name) + 5)
                icon(p, "mute", QRectF(box.x() + 58 + gap, box.y() + 12, 12, 12), T["mu"], 2.2)
            text(p, QRectF(box.x() + 58, box.y() + 28, wide, 16), line, 11, T["mu"], 500,
                 align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
            text(p, QRectF(box.right() - 50, box.y() + 10, 42, 16), when, 10, T["mu"], 500,
                 align=Qt.AlignRight | Qt.AlignVCenter)
            if unread:
                wide = max(18, 8 + 7 * len(str(unread)))
                badge = QRectF(box.right() - 8 - wide, box.y() + 29, wide, 17)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["ac"]))
                p.drawRoundedRect(badge, 8.5, 8.5)
                text(p, badge, str(unread), 10, T["on"], 800)
            p.setOpacity(1)

    def paint_seek(self, p):
        """Пока никого: бледные заготовки строк «дышат» там, где появятся люди."""
        now = time.monotonic()
        text(p, QRectF(10, 6, self.width() - 20, 20), "Ищу рядом…", 11, T["mu"], 700, align=Qt.AlignLeft | Qt.AlignVCenter)
        wide = self.width() - 78
        for i in range(3):
            y = 34 + i * ROW
            p.setOpacity((1 - i * .24) * (.65 + .35 * math.cos((now - i * .25) * 3.5)))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            p.drawRoundedRect(QRectF(10, y + 7, 40, 40), 14, 14)
            p.drawRoundedRect(QRectF(62, y + 15, wide * (.72 - i * .1), 9), 4.5, 4.5)
            p.drawRoundedRect(QRectF(62, y + 31, wide * (.46 - i * .05), 9), 4.5, 4.5)
        p.setOpacity(1)
        words = "Подключить по IP"
        broad = QFontMetricsF(face(12, 700)).horizontalAdvance(words) + 50
        self.go = QRectF((self.width() - broad) / 2, self.height() - 44, broad, 34)
        p.setBrush(mix(T["soft"], T["fg"], .08) if self.hot else QColor(T["soft"]))
        p.drawRoundedRect(self.go, 12, 12)
        icon(p, "wifi", QRectF(self.go.x() + 13, self.go.y() + 9, 16, 16), T["fg"])
        text(p, self.go.adjusted(35, 0, -8, 0), words, 12, T["fg"], 700, align=Qt.AlignLeft | Qt.AlignVCenter)

    def at(self, point):
        return next((pid for box, pid in self.places if box.contains(point)), None)

    def mouseMoveEvent(self, event):
        self.over = self.at(event.position())
        self.hot = self.seeking() and self.go.contains(event.position())
        self.setCursor(Qt.PointingHandCursor if self.over or self.hot else Qt.ArrowCursor)
        self.update()

    def leaveEvent(self, _):
        self.over, self.hot = None, False
        self.update()

    def mousePressEvent(self, event):
        if self.seeking() and self.go.contains(event.position()) and event.button() == Qt.LeftButton:
            return self.manual.emit()
        pid = self.at(event.position())
        if pid and event.button() == Qt.LeftButton:
            self.picked.emit(pid)
        elif pid and event.button() == Qt.RightButton:
            self.asked.emit(pid, event.globalPosition().toPoint())


def looks(part, before, spans):
    """Оформление одного абзаца; before — сколько символов было до него."""
    found = []
    for kind, ranges in spans.items():
        for a, b in ranges:
            start, end = max(0, a - before), min(len(part), b - before)
            if kind == "spoil" or start >= end:
                continue
            run = QTextLayout.FormatRange()
            run.start = fmt.utf16(part, start)
            run.length = fmt.utf16(part, end) - run.start
            look = QTextCharFormat()
            if kind == "bold":
                look.setFontWeight(QFont.ExtraBold)
            elif kind == "italic":
                look.setFontItalic(True)
            elif kind == "under":
                look.setFontUnderline(True)
            else:
                look.setFontStrikeOut(True)
            run.format = look
            found.append(run)
    return found


LAID = 3000          # столько разложенных текстов держим в памяти
_laid = {}


def lines(words, font, wide, spans=None):
    """Разложить текст по ширине: ([QTextLayout], ширина, высота, ширина последней строки).

    Раскладка — самое дорогое в переписке, а меняется редко: помним уже посчитанное."""
    key = (words, font.key(), round(wide, 1),
           tuple((kind, tuple(found)) for kind, found in spans.items() if found) if spans else None)
    made = _laid.get(key)
    if made is None:
        if len(_laid) >= LAID:
            _laid.clear()
        made = _laid[key] = lay(words, font, wide, spans)
    return made


def lay(words, font, wide, spans):
    layouts, width, height, last = [], 0.0, 0.0, 0.0
    option = QTextOption()
    option.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
    before = 0
    for part in words.split("\n"):
        layout = QTextLayout(part or " ", font)
        layout.setTextOption(option)
        if spans:
            layout.setFormats(looks(part, before, spans))
        before += len(part) + 1
        layout.beginLayout()
        top = 0.0
        while True:
            line = layout.createLine()
            if not line.isValid():
                break
            line.setLineWidth(wide)
            line.setPosition(QPointF(0, top))
            top += line.height()
            width, last = max(width, line.naturalTextWidth()), line.naturalTextWidth()
        layout.endLayout()
        layouts.append((layout, height))
        height += top
    return layouts, width, height, last


class Talk(QWidget):
    """Переписка. act(что, id сообщения, добавка) — нажатия."""
    act = Signal(str, str, str)
    menu = Signal(str, object)
    fresh = Signal(str)                  # только что отправленное: страница поднимет его из строки

    def __init__(self, player, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.picking = None          # множество выбранных сообщений, пока идёт выбор
        self.me, self.plain = "", False      # мой номер; в группе без реакций
        self.flying, self.rising = set(), {}      # летит из строки; входящее разворачивается из точек
        self.player = player
        self.log, self.items, self.over, self.wide = [], [], None, 600
        self.born, self.seen, self.who = {}, set(), None
        self.stuck = {}         # id стикера → когда начали наклеивать
        self.peel = True        # настройка «анимация наклеивания»
        self.moving = False     # есть стикеры на экране: им нужны часы
        self.lit = {}           # id → когда подсветили
        self.peer_name = ""
        self.update_share, self.shown_share = None, 0.0     # идёт загрузка обновления
        self.unfolded, self.opening, self.anims = set(), {}, {}     # раскрытые плашки правок
        self.opened = {}        # id открытого спойлера → (когда, откуда разлетается)
        self.veils = {}         # id → размытая копия фото
        self.checked, self.popped = {}, {}          # галочки чек-листов: что было и когда отметили
        self.gaps = []          # (время убранного сообщения, его высота, когда убрали): остальные съезжаются плавно
        self.thumbs, self.waves = {}, {}
        self.typing = False
        self.clock = QTimer(self)
        self.clock.setInterval(40)
        self.clock.timeout.connect(self.tick)

    def tick(self):
        now = time.monotonic()
        self.born = {k: v for k, v in self.born.items() if now - v < .7}
        if self.gaps:
            self.gaps = [g for g in self.gaps if now - g[2] < CLOSE]
            self.arrange()
        self.stuck = {k: v for k, v in self.stuck.items() if now - v < stick.PLAY}
        self.lit = {k: v for k, v in self.lit.items() if now - v < 1.4}
        busy = self.born or self.typing or self.gaps or self.stuck or self.lit or any(
            now - v[0] < spoil.OPEN for v in self.opened.values())
        if not busy and not (self.moving and self.isVisible()):
            self.clock.stop()
        sealed = any(i["m"].get("side") == "theirs" and i["m"]["kind"] == "notice" for i in self.items)
        self.clock.setInterval(40 if busy or sealed else 80)
        if busy:
            self.update()
        else:                                           # только стикеры живут: перерисовываем их одних
            for item in self.items:
                if item["m"]["kind"] == "sticker" or item["m"].get("side") == "theirs" or self.hides(item["m"]):
                    self.update(item["box"].toAlignedRect().adjusted(-4, -4, 4, 4))

    def versions(self, p, item):
        """Разные версии LOVI. У нас старая: сообщение «под замком» с кнопкой. У него: строка «не ушло»."""
        message, box = item["m"], item["box"]
        now = time.monotonic()
        if message["side"] == "mine":
            font, tail = face(11, 600), "приглашение отправлено"
            bold = face(11, 800)
            end = QFontMetricsF(bold).horizontalAdvance(tail)
            head = item["words"] + "  ·  "
            span = QFontMetricsF(font).horizontalAdvance(head)
            left = box.right() - end - span
            icon(p, "lock", square(left - 13, box.center().y(), 13), T["ac"], 2.2)
            p.setFont(font)
            p.setPen(QColor(T["mu"]))
            p.drawText(QRectF(left, box.y(), span + 4, box.height()), Qt.AlignVCenter | Qt.AlignLeft, head)
            p.setFont(bold)
            p.setPen(QColor("#1F9D69"))
            p.drawText(QRectF(left + span, box.y(), end + 4, box.height()), Qt.AlignVCenter | Qt.AlignLeft, tail)
            return
        shape = QPainterPath()
        shape.addRoundedRect(box, 22, 22)
        p.fillPath(shape, QColor(T["soft"]))
        veil = QRectF(box.x(), box.y(), box.width(), 118)
        p.save()
        p.setClipPath(shape, Qt.IntersectClip)
        drift = (math.sin(now * .45) + 1) / 2                 # перелив ходит туда-сюда
        shade = QLinearGradient(veil.x() - veil.width() * drift, veil.y(),
                                veil.right() + veil.width() * (1 - drift), veil.bottom() + 60)
        for at, colour in ((0.0, "#FF9A7B"), (.38, T["ac"]), (.72, "#B45CFF"), (1.0, "#FF9A7B")):
            shade.setColorAt(at, QColor(colour))
        p.fillRect(veil, shade)
        p.setPen(Qt.NoPen)
        for i in range(150):                                  # пыль спойлера
            turn = i * 2.39996
            x = (i * 61.8 + math.cos(turn) * now * 9) % veil.width()
            y = (i * 37.3 + math.sin(turn) * now * 9) % veil.height()
            p.setBrush(QColor(255, 255, 255, int(60 + 170 * abs(math.sin(now * 1.7 + i)))))
            p.drawEllipse(QPointF(veil.x() + x, veil.y() + y), 1.0, 1.0)
        p.restore()
        beat = now % 3.2                                      # замок время от времени дёргается
        swing = math.sin((beat - 2.5) * 22) * 13 * (1 - (beat - 2.5) / .7) if beat > 2.5 else 0.0
        centre = veil.center()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 62))
        p.drawEllipse(centre, 28, 28)
        p.save()
        p.translate(centre)
        p.rotate(swing)
        icon(p, "lock", QRectF(-13, -13, 26, 26), "#FFFFFF", 2.2)
        p.restore()
        y = veil.bottom() + 11
        for key, colour in (("title", "fg"), ("about", "mu")):
            p.setPen(QColor(T[colour]))
            for layout, top in item[key][0]:
                layout.draw(p, QPointF(box.x() + 14, y + top))
            y += item[key][2] + 3
        goal = self.update_share
        self.shown_share = 0.0 if goal is None else self.shown_share + (goal - self.shown_share) * .15
        words = "Обновить LOVI" if goal is None else f"Качаю {self.shown_share * 100:.0f}%"
        font = face(12, 800)
        button = QRectF(box.x() + 14, box.bottom() - 47, QFontMetricsF(font).horizontalAdvance(words) + 52, 34)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(button, 17, 17)
        if goal is not None:                                  # кнопка заполняется по мере загрузки
            pill = QPainterPath()
            pill.addRoundedRect(button, 17, 17)
            p.save()
            p.setClipPath(pill, Qt.IntersectClip)
            p.fillRect(QRectF(button.x(), button.y(), button.width() * self.shown_share, button.height()),
                       QColor(0, 0, 0, 55))
            p.restore()
        icon(p, "down", square(button.x() + 22, button.center().y(), 16), "#FFFFFF", 2.4)
        p.setPen(QColor("#FFFFFF"))
        p.setFont(font)
        p.drawText(button.adjusted(38, 0, 0, 0), Qt.AlignVCenter | Qt.AlignLeft, words)
        self.hits.append((button, "update", message["id"], ""))

    def hides(self, message):
        """Есть что прятать и это ещё не открыли."""
        if message["id"] in self.opened or message["kind"] == "notice":
            return False
        return bool(message.get("spoiler")) or bool(message["kind"] == "text" and spoil.secret(message["text"]))

    def reveal(self, mid):
        self.opened[mid] = time.monotonic(), QPointF(self.mouse)
        if any(m["id"] == mid and m["kind"] == "sticker" for m in self.log):
            self.stuck.pop(mid, None)
        self.clock.setInterval(40)
        self.clock.start()
        self.update()

    def restick(self, mid):
        self.stuck[mid] = time.monotonic()
        self.clock.setInterval(40)
        self.clock.start()

    def show_log(self, who, log, typing, wide):
        if who != self.who:
            self.who, self.seen, self.born, self.gaps, self.stuck = who, {m["id"] for m in log}, {}, [], {}
            self.opened = {}
            self.unfolded, self.opening, self.anims = set(), {}, {}
        for message in log:
            if message["id"] not in self.seen:
                self.seen.add(message["id"])
                just = message["kind"] != "notice" and time.time() - message["ts"] < 5
                if message["kind"] == "notice" and time.time() - message["ts"] < 5:
                    self.born[message["id"]] = time.monotonic()
                if message["kind"] == "sticker" and self.peel:
                    self.stuck[message["id"]] = time.monotonic()
                elif just and message["me"]:
                    self.flying.add(message["id"])
                    self.fresh.emit(message["id"])
                elif just:
                    self.rising[message["id"]] = time.monotonic()
        self.log, self.typing, self.wide = list(log), typing, wide
        self.moving = any(m["kind"] == "sticker" or m.get("side") == "theirs" and m["kind"] == "notice"
                          or self.hides(m) for m in log)
        self.arrange()
        if self.born or self.rising or typing or self.moving:
            self.clock.setInterval(40)
            self.clock.start()
        self.update()

    def pop(self, key, done):
        """Галочка подпрыгивает, когда пункт только что отметили. → во сколько раз увеличить."""
        was, self.checked[key] = self.checked.get(key), done
        if done and was is False:
            self.popped[key] = time.monotonic()
        age = time.monotonic() - self.popped.get(key, 0.0)
        if age >= .4:
            return 1.0
        QTimer.singleShot(16, self.update)
        return 1.0 + .55 * math.sin(math.pi * age / .4)

    def flash(self, mid):
        """Подсветить сообщение, к которому перешли из цитаты."""
        self.lit[mid] = time.monotonic()
        self.clock.setInterval(40)
        self.clock.start()

    def puff(self, mid):
        """Сообщение уходит дымком, как виджет со стола; звать, пока оно ещё на экране."""
        item = next((i for i in self.items if i["m"]["id"] == mid), None)
        if not item:
            return
        self.over = None
        box = item["box"].adjusted(-2, -2, 2, 16)
        if puff(self, box.toAlignedRect(), clear=True) is None:
            return
        self.gaps.append((item["m"]["ts"], item["box"].height() + 3, time.monotonic()))
        self.clock.start()

    def room(self, ts, passed):
        """Сколько ещё пустоты оставить над сообщением от удалённых, что были перед ним."""
        extra, now = 0.0, time.monotonic()
        for gap in self.gaps:
            if gap[0] <= ts and gap not in passed:
                passed.append(gap)
                share = max(0.0, (now - gap[2] - .25) / (CLOSE - .25))
                extra += gap[1] * (1 - share) ** 3
        return extra

    def thumb(self, path):
        if path not in self.thumbs:
            reader = QImageReader(path)
            reader.setAutoTransform(True)
            size = reader.size()
            if size.isValid() and os.path.getsize(path) < 60 * 1024 * 1024:
                reader.setScaledSize(size.scaled(QSize(480, 296), Qt.KeepAspectRatioByExpanding))
                image = reader.read()
                self.thumbs[path] = QPixmap.fromImage(image) if not image.isNull() else None
            else:
                self.thumbs[path] = None
        return self.thumbs[path]

    # --- раскладка ---
    def arrange(self):
        limit = max(240.0, self.wide * .66)
        font = face(13, 500)
        y, self.items, side, last = 44.0, [], None, None
        passed = []
        for message in self.log:
            kind, me = message["kind"], message["me"]
            item = {"m": message}
            y += self.room(message["ts"], passed)
            if kind == "notice" and message["side"] == "key":      # карточка тревоги: своя вёрстка
                wide = min(340.0, self.wide - 40)
                item["box"] = QRectF((self.wide - wide) / 2, y + 6, wide, 206)
                y += 222
                side = None
                self.items.append(item)
                continue
            if kind == "notice" and message["side"] == "mine":     # у него старая: тихая строка под перепиской
                words = (f"Отправлю сам, когда {self.peer_name or 'собеседник'} обновит LOVI" if message.get("held")
                         else f"Не ушло: {self.peer_name or 'собеседник'} со старой LOVI")
                room = self.wide - 190
                item["words"] = QFontMetricsF(face(11, 600)).elidedText(words, Qt.ElideRight, room)
                item["box"] = QRectF(14, y - 2, self.wide - 28, 22)
                y += 30
                side = None
                self.items.append(item)
                continue
            if kind == "notice" and message["side"] == "theirs":   # у нас старая: «запечатанное» сообщение
                label = message["text"]
                odd = label in ("удаление сообщений", "исправление сообщений", "закреплённые сообщения",
                                "докачку", "ответы на сообщения", "реакции", "исчезающие сообщения")
                wide = min(264.0, self.wide - 40)
                item["title"] = lines("Тебе прислали новинку" if odd else f"Тебе прислали {label}",
                                      face(13, 800), wide - 28)
                item["about"] = lines("Обнови LOVI и попроси прислать ещё раз", face(11, 600), wide - 28)
                high = 118 + 11 + item["title"][2] + 3 + item["about"][2] + 58
                item["box"] = QRectF(14, y + 4, wide, high)
                y += high + 14
                side = None
                self.items.append(item)
                continue
            if kind == "notice":
                words = f"Исчезающие сообщения: {message['text']}"
                wide = min(360.0, self.wide - 60)
                wide = min(wide, QFontMetricsF(face(12, 600)).horizontalAdvance(words) + 30)
                item["text"] = lines(words, face(12, 600), wide - 28)
                high = item["text"][2] + 22
                item["box"] = QRectF((self.wide - wide) / 2, y + 6, wide, high)
                y += high + 16
                side = None
                self.items.append(item)
                continue
            if side is not None and side != me:
                y += 8
            side = me
            stamp = QFontMetricsF(face(10, 500)).horizontalAdvance(clock(message["ts"])) + (20 if me else 0)
            stamp += 14 * sum(bool(message.get(k)) for k in ("quiet", "burn", "edited", "fwd"))
            item["stamp"] = stamp
            noted = bool(message.get("marks")) and not (message.get("spoiler") and message["id"] not in self.opened)
            picture = not noted and kind == "photo" and message.get("path") and self.thumb(message["path"])
            if noted:
                width, height = marks.measure(self, item, message)
            elif kind == "sticker":
                width, height = stick.SIDE, stick.SIDE + 2
            elif kind == "text":
                plain, spans = fmt.parse(message["text"])
                plain, spans, item["links"] = links.cut(plain, spans)
                hidden = fmt.merge(spans["spoil"])
                item["plain"], item["hidden"] = plain, hidden
                layouts, wide, high, last = lines(plain, font, limit - 26, spans)
                item["text"] = (layouts, wide, high, last)
                inline = last + stamp + 10 <= limit - 26
                width = max(wide, last + stamp + 10 if inline else stamp) + 26
                height = high + 16 + (0 if inline else 15)
                if item["links"]:
                    item["high"] = high if plain else -6.0            # только ссылка: карточка сразу сверху
                    width = max(width if plain else 0.0, links.WIDE + 16)
                    height = 8 + item["high"] + 6 + len(item["links"]) * (links.HIGH + links.GAP) + 18
            elif picture:
                width, height = 248.0, 148 + 8 + 20
                item["picture"] = picture
            elif kind == "review":
                width, height = reel.measure(self, item, message)
            elif kind == "list":
                width, height = todo.measure(item, message)
            elif kind == "poll":
                width, height = polls.measure(item, message)
            elif kind == "voice":
                width, height = 268.0, 66.0
                if message.get("heard"):                      # под волной — расшифровка и «Оставить правки»
                    item["said"] = lines(message["heard"], face(12, 600), width - 28)
                    height += item["said"][2] + 14
                else:
                    height += 30
            elif kind == "tool":
                width, height = 262.0, 112.0
            elif kind == "article":
                title, lead, minutes = article.parts(spoil.mask(message["text"]))
                width = min(300.0, limit)
                head = lines(title, face(14, 800), width - 28)
                body = lines(lead, face(12, 500), width - 28)
                item["article"] = (head, body, minutes)
                height = 34 + min(head[2], 40) + (min(body[2], 34) + 4 if lead else 0) + 46
            else:
                name = message.get("name", "")
                need = QFontMetricsF(face(13, 700)).horizontalAdvance(name) + 118
                width = min(max(240.0, need), max(240.0, limit))
                height = 78.0
                if not me and message.get("progress") is not None:
                    width, height = max(width, min(270.0, limit)), 90.0
                if not me and not message.get("path") and message.get("progress") is None:
                    height += 36
                elif message.get("path") and name.lower().endswith(VIDEO + AUDIO):
                    height += 36
            if message.get("reply"):
                origin = next((m for m in self.log if m["id"] == message["reply"]), None)
                words = quoted(origin)
                who = "Вы" if origin and origin["me"] else self.peer_name if origin else ""
                need = max(QFontMetricsF(face(11, 500)).horizontalAdvance(words[:60]),
                           QFontMetricsF(face(11, 800)).horizontalAdvance(who)) + 40
                if origin and origin["kind"] == "sticker":
                    need += 30
                width = max(width, min(need, 260.0))
                height += 44
                item["quote"] = (origin, who, words)
            author = message.get("from")
            if author and author != last:          # в группе: имя над первым пузырём человека
                item["who"] = y
                y += 17
            last = author
            box = QRectF(self.wide - width - 14 if me else 14, y, width, height)
            item["box"] = box
            y += height + 3 + (14 if message.get("mine") or message.get("theirs") else 0)
            self.items.append(item)
        y += self.room(float("inf"), passed)
        if self.typing:
            y += 38
        self.setFixedSize(int(self.wide), int(y + 10))

    # --- краска ---
    def paintEvent(self, event):
        p = painter(self)
        self.hits = []
        note = "Только по локальной сети · чат временный"
        wide = QFontMetricsF(face(11, 700)).horizontalAdvance(note) + 40
        pill = QRectF((self.width() - wide) / 2, 8, wide, 24)
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(pill, 12, 12)
        icon(p, "wifi", square(pill.x() + 17, pill.center().y(), 13), T["mu"])
        text(p, pill.adjusted(28, 0, -6, 0), note, 11, T["mu"], 700, align=Qt.AlignLeft | Qt.AlignVCenter)
        self.hits.append((pill, "info", "", ""))
        seen = QRectF(event.rect())
        for item in self.items:
            mid = item["m"]["id"]
            if not item["box"].adjusted(-220, -20, 220, 40).intersects(seen):
                continue
            if mid in self.flying:               # ещё летит: не рисуем, но места для нажатий уже есть
                p.save()
                p.setClipRect(QRectF())
                self.bubble(p, item)
                p.restore()
            elif mid in self.rising:
                self.unfold(p, item)
            else:
                self.bubble(p, item)
        if self.typing:
            y = self.height() - 44
            voice = self.typing == "voice"
            box = QRectF(14, y, 132 if voice else 58, 34)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            p.drawRoundedRect(box, 17, 17)
            now = time.monotonic()
            if voice:                      # записывает голосовое: микрофон и живые столбики
                icon(p, "mic", square(box.x() + 19, box.center().y(), 16), T["ac"], 2.2)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["ac"]))
                for i in range(15):
                    high = 4 + 14 * abs(math.sin(now * 5 + i * .7) * math.sin(now * 2.1 + i * .31))
                    p.drawRoundedRect(QRectF(box.x() + 36 + 6 * i, box.center().y() - high / 2, 3, high), 1.5, 1.5)
            else:
                for i in range(3):             # «Волна»: точки по очереди подпрыгивают и вспыхивают
                    turn = (now - i * .15) % 1.0
                    lift = math.sin(math.pi * turn / .6) if turn < .6 else 0.0
                    p.setBrush(mix(T["mu"], T["ac"], lift))
                    p.drawEllipse(square(box.x() + 17 + 12 * i, box.center().y() + 2 - 6 * lift, 7))
        for item in self.items:
            if "who" in item:
                text(p, QRectF(24, item["who"], self.width() - 48, 15), item["m"]["who"], 11, T["ac"], 800,
                     align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        over = next((i for i in self.items if i["m"]["id"] == self.over and i["m"]["kind"] != "notice"), None)
        if self.picking is not None:
            self.hits = []                          # пока выбирают, внутри пузырей ничего не нажимается
            self.ticks(p, seen)
        elif over and not self.plain:
            self.picker(p, over)

    def landed(self, mid):
        self.flying.discard(mid)
        self.update()

    def unfold(self, p, item):
        """Входящее: сначала три точки, потом пузырь разворачивается из них."""
        mid, box = item["m"]["id"], item["box"]
        age = time.monotonic() - self.rising[mid]
        if age >= .6:
            del self.rising[mid]
            return self.bubble(p, item)
        k = max(0.0, (age - .25) / .35)
        k = 1 - (1 - k) ** 3
        grow = QRectF(box.x(), box.y(), 54 + (box.width() - 54) * k, min(30.0, box.height()) + (box.height() - min(30.0, box.height())) * k)
        clip = QPainterPath()
        clip.addRoundedRect(grow, 15, 15)
        p.save()
        p.setClipPath(clip)
        p.fillRect(grow, QColor(T["soft"]))
        if age < .25:
            p.save()                         # пузырь ещё не виден, но его кнопки уже нажимаются
            p.setClipRect(QRectF())
            self.bubble(p, item)
            p.restore()
            for i in range(3):
                hop = max(0.0, math.sin(age * 22 - i * .8)) * 3
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["mu"]))
                p.drawEllipse(square(grow.x() + 17 + 10 * i, grow.center().y() - hop, 6))
        else:
            p.setOpacity(k)
            self.bubble(p, item)
        p.restore()
        QTimer.singleShot(16, self.update)

    def ticks(self, p, seen):
        for item in self.items:
            if item["m"]["kind"] == "notice" or not item["box"].intersects(seen.adjusted(0, -40, 0, 40)):
                continue
            box, on = item["box"], item["m"]["id"] in self.picking
            if on:
                wash = QColor(T["ac"])
                wash.setAlphaF(.10)
                p.setPen(Qt.NoPen)
                p.setBrush(wash)
                p.drawRoundedRect(QRectF(6, box.y() - 3, self.width() - 12, box.height() + 6), 12, 12)
            x = box.x() - 20 if item["m"]["me"] else box.right() + 20
            mark = square(x, box.center().y(), 20)
            p.setPen(Qt.NoPen if on else QPen(mix(T["card"], T["mu"], .6), 1.6))
            p.setBrush(QColor(T["ac"] if on else T["card"]))
            p.drawEllipse(mark)
            if on:
                icon(p, "check", square(x, box.center().y(), 12), T["on"], 2.6)

    def bubble(self, p, item):
        message, box = item["m"], item["box"]
        mid, kind, me = message["id"], message["kind"], message["me"]
        p.setPen(Qt.NoPen)
        if kind == "notice" and message["side"] == "key":
            return self.alarm(p, item)
        if kind == "notice" and message["side"] in ("mine", "theirs"):
            return self.versions(p, item)
        if kind == "notice":
            p.setBrush(mix(T["card"], T["ac"], .10))
            edge = QColor(T["ac"])
            edge.setAlphaF(.4)
            p.setPen(QPen(edge, 1.2))
            p.drawRoundedRect(box, 16, 16)
            p.setPen(QColor(T["fg"]))
            for layout, top in item["text"][0]:
                layout.draw(p, QPointF(box.x() + 14, box.y() + 11 + top))
            return
        ground = mix(T["card"], T["ac"], .20) if me else QColor(T["soft"])
        stamp_y = box.bottom() - 20
        veiled = bool(message.get("spoiler")) and mid not in self.opened
        since = time.monotonic() - self.opened[mid][0] if mid in self.opened else None
        if mid in self.lit:
            glow = QColor(T["ac"])
            glow.setAlphaF(.18 * max(0.0, 1 - (time.monotonic() - self.lit[mid]) / 1.4))
            p.setBrush(glow)
            p.drawRoundedRect(QRectF(4, box.y() - 5, self.width() - 8, box.height() + 10), 14, 14)
        if kind == "sticker" or veiled:                  # без пузыря: наклейка или пыль прямо на переписке
            ground = QColor(T["card"])
        else:
            p.setBrush(ground)
            p.drawRoundedRect(box, 18, 18)
        if "quote" in item:
            self.quote(p, item)
            box = box.adjusted(0, 44, 0, 0)               # остальное рисуется ниже цитаты
            item = dict(item, box=box)
        if veiled:
            self.veil(p, item)
        elif kind == "review":
            reel.paint(self, p, item, box)
        elif kind == "list":
            todo.paint(self, p, item, box)
        elif kind == "poll":
            polls.paint(self, p, item, box)
        elif "marked" in item:
            marks.paint(self, p, item, box)
        elif "picture" in item:
            inner = QRectF(box.x() + 4, box.y() + 4, 240, 148)
            clip = QPainterPath()
            clip.addRoundedRect(inner, 15, 15)
            p.save()
            p.setClipPath(clip)
            shot = item["picture"]
            part = QRectF(0, 0, inner.width() * 2, inner.height() * 2)
            part.moveCenter(QRectF(shot.rect()).center())
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.drawPixmap(inner, shot, part)
            p.restore()
            self.hits.append((inner, "open", mid, ""))
        elif kind == "text":
            hidden = self.hidden_rects(item, box)
            p.save()
            if hidden and since is None:
                keep = QPainterPath()
                keep.addRect(box)
                for spot in hidden:
                    hole = QPainterPath()
                    hole.addRect(spot)
                    keep = keep.subtracted(hole)
                p.setClipPath(keep)
            p.setPen(QColor(T["fg"]))
            born = self.born.get(mid)
            if born:
                share = min(1.0, (time.monotonic() - born) / .6)
                words = item["plain"]
                cut = int(len(words) * share)
                shown = words[:cut] + "".join(c if c.isspace() else random.choice(GLYPHS) for c in words[cut:])
                layouts = lines(shown, face(13, 500), box.width() - 22)[0]
                p.save()
                p.setClipRect(box, Qt.IntersectClip)
                p.setPen(QColor(T["ac"] if share < .5 else T["fg"]))
                for layout, top in layouts:
                    layout.draw(p, QPointF(box.x() + 13, box.y() + 8 + top))
                p.restore()
            else:
                for layout, top in item["text"][0]:
                    layout.draw(p, QPointF(box.x() + 13, box.y() + 8 + top))
            p.restore()
            for spot in hidden:
                spoil.dust(p, spot, "text", T["fg"], time.monotonic(), since, self.opened.get(mid, (0, None))[1])
            if hidden and since is None:
                self.hits += [(spot, "reveal", mid, "") for spot in hidden]
            for n, link in enumerate(item.get("links") or ()):
                links.paint(self, p, mid, link, QRectF(box.x() + 8, box.y() + 14 + item["high"] + n * (links.HIGH + links.GAP),
                                                       box.width() - 16, links.HIGH))
            stamp_y = box.bottom() - 21
        elif kind == "voice":
            self.voice(p, message, box)
            self.said(p, item, box)
        elif kind == "sticker":
            art = QRectF(box.x(), box.y(), stick.SIDE, stick.SIDE)
            stamp_y = box.bottom() - 18
            if stickers.spec(message["sticker"]):
                began = self.stuck.get(mid)
                stick.paint(p, message["sticker"], art, None if began is None else time.monotonic() - began, time.monotonic())
                self.hits.append((art, "stick", mid, ""))
            else:
                text(p, art, "Стикер из новой версии LOVI", 11, T["mu"], 600)
        elif kind == "tool":
            self.tool(p, message, box)
        elif kind == "article":
            self.article(p, item)
        else:
            self.file(p, message, box)
        if message.get("spoiler") and since is not None and since < spoil.OPEN:     # пыль разлетается поверх открытого
            area = box.adjusted(0, 0, 0, -18) if kind != "sticker" else QRectF(box.x(), box.y(), stick.SIDE, stick.SIDE)
            colour = "#FFFFFF" if "picture" in item else "#B0613F" if kind == "sticker" else T["mu"]
            spoil.dust(p, area, "photo" if "picture" in item else "sticker" if kind == "sticker" else "card",
                       colour, time.monotonic(), since, self.opened[mid][1])
        # время и пометки о доставке
        if kind == "sticker":
            stamp_y = box.bottom() - 18
        right = box.right() - 11
        colour = T["mu"]
        if me:
            state = message["state"]
            mark = {"sent": "checks", "read": "checks", "failed": "x", "sending": "check", "queued": "timer"}.get(state, "check")
            ink = T["ok"] if state == "read" else T["bad"] if state == "failed" else T["mu"]
            icon(p, mark, QRectF(right - 13, stamp_y + 1, 13, 13), ink)
            if state == "failed":
                self.hits.append((QRectF(right - 22, stamp_y - 6, 28, 26), "retry", mid, ""))
            right -= 17
        text(p, QRectF(right - 60, stamp_y, 60, 15), clock(message["ts"]), 10, colour, 500,
             align=Qt.AlignRight | Qt.AlignVCenter)
        mark_x = right - QFontMetricsF(face(10, 500)).horizontalAdvance(clock(message["ts"])) - 15
        for flag, glyph in (("burn", "timer"), ("quiet", "mute"), ("edited", "pencil"), ("fwd", "out")):   # значки у времени
            if message.get(flag):
                icon(p, glyph, QRectF(mark_x, stamp_y + 2, 11, 11), colour, 2.2)
                mark_x -= 14
        if "picture" in item and message.get("name") and not veiled:   # имя файла тоже выдаёт
            text(p, QRectF(box.x() + 13, stamp_y, box.width() - 90, 15), message["name"], 11, T["mu"], 500,
                 align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        self.chips(p, message, box, ground)

    def alarm(self, p, item):
        """Новый ключ под знакомым именем: предупредительная лента, «было → стало» и сверка."""
        message, box = item["m"], item["box"]
        amber = "#E2A52E"
        p.save()
        shape = QPainterPath()
        shape.addRoundedRect(box, 22, 22)
        p.setClipPath(shape, Qt.IntersectClip)
        p.fillRect(box, QColor(T["card"]))
        band = QRectF(box.x(), box.y(), box.width(), 8)
        p.fillRect(band, QColor(amber))
        p.setClipRect(band, Qt.IntersectClip)
        p.setPen(QPen(QColor("#3A2E12"), 6))
        for x in range(int(box.x()) - 10, int(box.right()) + 20, 18):
            p.drawLine(x, int(box.y()) + 12, x + 12, int(box.y()) - 4)
        p.restore()
        edge = QColor(amber)
        edge.setAlphaF(.55)
        p.setPen(QPen(edge, 1.4))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(box, 22, 22)
        p.setPen(Qt.NoPen)
        p.setBrush(mix(T["card"], amber, .22))
        p.drawRoundedRect(QRectF(box.x() + 16, box.y() + 22, 40, 40), 14, 14)
        icon(p, "key", square(box.x() + 36, box.y() + 42, 22), amber, 2.2)
        left = box.x() + 68
        text(p, QRectF(left, box.y() + 23, box.width() - 80, 20), "Новый ключ", 15, T["fg"], 800,
             align=Qt.AlignLeft | Qt.AlignVCenter)
        text(p, QRectF(left, box.y() + 44, box.width() - 80, 17), f"у «{message['text']}»", 11, T["mu"], 600,
             align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        half = (box.width() - 32 - 34) / 2
        for n, (label, code) in enumerate((("раньше", message.get("was", "")), ("сейчас", message.get("now", "")))):
            chip = QRectF(box.x() + 16 + n * (half + 34), box.y() + 74, half, 46)
            p.setPen(Qt.NoPen)
            p.setBrush(mix(T["card"], amber, .16) if n else QColor(T["soft"]))
            p.drawRoundedRect(chip, 14, 14)
            text(p, QRectF(chip.x(), chip.y() + 6, chip.width(), 14), label, 10, T["mu"], 600)
            text(p, QRectF(chip.x(), chip.y() + 21, chip.width(), 20), "· ".join((code[:2], code[2:])), 15,
                 T["fg"] if n else T["mu"], 800)
        p.setPen(QPen(QColor(amber), 2.2, Qt.SolidLine, Qt.RoundCap))
        x, y = box.center().x(), box.y() + 97
        for a, b in (((-8, 0), (8, 0)), ((2, -6), (8, 0)), ((2, 6), (8, 0))):
            p.drawLine(QPointF(x + a[0], y + a[1]), QPointF(x + b[0], y + b[1]))
        for n, words in enumerate(("Переустановили LOVI или это чужой компьютер?", "Сверь значки до того, как писать важное.")):
            text(p, QRectF(box.x(), box.y() + 128 + n * 15, box.width(), 15), words, 11, T["fg" if not n else "mu"], 600)
        button = QRectF(box.center().x() - 80, box.bottom() - 42, 160, 30)
        self.pill(p, button, "Сверить значки", "ac", "on", "shield")
        self.hits.append((button, "check", item["m"]["id"], ""))

    def hidden_rects(self, item, box):
        """Где на экране лежат скрытые куски текста."""
        found, before = [], 0
        words = item["plain"].split("\n")
        for (layout, top), part in zip(item["text"][0], words):
            for a, b in item["hidden"]:
                for n in range(layout.lineCount()):
                    line = layout.lineAt(n)
                    start = max(fmt.utf16(part, max(0, a - before)), line.textStart())
                    end = min(fmt.utf16(part, max(0, b - before)), line.textStart() + line.textLength())
                    if start < end:
                        left, right = line.cursorToX(start)[0], line.cursorToX(end)[0]
                        found.append(QRectF(box.x() + 13 + min(left, right), box.y() + 8 + top + line.y(),
                                            abs(right - left), line.height()))
            before += len(part) + 1
        return found

    def veil(self, p, item):
        """Скрытое целиком: фото — размытое с пылью, остальное — одна пыль."""
        message, box = item["m"], item["box"]
        mid, now = message["id"], time.monotonic()
        if "picture" in item:
            area = QRectF(box.x() + 4, box.y() + 4, 240, 148)
            if mid not in self.veils:
                self.veils[mid] = spoil.blurred(item["picture"])
            clip = QPainterPath()
            clip.addRoundedRect(area, 15, 15)
            p.save()
            p.setClipPath(clip)
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.drawPixmap(area.adjusted(-8, -8, 8, 8), self.veils[mid], QRectF(self.veils[mid].rect()))
            p.fillRect(area, QColor(0, 0, 0, 45))
            spoil.dust(p, area, "photo", "#FFFFFF", now)
            p.restore()
            tag = QRectF(area.center().x() - 40, area.center().y() - 14, 80, 28)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 140))
            p.drawRoundedRect(tag, 14, 14)
            text(p, tag, "Спойлер", 12, "#FFFFFF", 700)
        elif message["kind"] == "sticker":
            area = QRectF(box.x(), box.y(), stick.SIDE, stick.SIDE)
            spoil.dust(p, area, "sticker", "#B0613F", now)
        else:
            area = box.adjusted(0, 0, 0, -18)
            spoil.dust(p, area, "card", T["fg"], now)
        self.hits.append((area, "reveal", mid, ""))

    def relayout(self):
        """Пересчитать высоты (раскрывается плашка) и перерисовать."""
        self.show_log(self.who, self.log, self.typing, self.wide)
        self.update()

    def quote(self, p, item):
        origin, who, words = item["quote"]
        box = item["box"]
        plate = QRectF(box.x() + 7, box.y() + 7, box.width() - 14, 36)
        p.setPen(Qt.NoPen)
        p.setBrush(mix(T["card"], T["ac"], .10))
        p.drawRoundedRect(plate, 11, 11)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(QRectF(plate.x() + 7, plate.y() + 7, 3, 22), 1.5, 1.5)
        room = plate.width() - 24
        if origin and origin["kind"] == "sticker" and stickers.spec(origin["sticker"]):
            small = QRectF(plate.right() - 33, plate.y() + 2, 32, 32)
            if not self.hides(origin):
                p.drawImage(small, stickers.frame(origin["sticker"], 0, int(32 * self.devicePixelRatioF())))
            room -= 30
        if who:
            text(p, QRectF(plate.x() + 17, plate.y() + 4, room, 14), who, 11, T["ac"], 800,
                 align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        text(p, QRectF(plate.x() + 17, plate.y() + (18 if who else 10), room, 14), words, 11, T["mu"], 500,
             align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        if origin:
            self.hits.append((plate, "jump", item["m"]["id"], origin["id"]))

    def pill(self, p, box, words, fill, ink, glyph=""):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T[fill]))
        p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        if not glyph:
            return text(p, box, words, 12, T[ink], 700)
        wide = QFontMetricsF(face(12, 700)).horizontalAdvance(words)
        left = box.center().x() - (wide + 20) / 2
        icon(p, glyph, square(left + 7, box.center().y(), 14), T[ink], 2.2)
        text(p, QRectF(left + 20, box.y(), wide + 4, box.height()), words, 12, T[ink], 700,
             align=Qt.AlignLeft | Qt.AlignVCenter)

    def voice(self, p, message, box):
        mid = message["id"]
        button = QRectF(box.x() + 11, box.y() + 9, 34, 34)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["fg"]))
        p.drawEllipse(button)
        playing = self.player.playing == mid
        icon(p, "pause" if playing else "play", square(button.center().x() + (0 if playing else 1), button.center().y(), 15),
             T["card"], 2.2, not playing)
        if mid not in self.waves:
            self.waves[mid] = bars(message["data"])
        share = self.player.share if playing else 0
        p.setPen(Qt.NoPen)
        for i, level in enumerate(self.waves[mid]):
            high = 4 + level * 22
            p.setBrush(QColor(T["ac"]) if i / 30 < share else mix(T["soft"], T["mu"], .65))
            p.drawRoundedRect(QRectF(box.x() + 56 + i * 5.6, box.y() + 26 - high / 2, 3, high), 1.5, 1.5)
        if playing:                  # пока играет, на месте длины — скорость
            pill = QRectF(box.right() - 44, box.y() + 15, 36, 22)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"] if self.player.speed > 1 else T["bg"]))
            p.drawRoundedRect(pill, 11, 11)
            text(p, pill, f"{self.player.speed:g}×".replace(".", ","), 11, T["on" if self.player.speed > 1 else "fg"], 800)
            self.hits.append((pill, "speed", mid, ""))
        else:
            text(p, QRectF(box.right() - 44, box.y() + 18, 34, 16),
                 f"{message['secs'] // 60}:{message['secs'] % 60:02d}", 11, T["mu"], 600, align=Qt.AlignRight | Qt.AlignVCenter)
        self.hits.append((button, "play", mid, ""))

    def said(self, p, item, box):
        """Расшифровка под голосовым или кнопка «В текст»."""
        message = item["m"]
        if "said" in item:
            p.setPen(QPen(QColor(T["line"]), 1))
            p.drawLine(QPointF(box.x() + 14, box.y() + 52), QPointF(box.right() - 14, box.y() + 52))
            p.setPen(QColor(T["fg"]))
            for layout, top in item["said"][0]:
                layout.draw(p, QPointF(box.x() + 14, box.y() + 60 + top))
            return
        chip = QRectF(box.x() + 11, box.y() + 52, 96, 24)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["bg"]))
        p.drawRoundedRect(chip, 12, 12)
        icon(p, "totext", square(chip.x() + 16, chip.center().y(), 13), T["ac"], 2.2)
        text(p, chip.adjusted(28, 0, -4, 0), "Слушаю…" if message.get("hearing") else "В текст", 11, T["fg"], 800,
             align=Qt.AlignLeft | Qt.AlignVCenter)
        self.hits.append((chip, "totext", message["id"], ""))
        note = QRectF(chip.right() + 7, chip.y(), 88, 24)                  # правки к голосовому
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["bg"]))
        p.drawRoundedRect(note, 12, 12)
        icon(p, "pencil", square(note.x() + 16, note.center().y(), 13), T["ac"], 2.2)
        text(p, note.adjusted(28, 0, -4, 0), "Правки", 11, T["fg"], 800, align=Qt.AlignLeft | Qt.AlignVCenter)
        self.hits.append((note, "reel", message["id"], ""))

    def article(self, p, item):
        message, box = item["m"], item["box"]
        head, body, minutes = item["article"]
        text(p, QRectF(box.x() + 14, box.y() + 10, box.width() - 28, 14), f"СТАТЬЯ · {minutes} МИН", 10, T["ac"], 800,
             align=Qt.AlignLeft | Qt.AlignVCenter)
        y = box.y() + 30
        for (layouts, _, high, _), colour, room in ((head, T["fg"], 40), (body, T["mu"], 34)):
            p.save()
            p.setClipRect(QRectF(box.x(), y, box.width(), min(high, room)))
            p.setPen(QColor(colour))
            for layout, top in layouts:
                layout.draw(p, QPointF(box.x() + 14, y + top))
            p.restore()
            y += min(high, room) + 4
        button = QRectF(box.x() + 14, box.bottom() - 38, 98, 28)
        self.pill(p, button, "Читать", "ac", "on", "doc")
        self.hits.append((QRectF(box.x(), box.y(), box.width(), box.height() - 4), "read", message["id"], ""))

    def tool(self, p, message, box):
        """Карточка инструмента: значок, имя и маленькая кнопка."""
        mid, key = message["id"], message["tool"]
        known = picker.about(key)
        title, note, here = known or (message.get("title") or "Инструмент", "Появился в новой версии", True)
        badge = QRectF(box.x() + 11, box.y() + 11, 46, 46)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["bg"]))
        p.drawRoundedRect(badge, 14, 14)
        draw_thing(p, key, badge.adjusted(6, 6, -6, -6))
        wide = box.width() - 80
        text(p, QRectF(box.x() + 68, box.y() + 14, wide, 18), title, 13, T["fg"], 700,
             align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        text(p, QRectF(box.x() + 68, box.y() + 34, wide, 16), note, 11, T["mu"], 500,
             align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        button = QRectF(box.x() + 11, box.y() + 70, 118 if known else 142, 28)
        if not here:
            text(p, button.adjusted(0, 0, 100, 0), "Нет на этом компьютере", 11, T["mu"], 600,
                 align=Qt.AlignLeft | Qt.AlignVCenter)
            return
        self.pill(p, button, "Открыть" if known else "Обновить LOVI", "ac", "on", "out" if known else "down")
        self.hits.append((button, "tool" if known else "update", mid, key))

    def coming(self, p, message, box):
        """«Карточка»: файл собеседника ещё в пути — название, вес, скорость и остаток."""
        share, size = message["progress"], message["size"]
        p.setBrush(QColor(T["card"]))
        pen = QPen(mix(T["card"], T["ac"], .6), 1.5, Qt.CustomDashLine)
        pen.setDashPattern([4, 3])
        p.setPen(pen)
        p.drawRoundedRect(box.adjusted(.75, .75, -.75, -.75), 17, 17)
        badge = QRectF(box.x() + 11, box.y() + 11, 42, 50)
        shape = QPainterPath()
        shape.addRoundedRect(badge, 11, 11)
        p.fillPath(shape, QColor(T["soft"]))
        p.fillPath(shape.intersected(rect_path(QRectF(badge.x(), badge.bottom() - 50 * share, 42, 50 * share))),
                   mix(T["soft"], T["ac"], .4))
        text(p, badge, os.path.splitext(message["name"])[1].lstrip(".").upper()[:4] or "ФАЙЛ", 10, T["fg"], 800)
        x, wide = box.x() + 63, box.width() - 74
        speed = message.get("speed")
        rows = ((message["name"], 13, T["fg"], 700), (f"{weight(size * share)} из {weight(size)}", 11, T["mu"], 600),
                (f"{weight(speed)}/с · ещё {left(size * (1 - share) / speed)}".replace("ещё ещё", "ещё")
                 if speed else "Начинаем…", 11, T["mu"], 500))
        for n, (words, points, ink, bold) in enumerate(rows):
            text(p, QRectF(x, box.y() + (10, 29, 44)[n], wide, 17), words, points, ink, bold,
                 align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        track = QRectF(box.x() + 11, box.y() + 69, box.width() - 22, 5)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(track, 2.5, 2.5)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(QRectF(track.x(), track.y(), max(5.0, track.width() * share), 5), 2.5, 2.5)

    def file(self, p, message, box):
        mid, me = message["id"], message["me"]
        if not me and message.get("progress") is not None:
            return self.coming(p, message, box)
        badge = QRectF(box.x() + 11, box.y() + 11, 44, 44)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["bg"]))
        p.drawRoundedRect(badge, 14, 14)
        ext = os.path.splitext(message["name"])[1].lstrip(".").upper()[:4] or "ФАЙЛ"
        text(p, badge, ext, 10, T["ac"], 800)
        share = message.get("progress")
        if share is not None:
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["ac"]), 2.4, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(badge.adjusted(1.5, 1.5, -1.5, -1.5), 90 * 16, -int(360 * 16 * share))
        wide = box.width() - 112
        text(p, QRectF(box.x() + 66, box.y() + 13, wide, 18), message["name"], 13, T["fg"], 700,
             align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        note = weight(message["size"])
        if share is not None:
            note += f" · {share * 100:.0f}%"
            speed = message.get("speed")
            if speed:
                note += f" · {weight(speed)}/с · {left(message['size'] * (1 - share) / speed)}"
        elif message.get("stalled"):
            note += f" · оборвалось на {os.path.getsize(message['part']) * 100 // max(1, message['size'])}%" if os.path.exists(message.get("part", "")) else " · оборвалось"
        elif message.get("failed"):
            note += " · не пришёл"
        text(p, QRectF(box.x() + 66, box.y() + 33, wide, 16), note, 11, T["mu"], 500,
             align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        path = message.get("path")
        if path and message["name"].lower().endswith(VIDEO + AUDIO):
            button = QRectF(box.x() + 11, box.y() + 62, 160, 28)
            self.pill(p, button, "Оставить правки", "ac", "on", "pencil")
            self.hits.append((button, "reel", mid, ""))
        if path:
            folder = QRectF(box.right() - 44, box.y() + 15, 34, 34)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["bg"]))
            p.drawEllipse(folder)
            icon(p, "folder", square(folder.center().x(), folder.center().y(), 17), T["fg"])
            self.hits.append((folder, "folder", mid, ""))
            self.hits.append((QRectF(box.x(), box.y(), box.width() - 50, 58), "open", mid, ""))
        elif not me and share is None:
            button = QRectF(box.x() + 11, box.y() + 62, 96, 28)
            self.pill(p, button, "Докачать" if message.get("stalled") else "Повторить" if message.get("failed") else "Принять", "ac", "on")
            self.hits.append((button, "accept", mid, ""))

    def chips(self, p, message, box, ground):
        """Реакции уголком на нижнем краю пузыря."""
        found = [e for e in (message.get("mine"), message.get("theirs")) if e]
        x = box.x() + 10
        for emoji in dict.fromkeys(found):
            wide = 28 if found.count(emoji) == 1 else 40
            chip = QRectF(x, box.bottom() - 10, wide, 24)
            p.setPen(QPen(QColor(T["card"]), 2.5))
            p.setBrush(mix(T["card"], T["ac"], .35) if message.get("mine") == emoji else QColor(T["soft"]))
            p.drawRoundedRect(chip, 12, 12)
            text(p, chip, emoji + (" 2" if wide > 28 else ""), 12, T["fg"], 700)
            self.hits.append((chip, "react", message["id"], emoji))
            x += wide - 6

    def picker(self, p, item):
        """Капсула реакций и «Ответить» рядом с пузырём."""
        box, me = item["box"], item["m"]["me"]
        wide = (len(REACTIONS) + 1) * 30 + 8
        x = box.left() - wide - 6 if me else box.right() + 6
        x = max(4.0, min(self.width() - wide - 4.0, x))
        capsule = QRectF(x, box.center().y() - 18, wide, 36)
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(capsule, 18, 18)
        for i, emoji in enumerate(REACTIONS):
            cell = QRectF(capsule.x() + 4 + i * 30, capsule.y() + 3, 30, 30)
            hot = cell.contains(self.mouse)
            text(p, cell.translated(0, -2 if hot else 0), emoji, 19 if hot else 15, T["fg"], 500)
            self.hits.append((cell, "react", item["m"]["id"], emoji))
        answer = QRectF(capsule.x() + 4 + len(REACTIONS) * 30, capsule.y() + 3, 30, 30)
        p.setPen(Qt.NoPen)
        if answer.contains(self.mouse):
            p.setBrush(QColor(T["bg"]))
            p.drawEllipse(answer)
        icon(p, "reply", square(answer.center().x(), answer.center().y(), 16), T["fg"])
        self.hits.append((answer, "reply", item["m"]["id"], ""))
        # зона от пузыря до капсулы, чтобы она не пропадала по дороге
        self.bridge_zone = capsule.united(box).adjusted(-4, -6, 4, 6)

    # --- мышь ---
    hits = ()
    mouse = QPointF()
    bridge_zone = QRectF()

    def hit(self, point):
        return next((h for h in reversed(self.hits) if h[0].contains(point)), None)

    def under(self, point):
        return next((i["m"]["id"] for i in self.items if i["box"].adjusted(0, -2, 0, 12).contains(point)), None)

    def mouseMoveEvent(self, event):
        self.mouse = event.position()
        found = self.under(self.mouse)
        if found:
            self.over = found
        elif not self.bridge_zone.contains(self.mouse):
            self.over = None
        self.setCursor(Qt.PointingHandCursor if self.hit(self.mouse) else Qt.ArrowCursor)
        self.update()

    def leaveEvent(self, _):
        self.over = None
        self.update()

    def mousePressEvent(self, event):
        if self.picking is not None:
            mid = self.under(event.position())
            if mid and event.button() == Qt.LeftButton and any(m["id"] == mid and m["kind"] != "notice" for m in self.log):
                self.picking ^= {mid}
                self.act.emit("chosen", mid, "")
                self.update()
            return
        found = self.hit(event.position())
        if event.button() == Qt.LeftButton and found:
            self.act.emit(found[1], found[2], found[3])

    def mouseDoubleClickEvent(self, event):
        mid = self.under(event.position())
        if self.picking is not None:
            return self.mousePressEvent(event)
        if mid and not self.plain and not self.hit(event.position()):
            self.act.emit("react", mid, REACTIONS[0])

    def contextMenuEvent(self, event):
        mid = self.under(QPointF(event.pos()))
        if mid and self.picking is None:
            self.menu.emit(mid, event.globalPos())
