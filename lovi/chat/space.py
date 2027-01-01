"""«Память»: сколько занимает «Messenger», чьи это файлы, что тяжёлое и что можно убрать."""
import hashlib
import os
import shutil
import time

from PySide6.QtCore import QEasingCurve, QFile, QRectF, QVariantAnimation, Qt
from PySide6.QtGui import QColor, QPen
from PySide6.QtWidgets import QWidget

from ..convert import AUDIO_TYPES, VIDEO_TYPES
from ..studio import text
from ..toolbox import Work
from ..toolparts import painter
from ..widgets import T
from .draw import Round, appear, icon, mix, square

OLD = 30 * 86400
NOBODY = "Прошлые сеансы"
# вид: (название, значок, цвет, расширения)
KINDS = (("Фото", "photo", "#FF6B4A", (".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".heic", ".tif", ".tiff", ".svg")),
         ("Видео", "play", "#8B6CF0", VIDEO_TYPES),
         ("Звук", "speak", "#2FA372", AUDIO_TYPES),
         ("Архивы", "shrink", "#E2A52E", (".zip", ".7z", ".rar", ".tar", ".gz")),
         ("Документы", "doc", "#3B8BD4", (".pdf", ".docx", ".doc", ".xlsx", ".xls", ".pptx", ".txt", ".csv", ".cdr",
                                          ".psd", ".ai", ".fig")),
         ("Прочее", "clip", "#9A918A", ()))
ROW = 46


def weight(size):
    for unit, step in (("ГБ", 1 << 30), ("МБ", 1 << 20)):
        if size >= step:
            return f"{size / step:.1f} {unit}"
    return f"{max(1, round(size / 1024))} КБ" if size else "0 КБ"


def kind_of(name):
    ext = os.path.splitext(name)[1].lower()
    return next((n for n, kind in enumerate(KINDS) if ext in kind[3]), len(KINDS) - 1)


def digest(path, cancelled):
    mark = hashlib.blake2b(digest_size=16)
    with open(path, "rb") as file:
        while chunk := file.read(1 << 20):
            if cancelled():
                break
            mark.update(chunk)
    return mark.hexdigest()


def scan(folder, ledger, cancelled=lambda: False):
    """Все файлы папки переписки, тяжёлые первыми; copy — такая же копия уже есть."""
    found = []
    for root, _, names in os.walk(folder):
        for name in names:
            path = os.path.join(root, name)
            try:
                stat = os.stat(path)
            except OSError:
                continue
            partial = name.endswith(".part")
            found.append({"path": path, "name": "Недокачанный файл" if partial else name, "size": stat.st_size,
                          "time": stat.st_mtime, "kind": kind_of(name), "who": ledger.get(name) or NOBODY, "copy": False})
    sizes = {}
    for item in found:
        sizes.setdefault(item["size"], []).append(item)
    for same in sizes.values():
        if len(same) < 2 or not same[0]["size"]:
            continue
        seen = set()
        for item in sorted(same, key=lambda i: i["time"]):          # самый первый остаётся, остальные — копии
            if cancelled():
                break
            try:
                mark = digest(item["path"], cancelled)
            except OSError:
                continue
            item["copy"] = mark in seen
            seen.add(mark)
    return sorted(found, key=lambda i: -i["size"])


class Space(QWidget):
    def showEvent(self, event):
        appear(self)
        super().showEvent(event)

    def hideEvent(self, event):
        super().hideEvent(event)
        self.page.field.setFocus()              # иначе фокус уезжает на случайную кнопку и она обводится

    def __init__(self, page):
        super().__init__(page)
        self.page, self.files, self.picked, self.who, self.kind = page, [], set(), None, None
        self.scroll, self.sure, self.free, self.busy = 0, False, 0, False
        self.work = Work(self)
        self.work.finished.connect(self.scanned)
        self.grow = QVariantAnimation(self)                  # полосы и строки выезжают после подсчёта
        self.grow.setDuration(520)
        self.grow.setStartValue(0.0)
        self.grow.setEndValue(1.0)
        self.grow.setEasingCurve(QEasingCurve.OutCubic)
        self.grow.valueChanged.connect(lambda _: self.update())
        self.shut = Round(self, "x", "Закрыть", self.close_, 32)
        self.back = Round(self, "back", "Назад в настройки", self.back_, 36, "soft", "fg", "Настройки")
        self.bin = Round(self, "trash", "Убрать выбранное в корзину", self.remove, 36, "ac", "on", "В корзину")
        self.really = Round(self, "trash", "Подтвердить удаление", self.remove, 36, "ac", "on", "Точно убрать?")
        self.show_btn = Round(self, "folder", "Показать в папке", self.reveal, 36, "soft", "fg", "В папке")
        self.quick = [Round(self, glyph, words, slot, 28, "soft", "fg", words) for glyph, words, slot in
                      (("check", "Все", lambda: self.select(lambda f: True)),
                       ("timer", "Старше месяца", lambda: self.select(lambda f: time.time() - f["time"] > OLD)),
                       ("copy", "Копии", lambda: self.select(lambda f: f["copy"])))]
        self.setMouseTracking(True)
        self.hide()

    def present(self):
        self.who = self.kind = None
        self.fill()
        self.show()
        self.raise_()
        self.setFocus()
        self.rescan()

    def rescan(self):
        folder = self.page.engine.folder
        ledger = dict(self.page.box.host.settings.get("chat_ledger") or {})
        self.picked, self.scroll, self.sure, self.busy = set(), 0, False, True
        self.arrange()
        self.work.start(lambda progress, cancelled: scan(folder, ledger, cancelled))

    def scanned(self, files, error, stopped):
        if stopped:
            return
        self.files, self.busy = files or [], False
        self.grow.stop()
        self.grow.start()
        try:
            self.free = shutil.disk_usage(os.path.dirname(self.page.engine.folder) or ".").free
        except OSError:
            self.free = 0
        self.arrange()

    def close_(self):
        self.work.cancel()
        self.hide()

    def back_(self):
        """Шаг назад: туда, откуда сюда пришли, в настройки."""
        self.close_()
        self.page.options.present()
        self.page.options.raise_()

    # --- выбор и уборка ---
    def shown(self):
        return [f for f in self.files if (self.who is None or f["who"] == self.who)
                and (self.kind is None or f["kind"] == self.kind)]

    def select(self, wanted):
        found = {f["path"] for f in self.shown() if wanted(f)}
        self.picked = set() if found and found == self.picked else found      # повторное нажатие снимает
        if not found:
            self.page.say("Таких файлов нет")
        self.sure = False
        self.arrange()

    def chosen(self):
        return [f for f in self.files if f["path"] in self.picked]

    def remove(self):
        if not self.picked:
            return
        if not self.sure:                                    # только со второго нажатия
            self.sure = True
            return self.arrange()
        gone = failed = 0
        self.page.player.stop()
        for item in self.chosen():
            path = item["path"]
            moved = QFile.moveToTrash(path)
            moved = moved[0] if isinstance(moved, tuple) else moved
            if moved or not os.path.exists(path):
                gone += item["size"]
            else:
                failed += 1
        self.page.say(f"Не получилось убрать: {failed}" if failed else
                      f"В корзине {weight(gone)}. Место освободится, когда очистишь корзину")
        self.page.reload()
        self.rescan()

    def reveal(self):
        chosen = self.chosen()
        if chosen:
            return self.page.box.host.reveal_path(chosen[0]["path"])
        self.page.tidy("folder")

    # --- геометрия ---
    def fill(self):
        self.setGeometry(self.page.rect().adjusted(8, 48, -8, -8))

    def side(self):
        return QRectF(12, 150, 196, self.height() - 162)

    def list_box(self):
        return QRectF(220, 188, self.width() - 232, self.height() - 188 - 62)

    def rows(self):
        box = self.list_box()
        return [QRectF(box.x(), box.y() + n * ROW - self.scroll, box.width(), ROW - 4) for n in range(len(self.shown()))]

    def people(self):
        sums = {}
        for item in self.files:
            sums[item["who"]] = sums.get(item["who"], 0) + item["size"]
        return [(None, sum(sums.values()))] + sorted(sums.items(), key=lambda kv: -kv[1])

    def people_rows(self):
        side = self.side()
        return [QRectF(side.x() + 6, side.y() + 30 + n * 44, side.width() - 12, 40)
                for n in range(min(len(self.people()), int((side.height() - 36) // 44)))]

    def track(self):
        return QRectF(20, 82, self.width() - 40, 12)

    def legend(self):
        wide = (self.width() - 40) / len(KINDS)
        return [QRectF(20 + n * wide, 102, wide - 4, 34) for n in range(len(KINDS))]

    def arrange(self):
        self.shut.move(self.width() - 44, 14)
        self.back.move(20, 22)
        x = 220
        for button in self.quick:
            button.move(x, 150)
            button.setVisible(not self.busy)
            x += button.width() + 8
        some = bool(self.picked) and not self.busy
        y = self.height() - 50
        right = self.width() - 14
        for button, visible in ((self.bin, some and not self.sure), (self.really, some and self.sure)):
            button.setVisible(visible)
            button.move(right - button.width(), y)
        self.show_btn.setVisible(not self.busy)
        self.show_btn.move(right - (self.really.width() if self.sure else self.bin.width() if some else -8)
                           - self.show_btn.width() - 8, y)
        spare = max(0, len(self.shown()) * ROW - int(self.list_box().height()))
        self.scroll = max(0, min(self.scroll, spare))
        self.update()

    def resizeEvent(self, _):
        self.arrange()

    # --- мышь и клавиши ---
    def mousePressEvent(self, event):
        at = event.position()
        if event.button() != Qt.LeftButton or self.busy:
            return
        for n, box in enumerate(self.legend()):
            if box.contains(at):
                self.kind, self.scroll, self.picked, self.sure = None if self.kind == n else n, 0, set(), False
                return self.arrange()
        for (who, _), box in zip(self.people(), self.people_rows()):
            if box.contains(at):
                self.who, self.scroll, self.picked, self.sure = who, 0, set(), False
                return self.arrange()
        if self.list_box().contains(at):
            for item, row in zip(self.shown(), self.rows()):
                if row.contains(at):
                    self.picked ^= {item["path"]}
                    self.sure = False
                    return self.arrange()

    def mouseMoveEvent(self, event):
        at = event.position()
        hot = any(box.contains(at) for box in (*self.legend(), *self.people_rows())) or \
            self.list_box().contains(at) and any(row.contains(at) for row in self.rows())
        self.setCursor(Qt.PointingHandCursor if hot else Qt.ArrowCursor)
        self.update()

    def wheelEvent(self, event):
        self.scroll -= event.angleDelta().y() // 2
        self.arrange()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Escape, Qt.Key_Backspace):
            self.back_()
        elif event.key() == Qt.Key_Delete:
            self.remove()

    # --- рисунок ---
    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["bg"]))
        p.drawRoundedRect(QRectF(self.rect()), 24, 24)
        total = sum(f["size"] for f in self.files)
        p.setBrush(mix(T["card"], "#3B8BD4", .18))
        left = self.back.x() + self.back.width() + 14              # «назад», за ней значок и вес
        p.drawRoundedRect(QRectF(left, 14, 52, 52), 18, 18)
        icon(p, "disk", square(left + 26, 40, 28), "#3B8BD4", 2)
        text(p, QRectF(left + 64, 14, 300, 30), "Считаю…" if self.busy else weight(total), 24, T["fg"], 900,
             align=Qt.AlignLeft | Qt.AlignVCenter)
        note = f"Память «Messenger» · файлов: {len(self.files)} · свободно на диске {weight(self.free)}" if not self.busy else "Смотрю папку переписки"
        text(p, QRectF(left + 64, 44, self.width() - left - 120, 18), note, 12, T["mu"], 600, align=Qt.AlignLeft | Qt.AlignVCenter)
        self.paint_kinds(p, total)
        self.paint_people(p, total)
        self.paint_files(p)
        chosen = self.chosen()
        words = f"Выбрано {len(chosen)} · {weight(sum(f['size'] for f in chosen))}" if chosen else \
            "Свои отправленные оригиналы не считаются и не трогаются"
        text(p, QRectF(220, self.height() - 50, self.width() - 470, 36), words, 12 if chosen else 10,
             T["fg" if chosen else "mu"], 800 if chosen else 600, align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)

    def grown(self):
        return 1.0 if self.grow.state() != QVariantAnimation.Running else float(self.grow.currentValue())

    def paint_kinds(self, p, total):
        """Цветная полоса по видам и подписи-фильтры."""
        track = self.track()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(track, 6, 6)
        sums = [sum(f["size"] for f in self.files if f["kind"] == n) for n in range(len(KINDS))]
        x = track.x()
        for n, size in enumerate(sums):
            if size and total:
                wide = max(5.0, track.width() * size / total * self.grown())
                tone = QColor(KINDS[n][2])
                tone.setAlphaF(1.0 if self.kind in (None, n) else .25)
                p.setBrush(tone)
                p.drawRoundedRect(QRectF(x, track.y(), min(wide, track.right() - x) - 2, track.height()), 5, 5)
                x += wide
        for n, ((label, _, colour, _), box) in enumerate(zip(KINDS, self.legend())):
            if self.kind == n:
                p.setPen(Qt.NoPen)
                p.setBrush(mix(T["card"], colour, .2))
                p.drawRoundedRect(box, 11, 11)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(colour))
            p.drawEllipse(square(box.x() + 11, box.y() + 11, 8))
            text(p, QRectF(box.x() + 20, box.y() + 3, box.width() - 22, 16), label, 11, T["fg"], 800,
                 align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
            text(p, QRectF(box.x() + 20, box.y() + 18, box.width() - 22, 14), weight(sums[n]), 10, T["mu"], 600,
                 align=Qt.AlignLeft | Qt.AlignVCenter)

    def paint_people(self, p, total):
        side = self.side()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(side, 20, 20)
        text(p, QRectF(side.x() + 16, side.y() + 8, 150, 18), "Чьи файлы", 12, T["mu"], 800,
             align=Qt.AlignLeft | Qt.AlignVCenter)
        for (who, size), box in zip(self.people(), self.people_rows()):
            on = who == self.who
            p.setPen(QPen(QColor(T["ac"]), 1.4) if on else Qt.NoPen)
            p.setBrush(mix(T["card"], T["ac"], .1) if on else Qt.NoBrush)
            p.drawRoundedRect(box, 12, 12)
            name = who or "Все чаты"
            text(p, QRectF(box.x() + 10, box.y() + 4, box.width() - 80, 18), name, 12, T["fg"], 800,
                 align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
            text(p, QRectF(box.right() - 76, box.y() + 4, 66, 18), weight(size), 11, T["mu"], 700,
                 align=Qt.AlignRight | Qt.AlignVCenter)
            bar = QRectF(box.x() + 10, box.bottom() - 12, box.width() - 20, 4)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            p.drawRoundedRect(bar, 2, 2)
            if size and total:
                p.setBrush(QColor(T["ac"]))
                p.drawRoundedRect(QRectF(bar.x(), bar.y(), max(4.0, bar.width() * size / total * self.grown()), 4), 2, 2)

    def paint_files(self, p):
        box, files = self.list_box(), self.shown()
        if not files and not self.busy:
            p.setPen(Qt.NoPen)
            p.setBrush(mix(T["card"], "#2FA372", .16))
            p.drawRoundedRect(square(box.center().x(), box.y() + 80, 64), 22, 22)
            icon(p, "check", square(box.center().x(), box.y() + 80, 30), "#2FA372", 2.4)
            text(p, QRectF(box.x(), box.y() + 124, box.width(), 18), "Здесь чисто", 14, T["fg"], 900)
            text(p, QRectF(box.x(), box.y() + 146, box.width(), 16), "Принятые и собранные файлы появятся тут", 11,
                 T["mu"], 600)
            return
        p.save()
        p.setClipRect(box)
        mouse = self.mapFromGlobal(self.cursor().pos())
        biggest = max((f["size"] for f in files), default=1) or 1
        for item, row in zip(files, self.rows()):
            if not row.intersects(box):
                continue
            row = row.translated((1 - self.grown()) * (30 + (row.y() - box.y()) * .25), 0)
            on = item["path"] in self.picked
            label, glyph, colour, _ = KINDS[item["kind"]]
            p.setPen(QPen(QColor(T["ac"]), 1.4) if on else Qt.NoPen)
            p.setBrush(mix(T["card"], T["ac"], .1) if on else mix(T["card"], T["ac"], .04) if row.contains(mouse)
                       else QColor(T["card"]))
            p.drawRoundedRect(row, 13, 13)
            tick = QRectF(row.x() + 10, row.center().y() - 9, 18, 18)
            p.setPen(Qt.NoPen if on else QPen(mix(T["card"], T["mu"], .7), 1.5))
            p.setBrush(QColor(T["ac"]) if on else Qt.NoBrush)
            p.drawRoundedRect(tick, 6, 6)
            if on:
                icon(p, "check", square(tick.center().x(), tick.center().y(), 13), "#FFFFFF", 3)
            tile = QRectF(row.x() + 36, row.center().y() - 15, 30, 30)
            p.setPen(Qt.NoPen)
            p.setBrush(mix(T["card"], colour, .16))
            p.drawRoundedRect(tile, 10, 10)
            icon(p, glyph, square(tile.center().x(), tile.center().y(), 16), colour, 2.1)
            room = row.width() - 166
            text(p, QRectF(row.x() + 76, row.y() + 4, room, 18), item["name"], 12, T["fg"], 700,
                 align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
            when = time.strftime("%d.%m.%Y", time.localtime(item["time"]))
            text(p, QRectF(row.x() + 76, row.y() + 22, room, 16),
                 f"{item['who']} · {when}" + (" · копия" if item["copy"] else ""), 10, T["mu"], 600,
                 align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
            text(p, QRectF(row.right() - 90, row.y() + 4, 80, 18), weight(item["size"]), 12, T["fg"], 900,
                 align=Qt.AlignRight | Qt.AlignVCenter)
            bar = max(3.0, 70 * item["size"] / biggest * self.grown())            # насколько тяжёлый рядом с самым тяжёлым
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(colour))
            p.drawRoundedRect(QRectF(row.right() - 10 - bar, row.y() + 29, bar, 4), 2, 2)
        p.restore()
