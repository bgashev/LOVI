"""Раздел «Инструменты»: витрина карточек и экран каждого инструмента."""
import importlib
import os
import sys
import tempfile
import threading
import time

from PySide6.QtCore import QEasingCurve, QObject, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QIcon, QImage, QKeySequence, QPainter, QPainterPath, QPen,
                           QPixmap, QShortcut)
from PySide6.QtWidgets import (QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QScrollArea, QVBoxLayout, QWidget)

from .dropline import DropLine
from .lightpass import LightPass, shots
from . import engine
from . import frost, pindock
from .widgets import corner, reduced_motion
from .rail import HomeBack, NoNav
from . import holidays, snow, warmup
from .curtain import SLOW, Curtain
from . import store as appstore
from . import brush, convert, pdfmaker, photo, photoframe, stats, toolwork, viewers, voice, voiceparts
from .screentext import glyphs
from . import bgscan
from .voicelayers import VoiceLayers
from .brushview import Canvas
from .compressor import Player
from .consent import Consent
from .island import COMPRESSOR, CONVERTER, KEYS, TOOLS as TOOLS_AT
from .genfill import GenFill
from .home import Ask, Folder, Row
from .parts import ActButton, font
from .pinsheet import FULL as PIN_FULL, HINT as PIN_HINT, Drop as PinDrop, PinSheet
from .photoparts import (BandBar, Capsule, Curve, FilterTile, Onward, PhotoView, Renderer, Section, ZoomBar,
                         CropBox, pixmap as pil_to_pixmap)
from .smart import halt
from .toolparts import (field_rect, draw_name, blend, Compare, Dial, DropZone, Grid, Palette, Swatches, Tile, Timeline,
                        heading, image_from_png, painter, pixmap_in, read_stamp, stamp)
from .depth import IconButton
from .voiceparts import Empty, Icons, Segments, Track, capsule
from .cutoutparts import (BACK_NAMES, Backs, Choice, Drop, Film, Glass, Go, Hero, Layer, Menu, Note, Onward as GlassOnward,
                          Option, Slide, Soft, Stage, Tools, Where)
from .widgets import T, WINDOW, Segmented, animate, button, restyle, window_shape
from . import journal

TOP, BOTTOM, SIDE = 52, 78, 28
SWITCH_CELL, SWITCH_COUNT = 116, 3   # переключатель режимов «Photo»: ширина ячейки и число режимов


ORIGIN = {}   # временная копия, перенесённая между режимами «Photo» → исходное фото: «рядом» значит рядом с ним


