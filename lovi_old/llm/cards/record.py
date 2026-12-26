"""Пульт «Записи экрана» в разговоре. Сама запись — та же страница инструмента (не открывая её):
карточка только выставляет настройки, жмёт кнопки и показывает ход."""
import os

from PySide6.QtCore import QPointF, QRectF, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QWidget

from ...widgets import T
from .. import lens
from . import kit

BARS = 28


class Source(QAbstractButton):
    """Плитка «что снимать» с маленькой картинкой; выбранная — в тонком контуре."""

    def __init__(self, key, icon, text):
        super().__init__()
        self.key, self.icon_name = key, icon
        self.setText(text)
        self.setCheckable(True)
        self.setFixedHeight(84)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(text)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        edge = QColor(T["ac"]) if self.isChecked() else QColor(255, 255, 255, 30 if kit.dark() else 220)
        if self.isChecked():
            edge.setAlphaF(.55)
        p.setPen(QPen(edge, 1.4 if self.isChecked() else 1))
        p.setBrush(kit.inner())
        p.drawRoundedRect(box, 16, 16)
        view = QRectF(9, 9, self.width() - 18, 44)
        p.setPen(Qt.NoPen)
        p.setBrush(kit.cool())
        p.drawRoundedRect(view, 9, 9)
        p.setBrush(QColor(T["card"]))
        if self.key == "screen":
            p.drawRoundedRect(view.adjusted(8, 6, -8, -6), 4, 4)
        elif self.key == "window":
            p.drawRoundedRect(QRectF(view.left() + view.width() * .18, view.top() + 7, view.width() * .42, 30), 4, 4)
            p.setBrush(QColor(T["line"]))
            p.drawRoundedRect(QRectF(view.left() + view.width() * .42, view.top() + 14, view.width() * .42, 24), 4, 4)
        else:
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["ac"]), 1.6, Qt.DashLine))
            p.drawRoundedRect(view.adjusted(view.width() * .24, 9, -view.width() * .24, -9), 3, 3)
        p.setFont(lens.font(11, True))
        wide = p.fontMetrics().horizontalAdvance(self.text())
        left = (self.width() - wide - 19) / 2
        lens.draw(p, self.icon_name, QPointF(left + 7, 69), 14, T["fg"], 2)
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(left + 19, 59, wide + 4, 20), Qt.AlignVCenter, self.text())


class Stage(QWidget):
    """Крупное табло: отсчёт, время и уровень звука; после записи — готовый файл."""

    def __init__(self):
        super().__init__()
        self.big, self.note, self.levels, self.live = "", "", [0.0] * BARS, False
        self.setFixedHeight(108)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        box = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        p.setPen(QPen(QColor(255, 255, 255, 30 if kit.dark() else 220), 1))
        p.setBrush(kit.inner())
        p.drawRoundedRect(box, 18, 18)
        number = lens.font(36, True)
        p.setFont(number)
        p.setPen(QColor(T["fg"]))
        wide = p.fontMetrics().horizontalAdvance(self.big)
        p.drawText(QRectF(0, 12, self.width(), 52), Qt.AlignCenter, self.big)
        if self.live:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]))
            p.drawEllipse(QPointF((self.width() - wide) / 2 - 16, 38), 4.5, 4.5)
        if self.note:
            p.setFont(lens.font(11, False))
            p.setPen(QColor(T["mu"]))
            p.drawText(QRectF(10, 68, self.width() - 20, 24), Qt.AlignCenter,
                       p.fontMetrics().elidedText(self.note, Qt.ElideMiddle, self.width() - 30))
            return
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["fg"]))
        left = self.width() / 2 - BARS * 3.5
        for i, value in enumerate(self.levels):
            high = 4 + 16 * value
            p.drawRoundedRect(QRectF(left + i * 7, 82 - high / 2, 4, high), 2, 2)


