"""«Рядом»: большое окно инструмента."""
import os
import threading
import time

from PySide6.QtCore import QPoint, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QGuiApplication, QPen
from PySide6.QtWidgets import QFileDialog, QFrame, QLineEdit, QScrollArea, QWidget

from .. import appupdate
from ..studio import TOP, FullPage, face, menu, text
from ..toolparts import painter
from ..voiceparts import header, place_header
from ..widgets import T
from . import service
from .draw import Round, icon, square
from .engine import BURNS, REACTIONS
from .picker import Picker, about as about_tool
from .sheets import Sheet
from .sound import Player, Recorder
from .view import People, Talk, avatar, brief, clock

SIDE, LEFT, GAP, HEAD_H, BAR = 22, 250, 10, 64, 60


class Wave(QWidget):
    """Живая волна во время записи."""

    def __init__(self, parent):
        super().__init__(parent)
        self.levels, self.began = [], 0.0

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(QRectF(self.rect()), 20, 20)
        seconds = int(time.monotonic() - self.began)
        p.setBrush(QColor(T["ac"]))
        pulse = 7 + 2 * (int(time.monotonic() * 2) % 2)
        p.drawEllipse(square(18, self.height() / 2, pulse))
        text(p, QRectF(32, 0, 40, self.height()), f"{seconds // 60}:{seconds % 60:02d}", 13, T["fg"], 700,
             align=Qt.AlignLeft | Qt.AlignVCenter)
        room = int((self.width() - 92) / 5)
        shown = self.levels[-room:]
        x = self.width() - 16 - len(shown) * 5
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        for level in shown:
            high = 4 + level * 22
            p.drawRoundedRect(QRectF(x, self.height() / 2 - high / 2, 3, high), 1.5, 1.5)
            x += 5