def hub_room(page):
    """Сколько места у подсказки шапки слева от переключателя режимов «Photo»; вне него ограничения нет."""
    if not getattr(page, "in_hub", False):
        return None
    return max(120, (page.width() - SWITCH_CELL * SWITCH_COUNT) // 2 - (SIDE + 52) - 16)
COLUMN, INNER, EDGE = 260, 224, 20  # «Студия»: колонка настроек, её содержимое и отступ справа
# ключ, название, подсказка, событие статистики
TOOLS = (("qr", "QR-код", "Свой стиль и проверка", "tool.qr"),
         ("cutout", "Удалить фон", "Человек, товар, кот", "tool.bg"),
         ("photo", "Редактор фото", "Кадр, цвет, зерно", "tool.photo"),
         ("editor", "Cut", "Монтаж: три режима, титры, слова", "tool.editor"),
         ("video", "Быстрая обрезка", "Без монтажа", "tool.trim_video"),
         ("audio", "Аудиоредактор", "Резать, клеить, голос под музыку", "tool.trim_audio"),
         ("analysis", "Анализ звука", "Аккорды и тональности", "tool.analysis"),
         ("voice", "Удалить голос", "Минус и голос", "tool.voice"),
         ("metro", "Метроном", "Темп, доли, 10 звуков", "tool.metro"),
         ("tuner", "Тюнер", "Гитара, бас, скрипка, голос", "tool.tuner"),
         ("dictate", "Диктовка везде", "Голос в любое поле", "tool.dictate"),
         ("notes", "Нотный редактор", "Писать и слушать ноты", "tool.notes"),
         ("record", "Запись экрана", "Экран, окно, область", "tool.record"),
         ("upscale", "Увеличить изображение", "×2 и ×4 нейросетью", "tool.upscale"),
         ("vector", "Растр в вектор", "SVG и PDF из картинки", "tool.vector"),
         ("llm", "LOVI AI", "Свой чат", "tool.llm"),
         ("touchpad", "TouchPad", "Мышь в телефоне", "tool.touchpad"),
         ("webcam", "Камера", "Телефон: вебка и микрофон", "tool.webcam"),
         ("disk", "Analyzer", "Автозагрузка и память", "tool.disk"),
         ("timer", "Timer", "Выключить, сон, не спать", "tool.timer"),
         ("hotkey", "HotKey", "Одно нажатие, цепочка дел", "tool.hotkey"),
         ("qwerty", "QWERTY", "Чинит раскладку сама", "tool.qwerty"),
         ("clicker", "Clicker", "Нажимает вместо тебя", "tool.clicker"),
         ("visor", "Visor", "Рука вместо мыши", "tool.visor"),
         ("locker", "Locker", "Замок на файлы и программы", "tool.locker"),
         ("widget", "Widget", "Виджеты на рабочем столе", "tool.widget"),
         ("chat", "Messenger", "Чат по своей сети", "tool.chat"),
         ("dock", "Dock", "Программы под рукой", "tool.dock"),
         ("scanner", "Сканер", "Бумага в чистый PDF", "tool.scanner"),
         ("viewphoto", "Photo", "Правки, увеличить, убрать фон", "tool.view_photo"),
         ("viewplayer", "Плеер", "Видео и звук", "tool.view_player"),
         ("viewpdf", "PDF", "Листы, подпись, пометки", "tool.view_pdf"),
         ("viewcdr", "CDR", "Макеты", "tool.view_cdr"),
         ("viewarchive", "Архив", "ZIP, 7z, RAR", "tool.view_archive"),
         ("viewtorrent", "Торрент", "Загрузки", "tool.view_torrent"))
INSIDE_PHOTO = ("photo", "cutout", "upscale")  # режимы «Photo», отдельных карточек нет
SOON = ()  # капсула «В разработке»: сейчас таких нет
FRESH = ("widget", "dock", "hotkey", "qwerty", "clicker", "visor", "locker", "chat")  # «NEW» в углу, пока инструмент не открыли
PDF_OLD = {"split": 1, "join": 1, "order": 1}  # бывшие инструменты: теперь режим «Страницы»
VIEWERS = {"viewphoto": "photo", "viewplayer": "player", "viewpdf": "pdf", "viewcdr": "cdr",
           "viewarchive": "archive", "viewtorrent": "torrent"}
# слова, по которым инструмент находится поиском, кроме названия и подсказки
WORDS = {"chat": "messenger рядом чат мессенджер переписка локальная сеть сообщения отправить коллеге голосовые шифрование без интернета near chat lan",
         "locker": "локер замок пароль запаролить зашифровать шифрование защитить папку файл программу pin пин блокировка lock сейф скрыть приложение",
         "visor": "визор камера жесты рука мышь управление руками веб-камера ладонь щипок visor gesture",
         "bridge": "мост дроп телефон передать отправить файлы айфон airdrop qr",
         "webcam": "веб камера вебка микрофон телефон webcam zoom obs",
         "touchpad": "тачпад мышь телефон пульт клавиатура bluetooth управление touchpad",
         "disk": "analyzer анализатор автозагрузка автозапуск службы ccleaner память диск место занято анализ большие файлы дубликаты очистка windirstat",
         "scanner": "сканер отсканировать скан документ бумага договор чек паспорт телефон камера pdf пдф сфотографировать лист camscanner",
         "timer": "таймер выключение выключить сон спать перезагрузка перезагрузить отбой не спать бодрствование кофеин caffeine",
         "hotkey": "горячие клавиши хоткей hot key сценарий автоматизация макрос сочетание шорткат сокращения ударение жирный зачеркнуть цепочка",
         "qwerty": "раскладка qwerty йцукен punto switcher пунто свитчер опечатки ghbdtn не тот язык переключить клавиатура исправить слово",
         "clicker": "кликер автокликер кликать нажимать повторять мышь запись действий макрос робот рутина автоматизация clicker",
         "widget": "виджет виджеты рабочий стол часы календарь заметка погода html свой виджет widget",
         "dock": "док панель запуска ярлыки программы игры закрепить панель задач лаунчер launcher taskbar mac",
         "llm": "ии нейросеть чат gpt llm ai модель qwen gemma помощник перевод текст",
         "loader": "скачать ссылка youtube instagram tiktok download",
         "convert": "конвертировать формат переделать mp4 mp3 jpg png pdf",
         "compress": "сжать уменьшить вес размер",
         "qr": "считать прочитать с экрана что зашито кьюар куар штрихкод", "cutout": "вырезать фон прозрачный png",
         "photo": "картинка обрезать яркость стереть объект ластик", "editor": "монтаж клип ролик текст титры видеоредактор lovi cut",
         "video": "обрезать ролик mp4", "audio": "обрезать звук музыка mp3 рингтон склеить записать голос подложить музыку сведение",
         "analysis": "bpm темп тональность аккорды лады музыка расшифровка текст речь субтитры стенограмма", "voice": "минус вокал караоке", "metro": "метроном темп ритм bpm такт доли музыка репетиция тап",
         "dictate": "диктовка голос печатать текст микрофон речь распознавание надиктовать горячая клавиша",
         "tuner": "тюнер настроить гитару струны строй нота камертон частота герц питч бас укулеле скрипка вокал",
         "notes": "ноты нотный редактор партитура табулатура табы музыка сочинить нотная запись сканер нот распознать ноты с фото с бумаги сфотографировать ноты",
         "record": "скринкаст запись видео микрофон", "upscale": "апскейл качество резкость увеличить",
         "vector": "трассировка svg вектор логотип corel", "split": "pdf листы разрезать",
         "join": "pdf склеить объединить", "order": "pdf повернуть переставить",
         "viewphoto": "lovi photo фото фоторедактор редактор просмотрщик изображений картинки открыть heic gif увеличить апскейл качество резкость удалить фон вырезать прозрачный png кадр обрезать цвет яркость зерно фильтры стереть объект ластик убрать лишнее",
         "viewplayer": "медиаплеер видео музыка аудио смотреть слушать",
         "viewpdf": "просмотрщик пдф документ читать редактор подпись разделить соединить склеить объединить листы порядок страниц повернуть",
         "viewcdr": "coreldraw корел макет cdr просмотрщик",
         "viewarchive": "архиватор распаковать запаковать zip rar 7z winrar bandizip сжать папку",
         "viewtorrent": "торрент torrent magnet qbittorrent скачать раздача"}
# разделы программы тоже лежат на витрине
SECTIONS = (("loader", "Загрузчик", "Скачать по ссылке"),
            ("convert", "Конвертер", "Сменить формат"),
            ("compress", "Компрессор", "Уменьшить вес"))
# витрина: ключ, название, подсказка, значок, что внутри. Конвертер и компрессор
# повторяются там, где умеют работать с этим типом файлов
CATEGORIES = (
    ("video", "Видео", "", "", ("loader", "editor", "video", "record", "webcam", "viewplayer", "voice", "convert", "compress")),
    ("audio", "Аудио", "", "", ("loader", "audio", "voice", "analysis", "metro", "tuner", "notes", "dictate", "viewplayer", "convert", "compress")),
    ("photo", "Фото", "", "", ("viewphoto", "scanner", "vector", "viewcdr", "convert", "compress")),
    ("other", "Прочее", "", "", ("viewpdf", "scanner", "bridge", "chat", "qr", "viewarchive", "viewtorrent", "touchpad", "visor", "locker", "disk", "timer", "hotkey", "qwerty", "clicker", "widget", "dock")))
# не инструменты, но лежат рядом с ними
EXTRA = (("bridge", "Drop", "Файлы между устройствами"),)
PHOTO = tuple(pdfmaker.TYPES)


def suits(key, path):
    ext = os.path.splitext(path)[1].lower()
    if key in ("qr", "record", "llm", "touchpad", "webcam", "disk", "metro", "tuner", "dictate", "timer", "hotkey", "qwerty", "clicker", "widget", "dock", "visor"):  # файлы с витрины не берут
        return False
    if key == "chat":     # любой файл можно отправить соседу
        return True
    if key == "locker":   # с витрины берёт только уже запертое; папки и файлы кладут прямо в него
        return ext == ".lovilock"
    if key in SOON:   # инструмент в разработке: файлы ему не предлагаем
        return False
    if key == "lookphoto":
        return viewers.kind_of(path) == "photo"
    if key in VIEWERS:
        return viewers.kind_of(path) == VIEWERS[key]
    if key in ("upscale", "vector"):
        return ext in PHOTO
    if key == "scanner":
        return ext in PHOTO or ext in (".pdf", ".heic", ".heif")
    if key in ("cutout", "photo", "lphoto"):
        return ext in PHOTO or ext == ".gif"
    if key == "notes":
        return ext in (".lovinotes", ".musicxml", ".mxl")
    if key == "editor":
        return ext in convert.VIDEO_TYPES or ext in convert.AUDIO_TYPES or ext in PHOTO
    if key == "video":
        return ext in convert.VIDEO_TYPES
    if key == "audio":
        return ext in convert.AUDIO_TYPES
    if key == "analysis":
        return ext in convert.AUDIO_TYPES or ext in convert.VIDEO_TYPES
    if key == "voice":
        return ext in convert.AUDIO_TYPES or ext in convert.VIDEO_TYPES
    return ext == ".pdf"


def qpixmap(image):
    """Картинка Pillow → QPixmap."""
    image = image.convert("RGBA")
    data = image.tobytes()
    return QPixmap.fromImage(QImage(data, image.width, image.height, image.width * 4,
                                    QImage.Format_RGBA8888).copy())


def pil_pixmap(path, side):
    """Картинка (в том числе HEIC) → QPixmap не больше side по длинной стороне."""
    try:
        data, w, h = pdfmaker.miniature(path, side)
    except Exception:
        return QPixmap()
    return QPixmap.fromImage(QImage(data, w, h, w * 4, QImage.Format_RGBA8888).copy())


def brush_icon(color):
    """Кисточка: ручка по диагонали, обойма и мазок краски."""
    pix = QPixmap(72, 72)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(3, 3)
    p.setPen(QPen(QColor(color), 3.2, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(QPointF(20.5, 3.5), QPointF(12.5, 11.5))
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    tip = QPainterPath(QPointF(9.4, 11.6))
    tip.lineTo(12.4, 14.6)
    tip.cubicTo(12.6, 20.5, 7.5, 22, 2.5, 20.5)
    tip.cubicTo(5.6, 18.8, 3.8, 12.4, 9.4, 11.6)
    p.drawPath(tip)
    p.end()
    return QIcon(pix)


GAP = 0.1   # с, не чаще сообщать ход работы


class Work(QObject):
    """Одна работа в фоне: ход, отмена, итог."""
    progress = Signal(float, str)
    finished = Signal(object, str, bool)  # итог, причина неудачи, прервали ли

    def __init__(self, parent=None):
        super().__init__(parent)
        self.stop = threading.Event()
        self.running, self.share, self.thread = False, 0.0, None
        self.caption, self.outcome = "", ""  # для островка задач
        self.progress.connect(self._note)
        self.finished.connect(self._end)  # первым: к этому мигу итог у экрана уже будет

    def _note(self, share, caption):
        self.share, self.caption = share, caption

    def _end(self, _, error, stopped):
        self.running = False
        self.outcome = "stopped" if stopped else "error" if error else "done"

    gen = 0   # номер работы: итог старой, уже заменённой работы не трогает новую

    def start(self, job):
        self.stop.set()   # прежняя работа, если ещё идёт, останавливается
        self.stop = threading.Event()
        self.running, self.share = True, 0.0
        self.caption, self.outcome = "", ""
        stop = self.stop
        self.gen += 1
        me = self.gen

        said = [-1.0, None]   # когда и с какой подписью последний раз сообщали ход

        def tell(share, caption=""):
            if me != self.gen:
                return
            # не чаще 10 раз в секунду: частые сигналы только дёргают экран
            now = time.monotonic()
            if caption == said[1] and share < 1 and now - said[0] < GAP:
                return
            said[0], said[1] = now, caption
            self.progress.emit(share, caption)

        def work():
            result, error, stopped = None, "", False
            try:
                result = job(tell, stop.is_set)
            except toolwork.Cancelled:
                stopped = True
            except toolwork.Failed as problem:
                error = str(problem)
            except engine.Failure as problem:      # уже объяснена по-человечески
                error = str(problem)
            except MemoryError:
                error = "не хватило памяти"
            except Exception as problem:
                error = pdfmaker.reason(problem)
            if me == self.gen:   # иначе это ответ на прежний, уже заменённый запрос
                self.finished.emit(result, error, stopped)

        self.thread = threading.Thread(target=work, daemon=True)
        self.thread.start()

    def cancel(self):
        self.stop.set()


class Page(QWidget):
    """Общее у всех инструментов: шапка, пустое состояние, нижняя кнопка и работа."""
    key = title = ""
    kinds = ""      # что просить в окне выбора
    empty = ""      # заголовок зоны броска
    verb = "Готово"

    def __init__(self, box):
        super().__init__(box)
        self.box = box
        self.outputs = []
        self.error = ""
        self.setFocusPolicy(Qt.ClickFocus)
        self.back_btn = HomeBack()
        self.back_btn.clicked.connect(lambda _=False: box.back())
        self.back_btn.setAccessibleName("Назад к инструментам")
        self.back_btn.setParent(self)
        self.zone = DropZone(self.key, self.empty, self)
        self.zone.clicked.connect(lambda _=False: self.browse())
        self.go_btn = ActButton()
        self.go_btn.setParent(self)
        self.go_btn.clicked.connect(lambda _=False: self.press())
        self.another = button("Другой файл", "soft", self.clear)
        self.another.setParent(self)
        self.share = button("На телефон", "soft", lambda: self.box.send(self.outputs, "phone"))
        self.share.setToolTip("Передать готовое по Wi-Fi")
        self.share.setParent(self)
        self.share.hide()
        self.dest = Segmented((("near", "Рядом"), ("lovi", "В LOVI"), ("pick", "Выбрать…")),
                              box.host.settings.get("tool_dest", "near"), 92, 32, True)
        self.dest.setParent(self)
        self.dest_tip()
        self.dest.changed.connect(self.dest_changed)
        self.consent = Consent(self)
        self.work = Work(self)
        self.work.progress.connect(self.on_progress)
        self.work.finished.connect(self.on_finished)
        self.hide()

    # --- что переопределяют ---
    def loaded(self):
        return False

    def add(self, paths):
        raise NotImplementedError

    def job(self):
        """Функция для фонового потока: (progress, cancelled) → список готовых файлов."""
        raise NotImplementedError

    def action(self):
        return self.verb, True

    def status(self):
        return ""

    def parts(self):
        """Виджеты, видимые только когда файл уже есть."""
        return []

    def controls(self):
        """Переключатели над нижней кнопкой."""
        return []

    def layout_body(self, area):
        pass

    def lock(self, on):
        pass

    def forget(self):
        pass

    # --- общее ---
    def browse(self):
        pictures = "Картинки (%s)" % " ".join("*" + e for e in PHOTO)
        mask = {"cutout": pictures, "photo": pictures,
                "video": "Видео (%s)" % " ".join("*" + e for e in convert.VIDEO_TYPES),
                "audio": "Звук (%s)" % " ".join("*" + e for e in convert.AUDIO_TYPES),
                "voice": "Песня или видео (%s)" % " ".join(
                    "*" + e for e in (*convert.AUDIO_TYPES, *convert.VIDEO_TYPES))}.get(
                    self.key, "PDF (*.pdf)")
        start = self.box.host.settings.get("folder", "")
        paths, _ = QFileDialog.getOpenFileNames(self.window(), self.empty, start, mask)
        if paths:
            self.box.take(paths)

    def folder(self, source):
        near = os.path.dirname(os.path.abspath(ORIGIN.get(source, source)))
        own = self.box.host.settings.get("tool_folder", "")
        if self.dest.key() == "pick" and os.path.isdir(own) and os.access(own, os.W_OK):
            return own
        if self.dest.key() == "near" and os.access(near, os.W_OK):
            return near
        folder = self.box.host.settings["folder"]
        os.makedirs(folder, exist_ok=True)
        return folder

    def dest_changed(self, key):
        if key == "pick" and not self.pick_folder():  # передумали: возвращаем как было
            before = self.box.host.settings.get("tool_dest", "near")
            if before != "pick" or not os.path.isdir(
                    self.box.host.settings.get("tool_folder", "")):
                self.dest.select("near" if before == "pick" else before)
            return
        self.box.host.set_option("tool_dest", key)
        self.dest_tip()
        self.fresh()

    def pick_folder(self):
        settings = self.box.host.settings
        folder = QFileDialog.getExistingDirectory(
            self.window(), "Куда сохранить",
            settings.get("tool_folder") or settings.get("folder", ""))
        if folder:
            self.box.host.set_option("tool_folder", folder)
        return bool(folder)

    def dest_tip(self):
        own = self.box.host.settings.get("tool_folder", "")
        self.dest.setToolTip("Куда сохранить: рядом с оригиналом, в папку загрузок или в свою"
                             + (f"\nСвоя: {own}" if own else ""))

    def fresh(self):
        """Что-то поменяли: прошлый итог больше не про это."""
        if self.work.running:
            return
        self.outputs, self.error = [], ""
        self.refresh()

    def refresh(self):
        has = self.loaded()
        self.zone.setVisible(not has)
        for item in (*self.parts(), self.go_btn, self.dest):
            item.setVisible(has)
        for item in self.controls():
            item.setVisible(has)
        self.another.setVisible(has and not self.work.running)
        if has and not self.work.running:
            if self.outputs:
                self.go_btn.setEnabled(True)
                self.go_btn.set_state("done", "Готово · показать в папке")
            elif self.error:
                self.go_btn.setEnabled(True)
                self.go_btn.set_state("error", self.error[:1].upper() + self.error[1:])
                self.go_btn.setToolTip(self.error)
            else:
                text, ready = self.action()
                self.go_btn.setToolTip("")
                self.go_btn.set_state("ready", text)
                self.go_btn.setEnabled(ready)
        self.arrange()
        self.show_share()
        self.update()

    def show_share(self):
        """«На телефон» у готовых файлов; там, где есть «Дальше», пункт лежит в нём."""
        ready = bool(self.outputs) and not self.work.running and not hasattr(self, "menu")
        self.share.setVisible(ready)
        if ready:
            self.share.adjustSize()
            self.share.move(self.another.x() - self.share.width() - 8, self.another.y())
            self.share.raise_()

    def press(self):
        if self.work.running:
            self.work.cancel()
            return
        if self.outputs:
            self.box.host.show_path(self.outputs[0])
            return
        if self.error:
            self.error = ""
            self.refresh()
            return
        try:
            job = self.job()
        except (toolwork.Failed, OSError) as problem:
            self.error = str(problem)
            self.refresh()
            return
        self.go_btn.run(0.0, caption="Готовлюсь…")
        self.lock(True)
        self.dest.setEnabled(False)
        self.another.hide()
        self.work.start(job)
        self.box.busy.emit()

    def on_progress(self, share, caption):
        if self.work.running:
            self.go_btn.run(share, caption=f"{caption} {share * 100:.0f}%")

    def on_finished(self, result, error, stopped):
        self.lock(False)
        self.dest.setEnabled(True)
        self.outputs = list(result or [])
        self.error = error
        event = self.stat_event()
        if self.outputs and event:
            stats.track(event)
        elif error:
            stats.track("tool.fail")
        if self.outputs:
            self.done()
        self.refresh()
        self.box.busy.emit()

    def done(self):
        pass

    def stat_event(self):
        """Что записать в статистику при успехе."""
        return next(t[3] for t in TOOLS if t[0] == self.key)

    def clear(self):
        if self.work.running:
            return
        self.forget()
        self.outputs, self.error = [], ""
        self.refresh()

    # --- геометрия и шапка ---
    def head_width(self):
        return self.width() - 260

    def arrange(self):
        w, h = self.width(), self.height()
        for item in self.findChildren(QPushButton):  # иконки перекрашиваются вместе с темой
            if hasattr(item, "_glyph"):
                paint_glyph(item)
        self.back_btn.setGeometry()
        self.another.adjustSize()
        self.another.move(w - SIDE - self.another.width(), TOP + 8)
        self.zone.setGeometry(field_rect(w, h))
        bottom = h - BOTTOM - 56
        self.go_btn.setGeometry(w - SIDE - 296, bottom, 296, 56)
        self.dest.move(SIDE, bottom + 12)
        x = SIDE
        for item in self.controls():
            item.move(x, bottom - 42)
            x += item.width() + 12
        top = TOP + 60
        low = bottom - (54 if self.controls() else 12)
        self.layout_body(QRectF(SIDE, top, w - 2 * SIDE, max(low - top, 40)).toRect())

    def resizeEvent(self, _):
        self.arrange()
        self.show_share()
        self.consent.setGeometry(self.rect())

    def paintEvent(self, _):
        p = painter(self)
        if getattr(self, "new_head", False):   # общая шапка эталона: «назад», название, подсказка
            from .voiceparts import header
            room = hub_room(self)
            limit = self.head_width() if room is None else min(room, self.head_width())
            header(p, self.title, p.fontMetrics().elidedText(self.status(), Qt.ElideRight,
                                                             int(limit)), TOP, SIDE, room)
            return
        p.setPen(QColor(T["fg"]))
        named = draw_name(p, QRectF(SIDE + 44, TOP + 4, self.width() - 260, 28), self.title, 20)
        p.setFont(font(12, False))
        p.setPen(QColor(T["mu"]))
        wide = self.head_width()
        p.drawText(QRectF(SIDE + 44, TOP + 32, wide, 20), Qt.AlignLeft | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(self.status(), Qt.ElideRight, int(wide)))


# --- PDF ----------------------------------------------------------------------
class PdfPage(Page):
    """Общее для инструментов с PDF: плитки и их картинки."""

    def __init__(self, box):
        super().__init__(box)
        self.documents = {}
        self.grid = Grid(self)
        self.grid.render = self.thumb
        self.grid.changed.connect(self.fresh)
        self.grid.wanted.connect(self.browse)

    def parts(self):
        return [self.grid]

    def loaded(self):
        return bool(self.grid.tiles)

    def lock(self, on):
        self.grid.locked = on
        for item in self.controls():
            item.setEnabled(not on)

    def thumb(self, tile):
        from PySide6.QtPdf import QPdfDocument
        document = self.documents.get(tile.path)
        if document is None:
            document = QPdfDocument(self)
            if document.load(tile.path) != QPdfDocument.Error.None_:
                return None
            self.documents[tile.path] = document
        size = document.pagePointSize(tile.page)
        if size.isEmpty():
            return None
        k = 224 / max(size.width(), size.height())
        picture = document.render(tile.page, QSize(max(round(size.width() * k), 1),
                                                   max(round(size.height() * k), 1)))
        if picture.isNull():
            return None
        paper = QImage(picture.size(), QImage.Format_RGB32)
        paper.fill(Qt.white)
        from PySide6.QtGui import QPainter
        p = QPainter(paper)
        p.drawImage(0, 0, picture)
        p.end()
        return QPixmap.fromImage(paper)

    def forget(self):
        self.grid.fill([])
        for document in self.documents.values():  # на Windows файл иначе остаётся занят
            document.close()
            document.deleteLater()
        self.documents = {}

    def layout_body(self, area):
        self.grid.setGeometry(area)


class OnePdf(PdfPage):
    def __init__(self, box):
        super().__init__(box)
        self.path = ""

    def add(self, paths):
        path = paths[0]
        try:
            total = toolwork.page_count(path)
            if not total:
                raise toolwork.Failed("в документе нет страниц")
        except toolwork.Failed as problem:
            self.box.say(str(problem).capitalize())
            return
        self.forget()
        self.path, self.outputs, self.error = path, [], ""
        self.grid.fill([Tile(path, i, str(i + 1)) for i in range(total)])
        self.arrived()
        self.refresh()

    def arrived(self):
        pass

    def forget(self):
        super().forget()
        self.path = ""

    def name(self):
        return os.path.basename(self.path)


class Split(OnePdf):
    key, title, empty = "split", "Разделить PDF", "Брось сюда PDF"

    def __init__(self, box):
        super().__init__(box)
        self.grid.pick = True
        self.mode = Segmented((("pick", "Выбранные в один"), ("each", "Каждую отдельно"),
                               ("ranges", "По диапазонам")), "pick", 138, 32, True)
        self.mode.setParent(self)
        self.mode.changed.connect(lambda _: self.mode_changed())
        self.field = QLineEdit(self)
        self.field.setObjectName("search")
        self.field.setPlaceholderText("Например: 1-3, 5, 8-")
        self.field.setFixedSize(220, 38)
        self.field.textChanged.connect(lambda _: self.ranges_changed())
        self.refresh()

    def controls(self):
        return [self.mode] + ([self.field] if self.mode.key() == "ranges" else [])

    def mode_changed(self):
        self.field.setVisible(self.mode.key() == "ranges" and self.loaded())
        self.grid.pick = self.mode.key() == "pick"
        if self.mode.key() == "each":
            for tile in self.grid.tiles:
                tile.group = -1
        self.ranges_changed()

    def groups(self):
        return toolwork.parse_ranges(self.field.text(), len(self.grid.tiles))

    def ranges_changed(self):
        for tile in self.grid.tiles:
            tile.group = -1
        if self.mode.key() == "ranges" and self.loaded():
            try:
                for number, group in enumerate(self.groups()):
                    for page in group:
                        self.grid.tiles[page].group = number
            except toolwork.Failed:
                pass
        keep = [t.on for t in self.grid.tiles]
        if self.mode.key() != "pick":
            for tile in self.grid.tiles:
                tile.on = False
        self.kept = keep
        self.grid.update()
        self.fresh()

    def arrived(self):
        self.field.clear()
        self.mode_changed()

    def status(self):
        if not self.loaded():
            return "Нужные страницы в новый файл, оригинал не меняется"
        tail = " · нажимай на страницы, Shift выделяет подряд" if self.mode.key() == "pick" else ""
        return f"{self.name()} · {len(self.grid.tiles)} стр.{tail}"

    def action(self):
        mode = self.mode.key()
        if mode == "each":
            return f"Разложить на {len(self.grid.tiles)} файлов", True
        if mode == "ranges":
            try:
                count = len(self.groups())
            except toolwork.Failed as problem:
                return (str(problem) if self.field.text().strip() else "Впиши номера страниц"), False
            return f"Сохранить · файлов: {count}", True
        count = sum(t.on for t in self.grid.tiles)
        return (f"Сохранить {count} стр." if count else "Выбери страницы"), bool(count)

    def job(self):
        mode, path, folder = self.mode.key(), self.path, self.folder(self.path)
        if mode == "pick":
            pages = [(path, t.page, 0) for t in self.grid.tiles if t.on]
            stem = os.path.splitext(self.name())[0] + " — выбранное"
            return lambda progress, cancelled: [toolwork.build_pdf(
                pages, folder, stem, lambda v: progress(v, "Собираю"), cancelled)]
        groups = [[t.page] for t in self.grid.tiles] if mode == "each" else self.groups()
        return lambda progress, cancelled: toolwork.split_pdf(
            path, groups, folder, lambda v: progress(v, "Разделяю"), cancelled)


class Order(OnePdf):
    key, title, empty = "order", "Порядок страниц", "Брось сюда PDF"

    def __init__(self, box):
        super().__init__(box)
        self.grid.move_ = self.grid.turn = self.grid.drop = True
        self.reset_btn = button("Вернуть как было", "soft", self.restore)
        self.reset_btn.setParent(self)
        self.reset_btn.adjustSize()
        self.refresh()

    def controls(self):
        return [self.reset_btn]

    def restore(self):
        path = self.path
        if path:
            self.add([path])

    def changed(self):
        return [(t.page, t.turn) for t in self.grid.tiles] != [
            (i, 0) for i in range(self.total)]

    def arrived(self):
        self.total = len(self.grid.tiles)

    def status(self):
        if not self.loaded():
            return "Тяни страницы мышью, поворачивай и убирай лишние"
        return f"{self.name()} · {len(self.grid.tiles)} из {self.total} стр. · тяни, чтобы переставить"

    def action(self):
        ready = self.changed()
        return ("Сохранить новый PDF" if ready else "Пока всё как было"), ready

    def job(self):
        pages = [(self.path, t.page, t.turn) for t in self.grid.tiles]
        folder = self.folder(self.path)
        stem = os.path.splitext(self.name())[0] + " — порядок"
        return lambda progress, cancelled: [toolwork.build_pdf(
            pages, folder, stem, lambda v: progress(v, "Собираю"), cancelled)]


class Join(PdfPage):
    key, title, empty = "join", "Соединить PDF", "Брось сюда несколько PDF"

    def __init__(self, box):
        super().__init__(box)
        self.grid.move_ = self.grid.drop = self.grid.add = True
        self.counts = {}
        self.another.setText("Очистить")
        self.refresh()

    def add(self, paths):
        tiles = list(self.grid.tiles)
        for path in paths:
            try:
                count = toolwork.page_count(path)
            except toolwork.Failed as problem:
                self.box.say(f"{os.path.basename(path)}: {problem}")
                continue
            self.counts[path] = count
            tiles.append(Tile(path, 0, f"{os.path.splitext(os.path.basename(path))[0]}"))
        self.grid.fill(tiles)
        self.fresh()

    def status(self):
        if not self.loaded():
            return "Порядок плиток = порядок страниц в готовом файле"
        pages = sum(self.counts.get(t.path, 0) for t in self.grid.tiles)
        return f"Файлов: {len(self.grid.tiles)} · страниц: {pages} · тяни, чтобы переставить"

    def action(self):
        count = len(self.grid.tiles)
        return (f"Соединить · файлов: {count}", True) if count > 1 else ("Добавь ещё PDF", False)

    def job(self):
        paths = [t.path for t in self.grid.tiles]
        counts = dict(self.counts)
        folder = self.folder(paths[0])
        stem = os.path.splitext(os.path.basename(paths[0]))[0] + " — вместе"

        def work(progress, cancelled):
            pages = [(path, n, 0) for path in paths for n in range(counts[path])]
            return [toolwork.build_pdf(pages, folder, stem,
                                       lambda v: progress(v, "Соединяю"), cancelled)]

        return work


# --- обрезка -------------------------------------------------------------------
class Thought(QObject):
    """Вести от ИИ-кисти из фонового потока."""
    step = Signal(int, str)
    ready = Signal(int, str, object, str)


class Loader(QObject):
    """Кадры и волна для дорожки: считаются в фоне, устаревшее отбрасывается."""
    info = Signal(int, object, str)
    frame = Signal(int, int, bytes)
    sound = Signal(int, str, str)
    wave = Signal(int, object)
    edge = Signal(int, str, bytes)


class Trimmer(Page):
    FRAMES = 12

    def __init__(self, box):
        super().__init__(box)
        self.path, self.info, self.visit = "", None, 0
        self.loader = Loader(self)
        self.loader.info.connect(self.on_info)
        self.loader.frame.connect(self.on_frame)
        self.loader.wave.connect(self.on_wave)
        self.loader.edge.connect(self.on_edge)
        self.line = Timeline(self)
        self.line.changed.connect(self.moved)
        self.fields = {}
        for end, hint in (("a", "Начало"), ("b", "Конец")):
            field = QLineEdit(self)
            field.setObjectName("time")
            field.setAlignment(Qt.AlignCenter)
            field.setFixedSize(92, 32)
            field.setAccessibleName(hint)
            field.editingFinished.connect(lambda end=end: self.typed(end))
            self.fields[end] = field
        self.span = QWidget(self)
        self.span.paintEvent = self.paint_span
        self.span.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.edges = {}
        self.wanted = set()
        self.later = QTimer(self)
        self.later.setSingleShot(True)
        self.later.timeout.connect(self.load_edges)

    def loaded(self):
        return self.info is not None

    def parts(self):
        return [self.line, self.span, *self.fields.values()]

    def add(self, paths):
        path = paths[0]
        self.forget()
        self.path, self.outputs, self.error = path, [], ""
        self.visit += 1
        visit, loader, video = self.visit, self.loader, self.key == "video"

        def load():
            try:
                info = toolwork.media_info(path)
                if video and not info["video"]:
                    raise toolwork.Failed("в файле нет картинки")
                if not video and not info["audio"]:
                    raise toolwork.Failed("в файле нет звука")
            except Exception as problem:
                loader.info.emit(visit, None, str(problem))
                return
            loader.info.emit(visit, info, "")
            stale = lambda: visit != self.visit
            try:
                if video:
                    for i in range(self.FRAMES):
                        if stale():
                            return
                        second = info["duration"] * (i + .5) / self.FRAMES
                        loader.frame.emit(visit, i, toolwork.frame_at(path, second, 160))
                else:
                    loader.wave.emit(visit, toolwork.waveform(path, info["duration"], 400, stale))
            except Exception:
                journal.note()  # без картинки дорожка тоже работает

        self.refresh()
        threading.Thread(target=load, daemon=True).start()

    def on_info(self, visit, info, error):
        if visit != self.visit:
            return
        if info is None:
            self.path = ""
            self.box.say(error[:1].upper() + error[1:])
            return
        self.info = info
        self.line.reset(info["duration"], self.key == "audio")
        if self.key == "video":
            self.line.frames = [None] * self.FRAMES
        self.show_times()
        self.refresh()
        self.wanted = {"a", "b"}
        self.later.start(0)

    def on_frame(self, visit, index, data):
        if visit == self.visit and index < len(self.line.frames):
            self.line.frames[index] = QPixmap.fromImage(image_from_png(data))
            self.line.update()

    def on_wave(self, visit, peaks):
        if visit == self.visit:
            self.line.peaks = peaks
            self.line.update()

    def moved(self, end):
        self.show_times()
        self.wanted |= {"a", "b"} if end == "both" else {end}
        self.later.start(140)
        self.fresh()
        self.span.update()

    def show_times(self):
        for end, field in self.fields.items():
            field.setText(stamp(getattr(self.line, end)))

    def typed(self, end):
        if not self.loaded() or self.work.running:
            return
        value = read_stamp(self.fields[end].text())
        if value is not None and abs(value - getattr(self.line, end)) > .05:
            self.line.set_end(end, value)
        self.show_times()

    def load_edges(self):
        pass

    def on_edge(self, visit, end, data):
        if visit == self.visit:
            self.edges[end] = QPixmap.fromImage(image_from_png(data))
            self.update()

    def lock(self, on):
        self.line.locked = on
        for item in (*self.fields.values(), *self.controls()):
            item.setEnabled(not on)

    def forget(self):
        self.visit += 1
        self.path, self.info, self.edges, self.wanted = "", None, {}, set()

    def length(self):
        return self.line.b - self.line.a

    def action(self):
        whole = self.length() > self.line.length - .05
        return ("Сдвинь ручки на дорожке" if whole else f"Вырезать {stamp(self.length())}"), not whole

    def job(self):
        path, a, b, folder = self.path, self.line.a, self.line.b, self.folder(self.path)
        exact, fade = self.options()
        return lambda progress, cancelled: [toolwork.trim(
            path, a, b, folder, exact, fade, lambda v: progress(v, "Вырезаю"), cancelled)]

    def place_row(self, y, area):
        a, b = self.fields["a"], self.fields["b"]
        a.move(area.left(), y)
        b.move(area.right() - b.width(), y)
        self.span.setGeometry(area.left() + 104, y, max(area.width() - 208, 10), 32)

    def paint_span(self, _):
        if not self.loaded():
            return
        p = painter(self.span)
        p.setFont(font(13))
        p.setPen(QColor(T["mu"]))
        p.drawText(self.span.rect(), Qt.AlignCenter,
                   f"кусок {stamp(self.length())} из {stamp(self.line.length)}")


class VideoTrim(Trimmer):
    key, title, empty = "video", "Быстрая обрезка", "Брось сюда видео"

    def __init__(self, box):
        super().__init__(box)
        self.mode = Segmented((("fast", "Без потерь"), ("exact", "Точно по кадру")), "exact",
                              130, 32, True)
        self.mode.setParent(self)
        self.mode.changed.connect(lambda _: (self.fresh(), self.update()))
        self.screen = QRectF()
        self.viewer = None  # экран просмотра, создаётся по первой просьбе
        self.watch_btn = button("▶  Смотреть", "soft", self.toggle_watch)
        self.watch_btn.setParent(self)
        self.watch_btn.setFixedSize(138, 32)
        self.watch_btn.setToolTip("Проиграть выбранный кусок (пробел)")
        self.close_btn = button("К кадрам", "soft", self.close_watch)
        self.close_btn.setParent(self)
        self.close_btn.setFixedSize(100, 32)
        self.close_btn.hide()
        self.refresh()

    def controls(self):
        watching = self.viewer is not None and not self.viewer.isHidden()
        return [self.mode, self.watch_btn, *([self.close_btn] if watching else [])]

    # --- просмотр ---
    def toggle_watch(self):
        if not self.loaded() or self.work.running:
            return
        if self.viewer is None:
            try:
                from .screen import Screen
                self.viewer = Screen(self)
            except Exception:
                self.box.say("На этом компьютере нечем показать видео")
                return
            self.viewer.at.connect(self.played)
            self.viewer.state.connect(self.watch_state)
            self.viewer.broken.connect(self.watch_broken)
        if self.viewer.isHidden():
            self.viewer.setGeometry(self.screen.toRect())
            self.viewer.open(self.path, self.line.a, self.line.b)
            self.refresh()
        else:
            self.viewer.toggle()
        self.setFocus()

    def watch_state(self, playing):
        self.watch_btn.setText("❚❚  Пауза" if playing else "▶  Смотреть")

    def watch_broken(self):
        self.close_watch()
        self.box.say("Этот формат не открывается в просмотре, но обрезать его можно")

    def played(self, second):
        if self.viewer and not self.viewer.isHidden():
            self.line.head = second
            self.line.update()

    def close_watch(self):
        if self.viewer is None or self.viewer.isHidden():
            return
        self.viewer.close_video()
        self.watch_btn.setText("▶  Смотреть")
        self.close_btn.hide()
        self.line.head = None
        self.line.update()
        self.refresh()

    def moved(self, end):
        super().moved(end)
        if self.viewer and not self.viewer.isHidden():
            self.viewer.cue(self.line.a, self.line.b,
                            self.line.b - .05 if end == "b" else self.line.a)

    def forget(self):
        self.close_watch()
        super().forget()

    def lock(self, on):
        if on:
            self.close_watch()
        super().lock(on)

    def hideEvent(self, event):
        self.close_watch()
        super().hideEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Space and self.loaded():
            self.toggle_watch()
            return
        super().keyPressEvent(event)

    def options(self):
        return self.mode.key() == "exact", False

    def status(self):
        if not self.loaded():
            return "Две ручки на дорожке, и готово"
        note = ("начало может сдвинуться к ближайшему опорному кадру"
                if self.mode.key() == "fast" else "перекодирую в высоком качестве")
        return f"{os.path.basename(self.path)} · {note}"

    def load_edges(self):
        if not self.loaded():
            return
        visit, path, loader = self.visit, self.path, self.loader
        last = max(self.line.length - .15, 0)
        asked = [(end, min(getattr(self.line, end) - (.1 if end == "b" else 0), last))
                 for end in sorted(self.wanted)]
        self.wanted = set()

        def load():
            for end, second in asked:
                try:
                    loader.edge.emit(visit, end, toolwork.frame_at(path, second, 480))
                except Exception:
                    journal.note()

        threading.Thread(target=load, daemon=True).start()

    def layout_body(self, area):
        row = area.bottom() - 32
        self.line.setGeometry(area.left(), row - 72, area.width(), 64)
        self.place_row(row, area)
        self.screen = QRectF(area.left(), area.top(), area.width(),
                             max(row - 84 - area.top(), 20))
        if self.viewer:
            self.viewer.setGeometry(self.screen.toRect())

    def paintEvent(self, event):
        super().paintEvent(event)
        if not self.loaded():
            return
        p = painter(self)
        half = (self.screen.width() - 16) / 2
        for i, (end, word) in enumerate((("a", "Начало"), ("b", "Конец"))):
            box = QRectF(self.screen.left() + i * (half + 16), self.screen.top(), half,
                         self.screen.height())
            pix = self.edges.get(end)
            if pix and not pix.isNull():
                place = pixmap_in(p, box, pix)
            else:
                place = box
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["card"]))
                p.drawRoundedRect(place, 18, 18)
            badge = QRectF(place.left() + 10, place.bottom() - 34, 74, 24)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]))
            p.drawRoundedRect(badge, 12, 12)
            p.setFont(font(11))
            p.setPen(QColor(T["on"]))
            p.drawText(badge, Qt.AlignCenter, word)


