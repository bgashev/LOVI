"""«Messenger»: большое окно инструмента."""
import os
import sys
import threading
import time

from PySide6.QtCore import QEasingCurve, QEvent, QPoint, QRect, QRectF, Qt, QTimer, QUrl, QVariantAnimation, Signal
from PySide6.QtGui import (QColor, QCursor, QDesktopServices, QGuiApplication, QKeySequence, QPen, QPixmap, QRegion,
                           QShortcut)
from PySide6.QtWidgets import QApplication, QFileDialog, QFrame, QHBoxLayout, QLineEdit, QScrollArea, QToolButton, QWidget, QWidgetAction

from .. import appupdate, bridge
from ..studio import TOP, FullPage, face, menu, text
from ..toolparts import painter
from ..voiceparts import header, place_header
from ..widgets import T
from . import extras, loader, pins, links, marks, polls, prefs, service, spoil, stickers, walls
from ..convert import AUDIO_TYPES as AUDIO, VIDEO_TYPES as VIDEO
from .bench import Bench, heavy
from .board import Board
from .reel import Reel
from .todo import Maker
from .heard import Transcriber
from .article import LONG, Composer, Reader
from .dictation import Dictation
from .draw import Round, appear, sign, signed, SPANS, span
from .find import Finder
from .effects import Stage, knock_sound
from .engine import BURNS, REACTIONS
from .picker import Picker, about as about_tool
from .sheets import Sheet
from .sonar import Sonar
from .space import Space
from .seek import Seek
from .stick import Hints, Panel
from .styler import KEYS, Styler
from .recbar import Lift, Trim, Wave
from .sound import Player, Recorder
from .view import People, Talk, avatar, brief, clock, my_photo, quoted

SIDE, LEFT, GAP, HEAD_H, BAR = 22, 250, 10, 64, 60
NARROW, BROAD, TALK = 210, 360, 440      # список уже и шире не бывает; переписке не меньше TALK


