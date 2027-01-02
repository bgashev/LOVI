"""LOVI 2.0: капля, поле для ссылки и окно действий."""
import html
import math
import os
import random
import subprocess
import sys
import tempfile
import threading
import time
from collections import deque
from pathlib import Path
from urllib.parse import urlparse

from PySide6.QtCore import QCoreApplication, QEasingCurve, QObject, QPoint, QPointF, QRect, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (QColor, QDesktopServices, QFont, QIcon, QImage, QKeySequence, QPainter, QPalette,
                           QPainterPath, QPen, QPixmap, QRegion, QShortcut)
from PySide6.QtWidgets import (QLabel, QApplication, QFileDialog, QGraphicsOpacityEffect, QStackedWidget, QHBoxLayout, QLineEdit, QScrollArea, QVBoxLayout, QWidget, QSystemTrayIcon, QMenu, QPushButton)

from . import fileicons
from . import (__version__, accent, alone, appupdate, background, comeback, components, cookiejar, engine, prober, quiet, store,
               trayicon, tips, upkeep, viewers)
from . import caught, holidays, movemodels, pace, snow, warmup
from .llm import greeting
from . import legal, scale, terms
from .brand import NAME, Caption, icon_pixmap
from .bridgepage import BridgePage, PhoneButton
from .catcher import Catcher
from .caughtcard import CaughtCard
from .freshcard import VersionCard
from . import healer as healing
from . import clip, compress, shellmenu, smart, subs
from .sheet import Sheet
from .showcase import GlassSegmented
from .trim import Trim
from .smart import SmartField, bolt, halt
from .startart import paint_pair
from .startparts import ActionCapsule
from .nod import ArrowButton
from .compressor import Compressor
from .dock import shelf as dockshelf
from .converter import Converter, natural
from .feed import BARS, Feed, save_thumb
from .assemble import Scene, worth
from .peek import Peek
from .after import After
from .portal import Portal
from .shot import ShotCard
from . import stats
from . import dictate
from .lock import core as core_lock
from .lock.guard import Guard
from .lock import prefs as lock_prefs
from .radar import Radar
from .toolparts import DropZone
from .toolbox import SOON, Toolbox
from . import dropclip, dropspot, voiceparts
from .depth import (IconButton, ModeRow, Poster, Stage, WIDE)
from .loader import Capsule, Chips, Choice, Levels
from .headrow import HeadRow
from .devices.strip import Strip
from .frame import Drops, Edge, make_grips, place_grips
from . import typeface
from . import prefs
from .llm import store as llm_store
from . import shadow
from .llm import catalog as llm_catalog, media as llm_media
from .intro import Intro
from .orbit import Orbit
from .playlist import AUDIO, VIDEO, Deck, VideoList, clock, plural, weight
from .drafts import Drafts
from . import taskdock
from .taskdock import TaskDock
from . import switcher
from .llm import ready as llm_ready, swarm
from .island import (COMPRESSOR, CONVERTER, KEYS, LOADER, SHORT, TOOLS, Island, Soon, describe_files)
from .comet import Shine
from .receipt import Receipt
from .logout import LogoutVeil
from .parts import ActButton, Loader, Phrase, Picture, Tiles, Title, font
from . import account
from .account import later as account_later, session as account_session
from .account.api import online as account_online
from .account.gate import PassGate
from .account.face import sheet as id_style
from .account.page import AccountPage
from .loginsheet import LoginPill, LoginSheet
from .rail import GearButton, HomeBack
from .dawn import Dawn
from .updateline import UpdateLine
from .zoom import Zoom
from .widgets import (is_full, FAMILIES, MAC, T, THEMES, WINDOW, Elided, Pill, Segmented, animate, button, label,
                      style, window_shape)
from .viewers import sheet
from . import journal

PHRASES = ["Корми меня ссылками", "Что ловим сегодня?", "Вставляй. Я не осуждаю",
           "Мемы без очереди", "Капля камень точит. И качает", "Ссылка есть? Давай сюда"]


def mix(a, b, t):
    return a + (b - a) * t


def megabytes(value):
    return f"{value / 1048576:.0f} МБ" if value >= 1048576 else "<1 МБ"


def big_size(text):
    """Вес под колбой: крупное число и маленькая единица."""
    small = f"font-size:18px;font-weight:800;color:{T['mu']}"
    if not text.endswith(" МБ"):
        return f"<span style='{small}'>{html.escape(text)}</span>"
    return (f"<span style='font-size:44px;font-weight:800'>{text[:-3]}</span>"
            f"<span style='{small}'>&nbsp;МБ</span>")


def total_size(files):
    return sum(os.path.getsize(f) for f in files if os.path.isfile(f))


START_SIZE = (1180, 780)   # вмещает наименьший размер любого инструмента
HANDOVER = 700  # мс тишины, после которых пачка из Проводника считается полной

SECTION_PHRASES = ("", "Что во что превратим?", "Ужму до нужного размера", "")
SITE_CHIPS = ["YouTube", "Instagram", "TikTok", "VK", "и другие"]
SECTION_CHIPS = (SITE_CHIPS, ["фото", "видео", "звук"], ["PDF", "фото", "видео", "звук"])

AUDIO_RANKS = {"orig": 3, "mp3": 2, "m4a": 2, "flac": 3, "wav": 3}
AUDIO_NOTES = {"orig": "без перекодирования", "mp3": "играет везде", "m4a": "AAC",
               "flac": "без потерь", "wav": "для монтажа"}


def audio_title(quality):
    """«MP3 320», «FLAC», «Оригинал» — для кнопки и списка."""
    name, rate = engine.split_audio(quality)
    tail = "" if rate in ("", "auto") else " " + rate.upper()
    return dict(engine.AUDIO_FORMATS)[name] + tail


def download_kind(quality, playlist, cut):
    if cut:
        return "download.fragment"
    if playlist:
        return "download.playlist"
    for start, kind in (("thumb", "cover"), ("photos", "photo"), ("audio", "audio"),
                        ("mp3", "audio"), ("m4a", "audio"), ("opus", "audio"), ("flac", "audio"),
                        ("wav", "audio"), ("sub:", "subs")):
        if quality.startswith(start):
            return "download." + kind
    return "download.video"


def source_of(url):
    """Только название крупной площадки: сама ссылка никуда не уходит."""
    host = (urlparse(url).hostname or "").lower()
    for name, tails in (("youtube", ("youtube.com", "youtu.be")), ("instagram", ("instagram.com",)),
                        ("tiktok", ("tiktok.com",)), ("vk", ("vk.com", "vk.ru", "vkvideo.ru"))):
        if any(host == t or host.endswith("." + t) for t in tails):
            return name
    return "other"


class IconRow(QWidget):
    """Как сейчас выглядят значки файлов."""

    def __init__(self, tone):
        super().__init__()
        self.tone = tone
        self.setMinimumSize(336, 48)
        self.setFixedHeight(48)

    def paintEvent(self, _):
        p = QPainter(self)
        step = (self.width() - 44) / (len(fileicons.TYPES) - 1)     # значки от края до края
        for i, kind in enumerate(fileicons.TYPES):
            p.save()
            p.translate(i * step, 2)
            fileicons.paint(p, kind, self.tone(), 44)
            p.restore()
        p.end()


class Task(QObject):
    """Одна загрузка. Живёт своей жизнью, даже если окно действий закрыто."""
    changed = Signal()
    _progress = Signal(dict)
    _finished = Signal(str, list, str)

    def __init__(self, record):
        super().__init__()
        self.url = record["url"]
        self.title = str(record.get("title") or self.url)
        self.label = str(record.get("label") or "Файл")
        self.key = str(record.get("key") or "")
        self.files = [str(f) for f in record.get("files") or []]
        self.status = record.get("status", "stopped")
        if self.status == "run":
            self.status = "stopped"
        self.message = str(record.get("message") or "")
        self.progress, self.detail, self.job = 0.0, "", None
        self.stage, self.note = "", ""  # этап и пояснение от движка
        self.speed, self.eta, self.speeds = None, None, deque(maxlen=BARS)
        self.at = float(record.get("at") or 0)
        self.thumb = str(record.get("thumb") or "")
        self.quality = str(record.get("quality") or "")
        self.items = [int(i) for i in record.get("items") or []]
        cut = record.get("cut")
        self.cut = ([int(v) for v in cut] if isinstance(cut, list) and len(cut) == 2
                    and all(isinstance(v, (int, float)) for v in cut) else None)
        playlist = record.get("playlist")
        self.playlist = (playlist if isinstance(playlist, dict)
                         and isinstance(playlist.get("videos"), list) else None)
        self.marks, self.step = {}, None  # ход плейлиста: номер ролика -> (состояние, доля)
        self.forget_flow()
        self.art, self.rows_art = QPixmap(), {}  # крупные обложки для экрана загрузки
        self.size = int(record.get("size") or 0)
        if self.status == "done" and not self.size:
            self.size = total_size(self.files)
        self._progress.connect(self._on_progress)
        self._finished.connect(self._on_finished)

    def forget_flow(self):
        """Замеры для сцены загрузки: когда пошли байты и сколько их уже было."""
        self.first, self.second = None, False  # second: качается уже вторая дорожка
        self.bytes, self.past = 0, 0

    def start(self, quality, items, settings):
        self.forget_flow()
        self.status, self.progress, self.detail, self.message = "run", 0.0, "Ищу файл…", ""
        self.stage, self.note = "", ""
        self.quality, self.items, self.at = quality, list(items), time.time()
        self.files, self.size, self.speed, self.eta = [], 0, None, None
        self.speeds.clear()
        self.marks, self.step = {}, None
        job = engine.Job(self.url, quality, settings, self._progress.emit, items, self.playlist,
                         self.cut)
        self.job = job
        stats.track(download_kind(quality, bool(self.playlist), bool(self.cut)))
        stats.track("source." + source_of(self.url))

        def work():
            try:
                files = healing.run(job)
                self._finished.emit("done", files, job.note)
            except engine.Cancelled:
                self._finished.emit("stopped", [], "")
            except Exception as exc:
                self._finished.emit("error", [], str(exc) or "Не получилось")

        threading.Thread(target=work, daemon=True).start()
        self.changed.emit()

    def stop(self):
        if self.status == "run":
            self.job.stop()
            self.status = "stopped"
            self.changed.emit()

    def _on_progress(self, data):
        if self.status != "run":
            return
        if data.get("progress") is not None:
            if not self.playlist and self.progress > .9 and data["progress"] < self.progress - .3:
                self.second = True
            self.progress = data["progress"]
            if self.progress > 0 and self.first is None:
                self.first = time.monotonic()
        got = data.get("bytes")
        if got is not None:
            if got < self.bytes:
                self.past += self.bytes
            self.bytes = got
        if data.get("item") is not None:
            self.marks[data["item"]] = (data["mark"], data["part"])
            self.step = data["step"]
        self.stage, self.note = data.get("state") or self.stage, data.get("detail") or ""
        self.detail = " · ".join(x for x in (data.get("state"), data.get("detail")) if x)
        self.speed, self.eta = data.get("speed"), data.get("eta")
        self.changed.emit()

    def _on_finished(self, status, files, message):
        if self.status != "run":  # уже отменена
            return
        self.status, self.files, self.message = status, files, message
        stats.track({"done": "download.done", "error": "download.fail"}.get(status, ""))
        self.size = total_size(files)
        self.changed.emit()

    def record(self):
        extra = {"playlist": self.playlist} if self.playlist else {}
        if self.cut:
            extra["cut"] = self.cut
        return {**extra, "url": self.url, "title": self.title, "label": self.label, "key": self.key,
                "files": self.files, "status": self.status, "message": self.message,
                "at": self.at, "thumb": self.thumb, "quality": self.quality,
                "items": self.items, "size": self.size}