# --- удаление фона ----------------------------------------------------------------
class Studio(Page):
    """«Студия»: фото слева, колонка настроек справа, сверху вниз."""

    def column(self):
        x, top = self.width() - EDGE - COLUMN, TOP + 8
        if getattr(self, "in_hub", False) and self.width() / 2 + SWITCH_CELL * SWITCH_COUNT / 2 + 12 > x:
            top += 44                      # окно узкое: колонка начинается под переключателем режимов, а не под ним прячется
        return QRect(x, top, COLUMN, self.height() - BOTTOM - top)

    def head_width(self):
        return self.column().x() - SIDE - 54 if self.loaded() else self.width() - 260

    def photo_area(self):
        top = TOP + 60
        return QRect(SIDE, top, self.column().x() - 14 - SIDE, self.height() - BOTTOM - top)

    def paint_column(self):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(blend(T["bg"], T["card"], .6))
        p.drawRoundedRect(QRectF(self.column()), 26, 26)
        return p

    # --- «Дальше»: тот же файл в другом разделе ---
    def build_onward(self, keys):
        self.menu = Onward(keys, self)
        self.menu.picked.connect(self.onward)

    def onward(self, where):
        self.box.send(self.outputs, where)

    def escape(self):
        if self.menu.isVisible():
            self.menu.hide()
            return True
        return False

    def mousePressEvent(self, event):
        self.menu.hide()
        super().mousePressEvent(event)


class Cutout(Studio):
    """«Удалить фон»: фото на плашке с линзой «до и после», справа слои «Объект» и «Фон»."""
    brewed = Signal(str, object)
    key, title, empty = "cutout", "Удалить фон", "Брось сюда фото"
    SIDE_VIEW = 1100  # до какого размера уменьшать для показа
    WIDE = photoframe.WIDE        # колонка «Слои»: та же, что у остальных режимов
    ONWARD = (("photo", "photo", "Редактор · Photo"), ("convert", "conv", "Конвертер"),
              ("compress", "zip", "Компрессор"), ("phone", "phone", "На телефон · Drop"))
    PLACES = (("near", "image", "Рядом с фото"), ("lovi", "folder", "В папку LOVI"),
              ("pick", "plus", "Выбрать папку…"))

    def __init__(self, box):
        super().__init__(box)
        self.paths, self.index = [], 0
        self.masks = {}    # исходник → маска нейросети: с ней фон и края меняются сразу
        self.small = None  # (исходник, уменьшенная картинка)
        self.thumbs, self.cutouts = {}, {}  # миниатюры для ленты и для карточки «Объект»
        self.zone.hide()
        self.zone = Drop(self.key, self.empty, self)
        self.zone.clicked.connect(lambda _=False: self.browse())
        self.another.hide()
        self.nav_btn = NoNav(self)
        self.nav_btn.hide()
        add = IconButton("plus", "Другие фото", 32)
        add.clicked.connect(lambda _=False: self.clear())
        self.another = capsule(self, add)
        self.dest.hide()  # выбор папки теперь в капсуле над кнопкой, сам переключатель служит памятью
        self.where = Where(self)
        self.where.show_key(self.dest.key())
        self.where.clicked.connect(self.open_places)
        self.places = Menu(self.PLACES, self)
        self.places.picked.connect(self.dest.select)
        self.go_btn.hide()
        self.go_btn.deleteLater()
        self.go_btn = Go()
        self.go_btn.setParent(self)
        self.go_btn.clicked.connect(lambda _=False: self.press())
        # плашка с фото и стекло поверх
        self.view = Stage(self)
        self.view.touched.connect(self.hide_menus)
        self.view.bare = True
        self.handle = photoframe.Handle(self)
        self.show_ = bgscan.Scan(self)         # сияние, пока нейросеть ищет человека, и «Дымка», когда фон уходит
        self.show_.over.connect(self.view.unveil)
        self.brewed.connect(self.fly_away)
        self.brewing = None
        self.tools = Tools(self.view)
        self.tools.layers.connect(self.toggle_layers)
        self.tools.hold.connect(self.view.hold)
        self.onward_btn = GlassOnward(self.view)
        self.onward_btn.clicked.connect(self.open_onward)
        self.film = Film(self)   # лента под фото, как в «Увеличить»
        from .upscaleparts import zoom_capsule
        self.zoomer = zoom_capsule(self.view, self.view)
        self.film.picked.connect(self.pick_photo)
        self.menu = Menu(self.ONWARD, self.view)
        self.menu.picked.connect(self.onward)
        # слои
        self.hero = Hero(self)
        self.hero.lower()
        self.hero.hide()
        self.obj = Layer("Объект", self)
        self.obj.thumb = self.paint_object
        self.obj.opened.connect(lambda: self.open_layer(self.obj))
        self.bg = Layer("Фон", self)
        self.bg.thumb = self.paint_back
        self.bg.opened.connect(lambda: self.open_layer(self.bg))
        self.obj.set_open(True, False)
        self.edge = Slide("edge", "Край", -4, 4, -1)
        self.edge.setToolTip("Минус поджимает край и убирает кайму, плюс расширяет")
        self.soft = Slide("soft", "Мягкость", -5, 5, -1)
        self.soft.setToolTip("Минус делает край жёстче, плюс мягче")
        for slide in (self.edge, self.soft):
            slide.setParent(self.obj)
            slide.changed.connect(lambda _: self.relook())
        self.clean = Option("halo", "Без каймы", "Убирает цвет старого фона", self.obj)
        self.clean.setToolTip("Убирает с края цвет старого фона")
        self.clean.switch.setChecked(True)
        self.clean.switch.toggled.connect(self.toggle_clean)
        self.cleaning = True
        self.backs = Backs(self.bg)
        self.backs.changed.connect(
            lambda _: self.relook(self.backs.KEYS[self.backs.index] == "color"))
        self.backs.asked.connect(self.ask)
        self.palette_ = Palette(self)
        self.palette_.picked.connect(self.color_picked)
        self.build_brush()
        self.later = QTimer(self)  # пока тянут ползунок, не пересчитываем на каждый пиксель
        self.later.setSingleShot(True)
        self.later.timeout.connect(lambda: self.show_at(self.index))
        self.refresh()

    def loaded(self):
        return bool(self.paths)

    def build_brush(self):
        self.brushing, self.visit = False, 0
        self.edits = {}     # исходник → правки кистью
        self.clickers = {}  # исходник → разобранная картинка для ИИ-кисти
        self.thinking = ""  # что сейчас делает ИИ-кисть
        self.canvas = Canvas(self)
        self.canvas.RADIUS = 16
        self.canvas.edited.connect(self.brushed)
        self.canvas.clicked.connect(self.ai_click)
        self.brush_btn = Soft("brush", "Подправить кистью", self.obj)
        self.brush_btn.setToolTip("Подправить вручную: стереть или вернуть")
        self.brush_btn.clicked.connect(lambda _=False: self.open_brush())
        self.kind = Choice((("plain", "dot", "Простая"), ("smart", "magnet", "Умная"), ("ai", "spark", "ИИ")),
                           "smart", 90)
        self.kind.changed.connect(lambda _: self.tune_brush())
        self.action_ = Choice((("erase", "eraser", "Стереть"), ("keep", "restore", "Вернуть")), "erase", 135)
        self.action_.changed.connect(lambda _: self.tune_brush())
        self.action_.setToolTip("Клавиша X")
        self.thick = Slide("dot", "Размер", 1, 100, 35)
        self.feather = Slide("soft", "Мягкость", 0, 10, 3)
        self.grip = Slide("magnet", "Захват", 1, 10, 5)
        for item in (self.kind, self.action_, self.thick, self.feather, self.grip):
            item.setParent(self.obj)
        for slide in (self.thick, self.feather, self.grip):
            slide.changed.connect(lambda _: self.apply_brush())
        self.undo_btn = Soft("undo", "Отменить", self.obj)
        self.undo_btn.setToolTip("Ctrl+Z")
        self.undo_btn.clicked.connect(lambda _=False: self.canvas.undo())
        self.wipe_btn = Soft("reset", "Сбросить", self.obj)
        self.wipe_btn.setToolTip("Убрать все правки кистью")
        self.wipe_btn.clicked.connect(lambda _=False: self.canvas.clear())
        self.hint_note = Note(self.obj)
        for keys, slot in ((QKeySequence.Undo, self.canvas.undo),
                           (QKeySequence("["), lambda: self.thick.set(self.thick.value - 5)),
                           (QKeySequence("]"), lambda: self.thick.set(self.thick.value + 5)),
                           (QKeySequence("X"), self.flip_action)):
            QShortcut(QKeySequence(keys), self, context=Qt.WidgetWithChildrenShortcut,
                      activated=lambda slot=slot: self.brushing and slot())
        self.thought = Thought(self)
        self.thought.step.connect(self.on_thought)
        self.thought.ready.connect(self.on_clicker)
        self.tune_brush()

    def brush_parts(self):
        dial = {"plain": [self.thick, self.feather], "smart": [self.thick, self.grip]}.get(
            self.kind.key(), [])
        return [self.kind, self.action_, *dial]

    def apply_brush(self):
        c = self.canvas
        c.mode, c.erase = self.kind.key(), self.action_.key() == "erase"
        c.size_, c.soft, c.grip = self.thick.value, self.feather.value, self.grip.value
        c.update()

    def tune_brush(self):
        self.apply_brush()
        if self.brushing:
            self.refresh()
            if self.canvas.mode == "ai":
                self.wake_ai()

    def flip_action(self):
        self.action_.select("keep" if self.action_.key() == "erase" else "erase")

    def open_brush(self):
        path = self.paths[self.index]
        if self.work.running or path not in self.masks:
            return
        try:
            image = toolwork.load_picture(path, brush.SIDE)[0]
            edits = self.edits.get(path)
            if edits is None or edits.size != image.size:
                edits = self.edits[path] = brush.Edits(*image.size)
            self.canvas.load(image, self.masks[path], edits, self.look())
        except Exception as problem:
            self.box.say(str(problem).capitalize())
            return
        self.view.collapse()
        self.brushing, self.shot = True, image
        self.palette_.hide()
        self.hide_menus()
        self.open_layer(self.obj, True)
        self.refresh()
        self.canvas.setFocus()
        if self.kind.key() == "ai":
            self.wake_ai()

    def close_brush(self):
        if not self.brushing:
            return
        self.canvas.unload()
        self.brushing, self.thinking = False, ""
        self.canvas.busy = False
        self.visit += 1
        self.refresh()
        self.show_at(self.index)
        self.setFocus()

    def brushed(self):
        self.outputs, self.error = [], ""
        self.refresh()

    def wake_ai(self, agreed=False):
        """Первый раз качает нейросеть, на каждое фото один раз разбирает картинку."""
        path = self.paths[self.index]
        if path in self.clickers or self.thinking or self.consent.isVisible():
            return
        if not brush.ready() and not agreed:
            self.consent.ask("Она нужна для ИИ-кисти", sum(m[1] for m in brush.MODELS),
                             lambda: self.wake_ai(True),
                             lambda: (self.kind.select("smart")))
            return
        self.visit += 1
        visit, thought, image = self.visit, self.thought, self.shot
        self.thinking = "Готовлю ИИ-кисть…"
        self.canvas.busy = True
        self.refresh()
        stale = lambda: visit != self.visit

        def think():
            try:
                if not brush.ready():
                    brush.fetch(lambda v: thought.step.emit(
                        visit, f"Качаю нейросеть кисти {v * 100:.0f}%"), stale)
                thought.step.emit(visit, "Разбираю фото для ИИ-кисти…")
                thought.ready.emit(visit, path, brush.Clicker(image), "")
            except toolwork.Cancelled:
                pass
            except Exception as problem:
                thought.ready.emit(visit, path, None, str(problem))

        threading.Thread(target=think, daemon=True).start()

    def on_thought(self, visit, text):
        if visit == self.visit:
            self.thinking = text
            self.hint_note.set_text(self.hint())

    def on_clicker(self, visit, path, clicker, error):
        if visit != self.visit:
            return
        self.thinking = ""
        self.canvas.busy = False
        if clicker is None:
            self.box.say(error[:1].upper() + error[1:])
            self.kind.select("smart")
        else:
            self.clickers = {path: clicker}
        self.refresh()

    def ai_click(self, x, y):
        clicker = self.clickers.get(self.paths[self.index])
        if clicker is None:
            self.wake_ai()
            return
        try:
            box = brush.click(self.canvas.edits, clicker, x, y, self.canvas.erase)
        except Exception as problem:
            self.box.say("ИИ-кисть не справилась: " + str(problem)[:80])
            return
        if box:
            self.canvas.refresh(box)
            self.brushed()

    # --- что видно ---
    def ready_here(self):
        return bool(self.paths) and self.paths[self.index] in self.masks

    def refresh(self):
        super().refresh()
        has, on, running = self.loaded(), self.brushing, self.work.running
        here = self.ready_here()
        self.dest.hide()
        self.view.show()
        self.zone.setVisible(not has)
        self.zone.raise_()
        self.go_btn.show()
        self.where.setVisible(not on)
        self.where.setEnabled(has and not running)
        go = self.go_btn
        go.glyph = None
        if not has:
            go.setEnabled(False)
            go.set_state("ready", "Убрать фон")
            go.glyph = "wand"
        elif on:
            go.setEnabled(True)
            go.set_state("ready", "Готово")
            go.setToolTip("Закончить с кистью")
            go.glyph = "check"
        elif not running and self.outputs:
            go.set_state("done", "Сохранено")
            go.setToolTip("Показать в папке")
            go.glyph = "check"
        elif not running and not self.error and not all(p in self.masks for p in self.paths):
            go.glyph = "wand"
        go.update()
        for layer in (self.obj, self.bg):
            layer.setEnabled(has)
            layer.can_open = not on
        for item in (self.edge, self.soft, self.clean, self.brush_btn):
            item.setEnabled(here and not running)
        self.backs.setEnabled(has and not running)
        for item in (self.edge, self.soft, self.clean, self.brush_btn):
            item.setVisible(not on)
        wanted = self.brush_parts() if on else []
        for item in (self.kind, self.action_, self.thick, self.feather, self.grip):
            item.setVisible(item in wanted)
        for item in (self.undo_btn, self.wipe_btn, self.hint_note):
            item.setVisible(on)
        self.hint_note.set_text(self.hint())
        self.canvas.setVisible(on)
        if not has:
            self.palette_.hide()
        self.tools.setVisible(here and not on and not running)
        self.onward_btn.setVisible(bool(self.outputs) and here and not on)
        if not self.outputs:
            self.menu.hide()
        self.film.setVisible(has and not on and len(self.paths) > 1)
        self.zoomer.setVisible(has and not on)
        self.show_film()
        self.write_notes()
        self.arrange()

    def show_film(self):
        done = [p in self.masks for p in self.paths] if self.work.running else []
        self.film.show_list([self.thumbs.get(p) for p in self.paths], done, self.index)
        self.place_glass()

    def write_notes(self):
        if self.brushing:
            self.obj.note = "Кисть · " + {"plain": "простая", "smart": "умная", "ai": "ИИ"}[self.kind.key()]
        elif self.ready_here():
            sign = lambda v: f"{v:+d}" if v else "0"
            self.obj.note = (f"Край {sign(int(self.edge.value))} · Мягкость {sign(int(self.soft.value))} · "
                             + ("без каймы" if self.cleaning else "с каймой"))
        else:
            self.obj.note = "Появится после «Убрать фон»"
        self.bg.note = BACK_NAMES[self.backs.index]
        self.obj.update()
        self.bg.update()

    def open_layer(self, layer, force=False):
        if self.brushing and not force:
            return
        other = self.bg if layer is self.obj else self.obj
        other.set_open(False)
        layer.set_open(True)
        if layer is self.obj:
            self.palette_.hide()
        self.place_layers()

    def paint_object(self, p, rect):
        """Миниатюра «Объект»: предмет на шахматке."""
        self.view.checker(p, rect)
        pix = self.cutouts.get(self.paths[self.index]) if self.paths else None
        if pix is None and self.paths:
            pix = self.thumbs.get(self.paths[self.index])
            p.setOpacity(.5)
        if pix is not None:
            k = max(rect.width() / pix.width(), rect.height() / pix.height())
            w, h = pix.width() * k, pix.height() * k
            p.drawPixmap(QRectF(rect.center().x() - w / 2, rect.center().y() - h / 2, w, h), pix,
                         QRectF(pix.rect()))
        p.setOpacity(1)

    def paint_back(self, p, rect):
        """Миниатюра «Фон»: выбранный цвет, картинка или шахматка."""
        back = self.back_layer(160)
        if isinstance(back, QPixmap) and not back.isNull():
            k = max(rect.width() / back.width(), rect.height() / back.height())
            w, h = back.width() * k, back.height() * k
            p.drawPixmap(QRectF(rect.center().x() - w / 2, rect.center().y() - h / 2, w, h), back,
                         QRectF(back.rect()))
        elif isinstance(back, QColor):
            p.fillRect(rect, back)
        else:
            self.view.checker(p, rect)

    def back_layer(self, side=1100):
        key = self.backs.KEYS[self.backs.index]
        if key == "clear":
            return None
        if key == "image":
            return pil_pixmap(self.backs.picture, side) if self.backs.picture else None
        return QColor(self.backs.value())

    # --- геометрия ---
    def column(self):
        return photoframe.column(self, TOP)

    def panel(self):
        """Светлая подложка под слоями — как у складок в редакторе."""
        if self.invites():
            return self.column()
        return self.column().adjusted(0, 0, 0, -photoframe.GO - 10)

    def photo_area(self):
        return photoframe.stage(self, TOP, SIDE, len(self.paths) > 1)

    def head_width(self):   # подсказка не должна заезжать под переключатель режимов «Photo»
        return max(120, (self.width() - 504) // 2 - SIDE - 64)

    def arrange(self):
        super().arrange()
        if not hasattr(self, "obj"):
            return
        w = self.width()
        from .voiceparts import place_header
        self.new_head = True
        place_header(self, TOP, SIDE)
        self.another.move(w - photoframe.RIGHT - self.another.width() + 8, TOP + 20 - self.another.height() // 2)
        side, area = self.column(), self.photo_area()
        hero = self.invites()
        self.hero.setVisible(hero)
        self.obj.setVisible(not hero)
        self.view.setGeometry(area)
        self.zone.setGeometry(field_rect(w, self.height()))
        self.canvas.setGeometry(area.adjusted(14, 14, -14, -14))
        self.canvas.raise_()
        self.zone.raise_()      # пока фото нет, поле закрывает и колонку настроек
        low = side.bottom() + 1 - 52
        self.go_btn.setGeometry(side.x(), low, self.WIDE, 52)
        self.where.setGeometry(side.x(), low, 76, 52)
        self.go_btn.setGeometry(side.x() + 76 + 8, low, self.WIDE - 76 - 8, 52)
        if self.fronted():
            self.front(area)
        elif hero:                                  # главная кнопка переезжает в карточку
            self.hero.setGeometry(side.x() + 6, side.y() + 6, self.WIDE - 12, Hero.HIGH)
            x, y, wide = self.hero.x() + 12, self.hero.y() + Hero.HIGH - Hero.FOOT + 4, self.hero.width() - 24
            self.where.setGeometry(x, y, 62, 52)
            self.go_btn.setGeometry(x + 68, y, wide - 68, 52)
        self.fill_layers()
        self.place_layers()
        self.place_glass()
        self.handle.place(TOP)
        self.handle.setVisible(self.loaded())

    def invites(self):
        """Фон у этого фото ещё на месте: вверху колонки главная карточка с кнопкой."""
        return (self.loaded() and not self.brushing and not self.outputs and not self.ready_here()
                and not photoframe.folded(self))

    def fronted(self):
        """Настройки спрятаны, а фон ещё не убран: главная кнопка выходит на само фото."""
        return (photoframe.folded(self) and self.loaded() and not self.brushing and not self.outputs
                and any(p not in self.masks for p in self.paths))

    def front(self, area):
        wide = 76 + 8 + 272
        x = area.center().x() - wide // 2
        y = area.bottom() - 24 - 52
        if x + wide > area.right() - 28 - self.zoomer.width():   # узкое окно: не заезжаем на лупу
            y -= self.zoomer.height() + 12
        self.where.setGeometry(x, y, 76, 52)
        self.go_btn.setGeometry(x + 84, y, 272, 52)
        self.where.raise_()
        self.go_btn.raise_()

    def fill_layers(self):
        """Что лежит внутри карточек и сколько места оно занимает."""
        x, top, wide = Layer.RING + 11, Layer.RING + Layer.HEAD, self.WIDE - 12 - 22
        y = top
        if not self.brushing:
            for slide in (self.edge, self.soft):
                slide.setGeometry(x, y, wide, 56)
                y += 64
            self.clean.setGeometry(x, y, wide, 44)
            y += 52
            self.brush_btn.setGeometry(x, y, wide, 40)
            y += 40
        else:
            for item in (self.kind, self.action_):
                item.move(x, y)
                y += 42
            for slide in self.brush_parts()[2:]:
                slide.setGeometry(x, y, wide, 56)
                y += 64
            half = (wide - 8) // 2
            self.undo_btn.setGeometry(x, y, half, 40)
            self.wipe_btn.setGeometry(x + half + 8, y, wide - half - 8, 40)
            y += 48
            need = self.hint_note.need(wide - 12)
            self.hint_note.setGeometry(x + 6, y, wide - 12, need)
            y += need
        self.obj.body = y + 12 - top
        self.backs.move(x + (wide - self.backs.width()) // 2, top)
        self.bg.body = self.backs.height() + 12

    def place_layers(self):
        side = self.column()
        y = side.y() + 6 - Layer.RING
        if self.invites():
            y += Hero.HIGH + 10
        for layer in (self.bg,) if self.invites() else (self.obj, self.bg):
            layer.setGeometry(side.x() + 6 - Layer.RING, y, self.WIDE - 12 + 2 * Layer.RING, layer.outer())
            y += layer.outer() - 2 * Layer.RING + 10
        self.backs.setVisible(self.bg.turn > .02)   # закрытая карточка «Фон» не должна выглядывать плитками
        if self.palette_.isVisible():
            self.palette_.move(side.x() - self.palette_.width() - 10, self.bg.y() + Layer.RING)
            self.palette_.raise_()

    def place_glass(self):
        if not hasattr(self, "film"):
            return
        w, h, m = self.view.width(), self.view.height(), Glass.MARGIN
        self.tools.place(w - 14 - (self.tools.width() - 2 * m), 14)
        self.onward_btn.place(w - 14 - (self.onward_btn.width() - 2 * m), 60)
        area = self.photo_area()
        self.film.place(area.center().x() - (self.film.width() - 2 * m) / 2, area.bottom() + 9)
        self.zoomer.move(w - 14 - self.zoomer.width(), h - 14 - self.zoomer.height())
        for item in (self.tools, self.onward_btn, self.zoomer):
            item.raise_()
        self.film.raise_()
        self.menu.raise_()

    def paintEvent(self, event):
        super().paintEvent(event)
        p = painter(self)
        if self.loaded():
            p.setPen(Qt.NoPen)
            p.setBrush(blend(T["bg"], T["card"], .55))
            p.drawRoundedRect(QRectF(self.panel()), 26, 26)

    def hint(self):
        if self.thinking:
            return self.thinking
        if self.kind.key() == "ai":
            return "Нажми на предмет: уберу или верну целиком. Колесо приближает."
        how = "Берёт похожий цвет" if self.kind.key() == "smart" else "Красит всё под собой"
        return f"{how}. Колесо: зум, правая кнопка: двигать."

    # --- меню ---
    def hide_menus(self):
        self.menu.hide()
        self.places.hide()

    def open_onward(self):
        right, bottom = self.onward_btn.corner()
        self.places.hide()
        self.menu.toggle(right, bottom + 8)

    def open_places(self):
        self.menu.hide()
        self.places.toggle(self.where.geometry().right() + 1, self.where.y() - 8, True)

    def dest_changed(self, key):
        super().dest_changed(key)
        if hasattr(self, "where"):
            self.where.show_key(self.dest.key())

    def mousePressEvent(self, event):
        self.places.hide()
        super().mousePressEvent(event)

    def escape(self):
        if self.places.isVisible():
            self.places.hide()
            return True
        if super().escape():
            return True
        if self.palette_.isVisible():
            self.palette_.hide()
        elif self.view.exploding:
            self.toggle_layers()
        elif self.brushing:
            self.close_brush()
        else:
            return False
        return True

    # --- работа ---
    def press(self):
        if self.brushing:
            self.close_brush()
            return
        needs = (not self.work.running and not self.outputs and not self.error
                 and any(p not in self.masks for p in self.paths)
                 and not toolwork.unsupported() and not toolwork.model_ready())
        if needs:
            run = super().press
            self.consent.ask("Она убирает фон прямо на этом компьютере",
                             toolwork.MODEL_SIZE, run)
            return
        super().press()

    def add(self, paths):
        self.close_brush()
        if self.outputs:  # прошлая пачка готова: начинаем новую
            self.forget()
        fresh = [p for p in paths if p not in self.paths]
        for path in fresh:
            self.thumbs[path] = pil_pixmap(path, 120)
        first = not self.paths
        self.paths += fresh
        self.outputs, self.error = [], ""
        self.show_at(0 if first else self.index)
        self.refresh()

    def pick_photo(self, index):
        if self.paths and not self.brushing:
            self.show_at(index)
            self.refresh()

    def toggle_clean(self, on=None):
        self.cleaning = self.clean.switch.isChecked() if on is None else on
        self.relook()

    def toggle_layers(self):
        """Разобрать на слои и собрать обратно."""
        if not self.ready_here() or self.view.after is None:
            return
        if not self.view.exploding:
            self.fill_stack()
        self.tools.split.set_on(self.view.toggle_layers())

    def fill_stack(self):
        path = self.paths[self.index]
        image = self.small[1]
        self.view.cut_out = qpixmap(toolwork.compose(
            image, self.masks[path], **{**self.look(), "back": "clear"}, edits=self.edits.get(path)))
        self.view.back_fill = self.back_layer()

    def ask(self, what):
        if what == "color":
            if self.palette_.isVisible():
                self.palette_.hide()
                return
            self.palette_.open(self.backs.custom)
            self.palette_.show()
            self.place_layers()
            return
        self.palette_.hide()
        mask = " ".join("*" + e for e in PHOTO)
        path, _ = QFileDialog.getOpenFileName(self.window(), "Картинка для фона",
                                              self.box.host.settings.get("folder", ""),
                                              f"Картинки ({mask})")
        if path:
            self.set_picture(path)

    def set_picture(self, path):
        pix = pil_pixmap(path, 64)
        if pix.isNull():
            self.box.say("Не получается открыть эту картинку")
            return
        self.backs.picture, self.backs.picture_pix = path, pix
        self.backs.choose(self.backs.KEYS.index("image"))

    def color_picked(self, color):
        self.backs.custom, self.backs.tinted = color, True
        self.backs.choose(self.backs.KEYS.index("color"))

    def relook(self, keep_palette=False):
        """Поменяли фон или край: показываем сразу, сохранить нужно заново."""
        if not keep_palette:
            self.palette_.hide()
        self.fresh()
        self.write_notes()
        self.later.start(40)

    def look(self):
        return {"back": self.backs.value(), "edge": int(self.edge.value), "soft": int(self.soft.value),
                "clean": self.cleaning}

    def show_at(self, index, reveal=False):
        if not self.paths:
            return
        index %= len(self.paths)
        moved = index != self.index
        self.index = index
        path = self.paths[self.index]
        try:
            if not self.small or self.small[0] != path:
                self.small = (path, toolwork.load_picture(path, self.SIDE_VIEW)[0])
            image = self.small[1]
            after = subject = shape = None
            if reveal and path in self.masks and self.show_.state == "run":
                return self.brew(path, image)               # склейка в стороне: сияние не запинается
            if path in self.masks:
                after = qpixmap(toolwork.compose(image, self.masks[path], **self.look(),
                                                 edits=self.edits.get(path)))
                if path not in self.cutouts:
                    self.cutouts[path] = self.object_thumb(image, self.masks[path])
            if after is not None and reveal:  # предмет: по нему идёт свет и пробегает блик
                clear = toolwork.compose(image, self.masks[path], **{**self.look(), "back": "clear"},
                                         edits=self.edits.get(path))
                subject, shape = qpixmap(clear), clear.getchannel("A")
        except Exception as problem:
            self.unshow()
            self.view.show_pair(None)
            self.box.say(str(problem).capitalize())
            return
        if self.view.exploding and not moved and after is not None and not reveal:
            self.view.after = after
            self.fill_stack()
            self.view.update()
        else:
            if moved or not self.show_.playing:
                self.unshow()
            self.view.collapse()
            self.tools.split.set_on(False)
            self.view.show_pair(qpixmap(image), after, reveal, subject, shape)
        self.think(self.work.running and after is None)
        self.show_film()
        self.write_notes()
        self.update()

    def brew(self, path, image):
        """Готовое считаем в своём потоке, фон улетит, когда оно будет: fly_away."""
        if self.brewing == path:
            return
        self.brewing = path
        mask, look, edits = self.masks[path], self.look(), self.edits.get(path)

        def work():
            try:
                clear = toolwork.compose(image, mask, **{**look, "back": "clear"}, edits=edits)
                after = clear if look["back"] == "clear" else toolwork.compose(image, mask, **look, edits=edits)
                made = after, clear, self.object_small(image, mask)
            except Exception:
                made = None
            try:
                self.brewed.emit(path, made)
            except RuntimeError:                            # инструмент уже закрыли
                pass
        threading.Thread(target=work, daemon=True).start()

    def fly_away(self, path, made):
        """Фон улетает, предмет остаётся."""
        self.brewing = None
        if not self.paths or self.paths[self.index] != path or path not in self.masks:
            return
        if made is None or self.show_.state != "run" or self.view.before is None:
            self.unshow()
            return self.show_at(self.index)
        after, clear, small = made
        self.cutouts[path] = qpixmap(small)
        self.view.show_pair(self.view.before, qpixmap(after))
        self.view.cut = 0.0
        self.show_.finish(qpixmap(clear), self.view.finished_look())
        self.view.think(False)
        self.show_film()
        self.write_notes()
        self.update()

    def think(self, on):
        """Пока нейросеть думает, вокруг фото переливается сияние; если анимации выключены — прежнее сияние по кромке."""
        if on and not self.show_.playing and self.view.before is not None and self.view.after is None:
            self.view.zoom, self.view.pan = 1.0, QPointF()
            photo = self.view.before.toImage()
            high = min(bgscan.UP, self.view.y())                # дыму есть куда подняться над фото
            room = self.view.geometry().adjusted(-bgscan.MARGIN, -high, bgscan.MARGIN, bgscan.MARGIN).intersected(self.rect())
            self.show_.setGeometry(room)
            self.view.veiled = self.show_.start(photo, self.view.fitted().translated(QPointF(self.view.pos() - room.topLeft())))
        elif not on and self.show_.state == "run" and self.brewing is None:
            self.show_.stop()           # остановили или не вышло: сияние гаснет
        self.view.think(on and not self.show_.playing)

    def unshow(self):
        self.show_.drop()
        self.view.veiled = False

    @staticmethod
    def object_small(image, mask):
        from PIL import Image
        small = image.convert("RGBA")
        small.thumbnail((160, 160))
        small.putalpha(mask.resize(small.size, Image.BILINEAR))
        return small

    def object_thumb(self, image, mask):
        return qpixmap(self.object_small(image, mask))

    def status(self):
        if not self.loaded():
            return toolwork.unsupported() or "Считается на этом компьютере · нейросеть IS-Net"
        name = os.path.basename(self.paths[self.index])
        if self.work.running:
            return "Убираю фон · " + name
        if self.brushing:
            return "Кисть · " + name
        count = f" · {self.index + 1} из {len(self.paths)}" if len(self.paths) > 1 else ""
        if not self.masks and not toolwork.model_ready():
            return f"{name}{count} · в первый раз скачаю нейросеть, 179 МБ"
        return name + count

    def action(self):
        many = f" · {len(self.paths)} фото" if len(self.paths) > 1 else ""      # «· 1 фото» только обрезало надпись
        if all(p in self.masks for p in self.paths):
            return "Сохранить" + many, True
        return "Убрать фон" + many, True

    def job(self):
        reason = toolwork.unsupported()
        if reason:
            raise toolwork.Failed(reason)
        paths, look = list(self.paths), self.look()
        folders = [self.folder(p) for p in paths]
        masks, edits = self.masks, dict(self.edits)
        self.palette_.hide()
        self.hide_menus()

        def work(progress, cancelled):
            word = "Сохраняю"
            if any(p not in masks for p in paths):
                toolwork.fetch_model(lambda v: progress(v, "Качаю нейросеть"), cancelled)
                word = "Убираю фон"
            progress(0, word)
            made, problems = {}, []

            def one(path):
                try:
                    made[path] = toolwork.cutout(path, places[path], cancelled=cancelled,
                                                 masks=masks, edits=edits.get(path), **look)
                except toolwork.Failed as problem:
                    problems.append(str(problem))
                past.add(path)
                progress(len(past) / len(paths), word)

            places, past = dict(zip(paths, folders)), set()
            try:
                fresh = [p for p in paths if p not in masks]
                if len(fresh) > 1:      # пачка: нейросеть загружается один раз на всех
                    toolwork.find_masks(fresh, masks, one, cancelled)
                for path in paths:
                    if cancelled():
                        break
                    if path not in past:
                        one(path)
            except toolwork.Cancelled:
                if not made:
                    raise
            made = [made[p] for p in paths if p in made]
            if not made:
                if cancelled():
                    raise toolwork.Cancelled()
                raise toolwork.Failed(problems[0])
            return made

        return work

    def on_progress(self, share, caption):
        if self.work.running:
            word = "Убираю…" if caption == "Убираю фон" else caption
            self.go_btn.run(share, caption=f"{word} {share * 100:.0f}%")
        if self.ready_here() and self.view.after is None:
            self.show_at(self.index, True)
        else:
            self.show_film()

    def done(self):
        if getattr(self, "want_brush", False):   # из чата просили «подправить кистью»
            self.want_brush = False
            QTimer.singleShot(1200, self.open_brush)   # после анимации «Сияние»
        if self.paths[self.index] not in self.masks:
            self.index = self.paths.index(next(iter(self.masks)))
        if self.view.after is None:
            self.show_at(self.index, True)

    def lock(self, on):
        here = self.ready_here()
        for item in (self.edge, self.soft, self.clean, self.brush_btn):
            item.setEnabled(not on and here)
        for item in (self.backs, self.where):
            item.setEnabled(not on)
        self.tools.setVisible(not on and here and not self.brushing)
        self.think(on and bool(self.paths) and not here)

    def forget(self):
        self.close_brush()
        self.paths, self.index, self.masks, self.small = [], 0, {}, None
        self.edits, self.clickers, self.thumbs, self.cutouts = {}, {}, {}, {}
        self.palette_.hide()
        self.hide_menus()
        self.view.collapse()
        self.view.show_pair(None)

    def layout_body(self, area):
        pass


_GLYPHS = {}


def glyph(name, colour, size=18):
    """Настоящая иконка из набора lens: рисуется, а не набрана символом."""
    key = (name, QColor(colour).name(), size)
    if key not in _GLYPHS:
        from .llm import lens
        pix = QPixmap(size * 2, size * 2)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)
        lens.draw(p, name, QPointF(size, size), size * 2 - 4, colour, 2.1)
        p.end()
        pix.setDevicePixelRatio(2)
        _GLYPHS[key] = QIcon(pix)
    return _GLYPHS[key]


class NeedNet(QWidget):
    """Плашка внутри карточки нейро-функции (п.4): нейросети ещё нет — кнопка «Скачать»
    прямо здесь, с ходом загрузки и отменой. Когда всё скачано, плашка прячется сама.
    nets: [(готова ли, скачать(progress, cancelled), размер в байтах)]."""

    def __init__(self, nets, width, done=lambda: None):
        super().__init__()
        self.nets, self.done = nets, done
        self.work = Work(self)
        self.work.progress.connect(self.moved)
        self.work.finished.connect(self.ended)
        column = QVBoxLayout(self)
        column.setContentsMargins(8, 8, 8, 8)
        column.setSpacing(6)
        self.text = QLabel("")
        self.text.setObjectName("sub")
        self.text.setAlignment(Qt.AlignCenter)
        self.text.setWordWrap(True)
        self.go = button("Скачать", "acc", self.press)
        self.go.setFixedSize(width - 16, 30)
        column.addWidget(self.text)
        column.addWidget(self.go)
        self.setFixedWidth(width)
        self.sync()

    def missing(self):
        return [net for net in self.nets if not net[0]()]

    def sync(self):
        """Показать плашку, только если чего-то не хватает и загрузка не идёт."""
        if self.work.running:
            return
        lack = self.missing()
        if lack and self.parent() is not None or not lack:      # до вставки в страницу показ открыл бы её отдельным окном
            self.setVisible(bool(lack))
        size = sum(net[2] for net in lack) / 1e6
        self.text.setText("Нейросеть ещё не скачана")
        self.go.setText(f"Скачать · {size:.0f} МБ")

    def press(self):
        if self.work.running:
            return self.work.cancel()
        lack = self.missing()
        total = sum(net[2] for net in lack) or 1

        def job(progress, cancelled):
            base = 0
            for _, fetch, size in lack:
                fetch(lambda s, *_: progress((base + s * size) / total), cancelled)
                base += size
        self.go.setText("Отмена")
        self.text.setText("Качаю 0%")
        self.work.start(job)

    def moved(self, share, _caption):
        self.text.setText(f"Качаю {share * 100:.0f}%")

    def ended(self, _result, error, stopped):
        self.sync()
        if error and not stopped:
            self.text.setText("Не скачалась: " + error)
        if not self.missing():
            self.done()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(T["ac"]), 1))
        tint = QColor(T["ac"])
        tint.setAlpha(26)
        p.setBrush(tint)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 12, 12)


