"""Страница LOVI PDF / Word / Grid: скачать, открыть, удалить. Сама программа работает в своём окне."""
import os

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPen
from PySide6.QtWidgets import QFileDialog

from .. import craft, stats, voiceparts
from ..studio import TOP, FullPage
from ..toolparts import icon_path, painter
from ..voiceparts import badge, flat, header, place_header
from ..widgets import T, button
from ..parts import font
from ..typeface import display

SIDE = 22
WIDE = 600



def _sign(p, name, rect, colour):
    """Значок инструмента внутри стекла иллюстрации."""
    p.save()
    p.translate(rect.topLeft())
    p.scale(rect.width() / 24, rect.height() / 24)
    p.setPen(QPen(QColor(colour), 1.9, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    p.drawPath(icon_path(name.partition(":")[2]))
    p.restore()


def art(glyph):
    voiceparts.EXTRA.setdefault("ico:" + glyph, _sign)
    return badge("ico:" + glyph)


TEXTS = {
    "pdfcraft": ("Всё для PDF в одной программе",
                 (("viewpdf", "Читать и искать", "быстрый просмотр, поиск по тексту"),
                  ("order", "Страницы", "соединить, разделить, повернуть, переставить"),
                  ("viewarchive", "Защита и подпись", "пароль, заполнение форм, подпись"))),
    "wordcraft": ("Документы, как в Word",
                  (("wordcraft", "DOCX и не только", "DOC, ODT, RTF, Markdown, HTML, в PDF"),
                   ("notes", "Оформление", "стили, таблицы, картинки, оглавление"),
                   ("viewplayer", "Совместная правка", "исправления, примечания, рассылки"))),
    "gridcraft": ("Таблицы, как в Excel",
                  (("gridcraft", "XLSX и CSV", "открывает XLS, ODS и XLSB"),
                   ("analysis", "500+ функций", "динамические массивы, сводные, диаграммы"),
                   ("convert", "Перевод форматов", "XLSX, CSV, TSV, JSON, HTML"))),
    "concat": ("Видеоредактор: монтаж по-взрослому",
               (("editor", "Дорожки и склейки", "обрезка, переходы, скорость, ключевые кадры"),
                ("notes", "Титры и субтитры", "стили, анимации, авто-субтитры"),
                ("viewplayer", "Эффекты и звук", "фильтры, хромакей, вырезать фон"))),
}


class CraftPage(FullPage):
    want, least = (900, 700), (760, 640)
    app, empty, many = "", "", True

    def __init__(self, box):
        super().__init__(box)
        self.consent.hide()
        self.pending, self.note, self.done_share = [], "", 0.0
        self.main_btn = self.capsule_button("", "go", self.press, 48)
        self.file_btn = self.capsule_button("Открыть файл…", "soft", self.browse, 40)
        self.drop_btn = self.capsule_button("Удалить программу", "chip", self.remove, 32)
        self.arrange()

    def capsule_button(self, text, kind, slot, tall):
        item = button(text, kind, slot)
        item.setParent(self)
        item.setStyleSheet(f"QPushButton {{ border-radius: {tall // 2 - 2}px; min-height: {tall - 2}px; "
                           f"max-height: {tall - 2}px; padding: 0 22px; font-size: 13px; }}")
        item.tall = tall
        return item

    def status(self):
        if not craft.supported():
            return "Работает на Windows и macOS"
        if craft.installed(self.app):
            return "Установлена · всё работает на этом компьютере"
        return "Скачивается один раз, дальше работает без интернета"

    # --- геометрия ---
    def card(self):
        high = min(self.height() - TOP - 76, 540)
        wide = min(WIDE, self.width() - 2 * SIDE)
        return QRectF((self.width() - wide) / 2, TOP + 56 + (self.height() - TOP - 76 - high) / 2,
                      wide, high)

    def arrange(self):
        if not hasattr(self, "drop_btn"):
            return
        place_header(self, TOP, SIDE)
        card = self.card()
        ready = craft.installed(self.app)
        busy = self.work.running
        size = craft.size(self.app) if craft.supported() else 0
        self.main_btn.setText("Отменить" if busy else "Открыть" if ready
                              else f"Скачать · {size / 1048576:.0f} МБ")
        self.main_btn.setEnabled(craft.supported())
        takes = bool(craft.APPS[self.app]["kinds"])
        self.file_btn.setVisible(ready and not busy and takes)
        self.drop_btn.setVisible(ready and not busy)
        row = [b for b in (self.main_btn, self.file_btn) if b is self.main_btn or ready and not busy and takes]
        for item in row:
            item.adjustSize()
        total = sum(max(b.width(), 220 if b is self.main_btn else 150) for b in row) + 10 * (len(row) - 1)
        x = card.center().x() - total / 2
        y = card.bottom() - 112
        for item in row:
            wide = max(item.width(), 220 if item is self.main_btn else 150)
            item.setGeometry(int(x), int(y + (48 - item.tall) / 2), wide, item.tall)
            x += wide + 10
        self.drop_btn.adjustSize()
        self.drop_btn.move(int(card.center().x() - self.drop_btn.width() / 2), int(card.bottom() - 46))

    def paintEvent(self, _):
        p = painter(self)
        header(p, self.title, self.status(), TOP, SIDE)
        card = self.card()
        flat(p, card, 30)
        headline, features = TEXTS[self.app]
        roomy = card.height() >= 500
        hero = 116 if roomy else 84
        p.drawImage(QRectF(card.center().x() - hero / 2, card.y() + 18, hero, hero), art(self.key))
        y = card.y() + 24 + hero
        p.setFont(display(17))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(card.x(), y, card.width(), 28), Qt.AlignCenter, headline)
        y += 40
        left = card.x() + 70
        for glyph, title, note in features:
            p.drawImage(QRectF(left, y - 1, 44, 44), art(glyph))
            p.setFont(font(13))
            p.setPen(QColor(T["fg"]))
            p.drawText(QRectF(left + 56, y + 3, card.width() - 130, 18), Qt.AlignLeft | Qt.AlignVCenter, title)
            p.setFont(font(11, False))
            p.setPen(QColor(T["mu"]))
            p.drawText(QRectF(left + 56, y + 23, card.width() - 130, 16), Qt.AlignLeft | Qt.AlignVCenter, note)
            y += 52
        under = card.bottom() - 138
        if self.work.running:
            bar = QRectF(card.center().x() - 130, under + 6, 260, 6)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            p.drawRoundedRect(bar, 3, 3)
            p.setBrush(QColor(T["ac"]))
            p.drawRoundedRect(QRectF(bar.x(), bar.y(), max(6.0, bar.width() * self.done_share), 6), 3, 3)
        said = self.note or (f"Откроется после скачивания: {os.path.basename(self.pending[0])}"
                             if self.pending and not self.work.running else "")
        if self.work.running:
            said, under = f"Скачиваю {self.done_share * 100:.0f}%", under - 18
        if said:
            p.setFont(font(12, False))
            p.setPen(QColor(T["mu"]))
            p.drawText(QRectF(card.x() + 16, under, card.width() - 32, 18), Qt.AlignCenter,
                       p.fontMetrics().elidedText(said, Qt.ElideMiddle, int(card.width() - 32)))
        if not craft.installed(self.app):
            p.setFont(font(10, False))
            p.setPen(QColor(T["mu"]))
            engine = {"pdfcraft": "PdfCraft", "wordcraft": "WordCraft", "gridcraft": "GridCraft", "concat": "Concat"}[self.app]
            owner = "открытый проект · лицензия AGPL-3.0" if self.app == "concat" else "от ArtCraft · лицензия MIT / Apache 2.0"
            p.drawText(QRectF(card.x(), card.bottom() - 40, card.width(), 16), Qt.AlignCenter,
                       f"Внутри программа {engine} {owner}" if self.app != "concat"
                       else f"Внутри {engine} (бета) · {owner}")

    # --- действия ---
    def refresh(self):
        super().refresh()
        self.note = ""
        self.arrange()

    def press(self):
        if self.work.running:
            self.work.cancel()
        elif craft.installed(self.app):
            self.launch([])
        else:
            self.download()

    def download(self):
        self.note, self.done_share = "", 0.0
        app, total = self.app, craft.size(self.app)

        def job(progress, cancelled):
            craft.install(app, lambda done: progress(done / total, "Скачиваю"), cancelled)
            return []

        self.work.start(job)
        self.arrange()
        self.update()

    def on_progress(self, share, caption):
        self.done_share = share
        self.update()

    def on_finished(self, result, error, stopped):
        self.note = error
        if not error and not stopped:
            stats.track("tool." + self.app)
            files, self.pending = self.pending, []
            self.launch(files)
        self.arrange()
        self.update()

    def launch(self, files):
        try:
            craft.open_files(self.app, files)
            self.note = "Открываю…"
            QTimer.singleShot(2500, self, self.settle)
        except craft.Failed as problem:
            self.note = str(problem)
        self.update()

    def settle(self):
        if self.note == "Открываю…":
            self.note = ""
            self.update()

    def remove(self):
        try:
            craft.remove(self.app)
        except craft.Failed as problem:
            self.note = str(problem)
        self.arrange()
        self.update()

    def add(self, paths):
        paths = [p for p in paths if craft.suits(p) == self.app]
        if not paths:
            return
        if craft.installed(self.app):
            self.launch(paths)
        else:
            self.pending = paths
            self.update()

    def take(self, paths):
        self.add(paths)

    def clear(self):
        self.pending, self.note = [], ""

    def browse(self):
        masks = " ".join("*" + e for e in craft.APPS[self.app]["kinds"])
        start = self.box.host.settings.get("folder", "")
        paths, _ = QFileDialog.getOpenFileNames(self.window(), "Что открыть", start,
                                                f"Файлы ({masks})")
        if paths:
            self.add(paths)

    def loaded(self):
        return self.work.running


class CutPage(CraftPage):
    key, app, title = "editor", "concat", "LOVI Cut"

    def add(self, paths):
        if paths:
            self.note = "Файлы добавь уже в окне монтажа: кнопка Import"
            self.update()


class PdfPage(CraftPage):
    key, app, title = "viewpdf", "pdfcraft", "LOVI PDF"


class WordPage(CraftPage):
    key, app, title = "wordcraft", "wordcraft", "LOVI Word"


class GridPage(CraftPage):
    key, app, title = "gridcraft", "gridcraft", "LOVI Grid"