class ChatPage(FullPage):
    key, title, empty = "chat", "Messenger", ""
    want, least = (1040, 680), (900, 580)
    verified_code = Signal(str, object)
    spoken = Signal(str, str, object)     # id собеседника, id сообщения («» — отправить), (wav, секунды) или причина

    def __init__(self, box, hub=None):
        super().__init__(box)
        self.consent.hide()
        self.hub = hub or service.shared(box.host)
        self.engine = self.hub.engine
        self.current = None
        self.wanted = int(self.box.host.settings.get("chat_side") or LEFT)   # какую ширину списка выбрал человек
        self.drag = None                   # тянут границу: смещение мыши от края списка
        self.grip_hot = False
        self.setMouseTracking(True)
        self.message, self.said = "", 0.0
        self.updating_wish = 0.0
        self.player = Player(self)
        self.recorder = Recorder(self)
        self.find = QLineEdit(self)
        self.find.setPlaceholderText("Поиск")
        self.find.setAccessibleName("Поиск")
        self.find.textChanged.connect(lambda _: self.reload())
        self.people = People()
        self.people.picked.connect(self.pick)
        self.people.asked.connect(self.person_menu)
        self.people.manual.connect(lambda: self.find_by_ip())
        self.list = self.scroller(self.people)
        self.talk = Talk(self.player)
        self.talk.act.connect(self.act)
        self.talk.menu.connect(self.context)
        self.flow = self.scroller(self.talk)
        self.glides = [extras.Glide(self.flow), extras.Glide(self.list)]
        self.player.moved.connect(self.talk.update)
        self.player.moved.connect(self.take_moved)
        self.lock = Round(self, "lock", "Сквозное шифрование", self.check, 30, label="Сверить значки")
        self.clip = Round(self, "plus", "Прикрепить", self.attach_menu, 40)
        self.field = QLineEdit(self)
        self.field.setPlaceholderText("Сообщение")
        self.field.setAccessibleName("Сообщение")
        self.field.setMaxLength(8000)
        self.drafts = {}          # собеседник → недописанное
        self.editing = None       # id сообщения, которое сейчас исправляют
        self.field.textEdited.connect(self.typed)
        self.field.returnPressed.connect(self.send)
        self.send_btn = Round(self, "mic", "Записать голосовое или отправить", self.primary, 40, "ac", "on")
        self.send_btn.installEventFilter(self)
        self.cancel = Round(self, "x", "Отменить запись", self.drop_record, 40)
        self.wave = Wave(self)
        self.pause_btn = Round(self, "pause", "Пауза", self.pause_record, 34, "soft", "fg")
        self.cut_btn = Round(self, "scissors", "Остановить и обрезать", self.review_record, 34, "soft", "fg")
        self.take_play = Round(self, "play", "Прослушать", self.play_take, 34, "soft", "ac")
        self.trim = Trim(self)
        self.lift = Lift(self)
        self.held = None                    # держат микрофон: (точка, время)
        for item in (self.pause_btn, self.cut_btn, self.take_play):
            item.hide()
        self.burn = Round(self, "timer", "Исчезающие сообщения", self.burn_menu, 30)
        self.more_btn = Round(self, "more", "Ещё", self.head_menu, 30)        # остальное из шапки — здесь
        self.seek_btn = Round(self, "search", "Найти в переписке · Ctrl+F", lambda: self.seek.present(), 30)
        self.find_key = QShortcut(QKeySequence.Find, self, lambda: self.seek.present())
        self.find_key.setContext(Qt.WidgetWithChildrenShortcut)
        self.morph, self.morphing = 0.0, QVariantAnimation(self)    # 0: пусто, 1: набирают текст
        self.morphing.setDuration(180)
        self.morphing.setEasingCurve(QEasingCurve.OutCubic)
        self.morphing.valueChanged.connect(self.place_tools)
        self.voices = {}          # id сообщения → начитанный wav
        self.speaking = False
        self.cheered = set()
        self.spoken.connect(self.got_voice)
        self.recorder.level.connect(self.hear)
        self.recorder.full.connect(self.primary)
        self.sonar = Sonar(self)
        self.sonar.picked.connect(self.pick)
        self.knock_btn = Round(self, "knock", "Тук-тук", self.knock, 30)
        self.field.installEventFilter(self)
        self.gear = Round(self, "tune", "Настройки чата", lambda: self.options.present(), 38)
        words = "Не видно компьютер?"
        self.lost = Round(self, "wifi", words, self.find_by_ip, 34, "soft", "fg", words)
        self.composer = Composer(self)
        self.options = prefs.Prefs(self)
        self.finder = Finder(self)
        self.board = Board(self)
        self.bench = Bench(self)
        self.maker = Maker(self)
        self.reel = Reel(self)
        self.seek = Seek(self)
        self.pins = pins.Bar(self)
        self.space = Space(self)
        self.scribe = Transcriber(self)
        self.talk.peel = prefs.on(box.host.settings, "peel")
        self.composer.send.connect(self.send_article)
        self.reader = Reader(self)
        self.reader.listen.connect(self.listen_article)
        self.sheet = Sheet(self)
        self.loader = loader.Loader(self)
        self.chosen_bar = extras.Chosen(self, lambda: self.forward(set(self.talk.picking or ())), self.remove_chosen,
                                        self.end_choose)
        self.tray = extras.Tray(self, self.add)
        self.papers = extras.Wallpapers(self, self.wall, self.set_wall, self.wall_seen, self.set_wall_seen)
        self.flyer = extras.Flyer(self)
        self.talk.me = self.engine.id
        self.team_btn = Round(self, "users", "Новая группа", self.new_group, 38)
        self.team_maker = polls.NewGroup(self, self.make_group)
        self.poll_maker = polls.NewPoll(self, self.make_poll)
        self.talk.fresh.connect(lambda mid: QTimer.singleShot(0, lambda: self.fly(mid)))
        self.picker = Picker(self)
        self.picker.picked.connect(self.send_tool)
        self.smile = Round(self, "smile", "Эмодзи и стикеры", self.toggle_stickers, 32)
        self.panel = Panel(self)
        self.panel.mode = self.box.host.settings.get("chat_panel", "stickers")
        self.panel.typed.connect(self.add_emoji)
        self.panel.switched.connect(lambda mode: self.box.host.set_option("chat_panel", mode))
        self.panel.pack = next(iter(r.partition(":")[0] for r in self.recent() if stickers.spec(r)), "cat")
        self.panel.picked.connect(self.send_sticker)
        self.panel.veiled.connect(lambda sid: (self.set_veil(True), self.send_sticker(sid)))
        self.veil = False                  # следующее отправленное уйдёт под спойлером
        self.veil_btn = Round(self, "eyeoff", "Спойлер (выделенный текст: Ctrl+Shift+P)", self.spoiler, 32)
        self.field.selectionChanged.connect(lambda: self.veil_btn.update())
        self.answer = None                 # id сообщения, на которое отвечаем
        self.answer_off = Round(self, "x", "Не отвечать", self.drop_answer, 28)
        self.answer_off.hide()
        # «без звука» и таймер: правой кнопкой по «Отправить», выбранное видно над полем
        self.send_btn.setContextMenuPolicy(Qt.CustomContextMenu)
        self.send_btn.customContextMenuRequested.connect(lambda at: self.how_menu(self.send_btn.mapToGlobal(at)))
        self.how_chip = Round(self, "mute", "Как отправить", lambda: self.how_menu(), 28)
        self.how_off = Round(self, "x", "Отправить обычно", self.drop_how, 28)
        self.how_chip.hide()
        self.how_off.hide()
        self.how_shown = ""
        self.styler = Styler(self, self.field, self.typed)
        self.dictate = Dictation(self)
        self.hints = Hints(self)
        self.hints.picked.connect(self.send_hint)
        self.stage = Stage(self)
        self.hub.codes = self.show_code
        self.verified_code.connect(self.got_code)
        self.hub.happened.connect(self.heard)
        self.clock = QTimer(self)
        self.clock.setInterval(1000)
        self.clock.timeout.connect(self.second)
        self.style_fields()
        self.arrange()
        self.reload()

    def scroller(self, widget):
        area = QScrollArea(self)
        area.setFrameShape(QFrame.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        area.setWidget(widget)
        area.viewport().setAutoFillBackground(False)
        widget.setAutoFillBackground(False)
        return area

    def place_tools(self, share):
        """Кнопки внутри поля: пусто — стикеры и диктовка, печатаешь — спойлер и диктовка."""
        self.morph = share = float(share)
        box = self.field.geometry()
        live = not self.field.isHidden() and self.field.isEnabled()
        x, y = box.x() + box.width() - 40, box.y() + 3
        self.dictate.button.move(x, y)
        self.dictate.button.setVisible(live)
        slot = x - 34
        for button, shown, slide in ((self.smile, 1 - share, share), (self.veil_btn, share, 1 - share)):
            button.alpha = shown
            button.move(slot + int(slide * 20), y)
            button.setVisible(live and shown > .05 and self.online())
            button.update()
        extra = 0
        if self.veil and share < .5 and live:          # спойлер включён заранее: глаз не прячем
            self.veil_btn.alpha = 1.0
            self.veil_btn.move(slot - 34, y)
            self.veil_btn.setVisible(True)
            extra = 34
        self.field.setTextMargins(0, 0, 66 + extra, 0)

    def online(self):
        peer = self.peer()
        return bool(peer and peer.online)

    def can_speak(self):
        """Набранный текст можно озвучить и отправить голосом."""
        return bool(self.field.text().strip()) and not self.speaking and bool(self.peer())

    def style_fields(self):
        field = (f"QLineEdit {{ background: {T['soft']}; border: 1px solid transparent; border-radius: 19px; "
                 f"color: {T['fg']}; padding: 0 16px; selection-background-color: {T['ac']}; }}"
                 f"QLineEdit:focus {{ border: 1px solid {T['line']}; }}")
        for line in (self.find, self.field):
            line.setFont(face(13, 500))
            line.setStyleSheet(field)
        bar = (f"QScrollArea {{ background: transparent; }} QScrollBar:vertical {{ width: 6px; background: transparent; margin: 4px 0; }}"
               f"QScrollBar::handle:vertical {{ background: {T['line']}; border-radius: 3px; min-height: 30px; }}"
               "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }"
               "QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: none; }")
        for area in (self.list, self.flow):
            area.setStyleSheet(bar)
            area.widget().setStyleSheet("background: transparent;")

    def retheme(self):
        super().retheme()
        self.style_fields()

    # --- раскладка ---
    def side(self):
        room = self.width() - 2 * SIDE - GAP - TALK
        return int(max(NARROW, min(self.wanted, BROAD, max(LEFT, room))))

    def grip(self):
        left = self.boxes()[0]
        return QRectF(left.right() - 4, left.y(), GAP + 8, left.height())

    def boxes(self):
        top = TOP + 62
        left = QRectF(SIDE, top, self.side(), self.height() - top - 18)
        right = QRectF(left.right() + GAP, TOP + 4, self.width() - left.right() - GAP - SIDE,
                       self.height() - TOP - 22)
        return left, right

    def arrange(self):
        if not hasattr(self, "sheet"):
            return
        place_header(self, TOP, SIDE)
        left, right = self.boxes()
        wide = int(left.width())
        self.find.setGeometry(int(left.x()), int(left.y()), wide - 92, 38)
        self.team_btn.move(int(left.x()) + wide - 84, int(left.y()))
        self.gear.move(int(left.x()) + wide - 38, int(left.y()))
        self.options.setGeometry(self.rect())
        self.finder.setGeometry(self.rect())
        self.board.fill()
        self.bench.fill()
        self.maker.fill()
        self.reel.fill()
        self.seek.fill()
        self.space.fill()
        self.list.setGeometry(int(left.x()) + 6, int(left.y()) + 54, wide - 12, int(left.height()) - 54 - 72)
        self.people.setFixedWidth(wide - 12)
        self.people.fill()
        x, y, w = int(right.x()), int(right.y()), int(right.width())
        bottom = int(right.bottom())
        self.flow.setGeometry(x + 2, y + HEAD_H, w - 4, bottom - y - HEAD_H - BAR)
        self.more_btn.move(x + w - 44, y + 17)
        self.seek_btn.move(x + w - 82, y + 17)
        row = bottom - 50
        self.clip.move(x + 12, row)
        self.field.setGeometry(x + 60, row + 1, w - 120, 38)
        self.cancel.move(x + 12, row)
        self.wave.setGeometry(x + 60, row, w - 60 - 60 - 80, 40)
        self.pause_btn.move(x + w - 136, row + 3)
        self.cut_btn.move(x + w - 96, row + 3)
        self.take_play.move(x + 58, row + 3)
        self.trim.setGeometry(x + 100, row, w - 160, 40)
        self.lift.move(x + w - 52, row - 86)
        self.send_btn.move(x + w - 52, row)
        self.chosen_bar.setGeometry(x + 2, bottom - BAR + 1, w - 4, BAR - 3)
        self.tray.setGeometry(self.rect())
        self.loader.setGeometry(self.rect())
        self.papers.setGeometry(self.rect())
        self.team_maker.setGeometry(self.rect())
        self.poll_maker.setGeometry(self.rect())
        self.sheet.setGeometry(self.rect())
        self.lost.move(int(right.center().x() - self.lost.width() / 2), int(right.bottom()) - 72)
        self.picker.setGeometry(self.rect())
        self.sonar.setGeometry(right.toRect().adjusted(2, 2, -2, -2))
        for cover in (self.composer, self.reader, self.stage):
            cover.setGeometry(self.rect())
        self.reload()

    # --- кто и что на экране ---
    def peer(self):
        return self.engine.chat(self.current)

    def group(self):
        return self.engine.groups.get(self.current)

    def old_ones(self):
        """Компьютеры со старой LOVI: Drop их видит, а чата у них ещё нет."""
        radar = getattr(self.box.host, "radar", None)
        found = getattr(radar, "service", None)
        if not found or not found.running:
            return []
        mine = {p.ip for p in self.engine.contacts()}
        return [p["name"] for p in found.peers() if not p.get("ver") and p["ip"] not in mine]

    def reload(self):
        if not hasattr(self, "sheet"):
            return
        query = self.find.text().strip().lower()
        everyone = self.engine.contacts()
        rows = []
        teams = [g for g in self.engine.groups.values() if query in g.name.lower()]
        if teams:
            rows.append(("head", "Группы"))
            rows += [("peer", g.id, g.name, g.online, self.line_of(g), clock(g.log[-1]["ts"]) if g.log else "", g.unread)
                     for g in teams]
        for online, title in ((True, "Сейчас в сети"), (False, "Не в сети")):
            group = [p for p in everyone if p.online == online and query in p.name.lower()]
            if group:
                rows.append(("head", title))
                rows += [("peer", p.id, p.name, p.online, self.line_of(p),
                          clock(p.log[-1]["ts"]) if p.log else "", p.unread) for p in group]
        old = [n for n in self.old_ones() if query in n.lower()]
        if old:
            rows.append(("head", "Нужно обновить"))
            rows += [("old", name) for name in old]
        if not rows:
            rows = [("head", "Никого не нашлось")] if query else [("seek",)]
        self.people.muted, self.people.teams = self.muted(), set(self.engine.groups)
        self.talk.plain = bool(self.group())
        self.people.show_rows(rows, self.current)
        peer = self.peer()
        self.sonar.show_peers([(p.id, p.name) for p in everyone if p.online], self.engine.name)
        self.sonar.setVisible(peer is None)
        self.lost.setVisible(peer is None and not self.people.seeking())   # на пустом списке та же кнопка слева
        self.lost.raise_()
        for cover in (self.composer, self.reader, self.sheet, self.picker, self.options, self.finder, self.board, self.bench, self.maker, self.reel, self.space, self.seek, self.styler, self.stage):
            if cover.isVisible():
                cover.raise_()
        self.knock_btn.setVisible(False)                   # живут в меню «Ещё»
        self.knock_btn.setEnabled(bool(peer and peer.online))
        ready = bool(peer and peer.online)
        recording = self.recorder.source is not None
        if not ready or recording:
            self.dictate.cancel()
        if not ready and (recording or self.trim.data):
            self.drop_record()
            recording = False
        review = bool(self.trim.data)
        for item in (self.clip, self.field):
            item.setVisible(bool(peer) and not recording and not review)
        self.clip.setEnabled(ready)
        self.field.setEnabled(bool(peer) and (ready or not self.group()))     # офлайн можно писать впрок
        if not ready or recording:
            self.panel.hide()
            self.hints.offer([])
        self.field.setPlaceholderText("Сообщение" if ready else "Не в сети — отправлю позже")
        self.send_btn.setVisible(ready or bool(peer and self.field.text().strip()))
        self.cancel.setVisible(recording or review)
        self.wave.setVisible(recording)
        self.pause_btn.setVisible(recording)
        self.cut_btn.setVisible(recording)
        self.take_play.setVisible(review)
        self.trim.setVisible(review)
        self.send_btn.glyph = "up" if recording or review or self.field.text().strip() else "mic"
        self.send_btn.update()
        self.fit_field()
        self.lock.setVisible(bool(peer) and not self.group())
        self.burn.setVisible(False)
        self.more_btn.setVisible(bool(peer))
        self.seek_btn.setVisible(bool(peer))
        self.burn.setEnabled(ready)
        if peer:
            from PySide6.QtGui import QFontMetrics
            safe = peer.id in self.engine.verified
            label = "" if safe else "Сверить"           # сверено — остаётся маленький замок у имени
            if self.lock.label != label or not self.lock.width():
                self.lock.label = label
            self.lock.setAccessibleName("Зашифровано" if safe else "Сверить значки")
            self.lock.setToolTip("Зашифровано" if safe else "Сверить значки")
            self.lock.setFixedHeight(22)
            self.lock.setFixedWidth(QFontMetrics(face(12, 700)).horizontalAdvance(label) + 44 if label else 22)
            self.lock.ink = "ok" if safe else "ac"
            right = self.boxes()[1]
            room = int(right.width()) - 66 - 96 - self.lock.width()
            name = min(QFontMetrics(face(14, 700)).horizontalAdvance(peer.name), room)
            if label:                                   # «Сверить» — по центру плашки, правее имени и статуса
                wide = max(name, min(QFontMetrics(face(11, 500)).horizontalAdvance(self.head_state(peer)), room))
                self.lock.move(int(right.x()) + 66 + wide + 12, int(right.y()) + (HEAD_H - 22) // 2)
            else:
                self.lock.move(int(right.x()) + 66 + name + 6, int(right.y()) + 12)
            self.lock.update()
            short = {0: "", 10: "10 с", 60: "1 мин", 3600: "1 ч", 86400: "1 д"}[peer.burn]
            self.burn.label = short
        bar = self.flow.verticalScrollBar()
        stuck = bar.value() >= bar.maximum() - 40 or self.talk.who != self.current
        self.pins.show_for(self.current, peer.log if peer else [])
        right = self.boxes()[1]
        top = int(right.y()) + HEAD_H + (pins.HIGH if self.pins.found else 0)
        self.pins.setGeometry(int(right.x()) + 2, int(right.y()) + HEAD_H, int(right.width()) - 4, pins.HIGH)
        area = self.flow.geometry()
        if area.y() != top:
            self.flow.setGeometry(area.x(), top, area.width(), area.bottom() + 1 - top)
        typing = bool(peer) and time.monotonic() - peer.typing_at < 4
        self.talk.peer_name = peer.name if peer else ""
        host = self.box.host
        loading = self.updating_wish and getattr(host, "stage", "") in ("load", "install")
        self.talk.update_share = getattr(host, "update_share", 0.0) if loading else None
        if typing and getattr(peer, "voicing", False):
            typing = "voice"
        self.talk.show_log(self.current, peer.log if peer else [], typing, max(320, self.flow.width() - 8))
        if stuck:
            QTimer.singleShot(0, lambda: bar.setValue(bar.maximum()))
        self.flow.setVisible(bool(peer))
        self.seen_now()
        self.update()

    def fit_field(self):
        """Набран текст — рядом с полем появляется «отправить голосом»."""
        right = self.boxes()[1]
        typed = self.field.text().strip()
        live = not self.field.isHidden() and self.field.isEnabled()
        on = bool(typed) and live
        peer = self.peer()
        if self.answer and self.engine.replying.get(self.current) != self.answer:   # ответ уже ушёл
            self.answer = None
        if self.answer and not (live and peer and peer.find(self.answer)):
            self.drop_answer(False)
        how = self.engine.extra.get(self.current) or {}
        if how.get("used"):                             # сообщение ушло — выбор был только для него
            QTimer.singleShot(0, lambda pid=self.current, seen=how: self.spend_how(pid, seen))
        words = self.how_words(how) if live else ""
        if self.editing and not (peer and peer.find(self.editing)):
            self.drop_edit(False)
        if self.editing:
            words = "Изменяю сообщение"
        lift = (44 if self.answer else 0) + (34 if words else 0)     # над полем: «как отправить» и «Ответ»
        area = self.flow.geometry()
        floor = int(right.bottom()) - BAR - lift
        if area.bottom() + 1 != floor:
            bar = self.flow.verticalScrollBar()
            stuck = bar.value() >= bar.maximum() - 40
            self.flow.setGeometry(area.x(), area.y(), area.width(), floor - area.y())
            if stuck:
                QTimer.singleShot(0, lambda: bar.setValue(bar.maximum()))
        if words != self.how_shown:
            self.how_shown = words
            if words:
                from PySide6.QtGui import QFontMetrics
                self.how_chip.label = words
                self.how_chip.glyph = "pencil" if self.editing else "mute" if how.get("quiet") else "timer"
                self.how_chip.setFixedWidth(QFontMetrics(face(12, 700)).horizontalAdvance(words) + 44)
                self.how_chip.update()
        self.how_chip.setVisible(bool(words))
        self.how_off.setVisible(bool(words))
        self.how_chip.move(int(right.x()) + 12, floor + 3)
        self.how_off.move(self.how_chip.x() + self.how_chip.width() + 4, floor + 3)
        self.answer_off.setVisible(bool(self.answer))
        self.answer_off.move(int(right.right()) - 42, int(right.bottom()) - BAR - 36)
        x, w, row = int(right.x()), int(right.width()), int(right.bottom()) - 50
        self.field.setGeometry(x + 60, row + 1, w - 120, 38)
        goal = 1.0 if on else 0.0
        if self.morphing.state() != QVariantAnimation.Running and self.morph != goal:
            self.morphing.setStartValue(self.morph)
            self.morphing.setEndValue(goal)
            self.morphing.start() if self.isVisible() else self.place_tools(goal)
        elif self.morphing.state() == QVariantAnimation.Running and self.morphing.endValue() != goal:
            self.morphing.stop()
            self.morphing.setStartValue(self.morph)
            self.morphing.setEndValue(goal)
            self.morphing.start()
        self.place_tools(self.morph)
        tips = live and peer and prefs.on(self.box.host.settings, "suggest")
        found = stickers.suggest(typed, self.recent(), min(8, (w - 30) // 68)) if tips and not self.panel.isVisible() else []
        if found != self.hints.found:
            self.hints.offer(found)
        if found:
            self.panel.hide()
            self.hints.move(max(x + 8, x + w - 12 - self.hints.width()), row - self.hints.height() - 8 - lift)
            self.hints.raise_()
        self.panel.fit(w - 24)
        if self.panel.isVisible():
            self.panel.move(x + w - 12 - self.panel.width(), row - self.panel.height() - 8 - lift)
            self.panel.raise_()

    def seen_now(self):
        """Переписка перед глазами — значит прочитано и уведомлять незачем."""
        shown = self.isVisible() and self.window().isActiveWindow() and not self.window().isMinimized()
        self.hub.watching = self.current if shown else None
        peer = self.peer()
        if shown and peer and peer.unread:
            self.engine.mark_read(peer.id)

    def pick(self, pid):
        if self.current != pid:
            self.loader.close_()
            self.seek.hide()
            if self.reel.isVisible():
                self.reel.close_()
            if self.board.isVisible():
                self.board.close_()
            self.dictate.cancel()
            self.drop_record()
            self.player.stop()
            self.drop_edit(False)
            self.end_choose(False)
            self.tray.hide()
            words = self.field.text()
            if self.current and words.strip():
                self.drafts[self.current] = words
            else:
                self.drafts.pop(self.current, None)
            self.field.setText(self.drafts.get(pid, ""))
            self.panel.hide()
            self.drop_answer(False)
            self.set_veil(False)
        self.current = pid
        self.reload()

    def heard(self, what, pid, value):
        if what == "nudge":
            return self.knocked(pid)
        if what == "history_ask":
            self.pick(pid)
            return self.loader.consent(pid, value)
        if what == "history_done":
            return self.say("Он не отдал переписку" if value < 0 else
                            f"Переписка загружена: {value}" if value else "Новых сообщений не нашлось")
        if what == "changed" and pid == self.current and value and value.get("theirs") and self.isVisible():
            seen = (value["id"], value["theirs"])
            if seen not in self.cheered:      # его реакция тоже вылетает крупно
                self.cheered.add(seen)
                QTimer.singleShot(0, lambda: self.cheer(seen[0], seen[1]))
        if what == "removed" and pid == self.current and self.isVisible():   # он удалил: тает и у нас
            self.talk.puff(value["id"])
        if what == "typing":
            QTimer.singleShot(4100, self.reload)
        if what != "keep":
            self.reload()

    def second(self):
        if self.said and time.monotonic() - self.said > 7:
            self.message, self.said = "", 0.0
        self.follow_update()
        self.reload()

    def say(self, words):
        self.message, self.said = words, time.monotonic()
        self.update()

    def status(self):
        if self.message:
            return self.message
        host = self.box.host
        if self.updating_wish and getattr(host, "stage", "") == "load":
            return f"Качаю обновление: {getattr(host, 'update_share', 0) * 100:.0f}%"
        return "Только локальная сеть"

    # --- действия ---
    def typed(self, words):
        if words.endswith(" "):
            self.fix_layout()
            words = self.field.text()
        peer = self.peer()
        if peer and not peer.online:
            self.send_btn.setVisible(bool(words.strip()))
        self.send_btn.glyph = "up" if words.strip() else "mic"
        self.send_btn.update()
        self.fit_field()
        if words.strip() and self.current:
            self.engine.typing(self.current)

    # --- ответ ---
    def start_answer(self, mid):
        peer = self.peer()
        if not peer or not peer.online or not peer.find(mid):
            return
        self.answer = mid
        self.engine.replying[peer.id] = mid
        self.field.setFocus()
        self.reload()

    def drop_answer(self, redraw=True):
        self.engine.replying.clear()
        self.answer = None
        if redraw:
            self.reload()

    # --- настройки ---
    def set_pref(self, key, value):
        saved = dict(self.box.host.settings.get("chat_prefs") or {})
        saved[key] = bool(value)
        self.box.host.set_option("chat_prefs", saved)
        self.hub.apply()
        self.talk.peel = prefs.on(self.box.host.settings, "peel")

    def rename(self, words):
        words = words.strip()[:40]
        if words and words != self.engine.name:
            self.box.host.set_option("chat_name", words)
            self.hub.apply()
            self.reload()

    def tidy(self, what):
        host = self.box.host
        if what == "wipe":
            self.player.stop()
            self.engine.wipe_all()
            self.say("Переписка стёрта на этом компьютере")
        elif what == "recent":
            host.set_option("chat_stickers", [])
            self.say("Недавние стикеры очищены")
        elif what == "ips":
            for ip in host.settings.get("chat_ips") or []:
                self.engine.manual.pop(ip, None)
            host.set_option("chat_ips", [])
            self.say("Адреса забыты")
        elif what == "folder":
            os.makedirs(self.engine.folder, exist_ok=True)
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.engine.folder))
        self.reload()

    # --- брандмауэр и вход по адресу ---
    def access(self):
        """Что может не пускать соседей: (пояснение в две строки, кнопка, действие → True, если помогло) или None."""
        host = self.box.host
        if os.name == "nt" and getattr(sys, "frozen", False) and host.settings.get("firewall_udp") != sys.executable:
            def allow():
                done = bridge.allow_in_firewall()
                if done:
                    host.set_option("firewall_udp", sys.executable)
                    host.set_option("firewall", sys.executable)
                return done
            return "Брандмауэр может\nне пускать соседей", "Разрешить", allow
        if sys.platform == "darwin":
            url = QUrl("x-apple.systempreferences:com.apple.preference.security?Privacy_LocalNetwork")

            def show():
                QDesktopServices.openUrl(url)
                return False
            return "Включи LOVI в разделе\n«Локальная сеть»", "Открыть", show
        return None

    def find_by_ip(self):
        self.finder.present(self.engine.ips[0] if self.engine.ips else "", self.access())

    def connect_to(self, ip):
        """Постучаться по адресу и запомнить его. Возвращает причину отказа или пустую строку."""
        problem = self.engine.reach(ip)
        if not problem:
            saved = [x for x in self.box.host.settings.get("chat_ips") or [] if x != ip]
            self.box.host.set_option("chat_ips", (saved + [ip])[-10:])
        return problem

    # --- спойлер ---
    def set_veil(self, on):
        peer = self.peer()
        if on and peer and "spoiler" not in peer.can:
            self.engine.too_old(peer, "spoiler", "спойлер")
            return self.reload()
        self.veil = bool(on and peer)
        self.engine.veiled = {peer.id} if self.veil else set()
        self.veil_btn.fill, self.veil_btn.ink = ("ac", "on") if self.veil else (None, None)
        self.veil_btn.update()
        self.place_tools(self.morph)

    def spoiler(self):
        """Выделено — прячем кусок, иначе всё следующее сообщение."""
        if self.styler.apply("spoil"):
            return
        self.set_veil(not self.veil)
        if self.veil:
            self.say("Следующее уйдёт под спойлером")

    # --- стикеры ---
    def recent(self):
        return list(self.box.host.settings.get("chat_stickers") or [])

    def toggle_stickers(self):
        peer = self.peer()
        if not peer or not peer.online:
            return
        if "sticker" not in peer.can:                  # стикеры у него не откроются, эмодзи — обычный текст
            self.panel.mode = "emoji"
        self.panel.recent = self.box.host.settings.get("chat_emoji") or []
        self.panel.setVisible(not self.panel.isVisible())
        self.fit_field()

    def add_emoji(self, mark):
        self.field.insert(mark)
        recent = self.box.host.settings.get("chat_emoji") or []
        self.box.host.set_option("chat_emoji", ([mark] + [m for m in recent if m != mark])[:32])
        self.panel.recent = self.box.host.settings.get("chat_emoji") or []
        self.field.setFocus()

    def send_sticker(self, sid):
        self.panel.hide()
        if not self.current or not stickers.spec(sid):
            return False
        sent = self.engine.send_sticker(self.current, sid)
        if sent:
            self.set_veil(False)
            self.box.host.set_option("chat_stickers", ([sid] + [r for r in self.recent() if r != sid])[:12])
        self.reload()
        return bool(sent)

    def send_hint(self, sid):
        """Стикер из подсказки заменяет набранный эмодзи."""
        if self.send_sticker(sid):
            self.field.clear()
            self.reload()

    def send(self):
        if self.dictate.listening:                      # Enter во время диктовки — это «готово»
            return self.dictate.toggle()
        self.fix_layout()
        words = self.field.text()
        peer = self.peer()
        if self.editing:
            if words.strip() and self.engine.edit(self.current, self.editing, words):
                self.drop_edit(False)
            return self.reload()
        if len(words) > LONG:
            return self.compose_article(words)
        if words.strip() and peer and not peer.online and not self.group():
            self.engine.queue_text(peer.id, words)
            self.field.clear()
            return self.reload()
        if words.strip() and self.current:
            if self.engine.send_text(self.current, words):     # не ушло — набранное не теряем
                self.field.clear()
                self.set_veil(False)
            self.reload()

    def primary(self):
        if self.dictate.listening:
            return self.dictate.toggle()
        if self.recorder.source is not None or self.trim.data:
            if self.trim.data:
                wav, seconds = self.trim.result()
                self.clear_take()
            else:
                wav, seconds = self.recorder.stop()
            if wav and self.current:
                if self.engine.send_voice(self.current, wav, seconds):
                    self.set_veil(False)
            return self.reload()
        if self.field.text().strip():
            return self.send()
        peer = self.peer()
        if peer and "voice" not in peer.can:          # у него голосовые не откроются: не заставляем наговаривать
            self.engine.too_old(peer, "voice", "голосовые")
            return self.reload()
        self.player.stop()
        problem = self.recorder.start()
        if problem:
            return self.say(problem)
        self.wave.levels, self.wave.began, self.wave.stopped = [], time.monotonic(), None
        self.pause_btn.glyph = "pause"
        self.reload()

    def pause_record(self):
        if self.recorder.source is None:
            return
        self.recorder.paused = not self.recorder.paused
        self.wave.hold(self.recorder.paused)
        self.pause_btn.glyph = "mic" if self.recorder.paused else "pause"
        self.pause_btn.setToolTip("Продолжить" if self.recorder.paused else "Пауза")
        self.pause_btn.update()

    def review_record(self):
        """Остановить и показать обрезку: отправка отдельной кнопкой."""
        wav, _ = self.recorder.stop()
        if wav:
            self.trim.load(wav)
        self.reload()

    def play_take(self):
        if self.player.playing == "take":
            self.player.stop()
        elif self.trim.data:
            problem = self.player.toggle("take", self.trim.result()[0])
            if problem:
                self.say(problem)

    def take_moved(self):
        playing = self.player.playing == "take"
        self.trim.share = self.player.share if playing else None
        self.take_play.glyph = "pause" if playing else "play"
        self.take_play.update()
        self.trim.update()

    def clear_take(self):
        if self.player.playing == "take":
            self.player.stop()
        self.trim.data, self.trim.share = b"", None
        self.trim.hide()

    def holding(self, event):
        """Микрофон можно держать: отпустил — отправил; потянул вверх — пишет без рук. Короткое нажатие тоже без рук."""
        kind = event.type()
        if (kind == QEvent.MouseButtonPress and event.button() == Qt.LeftButton and self.send_btn.glyph == "mic"
                and self.recorder.source is None and not self.dictate.listening):
            start, at = event.globalPosition(), time.monotonic()
            self.primary()
            if self.recorder.source is not None:
                self.held = (start, at)
                self.lift.share = 0.0
                self.lift.show()
                self.lift.raise_()
            return True
        if self.held is None:
            return False
        if kind == QEvent.MouseMove:
            self.lift.share = min(1.0, max(0.0, (self.held[0].y() - event.globalPosition().y()) / 60))
            self.lift.update()
            if self.lift.share >= 1:                    # дотянул: дальше пишем сами
                self.held = None
                self.lift.hide()
                self.say("Запись идёт — можно отпустить")
            return True
        if kind == QEvent.MouseButtonRelease:
            long = time.monotonic() - self.held[1] >= .6
            self.held = None
            self.lift.hide()
            if long:
                self.primary()
            return True
        return False

    # --- начитка ---
    def voice_of(self, pid, mid, words):
        """Озвучить в фоне; ответ придёт в got_voice."""
        def work():
            from . import speak
            try:
                result = speak.synth(words)
            except OSError as problem:
                result = str(problem)
            self.spoken.emit(pid, mid, result)

        self.say("Начитываю…")
        threading.Thread(target=work, daemon=True).start()

    def speak_send(self):
        peer = self.peer()
        words = self.field.text().strip()
        if not peer or not words or self.speaking:
            return
        if "voice" not in peer.can:
            self.engine.too_old(peer, "voice", "голосовые")
            return self.reload()
        self.speaking = True
        self.voice_of(peer.id, "", words)

    def got_voice(self, pid, mid, result):
        if not mid:
            self.speaking = False
        if isinstance(result, str):
            self.say(result)
            return self.reload()
        self.message, self.said = "", 0.0
        wav, seconds = result
        if not mid:                                   # отправить голосом то, что набрано
            if self.engine.send_voice(pid, wav, seconds):
                self.set_veil(False)
                if pid == self.current:
                    self.field.clear()
            else:
                self.say("Не отправилось: слишком длинно или он не в сети")
        else:
            self.voices[mid] = wav
            if pid == self.current and self.isVisible():
                self.listen_to(mid)
        self.reload()

    def listen_to(self, mid):
        problem = self.player.toggle("say" + mid, self.voices[mid])
        if problem:
            self.say(problem)

    def read_out(self, mid):
        message = self.peer() and self.peer().find(mid)
        if not message:
            return
        if mid in self.voices:
            return self.listen_to(mid)
        words = spoil.mask(message["text"]) if self.talk.hides(message) else spoil.strip(message["text"])
        self.voice_of(self.current, mid, words.replace("░░░", "спойлер"))

    # --- исчезающие ---
    def drop_menu(self, entries):
        """Меню под кнопкой «Ещё», прижато к её правому краю."""
        box = menu(self.window(), signed(entries))
        box.popup(self.more_btn.mapToGlobal(QPoint(self.more_btn.width() - box.sizeHint().width(), self.more_btn.height() + 4)))

    def muted(self):
        return set(self.box.host.settings.get("chat_muted") or ())

    def toggle_mute(self, pid):
        found = self.muted()
        found.symmetric_difference_update({pid})
        self.box.host.set_option("chat_muted", sorted(found))
        self.say("Уведомления от него выключены" if pid in found else "Уведомления включены")
        self.reload()

    def head_menu(self):
        peer = self.peer()
        if not peer:
            return
        quiet = peer.id in self.muted()
        if self.group():
            return self.drop_menu([("Включить уведомления" if quiet else "Выключить уведомления",
                                    lambda: self.toggle_mute(peer.id)), ("Обои чата", self.papers.present),
                                   ("Выйти из группы", lambda: self.leave(peer.id))])
        entries = [("Тук-тук", self.knock), ("Исчезающие сообщения", self.burn_menu)] if peer.online else []
        entries.append(("Включить уведомления" if quiet else "Выключить уведомления", lambda: self.toggle_mute(peer.id)))
        entries.append(("Обои чата", self.papers.present))
        if peer.online:
            entries.append(("Загрузить переписку", self.load_history))
            entries.append(("Значки шифрования", self.check))
        self.drop_menu(entries)

    def load_history(self):
        peer = self.peer()
        if not peer or not peer.online:
            return self.say("Загрузить можно, когда он в сети")
        if "history" not in peer.can:
            return self.engine.too_old(peer, "history", "загрузку переписки")
        self.loader.choose(peer.id)

    def burn_menu(self):
        peer = self.peer()
        if not peer or not peer.online:
            return
        names = {0: "Не исчезают", 10: "Через 10 секунд после прочтения", 60: "Через минуту после прочтения", 3600: "Через час после прочтения",
                 86400: "Через сутки после прочтения"}
        entries = [(names[secs], lambda secs=secs: self.choose_burn(secs),
                    sign("check") if peer.burn == secs else span(SPANS[secs]) if secs else sign("x")) for secs in BURNS]
        self.drop_menu(entries)

    def choose_burn(self, seconds):
        self.engine.set_burn(self.current, seconds)
        self.reload()

    # --- статья ---
    def eventFilter(self, item, event):
        if item is getattr(self, "send_btn", None) and self.holding(event):
            return True
        """Вставили длинное или в несколько строк — это статья, одна строка ввода его бы склеила."""
        if (item is getattr(self, "field", None) and event.type() == QEvent.KeyPress
                and event.modifiers() & Qt.ControlModifier and not event.modifiers() & Qt.AltModifier):
            kind = KEYS.get((Qt.Key(event.key()), bool(event.modifiers() & Qt.ShiftModifier)))
            if kind == "spoil":
                self.spoiler()
                return True
            if kind and getattr(self, "styler", None) and self.styler.apply(kind):
                return True
        if (item is getattr(self, "field", None) and event.type() == QEvent.KeyPress and event.key() == Qt.Key_Escape
                and getattr(self, "dictate", None) and self.dictate.listening):
            self.dictate.cancel()
            return True
        if (item is getattr(self, "field", None) and event.type() == QEvent.KeyPress and event.key() == Qt.Key_Escape
                and getattr(self, "editing", None)):
            self.drop_edit()
            return True
        if (item is getattr(self, "field", None) and event.type() == QEvent.KeyPress and event.key() == Qt.Key_Escape
                and getattr(self, "answer", None)):
            self.drop_answer()
            return True
        if item is getattr(self, "field", None) and event.type() == QEvent.KeyPress and event.matches(QKeySequence.Paste):
            words = QGuiApplication.clipboard().text().strip()
            if "\n" in words or len(self.field.text()) + len(words) > LONG:
                self.compose_article(self.field.text() + words)
                return True
        return super().eventFilter(item, event)

    def compose_article(self, words=""):
        peer = self.peer()
        if peer and peer.online:
            self.composer.present(words)

    def send_article(self, words):
        if self.current and self.engine.send_article(self.current, words):
            self.field.clear()
            self.set_veil(False)
        self.reload()

    def listen_article(self, words):
        key = "a" + str(hash(words))
        if key in self.voices:
            return self.listen_to(key)
        self.voice_of(self.current, key, words)       # начитывается начало: около минуты

    # --- тук-тук и большие реакции ---
    def knock(self):
        if self.current and self.engine.nudge(self.current):
            self.say("Постучал")

    def knocked(self, pid):
        peer = self.engine.peers.get(pid)
        if not peer:
            return
        loud = prefs.on(self.box.host.settings, "sound") and self.player.playing != "knock" and pid not in self.muted()
        sound = self.player.toggle("knock", knock_sound()) if loud else ""
        if self.isVisible() and self.window().isActiveWindow():
            self.pick(pid)
            self.stage.knock()
        else:
            self.hub.notify(pid, {"kind": "knock"})
        return sound

    def cheer(self, mid, emoji):
        item = next((i for i in self.talk.items if i["m"]["id"] == mid), None)
        if not item or not self.isVisible():
            return
        home = self.talk.mapTo(self, QPoint(int(item["box"].x()) + 22, int(item["box"].bottom())))
        self.stage.burst(emoji, self.flow.geometry().center(), home)

    def hear(self, level):
        self.engine.typing(self.current, voice=True)      # сам троттлит: раз в две секунды
        self.lift.update()
        self.wave.levels = (self.wave.levels + [level])[-200:]
        self.wave.update()

    def drop_record(self):
        self.held = None
        self.lift.hide()
        if self.recorder.source is not None or self.trim.data:
            if self.recorder.source is not None:
                self.recorder.stop()
            self.clear_take()
            QTimer.singleShot(0, self.reload)

    def attach_menu(self):
        entries = [("Фото", lambda: self.choose(True)), ("Файл с компьютера", lambda: self.choose(False)), ("Статья", lambda: self.compose_article(self.field.text())), ("Инструмент LOVI", self.picker.present), ("Видео или звук с правками", self.mark_video), ("Чек-лист", self.maker.present), ("Тихо или с таймером", lambda: self.how_menu(self.clip.mapToGlobal(QPoint(0, -230))))]
        entries.append(("Убрать спойлер" if self.veil else "Спойлер", lambda: self.set_veil(not self.veil)))
        if self.can_speak():
            entries.append(("Отправить голосом", self.speak_send))
        if self.group():
            entries = [e for e in entries if e[0] not in ("Видео или звук с правками", "Чек-лист", "Тихо или с таймером")]
            entries.insert(0, ("Опрос", self.poll_maker.present))
        box = menu(self.window(), signed(entries))
        box.popup(self.clip.mapToGlobal(self.clip.rect().topLeft()) - QPoint(0, box.sizeHint().height() + 6))

    def mark_video(self):
        """Своё видео или звук: отправляем и сразу открываем разбор."""
        masks = "Видео и звук (" + " ".join(f"*{ext}" for ext in VIDEO + AUDIO) + ")"
        path, _ = QFileDialog.getOpenFileName(self.window(), "Файл для правок", self.box.host.settings.get("folder", ""), masks)
        peer = self.peer()
        if not path:
            return
        if not peer or not peer.online:
            return self.say("Сначала выбери компьютер, который сейчас в сети")
        sent = self.engine.send_file(peer.id, path)
        self.reload()
        if sent:
            self.reel.present(peer.id, sent["id"], path)

    def review(self, peer, message, n):
        """Открыть разбор: по самому видео или по присланным замечаниям."""
        source = peer.find(message["ref"]) if message["kind"] == "review" else message
        voice = source and source["kind"] == "voice"
        if not voice and (not source or not source.get("path") or not os.path.exists(source["path"])):
            waiting = source and not source.get("path") and not source["me"]
            return self.say("Сначала прими файл" if waiting else "Самого файла в переписке уже нет")
        notes = message.get("items", ()) if message["kind"] == "review" else ()
        self.player.stop()
        self.reel.present(peer.id, source["id"], "Голосовое" if voice else source["path"], notes, message["me"],
                          int(n) if n else None, source["data"] if voice else None)

    def send_tool(self, key):
        known = about_tool(key)
        if known and self.current:
            if self.engine.send_tool(self.current, key, known[0]):
                self.set_veil(False)
            self.reload()

    def choose(self, photos):
        masks = "Фото (*.jpg *.jpeg *.png *.gif *.webp *.bmp *.heic *.tif *.tiff)" if photos else "Все файлы (*)"
        paths, _ = QFileDialog.getOpenFileNames(self.window(), "Что отправить",
                                                self.box.host.settings.get("folder", ""), masks)
        peer = self.peer()
        if photos and len(paths) == 1 and peer and peer.online and self.board.present(paths[0], sending=True):
            return                                       # одно фото: отправить сразу или с правками
        self.add(paths)

    def add(self, paths):
        peer = self.peer()
        if not paths:
            return
        if not peer or not peer.online:
            return self.say("Сначала выбери компьютер, который сейчас в сети")
        files = [path for path in paths if os.path.isfile(path)]
        if len(files) > 10:                                # пачку удобнее одним архивом
            return self.bench.bundle(peer.id, files)
        if any(heavy(path) for path in paths[:50]):        # тяжёлое сначала предложим ужать
            return self.bench.squeeze(peer.id, paths[:50])
        sent = [self.engine.send_file(peer.id, path) for path in paths[:50]]
        if any(sent):
            self.set_veil(False)
        self.reload()

    def act(self, what, mid, extra):
        if what == "vote":
            if not self.engine.vote(self.current, mid, int(extra)):
                self.say("Голосовать можно, когда участники в сети")
            return self.reload()
        if what == "chosen":
            return self.chosen_bar.show_count(len(self.talk.picking or ()))
        if what == "link_load":
            return self.load_link(extra)
        if what == "link_open":
            return links.go(extra)
        if what == "link_copy":
            QApplication.clipboard().setText(links.full(extra))
            return self.say("Ссылка скопирована")
        if what == "info":
            return self.about()
        if what == "check":
            return self.check()
        if what == "pin":
            return marks.toggle(self.talk, mid, int(extra))
        if what == "marks_all":
            self.talk.unfolded.symmetric_difference_update({(mid, "all")})
            return self.talk.relayout()
        if what == "reveal":
            return self.talk.reveal(mid)
        if what == "reply":
            return self.start_answer(mid)
        if what == "jump":
            item = next((i for i in self.talk.items if i["m"]["id"] == extra), None)
            if item:
                self.flow.ensureVisible(0, int(item["box"].center().y()), 0, self.flow.height() // 3)
                self.talk.flash(extra)
            return
        if what == "stick":                          # нажал на наклейку — наклеивается заново
            return self.talk.restick(mid)
        if what == "update":
            return self.update_app()
        if what == "tool":
            return self.box.host.open_target(extra)
        peer = self.peer()
        message = peer and peer.find(mid)
        if not message:
            return
        if what in ("board", "open") and message["kind"] == "photo" and message.get("path"):
            if not os.path.exists(message["path"]):
                return self.say("Файл переместили или удалили")
            if self.board.present(message["path"], message.get("marks") or (), message["me"]):
                return
        if what == "reel":
            return self.review(peer, message, extra)
        if what == "read":
            return self.reader.present(spoil.strip(message["text"]))
        if what == "react":
            on = message["mine"] != extra
            self.engine.react(peer.id, mid, extra)
            if on and message["mine"] == extra:
                self.reload()
                self.cheer(mid, extra)
        elif what == "accept":
            self.engine.fetch(peer.id, mid)
        elif what == "retry":
            self.engine.retry(peer.id, mid)
        elif what == "tick":
            if not self.engine.tick(peer.id, mid, int(extra)):
                self.say("Отмечать можно, когда он в сети")
        elif what == "totext":
            self.scribe.ask(message)
        elif what.startswith("do:") and message.get("path"):
            if not os.path.exists(message["path"]):
                return self.say("Файл переместили или удалили")
            self.bench.photo(peer.id, mid, message["path"], what[3:])
        elif what == "speed":
            self.player.hurry()
        elif what == "play":
            problem = self.player.toggle(mid, message["data"])
            if problem:
                self.say(problem)
        elif what in ("open", "folder", "board") and message.get("path"):
            path = message["path"]
            if not os.path.exists(path):
                return self.say("Файл переместили или удалили")
            if what == "folder":
                self.box.host.reveal_path(path)
            else:   # чужое не запускаем: открываем только картинки, остальное показываем в папке
                if message["kind"] == "photo":
                    QDesktopServices.openUrl(QUrl.fromLocalFile(path))
                else:
                    self.box.host.reveal_path(path)
        self.reload()

    # --- как отправить: без звука и таймер на одно сообщение ---
    def how_words(self, how):
        parts = ["Без звука"] if how.get("quiet") else []
        if how.get("burn"):
            parts.append("исчезнет " + BURNS[how["burn"]] if parts else "Исчезнет " + BURNS[how["burn"]])
        return " · ".join(parts)

    def set_how(self, **change):
        if not self.current:
            return
        how = dict(self.engine.extra.get(self.current) or {})
        how.pop("used", None)
        how.update(change)
        how = {key: value for key, value in how.items() if value}
        if how:
            self.engine.extra[self.current] = how
        else:
            self.engine.extra.pop(self.current, None)
        self.reload()
        self.field.setFocus()

    def drop_how(self):
        if self.editing:
            return self.drop_edit()
        self.set_how(quiet=False, burn=0)

    def spend_how(self, pid, seen):
        if self.engine.extra.get(pid) is seen:
            del self.engine.extra[pid]
            self.reload()

    def how_menu(self, point=None):
        peer = self.peer()
        if not peer or not peer.online:
            return
        how = self.engine.extra.get(peer.id) or {}
        quiet = how.get("quiet")
        entries = [("Вернуть звук" if quiet else "Без звука", lambda: self.set_how(quiet=not quiet))]
        entries += [("Исчезнет " + BURNS[secs], lambda secs=secs: self.set_how(burn=secs), span(SPANS[secs]))
                    for secs in (10, 60, 3600, 86400) if secs != how.get("burn")]
        if how.get("burn"):
            entries.append(("Без таймера", lambda: self.set_how(burn=0)))
        box = menu(self.window(), signed(entries))
        box.popup(point or self.how_chip.mapToGlobal(QPoint(0, -box.sizeHint().height() - 4)))

    def pin(self, mid, on, both=False):
        peer = self.peer()
        if peer and self.engine.pin(peer.id, mid, on, both):
            self.say(("Закреплено у обоих" if both else "Закреплено у тебя") if on else "Откреплено")
        self.reload()

    # --- раскладка, правка, пересылка, выбор ---
    def fix_layout(self):
        if not prefs.on(self.box.host.settings, "qwerty"):
            return
        words = self.field.text()
        if self.field.cursorPosition() != len(words):      # правят середину — не мешаем
            return
        found = extras.unswitched(words)
        if found:
            start, word, made = found
            self.field.setSelection(start, len(word))
            self.field.insert(made)                        # так Ctrl+Z вернёт как было
            self.field.setCursorPosition(len(self.field.text()))

    def line_of(self, peer):
        draft = self.drafts.get(peer.id)
        if draft and peer.id != self.current:
            return "Черновик: " + spoil.mask(draft)
        return brief(peer.log[-1] if peer.log else None)

    def start_edit(self, mid):
        message = self.peer() and self.peer().find(mid)
        if not message:
            return
        self.drop_answer(False)
        if not self.editing:
            self.before_edit = self.field.text()
        self.editing = mid
        self.field.setText(message["text"])
        self.field.setFocus()
        self.reload()

    def drop_edit(self, redraw=True):
        if self.editing:
            self.editing = None
            self.field.setText(self.before_edit)
        if redraw:
            self.reload()

    def forward(self, mids):
        others = [p for p in self.engine.contacts() if p.online and p.id != self.current]
        if not others:
            return self.say("Переслать некому: других рядом нет")
        source = self.peer()
        found = [m for m in source.log if m["id"] in mids and m["kind"] not in ("notice", "review")
                 and not self.talk.hides(m)]
        if not found:
            return self.say("Это переслать нельзя: открой спойлер или прими файл")

        def to(target):
            sent = sum(bool(self.engine.forward(target.id, m)) for m in found)
            self.say(f"Переслано {sent} из {len(mids)}: {target.name}" if sent < len(mids) else f"Переслано: {target.name}")
            self.end_choose()

        box = menu(self.window(), [(p.name, lambda p=p: to(p), sign("user")) for p in others])
        box.popup(QCursor.pos())

    def start_choose(self, mid):
        self.drop_edit(False)
        self.talk.picking = {mid}
        self.chosen_bar.show_count(1)
        self.chosen_bar.show()
        self.chosen_bar.raise_()
        appear(self.chosen_bar, 10, 180)
        self.talk.update()

    def end_choose(self, redraw=True):
        self.talk.picking = None
        self.chosen_bar.hide()
        self.talk.update()
        if redraw:
            self.reload()

    def remove_chosen(self):
        mids = list(self.talk.picking or ())
        self.end_choose(False)
        for mid in mids:
            self.remove(mid, False)

    def person_menu(self, pid, point):
        quiet = pid in self.muted()
        entry = "Включить уведомления" if quiet else "Выключить уведомления"
        menu(self.window(), signed([(entry, lambda: self.toggle_mute(pid))])).popup(point)

    # --- группы ---
    def new_group(self):
        self.team_maker.present([(p.id, p.name) for p in self.engine.contacts() if p.online and "group" in p.can])

    def make_group(self, name, members):
        gid = self.engine.new_group(name, members)
        if gid:
            self.pick(gid)

    def make_poll(self, question, options):
        sent = self.engine.send_poll(self.current, question, options)
        self.reload()
        return sent

    def leave(self, gid):
        self.engine.leave_group(gid)
        self.current = None
        self.field.clear()
        self.drafts.pop(gid, None)
        self.reload()

    # --- обои и полёт сообщения ---
    def wall(self):
        return walls.clean(self.box.host.settings.get("chat_wall"))

    def wall_seen(self):
        return walls.strength(self.box.host.settings.get("chat_wall_seen"))

    def set_wall_seen(self, value):
        if value != self.wall_seen():
            self.box.host.set_option("chat_wall_seen", walls.strength(value))
            self.update()

    def set_wall(self, index):
        self.box.host.set_option("chat_wall", walls.clean(index))
        self.update()

    def fly(self, mid):
        item = next((i for i in self.talk.items if i["m"]["id"] == mid), None)
        if not item or not self.isVisible() or not self.field.isVisible():
            return self.talk.landed(mid)
        bar = self.flow.verticalScrollBar()
        bar.setValue(bar.maximum())
        box = item["box"].toAlignedRect()
        ratio = self.devicePixelRatioF()
        shot = QPixmap(box.size() * ratio)
        shot.setDevicePixelRatio(ratio)
        shot.fill(Qt.transparent)
        self.talk.flying.discard(mid)
        hits = self.talk.hits                       # снимок одного пузыря не должен стереть места нажатий
        self.talk.render(shot, QPoint(), QRegion(box), QWidget.RenderFlags())
        self.talk.hits = hits
        self.talk.flying.add(mid)
        self.talk.update()
        goal = QRect(self.talk.mapTo(self, box.topLeft()), box.size())
        ground = walls.mix_own()
        self.flyer.fly(shot, self.field.geometry(), goal, ground, lambda: self.talk.landed(mid))

    def load_link(self, link):
        """Ролик из сообщения — сразу в загрузчик LOVI."""
        host = self.box.host
        if host.state != "home" or host.peek:
            return self.say("Загрузчик сейчас занят: дождись его")
        from ..ui import LOADER
        host.set_section(LOADER)
        host.input.setText(links.full(link))
        host.submit()

    def dropped(self, paths):
        """Перетащили в окно: показываем, что уйдёт, и спрашиваем."""
        peer = self.peer()
        if not peer or not peer.online:
            return self.say("Сначала выбери компьютер, который сейчас в сети")
        if not self.tray.present(paths[:200], peer.name):
            self.say("Папки не отправляются — выбери файлы")

    def context(self, mid, point):
        peer = self.peer()
        message = peer and peer.find(mid)
        if not message:
            return
        if message["kind"] == "notice":
            return menu(self.window(), signed([("Удалить у себя", lambda: self.remove(mid, False))])).popup(point)
        entries = []
        if self.talk.hides(message):                        # пока скрыто, ни читать, ни открывать
            entries.append(("Показать спойлер", lambda: self.talk.reveal(mid)))
        elif message["kind"] == "article":
            entries.append(("Читать", lambda: self.act("read", mid, "")))
            entries.append(("Копировать", lambda: QGuiApplication.clipboard().setText(spoil.strip(message["text"]))))
        if message["kind"] == "text" and not self.talk.hides(message):
            entries.append(("Копировать", lambda: QGuiApplication.clipboard().setText(spoil.strip(message["text"]))))
            playing = self.player.playing == "say" + mid
            entries.append(("Остановить" if playing else "Прослушать", lambda: self.read_out(mid)))
        if message["kind"] == "photo" and message.get("path") and not self.talk.hides(message):
            entries.append(("Пометить на фото", lambda: self.act("board", mid, "")))
            for label, action in (("Убрать фон", "cut"), ("Увеличить ×2", "x2"), ("Увеличить ×4", "x4"), ("В вектор", "svg")):
                entries.append((label, lambda action=action: self.act("do:" + action, mid, "")))
        if message["kind"] == "voice" and not message.get("heard") and not self.talk.hides(message):
            entries.append(("В текст", lambda: self.act("totext", mid, "")))
        open_to = not self.talk.hides(message)
        video = open_to and message.get("path", "").lower().endswith(VIDEO)
        sound = open_to and (message["kind"] == "voice" or message.get("path", "").lower().endswith(AUDIO))
        if video or sound or message["kind"] == "review":
            entries.append(("Комментировать звук" if sound else "Комментировать видео", lambda: self.act("reel", mid, "")))
        if message.get("path") and not self.talk.hides(message):
            entries.append(("Показать в папке", lambda: self.act("folder", mid, "")))
        if (message["me"] and message["kind"] == "text" and not self.talk.hides(message)
                and (peer.online or message["state"] == "queued") and not self.group()):
            entries.insert(0, ("Изменить", lambda: self.start_edit(mid)))
        if message["kind"] not in ("review", "poll") and not self.talk.hides(message):
            entries.append(("Переслать", lambda: self.forward({mid})))
        entries.append(("Выбрать", lambda: self.start_choose(mid)))
        if peer.online:
            entries.insert(0, ("Ответить", lambda: self.start_answer(mid)))
        pinned = message.get("pin")
        if pinned:
            entries.append(("Открепить у себя" if pinned == "both" else "Открепить", lambda: self.pin(mid, False)))
            if peer.online:
                entries.append(("Открепить у обоих", lambda: self.pin(mid, False, True)) if pinned == "both"
                               else ("Закрепить у обоих", lambda: self.pin(mid, True, True)))
        else:
            entries.append(("Закрепить у себя", lambda: self.pin(mid, True)))
            if peer.online and not self.group():
                entries.append(("Закрепить у обоих", lambda: self.pin(mid, True, True)))
        entries.append(("Удалить у себя", lambda: self.remove(mid, False)))
        if message["me"] and peer.online and not self.group():
            entries.append(("Удалить у обоих", lambda: self.remove(mid, True)))
        box = menu(self.window(), signed(entries))
        if not self.group():
            self.faces(box, mid, message.get("mine"))
        box.popup(point)

    def faces(self, box, mid, mine):
        """Реакции одной строкой над меню, как в мессенджерах."""
        row = QWidget()
        line = QHBoxLayout(row)
        line.setContentsMargins(6, 2, 6, 6)
        line.setSpacing(2)
        for emoji in REACTIONS:
            button = QToolButton(row)
            button.setText(emoji)
            button.setAccessibleName("Реакция " + emoji)
            button.setCursor(Qt.PointingHandCursor)
            button.setFixedSize(34, 34)
            button.setStyleSheet(f"QToolButton {{ border: 0; border-radius: 17px; font-size: 18px; "
                                 f"background: {T['soft'] if emoji == mine else 'transparent'}; }} "
                                 f"QToolButton:hover {{ background: {T['soft']}; font-size: 22px; }}")
            button.clicked.connect(lambda _=False, emoji=emoji: (box.close(), self.act("react", mid, emoji)))
            line.addWidget(button)
        strip = QWidgetAction(box)
        strip.setDefaultWidget(row)
        box.insertAction(box.actions()[0], strip)

    def remove(self, mid, both):
        peer = self.peer()
        message = peer and peer.find(mid)
        if not message:
            return
        if both and "delete" not in peer.can:
            self.engine.delete(peer.id, mid, True)       # скажет, что у него старая версия
            return self.reload()
        if self.player.playing in (mid, "say" + mid):
            self.player.stop()
        self.talk.puff(mid)
        self.engine.delete(peer.id, mid, both)
        self.reload()

    # --- окна поверх ---
    def about(self):
        def read():
            self.box.host.set_option("chat_told", True)

        self.sheet.present("info", (("Понятно", True, read),))

    def check(self):
        peer = self.peer()
        if not peer:
            return
        if not peer.online:
            return self.say("Сверить можно, когда он в сети")
        self.show_code(peer.id, None)
        threading.Thread(target=lambda: self.verified_code.emit(peer.id, self.engine.verify(peer.id)),
                         daemon=True).start()

    def show_code(self, pid, code):
        peer = self.engine.peers.get(pid)
        if peer:
            self.sheet.present("verify", (("Не те", False, lambda: self.engine.trust(pid, False)),
                                          ("Совпали", True, lambda: code_ok())), peer.name, code)

            def code_ok():
                if self.sheet.code:
                    self.engine.trust(pid, True)
                    self.reload()

    def got_code(self, pid, code):
        if not self.sheet.isVisible() or self.sheet.kind != "verify":
            return
        if code is None:
            self.sheet.hide()
            return self.say("Тот компьютер не ответил: попробуй ещё раз")
        self.sheet.set_code(code)

    # --- обновление ---
    def update_app(self):
        if not appupdate.enabled():
            return self.say("Обновление работает только в установленной LOVI")
        host = self.box.host
        self.updating_wish = time.monotonic()
        if getattr(host, "release", None):
            host.tray_update()
            self.say("Обновляю: LOVI сама перезапустится")
        else:
            host.check_release(True)
            self.say("Ищу свежую версию…")

    def follow_update(self):
        """Свежую версию нашли после нажатия — сразу ставим."""
        host = self.box.host
        if not self.updating_wish or getattr(host, "stage", "") in ("load", "install"):
            return
        if getattr(host, "release", None) and self.message.startswith("Ищу"):
            host.tray_update()
            self.say("Обновляю: LOVI сама перезапустится")
        elif time.monotonic() - self.updating_wish > 20 and self.message == "":
            if not getattr(host, "release", None):
                self.say("Новее пока нет: у тебя самая свежая")
            self.updating_wish = 0.0

    # --- страница ---
    def showEvent(self, event):
        super().showEvent(event)
        if hasattr(self, "clock"):
            self.clock.start()
            self.reload()
            if not self.box.host.settings.get("chat_told"):
                QTimer.singleShot(250, self.about)

    def hideEvent(self, event):
        super().hideEvent(event)
        if hasattr(self, "clock"):
            self.clock.stop()
            self.dictate.cancel()
            self.drop_record()
            self.player.stop()
            self.hub.watching = None

    def refresh(self):
        super().refresh()
        self.field.setFocus()

    def clear(self):
        pass

    def browse(self):
        self.choose(False)

    def loaded(self):
        return False

    def shutdown(self):
        pass   # сеть живёт и когда окно закрыли

    def mousePressEvent(self, event):
        left = self.boxes()[0]
        if event.button() == Qt.LeftButton and self.grip().contains(event.position()):
            self.drag = event.position().x() - left.right()
            return
        if QRectF(left.x(), left.bottom() - 58, left.width(), 58).contains(event.position()):   # «Этот компьютер» — назад к радару
            self.drop_record()
            self.current = None
            return self.reload()
        super().mousePressEvent(event)

    # --- граница списка и переписки ---
    def mouseMoveEvent(self, event):
        if self.drag is not None:
            self.wanted = int(max(NARROW, min(BROAD, event.position().x() - self.drag - SIDE)))
            self.wanted = self.side()              # запоминаем то, что реально поместилось
            self.arrange()
            return self.update()
        hot = self.grip().contains(event.position())
        if hot != self.grip_hot:
            self.grip_hot = hot
            self.setCursor(Qt.SplitHCursor) if hot else self.unsetCursor()
            self.update()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self.drag is not None:
            self.drag = None
            self.box.host.set_option("chat_side", self.wanted)
            return self.update()
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if self.grip().contains(event.position()):             # двойной щелчок — как было
            self.wanted, self.drag = LEFT, None
            self.box.host.set_option("chat_side", LEFT)
            self.arrange()
            return self.update()
        super().mouseDoubleClickEvent(event)

    def leaveEvent(self, event):
        if self.drag is None and self.grip_hot:
            self.grip_hot = False
            self.unsetCursor()
            self.update()
        super().leaveEvent(event)

    def head_state(self, peer):
        if peer.id in self.engine.groups:
            people = len(peer.members) + 1
            state = f"участников: {people} · в сети {len(peer.here()) + 1}"
            return state + (" · без звука" if peer.id in self.muted() else "")
        odd = self.engine.suspect(peer)
        state = ("в сети" if peer.online else "не в сети") + (" · новый ключ!" if odd else "")
        if peer.online and not odd:
            if any(not m["me"] and m.get("progress") is not None for m in peer.log):
                return "отправляет файл…"
            if time.monotonic() - peer.typing_at < 4:
                return "записывает голосовое…" if peer.voicing else "печатает…"
        if peer.burn:
            state += f" · исчезают {BURNS[peer.burn]}"
        if peer.id in self.muted():
            state += " · без звука"
        return state

    def paintEvent(self, _):
        p = painter(self)
        header(p, self.title, self.status(), TOP, SIDE, self.side() - 52)
        left, right = self.boxes()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(left.adjusted(0, 48, 0, -66), 20, 20)
        me = QRectF(left.x(), left.bottom() - 58, left.width(), 58)
        p.drawRoundedRect(me, 20, 20)
        p.drawRoundedRect(right, 20, 20)
        if self.peer() and self.wall():                    # обои только под перепиской
            area = self.flow.geometry()
            p.drawPixmap(area.topLeft(), walls.picture(self.wall(), area.width(), area.height(), self.devicePixelRatioF(),
                                                       self.wall_seen()))
        busy = self.grip_hot or self.drag is not None       # ручка: видна всегда чуть-чуть, под мышью — ярче
        p.setBrush(QColor(T["ac" if busy else "line"]))
        p.drawRoundedRect(QRectF(left.right() + GAP / 2 - 2, left.center().y() - 22, 4, 44), 2, 2)
        avatar(p, QRectF(me.x() + 12, me.y() + 9, 40, 40), self.engine.name, True, T["card"], photo=my_photo())
        text(p, QRectF(me.x() + 62, me.y() + 12, left.width() - 72, 18), "Этот компьютер", 13, T["fg"], 700,
             align=Qt.AlignLeft | Qt.AlignVCenter)
        text(p, QRectF(me.x() + 62, me.y() + 31, left.width() - 72, 16),
             ("виден · " + self.engine.ips[0] if self.engine.ips else "виден в сети")
             if self.engine.running else "сеть не открылась", 11, T["mu"], 500,
             align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        peer = self.peer()
        if not peer:
            return
        origin = self.answer and peer.find(self.answer)
        if origin:
            plate = QRectF(right.x() + 12, right.bottom() - BAR - 42, right.width() - 24, 40)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            p.drawRoundedRect(plate, 14, 14)
            p.setBrush(QColor(T["ac"]))
            p.drawRoundedRect(QRectF(plate.x() + 12, plate.y() + 9, 3, 22), 1.5, 1.5)
            text(p, QRectF(plate.x() + 24, plate.y() + 5, plate.width() - 70, 15),
                 "Ответ · " + ("себе" if origin["me"] else peer.name), 11, T["ac"], 800,
                 align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
            text(p, QRectF(plate.x() + 24, plate.y() + 21, plate.width() - 70, 15), quoted(origin), 11, T["mu"], 500,
                 align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        avatar(p, QRectF(right.x() + 14, right.y() + 12, 40, 40), peer.name, peer.online, T["card"], bool(self.group()))
        wide = right.width() - 66 - 96
        text(p, QRectF(right.x() + 66, right.y() + 13, wide - self.lock.width() - 6, 20), peer.name, 14, T["fg"], 700,
             align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        odd = self.engine.suspect(peer)
        state = self.head_state(peer)
        text(p, QRectF(right.x() + 66, right.y() + 34, wide, 16), state, 11, T["ac" if odd else "mu"], 700 if odd else 500,
             align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        p.setPen(QPen(QColor(T["line"]), 1))
        p.drawLine(int(right.x()), int(right.y()) + HEAD_H - 1, int(right.right()), int(right.y()) + HEAD_H - 1)