class Plate(QWidget):
    """Подложка карточки: тот же молочный (в тёмной теме — приподнятый) тон, что по всей программе."""

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(voiceparts.cool())
        p.drawRoundedRect(QRectF(self.rect()), 18, 18)


def iconic(btn, name, tip="", end=False):
    """Кнопке нужна иконка: запоминаем, а цвет ей подбираем под тему при каждой раскладке."""
    btn._glyph, btn._glyph_end = name, end
    if tip:
        btn.setToolTip(tip)
        btn.setAccessibleName(tip)
    if end:
        btn.setLayoutDirection(Qt.RightToLeft)
    paint_glyph(btn)
    return btn


def paint_glyph(btn):
    colour = T["on"] if btn.objectName() == "acc" else T["fg"]
    size = 18  # меньше значок превращается в кляксу
    btn.setIcon(glyph(btn._glyph, colour, size))
    btn.setIconSize(QSize(size, size))


def fill_icon(closing, colour="#ffffff"):
    """Настоящая иконка на кнопке «Убрать объект»: искра, а в режиме — галочка «Готово»."""
    from PySide6.QtGui import QIcon, QPixmap, QPainter
    from PySide6.QtCore import QPointF
    from .genfill import sparkle
    from .llm import lens
    pix = QPixmap(40, 40)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    if closing:
        lens.draw(p, "check", QPointF(20, 20), 28, colour, 2.8)
    else:
        sparkle(p, QPointF(20, 20), 34, colour)
    p.end()
    pix.setDevicePixelRatio(2)
    return QIcon(pix)