class ChatPage(FullPage):
    key, title, empty = "chat", "Рядом", ""
    want, least = (1040, 680), (900, 580)
    verified_code = Signal(str, object)
    spoken = Signal(str, str, object)     # id собеседника, id сообщения («» — отправить), (wav, секунды) или причина

    def __init__(self, box, hub=None):
        super().__init__(box)
        self.consent.hide()
        self.hub = hub or service.shared(box.host)
        self.engine = self.hub.engine
        self.current = None
        self.message, self.said = "", 0.0
        self.updating_wish = 0.0
        self.player = Player(self)
        self.recorder = Recorder(self)
        self.find = QLineEdit(self)
        self.find.setPlaceholderText("Найти компьютер")
        self.find.setAccessibleName("Найти компьютер")
        self.find.textChanged.connect(lambda _: self.reload())
        self.people = People()
        self.people.picked.connect(self.pick)
        self.list = self.scroller(self.people)
        self.talk = Talk(self.player)
        self.talk.act.connect(self.act)
        self.talk.menu.connect(self.context)
        self.flow = self.scroller(self.talk)
        self.player.moved.connect(self.talk.update)
        self.lock = Round(self, "lock", "Сквозное шифрование", self.check, 30, label="Сверить значки")
        self.clip = Round(self, "clip", "Прикрепить", self.attach_menu, 40)
        self.photo = Round(self, "photo", "Отправить фото", lambda: self.choose(True), 40)
        self.field = QLineEdit(self)
        self.field.setPlaceholderText("Сообщение")
        self.field.setAccessibleName("Сообщение")
        self.field.setMaxLength(8000)
        self.field.textEdited.connect(self.typed)
        self.field.returnPressed.connect(self.send)
        self.send_btn = Round(self, "mic", "Записать голосовое или отправить", self.primary, 40, "ac", "on")
        self.cancel = Round(self, "x", "Отменить запись", self.drop_record, 40)
        self.wave = Wave(self)
        self.burn = Round(self, "timer", "Исчезающие сообщения", self.burn_menu, 30)
        self.voiced = Round(self, "speak", "Озвучить и отправить голосом", self.speak_send, 32)
        self.voiced.hide()
        self.voices = {}          # id сообщения → начитанный wav
        self.speaking = False
        self.spoken.connect(self.got_voice)
        self.recorder.level.connect(self.hear)
        self.recorder.full.connect(self.primary)
        self.sheet = Sheet(self)
        self.picker = Picker(self)
        self.picker.picked.connect(self.send_tool)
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
    def boxes(self):
        top = TOP + 62
        left = QRectF(SIDE, top, LEFT, self.height() - top - 18)
        right = QRectF(left.right() + GAP, TOP + 4, self.width() - left.right() - GAP - SIDE,
                       self.height() - TOP - 22)
        return left, right

    def arrange(self):
        if not hasattr(self, "sheet"):
            return
        place_header(self, TOP, SIDE)
        left, right = self.boxes()
        self.find.setGeometry(int(left.x()), int(left.y()), LEFT, 38)
        self.list.setGeometry(int(left.x()) + 6, int(left.y()) + 54, LEFT - 12, int(left.height()) - 54 - 72)
        self.people.setFixedWidth(LEFT - 12)
        x, y, w = int(right.x()), int(right.y()), int(right.width())
        bottom = int(right.bottom())
        self.flow.setGeometry(x + 2, y + HEAD_H, w - 4, bottom - y - HEAD_H - BAR)
        self.lock.move(x + w - self.lock.width() - 14, y + 17)
        self.burn.move(self.lock.x() - self.burn.width() - 8, y + 17)
        row = bottom - 50
        self.clip.move(x + 12, row)
        self.photo.move(x + 56, row)
        self.field.setGeometry(x + 104, row + 1, w - 104 - 60, 38)
        self.cancel.move(x + 12, row)
        self.wave.setGeometry(x + 60, row, w - 60 - 60, 40)
        self.send_btn.move(x + w - 52, row)
        self.sheet.setGeometry(self.rect())
        self.picker.setGeometry(self.rect())
        self.reload()

    # --- кто и что на экране ---
    def peer(self):
        return self.engine.peers.get(self.current)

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
        if self.current is None and everyone:
            self.current = everyone[0].id
        rows = []
        for online, title in ((True, "Сейчас в сети"), (False, "Не в сети")):
            group = [p for p in everyone if p.online == online and query in p.name.lower()]
            if group:
                rows.append(("head", title))
                rows += [("peer", p.id, p.name, p.online, brief(p.log[-1] if p.log else None),
                          clock(p.log[-1]["ts"]) if p.log else "", p.unread) for p in group]
        old = [n for n in self.old_ones() if query in n.lower()]
        if old:
            rows.append(("head", "Нужно обновить"))
            rows += [("old", name) for name in old]
        if not rows:
            rows = [("head", "Пока никого рядом" if not query else "Никого не нашлось")]
        self.people.show_rows(rows, self.current)
        peer = self.peer()
        ready = bool(peer and peer.online)
        recording = self.recorder.source is not None
        if recording and not ready:
            self.drop_record()
            recording = False
        for item in (self.clip, self.photo, self.field):
            item.setVisible(bool(peer) and not recording)
            item.setEnabled(ready)
        self.field.setPlaceholderText("Сообщение" if ready else "Не в сети: напишешь, когда появится")
        self.send_btn.setVisible(ready)
        self.cancel.setVisible(recording)
        self.wave.setVisible(recording)
        self.send_btn.glyph = "up" if recording or self.field.text().strip() else "mic"
        self.send_btn.update()
        self.fit_field()
        self.lock.setVisible(bool(peer))
        self.burn.setVisible(bool(peer))
        self.burn.setEnabled(ready)
        if peer:
            label = "Зашифровано" if peer.id in self.engine.verified else "Сверить значки"
            if self.lock.label != label:
                self.lock.label = label
                from PySide6.QtGui import QFontMetrics
                self.lock.setFixedWidth(QFontMetrics(face(12, 700)).horizontalAdvance(label) + 44)
                right = self.boxes()[1]
                self.lock.move(int(right.right()) - self.lock.width() - 14, int(right.y()) + 17)
            short = {0: "", 60: "1 мин", 3600: "1 ч", 86400: "1 д"}[peer.burn]
            if self.burn.label != short:
                self.burn.label = short
                from PySide6.QtGui import QFontMetrics
                self.burn.setFixedWidth(QFontMetrics(face(12, 700)).horizontalAdvance(short) + 44 if short else 30)
            self.burn.move(self.lock.x() - self.burn.width() - 8, self.lock.y())
        bar = self.flow.verticalScrollBar()
        stuck = bar.value() >= bar.maximum() - 40 or self.talk.who != self.current
        typing = bool(peer) and time.monotonic() - peer.typing_at < 4
        self.talk.show_log(self.current, peer.log if peer else [], typing, self.flow.width() - 8)
        if stuck:
            QTimer.singleShot(0, lambda: bar.setValue(bar.maximum()))
        self.flow.setVisible(bool(peer))
        self.seen_now()
        self.update()

    def fit_field(self):
        """Набран текст — рядом с полем появляется «отправить голосом»."""
        on = bool(self.field.text().strip()) and not self.field.isHidden() and self.field.isEnabled()
        right = self.boxes()[1]
        x, w, row = int(right.x()), int(right.width()), int(right.bottom()) - 50
        self.voiced.setVisible(on)
        self.voiced.setEnabled(not self.speaking)
        self.field.setGeometry(x + 104, row + 1, w - 104 - 60 - (40 if on else 0), 38)
        self.voiced.move(x + w - 92, row + 4)

    def seen_now(self):
        """Переписка перед глазами — значит прочитано и уведомлять незачем."""
        shown = self.isVisible() and self.window().isActiveWindow() and not self.window().isMinimized()
        self.hub.watching = self.current if shown else None
        peer = self.peer()
        if shown and peer and peer.unread:
            self.engine.mark_read(peer.id)

    def pick(self, pid):
        if self.current != pid:
            self.drop_record()
            self.player.stop()
            self.field.clear()
        self.current = pid
        self.reload()

    def heard(self, what, pid, value):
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
        self.send_btn.glyph = "up" if words.strip() else "mic"
        self.send_btn.update()
        self.fit_field()
        if words.strip() and self.current:
            self.engine.typing(self.current)

    def send(self):
        words = self.field.text()
        if words.strip() and self.current:
            self.field.clear()
            self.engine.send_text(self.current, words)
            self.reload()

    def primary(self):
        if self.recorder.source is not None:
            wav, seconds = self.recorder.stop()
            if wav and self.current:
                self.engine.send_voice(self.current, wav, seconds)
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
        self.wave.levels, self.wave.began = [], time.monotonic()
        self.reload()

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
        self.voiced.setEnabled(False)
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
        self.voice_of(self.current, mid, message["text"])

    # --- исчезающие ---
    def burn_menu(self):
        peer = self.peer()
        if not peer or not peer.online:
            return
        names = {0: "Не исчезают", 60: "Через минуту после прочтения", 3600: "Через час после прочтения",
                 86400: "Через сутки после прочтения"}
        entries = [(("✓  " if peer.burn == secs else "     ") + names[secs],
                    lambda secs=secs: self.choose_burn(secs)) for secs in BURNS]
        menu(self.window(), entries).popup(self.burn.mapToGlobal(self.burn.rect().bottomLeft()))

    def choose_burn(self, seconds):
        self.engine.set_burn(self.current, seconds)
        self.reload()

    def hear(self, level):
        self.wave.levels = (self.wave.levels + [level])[-200:]
        self.wave.update()

    def drop_record(self):
        if self.recorder.source is not None:
            self.recorder.stop()
            QTimer.singleShot(0, self.reload)

    def attach_menu(self):
        entries = [("Файл с компьютера", lambda: self.choose(False)), ("Инструмент LOVI", self.picker.present)]
        box = menu(self.window(), entries)
        box.popup(self.clip.mapToGlobal(self.clip.rect().topLeft()) - QPoint(0, box.sizeHint().height() + 6))

    def send_tool(self, key):
        known = about_tool(key)
        if known and self.current:
            self.engine.send_tool(self.current, key, known[0])
            self.reload()

    def choose(self, photos):
        masks = "Фото (*.jpg *.jpeg *.png *.gif *.webp *.bmp *.heic *.tif *.tiff)" if photos else "Все файлы (*)"
        paths, _ = QFileDialog.getOpenFileNames(self.window(), "Что отправить",
                                                self.box.host.settings.get("folder", ""), masks)
        self.add(paths)

    def add(self, paths):
        peer = self.peer()
        if not paths:
            return
        if not peer or not peer.online:
            return self.say("Сначала выбери компьютер, который сейчас в сети")
        for path in paths[:50]:
            self.engine.send_file(peer.id, path)
        self.reload()

    def act(self, what, mid, extra):
        if what == "info":
            return self.about()
        if what == "update":
            return self.update_app()
        if what == "tool":
            return self.box.host.open_target(extra)
        peer = self.peer()
        message = peer and peer.find(mid)
        if not message:
            return
        if what == "react":
            self.engine.react(peer.id, mid, extra)
        elif what == "accept":
            self.engine.fetch(peer.id, mid)
        elif what == "retry":
            self.engine.retry(peer.id, mid)
        elif what == "play":
            problem = self.player.toggle(mid, message["data"])
            if problem:
                self.say(problem)
        elif what in ("open", "folder") and message.get("path"):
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

    def context(self, mid, point):
        peer = self.peer()
        message = peer and peer.find(mid)
        if not message:
            return
        if message["kind"] == "notice":
            return menu(self.window(), [("Удалить у себя", lambda: self.remove(mid, False))]).popup(point)
        entries = []
        if message["kind"] == "text":
            entries.append(("Копировать", lambda: QGuiApplication.clipboard().setText(message["text"])))
            playing = self.player.playing == "say" + mid
            entries.append(("Остановить" if playing else "Прослушать", lambda: self.read_out(mid)))
        if message.get("path"):
            entries.append(("Показать в папке", lambda: self.act("folder", mid, "")))
        entries += [(f"{emoji}  Реакция", lambda emoji=emoji: self.act("react", mid, emoji)) for emoji in REACTIONS]
        entries.append(("Удалить у себя", lambda: self.remove(mid, False)))
        if message["me"] and peer.online:
            entries.append(("Удалить у обоих", lambda: self.remove(mid, True)))
        menu(self.window(), entries).popup(point)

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

    def paintEvent(self, _):
        p = painter(self)
        header(p, self.title, self.status(), TOP, SIDE, LEFT - 52)
        left, right = self.boxes()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(left.adjusted(0, 48, 0, -66), 20, 20)
        me = QRectF(left.x(), left.bottom() - 58, LEFT, 58)
        p.drawRoundedRect(me, 20, 20)
        p.drawRoundedRect(right, 20, 20)
        avatar(p, QRectF(me.x() + 12, me.y() + 9, 40, 40), self.engine.name, True, T["card"])
        text(p, QRectF(me.x() + 62, me.y() + 12, LEFT - 72, 18), "Этот компьютер", 13, T["fg"], 700,
             align=Qt.AlignLeft | Qt.AlignVCenter)
        text(p, QRectF(me.x() + 62, me.y() + 31, LEFT - 72, 16),
             "виден в сети" if self.engine.running else "сеть не открылась", 11, T["mu"], 500,
             align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        peer = self.peer()
        if not peer:
            middle = right.center()
            for angle, colour, dx in ((-10, QColor(T["ac"]), -34), (8, QColor(255, 255, 255, 34), 0)):
                p.save()
                p.translate(middle.x() + dx + 10, middle.y() - 60 - dx / 4)
                p.rotate(angle)
                p.setBrush(colour)
                p.drawRoundedRect(QRectF(-28, -28, 56, 56), 18, 18)
                p.restore()
            icon(p, "wifi", square(middle.x() + 10, middle.y() - 60, 26), T["fg"])
            text(p, QRectF(right.x(), middle.y() - 6, right.width(), 20), "Открой LOVI на втором компьютере", 14, T["fg"], 700)
            text(p, QRectF(right.x(), middle.y() + 18, right.width(), 18), "Он появится здесь сам, если сеть одна", 12, T["mu"], 500)
            return
        avatar(p, QRectF(right.x() + 14, right.y() + 12, 40, 40), peer.name, peer.online, T["card"])
        wide = right.width() - 70 - self.lock.width() - self.burn.width() - 38
        text(p, QRectF(right.x() + 66, right.y() + 13, wide, 20), peer.name, 14, T["fg"], 700,
             align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        text(p, QRectF(right.x() + 66, right.y() + 34, wide, 16), "в сети" if peer.online else "не в сети", 11,
             T["mu"], 500, align=Qt.AlignLeft | Qt.AlignVCenter)
        p.setPen(QPen(QColor(T["line"]), 1))
        p.drawLine(int(right.x()), int(right.y()) + HEAD_H - 1, int(right.right()), int(right.y()) + HEAD_H - 1)