class Reveal(QWidget):
    """Окно действий раскрывается кругом (и так же сворачивается)."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.pix, self.t = QPixmap(), 0.0
        self.anim = None
        self.hide()

    def run(self, panel, opening, done):
        ratio = panel.devicePixelRatioF()
        self.pix = QPixmap(panel.size() * ratio)
        self.pix.setDevicePixelRatio(ratio)
        self.pix.fill(Qt.transparent)
        panel.render(self.pix, QPoint(), QRegion(), QWidget.DrawChildren)
        self.setGeometry(panel.geometry())
        self.t = 0.0 if opening else 1.0
        self.show()
        self.raise_()
        self.stop()
        self.anim = animate(self, self.t, 1.0 if opening else 0.0, 620 if opening else 420,
                            self._step, QEasingCurve.InOutCubic, lambda: self._end(done))

    def stop(self):
        if self.anim:
            try:
                self.anim.stop()
            except RuntimeError:
                pass
            self.anim = None

    def _step(self, value):
        self.t = value
        self.update()

    def _end(self, done):
        self.anim = None
        self.hide()
        done()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        center = QPointF(self.width() / 2, self.height() * .4)
        radius = self.t * math.hypot(self.width() / 2, self.height() * .6)
        circle = QPainterPath()
        circle.addEllipse(center, radius, radius)
        p.setClipPath(circle.intersected(window_shape(self.rect())))
        p.drawPixmap(0, 0, self.pix)


class Bridge(QObject):
    probed = Signal(int, object, str)
    image = Signal(object, bytes)
    section = Signal(int, str, object, str)
    updated = Signal(str, bool)
    installed = Signal(str)
    release = Signal(object, bool, str)
    upgrade = Signal(str, object)
    cues = Signal(int, str, object)
    offered = Signal(str, object, str)
    offer_cover = Signal(str, bytes)


class CatchCover:
    """Получатель обложки для загрузки из умного режима (окна действий у неё нет)."""

    def __init__(self, window, task):
        self.window, self.task = window, task

    def load(self, data):
        pix = QPixmap()
        if data and pix.loadFromData(data):
            self.task.art = pix
            self.task.thumb = save_thumb(self.task.url, pix)
            self.window.save()
            self.window.fill_drawer()


def gpu_note(on):
    """Подпись под переключателем ускорения."""
    if not on:
        return "Только CPU"
    from .neural import device
    return "GPU и CPU" if device.provider() else "Нет GPU"


def stats_note(on):
    return (f"Без ссылок и имён файлов · номер {stats.short_id()}" if on else
            "Выключена, прошлые данные будут удалены")


class TroubleLine(QLabel):
    """Строка о неполадке: пустая не занимает места."""

    def __init__(self):
        super().__init__()
        self.setWordWrap(True)
        self.hide()

    def setText(self, text):
        super().setText(text)
        self.setStyleSheet(f"color: {T['bad']}; font-size: 12px")
        self.setVisible(bool(text))


class Window(QWidget):
    takes_over = True        # главное окно забирает Dock и виджеты у лёгкого процесса
    no_light = False         # выходим ради обновления или перезапуска: в фоне ничего не оставляем
    def __init__(self):
        super().__init__()
        typeface.load()
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint | Qt.WindowMinMaxButtonsHint)
        self.setAttribute(Qt.WA_TranslucentBackground)  # скруглённые углы
        self.press_at, self.done_until = None, 0.0
        self.intro = None
        self.gate = None  # условия, пока не приняты
        self.zoom = None
        self.settings = store.load_settings()
        store.share_settings(self.settings)
        holidays.BIRTHDAY = str(self.settings.get("birthday") or "")
        snow.switch(self.settings.get("season", True))
        swarm.choose(self.settings.get("sphere_form", "sphere"))
        self.ai_keeper = llm_ready.Keeper(self)   # LOVI AI заранее в памяти, без ожидания
        self.tasks = []
        for record in store.load_history():
            if isinstance(record, dict) and isinstance(record.get("url"), str):
                try:
                    self.tasks.append(self.watch(Task(record)))
                except (TypeError, ValueError):
                    pass
        caught.seed(t.record() for t in self.tasks)
        self.state, self.token = "home", 0
        self.peek = None  # загрузка, открытая из «Улова»
        self.info, self.panel, self.current = None, None, None
        self.missing = components.missing()
        self.installing = False
        self.browser = self.logout_veil = None
        self.viewers, self.pending_view = {}, []  # отдельные окна: просмотрщики, архив, торрент
        self.packing = []
        self.torrents = None  # движок торрентов, запускается по требованию
        self.bridge = Bridge()
        self.bridge.probed.connect(self.on_probed)
        self.bridge.image.connect(self.on_image)
        self.bridge.section.connect(self.on_section)
        self.bridge.cues.connect(self.on_cues)
        self.loading, self.visit, self.size_label = False, 0, None
        self.videos = None  # список роликов, когда открыт плейлист
        self.section_cache, self.section_jobs, self.image_cache = {}, set(), {}
        self.bridge.updated.connect(self.on_updated)
        self.bridge.installed.connect(self.on_installed)
        self.bridge.release.connect(self.on_release)
        self.bridge.upgrade.connect(self.on_upgrade)
        self.release, self.stage, self.dismissed = None, "offer", ""
        self.setup_path = None
        self.install_after = False  # обновление из трея: скачать и сразу поставить
        self.asked_update = False   # человек сам взялся за обновление: тогда всё на виду
        self.after_quit = None      # автообновление: (установщик, как вернуться) после выхода
        # состояние капли
        self.t0 = time.monotonic()
        self.drop_y = 0.0      # 0: дома, 1: в центре
        self.drop_scale = 1.0
        self.spread = 0.0
        self.orbit, self.waiting = None, 0.0  # экран ожидания и когда он начался
        self.ghost = None      # 0..1: ссылка летит в каплю
        self.rings = []
        self.hot = False
        self.section, self.form = LOADER, 0.0  # раздел и форма капли
        self.folder_in = 1.0                   # насколько проявилась папка «Загрузчика»
        self.form_anim = None

        self.setWindowTitle(NAME)
        self.comeback = comeback.Comeback(self)      # файл подержали над нашим значком в панели задач
        self.setWindowIcon(make_icon())
        self.setAcceptDrops(True)
        self.setMinimumSize(720, 620)
        self.resize(*self.start_size())
        self.build_home()
        self.converter = Converter(self, self.settings, self.set_option)
        self.converter.compress.connect(self.compress_file)
        self.converter.emptied.connect(self.show_sections)
        self.converter.busy.connect(self.show_sections)
        self.compressor = Compressor(self, self.settings, self.set_option)
        self.compressor.emptied.connect(self.show_sections)
        self.compressor.busy.connect(self.show_sections)
        self.tools = Toolbox(self)
        self.dictate = dictate.Service(self)
        self.island = Island(self)
        self.island.retired = True  # капсулы снизу нет: всё на главном экране
        self.portal = Portal(self, round_path)
        self.island.set_slots(self.pins())
        self.island.picked.connect(self.pick_slot)
        self.switch = switcher.Switcher(self)
        self.switch.picked.connect(self.switch_tab)
        self.island.edit.connect(self.edit_pins)
        self.island.reordered.connect(lambda keys: self.tools.reorder_pins(keys))
        self.tools.moved.connect(self.mark_island)
        self.tools.moved.connect(lambda: self.taskdock.kept.look() if hasattr(self, "taskdock") else None)   # не ждём опроса: и мельком открытое видно
        self.tools.moved.connect(self.sync_page)
        self.theme_drop = None
        self.taskdock = TaskDock(self, store=Drafts())
        self.catcher = Catcher(self)  # вход в «Улов», только на «Загрузчике»
        self.gear_btn = GearButton("Настройки", 34)
        self.caption = Caption(self)
        self.back_btn = None      # «←» внутри карточки найденного ролика
        self.loader_back = None   # откуда зашли в «Загрузчик»: (раздел, ключ инструмента)
        self.home_back = HomeBack()   # «←» загрузчика, конвертера и компрессора
        self.home_back.setParent(self)
        self.home_back.clicked.connect(lambda _=False: self.go_back())
        self.home_back.hide()
        for item, slot in ((self.catcher, self.toggle_drawer),
                           (self.gear_btn, self.toggle_settings)):
            item.setParent(self)
            item.clicked.connect(lambda _=False, slot=slot: slot())
        self.phone_btn = PhoneButton(self)
        self.phone_btn.clicked.connect(lambda _=False: self.open_radar())
        self.phone_page = BridgePage(self)
        self.phone_page.closed.connect(self.bridge_closed)
        self.phone_page.status.connect(self.phone_btn.set_lamp)
        self.phone_page.arrived.connect(self.phone_arrived)
        self.phone_page.send.connect(self.from_phone)
        self.phone_page.reveal.connect(lambda path: self.reveal_path(Path(path)))
        self.phone_page.opened.connect(self.open_received)
        self.radar = Radar(self)
        self.radar.phone.connect(self.to_phone)
        self.strip = Strip(self)            # мои компьютеры; пока второго нет, полоски не видно
        self.strip.picked.connect(self.open_devices)
        self.strip.resized.connect(lambda: self.head.arrange() if hasattr(self, "head") else None)
        self.devices = self.devices_page = None
        self.guard = self.lock_prefs = None
        self.dock = self.desk = self.hotkey = None   # службы поднимает start_late, а настройки смотрят на них раньше
        self.spot = dropspot.Spot(self)
        self.late_done = False
        QTimer.singleShot(1500, self.start_late)
        QTimer.singleShot(9000, movemodels.tidy)
        QTimer.singleShot(12000, self.check_signin_copy)
        self.reveal = Reveal(self)
        self.build_drawer()
        self.sheet = prefs.PrefsWindow(self, self.settings_closed)
        self.build_settings()
        self.build_logins()
        self.edge = Edge(self)
        self.drops = Drops(self, self.minimize, self.toggle_max, self.close)
        self.grips = make_grips(self)
        self.apply_theme(False)
        self.bolt_shown = 1.0 if self.settings.get("smart") else 0.0
        QShortcut(QKeySequence("Escape"), self, activated=self.escape)
        hints = QApplication.styleHints()
        if hasattr(hints, "colorSchemeChanged"):
            hints.colorSchemeChanged.connect(self.system_changed)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.painted = (None, QRect())  # что перерисовано в прошлый кадр
        pace.tune(self.timer).start()
        self.phrase_index = random.randrange(len(PHRASES))
        self.phrase.show_text(PHRASES[self.phrase_index])
        self.field.show_preset(self.settings)
        self.smart_rest()
        self.phrase_timer = QTimer(self)
        self.phrase_timer.timeout.connect(self.next_phrase)
        self.phrase_timer.start(6000)
        self.sync_catcher()
        self.show_missing()
        self.input.setFocus()
        self.tray = self.server = self.drop = self.watcher = self.card = None
        self.handed = {}  # файлы из меню Проводника, пока собирается пачка
        self.hand = QTimer(self)
        self.hand.setSingleShot(True)
        self.hand.timeout.connect(self.take_handed)
        self.quitting, self.drop_task, self.drop_info = False, None, None
        self.bridge.offered.connect(self.on_offered)
        self.bridge.offer_cover.connect(self.on_offer_cover)
        if self.settings.get("clip"):
            self.catch_links(True)
        if self.settings.get("autostart"):  # пока тумблер включён, запись в системе должна быть
            try:
                clip.set_autostart(True, background.boot_args(self.settings))
            except OSError:
                pass
        self.after = After(self)  # луна «что сделать после»
        self.build_head()
        self.guard = Guard(self)
        self.place_drops()
        self.sync_catcher()
        self.start_healing()
        self.release_checked = float("-inf")
        if appupdate.enabled():
            QTimer.singleShot(2500, self.check_release)
            self.release_timer = QTimer(self)  # окно могут не закрывать днями
            self.release_timer.timeout.connect(self.check_release)
            self.release_timer.start(15 * 60 * 1000)
            self.quiet_timer = QTimer(self)     # автообновление: ждём, когда никому не помешаем
            self.quiet_timer.timeout.connect(self.quiet_tick)
            self.quiet_timer.start(60 * 1000)

    # --- главный экран --------------------------------------------------
    def build_home(self):
        self.home = QWidget(self)
        box = QVBoxLayout(self.home)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        self.phrase = Phrase()
        box.addWidget(self.phrase)
        box.addSpacing(26)
        self.input = LinkInput(self)
        self.input.setPlaceholderText("Вставь ссылку")
        self.input.returnPressed.connect(self.submit)
        go = ArrowButton(self.submit)
        go.setAccessibleName("Поймать")
        self.field = SmartField(self.input, go)
        self.field.changed.connect(self.smart_option)
        self.field_holder = QWidget()
        self.field_holder.setFixedHeight(64)
        self.field.setParent(self.field_holder)
        self.field.resized.connect(lambda h: self.field_holder.setFixedHeight(h + 2))
        box.addWidget(self.field_holder)
        self.pick_btn = button("Выбрать файлы", "go", self.browse_section)
        self.actions = ActionCapsule(self.pick_btn, self.browse_folder, self.paste_files)
        self.actions.hide()
        box.addWidget(self.actions, 0, Qt.AlignHCenter)
        self.chips = Chips(SITE_CHIPS)
        box.addWidget(self.chips)
        self.input.setAcceptDrops(False)  # всё брошенное разбирает окно
        self.soon = Soon()
        self.soon.hide()
        box.addWidget(self.soon)
        self.smart_line = QWidget()
        self.smart_line.setFixedHeight(34)
        row = QHBoxLayout(self.smart_line)
        row.setContentsMargins(0, 4, 0, 0)
        row.addStretch()
        self.smart_text = label("", "muted")
        row.addWidget(self.smart_text)
        self.smart_one = button("", "main", lambda: self.smart_press(0))
        self.smart_two = button("", "main", lambda: self.smart_press(1))
        row.addWidget(self.smart_one)
        row.addWidget(self.smart_two)
        row.addStretch()
        self.smart_line.hide()
        self.smart_actions = []
        self.smart_task = self.smart_wait = None
        box.addWidget(self.smart_line)
        box.addSpacing(10)
        self.update_line = UpdateLine(self)
        self.update_line.hide()
        self.update_line.action.connect(self.update_action)
        self.update_line.dismissed.connect(self.dismiss_update)
        self.error = label("", "bad")
        self.error.setAlignment(Qt.AlignCenter)
        self.error.setWordWrap(True)
        self.error.setFixedHeight(36)
        box.addWidget(self.error)
        self.install_btn = button("Установить компоненты", "go", self.install)
        box.addWidget(self.install_btn, 0, Qt.AlignHCenter)
        self.login_btn = button("Войти в аккаунт", "go", self.open_browser)
        self.login_btn.hide()
        box.addWidget(self.login_btn, 0, Qt.AlignHCenter)
        box.addStretch()
        self.fade = QGraphicsOpacityEffect(self.home)
        self.fade.setOpacity(1)
        self.fade.setEnabled(False)
        self.home.setGraphicsEffect(self.fade)
        self.home_shown = 1.0

    def home_to(self, target):
        self.fade.setEnabled(True)
        if target:
            self.home.show()

        def step(v):
            self.home_shown = v
            self.fade.setOpacity(v)
            self.place_home()

        def done():
            if self.home_shown <= .01:
                self.home.hide()
            elif self.home_shown >= .99:
                self.fade.setEnabled(False)

        if getattr(self, "home_anim", None):
            try:
                self.home_anim.stop()
            except RuntimeError:
                pass
        self.home_anim = animate(self, self.home_shown, float(target), 450, step, done=done)

    def drop_home(self):
        return QPointF(self.width() / 2, self.height() * .30)

    def place_home(self):
        top = int(self.drop_home().y() + 92 + 40 * (1 - self.home_shown))
        self.home.setGeometry(0, top, self.width(), 400)
        self.field.move((self.width() - self.field.width()) // 2, 1)
        if hasattr(self, "island"):
            self.island.place(self.width(), self.height(), self.home_shown)
        self.sync_catcher()

    def sync_catcher(self):
        """«Капля-приёмник» видна на домашнем экране «Загрузчика», когда есть что показать."""
        catcher = getattr(self, "catcher", None)
        if catcher is None or not hasattr(self, "gear_btn") or not hasattr(self, "tasks"):
            return
        shown = getattr(self, "home_shown", 0.0)
        show = bool(self.tasks and getattr(self, "section", LOADER) == LOADER
                    and getattr(self, "state", "") in ("home", "smart") and shown > .5
                    and not getattr(self, "peek", None) and not getattr(self, "intro", None))
        catcher.sync(self.tasks, time.monotonic() < getattr(self, "done_until", 0.0))
        head = getattr(self, "head", None)
        if head is None:  # окно ещё собирается
            return
        head.slots[catcher].y = int(10 - 24 * (1 - shown))  # въезжает вместе с главным экраном
        head.want(catcher, show)
        self.sync_logins()

    def resizeEvent(self, _):
        if not hasattr(self, "sheet"):
            return
        pace.moved()
        head = getattr(self, "head", None)
        if head is not None:
            head.hold()     # шапку раскладываем один раз на размер, а не десять
        try:
            self.lay_out()
        finally:
            if head is not None:
                head.release()

    def lay_out(self):
        WINDOW["radius"] = 0 if is_full(self) else 24      # развернуть могла и сама Windows, без нашего ведома
        self.place_home()
        if self.peek:
            self.peek.setGeometry(self.rect())
        self.converter.setGeometry(self.rect())
        self.compressor.setGeometry(self.rect())
        self.tools.setGeometry(self.rect())
        self.gear_btn.move(16, 10)
        self.caption.move(60, 15)
        self.phone_page.setGeometry(self.rect())
        self.radar.setGeometry(self.rect())
        if self.devices_page:
            self.devices_page.setGeometry(self.rect())
        self.place_drops()
        self.sync_catcher()
        self.edge.setGeometry(self.rect())
        if self.gate:
            self.gate.setGeometry(self.rect())
        if self.intro:
            self.intro.setGeometry(self.rect())
        if self.theme_drop:  # окно изменили: снимок старой темы больше не подходит
            self.theme_drop.finish()
        self.place_drops()
        place_grips(self.grips, self.width(), self.height())
        if self.panel:
            self.reveal.stop()
            self.reveal.hide()
            self.panel.setGeometry(self.panel_rect())
            self.panel.show()
            self.shape_panel()
        self.drawer.setGeometry(self.rect())
        self.sheet.setGeometry(self.rect())
        self.logins.setGeometry(self.rect())
        self.about.setGeometry(self.logins.rect())
        if self.logout_veil:
            self.logout_veil.radius = WINDOW["radius"]
            self.logout_veil.setGeometry(self.rect())
            self.logout_veil.raise_()

    def panel_rect(self):
        return self.rect()

    def next_phrase(self):
        if (self.state == "home" and not self.section and not self.input.text() and self.isVisible()
                and self.login_btn.isHidden()
                and not self.settings.get("smart") and not self.smart_task):
            self.phrase_index = (self.phrase_index + 1) % len(PHRASES)
            self.phrase.show_text(PHRASES[self.phrase_index])

    # --- капля ------------------------------------------------------------
    def tick(self):
        if not self.isVisible():
            return  # в трее рисовать нечего
        pace.rest(self.timer)            # в фоне прогресс обновляется 5 раз в секунду, а не 60
        self.sync_catcher()
        running = [t.progress for t in self.tasks if t.status == "run"]
        if running:
            self.edge.set_progress(sum(running) / len(running))
        elif time.monotonic() < self.done_until:
            self.edge.set_progress(1.0, True)
        else:
            self.edge.set_progress(None)
        self.repaint_drop()

    def repaint_drop(self):
        """Всё окно перерисовывается только при крупном движении, иначе лишь место капли."""
        if self.ghost is not None:  # кадры полёта задаёт сама анимация
            return
        if self.peek:  # экран загрузки закрывает всё окно
            self.painted = (None, QRect())
            return
        if self.section == TOOLS and self.tools.page is not None:
            # открыт инструмент (LOVI AI, фоторедактор): он закрывает каплю. Раньше окно под ним
            # перерисовывалось 60 раз в секунду, а вместе с ним и вся тяжёлая страница сверху.
            self.painted = (None, QRect())
            return
        if self.drawer.settled:  # под панелью каплю не шевелим: бережём кадры панели
            self.painted = (None, QRect())
            return
        if self.state == "sheet" and not (self.reveal.isVisible() or self.rings):
            self.painted = (self.state, QRect())
            return
        home = self.drop_home()
        cy = mix(home.y(), self.height() * .47, self.drop_y)
        area = (Orbit.area(home.x(), cy, self.height()) if self.state == "busy" else
                QRect(int(home.x()) - 115, int(cy) - 105, 230, 210))
        state, last = self.painted
        if self.rings or self.reveal.isVisible() or state != self.state:
            self.update()
        else:
            self.update(area.united(last))
        self.painted = (self.state, area)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        shape = window_shape(self.rect())
        p.fillPath(shape, QColor(T["bg"]))
        if self.section == TOOLS and self.tools.page is not None and self.ghost is None \
                and not self.rings and self.state == "home" and not self.tools.ghost:
            return   # открытая страница закрывает стартовый экран целиком
        p.setClipPath(shape)
        now = time.monotonic()
        home = self.drop_home()
        cx, cy = home.x(), mix(home.y(), self.height() * .47, self.drop_y)
        self.rings = [r for r in self.rings if now - r[0] < .9]
        for start, x, y in self.rings:
            v = (now - start) / .9
            if v < 0:
                continue
            color = QColor(T["ac"])
            color.setAlphaF(.7 * (1 - v))
            p.setPen(QPen(color, 2))
            p.setBrush(Qt.NoBrush)
            radius = 40 + 290 * (1 - (1 - v) ** 3)
            p.drawEllipse(QPointF(x, y), radius, radius)
        p.setPen(Qt.NoPen)
        if self.state != "sheet" and self.drop_scale > .02:
            if self.state == "busy" and abs(self.form) >= .001:
                p.setBrush(QColor(T["ac"]))
                self.orbit.paint(p, cx, cy, now - self.waiting, min(self.drop_y, 1.0),
                                 self.height(), drop_path)
            else:
                self.paint_start(p, cx, cy, now)
        if self.ghost is not None:
            # поле сворачивается в шарик, а шарик ныряет в каплю
            v = self.ghost
            start = self.field.mapTo(self, QPoint(0, 0))
            if v < .5:
                k = v * 2
                width = mix(500, 62, k)
                rect = QRectF(self.width() / 2 - width / 2, start.y(), width, 62)
            else:
                k = (v - .5) * 2
                width, height = mix(62, 24, k), mix(62, 34, k)
                rect = QRectF(self.width() / 2 - width / 2,
                              mix(start.y(), home.y() - height / 2, k * k), width, height)
            color = QColor(T["ac"])
            color.setAlphaF(min(.3 + v * 2, 1.0))
            p.setBrush(color)
            p.drawRoundedRect(rect, min(rect.width(), rect.height()) / 2,
                              min(rect.width(), rect.height()) / 2)

    def paint_start(self, p, cx, cy, now):
        """Стеклянная пара разделов. Пока смотрю ссылку, плитки покачиваются."""
        busy = self.state == "busy"
        wave = (1 - math.cos((now - self.t0) * math.pi / 2)) / 2
        lift = math.sin((now - self.waiting) * 5) if busy else wave
        arrived = self.folder_in if abs(self.form) < .001 else 1.0
        self.spread += ((1.0 if self.hot else 0.0) - self.spread) * .22  # плитки расходятся плавно
        paint_pair(p, QPointF(cx, cy + 4 * wave), min(max(float(self.form), 0.0), 2.0),
                   self.drop_scale * (1.08 if self.hot else 1) * (.9 + .1 * arrived),
                   self.spread, lift,
                   self.bolt_shown * max(0.0, 1 - 2 * self.form), arrived)
        if not busy:
            return
        p.save()
        p.setOpacity(min(1.0, (now - self.waiting) * 3))
        p.setPen(QColor(T["fg"]))
        p.setFont(font(20))
        p.drawText(QRectF(0, cy + 82, self.width(), 30), Qt.AlignCenter, "Смотрю, что там…")
        p.setPen(QColor(T["mu"]))
        p.setFont(font(12, False))
        p.drawText(QRectF(0, cy + 112, self.width(), 20), Qt.AlignCenter, self.orbit.name)
        track = QRectF(cx - 110, cy + 146, 220, 6)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(track, 3, 3)
        at = ((now - self.waiting) * .8) % 1.0
        run = QRectF(track.x() + at * 300 - 80, track.y(), 80, 6).intersected(track)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(run, 3, 3)
        p.restore()

    def mousePressEvent(self, event):
        self.close_drawer()
        top = event.button() == Qt.LeftButton and event.position().y() < 56
        self.press_at = event.position() if top else None
        if self.state == "home" and not self.sheet.opened:
            offset = event.position() - self.drop_home()
            if math.hypot(offset.x(), offset.y()) < 62 and not self.section:
                self.paste()

    # --- разделы -----------------------------------------------------------
    def set_section(self, index):
        """Загрузчик, конвертер или компрессор на главном экране."""
        if index == self.section:
            return self.mark_island()
        if self.state != "home":
            self.go_home()
        if index == LOADER:  # запоминаем, откуда пришли, чтобы кнопка «Назад» вернула туда
            page = self.tools.page.key if self.section == TOOLS and self.tools.page else None
            self.loader_back = (self.section, page)
        else:
            self.loader_back = None
        self.section = index
        self.mark_island()
        self.corners(self.state != "sheet" and not self.peek)
        stats.track("section." + ("loader", "converter", "compressor", "tools")[index])
        halt(self.form_anim)
        curve = QEasingCurve(QEasingCurve.OutBack)

        def step(v):
            self.form = v
            self.update()

        target = float(min(index, COMPRESSOR))  # у «Инструментов» своей капли нет
        loader = index == LOADER
        if loader:  # папка проявляется сама: по дороге к ней старая капля не мелькает
            self.form, self.folder_in = 0.0, 0.0
            self.form_anim = animate(self, 0.0, 1.0, 380, self.show_folder,
                                     QEasingCurve(QEasingCurve.OutCubic))
        else:
            self.form_anim = animate(self, float(self.form), target, 620, step, curve)
        if index < TOOLS:
            self.chips.set_names(SECTION_CHIPS[index])
        self.chips.setVisible(index < TOOLS)
        self.error.setText("")
        self.login_btn.hide()
        self.field_holder.setVisible(loader)
        self.soon.setVisible(not loader)
        self.install_btn.setVisible(loader and bool(self.missing))
        if loader:
            self.smart_line.setVisible(bool(self.smart_text.text()))
            if self.smart_task:
                self.smart_sync()
            else:
                self.smart_rest()
            if self.missing:
                self.show_missing()
            self.input.setFocus()
        else:
            self.smart_line.hide()
            self.phrase.show_text(SECTION_PHRASES[index])
            self.soon.show_text("")  # строка под метками — только для отказов
            self.setFocus()
        self.show_sections()

    def show_folder(self, share):
        self.folder_in = float(share)
        self.update()

    def go_back(self):
        """Один шаг назад из загрузчика, конвертера или компрессора: откуда зашли,
        а если пришли не из инструментов — на их витрину."""
        back, self.loader_back = self.loader_back, None
        if not back or back[0] == self.section:
            back = (TOOLS, None)
            self.set_section(TOOLS)
            return self.tools.home()
        section, page = back
        self.set_section(section)
        if section == TOOLS and page:
            self.tools.open(page)

    # --- нижняя капсула: три своих пункта и «Инструменты» -----------------
    def pins(self):
        saved = self.settings.get("pins")
        if isinstance(saved, list):  # три PDF-инструмента переехали в PDF
            saved = ["viewpdf" if key in ("split", "join", "order") else key for key in saved]
        known = [key for key in saved if key in SHORT] if isinstance(saved, list) else []
        known = list(dict.fromkeys(known))
        return (known + [key for key in KEYS if key not in known])[:3]

    def set_pins(self, keys):
        if list(keys) != self.settings.get("pins"):
            self.set_option("pins", list(keys))
            self.island.set_slots(self.pins())
            self.mark_island()

    def mark_island(self):
        """Подсветить в капсуле то, что открыто; всё незакреплённое — это «Инструменты»."""
        if self.section == TOOLS:
            key = self.tools.page.key if self.tools.page else None
        else:
            key = KEYS[self.section]
        pins = self.pins()
        self.island.set_current(pins.index(key) if key in pins else TOOLS)

    def open_target(self, key):
        """Раздел или инструмент по ключу."""
        if key in SOON:   # Cut в разработке: никуда не переходим
            return
        if key in KEYS:
            self.set_section(KEYS.index(key))
        else:
            self.set_section(TOOLS)
            self.tools.open(key)

    def edit_pins(self):
        """Карандаш в капсуле: выбрать свои три пункта на витрине (повторно — готово)."""
        if self.tools.picking is not None:
            return self.tools.pin_mode(False)
        self.set_section(TOOLS)
        if self.tools.page or self.tools.waiting:
            self.tools.back(False)
        self.tools.pin_mode(True)

    def pick_slot(self, slot):
        if slot != TOOLS:
            return self.open_target(self.pins()[slot])
        if self.section == TOOLS and self.tools.deep():
            self.tools.home()
        self.set_section(TOOLS)

    def take_files(self, index, paths):
        """Файл бросили на цель острова или в открытый раздел."""
        self.set_section(index)
        screen = self.section_screen(index)
        skipped = screen.add(paths)
        self.show_sections()
        if skipped and not self.section_files(index):  # ничего подходящего
            self.soon.show_text("Это не фото, не видео и не звук" if index == CONVERTER
                                else "Такие файлы сжимать не умею")

    def section_screen(self, index):
        return self.converter if index == CONVERTER else self.compressor

    def section_files(self, index):
        return self.converter.list.items if index == CONVERTER else self.compressor.entries

    def browse_section(self):
        self.section_screen(self.section).browse()

    def browse_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Взять всё из папки", self.settings.get("folder", ""))
        if folder:
            self.take_files(self.section, [folder])

    def paste_files(self):
        mime = QApplication.clipboard().mimeData()
        files = (local_files(mime) or pasted_picture(mime)) if mime is not None else []
        if files:
            self.take_files(self.section, files)
        else:
            self.soon.show_text("В буфере нет файлов")

    def show_sections(self):
        """Пустой раздел показывает каплю и кнопку, с файлами — рабочий экран."""
        empty = (self.section in (CONVERTER, COMPRESSOR)
                 and not self.section_files(self.section))
        if hasattr(self, "tools"):
            soon = self.section == TOOLS and self.state == "home"
            if soon and not self.tools.isVisible():
                self.tools.setGeometry(self.rect())
            self.tools.setVisible(soon)
            self.sync_page()
        self.actions.setVisible(empty)
        for index in (CONVERTER, COMPRESSOR):
            screen = self.section_screen(index)
            full = self.section == index and not empty and self.state == "home"
            if full and not screen.isVisible():
                screen.setGeometry(self.rect())
                screen.show()
                if index == CONVERTER:
                    screen.list.wake()
            elif not full:
                screen.hide()
        if hasattr(self, "island"):  # «Мозаике» нужен весь экран
            self.island.blocked = any(screen.isVisible() and screen.state != "setup"
                                      for screen in (self.converter, self.compressor))
            self.island.place(self.width(), self.height(), self.home_shown)

    def place_drops(self):
        self.drops.move(self.width() - self.drops.width() - 18, 6)
        phone = self.width() - self.drops.width() - 62
        if hasattr(self, "head"):
            self.head.place(phone + self.phone_btn.width())
        self.sync_logins()
        if hasattr(self, "taskdock"):          # задачи и луна — следом, а не когда дойдёт очередь
            self.taskdock.follow()
            self.after.place()

    def sync_switch(self):
        """Переключатель в шапке: где мы и свёрнут ли он (внутри инструмента — только значки)."""
        if not hasattr(self, "switch") or not hasattr(self, "tools"):
            return
        page = self.tools.page if self.section == TOOLS else None
        chat = page is not None and page.key == "llm"
        # подписи — на главных страницах (LOVI AI, «Инструменты» вместе с категориями и выбором
        # для брошенного файла); сворачиваемся только внутри самого инструмента
        inside = self.section != TOOLS or (page is not None and not chat)
        self.switch_inside = inside
        self.switch.set(switcher.AI if chat else switcher.TOOLS, inside)
        self.switch.setVisible(self.state == "home" and not self.peek and self.gate is None)
        self.head.arrange()
        self.switch.raise_()
        self.home_back.setVisible(self.section != TOOLS and self.state == "home"
                                  and not self.peek and self.gate is None and not self.intro)
        self.home_back.raise_()

    switch_inside = False

    def head_moved(self):
        if self.after.menu.isVisible():
            self.after.menu.hide() if not self.head.wanted(self.after.moon) else None
        self.taskdock.adapt()          # капсула открытых инструментов — на каждом кадре в том месте, что осталось


    def head_left(self):
        """Докуда шапка занята слева: название, открытые инструменты (хотя бы сжатые), а в чате ещё капсула с историей."""
        return self.taskdock.taken() if self.head.wanted(self.caption) else 0

    def switch_tab(self, tab):
        self.set_section(TOOLS)
        if tab == switcher.AI:
            self.tools.open_chat(True)
        else:
            self.tools.home()
        self.sync_switch()

    def build_head(self):
        """Шапка: всё, что в ней появляется и пропадает, делает это плавно."""
        self.head = HeadRow(self, self.head_moved)
        for widget, gap in ((self.phone_btn, 0), (self.strip, 8), (self.catcher, 6), (self.update_line, 8),
                            (self.login_pill, 8)):
            self.head.slots.pop(widget, None)
            self.head.add(widget, gap)
            self.head.slots[widget].y = 10 if widget in (self.phone_btn, self.strip, self.catcher) else 12
        self.head.add(self.after.moon, 8)
        self.head.slots[self.after.moon].y = 27 - self.after.moon.height() // 2
        for widget in (self.gear_btn, self.caption):
            self.head.add(widget)
        self.head.squeeze = [self.update_line, self.after.moon, self.login_pill, self.strip]
        self.head.middle(self.switch, self.head_left)
        for widget in (self.gear_btn, self.caption, self.phone_btn):
            self.head.want(widget, True)

    def sync_page(self):
        """Большой инструмент: капсула прячется, окну даётся место; ушли — всё возвращается."""
        page = self.tools.page if self.section == TOOLS and self.state == "home" else None
        full = bool(page and getattr(page, "full", False))
        self.island.muted = full
        self.sync_switch()
        self.sync_logins()
        self.place_drops()
        self.island.place(self.width(), self.height(), self.home_shown)
        if self.isMaximized() or self.isFullScreen():
            self.setMinimumSize(720, 620)
            return
        if not full:
            self.setMinimumSize(720, 620)
            return
        # Инструмент открывается в том окне, какое есть. Подрасти оно может в одном случае: человек сам сжал его
        # так, что инструмент не помещается, и тогда только до наименьшего размера. Обратно само не сжимается.
        room = self.screen().availableGeometry()
        least = (min(page.least[0], room.width()), min(page.least[1], room.height()))
        cover = getattr(self.tools, "curtain", None)
        if self.width() >= least[0] and self.height() >= least[1]:
            self.setMinimumSize(*least)
            return
        box = QRect(0, 0, max(self.width(), least[0]), max(self.height(), least[1]))
        box.moveCenter(self.geometry().center())
        box.moveLeft(max(room.left(), min(box.left(), room.right() - box.width() + 1)))
        box.moveTop(max(room.top(), min(box.top(), room.bottom() - box.height() + 1)))
        if cover is not None:           # инструмент открывается: окно подрастёт вместе с ним, а не прыжком
            cover.grow(self, box)
            cover.least = self, least
        else:
            self.setMinimumSize(*least)
            self.setGeometry(box)

    def compress_file(self, path):
        """Кнопка «Сжать» у готового PDF."""
        self.take_files(COMPRESSOR, [path])

    def splash(self, x, y):
        now = time.monotonic()
        self.rings += [(now, x, y), (now + .14, x, y)]

    # --- поимка ссылки ----------------------------------------------------
    # --- умный режим ------------------------------------------------------
    def smart_option(self, key, value):
        self.set_option(key, value)
        self.field.show_preset(self.settings)
        if key == "smart":
            self.smart_wait = None
            animate(self, float(self.bolt_shown), float(bool(value)), 520,
                    lambda v: setattr(self, "bolt_shown", v), QEasingCurve.OutBack)
            animate(self, 0.0, 1.0, 520,
                    lambda v: setattr(self, "drop_scale", 1 + .18 * math.sin(v * math.pi)))
        if not self.smart_task:
            self.smart_rest()
        self.input.setFocus()

    def smart_phrase(self, text):
        if not self.section and self.phrase.text != text:  # повтор заново запускал бы всплытие букв
            self.phrase.show_text(text)

    def smart_say(self, text, *actions):
        """Строка под полем: что происходит и до двух кнопок."""
        self.smart_text.setText(text)
        self.smart_actions = [slot for _, slot in actions]
        for i, item in enumerate((self.smart_one, self.smart_two)):
            item.setVisible(i < len(actions))
            if i < len(actions):
                item.setText(actions[i][0])
        self.smart_line.setVisible(bool(text) and not self.section)

    def smart_press(self, index):
        if index < len(self.smart_actions):
            self.smart_actions[index]()

    def smart_rest(self):
        """Покой: поле раскрыто, если режим включён."""
        self.smart_task = self.smart_wait = None
        self.smart_say("")
        self.field.set_progress(0)
        self.field.expand(bool(self.settings.get("smart")))
        self.input.setPlaceholderText("Вставь ссылку")
        if self.settings.get("smart"):
            kind = smart.preset(self.settings)[0]
            word = {"video": "видео", "audio": "звук", "thumb": "обложку"}[kind]
            self.smart_phrase(f"Кидай ссылку. Поймаю {word}")
        else:
            self.smart_phrase(PHRASES[self.phrase_index])

    def smart_catch(self, url):
        """Разглядываем ссылку прямо на главном экране и сразу качаем."""
        self.token += 1
        token = self.token
        self.state = "smart"
        self.close_drawer()
        self.error.setText("")
        self.login_btn.hide()
        self.input.setText(url)
        self.input.setCursorPosition(0)
        self.setFocus()
        self.smart_task = None
        self.smart_wait = {"url": url, "change": False}
        self.field.set_progress(0)
        self.field.expand(False)
        title = smart.preset(self.settings)[2]
        self.phrase.show_text("Вижу ссылку…")
        self.smart_say(f"Ловлю: {title}", ("Изменить", self.smart_change))
        home = self.drop_home()
        self.splash(home.x(), home.y())
        started = time.monotonic()
        settings = dict(self.settings)

        def work():
            try:
                info, error = healing.probe(url, settings), ""
            except Exception as exc:
                info, error = None, str(exc) or "Не получилось"
            time.sleep(max(0.0, 1.3 - (time.monotonic() - started)))
            self.bridge.probed.emit(token, info, error)

        threading.Thread(target=work, daemon=True).start()

    def smart_change(self):
        if self.smart_wait:
            self.smart_wait["change"] = True
            self.smart_say("Открою окно действий, секунду", ("Отмена", self.go_home))

    def smart_probed(self, info, error):
        wait, self.smart_wait = self.smart_wait, None
        if not info:
            self.fail(error)
            return
        kind, quality, title = smart.preset(self.settings)
        fits = info["kind"] == "video" and (kind == "video" or (
            info.get("audio") if kind == "audio" else info.get("thumb")))
        self.input.clear()
        before = [e for e in caught.find(info["url"]) if e["key"] == quality]
        if fits and wait and not wait["change"] and before:
            return self.smart_known(info, quality, title, before[0])
        if not wait or wait["change"] or not fits:
            # плейлисты, профили и фото всегда через окно действий: сотни файлов случайно не нужны
            self.smart_rest()
            self.info, self.state = info, "sheet"
            self.home_to(0)
            self.drop_y = 1.0
            self.build_panel()
            return
        self.smart_grab(info, quality, title)

    def smart_known(self, info, quality, title, entry):
        """Этот файл уже есть: не качаем молча второй раз."""
        self.state = "home"
        self.smart_task = None
        self.phrase.show_text("Уже ловили")
        path = entry["files"][0]
        self.smart_say(f"{caught.when(entry['at'])} · {title}",
                       ("Открыть", lambda: self.open_caught(path)),
                       ("Ещё раз", lambda: self.smart_grab(info, quality, title)))

    def smart_grab(self, info, quality, title):
        self.state = "home"
        if self.updating():
            self.smart_rest()
            return
        url = info["url"]
        task = next((t for t in self.tasks
                     if t.url == url and t.key == quality and t.status == "run"), None)
        if not task:
            for old in [t for t in self.tasks if t.url == url and t.key == quality]:
                self.tasks.remove(old)
            task = self.watch(Task({"url": url, "title": info["title"], "label": title,
                                    "key": quality, "thumb": ""}))
            self.tasks.insert(0, task)
            task.start(quality, [], self.settings)
            self.smart_cover(task, info)
        self.smart_task = task
        self.input.setPlaceholderText("Можно кидать следующую")
        self.input.setFocus()
        self.smart_sync()

    def smart_cover(self, task, info):
        """Обложка для «Улова» догружается в фоне той же дорогой, что и превью."""
        if not info.get("thumb"):
            return
        picture = CatchCover(self, task)
        self.covers = getattr(self, "covers", [])[-20:] + [picture]
        self.load_images([(picture, info["thumb"])], info.get("headers"))

    def smart_sync(self):
        task = self.smart_task
        if not task:
            return
        if task.status == "run":
            self.field.set_progress(task.progress or .02)
            self.smart_phrase("Ловлю…")
            percent = f" · {task.progress * 100:.0f}%" if task.progress else ""
            self.smart_say(task.label + percent, ("Отменить", task.stop))
        elif task.status == "done":
            self.field.set_progress(1.0, True)
            self.smart_phrase("Поймал. Давай следующую")
            self.smart_say("Лежит в улове", ("Открыть", lambda: self.open_file(task)),
                           ("В папке", lambda: self.show_in_folder(task)))
            QTimer.singleShot(5000, lambda: self.smart_task is task and self.state == "home"
                              and self.smart_rest())
        elif task.status == "error":
            self.smart_rest()
            self.error.setText(task.message)
            self.login_btn.setVisible(task.message.startswith(engine.NEED_LOGIN))
        else:
            self.smart_rest()

    def fail(self, text):
        if self.state == "smart" or self.smart_task:
            self.smart_rest()
        self.state = "home"
        self.sync_switch()
        self.ghost = None
        self.update()
        animate(self, self.drop_y, 0.0, 500, lambda v: setattr(self, "drop_y", v))
        self.drop_scale = 1.0
        self.home_to(1)
        self.error.setText(text)
        self.login_btn.setVisible(text.startswith(engine.NEED_LOGIN))
        if text.startswith(engine.NEED_LOGIN):
            self.phrase.show_text("Нужен вход")

        def shake(v):
            self.field.move(int((self.width() - 500) / 2 + math.sin(v * math.pi * 5) * 11 * (1 - v)), 1)

        animate(self, 0.0, 1.0, 420, shake, QEasingCurve.Linear, self.place_home)
        self.input.setFocus()

    def paste_here(self, mime):
        """Ctrl+V принадлежит тому, что открыто. True — загрузчику тут делать нечего."""
        if not self.radar.isHidden():
            if not self.radar.paste_sheet.isHidden():
                self.radar.paste_sheet.editor.paste()   # в поле листа с текстом
                return True
            files = local_files(mime) or pasted_picture(mime)
            if files:
                self.radar.add(files)
            else:
                self.radar.paste_clip(mime)  # ссылка или текст
            return True
        if not self.phone_page.isHidden():
            files = local_files(mime)
            if files:
                self.phone_page.add(files)
            return True
        if self.about.shown or self.logins.shown or self.sheet.opened or self.drawer.opened:
            return True
        if self.section == LOADER:
            return False
        chat = self.chat_page()
        if chat:
            if not chat.gate.locked:
                chat.pasted(mime)
            elif local_files(mime) or pasted_picture(mime):
                chat.refuse_files()
            return True
        files = local_files(mime) or (pasted_picture(mime) if self.section == TOOLS else [])
        if files and self.section == TOOLS:
            if self.tools.page and not self.tools.fits(files):
                self.tools.say("Этот файл сюда не подходит")  # из инструмента не уводим
            else:
                self.tools.take(files)
        elif self.section == TOOLS and self.tools.page is not None \
                and self.tools.page.key == "llm" and mime.hasText():
            self.tools.page.input.insertPlainText(mime.text())
            self.tools.page.input.setFocus()
        elif self.section == TOOLS and not self.tools.page and mime.hasText():
            self.tools.search.setText(" ".join(mime.text().split()))  # ссылка встаёт в поле
            self.tools.search.setFocus()
        elif files:
            self.take_files(self.section, files)
        return True

    def paste(self):
        self.skip_intro()
        if self.paste_here(QApplication.clipboard().mimeData()):
            return
        if self.state != "home" or self.peek:
            return
        urls = engine.find_urls(QApplication.clipboard().text())
        self.set_section(LOADER)
        if urls:
            self.input.setText(urls[0])
            self.submit()
        else:
            self.fail("В буфере нет ссылки")

    def submit(self):
        self.skip_intro()
        self.close_peek(back=False)
        if self.state != "home":
            return
        urls = engine.find_urls(self.input.text())
        if not urls:
            self.fail("Это не ссылка. Мне нужна та, что с http" if self.input.text().strip()
                      else "Сначала вставь ссылку")
            return
        if self.missing:
            self.fail("Сначала установим компоненты, это один раз.")
            return
        url = urls[0]
        if self.settings.get("smart"):
            return self.smart_catch(url)
        if self.smart_task:
            self.smart_rest()
        self.token += 1
        token = self.token
        self.state = "catch"
        self.close_drawer()
        self.error.setText("")
        self.login_btn.hide()
        self.input.setText(url)
        self.input.setCursorPosition(0)
        self.setFocus()
        self.home_to(0)

        def fly(v):
            if token == self.token:
                self.ghost = v
                self.update()

        def landed():
            if token != self.token:
                return
            self.ghost = None
            home = self.drop_home()
            self.splash(home.x(), home.y())
            animate(self, 0.0, 1.0, 420,
                    lambda v: setattr(self, "drop_scale", 1 + .3 * math.sin(v * math.pi)))
            QTimer.singleShot(320, look)

        def look():
            if token != self.token:
                return
            self.orbit, self.waiting = Orbit(engine.platform_of(url)), time.monotonic()
            self.state = "busy"
            animate(self, 0.0, 1.0, 750, lambda v: token == self.token and setattr(self, "drop_y", v),
                    QEasingCurve.InOutCubic)
            started = time.monotonic()
            settings = dict(self.settings)

            def work():
                try:
                    info, error = healing.probe(url, settings), ""
                except Exception as exc:
                    info, error = None, str(exc) or "Не получилось"
                time.sleep(max(0.0, 1.3 - (time.monotonic() - started)))
                self.bridge.probed.emit(token, info, error)

            threading.Thread(target=work, daemon=True).start()

        animate(self, 0.0, 1.0, 620, fly, QEasingCurve.InOutCubic, landed)

    def on_probed(self, token, info, error):
        QTimer.singleShot(1500, self.warm_probe)  # запасной процесс для следующей ссылки
        if token != self.token:
            return
        if self.state == "smart":
            return self.smart_probed(info, error)
        if self.state != "busy":
            return
        if not info:
            self.fail(error)
            return
        self.info = info
        self.state = "sheet"
        self.input.clear()
        self.build_panel()

    # --- окно действий ------------------------------------------------
    def corners(self, visible):
        for widget in (self.gear_btn, self.caption, self.phone_btn):
            self.head.want(widget, visible)
        self.sync_logins()
        self.sync_catcher()
        self.sync_switch()

    def build_panel(self):
        info = self.info
        self.loading, self.segment = False, None
        self.visit += 1  # ответы по прошлой ссылке больше не нужны
        self.body = self.receipt = self.set_aside = None
        self.scene = self.back_btn = None
        self.section_cache, self.section_jobs, self.image_cache = {}, set(), {}
        self.close_peek(back=False)
        panel = Stage(self)
        panel.setGeometry(self.panel_rect())
        self.panel, self.current = panel, None
        self.close_drawer()
        self.corners(False)
        self.videos = self.sheet_subs = None
        if info["kind"] == "playlist":
            return self.build_playlist(panel)
        video = info["kind"] == "video"
        page = QVBoxLayout(panel)
        page.setContentsMargins(24, 14, 24, 10)
        page.setSpacing(12)
        top = QHBoxLayout()
        close = IconButton("back", "Новая ссылка", filled=True)
        close.clicked.connect(self.go_home)
        self.back_btn = close
        top.addWidget(close)
        top.addSpacing(72)  # равновесие с каплями окна справа
        middle = QVBoxLayout()
        top.addLayout(middle, 1)
        top.addSpacing(112)  # место под капли окна
        page.addLayout(top)
        columns = QHBoxLayout()
        columns.setSpacing(18)

        # слева: постер и название
        left = QWidget()
        left.setFixedWidth(330)
        side = QVBoxLayout(left)
        side.setContentsMargins(0, 0, 0, 0)
        side.setSpacing(6)
        avatar = (info.get("profile") or {}).get("section") == "avatar"
        poster = Poster(1.0 if avatar else info.get("aspect"))
        self.left, self.side, self.poster = left, side, poster
        side.addStretch(0)
        side.addWidget(poster, 1000)
        side.addSpacing(8)
        side.addWidget(Title(info["title"]))
        duration = info.get("duration")
        extra = (f"{int(duration) // 60}:{int(duration) % 60:02d}" if video and duration else
                 "" if video else f"файлов: {len(info['items'])}")
        self.extra = label(" · ".join(x for x in (engine.platform_of(info["url"]), extra) if x),
                           "muted")
        side.addWidget(self.extra)
        before = caught.find(info["url"])
        if before:
            side.addSpacing(4)
            side.addWidget(CaughtCard(before, self.open_caught, self.show_caught))
        side.addStretch(0)
        columns.addWidget(left)
        poster.shaped.connect(lambda _: self.shape_panel())
        panel.poster = poster
        poster.glowed.connect(panel.update)

        # справа: выбор
        box = QVBoxLayout()
        box.setSpacing(8)
        columns.addLayout(box, 1)

        pictures = []
        self.pictures, self.tiles, self.choices, self.picked = [], {}, {}, {}
        self.mode_row, self.action = None, None
        self.gauge = self.weight = self.rate = self.sheet_subs = self.trim = None
        self.codec_row = None
        self.cue_cache, self.cue_jobs = {}, set()
        if video:
            pictures.append((poster, info.get("thumb")))
            self.choices["video"] = [(k, n, megabytes(v) if v else "") for k, n, v in info["qualities"]]
            keys = [c[0] for c in self.choices["video"]]
            preferred = self.settings.get("quality")
            self.picked["video"] = keys.index(preferred) if preferred in keys else 0
            modes = [("video", "Видео", "Видео")]
            if info.get("audio"):
                modes.append(("audio", "Звук", "Только звук"))
                keys = [k for k, _ in engine.AUDIO_FORMATS]
                saved = self.settings.get("audio_format")
                self.choices["audio"] = [(k, n, "") for k, n in engine.AUDIO_FORMATS]
                self.picked["audio"] = keys.index(saved if saved in keys else "mp3")
            if info.get("thumb"):
                modes.append(("thumb", "Обложка", "Обложка"))
                self.choices["thumb"] = [(k, n, "") for k, n in engine.THUMBS]
                keys = [k for k, _ in engine.THUMBS]
                saved = self.settings.get("thumb_format")
                self.picked["thumb"] = keys.index(saved) if saved in keys else 0
            tracks = info.get("subs") or []
            if tracks:  # перед обложкой; без дорожек кнопки нет вовсе
                spot = next((i for i, m in enumerate(modes) if m[0] == "thumb"), len(modes))
                modes.insert(spot, ("subs", "Субтитры", "Субтитры"))
            self.mode_row = ModeRow(modes, self.choose)
            self.tiles = self.mode_row.buttons
            middle.addWidget(self.mode_row)
            self.gauge = Levels()
            self.gauge.changed.connect(self.level_picked)
            self.rate = Choice()
            self.rate.changed.connect(self.rate_picked)
            box.addWidget(self.gauge, 20)
            box.addWidget(self.rate)
            box.addStretch(0)
            if (info.get("duration") or 0) >= 5:  # у эфиров и совсем коротких резать нечего
                self.trim = Trim(info["duration"])
                self.trim.changed.connect(lambda: self.choose(self.action))
                self.trim.hide()
            if tracks:
                self.sheet_subs = Sheet(tracks)
                self.sheet_subs.language.connect(self.sub_language)
                self.sheet_subs.format.connect(self.sub_format)
                saved = self.settings.get("sub_lang")
                self.sheet_subs.set_language(next(
                    (t["code"] for t in tracks if subs.base(t["code"]) == saved),
                    tracks[0]["code"]))
                self.sheet_subs.hide()
                box.insertWidget(0, self.sheet_subs, 100)
        else:
            pictures.append((poster, next((i["url"] for i in info["items"] if i["url"]), None)))
            profile = info.get("profile")
            if profile:
                self.add_sections(middle, profile)
                if not profile["note"]:
                    self.section_cache[profile["section"]] = info
            content = QWidget()
            self.content = QVBoxLayout(content)
            self.content.setContentsMargins(0, 0, 0, 0)
            self.content.setSpacing(10)
            box.addWidget(content, 1)
            self.all_btn = button("Снять все", "soft", self.toggle_all)
            self.all_btn.setMinimumWidth(130)
            box.addWidget(self.all_btn, 0, Qt.AlignHCenter)
            pictures += self.fill_section(info)

        page.addLayout(columns, 1)
        if self.trim:
            page.addWidget(self.trim)
        if video:
            self.weight = label("", "summary")
            self.weight.setAlignment(Qt.AlignCenter)
            self.weight.setFixedHeight(22)
            self.weight.setTextFormat(Qt.RichText)
            page.addWidget(self.weight)
            page.addWidget(self.make_codec_row())
        self.add_actions(page, info["url"])
        self.add_receipt(page, 1)
        self.choose("video" if video else "photos")
        self.shape_panel()
        page.activate()
        self.present(panel, pictures)

    def make_codec_row(self):
        self.codec_row = QWidget()
        inner = QVBoxLayout(self.codec_row)
        inner.setContentsMargins(0, 2, 0, 0)
        inner.setSpacing(5)
        self.codec = GlassSegmented([("compat", "Совместимый"), ("best", "Лучшее качество")],
                                    "best", 138, 34, track=True)
        self.codec.changed.connect(self.codec_picked)
        self.codec_note = label("", "muted")
        self.codec_note.setAlignment(Qt.AlignCenter)
        inner.addWidget(self.codec, 0, Qt.AlignHCenter)
        inner.addWidget(self.codec_note)
        self.codec_row.hide()
        return self.codec_row

    def add_actions(self, box, url=None):
        """Строка ошибки и капсула действий: общие для всех окон действий."""
        self.fail_text = Elided("", "bad")
        self.fail_text.setAlignment(Qt.AlignCenter)
        box.addWidget(self.fail_text)
        dock = Capsule()
        self.act = ActButton()
        self.act.setFixedSize(270 if url else 224, 44)
        self.act.clicked.connect(self.act_clicked)
        dock.add(self.act)
        self.cut_btn = None
        if url and self.trim:
            self.cut_btn = IconButton("scissors", "Вырезать фрагмент", 44)
            self.cut_btn.setCheckable(True)
            self.cut_btn.toggled.connect(
                lambda on: self.trim.choice.select("cut" if on else "all"))
            dock.add(self.cut_btn)
        self.open_btn = IconButton("open", "Открыть", 44)
        self.open_btn.clicked.connect(lambda: self.open_file(self.current))
        self.dir_btn = IconButton("folder", "Показать в папке", 44)
        self.dir_btn.clicked.connect(lambda: self.show_in_folder(self.current))
        self.new_btn = IconButton("back", "Новая ссылка", 44)
        self.new_btn.clicked.connect(self.go_home)
        dock.add(self.open_btn, self.dir_btn)
        if url:
            copy = IconButton("chain", "Скопировать ссылку", 44)
            copy.clicked.connect(
                lambda: (QApplication.clipboard().setText(url), copy.flash()))
            dock.add(copy)
            dock.divider()
            folder = IconButton("folder", "Папка загрузок", 44)
            folder.clicked.connect(self.open_folder)
            gear = IconButton("gear", "Настройки", 44)
            gear.clicked.connect(self.toggle_settings)
            dock.add(folder, gear)
        dock.add(self.new_btn)
        box.addWidget(dock, 0, Qt.AlignHCenter)

    def add_receipt(self, box, head):
        """Всё под переключателем уезжает в «тело»: после загрузки его сменяет «Квитанция»."""
        self.body = QWidget()
        inner = QVBoxLayout(self.body)
        inner.setContentsMargins(0, 0, 0, 0)
        inner.setSpacing(box.spacing())
        while box.count() > head:
            stretch = box.stretch(head)
            item = box.takeAt(head)
            if item.widget():
                inner.addWidget(item.widget(), stretch, item.alignment())
            elif item.layout():
                inner.addLayout(item.layout(), stretch)
            else:
                inner.addItem(item)
                inner.setStretch(inner.count() - 1, stretch)
        box.addWidget(self.body, 1)
        self.receipt = Receipt(self.panel)
        box.addWidget(self.receipt, 1)
        self.receipt.open_.connect(lambda: self.open_file(self.current))
        self.receipt.folder.connect(lambda: self.show_in_folder(self.current))
        self.receipt.squeeze.connect(lambda: self.squeeze_files(self.current))
        self.receipt.new.connect(self.go_home)
        self.receipt.other.connect(self.other_choice)
        self.receipt.send.connect(
            lambda: self.current and self.open_radar([f for f in self.current.files
                                                      if os.path.isfile(f)]))
        self.receipt.guessed.connect(self.receipt.estimate)
        receipt, poster = self.receipt, self.poster
        poster.glowed.connect(lambda: receipt.isVisible() and receipt.set_thumb(poster.pix))

    def other_choice(self):
        """Убрать квитанцию и вернуться к выбору качества."""
        self.set_aside = self.current
        self.sync()
        self.act.setFocus()

    def sync_receipt(self, task):
        if not self.receipt:
            return
        files = [f for f in task.files if os.path.isfile(f)] if task else []
        show = bool(task and task.status == "done" and files and task is not self.set_aside)
        if not show:
            self.receipt.hide()
            self.body.show()
            self.showcase(False)
            return
        duration = self.info.get("duration") if self.info["kind"] == "video" else None
        ext = Path(files[0]).suffix[1:].upper()
        meta = [f"файлов: {len(files)}" if len(files) > 1 else ext, task.label]
        if duration and self.action in ("video", "audio"):
            meta.append(clock(duration))
        folder = Path(files[0]).parent
        where = os.path.join(folder.parent.name, folder.name)
        meta.insert(0, engine.platform_of(self.info["url"]))
        packable = [f for f in files if compress.kind_of(f)]
        self.receipt.other_tile.setText(
            {"thumb": "Другой формат", "photos": "Выбрать другие",
             "subs": "Другие субтитры"}.get(self.action, "Другое качество"))
        self.body.hide()
        self.showcase(True)
        key = tuple(files)
        fresh = self.receipt.show_file(
            key, task.title, " · ".join(meta), where, total_size(files), self.poster.pix,
            bool(packable))
        if fresh:
            self.receipt.open_tile.setFocus()
            if len(packable) == 1 and len(files) == 1:
                self.guess_weight(self.receipt, key, packable[0])

    def showcase(self, on):
        """«Витрина»: левая колонка уходит, обложка размывается на весь фон."""
        self.left.setVisible(not on)
        self.panel.set_backdrop(on)

    def land_scene(self, scene):
        """Мозаика после загрузки улетает туда, где обложка стоит теперь."""
        receipt = self.receipt
        if not (receipt and receipt.isVisible() and not scene.items):
            return
        self.panel.layout().activate()

        def spot():
            rect = receipt.picture_rect().toRect()
            return QRect(receipt.mapTo(self.panel, rect.topLeft()), rect.size())

        scene.landing = spot
        scene.home = scene.poster_rect()

    def guess_weight(self, receipt, key, path):
        """Прикидка компрессора для плитки «Сжать»: считается в фоне."""
        k = self.compressor.k

        def work():
            try:
                size = int(compress.size_at(compress.load(path), k))
                receipt.guessed.emit(key, size)
            except Exception:  # прикидка не обязательна: плитка останется без цифры
                journal.note()

        threading.Thread(target=work, daemon=True).start()

    def squeeze_files(self, task):
        files = [f for f in task.files if compress.kind_of(f) and os.path.isfile(f)] if task else []
        if not files:
            return self.notice("Файл перемещён или удалён")
        if self.compressor.state == "work":
            return self.notice("Компрессор ещё занят прошлыми файлами")
        if self.compressor.state == "done":
            self.compressor.clear()
        self.take_files(COMPRESSOR, files)
        first = os.path.normcase(files[0])
        for index, entry in enumerate(self.compressor.entries):
            if os.path.normcase(entry.path) == first:
                self.compressor.select(index)
                break

    def build_playlist(self, panel):
        """Сверху обложки и название, посередине сетка роликов, внизу качество и капсула."""
        info = self.info
        page = QVBoxLayout(panel)
        page.setContentsMargins(24, 14, 24, 10)
        page.setSpacing(8)
        top = QHBoxLayout()
        close = IconButton("back", "Новая ссылка", filled=True)
        close.clicked.connect(self.go_home)
        self.back_btn = close
        top.addWidget(close)
        top.addSpacing(72)
        self.mode_row = ModeRow([("video", "Видео", "Видео"), ("audio", "Звук", "Только звук")],
                                self.choose)
        self.tiles = self.mode_row.buttons
        top.addWidget(self.mode_row, 1)
        top.addSpacing(112)
        page.addLayout(top)

        self.pictures, self.picked = [], {"video": 0, "audio": 0}
        self.size_label = self.trim = self.rate = None
        self.choices = {"video": [(k, n, "") for k, n in VIDEO],
                        "audio": [(k, n, "") for k, n in AUDIO]}
        self.action, self.weight, self.codec_row = None, None, None
        deck = self.poster = Deck()
        channel = info.get("channel")
        self.videos = self.video_list(info)
        deck.behind = self.videos.live()[1:4]
        panel.poster = deck
        deck.glowed.connect(panel.update)

        head = QHBoxLayout()
        head.setSpacing(14)
        head.addWidget(deck)
        words = QVBoxLayout()
        words.setSpacing(2)
        words.addStretch()
        words.addWidget(Elided(info["title"], "title"))
        self.meta = label("", "muted")
        words.addWidget(self.meta)
        words.addStretch()
        head.addLayout(words, 1)
        page.addLayout(head)
        self.tabs = None
        if channel:
            self.tabs = Segmented(engine.CHANNEL_TABS, channel["tab"], width=96, height=34,
                                  track=True)
            self.tabs.changed.connect(self.open_tab)
            page.addWidget(self.tabs, 0, Qt.AlignHCenter)
        line = QHBoxLayout()
        line.setContentsMargins(4, 0, 0, 0)
        self.count = label("", "muted")
        line.addWidget(self.count)
        line.addStretch()
        self.all_btn = button("", "soft", self.toggle_all)
        self.all_btn.setMinimumWidth(130)
        line.addWidget(self.all_btn)
        page.addLayout(line)
        self.lists = QStackedWidget()
        self.lists.addWidget(self.videos)
        self.tab_lists = {channel["tab"]: (info, self.videos)} if channel else {}
        page.addWidget(self.lists, 1)
        self.gauge = Choice()
        self.gauge.title, self.gauge.most = "Качество", 92.0
        self.gauge.changed.connect(self.level_picked)
        self.gauge.reveal(True)
        page.addWidget(self.gauge)
        self.add_actions(page, info["url"])

        # открыт тот же плейлист, что уже качается: показываем его настройки
        running = self.running_list()
        action = "video"
        preferred = self.settings.get("quality")
        saved = self.settings.get("audio_format")
        keys = [c[0] for c in self.choices["audio"]]
        self.picked["audio"] = keys.index(saved) if saved in keys else 0
        if running:
            preferred = running.quality
            for row in self.videos.rows:
                row.on = row.item["n"] in running.items
        for name, choices in self.choices.items():
            keys = [c[0] for c in choices]
            wanted = engine.split_audio(preferred)[0] or preferred
            if wanted in keys:
                self.picked[name] = keys.index(wanted)
                action = name if running else action
        self.choose(action)
        page.activate()
        self.present(panel, [(deck, info.get("thumb"))])

    def video_list(self, info):
        """Список роликов плейлиста или раздела канала. На канале сначала ничего не отмечено."""
        channel = info.get("channel")
        videos = VideoList(info["items"], lambda wanted: self.load_images(wanted, {}),
                           not channel, info.get("note") or "Тут пока пусто")
        running = next((t for t in self.tasks if t.url == info["url"] and t.playlist
                        and t.status == "run"), None)
        if running:
            for row in videos.rows:
                row.on = row.item["n"] in running.items
        videos.arrived.connect(lambda: self.poster.update())
        videos.toggled.connect(lambda: self.choose(self.action))
        return videos

    def open_tab(self, tab):
        """Другой раздел канала: из памяти или разбираем заново."""
        base = self.info["channel"]["base"]
        if tab in self.tab_lists:
            return self.show_tab(*self.tab_lists[tab])
        blank = {**self.info, "url": f"{base}/{tab}", "items": [], "thumb": "",
                 "channel": {"base": base, "tab": tab, "full": False}}
        self.loading = True
        waiting = self.video_list({**blank, "note": "Разглядываю раздел…"})
        self.lists.addWidget(waiting)
        self.show_tab(blank, waiting)
        if tab in self.section_jobs:
            return
        self.section_jobs.add(tab)
        visit, url, settings = self.visit, blank["url"], dict(self.settings)

        def work():
            try:
                info, error = healing.probe(url, settings), ""
            except Exception as exc:
                info, error = None, str(exc) or "Не получилось"
            self.bridge.section.emit(visit, tab, info, error)

        threading.Thread(target=work, daemon=True).start()

    def on_tab(self, tab, info, error):
        self.section_jobs.discard(tab)
        wanted = self.info["channel"]["tab"] == tab
        if info:
            videos = self.video_list(info)
            self.tab_lists[tab] = (info, videos)
        else:  # ошибку не запоминаем: повторный выбор раздела попробует ещё раз
            info = {**self.info, "note": error}
            videos = self.video_list({**info, "items": [], "note": error}) if wanted else None
        if videos:
            self.lists.addWidget(videos)
            if wanted:
                self.show_tab(info, videos)

    def show_tab(self, info, videos):
        self.info, self.videos = info, videos
        self.loading = info["channel"]["tab"] not in self.tab_lists and not info.get("note")
        self.lists.setCurrentWidget(videos)
        deck = self.poster
        deck.behind, deck.front = videos.live()[1:4], None
        deck.pix = deck.blur = QPixmap()
        deck.update()
        deck.glowed.emit()
        if info.get("thumb"):
            self.load_images([(deck, info["thumb"])], {})
        self.choose(self.action)

    def running_list(self):
        return next((t for t in self.tasks if t.url == self.info["url"] and t.playlist
                     and t.status == "run"), None)

    def present(self, panel, pictures):
        info = self.info

        def shown():
            if self.panel is panel:
                panel.show()
                self.act.setFocus()

        panel.show()  # раскладка должна рассчитаться до снимка
        panel.hide()
        self.reveal.run(panel, True, shown)
        self.drawer.raise_()
        self.sheet.raise_()
        self.raise_chrome()
        self.load_images(pictures, info.get("headers"))

    def load_images(self, pictures, headers):
        """Превью тянутся в несколько потоков и запоминаются до новой ссылки."""
        token, cache = self.token, self.image_cache
        wanted = {}
        for picture, link in pictures[:engine.HIGHLIGHTS_LIMIT + 1]:
            if link:
                wanted.setdefault(link, []).append(picture)
        queue = list(wanted.items())

        def load():
            while token == self.token:
                try:
                    link, targets = queue.pop(0)
                except IndexError:
                    return
                data = cache.get(link) or engine.fetch_image(link, headers)
                if data and token == self.token:
                    cache[link] = data
                    for picture in targets:
                        self.bridge.image.emit(picture, data)

        for _ in range(min(5, len(queue))):
            threading.Thread(target=load, daemon=True).start()

    # --- разделы профиля ----------------------------------------------
    def add_sections(self, box, profile):
        """Разделы профиля: публикации, хайлайты (или истории), аватар."""
        options = [tuple(s) for s in profile["sections"]]
        self.segment = row = ModeRow([(key, name, name) for key, name in options],
                                     lambda key: (row.select(key), self.open_section(key)))
        row.select(profile["section"])
        box.addWidget(row)

    def fill_section(self, info):
        """Заполняет середину правой колонки и возвращает, какие превью загрузить."""
        while self.content.count():
            widget = self.content.takeAt(0).widget()
            if widget:
                widget.hide()
                widget.deleteLater()
        profile = info.get("profile") or {}
        self.loading = bool(profile.get("loading"))
        self.pictures, wanted = [], []
        if self.loading:
            what = {"highlights": "Ныряю за хайлайтами", "stories": "Ловлю истории",
                    "avatar": "Ловлю аватар"}.get(profile["section"], "Ныряю за публикациями")
            self.content.addWidget(Loader(what, profile["section"] == "avatar"), 1)
            self.all_btn.hide()
            return wanted
        if profile.get("note"):
            self.content.addWidget(self.section_note(profile))
        for i, item in enumerate(info["items"]):
            caption = "▶" if item["video"] else ""
            group = item.get("group", "")
            if group:
                caption = group if len(group) <= 9 else group[:8].rstrip() + "…"
            picture = Picture(104, 104, caption, True, i + 1)
            if group:
                picture.setToolTip(group)
            picture.clicked.connect(lambda _=False: self.choose("photos"))
            self.pictures.append(picture)
            wanted.append((picture, item["url"]))
        self.size_label = None
        if profile.get("section") == "avatar" and len(self.pictures) == 1:
            self.content.addWidget(self.avatar_facts(), 1)
        else:
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            scroll.setWidget(Tiles(self.pictures))
            self.content.addWidget(scroll, 1)
        self.all_btn.setVisible(len(self.pictures) > 1)
        return wanted

    def avatar_facts(self):
        """Сам аватар уже крупно слева, поэтому справа только его размер."""
        holder = QWidget()
        self.pictures[0].setParent(holder)  # остаётся выбранным, но не рисуется
        self.pictures[0].hide()
        box = QVBoxLayout(holder)
        box.addStretch()
        self.size_label = label("", "weight")
        self.size_label.setAlignment(Qt.AlignCenter)
        self.size_label.setMinimumHeight(48)
        box.addWidget(self.size_label)
        note = label("Аватар в том размере, в каком его отдаёт площадка", "muted")
        note.setAlignment(Qt.AlignCenter)
        note.setWordWrap(True)
        box.addWidget(note)
        box.addStretch()
        return holder

    def show_size(self, picture, data):
        if picture is not self.poster or not getattr(self, "size_label", None):
            return
        image = QImage.fromData(data)
        if not image.isNull():
            self.size_label.setText(f"{image.width()} × {image.height()}")

    def section_note(self, profile):
        holder = QWidget()
        box = QVBoxLayout(holder)
        box.setContentsMargins(0, 0, 0, 0)
        note = label(profile["note"], "muted")
        note.setAlignment(Qt.AlignCenter)
        note.setWordWrap(True)
        box.addWidget(note)
        if profile["login"]:
            site = next(x[1] for x in cookiejar.SITES if x[0] == profile["platform"])
            row = QHBoxLayout()
            row.addStretch()
            row.addWidget(button("Войти в " + profile["platform"], "acc",
                                 lambda: self.open_browser(site)))
            row.addWidget(button("Проверить снова", "soft",
                                 lambda: self.open_section(self.segment.key())))
            row.addStretch()
            box.addLayout(row)
        return holder

    def show_section(self, info):
        """Меняет только содержимое: переключатель и кнопки остаются на месте."""
        self.info = info
        self.poster.reset(1.0 if info["profile"]["section"] == "avatar" else None)
        self.shape_panel()
        self.token += 1  # прошлые превью больше не нужны
        pictures = self.fill_section(info)
        first = next((i["url"] for i in info["items"] if i["url"]), None)
        if first:
            pictures.insert(0, (self.poster, first))
        count = "загрузка" if self.loading else f"файлов: {len(info['items'])}"
        self.extra.setText(f"{engine.platform_of(info['url'])} · {count}")
        self.current = None
        self.choose("photos")
        self.load_images(pictures, info.get("headers"))

    def section_info(self, key, **state):
        """Заготовка раздела без файлов: «грузится» или «не вышло»."""
        profile = self.info["profile"]
        profile = {**profile, "section": key, "note": "", "login": False, "loading": False,
                   **state}
        return dict(self.info, url=profile["base"] + key + "/", items=[], profile=profile)

    def open_section(self, key):
        profile = (self.info or {}).get("profile")
        if self.state != "sheet" or not profile or self.updating():
            return
        if key == profile["section"] and (self.loading or not profile["note"]):
            return
        if key in self.section_cache:
            return self.show_section(self.section_cache[key])
        self.show_section(self.section_info(key, loading=True))
        if key in self.section_jobs:  # уже грузится: просто ждём
            return
        self.section_jobs.add(key)
        visit, url, settings = self.visit, self.info["url"], dict(self.settings)

        def work():
            try:
                info, error = healing.probe(url, settings), ""
            except Exception as exc:
                info, error = None, str(exc) or "Не получилось"
            self.bridge.section.emit(visit, key, info, error)

        threading.Thread(target=work, daemon=True).start()

    def on_section(self, visit, key, info, error):
        QTimer.singleShot(1500, self.warm_probe)
        if visit != self.visit or self.state != "sheet":
            return
        if self.videos:
            return self.on_tab(key, info, error)
        self.section_jobs.discard(key)
        if not info:
            info = self.section_info(key, note=error, login=error.startswith(engine.NEED_LOGIN))
        if not info["profile"]["note"]:
            self.section_cache[key] = info
        if self.loading and self.info["profile"]["section"] == key:
            self.show_section(info)

    def shape_panel(self):
        """Кадр по формату: аватар квадратный, горизонтальный ролик широкий, прочее вертикально."""
        if not self.panel or self.videos:
            return
        aspect = self.poster.aspect
        profile = (self.info or {}).get("profile") or {}
        width = max(280, min(int(self.width() * .4), 400))
        room = max(150, self.height() - 330)
        if profile.get("section") == "avatar":
            height = min(width, room)
        elif aspect and aspect > WIDE:
            height = max(150, min(round(width / aspect), room))
        else:  # высокий кадр на всю высоту колонки
            self.left.setFixedWidth(width)
            self.poster.setMinimumHeight(150)
            self.poster.setMaximumHeight(16777215)
            for index, stretch in ((0, 0), (1, 1000), (self.side.count() - 1, 0)):
                self.side.setStretch(index, stretch)
            return
        self.left.setFixedWidth(width)
        self.poster.setFixedHeight(height)
        for index, stretch in ((0, 0), (1, 0), (self.side.count() - 1, 1)):
            self.side.setStretch(index, stretch)

    def level_picked(self, index):
        self.picked[self.action] = index
        if self.action == "video":
            self.set_option("quality", self.choices["video"][index][0])
        if self.action == "audio":
            self.set_option("audio_format", self.choices["audio"][index][0])
        if self.action == "thumb" and not self.videos:
            self.set_option("thumb_format", self.choices["thumb"][index][0])
        self.choose(self.action)

    # --- субтитры --------------------------------------------------------
    def sub_kind(self):
        kind = self.settings.get("sub_format")
        return kind if kind in dict(subs.FORMATS) else "srt"

    def sub_language(self, code):
        self.sheet_subs.set_language(code)
        self.set_option("sub_lang", subs.base(code))
        self.choose("subs")

    def sub_format(self, kind):
        self.set_option("sub_format", kind)
        self.choose("subs")

    def show_subs(self, on):
        """Лист занимает место колб и веса."""
        sheet = self.sheet_subs
        if not sheet:
            return
        for item in (self.gauge, self.weight):
            item.setVisible(not on)
        if on:
            self.rate.drop()
        sheet.setVisible(on)
        if not on:
            return
        paper, track = sheet.paper, sheet.track()
        paper.pix = self.poster.pix
        paper.set_format(self.sub_kind())
        code = track["code"]
        cues = self.cue_cache.get((self.info["url"], code))
        if (paper.title, paper.cues) != (track["name"], cues) or cues is None:
            paper.set_text(track["name"], cues)
        if cues is None and (self.info["url"], code) not in self.cue_jobs:
            self.load_cues(track)

    def load_cues(self, track):
        key = (self.info["url"], track["code"])
        self.cue_jobs.add(key)
        visit, settings, headers = self.visit, dict(self.settings), self.info.get("headers")

        def work():
            cues = engine.fetch_subtitles(track["url"], headers, settings)
            self.bridge.cues.emit(visit, track["code"], cues)

        threading.Thread(target=work, daemon=True).start()

    def on_cues(self, visit, code, cues):
        if visit != self.visit or not self.info:
            return
        key = (self.info["url"], code)
        self.cue_jobs.discard(key)
        self.cue_cache[key] = cues
        sheet = self.sheet_subs
        try:
            if sheet and self.action == "subs" and sheet.code == code:
                sheet.paper.set_text(sheet.track()["name"], cues)
        except RuntimeError:  # окно уже закрыто
            pass

    def audio_quality(self, name):
        """Формат вместе с запомненным для него битрейтом."""
        return engine.join_audio(name, self.settings.get(f"{name}_rate", ""))

    def rates_of(self, name):
        rates = engine.AUDIO_RATES.get(name, [])
        saved = self.settings.get(f"{name}_rate", engine.RATE_DEFAULT.get(name))
        if saved not in rates:
            saved = engine.RATE_DEFAULT.get(name)
        return rates, rates.index(saved) if rates else 0

    def video_boxes(self):
        """Контейнеры для этого ролика: WEBM только там, где есть такие дорожки."""
        webm = self.info.get("webm")
        # MOV не принимает VP9: прячем, если у ролика вообще нет H.264
        mov = self.info.get("h264_top") or not webm
        return [k for k, _ in engine.VIDEO_FORMATS
                if (k != "webm" or webm) and (k != "mov" or mov)]

    def video_box(self):
        saved = self.settings.get("video_format")
        return saved if saved in self.video_boxes() else "mp4"

    def box_notes(self, res):
        height = self.info.get("top", 0) if res == "best" else int(res)
        top = self.info.get("h264_top", 0)
        mov = f"до {top}p" if top and height > top else "для Apple"
        easy = self.codec_of(height) in ("", "H.264") or self.plain_top(res)
        notes = {"mp4": "везде" if easy else "для новых", "mkv": "всё внутри", "webm": "для веба", "mov": mov}
        return [notes[k] for k in self.video_boxes()]

    # --- кодек: совместимый или лучшее качество ---------------------------
    def height_of(self, res):
        return self.info.get("top", 0) if res == "best" else int(res)

    def codec_of(self, height):
        return (self.info.get("codecs") or {}).get(height, "")

    def codec_choice(self, res):
        """Высота, до которой у ролика есть H.264, если выбранная выше неё; иначе 0 — выбирать
        не из чего."""
        if self.videos or self.video_box() not in ("mp4", "mkv"):
            return 0
        plain = max((h for h, name in (self.info.get("codecs") or {}).items()
                     if name == "H.264"), default=0)
        height = self.height_of(res)
        return plain if height > plain and self.codec_of(height) else 0

    def plain_top(self, res):
        """Высота, которую качаем вместо выбранной: включён «Совместимый»."""
        return self.codec_choice(res) if self.settings.get("video_codec") == "compat" else 0

    def codec_picked(self, key):
        self.set_option("video_codec", key)
        self.choose("video")

    def show_codec(self):
        """Переключатель виден, только когда H.264 и выбранная высота расходятся."""
        res = self.choices["video"][self.picked["video"]][0] if self.action == "video" else ""
        plain = self.codec_choice(res) if res else 0
        self.codec_row.setVisible(bool(plain))
        if not plain:
            return
        key = "compat" if self.plain_top(res) else "best"
        if self.codec.key() != key:
            self.codec.blockSignals(True)
            self.codec.select(key)
            self.codec.blockSignals(False)
        height = self.height_of(res)
        self.codec_note.setText(
            f"H.264, {plain}p вместо {height}p: откроется почти на любом устройстве"
            if self.plain_top(res) else
            f"{height}p приходит в {self.codec_of(height)}: старые телевизоры, компьютеры "
            "и монтажные программы могут не открыть")

    def rate_picked(self, index):
        if self.action == "video":
            self.set_option("video_format", self.video_boxes()[index])
            return self.choose("video")
        name = self.choices["audio"][self.picked["audio"]][0]
        self.set_option(f"{name}_rate", engine.AUDIO_RATES[name][index])
        self.choose("audio")

    def on_image(self, picture, data):
        try:
            picture.load(data)
            if picture is self.poster and self.sheet_subs:
                self.sheet_subs.paper.pix = picture.pix
            self.late_cover(picture)
            self.show_size(picture, data)
        except RuntimeError:  # окно уже закрыто
            pass

    def late_cover(self, picture):
        """Картинка пришла после нажатия «Скачать»: дописываем её в список."""
        if not self.info or picture is not self.poster or picture.pix.isNull():
            return
        waiting = [t for t in self.tasks if t.url == self.info["url"] and not t.thumb]
        if waiting:
            path = save_thumb(self.info["url"], picture.pix)
            for task in waiting:
                task.thumb = path
            self.save()
            self.fill_drawer()

    def cut_now(self):
        """Отрезок для выбранного действия или None."""
        if self.trim and not self.videos and self.action in ("video", "audio"):
            return self.trim.cut()
        return None

    def selection(self):
        """(качество, номера файлов, подпись, ключ) для выбранного действия."""
        if self.videos:
            quality, name, _ = self.choices[self.action][self.picked[self.action]]
            items = [v["n"] for v in self.videos.chosen()]
            if self.action == "audio":
                quality = self.audio_quality(quality)
                name = audio_title(quality)
            title = f"{len(items)} {plural(len(items))} · {name}"
            return quality, items, title, f"list:{quality}:" + ",".join(map(str, items))
        if self.action == "subs":
            kind, code = self.sub_kind(), self.sheet_subs.code
            language = subs.base(code).upper()
            title = (f"Видео с субтитрами {language}" if kind == "in" else
                     f"Субтитры {language} · {dict(subs.FORMATS)[kind]}")
            quality = f"sub:{kind}:{code}"
            return quality, [], title, quality
        if self.action != "photos":
            quality, name, _ = self.choices[self.action][self.picked[self.action]]
            if self.action == "audio":
                quality = self.audio_quality(quality)
                name = audio_title(quality)
            if self.action == "video":
                box, plain = self.video_box(), self.plain_top(quality)
                if plain:   # та же загрузка, что и у этой высоты: H.264 там в приоритете
                    quality, name = str(plain), f"{plain}p"
                quality = engine.join_video(quality, box)
                if box != "mp4":
                    name += " · " + box.upper()
            cover = "Обложка" if quality == "thumb" else f"Обложка {name}"
            title = {"video": f"Видео {name}", "audio": f"Звук {name}", "thumb": cover}[self.action]
            cut = self.cut_now()
            if cut:  # каждый кусок — своя загрузка в списке
                span = f"{clock(cut[0])}–{clock(cut[1])}"
                return quality, [], f"{title} · {span}", f"{quality}|{cut[0]}-{cut[1]}"
            return quality, [], title, quality
        items = [p.index for p in self.pictures if p.isChecked()]
        profile = self.info.get("profile")
        name = dict(map(tuple, profile["sections"]))[profile["section"]] if profile else "Файлы"
        return "photos", items, f"{name}: {len(items)}", "photos:" + ",".join(map(str, items))

    def choose(self, action):
        switched = bool(self.mode_row) and self.action not in (None, action)
        self.action = action
        if self.mode_row:
            self.mode_row.select(action)
        if self.videos:  # вес зависит от отмеченных роликов
            seconds = sum(v["duration"] for v in self.videos.chosen())
            self.choices[action] = [(k, n, weight(
                self.audio_quality(k) if action == "audio" else k, seconds))
                                    for k, n, _ in self.choices[action]]
        if self.rate:  # вторая колба: битрейт у MP3 и M4A, формат файла у видео
            names, spot, notes = [], 0, []
            if action == "audio":
                rates, spot = self.rates_of(self.choices["audio"][self.picked["audio"]][0])
                names = [{"v0": "V0", "auto": "Авто"}.get(r, r) for r in rates]
            elif action == "video":
                boxes = self.video_boxes()
                names, spot = [b.upper() for b in boxes], boxes.index(self.video_box())
                notes = self.box_notes(self.choices["video"][self.picked["video"]][0])
            if names:
                self.rate.notes = notes
                if self.rate.names != names or self.rate.index != spot or not self.rate.level:
                    self.rate.set_levels(names, spot)
                self.rate.update()
            self.rate.title = "Битрейт" if action == "audio" else "Формат"
            if action == "video" and names:
                self.rate.notes = notes
            elif names:
                self.rate.notes = [{"V0": "переменный", "Авто": "без пережатия"}.get(n, "кбит/с")
                                   for n in names]
            self.rate.reveal(bool(names))
        if self.trim:
            cutting = action in ("video", "audio")
            self.trim.setVisible(cutting and self.trim.on())
            self.cut_btn.setVisible(cutting)
            self.cut_btn.setChecked(self.trim.on())
        share = self.trim.share() if self.trim and action == "video" else 1.0
        if self.gauge and action in self.choices:
            if action == "video" and not self.videos:  # фрагмент весит свою долю ролика
                self.choices[action] = [(k, n, megabytes(v * share) if v else "")
                                        for k, n, v in self.info["qualities"]]
            index = self.picked[action]
            names = [c[1] for c in self.choices[action]]
            if self.gauge.names != names or self.gauge.index != index or not self.gauge.level:
                self.gauge.set_levels(names, index, [c[2] for c in self.choices[action]])
            if isinstance(self.gauge, Levels):
                self.gauge.sizes = [c[2] for c in self.choices[action]]
                self.gauge.notes = ([AUDIO_NOTES[c[0]] for c in self.choices[action]]
                                    if action == "audio" else [])
                self.gauge.ranks = ([AUDIO_RANKS.get(c[0], 2) for c in self.choices[action]]
                                    if action == "audio" else [])
            if self.videos:  # под названием полосы: сколько примерно весит выбранное
                self.gauge.notes = [c[2] for c in self.choices[action]]
            self.gauge.update()
            if self.weight:
                size, shown = self.choices[action][index][2], self.choices[action][index][1]
                plain = self.plain_top(self.choices[action][index][0]) if action == "video" else 0
                if plain:
                    heavy = next((v for k, _, v in self.info["qualities"] if k == str(plain)), 0)
                    size, shown = megabytes(heavy * share) if heavy else "", f"{plain}p"
                if action == "audio":
                    quality = self.audio_quality(self.choices[action][index][0])
                    part = self.trim.share() if self.trim else 1.0
                    heavy = engine.audio_size(quality, (self.info.get("duration") or 0) * part,
                                              (self.info.get("audio_size") or 0) * part)
                    size = ("≈ " + megabytes(heavy)) if heavy else ""
                note = ""
                if action == "thumb":
                    note = ["открывается везде", "без потерь при сохранении", "лёгкий файл",
                            "как отдаёт сайт, без пережатия"][index]
                head = {"video": "Видео", "audio": "Звук", "thumb": "Обложка"}[action]
                tail = size or note or "вес неизвестен"
                cut = self.cut_now()
                if cut:
                    tail = f"фрагмент {clock(cut[1] - cut[0])} · {tail}"
                self.weight.setText(
                    f"<b>{head} {shown}</b>"
                    f"<span style='color:{T['mu']}'> · {tail}</span>")
        if action == "photos":
            self.all_btn.setText("Снять все" if all(p.isChecked() for p in self.pictures)
                                 else "Выбрать все")
        key = self.selection()[3]
        same = next((t for t in self.tasks if t.url == self.info["url"] and t.key == key
                     and (t.status == "run" or (t.status == "done" and t.files
                                                and all(map(os.path.isfile, t.files))))), None)
        if self.videos:
            same = self.running_list() or same
        self.current = same
        self.sync()
        if self.codec_row:
            self.show_codec()
        self.show_subs(action == "subs")
        if switched:
            self.appear()

    def appear(self):
        """Новые подписи всплывают, пока капля перетекает к своей кнопке."""
        labels = [item for item in (self.weight,) if item]
        effects = []
        for item in labels:
            effect = QGraphicsOpacityEffect(item)
            item.setGraphicsEffect(effect)
            effects.append(effect)
        gauge, act, panel = self.gauge, self.act, self.panel

        def step(v):
            if self.panel is not panel:
                return
            for effect in effects:
                try:
                    effect.setOpacity(v)
                except RuntimeError:  # уже заменён следующим переключением
                    pass
            gauge.appear = act.appear = v
            gauge.update()
            act.update()

        def done():
            if self.panel is panel:
                for item in labels:
                    item.setGraphicsEffect(None)

        if getattr(self, "appear_anim", None):
            try:
                self.appear_anim.stop()
            except RuntimeError:
                pass
        step(0.0)
        self.appear_anim = animate(self, 0.0, 1.0, 420, step, done=done)

    def toggle_all(self):
        if self.videos:
            return self.videos.set_all(len(self.videos.chosen()) < len(self.videos.live()))
        on = not all(p.isChecked() for p in self.pictures)
        for picture in self.pictures:
            picture.setChecked(on)
        self.choose("photos")

    def sync(self):
        """Приводит кнопку действия в соответствие с загрузкой."""
        if self.state != "sheet" or not self.panel:
            return
        if self.drive_scene():
            return  # мозаика ещё доигрывает: итог покажется, когда она уйдёт
        if self.videos:
            return self.sync_playlist()
        if self.loading:
            self.act.setEnabled(False)
            self.act.set_state("ready", "Разглядываю…")
            for item in (self.open_btn, self.dir_btn, self.new_btn, self.fail_text):
                item.hide()
            return
        task = self.current
        quality, items, _, _ = self.selection()
        self.act.setEnabled(True)
        if task is None:
            text = {"video": "Скачать видео", "audio": "Скачать звук", "thumb": "Скачать обложку",
                    "subs": "Скачать субтитры",
                    "photos": f"Скачать выбранные: {len(items)}"}[self.action]
            if self.action == "subs":
                kind, code = subs.split_quality(quality)
                language = subs.base(code).upper()
                name = "текст" if kind == "txt" else dict(subs.FORMATS)[kind]
                text = (f"Скачать видео с субтитрами · {language}" if kind == "in" else
                        f"Скачать {name} · {language}")
            if self.action == "video" and engine.split_video(quality)[1] not in ("", "mp4"):
                text += " · " + engine.split_video(quality)[1].upper()
            if self.action == "thumb" and quality != "thumb":
                end = quality.partition("-")[2]
                text += " · " + ("оригинал" if end == "orig" else end.upper())
            if self.action == "audio":
                title = audio_title(quality)
                text = "Скачать " + ("оригинал" if quality == "orig" else title)
            if self.cut_now():
                text = text.replace("Скачать ", "Скачать фрагмент · ", 1)
            if self.action == "photos" and not items:
                text = "Выбери хотя бы один файл" if self.pictures else "Тут нечего скачивать"
                self.act.setEnabled(False)
            self.act.set_state("ready", text)
        elif task.status == "run":
            self.act.run(task.progress, task.stage, task.note)
            self.act.setToolTip(task.detail)
        elif task.status == "done":
            self.act.set_state("ready", "Скачать ещё раз")
        elif task.status == "error":
            self.act.set_state("error", "Не вышло. Ещё раз")
            self.act.setToolTip(task.message)
        else:
            self.act.set_state("ready", "Скачать ещё раз")
        if task is None or task.status != "error":
            if task is None or task.status != "run":
                self.act.setToolTip("")
        done = bool(task and task.status == "done")
        busy = bool(task and task.status == "run")
        for tube in (self.gauge, self.rate):
            if tube:
                tube.done, tube.busy = done, busy
        self.shine(busy)
        self.sync_receipt(task)
        self.open_btn.setVisible(done)
        self.dir_btn.setVisible(done)
        self.new_btn.setVisible(bool(task))
        failed = bool(task and task.status == "error")
        self.fail_text.setVisible(failed)
        self.fail_text.set(task.message if failed else "")

    # --- сцена долгой загрузки -------------------------------------------------
    def drive_scene(self):
        """Открывает, доигрывает и убирает «Сборку». True: с итогом пока подождать."""
        task, scene = self.current, self.scene
        if scene is not None and scene.task is not task:
            self.close_scene()
            scene = None
        if scene is not None:
            if scene.leaving is not None:
                if task.status == "run":  # новая попытка того же файла
                    self.close_scene()
                return False
            if task.status == "done":
                scene.finish()
                return True
            if task.status != "run":
                scene.drop()
            return False
        if task and not self.loading and worth(task, bool(self.videos)):
            self.open_scene(task)
        return False

    def open_scene(self, task):
        items = []
        if self.videos:
            rows = {row.item["n"]: row for row in self.videos.rows}
            items = [(n, rows[n].item["title"], lambda row=rows[n]: row.pix)
                     for n in task.items if n in rows]
        scene = Scene(self.panel, task, self.poster, engine.platform_of(self.info["url"]), items)
        scene.leave.connect(lambda: self.scene_leaves(scene))
        scene.destroyed.connect(lambda: self.scene_gone(scene))
        self.scene = scene
        if self.back_btn:
            self.back_btn.raise_()

    def scene_leaves(self, scene):
        if self.scene is not scene:
            return
        self.sync()
        self.land_scene(scene)
        scene.raise_()
        if self.back_btn:
            self.back_btn.raise_()

    def scene_gone(self, scene):
        if self.scene is scene:
            self.scene = None

    def close_scene(self):
        scene, self.scene = self.scene, None
        if scene is not None:
            scene.timer.stop()
            scene.hide()
            scene.deleteLater()

    def shine(self, on):
        """Блик по крупному весу, пока идёт загрузка."""
        if not self.weight:
            return
        light = self.weight.findChild(Shine)
        if not light and on:
            light = Shine(self.weight)
        if light:
            light.set_on(on)

    def sync_playlist(self):
        task, videos = self.current, self.videos
        _, items, _, _ = self.selection()
        running = bool(task and task.status == "run")
        done = bool(task and task.status == "done")
        partial = done and bool(task.message)
        marks = task.marks if task else {}
        videos.show_marks(marks, running)
        active = next((n for n, m in marks.items() if m[0] == "run"), None) if running else None
        videos.follow(active)
        self.poster.set_front(next((r for r in videos.rows if r.item["n"] == active), None))
        self.act.setEnabled(True)
        self.act.setToolTip("")
        if running:
            at, count = task.step or (1, len(task.items))
            self.act.run(task.progress, task.stage, task.note,
                         f"Качаю {at} из {count} · отменить")
            self.act.setToolTip(task.detail)
        elif partial:
            failed = sum(m[0] == "fail" for m in marks.values())
            self.act.set_state("error", f"Не скачались: {failed} · повторить" if failed
                               else "Повторить неудачные")
            self.act.setToolTip(task.message)
        elif done:
            self.act.set_state("done", "Открыть папку")
        elif task and task.status == "error":
            self.act.set_state("error", "Не вышло. Ещё раз")
            self.act.setToolTip(task.message)
        elif not items:
            self.act.setEnabled(False)
            self.act.set_state("ready", "Разглядываю…" if self.loading else "Отметь ролики")
        else:
            again = "Скачать ещё раз" if task else f"Скачать {len(items)} {plural(len(items))}"
            self.act.set_state("ready", again)
        self.gauge.done, self.gauge.busy = done and not partial, running
        self.gauge.setEnabled(not running)
        self.mode_row.setEnabled(not running)
        self.all_btn.setEnabled(not running and bool(videos.live()))
        live = videos.live()
        self.all_btn.setText("Снять все" if live and len(items) == len(live) else "Выбрать все")
        self.count.setText(f"Выбрано {len(items)} из {len(live)}")
        total = len(videos.rows)
        seconds = sum(v["duration"] for v in videos.chosen())
        channel = self.info.get("channel")
        if channel:
            head = (f"Канал · свежие {total}" if channel["full"] else
                    f"Канал · {total} {plural(total)}") if total else "Канал YouTube"
        else:
            head = f"YouTube · {total} {plural(total)}"
        self.meta.setText(head + (f" · выбрано на {clock(seconds)}" if seconds else ""))
        self.open_btn.hide()
        self.dir_btn.setVisible(partial and bool(task.files))
        self.new_btn.setVisible(bool(task) and not running)
        failed = bool(task and (task.status == "error" or partial))
        self.fail_text.setVisible(failed and not partial)
        self.fail_text.set(task.message if failed else "")

    def act_clicked(self):
        task = self.current
        if task and task.status == "run":
            task.stop()
            return
        if self.videos and task and task.status == "done" and not task.message:
            return self.show_in_folder(task)
        if self.updating():
            return
        quality, items, text, key = self.selection()
        if (quality == "photos" or self.videos) and not items:
            return
        extra = {}
        if self.cut_now():
            extra["cut"] = self.cut_now()
        title = self.info["title"]
        channel = self.info.get("channel") if self.videos else None
        if channel and channel["tab"] != "videos":
            title += " · " + dict(engine.CHANNEL_TABS)[channel["tab"]]
        if self.videos:
            extra["playlist"] = {
                "title": title, "total": len(self.videos.rows), "numbered": not channel,
                "videos": [{"n": v["n"], "url": v["url"], "title": v["title"]}
                           for v in self.videos.chosen()]}
        # прежнюю неудачную попытку заменяем
        for old in [t for t in self.tasks if t.url == self.info["url"] and t.key == key
                    and t.status != "run"]:
            self.tasks.remove(old)
        self.set_aside = None
        task = self.watch(Task({**extra, "url": self.info["url"], "title": title,
                                "label": text, "key": key,
                                "thumb": save_thumb(self.info["url"], self.cover_for(items))}))
        self.tasks.insert(0, task)
        self.current = task
        task.art = QPixmap(self.cover_for(items))
        if self.videos:
            task.rows_art = {row.item["n"]: row.pix for row in self.videos.rows}
        task.start(quality, items, self.settings)

    def go_home(self):
        if self.state == "home":
            return
        self.token += 1
        panel, self.panel = self.panel, None
        was_sheet = self.state == "sheet"
        self.state = "home"
        self.current = None
        self.corners(True)
        self.ghost = None
        self.update()
        self.input.clear()
        self.error.setText("")
        self.smart_rest()
        self.drop_y, self.drop_scale = 0.0, 1.0
        if was_sheet and panel:
            self.reveal.stop()
            panel.hide()
            self.reveal.run(panel, False, panel.deleteLater)
            self.raise_chrome()
        elif panel:
            panel.deleteLater()
        animate(self, 0.0, 1.0, 600, lambda v: setattr(self, "drop_scale", v), QEasingCurve.OutBack)
        self.home_to(1)
        self.phrase_index = (self.phrase_index + 1) % len(PHRASES)
        if self.section:
            self.phrase.show_text(SECTION_PHRASES[self.section])
        elif not self.settings.get("smart"):
            self.phrase.show_text(PHRASES[self.phrase_index])
        self.input.setFocus()

    def escape(self):
        if self.taskdock.opened:
            return self.taskdock.close_panel()
        if self.after.escape():
            return
        if not self.radar.isHidden():
            if not self.radar.paste_sheet.isHidden():
                return self.radar.paste_sheet.dismiss()
            return self.radar.tuck()
        if not self.phone_page.isHidden():
            return self.phone_page.tuck()
        if self.logout_veil:
            if not self.logout_veil.running:
                self.logout_veil.dismiss()
        elif self.about.shown:
            self.about.dismiss()
        elif self.logins.shown:
            self.logins.dismiss()
        elif self.sheet.opened:
            self.sheet.set_open(False)
            self.logins.dismiss()
        elif self.drawer.opened:
            self.close_drawer()
        elif self.peek:
            self.close_peek()
        elif self.state == "home" and self.section == TOOLS and self.tools.deep():
            self.tools.escape()
        elif self.state == "home" and self.section != TOOLS:
            self.go_back()
        else:
            self.go_home()

    # --- загрузки и улов ------------------------------------------------
    # --- ссылки из буфера ------------------------------------------------
    def tray_ready(self):
        return QSystemTrayIcon.isSystemTrayAvailable()

    def set_catch(self, on):
        if on and not self.tray_ready():
            self.clip_note.setText("В этой системе нет трея: включить не получится.")
            self.tray_switch.setChecked(False)
            return
        self.set_option("clip", on)
        for switch in (self.link_switch, self.shot_switch):
            switch.setEnabled(bool(on))
        self.catch_links(on)

    def set_tray_icon(self, key):
        self.set_option("tray_icon", key)
        self.paint_tray()

    def tray_tone(self):
        """Цвет значка в трее: фирменный или тот же акцент, что у программы."""
        return T["ac"] if self.settings.get("tray_sync") else None

    def set_ai_ready(self, on):
        self.set_option(llm_ready.KEY, bool(on))
        self.ai_keeper.switched(bool(on))

    def set_tray_sync(self, on):
        self.set_option("tray_sync", bool(on))
        self.tray_pick.tint(self.tray_tone())
        self.paint_tray()

    def paint_tray(self):
        """Выбранный значок; с кружком, когда вышла новая версия."""
        if not getattr(self, "tray", None):
            return
        update = bool(self.release) and not self.hushed()
        self.tray.icon.setIcon(trayicon.make(self.settings.get("tray_icon"), update, self.tray_tone()))
        self.tray.update_name = self.release["version"] if update else ""
        self.tray.update_stage = self.stage
        self.tray.refresh()

    def set_autostart(self, on):
        try:
            clip.set_autostart(on, background.boot_args(self.settings))
        except OSError:
            self.clip_note.setText("Система не дала изменить автозапуск.")
            self.auto_switch.blockSignals(True)
            self.auto_switch.setChecked(not on)
            self.auto_switch.slide(not on)
            self.auto_switch.blockSignals(False)
            return
        self.set_option("autostart", on)

    def screen_qr(self):
        """Из трея: обвести QR-код на экране."""
        self.wake()
        self.tools.open("qr")
        page = self.tools.pages.get("qr")
        if page is not None:
            page.capture()

    def catch_links(self, on):
        """Трей, слежение за буфером и режим «крестик прячет окно»."""
        app = QApplication.instance()
        if on and self.tray_ready():
            if not self.tray:
                self.tray = clip.Tray(make_icon(), self)
                self.tray.status = self.work_status
                self.tray.stop.connect(self.stop_all)
                self.tray.shots.connect(self.set_shots)
                self.tray.recording = self.recording
                self.tray.record.connect(self.tray_record)
                self.tray.screen_qr.connect(self.screen_qr)
                self.tray.update.connect(self.tray_update)
                self.tray.set_shots(bool(self.settings.get("shots", True)))
                self.tray.links.connect(self.set_links)
                self.tray.set_links(bool(self.settings.get("links", True)))
                self.paint_tray()
                self.tray.show_window.connect(self.wake)
                self.tray.can_lock = core_lock.enabled
                self.tray.lock.connect(lambda: self.guard.lock())
                self.tray.quit.connect(self.ask_quit)
                self.watcher = clip.Watcher(self)
                self.watcher.found.connect(self.offer_link)
                self.watcher.shots = bool(self.settings.get("shots", True))
                self.watcher.links = bool(self.settings.get("links", True))
                self.watcher.shot.connect(self.offer_shot)
                self.card = ShotCard()
                self.card.open_file.connect(self.open_path)
                self.card.show_folder.connect(self.show_path)
                self.card.compress.connect(self.compress_shot)
                self.card.chosen.connect(lambda kind: self.set_option("shot_format", kind))
                self.drop = clip.make_drop()
                self.drop.download.connect(self.drop_download)
                self.drop.open_app.connect(self.drop_open)
                self.drop.open_file.connect(lambda: self.open_file(self.drop_task))
                self.drop.show_file.connect(lambda: self.show_in_folder(self.drop_task))
                self.drop.send_file.connect(self.drop_to_phone)
                self.drop.save_cover.connect(self.drop_cover)
                self.drop.closed.connect(self.drop_closed)
                self.drop.nest = lambda: self.tray.icon.geometry() if self.tray else None
                self.ensure_server()
                if isinstance(app, clip.App):
                    app.on_quit = lambda: setattr(self, "quitting", True)
            self.tray.icon.show()
            self.watcher.set_on(True)
            app.setQuitOnLastWindowClosed(False)
        elif self.tray:
            self.watcher.set_on(False)
            self.drop.vanish()
            self.card.vanish()
            self.card.deleteLater()
            self.card = None
            self.tray.icon.hide()
            self.watcher.deleteLater()
            self.tray.deleteLater()
            self.drop.deleteLater()
            self.tray = self.drop = self.watcher = None
            app.setQuitOnLastWindowClosed(True)
            if not self.isVisible():
                self.wake()

    def work_status(self):
        """Для трея: («Качаю 2», доля) или None, когда делать нечего."""
        loads = [t.progress for t in self.tasks if t.status == "run"]
        groups = [("Качаю", loads)] if loads else []
        for word, screen, stage in (("Конвертирую", self.converter, "stage"),
                                    ("Сжимаю", self.compressor, "report")):
            if screen.state == "work":
                units = getattr(screen, stage).units
                groups.append((word, [1.0 if u.state in ("done", "fail") else u.progress
                                      for u in units]))
        if self.tools.working():
            groups.append(("Обрабатываю", self.tools.status()))
        parts = [part for _, group in groups for part in group]
        if not parts:
            return None
        word = groups[0][0] if len(groups) == 1 else "Работаю"
        count = f" {len(parts)}" if len(parts) > 1 else ""
        return word + count, sum(parts) / len(parts)

    def start_stats(self):
        """Отправка статистики: вскоре после запуска, дальше раз в четверть часа."""
        self.stats_timer = QTimer(self)
        self.stats_timer.timeout.connect(stats.flush_soon)
        self.stats_timer.start(stats.EVERY)
        QTimer.singleShot(8000, stats.flush_soon)

    def set_stats(self, on):
        stats.set_enabled(on)
        self.stats_switch.set_note(stats_note(on))
        stats.flush_soon()

    def stop_all(self):
        stats.track("app.stop_all")
        for task in self.tasks:
            task.stop()
        self.converter.cancel()
        self.compressor.cancel()
        self.tools.cancel()

    # --- скриншот из буфера -----------------------------------------------
    def show_catch(self, switch, on):
        """Тумблер в настройках повторяет то, что выбрано в меню значка."""
        if switch.isChecked() != on:
            switch.blockSignals(True)
            switch.setChecked(on)
            switch.blockSignals(False)
            switch.slide(on)

    def set_shots(self, on):
        self.set_option("shots", on)
        self.show_catch(self.shot_switch, on)
        if self.tray:
            self.tray.set_shots(on)
        if self.watcher:
            self.watcher.shots = on
        if not on and self.card:
            self.card.vanish()

    def set_links(self, on):
        """Трей или настройки: ловля ссылок выключается, а программа остаётся в трее."""
        self.set_option("links", on)
        self.show_catch(self.link_switch, on)
        if self.tray:
            self.tray.set_links(on)
            self.tray.refresh()
        if self.watcher:
            self.watcher.links = on
        if not on and self.drop:
            self.drop.dismiss()

    def offer_shot(self, image):
        if self.card and not self.installing:
            stats.track("shot.offer")
            self.card.offer(image, self.settings["folder"],
                            self.settings.get("shot_format", "png"))

    def show_path(self, path):
        if os.path.exists(path):
            self.reveal_path(Path(path))

    def compress_shot(self, path):
        self.wake()
        self.skip_intro()
        self.sheet.set_open(False)
        self.logins.dismiss()
        self.close_drawer()
        self.go_home()
        self.take_files(COMPRESSOR, [path])

    def ensure_server(self):
        """Повторный запуск и меню Проводника обращаются к уже открытой копии."""
        if self.server:
            self.server.close()
            self.server.deleteLater()
        self.server = clip.listen(self, self.message)

    def message(self, data):
        """«Открой окно» или файлы из меню Проводника: они приходят по одному."""
        wanted = shellmenu.unpack(data)
        if not wanted:
            return self.wake()
        section, paths = wanted
        if section in (shellmenu.VIEW, shellmenu.PACK, shellmenu.EXTRACT):
            return self.view(paths, section)
        self.handed.setdefault(section, []).extend(paths)
        self.hand.start(HANDOVER)

    def recording(self):
        page = self.tools.pages.get("record")
        return bool(page and page.state in ("wait", "rec"))

    def tray_record(self):
        """Из трея: идущую запись остановить, иначе показать окно записи с предпросмотром."""
        if self.recording():
            return self.tools.pages["record"].toggle()
        self.wake()
        self.skip_intro()
        if self.gate or self.guard.locked():
            return
        self.close_drawer()
        self.sheet.set_open(False)
        self.logins.dismiss()
        self.radar.tuck()
        self.phone_page.tuck()
        if self.state != "home":
            self.go_home()
        self.open_target("record")

    def start_torrents(self):
        """Движок торрентов один на программу; None, если модуль не загрузился."""
        if self.torrents is None:
            try:
                from .torrent.service import Service
                self.torrents = Service(self)
            except Exception:
                return None
            self.torrents.finished.connect(self.torrent_ready)
        return self.torrents

    def torrent_ready(self, name):
        if self.tray:
            self.tray.icon.showMessage("Торрент", f"Скачано: {name}")

    def resume_torrents(self):
        """С прошлого раза остались загрузки — продолжаем сами."""
        folder = os.path.join(str(store.data_dir()), "torrents")     # сам движок открываем, только если он нужен
        try:
            waiting = any(name.endswith(".resume") for name in os.listdir(folder))
        except OSError:
            return
        if waiting and not self.gate:
            self.start_torrents()

    def view(self, paths, section=shellmenu.VIEW):
        """Открыть файл в своём окне; главное окно не трогаем."""
        if self.gate:  # сначала условия, файл подождёт
            self.pending_view.append((section, list(paths)))
            return self.wake()
        if section == shellmenu.PACK:  # Проводник шлёт по одному: собираем пачку
            self.packing.extend(paths)
            if len(self.packing) == len(paths):
                QTimer.singleShot(HANDOVER, self.pack_handed)
            return
        for path in paths:
            kind = viewers.kind_of(path)
            if not kind:
                continue
            stats.track("tool.view_" + kind)
            if section == shellmenu.EXTRACT and kind == "archive":
                viewers.open_viewer(self, kind).unpack_now(path)
            else:
                viewers.open_viewer(self, kind, path)

    def pack_handed(self):
        paths, self.packing = self.packing, []
        stats.track("tool.view_archive")
        viewers.open_viewer(self, "archive").pack(sorted(dict.fromkeys(paths), key=natural))

    def close_viewers(self):
        """False, если какой-то просмотрщик не хочет закрываться (несохранённый PDF)."""
        return all(window.close() for window in list(self.viewers.values())
                   if window.isVisible() or getattr(window, "mini", None))

    def take_handed(self):
        batches, self.handed = self.handed, {}
        tucked = not self.isVisible()  # жили в трее: после отправки туда и вернёмся
        self.wake()
        self.skip_intro()
        self.close_drawer()
        self.sheet.set_open(False)
        self.logins.dismiss()
        phone = batches.pop(shellmenu.PHONE, None)
        if batches:
            self.radar.tuck()
            self.phone_page.tuck()
        for section, paths in batches.items():
            if self.section_screen(section).state == "work":
                self.set_section(section)
                self.notice("Ещё занят прошлыми файлами, добавь их чуть позже")
                continue
            if self.state != "home":
                self.go_home()
            order = {os.path.normcase(p): p for p in sorted(paths, key=natural)}
            self.take_files(section, list(order.values()))
        if phone:  # «Drop» из меню: радар поверх всего
            self.open_radar(sorted(dict.fromkeys(phone), key=natural), errand=True,
                            hide_after=tucked and not batches and bool(self.tray))

    def wake(self):
        if self.drop:
            self.drop.dismiss()
        if self.isMinimized():
            self.showMaximized() if self.windowState() & Qt.WindowMaximized else self.showNormal()
        self.show()
        self.raise_()
        self.activateWindow()
        if self.state == "home":
            self.focus_main()
        # открыли окно: заодно смотрим обновление, но не чаще раза в минуту
        if appupdate.enabled() and time.monotonic() - self.release_checked >= 60:
            self.check_release()

    def ask_quit(self):
        """«Выйти» в трее: если что-то делается, сначала показываем что и переспрашиваем."""
        from . import leaving
        try:
            running = taskdock.collect(self)
        except Exception:
            running = []                # не смогли посчитать — человека в программе не запираем
        if not running:
            return self.really_quit()
        window = getattr(self, "leaving", None)
        if window is not None and window.isVisible():
            window.raise_()
            return window.activateWindow()
        self.leaving = leaving.Leaving(lambda: taskdock.collect(self), self.really_quit)
        self.leaving.ask()

    def start_again(self):
        """Перезапуск ради нового масштаба. Идёт работа — сначала спросим, как при выходе."""
        def go():
            self.no_light = True
            scale.relaunch()
            self.really_quit()
        busy = [e for e in taskdock.collect(self)]
        if busy:
            return prefs.Confirm(self.sheet, "Перезапустить сейчас?", ["Незаконченная работа прервётся, новый размер включится сразу."], go)
        go()

    def really_quit(self):
        self.quitting = True
        app = QApplication.instance()
        visible = self.isVisible()
        app.setQuitOnLastWindowClosed(True)
        self.close()
        if not visible:
            app.quit()

    def offer_link(self, url):
        stats.track("clip.offer")
        if self.missing or self.updating() or self.installing:
            return
        if self.drop.state == "load":  # прошлая ещё качается: она уже в «Улове»
            self.drop_task = None
        self.drop_task, self.drop_info = None, None
        self.drop.offer(url)
        settings = dict(self.settings)

        def work():
            try:
                info, error = healing.probe(url, settings), ""
            except Exception as exc:
                info, error = None, str(exc) or "Не получилось"
            try:
                self.bridge.offered.emit(url, info, error)
                items = (info or {}).get("items") or []
                link = info and (info.get("thumb") or (items[0].get("url") if items else None))
                if link:
                    data = engine.fetch_image(link, info.get("headers"))
                    if data:
                        self.bridge.offer_cover.emit(url, data)
            except RuntimeError:  # программу уже закрыли
                pass

        threading.Thread(target=work, daemon=True).start()

    def on_offered(self, url, info, error):
        QTimer.singleShot(1500, self.warm_probe)
        if not self.drop or self.drop.url != url or self.drop.state != "look":
            return
        if not info:
            return self.drop.fail(error)
        self.drop_info = info
        self.drop.fill(info, self.settings)

    def on_offer_cover(self, url, data):
        if self.drop and self.drop.url == url:
            self.drop.set_cover(data)
            if self.drop_task:
                CatchCover(self, self.drop_task).load(data)

    def drop_download(self, quality, items, title):
        stats.track("clip.accept")
        info = self.drop_info
        url = info["url"]
        task = next((t for t in self.tasks
                     if t.url == url and t.key == quality and t.status == "run"), None)
        if not task:
            for old in [t for t in self.tasks if t.url == url and t.key == quality]:
                self.tasks.remove(old)
            task = self.watch(Task({"url": url, "title": info["title"], "label": title,
                                    "key": quality, "thumb": ""}))
            self.tasks.insert(0, task)
            self.drop_task = task
            task.start(quality, items, self.settings)
            if not self.drop.cover.isNull():
                task.thumb = save_thumb(url, self.drop.cover)
                self.save()
        self.drop_task = task
        self.drop_sync()

    def drop_sync(self):
        task = self.drop_task
        if not self.drop or not task or self.drop.state == "gone":
            return
        if task.status == "run":
            self.drop.run(task.progress)
        elif task.status == "done":
            self.drop.done()
        elif task.status == "error":
            self.drop.fail(task.message)
        else:
            self.drop.dismiss()

    def drop_closed(self):
        if self.drop_task and self.drop_task.status != "run":
            self.drop_task = None

    def drop_to_phone(self):
        files = list(self.drop_task.files) if self.drop_task else []
        self.wake()
        self.to_phone(files)

    def drop_cover(self):
        """Обложка пойманной ссылки — отдельной картинкой в папку загрузок."""
        title = (self.drop_info or {}).get("title") or "Обложка"
        name = "".join(c for c in title if c.isalnum() or c in " -_").strip()[:80] or "Обложка"
        folder = Path(self.settings["folder"])
        target, n = folder / f"{name} обложка.jpg", 2
        while target.exists():
            target, n = folder / f"{name} обложка {n}.jpg", n + 1
        try:
            folder.mkdir(parents=True, exist_ok=True)
            if not self.drop.cover.save(str(target), "JPG", 95):
                raise OSError
        except OSError:
            self.drop.saved = False
            self.drop.update()

    def drop_open(self, url):
        """Из капли в программу: та же ссылка в обычном окне действий."""
        self.wake()
        self.skip_intro()
        self.logins.dismiss()
        if self.sheet.opened:
            self.sheet.set_open(False)
        if self.drawer.opened:
            self.close_drawer()
        self.go_home()
        self.set_section(LOADER)
        self.input.setText(url)
        self.submit()

    def watch(self, task):
        previous = [task.status]

        def changed():
            if previous[0] != task.status:
                previous[0] = task.status
                if task.status == "done" and not task.playlist:
                    caught.remember(task.url, task.key or task.quality, task.label, task.files)
                self.save()
                self.sync_catcher()
                self.fill_drawer()
                if task.status == "done":
                    self.done_until = time.monotonic() + 2.6
                    QApplication.alert(self)
            else:
                self.drawer.touch(task)
            if task is self.current:
                self.sync()
            if task is self.smart_task and self.state == "home":
                self.smart_sync()
            if task is self.drop_task:
                self.drop_sync()
            if self.peek and task is self.peek.task:
                self.peek.sync()

        task.changed.connect(changed)
        return task

    def build_drawer(self):
        self.drawer = Feed(self)

    def fill_drawer(self):
        self.drawer.fill()

    def toggle_drawer(self):
        if self.drawer.opened:
            return self.close_drawer()
        self.skip_intro()
        self.sheet.set_open(False)
        self.logins.dismiss()
        self.drawer.open()
        self.raise_chrome()

    def close_drawer(self):
        self.drawer.shut()

    # --- загрузка из «Улова» на весь экран ------------------------------
    def open_peek(self, task):
        if task.status != "run" or self.peek or self.state == "sheet":
            return
        self.peek = Peek(self, task)
        self.corners(False)
        self.close_drawer()
        self.raise_chrome()

    def close_peek(self, peek=None, back=True):
        """Уйти с экрана загрузки; back — вернуться к списку."""
        if self.peek is None or peek not in (None, self.peek):
            return
        gone, self.peek = self.peek, None
        gone.scene.timer.stop()
        gone.hide()
        gone.deleteLater()
        self.corners(self.state != "sheet")
        self.update()
        if back and not self.drawer.opened:
            self.toggle_drawer()

    def again(self, task):
        """Повтор прямо из списка; старые записи без качества идут через окно действий."""
        if not task.quality or self.missing:
            self.close_drawer()
            self.go_home()
            self.input.setText(task.url)
            return self.submit()
        if task.status == "run" or self.updating():
            return
        self.tasks.remove(task)
        self.tasks.insert(0, task)
        task.start(task.quality, task.items, self.settings)

    def cancel_task(self, task):
        task.stop()

    def forget(self, task, smoke=True):
        if smoke:
            self.drawer.melt([task])
        task.stop()
        if task in self.tasks:
            self.tasks.remove(task)
        if task.thumb and not any(t.thumb == task.thumb for t in self.tasks):
            Path(task.thumb).unlink(missing_ok=True)
        if task is self.current:
            self.current = None
            self.sync()
        self.save()
        self.sync_catcher()
        self.fill_drawer()

    def clear_history(self):
        gone = [t for t in self.tasks if t.status != "run"]
        self.drawer.melt(gone)
        for task in gone:
            self.forget(task, False)

    def open_caught(self, path):
        if os.path.exists(path):
            self.open_path(path)
        else:
            self.notice("Файл перемещён или удалён")

    def show_caught(self, path):
        if os.path.exists(path):
            self.reveal_path(Path(path))
        else:
            self.notice("Файл перемещён или удалён")

    def cover_for(self, items):
        """Картинка для списка: то, что человек сейчас видит в окне действий."""
        for picture in getattr(self, "pictures", []) if items else []:
            try:
                if picture.index in items and not picture.pix.isNull():
                    return picture.pix
            except RuntimeError:
                pass
        return self.poster.pix

    def save(self):
        try:
            store.save_history([t.record() for t in self.tasks])
        except OSError:
            pass

    def open_file(self, task):
        if task and task.files and os.path.exists(task.files[0]):
            QDesktopServices.openUrl(QUrl.fromLocalFile(task.files[0]))
        else:
            self.notice("Файл перемещён или удалён")

    def open_path(self, path):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def open_received(self, path):
        """Файл, прилетевший с телефона: свой просмотрщик LOVI, иначе программа системы."""
        if not os.path.isfile(path):
            return self.notice("Файл перемещён или удалён")
        kind = viewers.kind_of(path)
        if kind and kind != "pdf":   # PDF пока в разработке
            return viewers.open_here(self, kind, path)
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(path)):
            self.reveal_path(Path(path))

    def reveal_path(self, target):
        if os.name == "nt":
            subprocess.Popen(f'explorer /select,"{os.path.normpath(target)}"')
        elif MAC:  # Finder открывает папку и выделяет файл
            subprocess.Popen(["open", "-R", str(target)])
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(target.parent)))

    def show_in_folder(self, task):
        if not (task and task.files and os.path.exists(task.files[0])):
            self.notice("Файл перемещён или удалён")
        else:
            target = Path(task.files[0])
            if engine.highlights_of(task.url):  # показываем папку аккаунта целиком
                target = target.parent.parent
            self.reveal_path(target)

    def notice(self, text):
        if self.drawer.opened:
            self.drawer.toast(text)
        elif self.panel and self.receipt and self.receipt.isVisible():
            self.receipt.where = text
            self.receipt.update()
        elif self.panel:
            self.fail_text.set(text)
            self.fail_text.show()
        else:
            self.error.setText(text)

    # --- мост с телефоном -------------------------------------------------
    def open_radar(self, paths=(), errand=False, hide_after=False):
        """Drop: соседние компьютеры и вход для телефона."""
        self.skip_intro()
        self.close_drawer()
        self.sheet.set_open(False)
        self.logins.dismiss()
        self.phone_page.tuck()
        self.radar.open(paths, errand, hide_after)
        self.raise_chrome()
        self.radar.raise_()

    def to_phone(self, paths=()):
        """Мост с телефоном; paths — что сразу предложить гостю."""
        self.skip_intro()
        self.close_drawer()
        self.sheet.set_open(False)
        self.logins.dismiss()
        self.radar.tuck()
        folder = os.path.join(self.settings["folder"], "С телефона")
        self.phone_page.setGeometry(self.rect())
        self.phone_page.start(folder, [str(p) for p in paths])
        self.raise_chrome()

    def bridge_closed(self):
        self.setFocus()

    def phone_arrived(self, name):
        text = f"Прилетел файл по Drop: {name}"
        if self.tray and (not self.isVisible() or self.gate):
            self.tray.icon.showMessage(NAME, text, self.tray.icon.icon(), 4000)
        else:
            self.notice(text)

    def from_phone(self, paths, where):
        self.radar.tuck()
        self.phone_page.tuck()
        if self.state != "home":
            self.go_home()
        if where in ("convert", "compress"):
            self.take_files(CONVERTER if where == "convert" else COMPRESSOR, paths)
        else:
            self.set_section(TOOLS)
            self.tools.send(paths, where)

    # --- настройки ------------------------------------------------------
    def open_settings(self):
        self.close_drawer()
        self.logins.dismiss()
        self.refresh_settings()
        self.sheet.set_open(True)
        self.raise_chrome()

    def settings_closed(self):
        if self.state == "home":
            self.input.setFocus()

    def toggle_settings(self):
        self.skip_intro()
        if self.sheet.opened:
            self.sheet.set_open(False)
            self.logins.dismiss()
        else:
            self.open_settings()

    # --- заставка -----------------------------------------------------------
    def warm_probe(self):
        if self.isVisible() and not self.missing and not self.updating():
            prober.warm()

    def open_start(self):
        """Стартовый экран программы — LOVI AI; под заставкой он уже на месте."""
        self.set_section(TOOLS)
        if self.tools.page is None and not self.tools.waiting:
            self.tools.open_chat(True)

    def start_late(self):
        """Всё тяжёлое фоновое: только когда заставка доиграла, иначе она замирает на полпути."""
        if self.intro or self.late_done:
            return
        self.late_done = True
        seen = self.isVisible()                  # в трее (запуск с компьютером) тяжёлое ждёт: система и так занята
        QTimer.singleShot(0, self.dictate.start)
        QTimer.singleShot(3000 if seen else 60000, warmup.start)    # инструменты читаются с диска, пока человек осматривается
        from .firstwish import Wish
        self.wish = Wish(self)                   # умные функции, отмеченные в установщике
        from .dock import service as dock
        from .hotkey import service as hotkey
        from .widget import desk
        quick = background.takeover(self)        # Dock и виджеты жили без нас: поднимаем сразу, без дыры на экране
        # по очереди, а не разом: клавиши, потом Dock, потом виджеты и персонаж
        for after, soon, wake in ((250, 0, lambda: hotkey.wake(self)), (1200, 0, lambda: dock.wake(self)),
                                  (2400, 800, lambda: desk.wake(self, gently=True))):
            QTimer.singleShot(soon if quick else after, wake)
        if self.settings.get("nearby_always", True):
            QTimer.singleShot(400, self.radar.wake)
            QTimer.singleShot(1500, self.wake_chat)
        QTimer.singleShot(800, self.spot.refresh)
        QTimer.singleShot(1200, self.wake_devices)

    def wake_chat(self):
        """«Messenger» слушает сеть, пока открыта программа: иначе сообщения и уведомления не придут."""
        from .chat import service as chat
        chat.wake(self)

    # --- удалённое управление -------------------------------------------------------
    def wake_devices(self):
        from .devices import service as devices
        devices.wake(self)
        if self.devices and self.strip.service is None:
            self.strip.attach(self.devices)
            self.devices.changed.connect(self.sync_strip)
            self.devices.touched.connect(self.show_touch)

    def show_touch(self, who, line, icon, where):
        """Программой управляют с другого устройства: сверху зажигается «Свет», на месте переключателя слова."""
        from .devices.edge import Edge
        if getattr(self, "live_edge", None) is None:
            self.live_edge = Edge(self)
        self.live_edge.tell(who, line, icon)

    def sync_strip(self):
        self.head.want(self.strip, bool(self.strip.items()))
        if self.sheet.opened and not self.id_page.flow:
            self.id_page.refresh()

    def devices_line(self):
        if not self.devices or not self.devices.devices:
            return ""
        many = list(self.devices.devices.values())
        return f"{len(many)}, на связи {sum(d.on for d in many)}" if len(many) > 1 else "Пока только этот"

    def open_devices(self, ident=""):
        """Экран выбранного компьютера; пустая строка — закрыть."""
        if not ident:
            return self.devices_page.tuck() if self.devices_page else None
        self.wake_devices()
        if not self.devices or ident not in self.devices.devices:
            return self.notice("Список устройств ещё не загрузился")
        if not self.devices.gate:               # PIN ещё нет: рассказать, зачем он
            return self.meet_device(self.devices.devices[ident])
        if self.devices_page is None:
            from .devices.page import DevicesPage
            self.devices_page = DevicesPage(self, self.devices)
            self.devices_page.turned.connect(self.devices_turned)
            self.devices_page.closed.connect(self.raise_chrome)
        self.skip_intro()
        self.close_drawer()
        self.sheet.set_open(False)
        self.logins.dismiss()
        self.phone_page.tuck()
        self.radar.tuck()
        self.devices_page.open(ident)
        self.raise_chrome()

    def meet_device(self, device):
        from .devices.pin import Nearby
        if device.me:
            return self.make_pin()
        spot = self.strip.geometry().bottomRight()
        self.nearby = Nearby(self, device, QPointF(spot))
        self.nearby.make.connect(lambda: self.make_pin(device.id))

    def make_pin(self, then=""):
        """Задать или сменить PIN. then — чей экран открыть после."""
        from .devices.pin import PinCard
        self.wake_devices()
        if not self.devices:
            return
        self.pin_card = PinCard(self, self.devices, "set")
        self.pin_card.passed.connect(lambda: (self.sync_strip(), self.open_devices(then) if then else None))

    def devices_turned(self, ident):
        """Открыт экран компьютера: в шапке остаются только полоска и телефон."""
        self.strip.show_current(ident)
        self.head.only = {self.strip, self.phone_btn} if ident else None
        self.head.arrange()

    def open_my_devices(self):
        self.wake_devices()
        self.open_devices(self.devices.ident if self.devices else "") if self.devices else self.notice("Сначала войди в LOVI ID")

    def play_intro(self):
        self.home_shown = 0.0
        self.home.hide()
        self.intro = Intro(self, drop_path)
        self.intro.setGeometry(self.rect())
        self.intro.done.connect(self.intro_done)
        self.intro.show()
        self.raise_chrome()

    def skip_intro(self):
        if self.intro:
            self.intro.finish()

    def intro_done(self):
        self.intro = None
        if self.gate:
            self.gate.setFocus()
        QTimer.singleShot(700, self.warm_probe)
        QTimer.singleShot(400, self.start_late)
        self.t0 = time.monotonic()  # капля начинает с той же формы, что на заставке
        self.home_to(1)
        self.phrase.show_text(PHRASES[self.phrase_index])
        if not self.gate:
            self.focus_main()

    def focus_main(self):
        """Курсор в поле того, что на экране: чата или ссылки."""
        chat = self.chat_page()
        (chat.input if chat else self.input).setFocus()

    # --- условия при первом запуске ---------------------------------------
    def require_terms(self):
        """Экран с офертой и политикой; True, если его пришлось показать."""
        if terms.accepted(self.settings):
            return False
        stats.held = True
        if account.enforced() and not account_session.signed_in():
            return False  # согласие спросит окно входа в LOVI ID
        self.gate = terms.TermsGate(self)
        self.gate.setGeometry(self.rect())
        self.gate.agreed.connect(self.accept_terms)
        self.gate.refused.connect(self.really_quit)
        self.gate.show()
        self.head_for_gate()
        self.raise_chrome()
        return True

    def accept_terms(self):
        self.set_option("terms", terms.VERSION)
        stats.held = False
        self.drop_gate()
        if not self.require_account():
            self.gates_passed()

    def head_for_gate(self):
        """На экране входа и условий в шапке остаётся только плашка обновления."""
        self.head.only = {self.update_line} if self.gate else None
        self.head.arrange()

    def drop_gate(self):
        gate, self.gate = self.gate, None
        self.head_for_gate()
        self.sync_switch()        # пока экран стоял, переключатель и «←» были спрятаны
        gate.hide()
        gate.deleteLater()

    def gates_passed(self):
        self.focus_main()
        if self.late_done:
            QTimer.singleShot(1500, self.wake_devices)
        waiting, self.pending_view = self.pending_view, []
        for section, paths in waiting:
            self.view(paths, section)
        self.resume_torrents()
        stats.flush_soon()

    # --- LOVI STUDIO ID ----------------------------------------------------
    def mark_account(self):
        """Один раз помечает, обновился человек или поставил впервые: от этого отсрочка."""
        if "id_grace" not in self.settings:
            self.set_option("id_grace", time.time() if "terms" in self.settings else 0)

    def require_account(self):
        """Окно входа, если без него нельзя; True, если пришлось показать."""
        if not account.enforced() or self.gate:
            return False
        if account_session.signed_in():
            account_later.run(self, account_session.sync, self.account_synced)
            return False
        self.show_gate("login" if self.settings.get("id_seen") else "reg")
        return True

    def show_gate(self, mode):
        if self.gate:
            return
        self.sheet.set_open(False)
        self.logins.dismiss()
        since = 0 if self.settings.get("id_seen") else self.settings.get("id_grace", 0)
        self.gate = PassGate(self, mode, bool(self.settings.get("id_grace")) and mode == "reg",
                             account.grace_left(since), not terms.accepted(self.settings))
        self.gate.setGeometry(self.rect())
        self.gate.entered.connect(self.account_entered)
        self.gate.skipped.connect(self.account_skipped)
        self.gate.refused.connect(self.really_quit)
        self.gate.show()
        self.head_for_gate()
        self.raise_chrome()
        self.gate.setFocus()

    def agreed_at_gate(self):
        if not terms.accepted(self.settings):
            self.set_option("terms", terms.VERSION)
        stats.held = False

    def account_entered(self):
        """Вошли: открываем под окном LOVI AI, и рой перелетает на своё место в чате."""
        self.agreed_at_gate()
        self.set_option("id_seen", True)
        gate = self.gate

        def landed():
            if self.gate is gate:
                self.drop_gate()
                self.gates_passed()

        if self.pending_view or self.state != "home":  # ждёт файл или идёт дело: не уводим
            return landed()
        self.skip_intro()
        gate.hold()
        self.set_section(TOOLS)
        chat = self.tools.open_chat(True)
        self.raise_chrome()

        def take_off():
            if self.gate is gate:
                sphere = chat.hero_sphere()
                gate.fly(sphere, landed)

        QTimer.singleShot(450, take_off)  # чату и окну нужно встать на место

    def account_skipped(self):
        """Нет сети: пускаем, а когда она вернётся, спросим снова."""
        self.agreed_at_gate()
        self.drop_gate()
        self.gates_passed()
        QTimer.singleShot(600_000, self.account_recheck)

    def account_recheck(self):
        def done(online, error):
            if online and not account_session.signed_in():
                self.require_account()
            elif not account_session.signed_in():
                QTimer.singleShot(600_000, self.account_recheck)

        account_later.run(self, account_online, done)

    def account_synced(self, _, error):
        if error and error.code == "signed_out":
            self.require_account()

    def account_left(self):
        if self.devices:
            self.open_devices()
            self.devices.forget_all()
        if account.enforced():
            self.show_gate("login")

    # --- рамка окна -------------------------------------------------------
    def raise_chrome(self):
        for widget in (self.edge, self.caption, self.gear_btn, self.phone_btn, self.login_pill,
                       self.catcher,
                       self.update_line):
            widget.raise_()
        self.sync_switch()
        if self.peek:
            self.peek.raise_()
        if self.drawer.isVisible():
            self.drawer.raise_()
        if not self.phone_page.isHidden():
            self.phone_page.raise_()
        if self.devices_page and not self.devices_page.isHidden():
            for widget in (self.devices_page, self.phone_btn, self.strip, self.edge):
                widget.raise_()
        if not self.radar.isHidden():
            self.radar.raise_()
        if self.radar.card and self.radar.card.done:
            self.radar.card.raise_()
            self.caption.raise_()
        sheet = getattr(self, "sheet", None)
        if sheet is not None and sheet.opened:  # у настроек своя шапка: сверху только окно
            sheet.raise_()
            self.edge.raise_()
            if hasattr(self, "drops"):
                self.drops.raise_()
        if self.gate:
            self.gate.raise_()
            self.update_line.raise_()   # обновиться можно и не войдя
        if self.intro:  # заставка закрывает всё, кроме кнопок окна
            self.intro.raise_()
        for widget in (self.drops, *self.grips):
            widget.raise_()
        if self.guard:
            self.guard.restack()

    def toggle_max(self):
        if self.zoom:
            return
        if not self.isVisible() or self.isMinimized() or self.intro:
            return self.showNormal() if self.isMaximized() else self.showMaximized()
        self.zoom = Zoom(self, self.zoomed)
        self.zoom.start()

    def zoomed(self):
        self.zoom = None
        halo = getattr(self, "halo", None)
        if halo is not None:             # тень проступает, а не выскакивает
            halo.setWindowOpacity(0.0)
            halo.follow()
            animate(halo, 0.0, 1.0, 180, halo.setWindowOpacity)

    def settle(self):
        """Окно сменило размер: всё, что ехало на место, — сразу на месте."""
        self.head.settle()
        self.place_drops()
        if self.tools.drop_line.isVisible():
            self.tools.drop_line.settle()

    def redraw_whole(self):
        """Вернулись к окну (Win+Tab, панель задач, другой рабочий стол). Прозрачное окно Windows показывает
        свою сохранённую картинку, а дорисовываются в неё только изменившиеся куски: если система её
        выбросила, на миг виден обрывок окна, остальное прозрачное. Поэтому сразу рисуем всё."""
        if self.isVisible() and not self.isMinimized():
            self.repaint()

    def showEvent(self, event):
        super().showEvent(event)
        handle = self.windowHandle()
        if handle is not None and sys.platform == "win32":
            handle.installEventFilter(self)

    def eventFilter(self, watched, event):
        if event.type() == event.Type.Expose and watched == self.windowHandle() and watched.isExposed():
            QTimer.singleShot(0, self, self.redraw_whole)
        return super().eventFilter(watched, event)

    def minimize(self):
        if not snow.leave(self, self.showMinimized):     # сугроб сначала свалится за край
            self.showMinimized()

    if sys.platform == "win32":
        def nativeEvent(self, kind, message):
            try:        # свернули с панели задач: даём снегу свалиться и сворачиваемся сами
                if bytes(kind) == b"windows_generic_MSG" and snow.is_minimize(message) \
                        and snow.leave(self, self.showMinimized):
                    return True, 0
            except (OSError, ValueError, RuntimeError):
                pass
            return super().nativeEvent(kind, message)

    def changeEvent(self, event):
        if event.type() == event.Type.WindowStateChange and hasattr(self, "grips"):
            full = is_full(self)
            WINDOW["radius"] = 0 if full else 24
            for grip in self.grips:
                grip.setVisible(not full)
            for widget in self.findChildren(QWidget):
                widget.update()
            self.update()
        if event.type() in (event.Type.ActivationChange, event.Type.WindowStateChange) and getattr(self, "comeback", None):
            self.comeback.aside = self.isMinimized() or not self.isActiveWindow()
        if event.type() == event.Type.WindowStateChange and self.isMinimized() and getattr(self, "ai_keeper", None):
            self.ai_keeper.away()
        if event.type() == event.Type.ActivationChange and self.isActiveWindow() and getattr(self, "devices", None):
            self.devices.focus()
        if sys.platform == "win32" and event.type() in (event.Type.ActivationChange, event.Type.WindowStateChange) \
                and self.isActiveWindow():
            for wait in (0, 90, 300):        # система отдаёт окну картинку не сразу
                QTimer.singleShot(wait, self, self.redraw_whole)
        super().changeEvent(event)

    def mouseMoveEvent(self, event):
        if self.press_at is not None and (event.position() - self.press_at).manhattanLength() > 4:
            self.press_at = None
            if self.windowHandle():
                self.windowHandle().startSystemMove()

    def mouseReleaseEvent(self, _):
        self.press_at = None

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton and event.position().y() < 56:
            self.press_at = None
            self.toggle_max()

    def build_drop_settings(self, page):
        """Точка Drop поверх системы: где она и чем вызывается. Живёт внутри самого Drop."""
        able = dropspot.supported()
        tone = prefs.kit.TONES["drop"]
        where = prefs.Card("dot", "Где ждать файлы", "Нажми на точку на экране", tone)
        place = dropspot.PlacePicker(dropspot.option(self.settings, "drop_place"))
        place.picked.connect(lambda key: self.set_drop("drop_place", key))
        where.add(place, Qt.AlignHCenter)
        where.gap(10)
        page.addWidget(where)
        call = prefs.Card("spark", "Как вызывать", "Точка просыпается сама, когда нужна", tone)
        for n, (key, icon, name, under) in enumerate((
                ("drop_drag", "file", "Тащить файлы к точке", "Потянул файлы к краю — выросла карточка"),
                ("drop_hover", "link", "Выделить и навести",
                 f"Выделил в {'Finder' if MAC else 'Проводнике'} и подержал мышь у точки"),
                ("drop_quiet", "shot", "Молчать в полноэкранном", "Не мешать видео, играм и презентациям"))):
            switch = prefs.SwitchRow(icon, name, under, able and dropspot.option(self.settings, key),
                                     top=n > 0)
            switch.setEnabled(able)
            switch.toggled.connect(lambda on, key=key: self.set_drop(key, on))
            call.add(switch)
        delay = voiceparts.Segments([("0.3", "0,3 с"), ("0.5", "0,5 с"), ("1.0", "1 с")],
                                    dropspot.option(self.settings, "drop_delay"), 62, 34)
        delay.changed.connect(lambda value: self.set_drop("drop_delay", value))
        call.add(prefs.Row("load", "Задержка при наведении", None, delay))
        page.addWidget(call)

    def set_drop(self, key, value):
        self.set_option(key, value)
        self.spot.refresh()

    def build_settings(self):
        def row(*items, spacing=8):
            line = QHBoxLayout()
            line.setSpacing(spacing)
            for item in items:
                line.addWidget(item)
            line.addStretch()
            return line

        def pair(*items):
            holder = QWidget()
            holder.setLayout(row(*items))
            holder.layout().setContentsMargins(0, 0, 0, 0)
            return holder

        sheet = self.sheet
        page = sheet.add_page("LOVI ID")   # первым: это человек, а не настройка
        self.id_page = AccountPage()
        self.id_page.sign_in.connect(lambda: self.show_gate("login"))
        self.id_page.left.connect(self.account_left)
        self.id_page.open_devices.connect(self.open_my_devices)
        self.id_page.devices_now = self.devices_line
        self.id_page.remote = lambda: self.devices
        self.id_page.make_pin.connect(lambda: self.make_pin())
        self.id_page.leaving = lambda: self.devices and self.devices.left()
        self.id_page.open_models.connect(lambda: sheet.show_page(sheet.keys.index("AI Модели")))
        self.id_page.models_size = lambda: self.models_page.status() if hasattr(self, "models_page") else ""
        page.addWidget(self.id_page)

        page = sheet.add_page("Блокировка")
        self.lock_prefs = lock_prefs.Section(self, page)
        self.lock_prefs.changed.connect(sheet.refresh)

        page = sheet.add_page("Оформление")
        tone = prefs.kit.TONES["theme"]
        card = prefs.Card("moon", "Тема", "Светлая, тёмная или как в системе", tone)
        self.theme_pick = prefs.ThemeTiles(self.settings["theme"])
        self.theme_pick.changed.connect(self.set_theme)
        card.gap(8)
        card.add(self.theme_pick)
        card.gap(10)
        self.season_switch = prefs.SwitchRow("spark", "Сезонное оформление", "Праздничные украшения по сезону",
                                             bool(self.settings.get("season", True)))
        self.season_switch.toggled.connect(self.set_season)
        card.add(self.season_switch)
        card.gap(10)
        card.add(self.holiday_row())
        page.addWidget(card)
        hue = accent.clean(self.settings.get("hue"))
        card = prefs.Card("drop", "Цвет программы", accent.name(hue), tone)
        self.hue_name = card.note   # подпись карточки: название цвета
        self.hue_slider = accent.HueSlider(hue, 250)
        self.hue_slider.picked.connect(self.hue_picked)
        card.gap(8)
        card.add(self.hue_slider)
        card.gap(10)
        card.add(prefs.Presets(self.hue_slider))
        card.gap(10)
        page.addWidget(card)
        from .prefs.scalepick import ScalePick
        now = scale.clean(self.settings.get(scale.KEY)) if os.environ.get("QT_SCALE_FACTOR") else 100
        card = prefs.Card("zoom", "Масштаб", "Размер всего в программе: окон, текста и кнопок", tone)
        self.scale_pick = ScalePick(now)
        self.scale_pick.changed.connect(lambda value: self.set_option(scale.KEY, value))
        self.scale_pick.again.connect(self.start_again)
        card.gap(8)
        card.add(self.scale_pick)
        card.gap(10)
        page.addWidget(card)
        # перекраска всей программы не чаще раза за кадр-другой
        self.hue_timer = QTimer(self)
        self.hue_timer.setSingleShot(True)
        self.hue_timer.setInterval(33)
        self.hue_timer.timeout.connect(self.apply_hue)
        self.hue_slider.sliderReleased.connect(self.apply_hue)
        if not MAC:
            card = prefs.Card("file", "Значки файлов",
                              "«Программа» и «Система» меняются вместе с темой", tone)
            self.icon_row = IconRow(self.icon_tone)
            card.gap(8)
            card.add(self.icon_row)
            card.gap(12)
            self.icon_pick = voiceparts.Wide([("dark", "Тёмные"), ("light", "Светлые"),
                                              ("app", "Программа"), ("system", "Система")],
                                             self.settings["file_icons"])
            self.icon_pick.changed.connect(self.set_file_icons)
            card.add(self.icon_pick)
            card.gap(10)
            page.addWidget(card)

        page = sheet.add_page("Папка")
        tone = prefs.kit.TONES["folder"]
        from .prefs.places import Drives, PlaceRow
        card = prefs.Card("folder", "Папки", "Что где лежит. Модели можно увезти на другой диск", tone)
        self.folder_row = PlaceRow("load", "Загрузки", self.settings["folder"], self.open_folder, self.choose_folder, top=False)
        self.folder_label = self.folder_row.path
        self.llm_path = PlaceRow("spark", "Модели LOVI AI", str(llm_store.Store(self.llm_folder() or None).folder),
                                 lambda: self.reveal_folder(self.llm_path.path.full), self.choose_llm_folder)
        self.tool_path = PlaceRow("tool", "Модели инструментов", str(store.models_dir()),
                                  lambda: self.reveal_folder(self.tool_path.path.full), self.choose_tool_folder)
        self.llm_path.moved.connect(self.llm_moved)
        self.tool_path.moved.connect(lambda _: self.refresh_places())
        for item in (self.folder_row, self.llm_path, self.tool_path):
            card.add(item)
        self.folder_note = TroubleLine()   # говорит, только когда с папкой что-то не так
        card.add(self.folder_note)
        page.addWidget(card)
        card = prefs.Card("disk", "Место на диске", "Цветом отмечены модели LOVI", tone)
        self.drives = Drives()
        card.gap(4)
        card.add(self.drives)
        page.addWidget(card)

        page = sheet.add_page("Трей")
        tone = prefs.kit.TONES["tray"]
        clock = prefs.Card("clock", "У часов", "LOVI живёт в трее и ловит ссылки и скриншоты", tone)
        self.tray_switch = prefs.SwitchRow(
            "tray", "Отображать в трее", "Крестик прячет окно, выход через значок у часов",
            bool(self.settings.get("clip")), top=False)
        self.tray_switch.toggled.connect(self.set_catch)
        clock.add(self.tray_switch)
        self.link_switch = prefs.SwitchRow(
            "link", "Ловить ссылки", "Скопировал ссылку: LOVI предложит скачать",
            bool(self.settings.get("links", True)))
        self.shot_switch = prefs.SwitchRow(
            "shot", "Ловить скриншоты", "Предложит сохранить или поправить",
            bool(self.settings.get("shots", True)))
        self.link_switch.toggled.connect(self.set_links)
        self.shot_switch.toggled.connect(self.set_shots)
        for switch in (self.link_switch, self.shot_switch):
            switch.setEnabled(bool(self.settings.get("clip")))
            clock.add(switch)
        able = clip.can_autostart()
        self.auto_switch = prefs.SwitchRow(
            "power", f"Запускать вместе с {'macOS' if MAC else 'Windows'}",
            "С треем стартует сразу у часов, без окна" if able else
            "Работает только в установленной программе",
            able and bool(self.settings.get("autostart")))
        self.auto_switch.setEnabled(able)
        self.auto_switch.toggled.connect(self.set_autostart)
        clock.add(self.auto_switch)
        page.addWidget(clock)
        card = prefs.Card("tray", "Значок в трее", "Каким LOVI видно у часов", tone)
        self.tray_pick = trayicon.Picker(self.settings.get("tray_icon"), compact=True)
        self.tray_pick.picked.connect(self.set_tray_icon)
        card.add(self.tray_pick, Qt.AlignLeft)
        self.tray_sync = prefs.SwitchRow("drop", "Цвет как у программы",
                                         "Значок красится в выбранный акцент",
                                         bool(self.settings.get("tray_sync")))
        self.tray_sync.toggled.connect(self.set_tray_sync)
        card.gap(6)
        card.add(self.tray_sync)
        self.clip_note = label("", "muted")
        card.gap(8)
        card.add(self.clip_note)
        card.gap(10)
        page.addWidget(card)

        page = sheet.add_page("AI Модели")
        self.models_page = prefs.ModelsPage(self.llm_folder, self.confirm_in_settings,
                                            self.forget_llm_model, self.llm_loading,
                                            (lambda: bool(self.settings.get(llm_ready.KEY, False)),
                                             lambda: llm_ready.note(self.ai_keeper.ram), self.set_ai_ready))
        self.models_page.changed.connect(sheet.refresh)
        self.models_page.changed.connect(self.id_page.models_counted)
        page.addWidget(self.models_page)

        page = sheet.add_page("Система")
        self.app_card = VersionCard(__version__)
        self.app_card.clicked.connect(lambda _=False: self.app_button())
        page.addWidget(self.app_card, 0, Qt.AlignLeft)
        tone = prefs.kit.TONES["system"]
        work = prefs.Card("system", "Как работает", "Загрузчики, самолечение и видеокарта", tone)
        from .account.parts import Soft
        self.update_btn = Soft("again", "Обновить", self.start_update)
        self.update_label = label(loaders_line(), "muted")
        self.update_label.setWordWrap(True)
        work.add(prefs.Row("load", "Загрузчики", self.update_label, self.update_btn, top=False))
        self.heal_switch = prefs.SwitchRow("heart", "Самолечение", "Чинит сама",
                                           bool(self.settings.get("heal")))
        self.heal_switch.toggled.connect(self.set_heal)
        self.gpu_switch = prefs.SwitchRow("chip", "Видеокарта",
                                          gpu_note(self.settings.get("gpu")),
                                          bool(self.settings.get("gpu")))
        self.gpu_switch.setToolTip("Тяжёлые нейросети (голос, фон, ластик, апскейл) считать "
                                   "видеокартой и процессором: берётся то, что быстрее")
        self.gpu_switch.toggled.connect(self.set_gpu)
        self.stats_switch = prefs.SwitchRow("stats", "Помогать улучшать LOVI Studio",
                                            stats_note(stats.enabled()), stats.enabled())
        self.stats_switch.toggled.connect(self.set_stats)
        self.autoupdate_switch = prefs.SwitchRow("load", "Автообновление программы",
                                                 "Тихо, когда LOVI не занята или после выхода",
                                                 bool(self.settings.get(quiet.KEY)))
        self.autoupdate_switch.toggled.connect(self.set_autoupdate)
        for switch in (self.autoupdate_switch, self.heal_switch, self.gpu_switch, self.stats_switch):
            work.add(switch)
        page.addWidget(work)
        if background.supported():
            self.alone_card = alone.section(self, tone)
            page.addWidget(self.alone_card)
        card = prefs.Card("doc", "Документы", None, tone, header=False)
        card.add(prefs.Row("file", "Оферта и конфиденциальность", "И правила использования",
                           button("Открыть", "soft", lambda: legal.LegalSheet(self.sheet)),
                           top=False))
        page.addWidget(card)

        sheet.set_status("Оформление", lambda: {"light": "Светлая", "dark": "Тёмная",
                                          "system": "Авто"}.get(self.settings["theme"], ""))
        sheet.set_status("Папка", lambda: Path(self.settings["folder"]).name)
        sheet.set_status("LOVI ID", lambda: (account_session.who() or {}).get("name")
                         or "Не вошёл")
        sheet.set_status("Блокировка", self.lock_prefs.status)
        sheet.set_status("Трей", lambda: "Включён" if self.settings.get("clip") else "Выключен")
        sheet.set_status("AI Модели", self.models_page.status)
        sheet.set_status("Система", lambda: "v" + __version__)
        sheet.resize(self.size())

    # --- настройки: папки и модели ----------------------------------------
    def llm_folder(self):
        return self.settings.get("llm_folder") or ""

    def reveal_folder(self, path):
        try:
            Path(path).mkdir(parents=True, exist_ok=True)
        except OSError:
            return self.folder_note.setText("Папка недоступна")
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def llm_page(self):
        """Открытая LOVI AI, если уже создана."""
        return next((w for w in self.findChildren(QWidget) if type(w).__name__ == "LlmPage"), None)

    def choose_llm_folder(self):
        page = self.llm_page()
        if self.llm_path.moving or page and (page.work.running or page.reply.running):
            return self.llm_path.say(trouble="LOVI AI занята: дождись конца работы")
        now = self.llm_path.path.full
        folder = QFileDialog.getExistingDirectory(self, "Где хранить модели LOVI AI", now)
        if not folder or os.path.normcase(os.path.normpath(folder)) == os.path.normcase(os.path.normpath(now)):
            return
        server = llm_ready.engine.shared()          # открытую модель Windows не отдаст
        self.ai_keeper.stop_reading()
        items = movemodels.ai_items(now)
        if any(server.uses(Path(now) / name) for name in items):
            server.let_go()
        self.llm_path.carry(folder, lambda: None, items)

    def llm_moved(self, folder):
        self.set_option("llm_folder", folder)
        page = self.llm_page()
        if page:
            page.models = llm_store.Store(folder)
            page.sync()
        self.models_page.build()
        self.refresh_places()

    def choose_tool_folder(self):
        from . import modelload
        if self.tool_path.moving or modelload.busy():
            return self.tool_path.say(trouble="Сейчас скачивается модель: дождись конца")
        folder = QFileDialog.getExistingDirectory(self, "Где хранить модели инструментов", self.tool_path.path.full)
        if folder:
            goal = movemodels.spot(folder)
            self.tool_path.carry(goal, lambda: movemodels.settle_tools(goal))

    def refresh_places(self):
        """Пути, вес моделей и место на дисках."""
        if not self.llm_path.moving:
            self.llm_path.path.set(str(llm_store.Store(self.llm_folder() or None).folder))
        if not self.tool_path.moving:
            self.tool_path.path.set(str(store.models_dir()))
        from .prefs import modelrows
        ai, tools = self.llm_path.path.full, self.tool_path.path.full
        first, second = movemodels.size(ai, movemodels.ai_items(ai)), movemodels.size(tools)
        for row, weight in ((self.llm_path, first), (self.tool_path, second)):
            row.say(modelrows.size_text(weight) if weight else "пока пусто", "")
        self.drives.put([(self.settings["folder"], 0), (ai, first), (tools, second)])

    def llm_loading(self):
        """Что LOVI AI качает сейчас: (ключ, имя, вес, доля, этап, как остановить) или None."""
        page = self.llm_page()
        if not page or not page.loading or not page.work.running:
            return None
        model = llm_catalog.find(page.loading) or llm_media.find(page.loading)
        if not model:
            return None
        return (page.loading, model["name"], int(llm_catalog.disk(model) * (1 << 30)),
                float(page.work.share), page.stage, page.work.cancel)

    def confirm_in_settings(self, heading, lines, yes):
        prefs.Confirm(self.sheet, heading, lines, yes)

    def forget_llm_model(self, key):
        """Удалить модель LOVI AI из настроек; строка — почему нельзя."""
        page = self.llm_page()
        models = llm_store.Store(self.llm_folder() or None)
        try:
            if page and (page.reply.running or page.work.running):
                return "LOVI AI занята: дождись конца работы."
            server = llm_ready.engine.shared()   # модель могла прогреться и без открытого чата
            self.ai_keeper.stop_reading()
            if server.uses(models.place(key)):
                server.let_go()
            models.remove(key)
        except OSError:
            return "Файл занят: перезапусти программу и удали ещё раз."
        if page:
            page.sync()
        return ""

    def refresh_settings(self):
        self.lock_prefs.say("")
        self.lock_prefs.refresh()
        self.id_page.refresh()
        self.models_page.build()
        self.refresh_places()

    def build_logins(self):
        """Входы на площадки живут в «Загрузчике»: капсула в шапке и панель под ней."""
        self.logins = LoginSheet(self, cookiejar.SITES, self.open_browser, self.ask_logout)
        self.passes, self.login_foot = self.logins.passes, self.logins.foot
        self.about = self.logins.about
        self.login_pill = LoginPill(self)
        self.login_pill.clicked.connect(lambda _=False: self.open_logins())
        self.refresh_login()

    def open_logins(self):
        self.skip_intro()
        self.close_drawer()
        self.logins.open()
        self.caption.raise_()
        self.drops.raise_()

    def sync_logins(self):
        """Капсула видна только на самом «Загрузчике»."""
        if not hasattr(self, "login_pill"):
            return
        head = getattr(self, "head", None)
        if head is None:
            return
        shown = self.state == "home" and self.section == LOADER and head.wanted(self.gear_btn)
        head.want(self.login_pill, shown)

    def set_gpu(self, on):
        self.set_option("gpu", bool(on))
        self.gpu_switch.set_note(gpu_note(on))

    def start_size(self):
        """Каким окно было в прошлый раз. В первый раз — таким, чтобы любой инструмент помещался без растягивания."""
        room = QApplication.primaryScreen().availableGeometry()
        try:
            wide, high = (int(v) for v in self.settings.get("window_size"))
        except (TypeError, ValueError):
            wide, high = START_SIZE
        return min(wide, room.width()), min(high, room.height())

    def keep_size(self):
        box = self.normalGeometry() if self.isMaximized() or self.isFullScreen() else self.geometry()
        size = [box.width(), box.height()]
        if size[0] >= 720 and size[1] >= 620 and size != self.settings.get("window_size"):
            self.set_option("window_size", size)

    def set_option(self, key, value):
        self.settings[key] = value
        if key == "folder" and hasattr(self, "field"):
            QTimer.singleShot(0, lambda: self.field.show_preset(self.settings))
        try:
            store.save_settings(self.settings)
        except OSError:
            self.notice("Не удалось сохранить настройки")

    def choose_folder(self):
        path = QFileDialog.getExistingDirectory(self, "Куда складывать улов", self.settings["folder"])
        if path:
            self.set_option("folder", path)
            self.folder_label.set(path)
            self.folder_note.setText("")

    def refresh_login(self):
        done = cookiejar.logged_in(cookiejar.load())
        self.passes.set_logged(done)
        self.login_foot.set_logged(done, len(cookiejar.SITES))
        self.login_pill.set_logged(done, len(cookiejar.SITES))
        self.sync_logins()

    def explain_login(self, source):
        self.about.open(source)

    def open_editor(self, paths=()):
        """Файлы — сразу в Cut на ленту."""
        self.open_target("editor")
        if paths and self.tools.page is not None and self.tools.page.key == "editor":
            self.tools.page.add(list(paths))

    def ensure_browser(self):
        if self.browser is None:
            try:
                from .browser import BrowserWindow
            except ImportError:
                self.notice("Нет модуля браузера. Переустанови компоненты через run.bat")
                return None
            self.browser = BrowserWindow(self)
            self.browser.closed.connect(self.browser_closed)
        return self.browser

    def open_browser(self, site=None):
        if not self.ensure_browser():
            return
        self.browser.open()
        if isinstance(site, str):
            # вход YouTube идёт через Google: по адресу площадку не узнать
            for name, url, _, _ in cookiejar.SITES:
                if url == site:
                    self.browser.bar.select(name)
            self.browser.go(site)

    def ask_logout(self):
        done = cookiejar.logged_in(cookiejar.load())
        if self.logout_veil or not done:
            return
        self.logout_veil = LogoutVeil(self, done, WINDOW["radius"])
        self.logout_veil.confirmed.connect(self.logout_all)
        self.logout_veil.finished.connect(self.logout_gone)

    def logout_gone(self):
        self.logout_veil = None

    def logout_all(self):
        """Чистит и файл cookies, и профиль встроенного браузера: иначе вход вернётся."""
        browser = self.ensure_browser()
        if browser:
            browser.logout()
        else:
            cookiejar.wipe()
        self.refresh_login()

    def browser_closed(self, done):
        if done:
            if self.state == "home" and self.login_btn.isVisibleTo(self):
                self.login_btn.hide()
                self.error.setText("Вход есть. Нажми Enter, попробуем ещё раз.")
                self.input.setFocus()
        self.refresh_login()

    def open_folder(self):
        try:
            Path(self.settings["folder"]).mkdir(parents=True, exist_ok=True)
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.settings["folder"]))
        except OSError:
            self.folder_note.setText("Папка недоступна, выбери другую")

    # --- тема -------------------------------------------------------------
    own_look = None      # тема открытого инструмента, если она своя: "dark" или "light"

    def look_dark(self):
        """Какой темой рисуем сейчас: у инструмента она может быть своя."""
        return self.dark_now() if self.own_look is None else self.own_look == "dark"

    def tool_look(self, mode):
        """Инструмент со своей темой открыли, закрыли или переключили."""
        was, self.own_look = self.look_dark(), mode or None
        if was != self.look_dark():
            self.apply_theme()

    def dark_now(self):
        mode = self.settings["theme"]
        if mode == "system":
            hints = QApplication.styleHints()
            return hasattr(hints, "colorScheme") and hints.colorScheme() == Qt.ColorScheme.Dark
        return mode == "dark"

    def system_dark(self):
        hints = QApplication.styleHints()
        return hasattr(hints, "colorScheme") and hints.colorScheme() == Qt.ColorScheme.Dark

    def icon_tone(self):
        return fileicons.tone_for(self.settings.get("file_icons", "dark"), self.dark_now(),
                                  self.system_dark())

    def sync_file_icons(self):
        fileicons.apply(self.icon_tone())
        if hasattr(self, "icon_row"):
            self.icon_row.update()

    def set_file_icons(self, mode):
        self.set_option("file_icons", mode)
        self.sync_file_icons()

    def apply_theme(self, animated=True):
        show = animated and self.isVisible()
        if self.theme_drop:
            self.theme_drop.finish()
        light, drop = not self.look_dark(), None
        if show and light != (QColor(T["bg"]).lightness() > 128):
            drop = self.theme_drop = Dawn(self)     # сменилась сама тема; цвет программы меняется без зари
        T.update(THEMES["dark" if self.look_dark() else "light"])
        T.update(accent.palette(self.settings.get("hue"), not self.look_dark()))
        app = QApplication.instance()
        palette = app.palette()   # подсказки в полях цветом темы, а не системы (тёмный Windows давал белые)
        for group in (QPalette.Active, QPalette.Inactive, QPalette.Disabled):
            palette.setColor(group, QPalette.PlaceholderText, QColor(T["mu"]))
        app.setPalette(palette)
        app.setStyleSheet(style())
        for widget in self.findChildren(QWidget):
            widget.update()
        self.theme_pick.select(self.settings["theme"])
        self.theme_pick.update()
        self.sync_file_icons()
        if getattr(self, "id_page", None) is not None and self.id_page.isVisible():
            self.id_page.setStyleSheet(id_style())      # раздел LOVI ID открыт прямо сейчас
        if hasattr(self, "tray_pick"):
            self.tray_pick.tint(self.tray_tone())
            self.paint_tray()
        self.converter.recolor()
        self.compressor.recolor()
        self.radar.arrange()
        if self.browser and self.browser.isVisible():
            self.browser.open()
        self.tools.retheme()
        if getattr(self, "desk", None):
            self.desk.restyle()
        for page in self.tools.pages.values():
            if hasattr(page, "retheme"):
                page.retheme()
        self.update()
        title_bar(self, self.look_dark())
        if drop:
            drop.start(light, self.theme_dropped)

    def theme_dropped(self):
        self.theme_drop = None

    def holiday_row(self):
        """День рождения (в этот день программа поздравит) и примерка любого оформления."""
        from .account.parts import Soft
        from .widgets import round_menu
        born = QLineEdit(str(self.settings.get("birthday") or ""))
        born.setObjectName("born")          # цвета из общего стиля: меняются вместе с темой
        born.setPlaceholderText("ДД.ММ")
        born.setAlignment(Qt.AlignCenter)
        born.setAccessibleName("День рождения")
        born.setMaxLength(5)
        born.setFixedSize(76, 38)
        born.textChanged.connect(self.set_birthday)

        def offer():
            menu = QMenu(self)
            round_menu(menu)
            menu.addAction("📅  Как по календарю", lambda: self.try_holiday(""))
            for key, theme in holidays.THEMES.items():
                menu.addAction("🎉  " + theme[0], lambda key=key: self.try_holiday(key))
            menu.popup(look.mapToGlobal(look.rect().bottomLeft()))

        look = Soft("spark", "Примерить", offer)
        return prefs.Row("cake", "День рождения", "В этот день поздравлю", born, look)

    def set_birthday(self, words):
        words = words.strip().replace(",", ".")
        if words and not (len(words) == 5 and words[2] == "." and (words[:2] + words[3:]).isdigit()):
            return                                   # ещё печатают
        holidays.BIRTHDAY = words
        self.set_option("birthday", words)
        snow.switch(snow.ON)

    def try_holiday(self, key):
        holidays.TRY = key
        snow.switch(snow.ON)
        self.greet_again()

    def greet_again(self):
        """Приветствие и витрина сразу под выбранное оформление."""
        for title in self.findChildren(greeting.Greeting):
            title.said = holidays.greeting(snow.festive()) or title.plain
            title.fit()
        self.tools.update()

    def set_season(self, on):
        self.set_option("season", bool(on))
        snow.switch(on)
        self.greet_again()

    def set_theme(self, mode):
        self.set_option("theme", mode)
        self.apply_theme()

    def hue_picked(self, hue):
        self.settings["hue"] = hue
        self.hue_name.setText(accent.name(hue))
        if not self.hue_timer.isActive():
            self.hue_timer.start()

    def apply_hue(self):
        if self.hue_slider.isSliderDown():  # пока тянут, только перерисовываем видимое
            T.update(accent.palette(self.settings["hue"], not self.look_dark()))
            for widget in self.findChildren(QWidget):
                if widget.isVisible():
                    widget.update()
            return self.update()
        self.hue_timer.stop()
        self.set_option("hue", self.settings["hue"])
        self.apply_theme(False)

    def system_changed(self, *_):
        if self.settings["theme"] == "system":
            self.apply_theme()
        else:
            self.sync_file_icons()

    # --- компоненты и обновление ---------------------------------------
    def show_missing(self):
        self.install_btn.setVisible(bool(self.missing) and not self.section)
        if self.missing:
            self.error.setText("Не хватает компонентов загрузки.")

    def install(self):
        if self.installing:
            return
        self.installing = True
        self.install_btn.setEnabled(False)
        self.install_btn.setText("Ставлю…")
        self.error.setText("Это займёт несколько минут.")
        packages = list(self.missing)

        def work():
            try:
                components.install(packages)
                self.bridge.installed.emit("")
            except Exception as exc:
                self.bridge.installed.emit(str(exc) or "ошибка установки")

        threading.Thread(target=work, daemon=True).start()

    def on_installed(self, error):
        self.installing = False
        self.install_btn.setEnabled(True)
        self.install_btn.setText("Установить компоненты")
        if error:
            self.error.setText(f"Не получилось: {error}")
            return
        self.missing = []
        self.warm_probe()
        self.install_btn.hide()
        self.error.setText("Готово. Давай ссылку.")
        self.update_label.setText(loaders_line())

    def updating(self):
        return not self.update_btn.isEnabled()

    def start_update(self):
        if self.installing or any(t.status == "run" for t in self.tasks):
            self.update_label.setText("Дождись конца загрузки.")
            return
        self.update_btn.setEnabled(False)

        def work():
            try:
                done = healing.healer.heal(True, lambda t: self.bridge.updated.emit(t, False))
                self.bridge.updated.emit(
                    f"Готово: {done}" if done else
                    "Скачано. Встанет само, когда закончатся загрузки.", True)
            except Exception as exc:
                self.bridge.updated.emit(f"Не удалось обновить: {exc}", True)

        threading.Thread(target=work, daemon=True).start()

    def on_updated(self, text, final):
        self.update_label.setText(text)
        if final:
            self.update_btn.setEnabled(True)

    # --- самолечение ----------------------------------------------------
    def set_heal(self, on):
        self.set_option("heal", bool(on))
        healing.healer.enabled = bool(on) and appupdate.enabled()

    def start_healing(self):
        """Проверка вскоре после запуска, потом раз в шесть часов."""
        healing.healer.enabled = bool(self.settings.get("heal")) and appupdate.enabled()
        if not appupdate.enabled():
            return
        self.healed_shown = ""
        QTimer.singleShot(20000, self.heal_now)
        self.heal_timer = QTimer(self)  # раз в минуту: поставить отложенное и показать итог
        self.heal_timer.timeout.connect(self.heal_tick)
        self.heal_timer.start(60 * 1000)

    def heal_tick(self):
        if healing.healer.fresh != self.healed_shown and not self.updating():
            self.healed_shown = healing.healer.fresh
            self.update_label.setText(f"Обновила сама: {self.healed_shown}")
        due = time.monotonic() - healing.healer.checked >= 6 * 3600
        if healing.healer.pending or due:
            self.heal_now()

    def heal_now(self):
        if not self.missing and not self.updating():
            threading.Thread(target=healing.healer.quiet, kwargs={"planned": True}, daemon=True).start()

    # --- обновление самой программы -----------------------------------
    def set_autoupdate(self, on):
        self.set_option(quiet.KEY, bool(on))
        if on:
            self.set_option(quiet.TRIED, "")        # включили заново: можно пробовать ещё раз
            self.asked_update = False
        if not self.release:
            if on and appupdate.enabled():
                self.check_release()
            return
        if on and self.hushed():
            self.head.want(self.update_line, False)
            self.paint_tray()
            if self.stage in ("offer", "error"):
                self.fetch_update()
        else:
            self.show_update()
            self.paint_tray()

    def hushed(self):
        """Обновление идёт само: ни плашки, ни точки на значке, ни всплывающих слов."""
        return bool(self.release and not self.asked_update
                    and quiet.may_try(self.settings, self.release["version"]))

    def quiet_tick(self):
        if (self.stage != "ready" or not self.hushed() or not self.tray or self.isVisible()
                or not self.setup_path or not os.path.isfile(self.setup_path)
                or not quiet.away() or quiet.busy(self)):
            return
        self.plan_quiet("tray")
        self.really_quit()

    def plan_quiet(self, relaunch):
        """Поставить после выхода. Отметка нужна, чтобы неудачная установка не повторялась по кругу."""
        stats.track("app.update")
        stats.flush_soon()
        self.set_option(quiet.TRIED, quiet.pair(self.release["version"]))
        self.after_quit = (self.setup_path, relaunch)
        self.no_light = True

    def app_button(self):
        if self.release:
            self.update_action()
        elif not appupdate.enabled():
            self.app_card.say("Обновления работают в установленной программе")
        else:
            self.app_card.say("Проверяю…", busy=True)
            self.check_release(True)

    def check_release(self, asked=False):
        if self.stage in ("load", "install"):
            return

        self.release_checked = time.monotonic()

        def work():
            try:
                self.bridge.release.emit(appupdate.check(), asked, "")
            except Exception as exc:
                self.bridge.release.emit(None, asked, appupdate.reason(exc))

        threading.Thread(target=work, daemon=True).start()

    def on_release(self, release, asked, error):
        if self.stage in ("load", "install"):
            return
        if not release:
            if asked:
                self.app_card.say(error or f"{__version__}: самая свежая")
            return
        fresh = not self.release or self.release["version"] != release["version"]
        if fresh:
            self.stage, self.setup_path = "offer", None
        self.release = release
        if asked:
            self.dismissed, self.asked_update = "", True
        elif fresh:
            self.asked_update = False
        self.paint_tray()
        if fresh or asked:  # фоновая проверка не стирает «скачано» и текст ошибки
            self.show_update()
        if self.hushed() and self.stage in ("offer", "error"):
            self.fetch_update()

    def show_update(self, detail="", progress=0.0):
        """Одно состояние обновления сразу в строке на главном и в настройках."""
        version = self.release["version"]
        self.update_share = progress        # видно и с других моих компьютеров
        line, note = {
            "offer": (f"Новая {version}", ""),
            "load": (f"Качаю {progress * 100:.0f}%", detail),
            "ready": (f"Установить {version}",
                      "Встанет сама, когда не помешает" if self.hushed() else "Поставлю, когда нажмёшь"),
            "install": ("Обновляю…", "Программа сейчас перезапустится"),
            "error": ("Повторить", detail),
        }[self.stage]
        self.app_card.offer(self.stage, version, note, progress)
        if self.hushed():
            return
        if self.tray:
            self.tray.update_stage, self.tray.update_share = self.stage, progress
            self.tray.show_update_item()
        if self.dismissed != version:
            self.update_line.show_state(self.stage, line, note, progress)
            self.head.want(self.update_line, True)
            self.sync_catcher()
            self.raise_chrome()

    def dismiss_update(self):
        self.dismissed = self.release["version"]
        self.head.want(self.update_line, False)

    def check_signin_copy(self):
        """После обновления экран входа по лицу остаётся старым, пока его не обновят с разрешения Windows."""
        from .signin import store as signin
        if not signin.stale():
            return
        text = "Вход по лицу ещё старый: Настройки → Блокировка → «Обновить экран входа»"
        if self.tray and (not self.isVisible() or self.gate):
            self.tray.icon.showMessage(NAME, text, self.tray.icon.icon(), 8000)
        else:
            self.notice(text)

    def tray_update(self):
        """Один щелчок в трее: скачать и поставить. Вход в аккаунт для этого не нужен."""
        if not self.release or self.stage == "install" or self.stage == "load" and self.asked_update:
            return
        self.install_after = True
        self.update_action()

    def tray_tell(self, text):
        """Окно спрятано или на нём вход: о неудаче обновления говорит значок."""
        if self.tray and (not self.isVisible() or self.gate):
            self.tray.icon.showMessage(NAME, text, self.tray.icon.icon(), 6000)

    def update_action(self):
        """Один щелчок качает, второй (уже по кнопке «Обновить») ставит."""
        if not self.release:
            return
        if self.stage == "load" and not self.asked_update:   # уже качается тихо: дальше показываем
            self.asked_update = True
            self.paint_tray()
            return self.show_update()
        if self.stage in ("load", "install"):
            return
        if self.setup_path and os.path.isfile(self.setup_path):
            self.asked_update = True
            return self.install_update()
        self.asked_update = True
        self.paint_tray()
        self.fetch_update()

    def fetch_update(self):
        self.stage = "load"
        self.show_update()
        release = self.release

        def work():
            try:
                path = appupdate.download(
                    release, lambda *state: self.bridge.upgrade.emit("load", state))
                self.bridge.upgrade.emit("ready", str(path))
            except Exception as exc:
                self.bridge.upgrade.emit("error", f"Не удалось скачать. {appupdate.reason(exc)}")

        threading.Thread(target=work, daemon=True).start()

    def on_upgrade(self, stage, value):
        self.stage = stage
        if stage == "load":
            done, total = value
            detail = f"{done // 1048576} из {total // 1048576} МБ" if total else ""
            return self.show_update(detail, done / total if total else 0.0)
        if stage == "ready":
            self.setup_path = value
            self.show_update()
            if self.install_after:
                self.install_update()
            return
        if stage == "quit":  # замена подготовлена: выходим, новая версия откроется сама
            self.no_light = True
            return self.really_quit()
        self.show_update(value)
        if self.install_after:
            self.install_after = False
            self.tray_tell(value)

    def install_update(self):
        stats.track("app.update")
        stats.flush_soon()
        if (self.installing or self.updating() or self.converter.state == "work"
                or self.compressor.state == "work"
                or any(t.status == "run" for t in self.tasks)):
            self.stage = "error"
            wait = "Дождись конца загрузки и нажми ещё раз."
            if self.install_after:
                self.install_after = False
                self.tray_tell(wait)
            return self.show_update(wait)
        self.stage = "install"
        self.show_update()
        if MAC:  # распаковка образа занимает секунды: окно не должно замирать
            path, signal = self.setup_path, self.bridge.upgrade

            def work():
                try:
                    appupdate.install(path)
                    signal.emit("quit", None)
                except Exception as exc:
                    signal.emit("error", f"Не удалось обновить. {appupdate.reason(exc)}")

            threading.Thread(target=work, daemon=True).start()
            return
        try:
            appupdate.install(self.setup_path)
        except Exception as exc:
            self.stage = "error"
            return self.show_update(f"Не удалось обновить. {appupdate.reason(exc)}")
        self.no_light = True
        self.really_quit()  # установщик сам запустит новую версию

    # --- события окна -------------------------------------------------
    def dragEnterEvent(self, event):
        if self.gate:  # пока условия не приняты, файлы не берём
            return
        data = event.mimeData()
        if not self.radar.isHidden():
            if local_files(data) or dropclip.offer_of(data):  # файлы, ссылка или текст
                event.acceptProposedAction()
            return
        if not self.phone_page.isHidden():  # на мосту брошенные файлы едут на телефон
            carried = local_files(data)
            if carried:
                event.acceptProposedAction()
                self.phone_page.drag_enter(len(carried), event.position())
            return
        self.close_peek(back=False)
        chat, carried = self.chat_page(), local_files(data)
        if chat and chat.gate.locked and carried:
            return event.acceptProposedAction()   # примем, чтобы объяснить при отпускании
        if chat and carried:  # в чате LOVI AI свой приём файлов
            event.acceptProposedAction()
            chat.drop_fx.enter(carried, chat.mapFrom(self, event.position().toPoint()))
            return
        if local_files(data):
            if self.state not in ("home", "smart") or self.intro:
                return
            self.close_drawer()
            self.sheet.set_open(False)
            self.logins.dismiss()
            event.acceptProposedAction()
            if self.section in (CONVERTER, COMPRESSOR):
                self.portal.open(self.section)
            self.island.raise_()
            self.raise_chrome()
            self.island.set_hunt(True)
            self.warm_zones(True)
        elif engine.find_urls(data.text() or " ".join(u.toString() for u in data.urls())):
            event.acceptProposedAction()
            self.hot = True

    def warm_zones(self, on):
        """Пунктирная рамка открытого инструмента оживает, пока файл несут над окном: событий мыши у неё в это время нет."""
        page = self.tools.page
        for zone in page.findChildren(DropZone) if page else ():
            if zone.isVisible() or not on:
                zone.warm(on)

    def chat_page(self):
        """Открытый на экране чат LOVI AI или None."""
        page = self.tools.page
        return page if page and page.key == "llm" and page.isVisible() else None

    def dragMoveEvent(self, event):
        if not self.radar.isHidden():
            self.radar.drag_at(event.position())
            return event.acceptProposedAction()
        chat = self.chat_page()
        if chat:
            chat.drop_fx.move_to(chat.mapFrom(self, event.position().toPoint()))
        if not self.phone_page.isHidden():
            self.phone_page.drag_move(event.position())
        if self.island.hunting:
            self.island.drag_at(event.position())
        event.acceptProposedAction()

    def dragLeaveEvent(self, _):
        self.hot = False
        self.warm_zones(False)
        if self.chat_page():
            self.chat_page().drop_fx.leave()
        self.phone_page.drag_leave()
        self.radar.drag_at(None)
        self.portal.close_()
        self.island.set_hunt(False)

    def dropEvent(self, event):
        data = event.mimeData()
        self.hot = False
        self.warm_zones(False)
        files = local_files(data)
        if not self.radar.isHidden():
            self.radar.dropped(event.position(), files or dropclip.from_mime(data))
            return event.acceptProposedAction()
        if not self.phone_page.isHidden():
            self.phone_page.dropped(event.position())
            self.phone_page.add(files)
            return event.acceptProposedAction()
        chat = self.chat_page()
        if chat and files and chat.gate.locked:
            chat.refuse_files()
            return event.acceptProposedAction()
        if chat and files:
            stats.track("app.drop")
            before = len(chat.attached)
            self.tools.take(files)
            chat.drop_fx.drop(chat.mapFrom(self, event.position().toPoint()),
                              len(chat.attached) > before)
            return event.acceptProposedAction()
        if files:
            target = self.island.zone_at(event.position())
            self.island.set_hunt(False)
            if target is None:  # мимо целей: файл берёт открытый раздел
                target = self.section
            if target == TOOLS:
                stats.track("app.drop")
                self.portal.close_()
                self.set_section(TOOLS)
                self.tools.take(files)
            elif target in (CONVERTER, COMPRESSOR):
                stats.track("app.drop")
                self.take_files(target, files)
                self.portal.swallow(target)
                self.island.raise_()
                self.raise_chrome()
            else:
                self.portal.close_()
            event.acceptProposedAction()
            return
        urls = engine.find_urls(" ".join(u.toString() for u in data.urls()) or data.text())
        self.sheet.set_open(False)
        self.logins.dismiss()
        if urls:
            self.set_section(LOADER)
            self.go_home()
            self.input.setText(urls[0])
            self.submit()

    def keyPressEvent(self, event):
        if is_paste(event):
            self.paste()
        else:
            super().keyPressEvent(event)

    def hideEvent(self, event):
        self.keep_size()
        super().hideEvent(event)

    def closeEvent(self, event):
        from .visor import engine as visor
        if (visor._shared and visor._shared.on and visor._shared.settings()["background"] and not self.quitting
                and not QApplication.instance().isSavingSession()):
            event.ignore()      # Visor просили оставить: прячемся, вернуться можно нажатием на чёлку
            self.hide()
            self.guard.hid()
            return
        if self.zoom:
            self.zoom.finish()
        app = QApplication.instance()
        if self.tray and not self.quitting and not app.isSavingSession():
            event.ignore()  # прячемся в трей: загрузки и конвертер продолжают работать
            self.hide()
            self.guard.hid()
            self.tray.hint()
            self.ai_keeper.away()
            return
        if not self.quitting and not app.isSavingSession() and taskdock.collect(self):
            event.ignore()
            self.ask_quit()
            return
        if not self.close_viewers():
            event.ignore()
            return
        if self.torrents:
            self.torrents.stop()
        self.phone_page.shut()
        self.spot.shutdown()
        self.radar.shutdown()
        if getattr(self, "chat_hub", None):
            self.chat_hub.shutdown()          # вышли из программы: переписка в памяти пропадает
        self.tools.shutdown()
        if visor._shared:
            visor._shared.stop()
        if getattr(self, "wish", None):
            self.wish.shutdown()
        from .timer import engine as timer   # «Не спать» отпускаем вместе с программой
        if timer._shared:
            timer._shared.shutdown()
        if self.devices:
            self.devices.shutdown()
        if getattr(self, "dock", None) and self.dock.later.isActive():
            dockshelf.save(self.dock.state)
        if (not app.isSavingSession() and not self.no_light and self.stage == "ready" and self.hushed()
                and self.setup_path and os.path.isfile(self.setup_path)):     # вышли сами: лучший момент
            self.plan_quiet("light" if background.wanted(self.settings) else "")
        stays = [] if app.isSavingSession() else background.leave(self)   # что живёт дальше без окна
        if getattr(self, "hotkey", None):
            self.hotkey.shutdown()
        if getattr(self, "desk", None):
            self.desk.shutdown()
        if getattr(self, "dock", None):
            self.dock.handover() if "dock" in stays else self.dock.shutdown()
        if self.tray:
            self.watcher.set_on(False)
            self.drop.vanish()
            self.card.vanish()
            self.tray.icon.hide()
            self.server.close()
            app.setQuitOnLastWindowClosed(True)
        self.setWindowOpacity(0)  # окно исчезает сразу, уборка идёт уже без него
        self.token += 1
        self.converter.shutdown()
        self.compressor.shutdown()
        prober.drop()
        for task in self.tasks:
            task.stop()
        self.save()
        if self.browser:
            self.browser.shutdown()
            self.browser = None
        event.accept()


def is_paste(event):
    return event.matches(QKeySequence.Paste) or bool(
        event.modifiers() & Qt.ControlModifier and event.key() == 0x041C)


class LinkInput(QLineEdit):
    """Ctrl+V сразу запускает поимку."""

    def __init__(self, window):
        super().__init__()
        self.window_ = window

    def keyPressEvent(self, event):
        if is_paste(event):
            self.window_.paste()
        else:
            super().keyPressEvent(event)


def local_files(data):
    """Пути файлов с диска; ссылки из браузера сюда не попадают."""
    urls = data.urls()
    if urls and all(u.isLocalFile() for u in urls):
        return [u.toLocalFile() for u in urls]
    return []


def pasted_picture(mime):
    """Картинка из буфера (скриншот) как файл — чтобы открытый инструмент мог её взять."""
    if not mime.hasImage() or mime.hasText():
        return []
    image = QImage(mime.imageData())
    if image.isNull():
        return []
    path = os.path.join(tempfile.mkdtemp(prefix="lovi-paste-"),
                        f"вставка-{time.strftime('%Y%m%d-%H%M%S')}.png")
    return [path] if image.save(path, "PNG") else []


def round_path(cx, cy, w, h, k):
    """Фигура из тех же четырёх дуг, что и капля: k .56 овал, .9 мягкий квадрат."""
    l, r, top, bottom = cx - w / 2, cx + w / 2, cy - h / 2, cy + h / 2
    x, y = w / 2 * k, h / 2 * k
    path = QPainterPath(QPointF(cx, top))
    path.cubicTo(cx + x, top, r, cy - y, r, cy)
    path.cubicTo(r, cy + y, cx + x, bottom, cx, bottom)
    path.cubicTo(cx - x, bottom, l, cy + y, l, cy)
    path.cubicTo(l, cy - y, cx - x, top, cx, top)
    return path


def blend(a, b, t):
    """Промежуточная фигура между двумя путями одинакового строения."""
    points = []
    for i in range(a.elementCount()):
        one, two = a.elementAt(i), b.elementAt(i)
        points.append(QPointF(one.x + (two.x - one.x) * t, one.y + (two.y - one.y) * t))
    path = QPainterPath(points[0])
    for i in range(1, len(points), 3):
        path.cubicTo(*points[i:i + 3])
    return path


def drop_path(cx, cy, w, h, sharp):
    """Капля: sharp 0 почти круг, 1 с заострённой верхушкой."""
    top, k = cy - h / 2, .55
    tip = 1 - .26 * sharp
    path = QPainterPath(QPointF(cx, top))
    path.cubicTo(cx + w / 2 * k * tip, top, cx + w / 2, cy - h / 2 * k, cx + w / 2, cy + h * .04)
    path.cubicTo(cx + w / 2, cy + h / 2 * .8, cx + w / 2 * k, cy + h / 2, cx, cy + h / 2)
    path.cubicTo(cx - w / 2 * k, cy + h / 2, cx - w / 2, cy + h / 2 * .8, cx - w / 2, cy + h * .04)
    path.cubicTo(cx - w / 2, cy - h / 2 * k, cx - w / 2 * k * tip, top, cx, top)
    return path


def screen_first():
    """Окно важнее фоновой работы: анимации не ждут, пока закончит разбор, скачивание или модель.

    Питон отдаёт очередь другому потоку раз в 5 мс, а кадру она нужна десятки раз: с тяжёлой работой в
    фоне выходило два кадра в секунду. С десятой долей миллисекунды — около пятидесяти."""
    sys.setswitchinterval(1e-4)
    if sys.platform == "win32":
        try:                 # модель занимает все ядра: главный поток получает своё первым
            import ctypes
            kernel = ctypes.windll.kernel32
            kernel.GetCurrentThread.restype = ctypes.c_void_p
            kernel.SetThreadPriority(ctypes.c_void_p(kernel.GetCurrentThread()), 1)
        except (OSError, AttributeError):
            pass


def title_bar(window, dark):
    """Тёмный заголовок окна в Windows 10/11."""
    if os.name != "nt":
        return
    try:
        import ctypes
        value = ctypes.c_int(int(dark))
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            ctypes.c_void_p(int(window.winId())), 20, ctypes.byref(value), ctypes.sizeof(value))
    except Exception:
        journal.note()


def loaders_line():
    """Что за загрузчики стоят и что за ними следить не надо."""
    return f"Обновляются сами · {versions()}" if appupdate.enabled() else versions()


def versions():
    try:
        from yt_dlp.version import __version__ as video
        from gallery_dl.version import __version__ as photo
        return f"yt-dlp {video}\ngallery-dl {photo}"
    except Exception:
        return "Версии загрузчиков определить не удалось"


def make_icon():
    return QIcon(icon_pixmap())


def run():
    if os.name == "nt":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("bgashev.lovi")
    QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)  # нужно встроенному браузеру
    app = clip.App(sys.argv)
    screen_first()
    app.setStyle("Fusion")
    tips.install(app)
    typeface.load()
    face = app.font()  # размер остаётся системным, семейство своё
    face.setFamilies(FAMILIES)
    face.setHintingPreference(QFont.PreferNoHinting)     # иначе мелкая «а» на Windows похожа на «ә»
    if not MAC:
        face.setPointSize(10)
    app.setFont(face)
    wanted = shellmenu.request(sys.argv)  # файлы из меню Проводника
    message = shellmenu.pack(wanted)
    if clip.wake_running(message):  # LOVI уже открыта: отдаём всё ей
        return 0
    lock = clip.claim()
    until = time.monotonic() + 20
    while not lock and time.monotonic() < until:  # соседняя копия как раз запускается
        if clip.wake_running(message):
            return 0
        time.sleep(.2)
        lock = clip.claim()
    app.lock = lock
    upkeep.start(app)
    window = Window()
    shadow.attach(window)   # лёгкая тень вокруг окна
    window.ensure_server()
    stats.track("launch")
    stats.track("app.dark" if window.dark_now() else "app.light")
    if wanted:
        stats.track("app.explorer")
    previous_hook = sys.excepthook

    def count_crash(*info):
        stats.track("app.crash")
        previous_hook(*info)

    sys.excepthook = count_crash
    window.start_stats()
    viewing = bool(wanted) and wanted[0] in (shellmenu.VIEW, shellmenu.PACK, shellmenu.EXTRACT)

    def opened(path):  # на Mac файлы приходят событием, а не строкой запуска
        nonlocal viewing
        if os.path.isfile(path) or path.startswith("magnet:"):
            section = shellmenu.VIEW if viewers.kind_of(path) else shellmenu.PHONE
            viewing = viewing or section == shellmenu.VIEW
            window.message(shellmenu.pack((section, [path])))

    app.on_file = opened
    def leaving():
        window.keep_size()
        window.taskdock.look_drafts()
        for view in window.viewers.values():
            view.shutdown()
        if window.torrents:
            window.torrents.stop()

    app.aboutToQuit.connect(leaving)
    app.commitDataRequest.connect(lambda _: setattr(window, "after_quit", None))   # выключают компьютер
    QTimer.singleShot(4500, window.resume_torrents)
    if MAC:  # Mac сам не ставит безрамочное окно по центру
        free = app.primaryScreen().availableGeometry()
        window.move(free.center() - window.rect().center())
        QShortcut(QKeySequence(QKeySequence.Close), window, activated=window.close)  # Cmd+W
    # окно живо несколько секунд — запуск удался (пометку ставит main.py для LOVI-Update.exe)
    QTimer.singleShot(8000, lambda: (store.data_dir() / "starting.flag").unlink(missing_ok=True))
    window.mark_account()
    from .locker import keeper as locker_keeper
    locker_keeper.startup()                 # Locker: довести прерванное и запереть оставшееся открытым
    asking = window.require_terms() or window.require_account()
    window.guard.lock()                     # PIN спрашиваем при каждом запуске, если он задан
    if not wanted:  # открыли файл из системы — стартовый экран не навязываем
        window.open_start()
    if wanted:
        window.message(message)

    def show_main():
        if viewing and not asking:  # открыли файл: показываем только просмотрщик
            window.skip_intro()
        else:
            window.play_intro()
            window.show()

    ask = background.asked(sys.argv)          # открыли из Dock или виджета, пока LOVI была закрыта
    if ask:
        QTimer.singleShot(0, lambda: background.apply(window, ask))
    if "--tray" in sys.argv and window.tray and not asking:  # автозапуск: тихо садимся в трей
        window.skip_intro()
    elif MAC and not wanted:
        QTimer.singleShot(250, show_main)  # файл из Finder приходит чуть позже запуска
    else:
        show_main()
    code = app.exec()
    if window.after_quit:       # автообновление: всё уже закрыто, ставим
        lock = getattr(app, "lock", None)
        if lock:
            lock.unlock()
        try:
            appupdate.install(*window.after_quit)
        except Exception:
            sys.excepthook(*sys.exc_info())
    return code