class PhotoEdit(Studio):
    key, title, empty = "photo", "Фоторедактор", "Брось сюда фото"
    SIDE_VIEW = 900  # до какого размера уменьшать для показа
    new_head = True  # шапка как у остальных режимов «Photo»: одно место названия и подсказки

    def __init__(self, box):
        super().__init__(box)
        self.paths, self.index, self.look = [], 0, photo.neutral()
        self.frames = {}  # путь -> настройки кадра: цвет общий, а кадр у каждого фото свой
        self.small, self.token, self.holding, self.then = None, 0, False, ""
        self.thumb = None
        self.floor = 0  # заказы не новее этого уже не показываем
        self.view = PhotoView(self)
        self.view.zoomed.connect(self.sharpen)
        self.zoombar = ZoomBar(self)
        self.zoombar.out.connect(lambda: self.view.set_zoom(self.view.zoom / 1.4))
        self.zoombar.into.connect(lambda: self.view.set_zoom(self.view.zoom * 1.4))
        self.zoombar.fit.connect(self.view.reset_zoom)
        self.shown_path, self.maxed = "", set()
        self.renderer = Renderer(self)
        self.renderer.ready.connect(self.rendered)
        self.later = QTimer(self)  # не чаще одного заказа за пару кадров
        self.later.setSingleShot(True)
        self.later.timeout.connect(self.render)
        self.tab = Segmented((("edit", "Правки"), ("filters", "Фильтры"), ("crop", "Кадр")),
                             "edit", 82, 36, True)   # убирать объект — кнопка внизу, отдельной вкладки нет
        self.tab.setParent(self)
        self.tab.hide()                    # на экране складки; вкладка помнит, что открыто: цвет, фильтры или кадр
        self.tab.changed.connect(self.pick_tab)
        from .cutoutparts import Go, Menu, Where
        self.folds = photoframe.Folds(self)
        self.folds.changed.connect(self.on_fold)
        self.handle = photoframe.Handle(self)
        self.build_edits()
        self.build_filters()
        self.build_crop()
        for fold in self.folds.items.values():
            fold.wiped.connect(self.wipe)
        self.folds.show_one("light", False)
        self.build_ai()
        self.where = Where(self)           # куда класть: сам переключатель спрятан и служит памятью
        self.where.show_key(self.dest.key())
        self.places = Menu(Cutout.PLACES, self)
        self.places.picked.connect(self.dest.select)
        self.where.clicked.connect(lambda: self.places.toggle(self.where.geometry().right() + 1, self.where.y() - 8, True))
        self.go_btn.hide()
        self.go_btn.deleteLater()
        self.go_btn = Go()
        self.go_btn.glyph = "check"
        self.go_btn.setParent(self)
        self.go_btn.clicked.connect(lambda _=False: self.press())
        self.hold_btn = iconic(button("До", "soft"), "eye")
        self.hold_btn.setToolTip("Держи, чтобы увидеть оригинал")
        self.hold_btn.pressed.connect(lambda: self.hold(True))
        self.hold_btn.released.connect(lambda: self.hold(False))
        self.reset_btn = iconic(button("Сбросить", "soft", self.reset), "retry")
        self.undo_btn = iconic(button("", "soft", self.undo), "undo")
        self.redo_btn = iconic(button("", "soft", self.redo), "redo")
        self.auto_btn = iconic(button("Авто", "soft", self.auto), "contrast")
        self.auto_btn.setToolTip("Свет, тени и баланс белого по самому снимку. Ещё раз: вернуть")
        self.past, self.future, self.now, self.automatic = [], [], None, None
        self.stamp = QTimer(self)          # шаг истории: когда рука остановилась
        self.stamp.setSingleShot(True)
        self.stamp.setInterval(420)
        self.stamp.timeout.connect(self.note)
        for keys, slot in (("Ctrl+Z", self.undo), ("Ctrl+Y", self.redo), ("Ctrl+Shift+Z", self.redo)):
            QShortcut(QKeySequence(keys), self, slot, context=Qt.WidgetWithChildrenShortcut)
        self.next_btn = iconic(button("Дальше", "soft", self.open_onward), "arrowr", end=True)
        self.prev = iconic(button("", "round", lambda: self.show_at(self.index - 1)), "left")
        self.next = iconic(button("", "round", lambda: self.show_at(self.index + 1)), "right")
        for item, name in ((self.prev, "Предыдущее фото"), (self.next, "Следующее фото")):
            item.setAccessibleName(name)
        self.open_btn = iconic(button("Открыть другое", "soft", self.open_other), "folder")
        self.open_btn.setToolTip("Открыть другое фото для новой правки")
        self.overlay = (self.open_btn, self.hold_btn, self.undo_btn, self.redo_btn, self.reset_btn, self.auto_btn, self.next_btn)
        for item in (self.prev, self.next):
            item.setParent(self)
        self.another.setFixedSize(0, 0)      # «Открыть другое» — папка в шапке
        self.build_onward(("convert", "compress", "phone"))
        self.erased = {}  # временный файл без предмета -> исходное фото
        self.scratch = None
        self.fill = GenFill(self)
        self.erase_btn = button("Убрать объект", "soft", self.fill.toggle)
        self.erase_btn.setToolTip("Обведи небольшой предмет: нейросеть уберёт его и дорисует фон")
        # действия над фото — капсула в шапке: файл и «До», шаги, «Дальше»; «Авто» и «Убрать объект» — над складками
        from .voiceparts import Pill
        self.bar = Pill(self)
        self.bar.add(self.open_btn, self.hold_btn)
        self.bar.divider()
        self.bar.add(self.undo_btn, self.redo_btn, self.reset_btn)
        self.bar.divider()
        self.bar.add(self.next_btn)
        for item in (self.auto_btn, self.erase_btn):
            item.setParent(self)
        self.bar_look = None
        self.refresh()

    # «Стереть объект» теперь режим «Убрать» внутри заливки (genfill)
    def open_other(self):
        """Выбрать другое фото и начать правку заново (пока не выбрали, текущее остаётся)."""
        if self.work.running:
            return
        pictures = "Картинки (%s)" % " ".join("*" + e for e in PHOTO)
        start = self.box.host.settings.get("folder", "")
        paths, _ = QFileDialog.getOpenFileNames(self.window(), "Открыть фото", start, pictures)
        if not paths:
            return
        if self.fill.on:
            self.fill.leave()
        self.clear()
        self.box.take(paths)

    # --- приближение ---
    def toast_spot(self):
        """Подсказка — над фото, а не поверх кнопок."""
        area = self.photo_area()
        return QPoint(area.center().x(), area.top() + 14)

    def update_zoom(self):
        self.zoombar.show_percent(self.view.zoom)
        self.view.can_drag = not self.fill.on and self.tab.key() != "crop"
        self.fill.arrange()

    def preview_side(self):
        """Какой величины держать превью: по размеру окна, экрана и приближения, а не навсегда 900."""
        shown = max(self.view.width(), self.view.height()) or 900
        return int(max(1200, min(shown * self.devicePixelRatioF() * max(1.0, self.view.zoom), 3200)))

    def sharpen(self):
        """Приблизили — докручиваем чёткость: превью читается заново покрупнее."""
        if (self.small is None or not self.paths or self.fill.on or self.work.running
                or self.tab.key() == "crop"):
            return
        path, want = self.paths[self.index], self.preview_side()
        have = max(self.small.size)
        if have >= want * .92 or (path, want) in self.maxed:
            return
        try:
            bigger = toolwork.load_picture(path, want)[0]
        except Exception:
            return
        if max(bigger.size) <= have:
            self.maxed.add((path, want))
            return
        self.small = bigger
        self.view.show_pix(pil_to_pixmap(self.small))
        self.floor = self.token
        self.render()

    def swap_picture(self, index, picture):
        """Подменяем фото копией (без предмета, с заплаткой): остальные правки на месте."""
        if self.scratch is None:
            self.scratch = tempfile.TemporaryDirectory(prefix="lovi-erase-",
                                                       ignore_cleanup_errors=True)
        path = self.paths[index]
        source = self.erased.get(path, path)
        folder = tempfile.mkdtemp(dir=self.scratch.name)
        stem, ext = os.path.splitext(os.path.basename(source))
        ext = ext if ext.lower() in (".jpg", ".jpeg", ".png") else ".png"
        if picture.mode == "RGBA":  # прозрачность в JPEG не живёт
            ext = ".png"
        target = os.path.join(folder, stem + ext)
        extra = {"quality": 97, "subsampling": 0} if ext.lower() != ".png" else {}
        profile = toolwork.load_picture(source, 64)[1]
        if profile:
            extra["icc_profile"] = profile
        picture.convert("RGB" if ext.lower() != ".png" else picture.mode).save(target, **extra)
        self.erased[target] = source
        self.frames[target] = self.frames.pop(path, {})
        self.note()                                  # правки до этого — отдельным шагом
        self.paths[index] = target
        self.outputs = []
        self.show_at(index, keep=False)
        self.refresh()
        self.note()

    # --- история ---
    def snap(self):
        """Всё, что можно отменить: цвет, кадр каждого фото и сами снимки (объект убран, фон снят)."""
        frames = {p: dict(self.frames.get(p, {})) for p in self.paths}
        if self.paths:
            frames[self.paths[self.index]] = {k: self.look[k] for k in photo.GEOMETRY}
        return {k: v for k, v in self.look.items() if k not in photo.GEOMETRY}, tuple(self.paths), frames, dict(self.erased)

    def note(self):
        """Запомнить шаг, если что-то изменилось."""
        self.stamp.stop()
        if not self.paths:
            self.past, self.future, self.now = [], [], None
        else:
            shot = self.snap()
            if self.now is None or shot[1] and self.now[1] != shot[1] and len(self.now[1]) != len(shot[1]):
                self.past, self.future = [], []       # другая пачка фото: отменять прошлую незачем
            elif shot != self.now:
                self.past = [*self.past, self.now][-80:]
                self.future = []
            self.now = shot
        self.show_steps()

    def travel(self, one, other):
        if self.work.running or self.fill.on or not self.paths:
            return
        self.note()
        if not one:
            return
        other.append(self.now)
        look, paths, frames, erased = self.now = one.pop()
        same = self.paths[self.index] == paths[min(self.index, len(paths) - 1)]
        self.look = {**self.look, **look}
        self.paths, self.frames, self.erased = list(paths), {p: dict(f) for p, f in frames.items()}, dict(erased)
        self.outputs = []
        self.menu.hide()
        if same:
            self.look.update(self.frames[self.paths[self.index]])
            self.paint_pickers()
            self.sync()
            self.render()
        else:
            self.paint_pickers()
            self.show_at(min(self.index, len(paths) - 1), keep=False)
        self.fresh()
        self.show_steps()

    def undo(self):
        self.travel(self.past, self.future)

    def redo(self):
        self.travel(self.future, self.past)

    def show_steps(self):
        self.undo_btn.setEnabled(bool(self.past))
        self.redo_btn.setEnabled(bool(self.future))
        self.reset_btn.setEnabled(self.small is not None and photo.changed(self.look))

    # --- само ---
    def auto(self):
        """Первый щелчок подбирает, второй возвращает."""
        if self.small is None:
            return
        made = photo.auto(photo.frame(self.small, self.look))
        if self.automatic and all(self.look[k] == v for k, v in self.automatic[1].items()):
            self.look.update(self.automatic[0])
            self.automatic = None
        else:
            self.automatic = ({k: self.look[k] for k in made}, made)
            self.look.update(made)
        self.touched()

    def pipette(self):
        self.view.picking = not self.view.picking and self.small is not None
        self.view.setCursor(Qt.CrossCursor if self.view.picking else Qt.ArrowCursor)
        restyle(self.white_btn, "chipon" if self.view.picking else "chip")

    def take_white(self, x, y):
        """Щёлкнули по тому, что должно быть серым: цвет снимка встаёт на место."""
        shown = photo.frame(self.small, {**self.look, **({"crop": photo.FULL} if self.tab.key() == "crop" else {})}).convert("RGB")
        cx, cy = int(x * (shown.width - 1)), int(y * (shown.height - 1))
        r = max(2, max(shown.size) // 300)
        spot = shown.crop((max(0, cx - r), max(0, cy - r), min(shown.width, cx + r + 1), min(shown.height, cy + r + 1)))
        from PIL import ImageStat
        self.pipette()
        self.look.update(photo.white(ImageStat.Stat(spot).mean, self.look))
        self.touched()

    # --- кривая ---
    def bent(self, points):
        lines = list(self.look["curve"])
        lines[self.curve.channel] = tuple(points)
        self.look["curve"] = tuple(lines)
        self.touched()

    def pick_channel(self, number):
        self.curve.show_line(self.look["curve"][number], number)

    def straighten(self):
        self.look["curve"] = photo.STRAIGHT
        self.touched()

    # --- свои фильтры ---
    def mine(self):
        return [m for m in self.box.host.settings.get("photo_mine", []) if isinstance(m, dict) and m.get("name")]

    def build_mine(self):
        """Плитки своих фильтров: первой — чем правил в прошлый раз."""
        for tile in self.own_tiles:
            self.own_grid.removeWidget(tile)
            tile.deleteLater()
        last = self.box.host.settings.get("photo_last")
        rows = ([("Прошлый раз", last, None)] if last else []) + [(m["name"], m.get("look"), m) for m in self.mine()]
        self.own_tiles = []
        for n, (name, saved, item) in enumerate(rows):
            tile = FilterTile(0, name=name)
            tile.own = item is not None
            if item is None:
                tile.setToolTip("Те же правки, что ты сохранил последними")
            tile.cooked = photo.cooked(saved)
            if self.thumb is not None:
                tile.pix = pil_to_pixmap(photo.apply(self.thumb, {**photo.neutral(), **tile.cooked}))
            tile.setCheckable(False)
            tile.clicked.connect(lambda _=False, look=tile.cooked: self.wear(look))
            tile.gone.connect(lambda item=item: self.forget_mine(item))
            self.own_grid.addWidget(tile, n // 3, n % 3)
            self.own_tiles.append(tile)
        self.own_hint.setVisible(not rows)

    def wear(self, look):
        self.look.update(look)
        self.paint_pickers()
        self.touched()

    def keep_mine(self):
        name = self.own_name.text().strip()[:24] or f"Мой {len(self.mine()) + 1}"
        saved = photo.recipe(self.look)
        if not saved:
            return self.box.say("Сначала настрой цвет: сохранять пока нечего")
        rest = [m for m in self.mine() if m["name"] != name]
        self.box.host.set_option("photo_mine", [*rest, {"name": name, "look": saved}][-60:])
        self.own_name.clear()
        self.build_mine()

    def forget_mine(self, item):
        self.box.host.set_option("photo_mine", [m for m in self.mine() if m != item])
        self.build_mine()

    def done(self):
        saved = photo.recipe(self.look)
        if saved:
            self.box.host.set_option("photo_last", saved)

    def folder(self, source):
        return super().folder(self.erased.get(source, source))

    def scroller(self, body):
        area = QScrollArea(self)
        area.setWidget(body)
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        area.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget"
                           " { background: transparent; }")
        return area

    def build_edits(self):
        self.grain = Segmented(tuple((str(i), n) for i, n in enumerate(photo.GRAINS)), "0",
                               photoframe.IN // 3, 32, True)
        self.grain.changed.connect(self.pick_grain)
        self.capsules = {}
        self.band, self.hue_zone = 0, 1
        self.bands = BandBar([c for _, _, c in photo.BANDS], [n for n, _, _ in photo.BANDS])
        self.bands.picked.connect(self.pick_band)
        self.zone_bar = BandBar(["#4C6FD6", "#9A948C", "#F2B04C"], list(photo.ZONES))
        self.zone_bar.picked.connect(self.pick_zone)
        self.curve = Curve()
        self.curve.changed.connect(self.bent)
        self.channels = BandBar(["#8d867d", "#E5483B", "#3FA650", "#3D7BFF"], list(photo.CHANNELS))
        self.channels.picked.connect(self.pick_channel)
        self.white_btn = iconic(button("Пипетка белого", "chip", self.pipette), "pipette")
        self.white_btn.setToolTip("Щёлкни по тому, что на самом деле белое или серое")
        self.white_btn.setFixedSize(photoframe.IN, 34)
        self.view.picked.connect(self.take_white)
        self.keys_of = {"light": ("ex", "co", "hi", "sh"), "color": ("sa", "te", "ti", "fd", "vg"),
                        "hsl": ("hh", "hs", "hl"), "tone": ("th", "ts", "tb"), "grain": ("sp", "g", "gs")}
        self.section("light", "Свет", "sun")
        self.section("curve", "Кривая", "curve", self.channels, self.curve)
        self.section("color", "Цвет", "drop", self.white_btn)
        self.section("hsl", "HSL", "hsl", self.bands)
        self.section("tone", "Тона", "contrast", self.zone_bar)
        self.section("grain", "Детали", "grain", self.grain)
        self.paint_pickers()

    def section(self, key, title, glyph, *extra):
        """Складка: сначала свои виджеты, потом ползунки раздела."""
        body = QWidget()
        box = QVBoxLayout(body)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(7)
        for item in extra:
            box.addWidget(item)
        for name in self.keys_of.get(key, ()):
            item = self.capsules[name] = Capsule(name)
            item.changed.connect(self.moved)
            box.addWidget(item)
        return self.folds.add(key, title, glyph, body, wipe=True)

    TAB_OF = {"crop": "crop", "filters": "filters"}

    def on_fold(self, key):
        """Раскрыли складку: в «Кадре» поверх фото рамка, в остальных её нет."""
        tab = self.TAB_OF.get(key, "edit")
        if tab != self.tab.key():
            self.tab.blockSignals(True)
            self.tab.select(tab)
            self.tab.blockSignals(False)
            self.pick_tab(tab)

    def wipe(self, key):
        blank = photo.neutral()
        if key == "curve":
            return self.straighten()
        if key == "crop":
            return self.reframe({k: blank[k] for k in photo.GEOMETRY})
        if key == "filters":
            self.look.update(filter=0, k=100)
            return self.touched()
        if key == "grain":
            self.look["gt"] = 0
        self.reset_keys(self.keys_of[key])

    def counts(self):
        """Сколько в каждой складке изменено."""
        blank, look = photo.neutral(), self.look
        many = lambda keys: sum(look[k] != blank[k] for k in keys)
        tones = sum(bool(look[f"ts{i}"]) for i in range(3)) + bool(look["tb"])
        return {"light": many(self.keys_of["light"]), "color": many(self.keys_of["color"]),
                "curve": sum(line != photo.LINE for line in look["curve"]), "hsl": many(photo.HSL_KEYS), "tone": tones,
                "grain": many(("sp", "g")), "filters": int(bool(look["filter"])),
                "crop": sum((look["ratio"] != "free" or tuple(look["crop"]) != photo.FULL, bool(look["turn"]),
                             bool(look["flip"]), bool(look["tilt"])))}

    def pick_band(self, i):
        self.band = i
        self.paint_pickers()
        self.sync()

    def pick_zone(self, i):
        self.hue_zone = i
        self.paint_pickers()
        self.sync()

    def paint_pickers(self):
        """Заливка ползунков берёт цвет выбранной точки: сразу видно, что правим."""
        from PySide6.QtGui import QColor
        tone = QColor(photo.BANDS[self.band][2])
        for key in ("hh", "hs", "hl"):
            self.capsules[key].colors = (tone.name(), tone.name())
        self.capsules["hh"].colors = (QColor(photo.BANDS[self.band - 1][2]).name(),
                                      QColor(photo.BANDS[(self.band + 1) % 8][2]).name())
        hue = QColor.fromHsv(int(self.look["th" + str(self.hue_zone)]) % 360, 200, 235).name() \
            if hasattr(self, "look") else "#FF5C39"
        for key in ("th", "ts"):
            self.capsules[key].colors = (hue, hue)
        self.bands.select(self.band)
        self.zone_bar.select(self.hue_zone)

    def build_filters(self):
        body = QWidget()
        box = QVBoxLayout(body)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(12)
        kinds, side = QGridLayout(), 0
        kinds.setSpacing(6)
        kinds.setContentsMargins(side, 0, side, 0)
        self.kinds = []
        for n, (title, _) in enumerate(photo.CATEGORIES):
            chip = button(title, "chip", lambda n=n: self.pick_kind(n))
            chip.setFixedHeight(32)
            self.kinds.append(chip)
            kinds.addWidget(chip, n // 3, n % 3)
        own = button("Мои", "chip", lambda: self.pick_kind(len(photo.CATEGORIES)))
        own.setFixedHeight(32)
        self.kinds.append(own)
        kinds.addWidget(own, 2, 0, 1, 3)
        box.addLayout(kinds)
        self.own_tiles = []
        self.own_box = QWidget()
        mine = QVBoxLayout(self.own_box)
        mine.setContentsMargins(0, 0, 0, 0)
        mine.setSpacing(10)
        self.own_grid = QGridLayout()
        self.own_grid.setSpacing(8)
        self.own_hint = QLabel("Настрой цвет как нравится и сохрани: фильтр появится здесь")
        self.own_hint.setObjectName("sub")
        self.own_hint.setWordWrap(True)
        self.own_hint.setAlignment(Qt.AlignCenter)
        self.own_hint.setFixedWidth(photoframe.IN)
        mine.addWidget(self.own_hint, 0, Qt.AlignHCenter)
        mine.addLayout(self.own_grid)
        self.own_name = QLineEdit()
        self.own_name.setPlaceholderText("Название")
        self.own_name.setMaxLength(24)
        self.own_name.setFixedSize(photoframe.IN, 36)
        self.own_name.setStyleSheet(f"QLineEdit {{ background: {T['soft']}; color: {T['fg']}; border: none;"
                                    " border-radius: 18px; padding: 0 14px; font-size: 13px; }")
        self.own_name.returnPressed.connect(self.keep_mine)
        mine.addWidget(self.own_name, 0, Qt.AlignHCenter)
        keep = button("Сохранить свой фильтр", "soft", self.keep_mine)
        keep.setFixedSize(photoframe.IN, 34)
        mine.addWidget(keep, 0, Qt.AlignHCenter)
        self.own_box.hide()
        box.addWidget(self.own_box)
        grid = QGridLayout()
        grid.setSpacing(8)
        self.tiles = [FilterTile(i) for i in range(1, len(photo.FILTERS))]
        for n, tile in enumerate(self.tiles):  # разделы лежат в одной сетке, виден один
            tile.clicked.connect(lambda _=False, i=tile.index: self.pick_filter(i))
            grid.addWidget(tile, n % 9 // 3, n % 3)
        box.addLayout(grid)
        self.kind_shown = 0
        self.no_filter = button("Без фильтра", "chip", lambda: self.pick_filter(0))
        self.no_filter.setFixedSize(photoframe.IN, 32)
        box.addWidget(self.no_filter, 0, Qt.AlignHCenter)
        strength = self.capsules["k"] = Capsule("k")
        strength.changed.connect(self.moved)
        box.addWidget(strength, 0, Qt.AlignHCenter)
        self.folds.add("filters", "Фильтры", "filters", body, wipe=True)

    def build_crop(self):
        body = QWidget()
        box = QVBoxLayout(body)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(10)
        first, grid = QHBoxLayout(), QGridLayout()
        first.setSpacing(6)
        grid.setSpacing(6)
        self.ratios = {}
        for i, (key, title, _) in enumerate(photo.RATIOS):
            chip = button(title, "chip", lambda key=key: self.pick_ratio(key))
            chip.setFixedHeight(34)
            self.ratios[key] = chip
            if i < 2:  # «Свободно» и «Как есть» отдельной строкой, пошире
                first.addWidget(chip)
            else:
                grid.addWidget(chip, (i - 2) // 3, (i - 2) % 3)
        side = 0
        for row in (first, grid):
            row.setContentsMargins(side, 0, side, 0)
            box.addLayout(row)
        tilt = self.capsules["tilt"] = Capsule("tilt")
        tilt.setToolTip("Наклон по горизонту. Двойной щелчок вернёт ноль")
        tilt.changed.connect(self.moved)
        box.addWidget(tilt, 0, Qt.AlignHCenter)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addStretch()
        for text, name, slot, icon in (("90°", "Повернуть на 90°", self.turn, "retry"),
                                       ("Зеркало", "Отразить слева направо", self.mirror, "swap")):
            item = iconic(button(text, "soft", slot), icon)
            item.setFixedSize((photoframe.IN - 8) // 2, 36)
            item.setAccessibleName(name)
            row.addWidget(item)
        row.addStretch()
        box.addLayout(row)
        self.uncrop = button("Сбросить кадр", "soft",
                             lambda: self.reframe({k: photo.neutral()[k] for k in photo.GEOMETRY}))
        self.uncrop.setFixedSize(photoframe.IN, 32)
        self.uncrop.setParent(body)
        self.uncrop.hide()                 # «сбросить» теперь в шапке складки
        self.folds.add("crop", "Кадр", "crop", body, wipe=True)
        self.cropper = CropBox(self.view)
        self.cropper.changed.connect(self.cropped)
        self.cropper.hide()
        self.settle = QTimer(self)  # частая сетка гаснет чуть позже, чем отпустили наклон
        self.settle.setSingleShot(True)
        self.settle.timeout.connect(lambda: self.fine(False))

    # --- кадр ---
    def frame_size(self):
        """Размер выпрямленного кадра до обрезки (в точках уменьшенной копии)."""
        wide, high = self.small.size
        return (high, wide) if self.look["turn"] % 2 else (wide, high)

    def pick_ratio(self, key):
        if self.small is None:
            return
        box = self.look["crop"] if key == "free" else photo.fit(key, *self.frame_size())
        self.reframe({"ratio": key, "crop": box})

    def turn(self):
        if self.small is None:
            return
        values = photo.turned(self.look)
        self.look.update(values)
        if self.look["ratio"] != "free":  # запертые пропорции не должны лечь на бок
            self.look["crop"] = photo.fit(self.look["ratio"], *self.frame_size())
        self.reframe({})

    def mirror(self):
        if self.small is not None:
            self.reframe(photo.mirrored(self.look))

    def reframe(self, values):
        self.look.update(values)
        self.touched()

    def cropped(self, box):
        self.look["crop"] = box
        self.menu.hide()
        self.fresh()
        self.uncrop.setEnabled(photo.framed(self.look))

    def fine(self, on):
        self.cropper.fine = on
        self.cropper.update()

    def look_for(self, path):
        return {**self.look, **self.frames.get(path, {})}

    def dirty(self):
        if not self.paths:
            return False
        if any(p in self.erased for p in self.paths):
            return True
        current = self.paths[self.index]
        return photo.changed(self.look) or any(
            photo.changed(self.look_for(p)) for p in self.paths if p != current)

    def loaded(self):
        return bool(self.paths)

    def add(self, paths):
        if self.outputs:
            self.forget()
        fresh = [p for p in paths if p not in self.paths]
        first = not self.paths
        self.paths += fresh
        blank = photo.neutral()
        for path in fresh:
            self.frames[path] = {k: blank[k] for k in photo.GEOMETRY}
        if first:
            self.look.update({k: blank[k] for k in photo.GEOMETRY})
        self.outputs, self.error = [], ""
        self.show_at(0 if first else self.index, keep=not first)
        self.refresh()

    def show_at(self, index, keep=True):
        if not self.paths:
            return
        if keep and self.small is not None and self.index < len(self.paths):
            self.frames[self.paths[self.index]] = {k: self.look[k] for k in photo.GEOMETRY}
        self.index = index % len(self.paths)
        path = self.paths[self.index]
        try:
            self.small = toolwork.load_picture(path, self.preview_side())[0]
        except Exception as problem:
            self.paths.remove(path)
            self.box.say(str(problem).capitalize())
            if self.paths:
                return self.show_at(self.index, keep=False)
            self.refresh()
            return
        self.look.update(self.frames.get(path, {}))
        self.floor = self.token
        if path != self.shown_path:  # другое фото — масштаб с начала
            self.shown_path = path
            self.view.zoom, self.view.pan = 1.0, self.view.pan * 0
            self.update_zoom()
        self.view.show_pix(pil_to_pixmap(self.small))
        if getattr(self, "fill", None) is not None:
            self.fill.reset()
        self.thumb = self.small.copy()
        self.thumb.thumbnail((128, 128))
        for tile in self.tiles:
            tile.pix = QPixmap()
        self.pick_kind(self.kind_shown if self.kind_shown == len(photo.CATEGORIES) else photo.category_of(self.look["filter"]))
        self.curve.show_hist(photo.render(self.thumb, self.look))
        self.sync()
        self.render()
        self.update()
        if self.now is None or len(self.now[1]) != len(self.paths):
            self.note()

    def take_over(self, paths):
        """Из соседнего режима пришёл готовый результат: правим дальше его, а Ctrl+Z вернёт прежнее фото."""
        if not self.paths:
            return self.add(paths)
        self.note()
        blank = photo.neutral()
        self.paths, self.index = list(paths), min(self.index, len(paths) - 1)
        self.frames = {p: {k: blank[k] for k in photo.GEOMETRY} for p in self.paths}
        self.look, self.automatic, self.outputs = blank, None, []
        if self.now and len(self.now[1]) != len(self.paths):
            self.now = None
        self.paint_pickers()
        self.show_at(self.index, keep=False)
        self.refresh()
        self.note()

    # --- правки ---
    def moved(self, key, value):
        key = photo.real_key(key, self.band, self.hue_zone)
        self.look[key] = value
        if key.startswith("th"):
            self.paint_pickers()
        if key == "tilt":
            self.fine(True)
            self.settle.start(700)
        self.touched()

    def pick_grain(self, key):
        self.look["gt"] = int(key)
        if not self.look["g"]:  # выбрали вид зерна: сразу показываем, какой он
            self.look["g"] = 35
        self.touched()

    def pick_kind(self, number):
        """Показать раздел фильтров; миниатюры считаются, когда до них дошли."""
        self.kind_shown = number
        own = number == len(photo.CATEGORIES)
        self.own_box.setVisible(own)
        QTimer.singleShot(0, self.folds, lambda: self.folds.items["filters"].resettle())
        if own:
            self.build_mine()
        for n, chip in enumerate(self.kinds):
            restyle(chip, "chipon" if n == number else "chip")
        for tile in self.tiles:
            shown = photo.category_of(tile.index) == number
            if shown and tile.pix.isNull() and self.thumb is not None:
                look = {**photo.neutral(), "filter": tile.index}
                tile.pix = pil_to_pixmap(photo.apply(self.thumb, look))
                tile.update()
            tile.setVisible(shown)

    def pick_filter(self, index):
        if index and index == self.look["filter"]:
            index = 0  # повторное нажатие снимает фильтр
        self.look["filter"], self.look["k"] = index, 100
        self.touched()

    def reset_keys(self, keys):
        for key in keys:
            if key in photo.VIRTUAL:
                # «сбросить» у HSL и «Тонов» очищает все цвета сразу
                span = range(len(photo.BANDS)) if key in ("hh", "hs", "hl") else range(3)
                for i in span:
                    self.look[f"{key}{i}"] = photo.default_of(f"{key}{i}")
            else:
                self.look[key] = photo.CONTROLS[key][3]
        self.paint_pickers()
        self.touched()

    def reset(self):
        self.look = photo.neutral()
        self.frames = {p: {k: self.look[k] for k in photo.GEOMETRY} for p in self.paths}
        self.paint_pickers()
        self.touched()

    def sync(self):
        for key, item in self.capsules.items():
            item.put(self.look[photo.real_key(key, self.band, self.hue_zone)])
        for tile in self.tiles:
            tile.setChecked(tile.index == self.look["filter"])
        restyle(self.no_filter, "chip" if self.look["filter"] else "chipon")
        for key, chip in self.ratios.items():
            name = "chipon" if key == self.look["ratio"] else "chip"
            if chip.objectName() != name:
                chip.setObjectName(name)
                chip.style().unpolish(chip)
                chip.style().polish(chip)
        self.uncrop.setEnabled(photo.framed(self.look))
        self.cropper.box = tuple(self.look["crop"])
        want = next(r for key, _, r in photo.RATIOS if key == self.look["ratio"])
        if want == 0 and self.small is not None:
            want = self.frame_size()[0] / self.frame_size()[1]
        self.cropper.ratio = want
        self.cropper.update()
        self.curve.show_line(self.look["curve"][self.curve.channel], self.curve.channel)
        self.show_steps()
        for key, count in self.counts().items():
            self.folds.items[key].show_count(count)
        if self.grain.key() != str(self.look["gt"]):
            self.grain.blockSignals(True)
            self.grain.select(str(self.look["gt"]))
            self.grain.blockSignals(False)

    def touched(self):
        if self.fill.on and photo.framed(self.look):
            self.fill.leave()
        self.menu.hide()
        self.fresh()
        self.sync()
        self.stamp.start()
        if not self.later.isActive():
            self.later.start(30)

    DRAFT = 1500

    def render(self, final=False):
        if self.small is None:
            return
        self.token += 1
        look = dict(self.look)
        if self.tab.key() == "crop":  # под рамкой нужен весь кадр
            look["crop"] = photo.FULL
        if self.holding:  # «до»: тот же кадр без цвета
            look = {**photo.neutral(), **{k: look[k] for k in photo.GEOMETRY}}
        if not photo.changed(look):
            self.floor = self.token
            self.view.show_pix(pil_to_pixmap(self.small))
            self.curve.show_hist(self.small)
        elif max(self.small.size) > self.DRAFT * 1.15 and not final:
            # крупное превью (после приближения) за ползунком считается долго: пока тянут,
            # показываем облегчённую копию, а полный кадр дорисовываем, когда движение стихло
            if getattr(self, "draft", (None, None))[0] is not self.small:
                copy = self.small.copy()
                copy.thumbnail((self.DRAFT, self.DRAFT))
                self.draft = (self.small, copy)
            self.renderer.ask(self.token, self.draft[1], look)
            if getattr(self, "polish", None) is None:
                self.polish = QTimer(self)
                self.polish.setSingleShot(True)
                self.polish.setInterval(280)
                self.polish.timeout.connect(lambda: self.render(final=True))
            self.polish.start()
        else:
            self.renderer.ask(self.token, self.small, look)

    def rendered(self, token, result):
        if self.small is None or token <= self.floor:
            return
        if isinstance(result, str):
            self.box.say("Не получилось обработать: " + result[:80])
        else:
            self.view.show_pix(pil_to_pixmap(result))
            if not self.holding:
                self.curve.show_hist(result)
            self.cropper.update()

    # --- «Нейро»: заливка, расширение кадра, увеличение, удаление фона ---

    def build_ai(self):
        from .neural import inpaint
        body = QWidget()
        box = QVBoxLayout(body)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(10)
        self.neuro = Work(self)
        self.neuro.finished.connect(self.neuro_done)
        self.ai_undo = None

        inside = INNER - 20  # ширина содержимого карточки

        def section(glyph_key, text):
            """Карточка эталона: значок-иллюстрация, название и свои кнопки под ними."""
            card = Plate()
            column = QVBoxLayout(card)
            column.setContentsMargins(10, 8, 10, 10)
            column.setSpacing(8)
            head = QHBoxLayout()
            head.setSpacing(8)
            art = QLabel()
            art.setFixedSize(30, 30)
            art.setScaledContents(True)
            card.art, card.glyph = art, glyph_key
            name = QLabel(text)
            name.setStyleSheet("font-weight: 800; font-size: 13px;")
            head.addWidget(art)
            head.addWidget(name, 1)
            column.addLayout(head)
            card.setFixedWidth(INNER)
            box.addWidget(card, 0, Qt.AlignHCenter)
            self.ai_cards.append(card)
            return column

        self.needs = []

        def need(column, nets):
            plate = NeedNet(nets, inside)
            self.needs.append(plate)
            column.addWidget(plate)

        def wide(text, kind, action, high=34, width=inside):
            item = button(text, kind, action)
            item.setFixedSize(width, high)
            return item

        self.ai_cards = []
        column = section("split", "Убрать лишнее")
        fill = wide("Выделить и убрать", "acc", lambda: self.fill.toggle(), 36)
        fill.setToolTip("Обведи предмет: нейросеть уберёт его и дорисует фон")
        fill.setIcon(fill_icon(False))
        column.addWidget(fill)
        need(column, [(inpaint.ready, inpaint.prepare, inpaint.SIZE)])
        self.ai_buttons = [fill]
        self.ai_note = QLabel("")
        self.ai_note.setObjectName("sub")
        self.ai_note.setWordWrap(True)
        self.ai_note.setFixedWidth(INNER)
        box.addWidget(self.ai_note, 0, Qt.AlignHCenter)
        self.ai_stop = button("Отмена", "soft", self.neuro.cancel)
        self.ai_stop.setFixedSize(INNER, 32)
        self.ai_stop.hide()
        box.addWidget(self.ai_stop, 0, Qt.AlignHCenter)
        self.ai_back = button("Вернуть как было", "soft", self.neuro_revert)
        self.ai_back.setFixedSize(INNER, 32)
        self.ai_back.hide()
        box.addWidget(self.ai_back, 0, Qt.AlignHCenter)
        box.addStretch()
        self.neuro.progress.connect(self.neuro_progress)
        self.ai_area = self.scroller(body)
        self.paint_ai()

    def paint_ai(self):
        for plate in getattr(self, "needs", ()):   # нейросеть могли скачать в другом месте программы
            plate.sync()
        for card in self.ai_cards:  # картинки зависят от темы и акцента
            card.art.setPixmap(QPixmap.fromImage(glyphs.art(card.glyph)))
            # на молочной карточке «мягкие» кнопки сливались с фоном — кладём их тоном окна
            card.setStyleSheet(f"QPushButton#soft, QPushButton#chip {{ background: {T['bg']}; }}")
            card.update()

    def neuro_progress(self, share, caption):
        self.ai_note.setText(f"{caption} {share * 100:.0f}%" if caption else "")

    def neuro_busy(self, on):
        for item in self.ai_buttons:
            item.setEnabled(not on)
        self.ai_stop.setVisible(on)
        if on:
            self.ai_back.hide()
        self.box.busy.emit()

    def neuro_source(self):
        """Целое фото без правок слайдерами: нейросеть работает по исходнику."""
        path = self.paths[self.index]
        picture = toolwork.load_picture(self.erased.get(path, path))[0]
        if picture.mode == "RGBA" and picture.getchannel("A").getextrema()[0] == 255:
            picture = picture.convert("RGB")
        return picture

    def neuro_start(self, job, note):
        if not self.loaded() or self.neuro.running or self.work.running or self.fill.on:
            return
        self.neuro_for = (self.index, self.paths[self.index])
        self.ai_note.setText(note)
        self.neuro_busy(True)
        self.neuro.start(job)

    def neuro_done(self, result, error, stopped):
        self.neuro_busy(False)
        if error:
            stats.track("tool.fail")
            self.ai_note.setText("")
            return self.box.say("Не получилось: " + error)
        if stopped or result is None:
            self.ai_note.setText("Остановлено")
            return
        index, path = self.neuro_for
        if index >= len(self.paths) or self.paths[index] != path:
            return
        prior = dict(self.frames.get(path, {}))
        self.swap_picture(index, result)
        self.ai_undo = (index, path, prior)
        self.ai_note.setText(f"Готово: {result.width}×{result.height}")
        self.ai_back.show()
        stats.track("tool.neuro")

    def neuro_revert(self):
        if not self.ai_undo:
            return
        index, path, prior = self.ai_undo
        if index < len(self.paths):
            now = self.paths[index]
            self.frames[path] = self.frames.pop(now, prior)
            self.paths[index] = path
            self.outputs = []
            self.show_at(index, keep=False)
            self.refresh()
        self.ai_undo = None
        self.ai_back.hide()
        self.ai_note.setText("")

    def hold(self, on):
        self.holding = on
        self.render()

    def pick_tab(self, _):
        if self.TAB_OF.get(self.folds.now, "edit") != self.tab.key():     # вкладку выбрали не щелчком по складке
            self.folds.show_one({"edit": "light"}.get(self.tab.key(), self.tab.key()))
        if self.tab.key() == "crop":  # рамка кадра работает на целом фото
            self.view.reset_zoom()
        self.view.can_drag = self.tab.key() != "crop" and not self.fill.on
        self.floor = self.token
        self.refresh()
        self.arrange()
        self.render()

    # --- «Дальше» ---
    def open_onward(self):
        corner = self.next_btn.geometry()
        self.menu.toggle(corner.right() + 1, corner.bottom() + 8)

    def onward(self, where):
        if self.work.running:
            return
        if self.outputs:
            self.box.send(self.outputs, where)
        elif not self.dirty():
            self.box.send(list(self.paths), where)
        else:  # сначала сохраняем правки, потом несём готовый файл дальше
            self.then = where
            self.press()

    def on_finished(self, result, error, stopped):
        where, self.then = self.then, ""
        super().on_finished(result, error, stopped)
        if where and self.outputs:
            self.box.send(self.outputs, where)

    # --- общее ---
    def action(self):
        many = f" · фото: {len(self.paths)}" if len(self.paths) > 1 else ""
        return "Сохранить" + many, self.dirty()

    def status(self):
        if not self.loaded():
            return "Кадр, свет, цвет, зерно и фильтры"
        name = os.path.basename(self.paths[self.index])
        count = f" · {self.index + 1} из {len(self.paths)}" if len(self.paths) > 1 else ""
        return name + count

    def job(self):
        paths = list(self.paths)
        self.frames[paths[self.index]] = {k: self.look[k] for k in photo.GEOMETRY}
        looks = [self.look_for(p) for p in paths]
        looks[self.index] = dict(self.look)
        folders = [self.folder(p) for p in paths]

        def work(progress, cancelled):
            made = []
            for i, (path, folder, look) in enumerate(zip(paths, folders, looks)):
                progress(i / len(paths), "Сохраняю")
                if len(paths) == 1 or photo.changed(look) or path in self.erased:
                    made.append(photo.save(path, folder, look, cancelled))
            progress(1, "Сохраняю")
            return made

        return work

    def lock(self, on):
        for item in (self.folds, self.cropper, self.where, self.erase_btn, *self.overlay[1:]):
            item.setEnabled(not on)

    def forget(self):
        self.erased = {}
        self.ai_undo = None
        self.ai_back.hide()
        self.paths, self.index, self.small, self.then = [], 0, None, ""
        self.look, self.frames = photo.neutral(), {}
        self.note()
        self.automatic = None
        self.token += 1
        self.floor = self.token
        self.view.show_pix(QPixmap())
        self.menu.hide()
        self.sync()

    def parts(self):
        many = [self.prev, self.next] if len(self.paths) > 1 else []
        for item in (self.prev, self.next):
            item.setVisible(False)
        return [self.view, self.bar, self.folds, self.where, self.handle, self.auto_btn, self.erase_btn, *many]

    def refresh(self):
        super().refresh()
        has = self.loaded()
        self.another.hide()
        self.dest.hide()
        self.go_btn.glyph = "check"
        cropping = has and self.tab.key() == "crop"
        self.ai_area.hide()
        self.cropper.setVisible(cropping)
        for item in (self.prev, self.next):  # стрелки мешали бы тянуть рамку
            item.setVisible(has and len(self.paths) > 1)
        self.sync()

    def arrange(self):
        super().arrange()
        side, area = self.column(), self.photo_area()
        x, low = side.x(), side.bottom() + 1 - photoframe.GO
        self.auto_btn.setGeometry(x, side.y(), 98, 40)
        self.erase_btn.setGeometry(x + 106, side.y(), side.width() - 106, 40)
        self.folds.setGeometry(x, side.y() + 50, side.width(), low - 10 - side.y() - 50)
        self.where.setGeometry(x, low, 76, photoframe.GO)
        self.go_btn.setGeometry(x + 84, low, side.width() - 84, photoframe.GO)
        self.handle.place(TOP)
        self.view.setGeometry(area)
        self.cropper.setGeometry(self.view.rect())
        self.style_bar()
        self.bar.fit()
        x = self.width() - photoframe.RIGHT - self.bar.width() + 8
        self.bar.move(x, self.bar_top(x))
        self.bar.raise_()
        self.zoombar.move(area.right() - self.zoombar.width() - 10, area.bottom() - self.zoombar.height() - 10)
        self.zoombar.setVisible(self.loaded() and self.tab.key() != "crop")
        self.zoombar.raise_()
        self.fill.arrange()
        middle = area.center().y() - 15
        self.prev.setGeometry(area.left() + 8, middle, 30, 30)
        self.next.setGeometry(area.right() - 37, middle, 30, 30)
        for item in (self.prev, self.next):
            item.raise_()
        if self.menu.isVisible():
            self.menu.raise_()

    def bar_top(self, x):
        """В шапке, на одной линии с переключателем; в совсем тесном окне — под ним, на снимке."""
        clash = getattr(self, "in_hub", False) and x < self.width() / 2 + SWITCH_CELL * SWITCH_COUNT / 2
        return TOP + (photoframe.HEAD if clash else 20 - self.bar.height() // 2)

    def column(self):
        return photoframe.column(self, TOP)

    def photo_area(self):
        return photoframe.stage(self, TOP, SIDE)

    def dest_changed(self, key):
        super().dest_changed(key)
        if hasattr(self, "where"):
            self.where.show_key(self.dest.key())

    def mousePressEvent(self, event):
        self.places.hide()
        super().mousePressEvent(event)

    def escape(self):
        if self.places.isVisible():
            self.places.hide()
            return True
        return super().escape()

    def style_bar(self):
        """Кнопки капсулы: плоские на общей подложке, «Убрать объект» горит, пока режим включён."""
        on = self.fill.on
        look = (T["fg"], T["ac"], T["soft"], on)
        if look == self.bar_look:
            return
        self.bar_look = look
        flat = (f"QPushButton {{ background: transparent; border: none; border-radius: 17px; "
                f"padding: 0 13px; color: {T['fg']}; font-size: 13px; font-weight: 600; "
                f"min-height: 34px; max-height: 34px; }} "
                f"QPushButton:hover {{ background: {T['soft']}; }} "
                f"QPushButton:disabled {{ color: {T['mu']}; }}")
        lit = (f"QPushButton {{ background: {T['ac']}; border: none; border-radius: 17px; "
               f"padding: 0 15px; color: {T['on']}; font-size: 13px; font-weight: 700; "
               f"min-height: 34px; max-height: 34px; }} "
               f"QPushButton:hover {{ background: {T['ac2']}; }}")
        round_ = flat.replace("padding: 0 13px;", "padding: 0; min-width: 34px; max-width: 34px;")
        from .voiceparts import cool
        chip = (f"QPushButton {{ background: {cool().name()}; border: none; border-radius: 20px; padding: 0 12px; "
                f"color: {T['fg']}; font-size: 13px; font-weight: 600; min-height: 40px; max-height: 40px; }} "
                f"QPushButton:hover {{ background: {T['card']}; }} QPushButton:disabled {{ color: {T['mu']}; }}")
        self.auto_btn.setStyleSheet(chip)
        paint_glyph(self.auto_btn)
        self.auto_btn.setIconSize(QSize(26, 18))      # поля по бокам значка: иначе слово к нему липнет
        for item, tip in ((self.open_btn, "Открыть другое фото"), (self.undo_btn, "Отменить  ·  Ctrl+Z"),
                          (self.redo_btn, "Вернуть  ·  Ctrl+Y"), (self.hold_btn, "До: держи, чтобы увидеть оригинал"),
                          (self.reset_btn, "Сбросить все правки"),
                          (self.next_btn, "Дальше: конвертер, компрессор, телефон")):
            item.setText("")          # по эталону: значки вместо слов, подсказка при наведении
            item.setToolTip(tip)
            item.setAccessibleName(tip)
            item.setStyleSheet(round_)
            paint_glyph(item)
        self.erase_btn.setStyleSheet(lit.replace("34px", "40px").replace("17px", "20px") if on else chip)
        self.erase_btn.setText("Готово" if on else "Убрать объект")
        self.erase_btn.setIcon(fill_icon(on, T["on"] if on else T["fg"]))
        self.erase_btn.setIconSize(QSize(26, 18))
        self.erase_btn.setToolTip("Вернуться к правкам" if on else
                                  "Обведи предмет: нейросеть уберёт его и дорисует фон")
        for item in self.overlay:
            if item is self.auto_btn:
                continue
            item.setFixedHeight(34)
            item.adjustSize()


class VoiceSplit(Page):
    """«Удалить голос»: дорожка расходится на минус и голос."""
    key, title, empty = "voice", "Удалить голос", "Брось сюда песню или видео"
    waves = Signal(int, int, object)  # заход, номер дорожки, столбики

    def __init__(self, box):
        super().__init__(box)
        self.path, self.info, self.visit, self.source = "", None, 0, []
        self.made, self.apart, self.anim = [], 0.0, None
        self.player, self.temp, self.playing = Player(), None, None
        self.began, self.offset = 0.0, 0.0
        self.kind = Segments((("mp3", "MP3"), ("wav", "WAV")), "mp3", 62, 40, True)
        self.kind.setParent(self)
        self.kind.setToolTip("MP3 320 кбит/с весит меньше, WAV без сжатия")
        self.kind.changed.connect(lambda _: self.fresh())
        self.mode = Segments((("fast", "Быстро"), ("studio", "Студия")),
                                   box.host.settings.get("voice_mode", "fast"), 80, 40, True)
        self.mode.setParent(self)
        self.mode.setToolTip("Быстро: лёгкая нейросеть.\nСтудия: сильная нейросеть, голос и минус намного чище. "
                             "Нужна видеокарта, на одном процессоре — в несколько раз дольше")
        self.mode.changed.connect(self.pick_mode)
        self.dest.hide()  # вместо слов значки
        self.dest = Icons((("near", "beside", "Сохранить рядом с оригиналом"),
                           ("lovi", "inbox", "Сохранить в папку LOVI"),
                           ("pick", "folder", "Выбрать папку")),
                          box.host.settings.get("tool_dest", "near"))
        self.dest.setParent(self)
        self.dest_tip()
        self.dest.changed.connect(self.dest_changed)
        self.zone.hide()
        self.zone = Empty(self.key, self.empty, self)
        self.zone.clicked.connect(lambda _=False: self.browse())
        self.another.hide()
        add = IconButton("plus", "Другой файл", 32)
        add.clicked.connect(lambda _=False: self.clear())
        self.another = capsule(self, add)
        self.tracks = [Track("Минус", "музыка без голоса", self),
                       Track("Голос", "только вокал и речь", self, voice=True)]
        for number, track in enumerate(self.tracks):
            track.play.connect(lambda share, n=number: self.play(n, share))
            track.pause.connect(self.hush)
            track.trim.connect(lambda n=number: self.to_trim(n))
            track.reveal.connect(lambda n=number: self.box.host.show_path(self.outputs[n]))
            track.send.connect(lambda n=number: self.box.send([self.outputs[n]], "phone"))
        self.waves.connect(self.on_wave)
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.tick)
        self.scene = VoiceLayers(self)  # «Слои»: голос поднимается из песни, пока считаем
        self.scene.cancel.connect(self.work.cancel)
        self.refresh()

    def loaded(self):
        return bool(self.path)

    def add(self, paths):
        path = paths[0]
        try:
            info = toolwork.media_info(path)
        except (toolwork.Failed, OSError) as problem:
            self.box.say(str(problem).capitalize())
            return
        if not info["audio"]:
            self.box.say("В этом файле нет звука")
            return
        self.forget()
        self.path, self.info = path, info
        self.outputs, self.error = [], ""
        self.load_wave(self.visit, -1, path)
        self.refresh()

    def load_wave(self, visit, number, path):
        duration = self.info["duration"]

        def load():
            try:
                peaks = toolwork.waveform(path, duration, 240, lambda: visit != self.visit)
                self.waves.emit(visit, number, peaks)
            except (OSError, RuntimeError, toolwork.Failed):
                pass  # без волны обойдёмся

        threading.Thread(target=load, daemon=True).start()

    def on_wave(self, visit, number, peaks):
        if visit != self.visit:
            return
        if number < 0:
            self.source = peaks
            if not self.outputs:
                for track in self.tracks:
                    track.peaks = peaks
                    track.update()
        elif self.outputs:
            self.tracks[number].peaks = peaks
            self.tracks[number].update()

    def split_view(self):
        return self.work.running or bool(self.outputs)

    def controls(self):
        return [self.mode, self.kind]

    def pick_mode(self, key):
        self.box.host.set_option("voice_mode", key)
        self.fresh()

    def studio(self):
        return self.mode.key() == "studio"

    def stat_event(self):
        return "tool.voice_studio" if self.studio() else "tool.voice"

    def parts(self):
        return list(self.tracks)

    def action(self):
        return "Удалить голос", True

    def status(self):
        if not self.loaded():
            return "Из песни получится минус и отдельно голос"
        if self.work.running:
            return "Считаю на этом компьютере, файл никуда не уходит"
        text = f"{os.path.basename(self.path)} · {stamp(self.info['duration'])}"
        return f"Готово · {text}" if self.outputs else text

    def press(self):
        studio = self.studio()
        if (not self.work.running and not self.outputs and not self.error
                and not voice.ready(studio)):
            self.box.say("")
            self.consent.ask("Она отделяет голос прямо на этом компьютере",
                             sum(item[2] for item in voice.needed(studio)), self.start)
            return
        self.start()

    def start(self):
        if not self.outputs:
            self.hush()
        super().press()
        if self.work.running:
            self.spread(1.0)
            self.refresh_busy()
            self.scene.begin(self.source)

    def refresh_busy(self):
        self.update()
        self.arrange()

    def job(self):
        path, kind, folder = self.path, self.kind.key(), self.folder(self.path)
        studio = self.studio()
        return lambda progress, cancelled: voice.split(path, folder, kind, progress, cancelled,
                                                       studio=studio)

    def on_progress(self, share, caption):
        super().on_progress(share, caption)
        if self.work.running:
            self.scene.report(share, caption)
            fill = 0.0 if caption.startswith(("Качаю", "Читаю")) else share
            for track in self.tracks:
                track.fill = fill
                track.update()

    def done(self):
        for track in self.tracks:
            track.length = self.info["duration"]
        for number, path in enumerate(self.outputs):
            self.load_wave(self.visit, number, path)
        self.scene.end()  # посчитано: сразу дорожки, без промежуточного «Готово»

    def lock(self, on):
        self.kind.setEnabled(not on)
        self.mode.setEnabled(not on)

    def refresh(self):
        super().refresh()
        ready = bool(self.outputs)
        for track in self.tracks:
            if not self.split_view():
                track.fill, track.peaks = 0.0, self.source
            track.show_ready(ready)
        if not self.split_view():
            self.hush()
            self.spread(0.0)
        if not self.work.running and not self.outputs:  # прервали, не вышло или начали заново
            self.scene.end()
        if ready and not self.work.running:  # готовое открывают значками на дорожках
            self.go_btn.hide()
            self.mode.hide()
        if self.loaded():
            self.arrange()

    def show_share(self):
        self.share.hide()  # «На телефон» есть у каждой дорожки

    def arrange(self):
        super().arrange()
        if not hasattr(self, "tracks"):
            return
        w, bottom = self.width(), self.height() - BOTTOM - 56
        self.another.move(w - SIDE - self.another.width() + 6, TOP + 23 - self.another.height() // 2)
        right = w - SIDE
        done = bool(self.outputs) and not self.work.running
        if not done:
            wide = max(min(w - 2 * SIDE - 400, 270), 190)
            self.go_btn.setGeometry(right - wide, bottom, wide, 56)
            right -= wide + 12
        for item in (self.dest, self.kind, *(() if done else (self.mode,))):
            right -= item.width()
            item.move(right, bottom + (56 - item.height()) // 2)
            right -= 10
        top = TOP + 60
        self.layout_body(QRectF(SIDE, top, w - 2 * SIDE, max(bottom - 12 - top, 40)).toRect())

    def spread(self, to):
        if abs(self.apart - to) < .001:
            return
        halt(self.anim)

        def step(v):
            self.apart = v
            self.arrange()

        self.anim = animate(self, self.apart, to, 520, step, QEasingCurve(QEasingCurve.OutBack))

    def layout_body(self, area):
        """Пока не разделили, лежит одна дорожка; потом она расходится на две."""
        high = min((area.height() - 12) // 2, 200)
        gap = (high + 12) / 2 * self.apart
        middle = area.y() + (area.height() - high) / 2
        for number, track in enumerate(self.tracks):
            side = 1 if number else -1
            track.setGeometry(area.x(), round(middle + side * gap), area.width(), high)
        first, second = self.tracks
        first.title, first.note = (("Минус", "музыка без голоса") if self.apart > .5 else
                                   ("Дорожка", "сейчас здесь всё вместе"))
        second.setVisible(self.loaded() and self.apart > .02)
        first.raise_()
        if self.apart > .5:
            second.raise_()
        first.update()
        self.scene.setGeometry(0, TOP, self.width(), self.height() - TOP)
        self.scene.raise_()
        self.back_btn.raise_()
        if self.consent.isVisible():
            self.consent.raise_()

    # --- прослушивание ---
    def play(self, number, share):
        self.hush()
        if not self.outputs:
            return
        if not self.player.available():
            self.box.say("На этом компьютере нечем проиграть звук")
            return
        if not self.temp:
            self.temp = tempfile.TemporaryDirectory(prefix="lovi-voice-")
        start = share * self.info["duration"]
        target = os.path.join(self.temp.name, "listen.wav")
        try:
            toolwork.preview(self.outputs[number], start, self.info["duration"], target)
        except (toolwork.Failed, OSError) as problem:
            self.box.say(str(problem).capitalize())
            return
        self.player.play(target)
        self.playing, self.began, self.offset = number, time.monotonic(), start
        self.tracks[number].head = share
        self.tracks[number].show_playing(True)
        self.tracks[number].setFocus()
        self.clock.start(60)

    def tick(self):
        if self.playing is None:
            return self.clock.stop()
        share = (self.offset + time.monotonic() - self.began) / self.info["duration"]
        if share >= 1:  # доиграли: бегунок в начало
            track = self.tracks[self.playing]
            self.hush()
            track.head = None
            return track.update()
        self.tracks[self.playing].head = share
        self.tracks[self.playing].update()

    def hush(self):
        if not hasattr(self, "clock"):   # страницу прячут, пока она ещё собирается
            return
        self.clock.stop()
        if self.playing is not None:
            self.player.stop()
            self.tracks[self.playing].show_playing(False)
            self.playing = None

    def to_trim(self, number):
        self.hush()
        if self.outputs:
            self.box.send([self.outputs[number]], "audio")

    def forget(self):
        self.hush()
        self.visit += 1
        self.path, self.info, self.source = "", None, []
        self.scene.end()
        halt(self.anim)
        self.apart = 0.0
        for track in self.tracks:
            track.peaks, track.fill = [], 0.0

    def hideEvent(self, event):
        self.hush()
        super().hideEvent(event)


PAGES = {"cutout": Cutout, "photo": PhotoEdit,
         "voice": VoiceSplit, "split": Split, "join": Join, "order": Order}


def body(rect):
    """Окно без шапки: снизу скруглённые углы окна. Прямоугольная обрезка срезала нижнюю полосу
    целиком, и в ней на время перехода проглядывала соседняя страница (низ LOVI AI под инструментами)."""
    radius = WINDOW["radius"]
    path = QPainterPath()
    path.addRoundedRect(QRectF(rect.x(), rect.y() + TOP - radius, rect.width(), rect.height() - TOP + radius),
                        radius, radius)
    top = QPainterPath()
    top.addRect(QRectF(rect.x(), rect.y() + TOP, rect.width(), rect.height() - TOP))
    return path.intersected(top)


class Melt(QWidget):
    """Снимок прежнего экрана тает над новым: переход без рывка."""

    def __init__(self, picture, parent):
        super().__init__(parent)
        self.picture, self.t = picture, 0.0
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setGeometry(parent.rect())
        self.show()
        self.raise_()
        # ждём, пока новая страница построится и нарисуется: иначе первые кадры пропадают
        QTimer.singleShot(30, self, self.go)

    def go(self):
        animate(self, 0.0, 1.0, 300, self.step, QEasingCurve(QEasingCurve.InOutCubic),
                self.deleteLater)

    def step(self, value):
        self.t = value
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        p.setOpacity(1 - self.t)
        # шапку и скруглённые углы окна не трогаем: они настоящие
        p.setRenderHint(QPainter.Antialiasing)
        p.setClipPath(body(QRectF(self.rect())))
        p.drawPixmap(0, 0, self.picture)


class Ghost(QWidget):
    """Снимок экрана, из которого уходят: тает и уезжает вправо."""

    def __init__(self, picture, parent):
        super().__init__(parent)
        self.picture, self.t = picture, 0.0
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setGeometry(parent.rect())
        self.show()
        self.raise_()
        self.anim = animate(self, 0.0, 1.0, 380, self.step, QEasingCurve(QEasingCurve.OutCubic),
                            self.drop)

    def step(self, value):
        self.t = value
        self.update()

    def drop(self):
        if not self.isHidden():
            self.hide()
            box = self.parentWidget()
            if getattr(box, "ghost", None) is self:
                box.ghost = None
            self.deleteLater()

    def paintEvent(self, _):
        p = painter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setOpacity(max(1 - self.t * 1.15, 0))
        scale = 1 - .05 * self.t
        p.translate(self.width() / 2 + 90 * self.t, self.height() / 2)
        p.scale(scale, scale)
        corner = QPointF(-self.width() / 2, -self.height() / 2)
        # верхнюю строку и скруглённые углы окна из снимка не берём
        p.setRenderHint(QPainter.Antialiasing)
        p.setClipPath(body(QRectF(corner.x(), corner.y(), self.width(), self.height())))
        p.drawPixmap(corner, self.picture)


# большие инструменты живут в своих модулях и подгружаются при первом открытии
FULL = {"qr": ("qrscreen", "QrScreen"), "audio": ("soundlab.page", "SoundLab"), "video": ("videotrim", "VideoTrim"), "lphoto": ("photohub", "PhotoHub"),
        "analysis": ("analysis.page", "AnalysisPage"),
        "upscale": ("upscale", "UpscalePage"),
        "vector": ("vectorpage", "VectorPage"),
        "eraser": ("eraser", "EraserPage"), "record": ("screenrec.page", "RecordPage"),
        "llm": ("llm.page", "LlmPage"), "touchpad": ("touchpad.page", "TouchPadPage"),
        "webcam": ("phonecam.page", "PhoneCamPage"),
        "disk": ("analyzer.page", "AnalyzerPage"), "timer": ("timer.page", "TimerPage"), "hotkey": ("hotkey.page", "HotKeyPage"), "qwerty": ("hotkey.qwerty", "QwertyPage"), "clicker": ("clicker.page", "ClickerPage"), "visor": ("visor.page", "VisorPage"), "locker": ("locker.page", "LockerPage"), "widget": ("widget.page", "WidgetPage"), "chat": ("chat.page", "ChatPage"), "dock": ("dock.page", "DockPage"), "scanner": ("scan.page", "ScanPage"), "metro": ("metro.page", "MetroPage"), "tuner": ("tuner.page", "TunerPage"),
        "dictate": ("dictate.page", "DictatePage"),
        "notes": ("notation.page", "NotesPage"),
        "viewpdf": ("office.pdfpage", "PdfPage"),
        "viewplayer": ("viewers.inside", "PlayerPage"), "viewcdr": ("viewers.inside", "CdrPage"), "viewarchive": ("viewers.inside", "ArchivePage"),
        "viewtorrent": ("viewers.inside", "TorrentPage"), "lookphoto": ("viewers.inside", "PhotoPage"),
        "editor": ("editor.page", "CutPage")}
ANNOUNCED = ()  # карточки-анонсы: инструмента ещё нет
HIDDEN = ("eraser",) + (("dock",) if sys.platform == "darwin" else ())  # режимы внутри других инструментов, не на витрине; у Mac свой Dock


def full_page(key):
    module, name = FULL[key]
    return getattr(importlib.import_module("." + module, __package__), name)


# --- витрина ------------------------------------------------------------------------
class Toolbox(QWidget):
    busy = Signal()
    moved = Signal()  # открыли инструмент или вернулись на витрину

    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.ghost = None
        self.curtain = None     # занавес: инструмент собирается под снимком прежнего экрана
        self.sleepy = None      # заставка, пока инструмент просыпается
        self.pages, self.page = {}, None
        self.awoken, self.priced = set(), set()     # кого уже открывали: второй раз заставка не нужна; кому измерили цену
        self.sight = "root"  # что сейчас разложено: разделы, инструменты раздела или подборка. Заголовок рисуем только по раскладке
        self.waiting = []  # файлы брошены на витрину: ждём, какой инструмент выбрать
        self.message = ""
        self.setAccessibleName("Инструменты")
        self.setFocusPolicy(Qt.ClickFocus)
        self.cards = []
        for key, name, note in (*SECTIONS, *(t[:3] for t in TOOLS), *EXTRA):
            if key in INSIDE_PHOTO:
                continue
            card = Row(key, name, note, self, soon=key in SOON)
            card.set_fresh(key in FRESH and key not in self.met())
            card.clicked.connect(lambda _=False, key=key: self.press_card(key))
            card.pin_asked.connect(lambda card=card: self.pins.toggle(card))
            card.carried.connect(lambda at, card=card: self.pins.carry(card, at))
            card.let_go.connect(lambda at, card=card: self.pins.drop(card, at))
            card.menu_asked.connect(lambda at, card=card: self.pins.menu(card, at))
            self.cards.append(card)
        self.tiles = []  # пять папок; инструменты открываются внутри них
        for key, name, _note, _icon, inside in CATEGORIES:
            tile = Folder(key, name, len(inside), self)
            tile.clicked.connect(lambda _=False, key=key: self.enter(key))
            self.tiles.append(tile)
        self.crumbs = []
        for key, name, *_ in CATEGORIES:
            crumb = QPushButton(name, self)
            crumb.key = key
            crumb.setCursor(Qt.PointingHandCursor)
            crumb.setFocusPolicy(Qt.TabFocus)
            crumb.clicked.connect(lambda _=False, key=key: self.enter(key))
            self.crumbs.append(crumb)
        # зимний снег на витрине: над плитками, но под полем поиска; открытый инструмент его закрывает
        self.snow = snow.Snowfall(self, on=lambda: not self.page and self.picking is None and not (getattr(self, "frost", None) and self.frost.showing()))
        self.pins = pindock.Pins(self)
        # «Иней»: лишнее убирают с витрины; режимы внутри «Photo» и спрятанное системой в нём не показываем
        self.frost = frost.Frost(self, [(name, [k for k in inside if k not in HIDDEN and k not in INSIDE_PHOTO])
                                        for _key, name, _note, _icon, inside in CATEGORIES])
        self.drop_line = DropLine(self)
        self.light = LightPass(self)
        self.group = None  # открытая категория
        self.pin_sheet = PinSheet(self, {card.key: card.name for card in self.cards},
                                  self.pick_pin)
        self.pin_drop = None
        self.offer = []    # что можно сделать с брошенным файлом
        self.up = HomeBack()
        self.up.clicked.connect(lambda _=False: self.home())
        self.up.setAccessibleName("Назад к категориям")
        self.up.setParent(self)
        self.up.hide()
        self.ask = Ask(self, self.attach, self.speak, self.search_go)
        self.ask.set_mode("find")
        self.search = self.ask.input  # то же поле ищет инструмент
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.searched)
        self.search.returnPressed.connect(self.search_go)
        self.picking = None  # пока выбирают нижние три: список ключей по местам
        self.quiet = QTimer(self)
        self.quiet.setSingleShot(True)
        self.quiet.timeout.connect(lambda: self.say(""))
        self.hide()

    # --- переходы ---
    def open_mode(self, key, *args):
        """Режим внутри инструмента (не на витрине): открыть поверх."""
        page = self.screen(key)
        page.start(*args)
        self.open(key)

    def screen(self, key):
        if key not in self.pages:
            self.pages[key] = (PAGES.get(key) or full_page(key))(self)
        return self.pages[key]

    def deep(self):
        """Есть куда вернуться: открыт инструмент, категория, выбор для файла или режим «Иней»."""
        return bool(self.page or self.waiting or self.group or self.frost.showing())

    # --- поиск ---
    def query(self):
        return " ".join(self.search.text().lower().replace("ё", "е").split())

    def found(self):
        """Карточки под запрос: все слова должны встретиться в названии, подсказке или тегах."""
        words = self.query().split()
        hits = []
        for card in self.cards:
            name = card.name.lower().replace("ё", "е")
            text = f"{name} {card.note} {WORDS.get(card.key, '')}".lower().replace("ё", "е")
            if all(word in text for word in words):
                hits.append((0 if name.startswith(words[0]) else 1 if words[0] in name else 2,
                             len(hits), card))
        return [card for *_, card in sorted(hits)][:8]

    def searched(self):
        self.arrange()
        self.update()

    def search_go(self):
        """Название инструмента открывает его, всё остальное уходит помощнику."""
        text = self.search.text().strip()
        words = self.query().split()
        if words:
            for card in self.found():
                name = card.name.lower().replace("ё", "е")
                if all(word in name for word in words):
                    if card.key in SOON:   # в разработке: не открываем и в чат не отправляем
                        return
                    self.search.clear()
                    return self.press_card(card.key)
        self.to_chat(text)

    def to_chat(self, text=""):
        files, self.waiting = list(self.waiting), []
        self.open("llm", start=True)
        page = self.page
        if files:
            page.add(files)
        if text:
            page.input.setPlainText(text)
            if self.ai_ready():   # без модели ждём: просьба остаётся в поле, скачать — под сферой
                page.send()
        return page

    def attach(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Выбрать файлы")
        if paths:
            self.take(paths)

    def speak(self):
        self.to_chat().listen()

    def ai_ready(self):
        page = self.pages.get("llm")
        if page:
            return bool(page.ready_models())
        try:
            from .llm import catalog, shelf, store
            models = getattr(self, "ai_store", None)
            if models is None:
                models = self.ai_store = store.Store(self.host.settings.get("llm_folder") or None)
                catalog.overlay(shelf.read(models.folder)["list"])
            if any(models.path(m["key"]) for m in catalog.models()):
                return True
        except Exception:
            return True   # не смогли проверить — не мешаем обычному полю
        return False

    def keyPressEvent(self, event):
        text = event.text()
        if (not self.page and self.picking is None and not self.frost.showing() and text.strip() and text.isprintable()
                and not event.modifiers() & (Qt.ControlModifier | Qt.MetaModifier)):
            self.search.setFocus()  # просто начни печатать
            self.search.insert(text)
            return
        super().keyPressEvent(event)

    def enter(self, key):
        was = self.group
        if key == was and not self.waiting and not self.query():
            return
        sideways = bool(was) and self.isVisible() and not (self.page or self.waiting or self.query() or reduced_motion())
        self.light.finish()
        self.pins.halt()
        if key == "audio" and os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            from .notation import warm
            warm.start()        # заглянули к звуку — нотный движок просыпается заранее
        old = shots(self.shown()) if sideways else []
        self.group = key
        self.arrange()
        if old:      # соседняя категория: плитки стоят, по ним проходит свет
            names = [c[0] for c in CATEGORIES]
            self.light.run(old, self.shown(), 1 if names.index(key) > names.index(was) else -1)
        else:
            self.rise()
        self.setFocus()
        self.update()

    def home(self):
        """На самый верх: к пяти категориям."""
        inside, self.group = self.group, None
        self.back()
        if inside:
            self.rise()

    def showing(self):
        """Видна сама витрина, а не инструмент поверх неё."""
        return not self.page and self.picking is None

    def shown(self):
        """Что сейчас лежит на витрине."""
        if self.page:
            return []
        if self.picking is not None:
            return []  # вместо карточек — шторка над капсулой
        if self.query():
            return self.found()
        by_key = {card.key: card for card in self.cards}
        if self.waiting:
            return [by_key[k] for k in self.offer if k in by_key]
        if self.group:
            inside = next(c[4] for c in CATEGORIES if c[0] == self.group)
            away = set(self.frost.keys())
            return [by_key[k] for k in inside if k not in away]
        return list(self.tiles)

    def press_card(self, key):
        if key in SOON:   # «В разработке»: карточка неактивна, нажатие ничего не запускает
            return
        if self.picking is not None:
            return self.pick_pin(key)
        if key in KEYS:
            self.host.open_target(key)
        elif key == "bridge":
            self.host.open_radar()
        elif key in ANNOUNCED:   # инструмент ещё в работе: открывать нечего
            self.say("«Нотный редактор» ещё в работе: скоро появится здесь")
        else:
            self.open(key)

    # --- три своих пункта внизу ---
    def pin_mode(self, on):
        if on == (self.picking is not None):
            return
        self.land()
        if on:
            self.waiting = []
            self.picking = list(self.host.pins())
            self.message = PIN_HINT
            self.pin_sheet.show_group(0)
        else:
            spare = [k for k in (*KEYS, *(t[0] for t in TOOLS)) if k not in self.picking]
            self.host.set_pins((self.picking + spare)[:3])
            self.picking, self.message = None, ""
            self.host.island.set_slots(self.host.pins())
            self.host.mark_island()
        self.host.island.set_editing(on)
        self.show_pins()

    def pick_pin(self, key, row=None):
        if self.picking is None:
            return
        self.land()
        added = False
        if key in self.picking:
            self.picking.remove(key)
            self.message = "Место свободно: нажми на то, что поставить"
        elif len(self.picking) < 3:
            self.picking.append(key)
            added = True
            self.message = PIN_HINT
        else:
            self.message = PIN_FULL
            return self.show_pins()
        if len(self.picking) == 3:
            self.host.set_pins(self.picking)
        self.host.island.set_slots((self.picking + ["", "", ""])[:3])
        self.show_pins()
        if added and row is not None and row.isVisible():
            self.fly(key, row, len(self.picking) - 1)

    def fly(self, key, row, place):
        """Капля из списка в капсулу; место в капсуле заполнится, когда она долетит."""
        island, host = self.host.island, self.host
        start = QRectF(QRect(row.mapTo(host, row.rect().topLeft()), row.size()))
        goal = island.item_rect(place).translated(QPointF(island.pos()))
        island.waiting = place
        island.update()

        def landed():
            self.pin_drop, island.waiting = None, -1
            island.press.snap(1)
            island.press.to = 0.0
            island.run()

        self.pin_drop = PinDrop(host, key, start, goal, landed)

    def land(self):
        """Прошлую каплю не ждём: сразу на место."""
        if self.pin_drop:
            self.pin_drop.finish()

    def reorder_pins(self, keys):
        """Свои три перетащили местами прямо в капсуле."""
        if self.picking is None:
            return
        self.picking = [key for key in keys if key]
        if len(self.picking) == 3:
            self.host.set_pins(self.picking)
        self.message = PIN_HINT
        self.show_pins()

    def show_pins(self):
        if self.picking is None:
            self.pin_sheet.hide()
        else:
            self.pin_sheet.set_state(self.picking, self.message)
        self.arrange()
        self.update()

    def open(self, key, start=False):
        mode = None
        if key == "viewphoto":  # «Photo» на витрине — страница с режимами; окно-просмотрщик остаётся для файлов из системы
            key = "lphoto"
        elif key in INSIDE_PHOTO:  # правки, увеличение и фон — режимы одного инструмента
            key, mode = "lphoto", key
        self.frost.close(show=False)
        self.pin_mode(False)
        self.search.clear()
        if key in PDF_OLD:   # бывшие PDF-инструменты ведут в PDF (пока плашка «В разработке»)
            key = "viewpdf"
        if key in SOON:   # Cut в разработке: ничего не открываем
            return
        if key == "llm":   # разговор — своя страница, соседняя вкладка
            return self.open_chat(start)
        if key == "notes":
            from .notation import warm
            if not warm.ready():        # движок ещё читается с диска: окно живое, играет заставка
                if self.sleepy is None:
                    self.sleepy = warm.Waiting(self, lambda: self.awake(key, start))
                return
        elif key not in self.pages and (not warmup.ready(key) or self.costs().get(key, 0) > SLOW) and os.environ.get("QT_QPA_PLATFORM") != "offscreen" and key not in self.awoken:
            if self.sleepy is None:     # модуль ещё не прочитан: рой складывается в значок инструмента
                name = next((card.name for card in self.cards if card.key in (key, mode)), "")
                self.sleepy = warmup.Waking(self, key, name, lambda: self.awake(mode or key, start))
            return
        if self.curtain is not None:
            self.curtain.finish()
        cover = Curtain.over(self) if self.page is None or self.page is not self.pages.get(key) else None
        self.curtain = cover
        page = self.screen(key)
        if hasattr(page, "came"):
            page.came = None        # открыли с витрины: «Назад» ведёт на витрину
        if mode:
            page.open_mode(mode)
        if start:  # стартовый экран: список моделей сам не выскакивает
            page.quiet = True
        if self.page is page and not self.waiting:
            if cover is not None:
                cover.finish()
            return
        self.curtain = None                 # свой «назад» занавес не трогает
        if self.page and self.page is not page:
            self.back(False)
        self.curtain = cover
        self.drop_ghost()
        files = [p for p in self.waiting if suits(key, p)]
        self.waiting = []
        self.page = page
        self.pins.visited(key)
        self.meet(key)
        if self.group and key not in next(c[4] for c in CATEGORIES if c[0] == self.group):
            self.group = None
        self.arrange()
        page.setGeometry(self.rect())
        page.show()
        page.refresh()
        page.setFocus()  # иначе фокус уходит на остров и обводит его рамкой
        if cover is None:
            self.slide(page, 36)
        if files:
            page.add(files)
        self.update()
        self.moved.emit()
        if cover is not None:
            cover.go(page, lambda cost: self.opened(key, page, cost))

    def met(self):
        """Какие новинки уже открывали: им «NEW» больше не нужна."""
        kept = self.host.settings.get("met")
        return kept if isinstance(kept, list) else []

    def meet(self, key):
        if key in FRESH and key not in self.met():
            self.host.settings["met"] = [*self.met(), key]
            appstore.save_settings(self.host.settings)
            for card in self.cards:
                if card.key == key:
                    card.set_fresh(False)

    def costs(self):
        """Сколько собирался каждый инструмент на этом компьютере, мс."""
        kept = self.host.settings.get("open_cost")
        return kept if isinstance(kept, dict) else {}

    def opened(self, key, page, cost):
        """Инструмент встал на место. Тяжёлым в следующий раз поможет заставка."""
        self.awoken.add(key)
        if key not in self.priced:
            self.priced.add(key)
            was = self.costs().get(key, 0)
            if abs(was - cost) > 60:
                self.host.settings["open_cost"] = {**self.costs(), key: round(cost)}
                appstore.save_settings(self.host.settings)
        if hasattr(page, "settled"):
            page.settled()

    def show_viewer(self, key):
        """Открыть просмотрщик страницей и запомнить, откуда пришли: «Назад» вернёт туда."""
        host = self.host
        page = self.screen(key)             # сразу, без заставки: следом страница получит файл
        inside = getattr(host, "section", TOOLS_AT) == TOOLS_AT
        before = (self.page.key if self.page else None) if inside else host.section
        if self.page is not page or not inside:
            host.open_target(key) if hasattr(host, "open_target") else self.open(key)
            if hasattr(page, "came"):
                page.came = before
        return page

    def awake(self, key, start):
        self.awoken.add("lphoto" if key in INSIDE_PHOTO else key)
        veil, self.sleepy = self.sleepy, None
        self.open(key, start)
        if veil is not None:
            veil.hide()
            veil.deleteLater()

    def open_chat(self, start=False):
        """LOVI AI — своя страница рядом с инструментами: переключатель в шапке."""
        self.frost.close(show=False)
        window, before = self.window(), None
        if self.isVisible() and window is not self:
            before = window.grab(QRect(self.mapTo(window, QPoint(0, 0)), self.size()))
        page = self.screen("llm")
        page.quiet = page.quiet or start   # список моделей сам не выскакивает
        if self.page is page and not self.waiting:
            return page
        files = [p for p in self.waiting if suits("llm", p)]
        if self.page and self.page is not page:
            self.back(False)
        self.drop_ghost()
        self.waiting = []
        self.group = None  # разговор — соседняя вкладка: открытая категория к нему не относится
        self.page = page
        page.as_tab()
        self.arrange()
        page.setGeometry(self.rect())
        page.show()
        page.raise_()
        page.refresh()
        page.input.setFocus()
        page.move(0, 0)
        if before is not None:
            Melt(before, self)
        if files:
            page.add(files)
        self.update()
        self.moved.emit()
        return page

    def back(self, smooth=True):
        """Назад на витрину: экран инструмента тает и отъезжает, карточки всплывают."""
        if smooth and getattr(self.page, "came", None) is not None and self.page.leave():
            return
        if self.curtain is not None:
            self.curtain.finish()
        self.frost.close(show=False)
        self.search.clear()
        self.drop_ghost()
        leaving = bool(self.page)
        picture = self.grab() if leaving and smooth and self.isVisible() else None
        if self.page:
            self.page.hide()
            self.page = None
        self.waiting, self.message = [], ""
        self.arrange()
        self.setFocus()
        self.update()
        if picture:
            self.rise()
            self.ghost = Ghost(picture, self)
        if leaving:
            self.moved.emit()

    def drop_ghost(self):
        if self.ghost:
            self.ghost.drop()

    def rise(self):
        """Карточки всплывают по очереди."""
        for i, card in enumerate(self.shown()):
            self.lift(card, 34 + i * 9, 440 + i * 30)

    def lift(self, card, far, time_):
        """Подъём к своему месту. Место берём на каждом кадре: после большого инструмента окно
        сжимается уже во время анимации, и по старым координатам карточки уезжали вбок."""
        def step(v):
            card.move(card.home.x(), card.home.y() + int(v))

        step(far)
        animate(card, float(far), 0.0, time_, step)

    def slide(self, item, far):
        animate(item, float(far), 0.0, 320, lambda v: item.move(int(v), 0))

    def fits(self, paths):
        """Что из файлов берёт открытый инструмент."""
        if not self.page:
            return []
        if self.page.key in ("llm", "disk"):  # ИИ сам скажет, что не текст
            return list(paths)
        return [p for p in paths if suits(self.page.key, p)]

    def take(self, paths):
        """Файлы бросили в раздел или выбрали в окне."""
        paths = [p for p in paths if os.path.isfile(p)]
        if self.page:
            fit = self.fits(paths)
            if fit:
                if not self.page.work.running or self.page.key == "llm":
                    getattr(self.page, "dropped", self.page.add)(fit)      # чат сначала покажет превью
                else:
                    self.say("Дождись, пока закончу")
                return
        self.pin_mode(False)
        keys = [t[0] for t in TOOLS if t[0] not in (*SOON, *HIDDEN, *INSIDE_PHOTO) and any(suits(t[0], p) for p in paths)]
        if not keys:
            self.say("Эти файлы мне не подходят: нужны фото, видео, звук или PDF")
            return
        pdfs = sum(suits("viewpdf", p) for p in paths)
        if pdfs > 1:
            keys = ["viewpdf"]
        keys = [k for k in keys if not self.frost.hidden(k)] or keys   # убранное не предлагаем, если есть чем открыть
        self.back(len(keys) > 1)
        self.waiting = paths
        if len(keys) == 1:
            self.open(keys[0])
            return
        self.offer = keys
        self.arrange()
        self.rise()
        self.message = "Что сделать с этим файлом?"
        self.update()

    def send(self, paths, where):
        """Тот же файл в другом разделе: инструмент, конвертер или компрессор."""
        paths = [p for p in paths if os.path.isfile(p)]
        if not paths:
            self.say("Файл перемещён или удалён")
        elif where == "phone":
            self.host.to_phone(paths)
        elif where in ("convert", "compress"):
            self.host.take_files(CONVERTER if where == "convert" else COMPRESSOR, paths)
        elif self.screen(where).work.running:
            self.say("Там ещё идёт работа, дождись конца")
        else:
            self.screen(where).clear()
            self.back(False)
            self.open(where)
            self.page.add(paths)

    def say(self, text):
        self.message = text
        if text:
            if self.page:
                self.host.notice(text)
                self.toast(text)
            else:
                self.quiet.start(5000)
        self.update()

    def toast(self, text):
        """Сообщение поверх открытого инструмента: строка главного окна под ним не видна."""
        page = self.page
        note = getattr(page, "toast_label", None)
        if note is None:
            note = page.toast_label = QLabel(page)
            note.setWordWrap(True)
            note.setAlignment(Qt.AlignCenter)
            note.setAttribute(Qt.WA_TransparentForMouseEvents)
            note.timer = QTimer(note)
            note.timer.setSingleShot(True)
            note.timer.timeout.connect(note.hide)
        note.setStyleSheet(f"background: {T['fg']}; color: {T['bg']}; border-radius: 16px; "
                           "padding: 9px 18px; font-size: 13px; font-weight: 700;")
        note.setText(text)
        note.ensurePolished()
        wide = min(520, page.width() - 80, note.fontMetrics().horizontalAdvance(text) + 48)    # по размеру слов
        note.setFixedWidth(wide)
        note.adjustSize()
        spot = getattr(page, "toast_spot", lambda: None)() or QPoint(page.width() // 2, 112)
        note.move(max(12, min(page.width() - wide - 12, spot.x() - wide // 2)), spot.y())
        note.show()
        note.raise_()
        note.timer.start(5000)

    # --- работа ---
    def working(self):
        return [p for p in self.pages.values() if p.work.running]

    def status(self):
        parts = [p.work.share for p in self.working()]
        return parts

    def escape(self):
        """Esc внутри раздела: сначала закрывает кисть, потом сам инструмент."""
        if self.frost.showing():
            return self.frost.close()
        if not self.page and self.search.text():
            self.search.clear()
            return self.setFocus()
        if self.picking is not None:
            return self.pin_mode(False)
        if not self.page and not self.waiting and self.group:
            return self.home()
        if self.page and getattr(self.page, "escape", None) and self.page.escape():
            return
        self.back()

    def cancel(self):
        for page in self.working():
            page.work.cancel()

    def shutdown(self):
        """Программу закрывают: прервать и дать убрать черновики."""
        working = self.working()
        self.cancel()
        for page in working:
            if page.work.thread:
                page.work.thread.join(3)
        for page in self.pages.values():
            if hasattr(page, "shutdown"):
                page.shutdown()

    # --- вид ---
    def tint(self, crumb):
        style = (
            f"QPushButton {{ background: transparent; border: none; color: {T['fg' if crumb.key == self.group else 'mu']}; "
            "font-size: 13px; font-weight: 700; padding: 4px 0; min-height: 0; }")
        if crumb.styleSheet() != style:   # разбор стиля дорог, а при растягивании он тот же
            crumb.setStyleSheet(style)

    def retheme(self):
        """Тема сменилась уже после раскладки (закрыли инструмент со своей темой): перекрасить вкладки."""
        for crumb in self.crumbs:
            self.tint(crumb)

    def arrange(self):
        self.light.finish()   # раскладка меняется: недосмотренный «Свет» уступает
        items = self.shown()
        away = set(self.frost.keys())
        for card in self.cards:
            card.set_frozen(card.key in away)   # в поиске убранное видно с пометкой
        for card in (*self.cards, *self.tiles):
            card.setVisible(card in items)
        for tile, (_key, name, _note, _icon, inside) in zip(self.tiles, CATEGORIES):
            tile.setToolTip(f"{name}: {len([k for k in inside if k not in away])}")
        showcase = not self.page and self.picking is None
        root = showcase and not (self.group or self.waiting or self.query())
        inside = showcase and bool(self.group) and not (self.waiting or self.query())
        self.sight = "root" if root else "inside" if inside else "offer"
        self.up.setVisible(showcase and bool(self.group or self.waiting))
        self.up.setGeometry()
        if self.picking is not None and not self.page:
            self.pin_sheet.open(self.rect())
            self.pin_sheet.raise_()
        else:
            self.pin_sheet.hide()
        wide, high = self.width(), self.height()
        self.ask.setVisible(showcase)
        column = min(460, wide - 2 * SIDE)
        self.ask.setGeometry((wide - column) // 2, high - 82, column, 52)
        self.ask.paint_style()
        self.pins.place()
        self.frost.place(showcase and not (self.waiting or self.query()))
        top = self.root_top()
        x = (wide - sum(c.fontMetrics().horizontalAdvance(c.text()) + 26 for c in self.crumbs)) // 2
        for crumb in self.crumbs:
            crumb.setVisible(inside)
            on = crumb.key == self.group
            self.tint(crumb)
            width = crumb.fontMetrics().horizontalAdvance(crumb.text()) + 6
            crumb.setGeometry(x, TOP + 12, width, 28)
            if on and inside:
                self.drop_line.go(x + width / 2, TOP + 41)
            x += width + 20
        if not inside:
            self.drop_line.hide()
        if not items:
            return
        if root:
            gap = 20 if wide >= 780 else 10
            each = min(126, (wide - 2 * SIDE - gap * (len(items) - 1)) // len(items))
            left = (wide - each * len(items) - gap * (len(items) - 1)) // 2
            for i, card in enumerate(items):
                card.setGeometry(left + i * (each + gap), top + 86, each, 170)
                card.home = card.pos()
            return
        across = 4 if len(items) > 12 and wide >= 1000 else min(3, len(items))
        # много инструментов в низком окне: строки встают плотнее, чтобы не лечь на полку и поле поиска
        floor = (self.pins.dock.y() if self.pins.dock.spots else self.ask.y()) - 12
        lines = -(-len(items) // across)
        step = max(54 if lines > 5 else 58, min(76, (floor - 150) // lines))
        each = min((wide - 2 * SIDE - 10 * (across - 1)) // across, 262)
        for i, card in enumerate(items):
            line = i // across
            here = min(len(items) - line * across, across) if len(items) < 3 else across
            left = (wide - here * each - 10 * (here - 1)) // 2
            card.setGeometry(left + (i % across) * (each + 10), 150 + line * step, each, step - 10)
            card.home = card.pos()

    def root_top(self):
        """Верх блока «заголовок — папки», по центру между шапкой и полем поиска."""
        return TOP + max(0, (self.height() - TOP - 96 - 256 - round((pindock.HIGH + pindock.GAP) * self.shelf)) // 2)

    shelf, shelf_anim = 0.0, None            # сколько места отдано полке: 0 — пустая, 1 — с инструментами

    def make_room(self, smooth):
        """Полка опустела или появилась: заголовок с папками плавно встаёт на новое место вместе со своими надписями."""
        goal = float(bool(self.pins.dock.spots))
        halt(self.shelf_anim)
        self.shelf_anim = None
        if self.shelf == goal:
            return

        def step(v):
            self.shelf = v
            top = self.root_top()
            for card in self.shown() if root else ():
                if card.home is not None:
                    card.home = QPoint(card.home.x(), top + 86)
                    card.move(card.home)
            self.update()                    # заголовок и подсказку рисует сама витрина: без этого от них остаются обрывки
        root = getattr(self, "sight", "") == "root" and not self.page
        if smooth and root and self.isVisible() and not reduced_motion():
            self.shelf_anim = animate(self, self.shelf, goal, 320, step, QEasingCurve.InOutCubic)
        else:
            step(goal)

    def hideEvent(self, event):
        self.land()
        self.frost.close(show=False)
        self.pins.halt()
        self.pin_mode(False)
        super().hideEvent(event)

    def resizeEvent(self, _):
        if self.page is None:   # под открытой страницей витрины не видно
            self.arrange()
        if self.sleepy is not None:
            self.sleepy.setGeometry(self.rect())
        if self.curtain is not None:            # окно растёт под занавесом: страница уже стоит в полный размер и ждёт
            return self.curtain.setGeometry(self.rect())
        for page in self.pages.values():
            page.setGeometry(self.rect())

    def showEvent(self, _):
        if not self.page:
            self.arrange()
            for i, card in enumerate(self.shown()):  # карточки всплывают по очереди
                self.lift(card, 40 + i * 12, 520 + i * 40)

    def paintEvent(self, _):
        p = painter(self)
        radius = corner(self)
        p.fillPath(window_shape(self.rect(), radius), QColor(T["bg"]))
        if self.page:
            return
        if self.picking is not None:  # за шторкой — только тени карточек
            p.setPen(Qt.NoPen)
            p.setBrush(blend(T["bg"], T["card"], .55))
            wide = min((self.width() - 2 * SIDE - 32) / 3, 270)
            left = (self.width() - 3 * wide - 32) / 2
            for i in range(6):
                p.drawRoundedRect(QRectF(left + (i % 3) * (wide + 16), 150 + (i // 3) * 134,
                                         wide, 118), 28, 28)
            return
        if self.sight == "inside":
            if not self.shown():
                p.setFont(font(13, False))
                p.setPen(QColor(T["mu"]))
                p.drawText(QRectF(0, 190, self.width(), 22), Qt.AlignCenter,
                           "Здесь всё под инеем. Глазик справа вернёт")
            if self.message:
                p.setFont(font(13, False))
                p.setPen(QColor(T["ac"]))
                p.drawText(QRectF(0, 112, self.width(), 22), Qt.AlignCenter, self.message)
            return
        root = self.sight == "root"
        top = self.root_top() + 6 if root else 72
        title = ("Что сделаем?" if root else "Что сделать с файлом?" if self.waiting
                 else "Нашлось" if self.found() else "Спросим LOVI AI")
        feast = snow.festive() if root and not self.waiting else ""
        title = holidays.greeting(feast) or title
        p.setFont(heading(26))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(0, top, self.width(), 38), Qt.AlignCenter, title)
        p.setFont(font(13, False))
        p.setPen(QColor(T["ac" if self.message else "mu"]))
        hint = self.message
        if not hint and self.query():
            hint = "Enter открывает первое" if self.found() else "Нажми Enter, и он займётся"
        elif not hint and root:
            hint = holidays.subtitle(feast) or "Выбери раздел или найди инструмент по названию"
        p.drawText(QRectF(0, top + 40, self.width(), 22), Qt.AlignCenter, hint)
