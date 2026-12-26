"""Картинки значков дока: программы, файлы, папки, сайты, инструменты LOVI и живые блоки."""
import configparser
import math
import os
import threading
import time
from collections import OrderedDict, deque

import numpy as np
from PySide6.QtCore import QFileInfo, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QImageReader, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QFileIconProvider

from ..hotkey import art
from ..studio import text
from . import shelf, signs, win

SIDE = 192
PICTURES = (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff")
TONES = ("#5A7BFF", "#E0628F", "#3FB37F", "#E9A23B", "#7B6CF0", "#E5604D", "#2FA8B8")
art.PATHS.setdefault("cog", "M12 9a3 3 0 1 0 0 6a3 3 0 0 0 0-6M12 3v3M12 18v3M3 12h3M18 12h3M5.600 5.600l2 2M16.400 16.400l2 2M18.400 5.600l-2 2M7.600 16.400l-2 2")
art.PATHS.setdefault("dock", "M3 4h18v16H3zM6 15h12v3H6z")
art.PATHS.setdefault("pause", "M9 6v12M15 6v12")
art.PATHS.setdefault("back2", "M18 6L9 12l9 6zM6 6v12")
art.PATHS.setdefault("next2", "M6 6l9 6l-9 6zM18 6v12")


def blank():
    image = QImage(SIDE, SIDE, QImage.Format_ARGB32_Premultiplied)
    image.fill(0)
    return image


def brush(image):
    p = QPainter(image)
    p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
    return p


def tile(p, box, low, high=None):
    """Плитка под значок: мягкий перелив сверху вниз."""
    fill = QLinearGradient(box.topLeft(), box.bottomLeft())
    fill.setColorAt(0, QColor(high or low).lighter(100 if high else 116))
    fill.setColorAt(1, QColor(low))
    p.setPen(Qt.NoPen)
    p.setBrush(fill)
    p.drawRoundedRect(box, box.width() * .25, box.width() * .25)


def trimmed(image):
    """Windows отдаёт маленький значок в углу большого пустого листа: берём сам значок."""
    image = image.convertToFormat(QImage.Format_ARGB32_Premultiplied)
    w, h = image.width(), image.height()
    if w < 100:
        return image
    seen = np.frombuffer(image.constBits(), np.uint8).reshape(h, image.bytesPerLine() // 4, 4)[:, :w, 3] > 8
    if seen[:, int(w * .38) + 1:].any() or seen[int(h * .38) + 1:].any():
        return image
    rows, columns = np.flatnonzero(seen.any(1)), np.flatnonzero(seen.any(0))
    side = int(max(rows[-1], columns[-1])) + 1 if len(rows) else 1
    return image.copy(0, 0, side, side) if side > 4 else image


def onto(image, room=1.0):
    """Любой значок на наш лист, по середине."""
    sheet = blank()
    p = brush(sheet)
    k = SIDE * room / max(image.width(), image.height(), 1)
    w, h = image.width() * k, image.height() * k
    p.drawImage(QRectF((SIDE - w) / 2, (SIDE - h) / 2, w, h), image)
    p.end()
    return sheet


def system_icon(path):
    if win.WINDOWS:
        image = win.file_icon(os.path.normpath(path))
        return None if image is None else onto(trimmed(image))
    icon = QFileIconProvider().icon(QFileInfo(path))
    if icon.isNull():
        return None
    image = trimmed(icon.pixmap(256, 256).toImage())
    return None if image.isNull() else onto(image)


def link_icon(path):
    """Значок из ярлыка-ссылки (.url): так игры Steam хранят свою картинку."""
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        parser.read(path, encoding="utf-8-sig")
        file = parser.get("InternetShortcut", "IconFile", fallback="")
    except (configparser.Error, UnicodeDecodeError, OSError):
        return None
    if not file or not os.path.exists(file):
        return None
    if file.lower().endswith(".ico"):
        reader, image = QImageReader(file), QImage()
        for n in range(max(1, reader.imageCount())):                    # в .ico несколько размеров: нужен крупный
            reader.jumpToImage(n)
            one = reader.read()
            image = one if one.width() > image.width() else image
        return None if image.isNull() else onto(trimmed(image))
    return system_icon(file)


def photo(path):
    reader = QImageReader(path)
    reader.setAutoTransform(True)
    size = reader.size()
    if size.isValid() and size.width() * size.height() > 80_000_000:
        return None
    if size.isValid():
        side = max(1, min(size.width(), size.height()))
        reader.setScaledSize(size * (SIDE / side))
    got = reader.read()
    if got.isNull():
        return None
    side = min(got.width(), got.height())
    got = got.copy((got.width() - side) // 2, (got.height() - side) // 2, side, side)
    sheet = blank()
    p = brush(sheet)
    box = QRectF(10, 10, SIDE - 20, SIDE - 20)
    path_ = QPainterPath()
    path_.addRoundedRect(box, 44, 44)
    p.setClipPath(path_)
    p.drawImage(box, got)
    p.setClipping(False)
    p.setPen(QPen(QColor(255, 255, 255, 90), 3))
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(box.adjusted(1.5, 1.5, -1.5, -1.5), 43, 43)
    p.end()
    return sheet


def signed(icon, tone, words=""):
    """Своя плитка со знаком или буквой."""
    sheet = blank()
    p = brush(sheet)
    box = QRectF(12, 12, SIDE - 24, SIDE - 24)
    tile(p, box, tone)
    if words:
        text(p, box, words, 84, "#FFFFFF", 800, True)
    else:
        art.sign(p, icon, QRectF(50, 50, SIDE - 100, SIDE - 100), "#FFFFFF", 1.7)
    p.end()
    return sheet


def picture(item):
    """QImage значка. Всегда что-то отдаёт: чужой значок мог исчезнуть вместе с программой."""
    kind, path, target = item["k"], item["path"], item["target"]
    found = None
    if kind == "tool":
        from ..home import draw_thing
        found = blank()
        p = brush(found)
        box = QRectF(12, 12, SIDE - 24, SIDE - 24)
        tile(p, box, "#F1ECE4", "#FFFFFF")
        try:
            draw_thing(p, item["path"], box.adjusted(26, 26, -26, -26))
        except KeyError:
            art.sign(p, "app", box.adjusted(40, 40, -40, -40), "#2B2622")
        p.end()
        return found
    if kind == "site":
        words = (item["name"] or "?")[:1].upper()
        return signed("globe", TONES[sum(map(ord, item["name"])) % len(TONES)], words if words.isalnum() else "")
    if kind == "folder":
        return signed("dir", "#E9A23B")
    try:
        if path.lower().endswith(".url"):
            found = link_icon(path)
        elif kind == "file" and path.lower().endswith(PICTURES) and os.path.getsize(path) < 60_000_000:
            found = photo(path)
        if found is None:
            real = target if target and os.path.exists(target) else path
            found = system_icon(real) if os.path.exists(real) else None
    except OSError:
        found = None
    return found or signed("file" if kind == "file" else "app", TONES[sum(map(ord, item["name"] or "?")) % len(TONES)], "" if kind == "file" else (item["name"] or "?")[:1].upper())


def grey(image):
    """Один тон на все значки: яркость остаётся, цвет уходит."""
    plain = image.convertToFormat(QImage.Format_ARGB32)
    flat = plain.convertToFormat(QImage.Format_Grayscale8).convertToFormat(QImage.Format_ARGB32_Premultiplied)
    p = QPainter(flat)
    p.setCompositionMode(QPainter.CompositionMode_Screen)
    p.fillRect(flat.rect(), QColor(70, 70, 74))
    p.setCompositionMode(QPainter.CompositionMode_DestinationIn)
    p.drawImage(0, 0, plain)
    p.end()
    return flat


def spots_differ(tone, seen):
    """Значок собран из нескольких ровных цветных кусков? У картинок и переливов такого нет."""
    colours = (tone[seen] * 5.99).astype(np.int32)
    _, counts = np.unique(colours[:, 0] * 36 + colours[:, 1] * 6 + colours[:, 2], return_counts=True)
    big = counts[counts > .07 * len(colours)]
    return 2 <= len(big) <= 6 and big.sum() > .72 * len(colours)


def ink(image):
    """Знак из чужого значка: белый силуэт на прозрачном, его можно залить любым цветом. У плитки со знаком берём то,
    что отличается от её фона, у пёстрой картинки светлое на тёмном."""
    h, w = image.height(), image.width()
    flat = image.convertToFormat(QImage.Format_ARGB32)
    data = np.frombuffer(flat.constBits(), np.uint8).reshape(h, flat.bytesPerLine() // 4, 4)[:, :w].astype(np.float32) / 255
    solid, tone = data[..., 3], data[..., :3]
    seen = solid > .5
    if seen.sum() < 40:
        return image
    rows, columns = np.flatnonzero(seen.any(1)), np.flatnonzero(seen.any(0))
    top, low, left, right = rows[0], rows[-1] + 1, columns[0], columns[-1] + 1
    full = seen[top:low, left:right].mean()
    light = tone @ np.float32([.11, .59, .30])
    mask = None
    if full > .7:                                                  # плитка: фон у неё вдоль края
        y, x = np.mgrid[0:h, 0:w]
        cy, cx, ry, rx = (top + low) / 2, (left + right) / 2, (low - top) / 2, (right - left) / 2
        far = np.maximum(np.abs(y - cy) / ry, np.abs(x - cx) / rx) if full > .84 else np.hypot((y - cy) / ry, (x - cx) / rx)
        ring = seen & (far > .80) & (far < .92)
        if ring.sum() > 60:
            line = (y - cy) / ry
            back = np.median(tone[ring & (np.abs(line) < .5)] if (ring & (np.abs(line) < .5)).sum() > 30 else tone[ring], 0)
            spread = np.abs(tone[ring] - back).max(1)
            if np.percentile(spread, 80) < .34:
                gap = np.abs(tone - back).max(2) * seen
                most = np.percentile(gap[seen], 97)
                edge = min(.3, float(np.percentile(spread, 90)))        # перелив фона знаком не считаем
                if most > edge + .16:
                    mask = np.clip((gap - edge) / (most - edge) * 1.25, 0, 1) * solid * (far < .93)
                    if not .015 < (mask > .5).mean() < .55:
                        mask = None
    if mask is None and spots_differ(tone, seen):                  # пёстрый значок из крупных кусков (Chrome): куски разводим щелями
        near = np.zeros((h, w), np.float32)
        for d in (2, 4):
            for axis in (0, 1):
                step = np.abs(np.roll(tone, d, axis) - np.roll(tone, -d, axis)).max(2)
                near = np.maximum(near, step * (np.roll(solid, d, axis) * np.roll(solid, -d, axis) > .5))
        mask = solid * np.clip(1.25 - near * 4.5, 0, 1)
        box = top, low, left, right
        if (mask > .5).sum() < .45 * seen.sum():
            mask = None
        else:
            sheet = np.repeat((mask * 255).round().astype(np.uint8)[..., None], 4, 2)
            made = QImage(sheet.tobytes(), w, h, w * 4, QImage.Format_ARGB32_Premultiplied)
            return onto(made.copy(int(left), int(top), int(right - left), int(low - top)), .94)
    if mask is None:                                               # сам себе силуэт: пёстрое внутри отличаем яркостью
        dim, bright = np.percentile(light[seen], (6, 94))
        rich = (light - dim) / max(.12, bright - dim) if bright - dim > .22 else np.ones_like(light)
        mask = solid * (.45 + .55 * np.clip(rich, 0, 1))
        box = top, low, left, right
    else:
        rows, columns = np.flatnonzero((mask > .3).any(1)), np.flatnonzero((mask > .3).any(0))
        box = (rows[0], rows[-1] + 1, columns[0], columns[-1] + 1) if len(rows) else (top, low, left, right)
    sheet = np.zeros((h, w, 4), np.uint8)
    sheet[..., 3] = np.round(mask * 255)
    sheet[..., :3] = sheet[..., 3:]
    made = QImage(sheet.tobytes(), w, h, w * 4, QImage.Format_ARGB32_Premultiplied)
    return onto(made.copy(int(box[2]), int(box[0]), int(box[3] - box[2]), int(box[1] - box[0])), .94)


def hue(image):
    """Главный цвет значка для неоновой трубки. Серым и чёрным значкам своего цвета не хватает: отдаём None."""
    small = image.scaled(24, 24, Qt.IgnoreAspectRatio, Qt.SmoothTransformation).convertToFormat(QImage.Format_ARGB32)
    best = [0.0] * 12
    for y in range(24):
        for x in range(24):
            c = small.pixelColor(x, y)
            best[int(max(0.0, c.hueF()) * 11.99)] += c.alphaF() * c.saturationF() ** 2 * c.valueF()
    n = max(range(12), key=best.__getitem__)
    return (n + .5) / 12 if best[n] > 22 else None


class Album:
    """Готовые значки. Чужие достаём у Windows в стороне, окно их не ждёт. Первым делаем то, что попросили последним:
    список пролистали — нужны значки, которые видно сейчас, а не те, что промелькнули."""
    HANDS = 3                       # потоков: система отдаёт значок долго, а ждёт больше, чем считает
    LINE, REST = 60, 15.0           # сколько просьб помним; сколько секунд поток ждёт новых

    def __init__(self, aside=None):
        self.kept, self.queue, self.made = {}, OrderedDict(), deque()
        self.aside, self.signing = win.WINDOWS if aside is None else aside, set()
        self.lock, self.doing, self.hands, self.age = threading.Condition(), set(), [], 0
        self.tones, self.asked, self.signed, self.signer = {}, OrderedDict(), deque(), None      # цвета программ; какие знаки перерисовать; готовые; кто рисует

    def file(self, item):
        stamp = 0
        try:
            stamp = int(os.path.getmtime(item["target"] or item["path"]))
        except OSError:
            pass
        name = "".join(c for c in item["id"] if c.isalnum())[:40]
        return shelf.links() / f"{name}-{stamp}.png"

    def get(self, item, mono=False):
        """QPixmap или None, если ещё не готов. mono: False — как есть, True — серый, "ink" — один знак белым,
        ("sign", вид, цвет линии, тень) — перерисованный."""
        if isinstance(mono, tuple):
            return self.sign(item, mono)
        key = item["id"], mono
        if key in self.kept:
            return self.kept[key]
        if mono and (item["id"], False) in self.kept:                    # серый и знак делаем, только когда попросят
            image = self.kept[item["id"], False].toImage()
            self.kept[key] = QPixmap.fromImage(ink(image) if mono == "ink" else grey(image))
            return self.kept[key]
        with self.lock:
            if item["id"] not in self.doing:
                self.queue[item["id"]] = item
                self.queue.move_to_end(item["id"])
                while len(self.queue) > self.LINE:
                    self.queue.popitem(last=False)
        return None

    def sign(self, item, kind):
        """Перерисованный значок. Рисуется в стороне из готовой картинки, до тех пор None."""
        key = item["id"], (*kind, item.get("sg", ""))
        if key not in self.kept and key not in self.asked:
            base = self.get(item, False)
            if base is not None:
                self.asked[key] = dict(item), kind, base.toImage(), self.age
        return self.kept.get(key)

    def shown(self, name, kind, sg):
        """Картинка, которой значок был нарисован до сих пор."""
        return self.kept.get((name, (*kind, sg) if isinstance(kind, tuple) else kind))

    def draw_sign(self, key):
        item, kind, base, age = self.asked[key]
        try:
            own = self.tones.get(key[0], 0)
            if own == 0:
                own = self.tones[key[0]] = hue(base)
            image = signs.face(item, *kind[1:3], own, base, kind[3])
        except Exception:                                               # знак не вышел: значок остаётся своим
            image = base
        self.signed.append((key, image, age))

    def draw_signs(self):
        while True:
            left = [k for k in list(self.asked) if k not in self.signing]
            if not left:
                return
            self.signing.add(left[0])
            self.draw_sign(left[0])

    def work_signs(self):
        if self.aside and self.asked and not (self.signer and self.signer.is_alive()):
            self.signing = {k for k, *_ in self.signed}
            self.signer = threading.Thread(target=self.draw_signs, daemon=True)
            self.signer.start()
        elif not self.aside and self.asked:
            self.draw_sign(next(iter(self.asked)))
        fresh = []
        while self.signed and len(fresh) < 4:
            key, image, age = self.signed.popleft()
            self.asked.pop(key, None)
            if age == self.age:
                self.kept[key] = QPixmap.fromImage(image)
                fresh.append(key[0])
        return fresh

    def only(self, names):
        """Из списка сейчас видно только это: остальные его значки подождут."""
        with self.lock:
            for key in [k for k in self.queue if k[:2] in ("m:", "t:") and k not in names]:
                del self.queue[key]

    def waits(self):
        """Есть ли что ждать."""
        return bool(self.queue or self.doing or self.made or self.asked)

    @staticmethod
    def far(item):
        """За этим значком надо идти к системе или на диск."""
        return item["k"] in ("app", "file")

    def make(self, item):
        file, image = self.file(item) if self.far(item) else None, None
        if file is not None and file.exists():
            image = QImage(str(file))
        if image is None or image.isNull():
            image = picture(item)
            if file is not None and not item["id"].startswith("x:"):
                image.save(str(file), "PNG", 90)                        # 90 — почти без сжатия, зато быстро
        return (image,) if item["id"].startswith("m:") else (image, grey(image), ink(image))     # в списке программ нужен только сам значок

    def keep(self, name, looks):
        for kind, one in zip((False, True, "ink"), looks):
            self.kept[name, kind] = QPixmap.fromImage(one)

    def work(self):
        """Шаг в окне программы: забрать готовое и сделать одно лёгкое. Отдаёт имена того, что появилось."""
        fresh = self.work_signs()
        while self.made and len(fresh) < 6:
            age, name, pair = self.made.popleft()
            with self.lock:
                self.doing.discard(name)
            if age == self.age:
                self.keep(name, pair)
                fresh.append(name)
        with self.lock:
            near = next((k for k in reversed(self.queue) if not (self.aside and self.far(self.queue[k]))), None)
            item = self.queue.pop(near) if near is not None else None
            if self.aside and self.queue:
                self.hands = [t for t in self.hands if t.is_alive()]
                while len(self.hands) < min(self.HANDS, len(self.queue)):
                    self.hands.append(threading.Thread(target=self.run, daemon=True))
                    self.hands[-1].start()
                self.lock.notify_all()
        if item is not None:
            self.keep(near, self.make(item))
            fresh.append(near)
        return fresh

    def run(self):
        """Сторонний поток."""
        win.quiet_com()
        while True:
            with self.lock:
                name = next((k for k in reversed(self.queue) if self.far(self.queue[k])), None)
                if name is None:
                    if not self.lock.wait(self.REST):
                        return
                    continue
                item, age = self.queue.pop(name), self.age
                self.doing.add(name)
            try:
                pair = self.make(item)
            except Exception:                                           # одна кривая программа не лишит значков остальные
                image = signed("app", TONES[0], (item["name"] or "?")[:1].upper())
                pair = image,
            self.made.append((age, name, pair))
            time.sleep(.002)

    def drop(self, name=None):
        if name is None:
            self.age += 1                                               # то, что ещё делается, уже устарело
            self.tones.clear()
        for key in [k for k in self.kept if name is None or k[0] == name]:
            del self.kept[key]


# --- живые блоки ---
def clock(p, box):
    now = time.localtime()
    share = time.time() % 1
    r, c = box.width() * .44, box.center()
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#F6F3EE"))
    p.drawEllipse(c, r, r)
    p.setPen(QPen(QColor("#2222221A"), max(1.0, r * .05)))
    for n in range(12):
        a = n * math.pi / 6
        p.setPen(QPen(QColor(30, 28, 26, 150 if n % 3 == 0 else 60), max(1.0, r * .055), Qt.SolidLine, Qt.RoundCap))
        p.drawLine(c + QPointF(math.sin(a), -math.cos(a)) * r * .80, c + QPointF(math.sin(a), -math.cos(a)) * r * .88)
    second = now.tm_sec + share
    minute = now.tm_min + second / 60
    for turn, long, wide, tone in ((now.tm_hour % 12 / 12 + minute / 720, .48, .12, "#1E1B19"), (minute / 60, .70, .085, "#1E1B19"), (second / 60, .74, .04, None)):
        from ..widgets import T
        a = turn * math.tau
        p.setPen(QPen(QColor(tone or T["ac"]), max(1.2, r * wide), Qt.SolidLine, Qt.RoundCap))
        p.drawLine(c, c + QPointF(math.sin(a), -math.cos(a)) * r * long)


def media(p, box, level, t):
    """Полоски прыгают под настоящую громкость. Тихо — лежат точками."""
    own = box.adjusted(*(box.width() * q for q in (.06, .06, -.06, -.06)))
    fill = QLinearGradient(own.topLeft(), own.bottomRight())
    fill.setColorAt(0, QColor("#F0567A"))
    fill.setColorAt(1, QColor("#7B4FE0"))
    p.setPen(Qt.NoPen)
    p.setBrush(fill)
    p.drawRoundedRect(own, own.width() * .25, own.width() * .25)
    p.setBrush(QColor("#FFFFFF"))
    w = own.width() * .09
    loud = min(1.0, level * 1.7)
    for n in range(4):
        high = w + own.height() * .46 * loud * (.45 + .55 * abs(math.sin(t * (5.1 + n * 1.3) + n * 1.9)))
        x = own.center().x() + (n - 1.5) * w * 1.8 - w / 2
        p.drawRoundedRect(QRectF(x, own.center().y() - high / 2, w, high), w / 2, w / 2)


def down(p, box):
    own = box.adjusted(*(box.width() * q for q in (.06, .06, -.06, -.06)))
    tile(p, own, "#4A5568")
    art.sign(p, "down", own.adjusted(*(own.width() * q for q in (.22, .22, -.22, -.22))), "#FFFFFF", 1.8)


def trash(p, box, full):
    own = box.adjusted(*(box.width() * q for q in (.06, .06, -.06, -.06)))
    tile(p, own, "#6B6F78")
    inner = own.adjusted(*(own.width() * q for q in (.22, .22, -.22, -.22)))
    if full:                                              # из корзины торчат листы
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 210))
        for dx, turn in ((-.10, -14), (.08, 10)):
            p.save()
            p.translate(inner.center().x() + inner.width() * dx, inner.top() + inner.height() * .10)
            p.rotate(turn)
            p.drawRoundedRect(QRectF(-inner.width() * .13, -inner.height() * .17, inner.width() * .26, inner.height() * .34), 2, 2)
            p.restore()
    art.sign(p, "bin", inner, "#FFFFFF", 1.7)


def block_line(p, box, key, ink, level, t):
    """Живой блок линией, как перерисованные значки."""
    k, c = box.width() * .84 / 24, box.center()
    if key == "@clock":
        now = time.localtime()
        p.setPen(QPen(ink, 1.8 * k, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(c, 9 * k, 9 * k)
        for turn, long in ((now.tm_hour % 12 / 12 + now.tm_min / 720, 4.2), (now.tm_min / 60, 6)):
            p.drawLine(c, c + QPointF(math.sin(turn * math.tau), -math.cos(turn * math.tau)) * long * k)
    elif key == "@media":
        p.setPen(QPen(ink, 1.8 * k, Qt.SolidLine, Qt.RoundCap))
        loud = min(1.0, level * 1.7)
        for n in range(5):
            high = (2.2 + (1.6, 3.4, 5.4, 3.0, 1.4)[n] * (1 - loud) * .5 + 7 * loud * abs(math.sin(t * (5.1 + n * 1.3) + n * 1.9))) * k
            x = c.x() + (n - 2) * 3.8 * k
            p.drawLine(QPointF(x, c.y() - high), QPointF(x, c.y() + high))
    else:
        w = box.width() * .08
        art.sign(p, "down" if key == "@down" else "bin", box.adjusted(w, w, -w, -w), ink, 1.8)


BLOCKS = {"@media": "Музыка", "@down": "Загрузки", "@clock": "Часы", "@bin": "Корзина"}