class RecordCard(kit.Card):
    def __init__(self, made, page, fresh):
        super().__init__("screen", "Запись экрана")
        self.made, self.page = made, page
        self.host = page.box.host
        keep = self.host.settings
        self.tool = None
        self.mic = kit.Glyph("mic", "Микрофон", lambda: self.flip("record_mic", self.mic))
        self.system = kit.Glyph("speaker", "Звук компьютера", lambda: self.flip("record_system", self.system))
        self.mic.set(on=bool(keep.get("record_mic", False)))
        self.system.set(on=bool(keep.get("record_system", True)))
        self.actions(self.mic, self.system, kit.Glyph("open", "Все настройки записи",
                                                      lambda: self.host.open_target("record")))
        from ...screenrec import system
        kinds = [("screen", "screen", "Весь экран"), ("window", "window", "Окно"),
                 ("area", "region", "Область")]
        if not system.WINDOWS:
            kinds.pop(1)
        mode = keep.get("record_mode", "screen")
        self.tiles = {key: Source(key, icon, text) for key, icon, text in kinds}
        self.mode = mode if mode in self.tiles else "screen"
        self.sources = QWidget()
        from PySide6.QtWidgets import QHBoxLayout
        line = QHBoxLayout(self.sources)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(8)
        for key, tile in self.tiles.items():
            tile.setChecked(key == self.mode)
            tile.clicked.connect(lambda _=False, k=key: self.choose(k))
            line.addWidget(tile)
        self.body.addWidget(self.sources)
        self.stage = Stage()
        self.body.addWidget(self.stage)
        self.note = kit.Elide("", 11, muted=True)
        self.go_key = lens.Capsule("Начать запись", self.start, "ink", "play")
        self.cancel_key = lens.Capsule("Отмена", self.cancel, "bare", "close")
        self.pause_key = lens.Capsule("Пауза", self.pause, "", "pause")
        self.stop_key = lens.Capsule("Стоп", self.stop, "ink", "stop")
        self.again_key = lens.Capsule("Записать ещё", self.again, "", "retry")
        self.watch_key = kit.Glyph("play", "Посмотреть", self.watch)
        self.trim_key = kit.Glyph("scissors", "Обрезать", self.cut)
        self.show_key = kit.Glyph("folder", "Показать в папке", self.reveal)
        self.ready = kit.Group(self.watch_key, self.trim_key, self.show_key)
        row = self.row(self.ready, self.cancel_key, self.pause_key)
        row.addWidget(self.note, 1)
        for item in (self.again_key, self.go_key, self.stop_key):
            row.addWidget(item)
        self.shown = None
        self.watcher = kit.every(self, 150, self.sync)
        self.sync()
        if fresh:
            if made.get("what") == "area":
                self.mode = "area"
                self.note.put("Нажми «Начать запись» и выдели область")
            else:
                self.start()

    def engine(self):
        """Страница записи: создаётся по первой надобности, на экран не выводится."""
        if self.tool is None:
            try:
                self.tool = self.host.tools.screen("record")
            except Exception:
                self.tool = False
        return self.tool or None

    def choose(self, key):
        self.mode = key
        self.made["what"] = key
        for name, tile in self.tiles.items():
            tile.setChecked(name == key)
        if key == "window":
            self.pick_window()

    def pick_window(self):
        from ...screenrec import system
        tool = self.engine()
        found = system.windows()
        if not tool or not found:
            return self.note.put("Открытых окон не нашлось")
        items = [(title[:60], lambda item=(handle, title): (tool.pick_window(item), self.note.put(item[1])))
                 for handle, title in found[:14]]
        self.menu = lens.Menu(self, items)
        self.menu.adjustSize()
        self.menu.move(self.tiles["window"].mapToGlobal(self.tiles["window"].rect().bottomLeft()))
        self.menu.show()

    def flip(self, key, button):
        on = not button.on
        button.set(on=on)
        self.host.settings[key] = on
        tool = self.engine()
        if tool and tool.state == "idle":
            tool.system_sound, tool.mic_on = self.system.on, self.mic.on
            tool.sync()

    def start(self):
        tool = self.engine()
        if not tool:
            return self.note.put("Запись экрана не запустилась")
        if tool.state != "idle":
            return self.note.put("Запись уже идёт")
        if self.mode == "window" and not tool.window_item:
            return self.pick_window()
        tool.mode, tool.system_sound, tool.mic_on = self.mode, self.system.on, self.mic.on
        tool.wait = self.host.settings.get("record_wait", 3)
        self.host.settings["record_mode"] = self.mode
        if self.mic.on:
            tool.find_mics()
        tool.chat_done = self.finished
        if self.mode == "area" and tool.area is None:
            tool.pick_area()
            return self.note.put("Выдели область и нажми «Начать запись» ещё раз")
        tool.begin()
        if tool.state == "idle":    # нет доступа или не нашлось, чем снимать
            self.note.put(tool.note or ("Разреши запись экрана в настройках системы" if tool.denied
                                        else "Запись не началась"))
        self.sync()

    def finished(self, path, error):
        """Страница записи сообщает итог — даже если карточку уже перестроили."""
        try:
            if path:
                self.made["file"] = path
            self.note.put(error or "")
            self.page.save_chats()
            self.shown = None
            self.sync()
        except RuntimeError:
            if path:
                self.made["file"] = path

    def cancel(self):
        tool = self.tool
        if tool and tool.state == "wait" and tool.overlay is not None:
            tool.overlay.finish(False)

    def pause(self):
        if self.tool:
            self.tool.toggle_pause()
            self.sync()

    def stop(self):
        if self.tool:
            self.tool.finish()
            self.sync()

    def again(self):
        self.made.pop("file", None)
        self.note.put("")
        self.shown = None
        self.sync()

    def state(self):
        tool = self.tool
        if tool and tool.state != "idle":
            return tool.state
        return "done" if os.path.isfile(self.made.get("file", "")) else "idle"

    def sync(self):
        state = self.state()
        if state in ("rec", "wait", "saving"):
            seconds, paused, level = self.tool.reading()
            self.stage.big = {"wait": "…", "saving": "Собираю"}.get(state, kit.mmss(seconds))
            self.stage.live = state == "rec" and not paused
            move = level if self.stage.live else 0.0
            self.stage.levels = self.stage.levels[1:] + [min(1.0, move)]
            self.stage.update()
            if state == "rec":
                self.pause_key.setText("Дальше" if paused else "Пауза")
                self.pause_key.icon_name = "play" if paused else "pause"
        if state == self.shown:
            return
        self.shown = state
        idle, done = state == "idle", state == "done"
        self.sources.setVisible(idle)
        self.stage.setVisible(not idle)
        self.go_key.setVisible(idle)
        self.cancel_key.setVisible(state == "wait")
        self.pause_key.setVisible(state == "rec")
        self.stop_key.setVisible(state == "rec")
        self.again_key.setVisible(done)
        self.ready.setVisible(done)
        self.mic.setEnabled(idle)
        self.system.setEnabled(idle)
        self.sub.put({"idle": "Выбери, что снимать", "wait": "Приготовься", "rec": "Идёт запись",
                      "saving": "Свожу картинку и звук", "done": "Готово"}[state])
        if done:
            path = self.made["file"]
            self.stage.big, self.stage.live = "Готово", False
            self.stage.note = f"{os.path.basename(path)} · {os.path.getsize(path) / 1048576:.1f} МБ"
        else:
            self.stage.note = ""
        self.stage.update()
        self.updateGeometry()

    def watch(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(self.made.get("file", "")))

    def cut(self):
        self.page.lens_here("trim", [self.made["file"]])

    def reveal(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(self.made.get("file", ""))))
