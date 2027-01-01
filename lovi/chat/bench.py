"""Мастерская поверх переписки: обработать присланное фото и сразу ответить, или ужать тяжёлое перед отправкой."""
import os
import time
import zipfile

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from .. import compress as press
from .. import convert, toolwork
from ..studio import text
from ..toolbox import Work
from ..toolparts import painter
from . import marks
from .marks import NIGHT as N
from .draw import Round, appear, icon, mix, square

PACKED = (".jpg", ".jpeg", ".png", ".webp", ".heic", ".mp4", ".mov", ".mkv", ".mp3", ".m4a", ".zip", ".7z", ".rar")
HEAVY = {"img": 4 * 1048576, "vid": 25 * 1048576}
LEVELS = (("Как есть", None, "doc"), ("Легче", .5, "feather"), ("Совсем лёгкий", .2, "shrink"))
ACTIONS = {"cut": ("Без фона", "wand", "remove_background", {}),
           "x2": ("Увеличено ×2", "grow", "upscale", {"factor": 2}),
           "x4": ("Увеличено ×4", "grow", "upscale", {"factor": 4}),
           "svg": ("В векторе", "vector", "vectorize_picture", {"format": "svg"})}


def weight(size):
    return f"{size / 1048576:.1f} МБ" if size >= 1048576 else f"{max(1, round(size / 1024))} КБ"


def heavy(path):
    """Стоит ли предлагать ужать этот файл."""
    kind = press.kind_of(path)
    try:
        return kind in HEAVY and os.path.getsize(path) > HEAVY[kind]
    except OSError:
        return False


def zipped(paths, folder, progress, cancelled):
    """Сложить файлы в один ZIP; фото и видео не пережимаются: только время уйдёт."""
    os.makedirs(folder, exist_ok=True)
    target = convert.free_path(folder, f"Файлы ({len(paths)}) {time.strftime('%d.%m %H-%M')}", "zip")
    total, moved, used = sum(os.path.getsize(p) for p in paths) or 1, 0, set()
    try:
        with zipfile.ZipFile(target, "w") as box:
            for path in paths:
                stem, ext = os.path.splitext(os.path.basename(path))
                name, n = stem + ext, 2
                while name.casefold() in used:
                    name, n = f"{stem} ({n}){ext}", n + 1
                used.add(name.casefold())
                info = zipfile.ZipInfo.from_file(path, name)
                info.compress_type = zipfile.ZIP_STORED if ext.lower() in PACKED else zipfile.ZIP_DEFLATED
                with open(path, "rb") as source, box.open(info, "w") as out:
                    while chunk := source.read(1 << 20):
                        if cancelled():
                            raise toolwork.Cancelled()
                        out.write(chunk)
                        moved += len(chunk)
                        progress(moved / total, "Пакую в архив")
    except BaseException:
        if os.path.exists(target):
            os.remove(target)
        raise
    return target


class Bench(QWidget):
    def showEvent(self, event):
        appear(self)
        super().showEvent(event)

    def hideEvent(self, event):
        super().hideEvent(event)
        self.page.field.setFocus()              # иначе фокус уезжает на случайную кнопку и она обводится

    def __init__(self, page):
        super().__init__(page)
        self.page, self.mode, self.state = page, "", ""
        self.pid, self.mid, self.source, self.made, self.note = None, None, "", "", ""
        self.title, self.glyph, self.share, self.held = "", "wand", 0.0, False
        self.paths, self.weights, self.level = [], {}, 1
        self.work = Work(self)
        self.work.progress.connect(self.progressed)
        self.work.finished.connect(self.done)
        self.shut = Round(self, "x", "Закрыть", self.close_, 32, marks.RAISE, marks.INK)
        self.main = Round(self, "up", "Отправить", self.go, 38, "ac", "on", "Отправить")
        self.side = Round(self, "folder", "Показать в папке", self.show_file, 38, marks.RAISE, marks.INK, "В папке")
        self.whole = Round(self, "shrink", "Запаковать в ZIP и отправить", self.pack, 38, "ac", "on", "Одним архивом")
        self.apart = Round(self, "up", "Отправить файлы по отдельности", lambda: self.send(self.paths), 38, marks.RAISE, marks.INK,
                           "По отдельности")
        for button in (self.shut, self.main, self.side, self.whole, self.apart):
            button.corner = 6
        self.hide()

    # --- открыть ---
    def open(self, mode, title, glyph):
        self.mode, self.title, self.glyph, self.share, self.note, self.made = mode, title, glyph, 0.0, "", ""
        self.held = False
        self.fill()
        self.show()
        self.raise_()
        self.setFocus()

    def photo(self, pid, mid, path, action):
        """Действие над присланным фото; результат можно сразу отправить в ответ."""
        title, glyph, skill, args = ACTIONS[action]
        self.pid, self.mid, self.source = pid, mid, path
        self.open("photo", title, glyph)
        self.state = "busy"
        folder = self.page.engine.folder
        self.arrange()

        def job(progress, cancelled):
            from ..llm import skills
            os.makedirs(folder, exist_ok=True)
            made = getattr(skills, skill)([path], dict(args), progress, cancelled, {"folder": folder})
            return made[0]

        self.work.start(job)

    def squeeze(self, pid, paths):
        """Тяжёлые фото и видео: сначала показать, сколько будут весить."""
        self.pid, self.mid, self.paths, self.weights, self.level = pid, None, list(paths), {}, 1
        self.open("squeeze", "Тяжеловато", "shrink")
        self.state = "busy"
        self.arrange()
        big = [p for p in self.paths if heavy(p)]

        def job(progress, cancelled):
            found = {}
            for n, path in enumerate(big):
                progress(n / len(big), "Считаю, насколько можно ужать")
                try:
                    found[path] = press.load(path, cancelled)
                except Exception:               # не прочитался: уйдёт как есть
                    continue
            return found

        self.work.start(job)

    def bundle(self, pid, paths):
        """Больше десяти файлов: предложить один архив."""
        self.pid, self.mid, self.paths = pid, None, list(paths)
        self.open("pack", "Много файлов", "shrink")
        self.state = "ready"
        self.arrange()

    def pack(self):
        paths, folder = list(self.paths), self.page.engine.folder
        self.state, self.share, self.note = "sending", 0.0, "Пакую в архив"
        self.arrange()

        def job(progress, cancelled):
            return [zipped(paths, folder, progress, cancelled)]

        self.work.start(job)

    def close_(self):
        self.work.cancel()
        self.state, self.mode = "", ""
        self.hide()

    # --- ход и итог ---
    def progressed(self, share, caption):
        self.share, self.note = share, caption or self.note
        self.update()

    def done(self, result, error, stopped):
        if stopped or not self.mode:
            return
        if error:
            self.state, self.note = "failed", error
        elif self.mode == "photo":
            self.state, self.made = "ready", result
        elif self.state == "busy":
            self.state, self.weights = "ready", result
        else:                                   # сжали — отправляем
            return self.send(result)
        self.arrange()

    def go(self):
        if self.mode == "photo":
            return self.send([self.made])
        level = LEVELS[self.level][1]
        if level is None:
            return self.send(self.paths)
        sources, paths = dict(self.weights), list(self.paths)
        folder = self.page.engine.folder
        self.state, self.share, self.note = "sending", 0.0, "Сжимаю"
        self.arrange()

        def job(progress, cancelled):
            os.makedirs(folder, exist_ok=True)
            ready = []
            for n, path in enumerate(paths):
                source = sources.get(path)
                if source is None:
                    ready.append(path)
                    continue
                result = press.compress(source, level, folder, cancelled=cancelled,
                                        progress=lambda v, n=n: progress((n + v) / len(paths), "Сжимаю"))
                ready.append(result.path if result.path and not result.error else path)
            return ready

        self.work.start(job)

    def send(self, paths):
        engine = self.page.engine
        peer = engine.peers.get(self.pid)
        if not peer or not peer.online:
            self.state, self.note = "failed", "Он сейчас не в сети. Файл сохранён, отправишь позже"
            return self.arrange()
        if self.mid and peer.find(self.mid):
            engine.replying[peer.id] = self.mid
        for path in paths[:50]:
            engine.send_file(peer.id, path)
        self.close_()
        self.page.set_veil(False)
        self.page.reload()

    def show_file(self):
        if self.made and os.path.exists(self.made):
            self.page.box.host.reveal_path(self.made)

    # --- геометрия и ввод ---
    def fill(self):
        self.setGeometry(self.page.rect().adjusted(8, 48, -8, -8))

    def card(self):
        high = 120 + 56 * min(4, len(self.paths)) + 110 if self.mode == "squeeze" else 320 if self.mode == "pack" else 460
        high = min(high, self.height() - 20)
        return QRectF((self.width() - 500) / 2, (self.height() - high) / 2, 500, high)

    def segments(self):
        card = self.card()
        wide = (card.width() - 48) / 3
        return [QRectF(card.x() + 24 + n * wide, card.bottom() - 112, wide - 6, 44) for n in range(3)]

    def arrange(self):
        card = self.card()
        self.shut.move(int(card.right() - 44), int(card.y() + 14))
        ready = self.state == "ready"
        choose = ready and self.mode == "pack"
        self.main.setVisible(ready and not choose)
        self.side.setVisible(ready and self.mode == "photo")
        self.whole.setVisible(choose)
        self.apart.setVisible(choose)
        y = int(card.bottom() - 56)
        left = int(card.center().x() - (self.apart.width() + 10 + self.whole.width()) / 2)
        self.apart.move(left, y)
        self.whole.move(left + self.apart.width() + 10, y)
        if self.side.isVisibleTo(self):
            total = self.main.width() + 10 + self.side.width()
            left = int(card.center().x() - total / 2)
            self.side.move(left, y)
            self.main.move(left + self.side.width() + 10, y)
        else:
            self.main.move(int(card.center().x() - self.main.width() / 2), y)
        self.update()

    def resizeEvent(self, _):
        if self.mode:
            self.arrange()

    def mousePressEvent(self, event):
        spot = event.position()
        if self.mode == "squeeze" and self.state == "ready":
            for n, box in enumerate(self.segments()):
                if box.contains(spot):
                    self.level = n
                    return self.update()
        if self.mode == "photo" and self.state == "ready" and self.stage().contains(spot):
            self.held = True                    # зажал — видишь, как было
            self.update()

    def mouseReleaseEvent(self, _):
        if self.held:
            self.held = False
            self.update()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.close_()
        elif event.key() in (Qt.Key_Return, Qt.Key_Enter) and self.state == "ready":
            self.go()

    # --- рисунок ---
    def stage(self):
        card = self.card()
        return QRectF(card.x() + 20, card.y() + 62, card.width() - 40, card.height() - 150)

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(8, 6, 5, 185))
        p.drawRoundedRect(QRectF(self.rect()), 16, 16)
        card = self.card()
        p.setBrush(QColor(0, 0, 0, 70))
        p.drawRoundedRect(card.translated(0, 10), 10, 10)
        p.setBrush(QColor(N["card"]))
        p.drawRoundedRect(card, 10, 10)
        badge = QRectF(card.x() + 20, card.y() + 14, 34, 34)
        p.setBrush(mix(N["card"], N["ac"], .16))
        p.drawRoundedRect(badge, 6, 6)
        icon(p, self.glyph, square(badge.center().x(), badge.center().y(), 19), N["ac"], 2)
        text(p, QRectF(card.x() + 64, card.y() + 20, 300, 22), self.title, 16, N["fg"], 900,
             align=Qt.AlignLeft | Qt.AlignVCenter)
        if self.state == "failed":
            middle = card.center()
            p.setBrush(mix(N["card"], N["bad"], .14))
            p.drawRoundedRect(square(middle.x(), middle.y() - 30, 64), 6, 6)
            icon(p, "x", square(middle.x(), middle.y() - 30, 28), N["bad"], 2.4)
            p.setPen(QColor(N["fg"]))
            f = p.font()
            f.setPixelSize(12)
            p.setFont(f)
            p.drawText(QRectF(card.x() + 40, middle.y() + 14, card.width() - 80, 90),
                       Qt.AlignHCenter | Qt.TextWordWrap, self.note)
        elif self.mode == "photo":
            self.paint_photo(p, card)
        elif self.mode == "squeeze":
            self.paint_squeeze(p, card)
        elif self.mode == "pack":
            self.paint_pack(p, card)

    def ring(self, p, middle):
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(N["soft"]), 7))
        p.drawEllipse(square(middle.x(), middle.y(), 84))
        p.setPen(QPen(QColor(N["ac"]), 7, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(square(middle.x(), middle.y(), 84), 90 * 16, -int(360 * 16 * max(.04, min(1.0, self.share))))
        text(p, square(middle.x(), middle.y(), 80), f"{self.share * 100:.0f}%", 16, N["fg"], 900)
        text(p, QRectF(middle.x() - 220, middle.y() + 58, 440, 18), self.note or "Начинаю…", 12, N["mu"], 600)

    def paint_photo(self, p, card):
        stage = self.stage()
        if self.state == "busy":
            return self.ring(p, stage.center())
        clip = QPainterPath()
        clip.addRoundedRect(stage, 16, 16)
        p.save()
        p.setClipPath(clip)
        p.fillRect(stage, mix(N["card"], "#000000", .06))
        for row in range(int(stage.height() // 14) + 1):            # шахматка: видно прозрачность
            for column in range(row % 2, int(stage.width() // 14) + 1, 2):
                p.fillRect(QRectF(stage.x() + column * 14, stage.y() + row * 14, 14, 14),
                           mix(N["card"], "#000000", .12))
        shot = marks.load(self.source if self.held else self.made)
        if shot:
            p.drawPixmap(marks.fit(stage.adjusted(6, 6, -6, -6), shot), shot, QRectF(shot.rect()))
        else:
            text(p, stage, os.path.basename(self.made), 13, N["fg"], 700)
        p.restore()
        chip = QRectF(stage.x() + 10, stage.y() + 10, 92, 22)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 150))
        p.drawRoundedRect(chip, 6, 6)
        text(p, chip, "Было" if self.held else "Стало", 11, "#FFFFFF", 800)
        try:
            text(p, QRectF(stage.x(), stage.bottom() + 6, stage.width(), 18),
                 f"{weight(os.path.getsize(self.made))} · зажми картинку, чтобы увидеть как было", 11, N["mu"], 600)
        except OSError:
            pass

    def paint_pack(self, p, card):
        if self.state == "sending":
            return self.ring(p, QPointF(card.center().x(), card.center().y() - 20))
        middle = QPointF(card.center().x(), card.y() + 122)
        for turn, shade in ((-13, .35), (9, .6), (0, 1.0)):              # стопка листов
            p.save()
            p.translate(middle)
            p.rotate(turn)
            sheet = QRectF(-31, -40, 62, 80)
            p.setPen(QPen(mix(N["card"], N["ac"], .55 * shade), 1.6))
            p.setBrush(mix(N["card"], N["ac"], .10 * shade))
            p.drawRoundedRect(sheet, 6, 6)
            p.restore()
        text(p, square(middle.x(), middle.y(), 60), str(len(self.paths)), 24, N["ac"], 900)
        size = sum(os.path.getsize(path) for path in self.paths if os.path.exists(path))
        text(p, QRectF(card.x(), middle.y() + 58, card.width(), 20), f"{len(self.paths)} файлов · {weight(size)}",
             15, N["fg"], 900)
        text(p, QRectF(card.x(), middle.y() + 82, card.width(), 16), "Одним архивом ему проще принять и не растерять",
             11, N["mu"], 600)

    def paint_squeeze(self, p, card):
        if self.state in ("busy", "sending"):
            return self.ring(p, QPointF(card.center().x(), card.center().y() - 20))
        level = LEVELS[self.level][1]
        y = card.y() + 62
        before = after = 0
        for n, path in enumerate(self.paths):
            source = self.weights.get(path)
            try:
                size = os.path.getsize(path)
            except OSError:
                size = 0
            light = press.size_at(source, level) if source is not None and level is not None else size
            light = min(light, size)
            before, after = before + size, after + light
            if n < 4:
                row = QRectF(card.x() + 20, y + n * 56, card.width() - 40, 50)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(N["soft"]))
                p.drawRoundedRect(row, 6, 6)
                tile = QRectF(row.x() + 8, row.y() + 8, 34, 34)
                p.setBrush(QColor(N["card"]))
                p.drawRoundedRect(tile, 6, 6)
                kind = press.kind_of(path)
                icon(p, "play" if kind == "vid" else "photo" if kind == "img" else "doc",
                     square(tile.center().x(), tile.center().y(), 17), N["ac"], 2)
                text(p, QRectF(row.x() + 52, row.y(), row.width() - 220, 50), os.path.basename(path), 12, N["fg"], 700,
                     align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
                tail = weight(size) if light >= size else f"{weight(size)} → {weight(light)}"
                text(p, QRectF(row.right() - 164, row.y(), 152, 50), tail, 12,
                     N["mu"] if light >= size else N["ok"], 800, align=Qt.AlignRight | Qt.AlignVCenter)
        bottom = y + 56 * min(4, len(self.paths))
        total = f"Всего {weight(before)}" if after >= before else \
            f"Всего {weight(after)} вместо {weight(before)} · легче на {100 - after * 100 // max(1, before)}%"
        more = f" · ещё файлов: {len(self.paths) - 4}" if len(self.paths) > 4 else ""
        text(p, QRectF(card.x(), bottom + 4, card.width(), 18), total + more, 12, N["fg"], 700)
        for n, ((label, _, glyph), box) in enumerate(zip(LEVELS, self.segments())):
            on = n == self.level
            p.setPen(QPen(QColor(N["ac"]), 1.6) if on else Qt.NoPen)
            p.setBrush(mix(N["card"], N["ac"], .12) if on else QColor(N["soft"]))
            p.drawRoundedRect(box, 6, 6)
            icon(p, glyph, square(box.x() + 20, box.center().y(), 16), N["ac"] if on else N["mu"], 2)
            text(p, box.adjusted(34, 0, -4, 0), label, 12, N["fg"] if on else N["mu"], 800,
                 align=Qt.AlignLeft | Qt.AlignVCenter)
