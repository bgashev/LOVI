"""Окно видеоредактора, макет «Стол монтажёра»: материалы слева, экран посередине,
свойства справа, лента внизу во всю ширину."""
import os
import threading

from PySide6.QtCore import QMimeData, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QDrag, QIcon, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (QFileDialog, QFrame, QHBoxLayout, QInputDialog, QListWidget,
                               QListWidgetItem, QMenu, QMessageBox, QPlainTextEdit, QScrollArea,
                               QVBoxLayout, QWidget)

from .. import convert, pdfmaker, stats
from ..frame import Drops, make_grips, place_grips, prepare_corners, round_corners
from ..playlist import clock
from ..store import data_dir
from ..typeface import DISPLAY, LOGO
from ..widgets import T, Segmented, button, label, round_menu
from . import export, inspector, media, titles
from .controls import IconButton
from .keys import letter
from .model import FPS, History, Project, q, write
from .panes import Panes
from .playback import Engine
from .pretrim import PreTrim
from .stage import Stage
from .timeline import Timeline

RADIUS, TOP = 24, 56
MIME = "application/x-lovi-media"
PROJECT_EXT = ".lovivideo"
FILES = convert.VIDEO_TYPES + convert.AUDIO_TYPES + pdfmaker.TYPES


def tall_time(t):
    frames = round(t * FPS)
    return f"{clock(frames // FPS)}.{frames % FPS:02d}"


LEFT_WIDE, SIDE_WIDE = (200, 236, 460), (284, 292, 460)  # наименьшая, обычная, наибольшая


class Card(QFrame):
    def __init__(self, width=None):
        super().__init__()
        self.setObjectName("edcard")
        if width:
            self.setMinimumWidth(width[0])
            self.setMaximumWidth(width[2])
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(14, 12, 14, 12)
        self.box.setSpacing(8)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(self.rect(), 20, 20)


class Library(QListWidget):
    """Материалы проекта. Их можно перетащить на ленту."""

    def __init__(self):
        super().__init__()
        self.setViewMode(QListWidget.IconMode)
        self.setIconSize(QSize(94, 58))
        self.setGridSize(QSize(102, 82))
        self.setMovement(QListWidget.Static)
        self.setResizeMode(QListWidget.Adjust)
        self.setDragEnabled(True)
        self.setFocusPolicy(Qt.NoFocus)  # клавиши монтажа не должны застревать в списке
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.setAccessibleName("Материалы проекта")

    def startDrag(self, _):
        item = self.currentItem()
        if not item:
            return
        data = QMimeData()
        data.setData(MIME, item.data(Qt.UserRole).encode())
        drag = QDrag(self)
        drag.setMimeData(data)
        drag.setPixmap(item.icon().pixmap(94, 58))
        drag.exec(Qt.CopyAction)


class Work(QWidget):
    """Сигналы из фоновых потоков в окно."""
    imported = Signal(object, str, str)   # материал, куда на ленту, ошибка
    art = Signal(str, object, object)     # путь, миниатюра PNG, волна
    progress = Signal(float)
    finished = Signal(str, str)           # путь готового ролика, ошибка


class EditorWindow(QWidget):
    def __init__(self, host=None, folder=None):
        super().__init__(host, Qt.Window | Qt.FramelessWindowHint | Qt.WindowMinMaxButtonsHint)
        prepare_corners(self, RADIUS)
        self.host = host
        self.home = folder or os.path.join(str(data_dir()), "editor")
        self.cache = os.path.join(self.home, "cache")
        self.autosave_path = os.path.join(self.home, "autosave.json")
        os.makedirs(self.cache, exist_ok=True)
        self.project = Project()
        self.library, self.arts = {}, {}
        self.history = History(self.project)
        self.press_at, self.stop_export, self.exporting = None, threading.Event(), None
        self.setWindowTitle("LOVI: видеоредактор")
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.work = Work(self)
        self.work.hide()
        self.work.imported.connect(self.imported)
        self.work.art.connect(self.got_art)
        self.work.progress.connect(self.export_progress)
        self.work.finished.connect(self.export_finished)
        self.engine = Engine(self.project, self)
        self.stage = Stage(self.project, self.engine)
        self.timeline = Timeline(self.project, self.art_of)
        self.typing = QTimer(self)  # пока печатают, перерисовываем не на каждую букву
        self.typing.setSingleShot(True)
        self.typing.setInterval(350)
        self.typing.timeout.connect(self.typed)
        self.typed_text = None
        self.tab, self.anim_side, self.stop_at, self.page = {}, "in", None, None
        self.build()
        self.stage.clicked.connect(self.setFocus)
        self.timeline.seek.connect(lambda *_: self.setFocus())
        self.engine.redraw.connect(self.stage.update)
        self.engine.moved.connect(self.head_moved)
        self.engine.state.connect(self.state_changed)
        self.engine.broken.connect(
            lambda path: self.toast("Не получается проиграть: " + os.path.basename(path)))
        self.stage.clicked.connect(self.engine.toggle)
        self.stage.moved.connect(self.timeline.update)
        self.stage.placed.connect(self.commit)
        self.timeline.seek.connect(self.scrub)
        self.timeline.picked.connect(self.picked)
        self.timeline.touched.connect(self.dragging)
        self.timeline.edited.connect(self.commit)
        self.timeline.dropped.connect(self.drop_media)
        self.saver = QTimer(self)
        self.saver.setSingleShot(True)
        self.saver.setInterval(600)
        self.saver.timeout.connect(self.autosave)
        self.drops = Drops(self, self.showMinimized, self.toggle_max, self.close)
        self.grips = make_grips(self)
        room = self.screen().availableGeometry()
        self.resize(min(1280, room.width() - 40), min(800, room.height() - 40))
        self.setMinimumSize(1060, 660)
        self.restore()

    # --- разметка ------------------------------------------------------------------
    def build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 0, 14, 14)
        root.setSpacing(10)

        head = QHBoxLayout()
        head.setContentsMargins(8, 8, 96, 0)
        head.setSpacing(6)
        title = label("")
        title.setTextFormat(Qt.RichText)  # «LOVI» — фирменным шрифтом
        title.setText(f"<span style=\"font-family: '{LOGO}'\">LOVI</span> · Видеоредактор")
        title.setStyleSheet(f"font-family: '{DISPLAY}'; font-size: 14px; font-weight: 800;")
        title.setAttribute(Qt.WA_TransparentForMouseEvents)
        alfa = label("ALFA", "accent")
        alfa.setAttribute(Qt.WA_TransparentForMouseEvents)
        head.addWidget(title)
        head.addWidget(alfa)
        head.addStretch()
        self.formats = Segmented([("9:16", "9:16"), ("16:9", "16:9"), ("1:1", "1:1"),
                                  ("led", "LED")], "9:16", 56, 30, True)
        self.formats.changed.connect(self.set_format)
        head.addWidget(self.formats)
        head.addStretch()
        for icon, title_, keys, slot in (("new", "Новый", "", self.new_project),
                                         ("open", "Открыть", "", self.open_project),
                                         ("save", "Сохранить", "Ctrl+S", self.save_project)):
            head.addWidget(IconButton(icon, title_, keys, slot))
        self.export_button = button("Экспорт", "acc", self.export_clicked)
        self.export_button.setFocusPolicy(Qt.NoFocus)
        self.export_button.setMinimumWidth(112)
        head.addWidget(self.export_button)
        root.addLayout(head)

        self.columns = middle = Panes(Qt.Horizontal)
        left = Card(LEFT_WIDE)
        row = QHBoxLayout()
        row.addWidget(label("Материалы", "head"), 1)
        row.addWidget(IconButton("add", "Добавить", "", self.choose_files, round_=True))
        left.box.addLayout(row)
        self.list = Library()
        self.list.itemDoubleClicked.connect(self.pick_piece)
        self.list.customContextMenuRequested.connect(self.library_menu)
        left.box.addWidget(self.list, 1)
        hint = label("Двойной щелчок: выбрать кусок.\nПеретащи на ленту: весь файл.", "muted")
        hint.setWordWrap(True)
        left.box.addWidget(hint)
        middle.addWidget(left)

        middle_box = QWidget()
        middle_box.setMinimumWidth(300)
        centre = QVBoxLayout(middle_box)
        centre.setContentsMargins(0, 0, 0, 0)
        centre.setSpacing(6)
        centre.addWidget(self.stage, 1)
        transport = QHBoxLayout()
        transport.addStretch()
        self.play_button = IconButton("play", "Играть", "Пробел", self.engine.toggle, round_=True)
        transport.addWidget(self.play_button)
        self.time_label = label("")
        self.time_label.setStyleSheet(f"font-family: '{DISPLAY}'; font-size: 12px; font-weight: 800;")
        self.time_label.setMinimumWidth(170)
        transport.addWidget(self.time_label)
        transport.addStretch()
        centre.addLayout(transport)
        middle.addWidget(middle_box)

        side = Card(SIDE_WIDE)
        self.scroll = scroll = QScrollArea()  # на невысоком экране ползунки листаются, а не сплющиваются
        scroll.setWidgetResizable(True)
        scroll.setFocusPolicy(Qt.NoFocus)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.inspector = QWidget()
        self.inspector.box = QVBoxLayout(self.inspector)
        self.inspector.box.setContentsMargins(0, 0, 6, 0)
        self.inspector.box.setSpacing(8)
        scroll.setWidget(self.inspector)
        side.box.addWidget(scroll)
        middle.addWidget(side)
        middle.setStretchFactor(1, 1)

        dock = Card()
        tools = QHBoxLayout()
        tools.setSpacing(2)
        self.tools, self.lines = {}, []

        def tool(key, icon, title_, keys, slot, check=None):
            item = IconButton(icon, title_, keys, slot)
            if check is not None:
                item.setCheckable(True)
                item.setChecked(check)
            self.tools[key] = item
            tools.addWidget(item)

        def gap():
            line = QFrame()
            line.setFixedSize(1, 20)
            self.lines.append(line)
            tools.addSpacing(8)
            tools.addWidget(line)
            tools.addSpacing(8)

        tool("split", "split", "Разрезать", "S", self.split)
        tool("delete", "delete", "Удалить", "Del", self.delete)
        tool("ripple", "ripple", "Удалить и подтянуть", "Shift+Del", lambda: self.delete(True))
        tool("copy", "copy", "Копия", "Ctrl+D", self.duplicate)
        gap()
        tool("text", "text", "Надпись", "T", self.add_title)
        tool("detach", "detach", "Отделить звук", "", self.detach_sound)
        tool("freeze", "freeze", "Стоп-кадр", "F", self.freeze)
        tool("marker", "marker", "Маркер", "M", self.marker)
        gap()
        tool("magnet", "magnet", "Магнит", "N", self.toggle_magnet, True)
        tool("guides", "guides", "Безопасные зоны", "G", self.toggle_guides, False)
        gap()
        tool("undo", "undo", "Отменить", "Ctrl+Z", self.undo)
        tool("redo", "redo", "Вернуть", "Ctrl+Y", self.redo)
        tools.addStretch()
        self.message = label("", "muted")
        tools.addWidget(self.message)
        dock.box.addLayout(tools)
        dock.box.addWidget(self.timeline, 1)
        self.rows = Panes(Qt.Vertical)
        self.rows.addWidget(middle)
        self.rows.addWidget(dock)
        self.rows.setStretchFactor(0, 1)  # при росте окна растёт кадр, лента держит высоту
        self.rows.setStretchFactor(1, 0)
        root.addWidget(self.rows, 1)
        for panes in (self.columns, self.rows):
            panes.settled.connect(self.keep_layout)
            panes.reset.connect(self.reset_layout)
        self.retheme()
        self.quiet = QTimer(self)
        self.quiet.setSingleShot(True)
        self.quiet.timeout.connect(lambda: self.message.setText(""))

    def retheme(self):
        self.list.setStyleSheet(
            f"QListWidget {{ background: transparent; border: none; font-size: 10px; }}"
            f"QListWidget::item {{ border-radius: 10px; color: {T['mu']}; }}"
            f"QListWidget::item:selected {{ background: {T['soft']}; color: {T['fg']}; }}")
        for line in self.lines:
            line.setStyleSheet(f"background: {T['line']};")
        self.update()

    def toast(self, text):
        self.message.setText(text)
        self.quiet.start(5000)

    # --- размеры областей -------------------------------------------------------------
    def apply_layout(self, sizes=None):
        """Расставить границы: сохранённые или обычные."""
        sizes = sizes or {}
        wide = max(self.columns.width(), self.width() - 28)
        left = sizes.get("left", LEFT_WIDE[1])
        side = sizes.get("side", SIDE_WIDE[1])
        self.columns.setSizes([left, max(300, wide - left - side), side])
        high = max(self.rows.height(), self.height() - 80)
        dock = sizes.get("dock") or self.rows.widget(1).sizeHint().height()
        self.rows.setSizes([max(200, high - dock), dock])

    def saved_layout(self):
        import json
        try:
            with open(os.path.join(self.home, "layout.json"), encoding="utf-8") as file:
                data = json.load(file)
            return {k: int(v) for k, v in data.items() if k in ("left", "side", "dock")}
        except (OSError, ValueError, TypeError, AttributeError):
            return {}

    def keep_layout(self):
        import json
        columns, rows = self.columns.sizes(), self.rows.sizes()
        try:
            write(os.path.join(self.home, "layout.json"),
                  json.dumps({"left": columns[0], "side": columns[2], "dock": rows[1]}))
        except OSError:
            pass

    def reset_layout(self):
        self.apply_layout()
        self.keep_layout()
        self.timeline.update()

    # --- свойства справа ---------------------------------------------------------------
    def clear_inspector(self):
        def drop(layout):
            while layout.count():
                item = layout.takeAt(0)
                if item.widget():
                    item.widget().hide()
                    item.widget().deleteLater()
                elif item.layout():
                    drop(item.layout())
        drop(self.inspector.box)

    def show_inspector(self):
        self.typed()
        clip = self.project.get(self.timeline.selected)
        # та же страница перестраивается: прокрутка остаётся на месте
        page = clip and (clip.id, self.tab.get(clip.kind), self.anim_side)
        keep = self.scroll.verticalScrollBar().value() if page == self.page else 0
        self.page = page
        QTimer.singleShot(0, lambda: self.scroll.verticalScrollBar().setValue(keep))
        self.clear_inspector()
        box = self.inspector.box
        if clip:
            inspector.build(self, box, clip)
        else:
            inspector.markers(self, box)

    def stamp(self, t):
        return tall_time(t)

    def set_tab(self, kind, key):
        self.tab[kind] = key
        QTimer.singleShot(0, self.show_inspector)  # кнопка не должна исчезнуть под пальцем

    def set_anim_side(self, side):
        self.anim_side = side
        QTimer.singleShot(0, self.show_inspector)

    def set_anim(self, ident, key):
        clip = self.project.get(ident)
        if not clip:
            return
        setattr(clip, "anim_out" if self.anim_side == "out" else "anim_in", key)
        self.commit(rebuild=False)
        QTimer.singleShot(0, self.show_inspector)
        if key:
            self.show_anim(ident)

    def show_anim(self, ident):
        """Проиграть только кусок с анимацией, чтобы сразу увидеть результат."""
        clip = self.project.get(ident)
        if not clip:
            return
        if self.anim_side == "out":
            took = min(clip.anim_out_dur, clip.dur)
            start, stop = max(clip.start, clip.end - took - .4), clip.end - 1 / FPS
        else:
            took = min(clip.anim_in_dur, clip.dur)
            start, stop = clip.start, min(clip.end - 1 / FPS, clip.start + took + .4)
        self.engine.pause()
        self.engine.seek(start)
        self.stop_at = stop
        QTimer.singleShot(120, self.engine.play)

    def anim_for_all(self, ident):
        clip = self.project.get(ident)
        if not clip:
            return
        name = "anim_out" if self.anim_side == "out" else "anim_in"
        for other in self.project.on(clip.track):
            setattr(other, name, getattr(clip, name))
            setattr(other, name + "_dur", getattr(clip, name + "_dur"))
        self.commit(rebuild=False)
        self.toast("Поставил всей дорожке")

    # --- надписи, скорость, поворот -------------------------------------------------------
    def redraw_title(self, clip):
        info = titles.render(clip.text, clip.look, self.project.size, self.cache)
        clip.path, clip.width, clip.height = info["path"], info["width"], info["height"]

    def refresh_titles(self):
        """Картинки надписей под текущий формат кадра (и если кэш почистили)."""
        for clip in self.project.clips:
            if clip.kind == "text":
                self.redraw_title(clip)

    def typed(self):
        if not self.typed_text:
            return
        ident, text = self.typed_text
        self.typed_text = None
        self.typing.stop()
        clip = self.project.get(ident)
        if clip and clip.text != text:
            clip.text = text[:titles.LIMIT]
            self.redraw_title(clip)
            self.commit(rebuild=False)

    def set_title(self, ident, **changes):
        self.typed()
        clip = self.project.get(ident)
        if clip:
            clip.look = {**titles.clean(clip.look), **changes}
            self.redraw_title(clip)
            self.commit(rebuild=False)
            QTimer.singleShot(0, self.show_inspector)

    def restyle_title(self, clip, key, value):
        """Ползунок оформления: надпись перерисовывается прямо под рукой."""
        clip.look = {**titles.clean(clip.look), key: round(value, 3)}
        self.redraw_title(clip)
        self.engine.redraw.emit()

    def apply_preset(self, ident, preset):
        self.typed()
        clip = self.project.get(ident)
        if clip:
            clip.look = titles.look(preset)
            clip.y = next(p[3] for p in titles.PRESETS if p[0] == preset)
            clip.x = 0.0
            self.redraw_title(clip)
            self.commit(rebuild=False)
            QTimer.singleShot(0, self.show_inspector)

    def place_title(self, ident, across, down):
        """Девять мест на кадре: -1, 0, 1 по каждой оси, с полями безопасной зоны."""
        clip = self.project.get(ident)
        if not clip:
            return
        wide, high = self.project.size
        free_x = max(0.0, .5 - clip.width * clip.scale / wide / 2 - .05)
        free_y = max(0.0, .5 - clip.height * clip.scale / high / 2 - .12)
        clip.x, clip.y = round(across * free_x, 3), round(down * free_y, 3)
        self.commit(rebuild=False)
        QTimer.singleShot(0, self.show_inspector)

    def add_title(self):
        self.engine.pause()
        try:
            info = titles.render("Твой текст", titles.look("title"), self.project.size,
                                 self.cache)
        except OSError as error:
            return self.toast(str(error))
        clip = self.project.add(info, "text", self.engine.t, dur=3.0)
        clip.text, clip.look = "Твой текст", titles.look("title")
        clip.anim_in = clip.anim_out = "fade"
        clip.anim_in_dur = clip.anim_out_dur = .3
        self.tab["text"] = "words"
        self.timeline.selected = clip.id
        self.stage.selected = clip.id
        self.engine.seek(clip.start + .5)  # сразу видно, что получилось
        self.commit()
        edit = self.inspector.findChildren(QPlainTextEdit)
        if edit:
            edit[-1].setFocus()
            edit[-1].selectAll()

    def chosen(self):
        return self.project.get(self.timeline.selected) or self.under_head()

    def duplicate(self):
        self.engine.pause()
        clip = self.chosen()
        copy = clip and self.project.duplicate(clip.id)
        if not copy:
            return self.toast("Выбери клип")
        self.timeline.selected = copy.id
        self.commit()

    def detach_sound(self):
        self.engine.pause()
        clip = self.chosen()
        if not clip or clip.kind != "video" or not clip.sound:
            return self.toast("Выбери видео со звуком")
        sound = self.project.detach_sound(clip.id)
        if not sound:
            return self.toast("На дорожке звука в этом месте занято")
        self.timeline.selected = sound.id
        self.commit()

    def set_speed(self, ident, speed):
        self.engine.pause()
        if self.project.set_speed(ident, speed):
            self.commit()

    def rotate(self, ident):
        clip = self.project.get(ident)
        if clip:
            clip.rotate = (clip.rotate + 90) % 360
            self.commit()

    def mirror(self, ident):
        clip = self.project.get(ident)
        if clip:
            clip.mirror = not clip.mirror
            self.commit()

    def set_fill(self, ident, fill):
        clip = self.project.get(ident)
        if clip:
            clip.fill = fill
            self.commit(rebuild=False)

    def rename_marker(self, row):
        text, ok = QInputDialog.getText(self, "Маркер", "Подпись:",
                                        text=self.project.markers[row][1])
        if ok:
            self.project.markers[row][1] = text.strip()[:80]
            self.commit()

    # --- состояние -----------------------------------------------------------------------
    def commit(self, rebuild=True):
        """Правка сделана: запомнить для отмены, обновить экран, отложенно сохранить."""
        self.history.commit()
        self.after_change(rebuild)

    def after_change(self, rebuild=True):
        if self.project.get(self.timeline.selected) is None:
            self.timeline.selected = None
        self.stage.selected = self.timeline.selected
        self.engine.refresh()
        self.timeline.t = self.engine.t
        self.timeline.update()
        if rebuild:
            self.show_inspector()
        self.head_moved(self.engine.t)
        self.tools["undo"].setEnabled(bool(self.history.past))
        self.tools["redo"].setEnabled(bool(self.history.future))
        self.saver.start()

    def dragging(self):
        self.engine.pause()
        self.stage.update()

    def picked(self, ident):
        self.stage.selected = ident
        self.stage.update()
        self.show_inspector()

    def scrub(self, second):
        self.stop_at = None
        self.engine.pause()
        self.engine.seek(second)

    def head_moved(self, t):
        if self.stop_at is not None and t >= self.stop_at and self.engine.playing:
            self.stop_at = None
            QTimer.singleShot(0, self.engine.pause)
        self.timeline.follow(t) if self.engine.playing else setattr(self.timeline, "t", t)
        self.timeline.update()
        self.stage.update()
        self.time_label.setText(f"{tall_time(t)}  /  {tall_time(self.project.duration())}")

    def state_changed(self, playing):
        self.play_button.icon_name = "pause" if playing else "play"
        self.play_button.update()

    def set_format(self, key):
        if key != self.project.fmt:
            self.project.fmt = key
            self.refresh_titles()
            self.commit()

    # --- правки ---------------------------------------------------------------------------
    def under_head(self):
        """Над чем работают кнопки: выбранный клип под головкой, иначе главный."""
        t = self.engine.t
        chosen = self.project.get(self.timeline.selected)
        if chosen and chosen.covers(t):
            return chosen
        for track in ("main", "over", "sound", "text"):
            clip = self.project.at(track, t)
            if clip:
                return clip

    def split(self):
        self.engine.pause()
        clip = self.under_head()
        right = clip and self.project.split(clip.id, self.engine.t)
        if not right:
            return self.toast("Поставь головку внутрь клипа")
        self.timeline.selected = right.id
        self.commit()

    def delete(self, ripple=False):
        ident = self.timeline.selected
        if ident is None:
            clip = self.under_head()
            ident = clip.id if clip else None
        self.engine.pause()
        if not self.project.delete(ident, ripple):
            return self.toast("Нечего удалять")
        self.timeline.selected = None
        self.commit()

    def trim_here(self, edge):
        self.engine.pause()
        clip = self.under_head()
        if not clip:
            return self.toast("Под головкой нет клипа")
        self.project.trim(clip.id, edge, self.engine.t)
        self.commit()

    def freeze(self):
        self.engine.pause()
        clip = self.project.at("main", self.engine.t)
        if not clip or clip.kind != "video":
            return self.toast("Стоп-кадр снимается с видео на главной дорожке")
        try:
            still = media.freeze(clip.path, clip.source_at(self.engine.t), self.cache, clip.hdr)
        except (convert.Failed, OSError) as error:
            return self.toast(str(error))
        frozen = self.project.freeze(self.engine.t, still)
        if frozen:
            self.timeline.selected = frozen.id
            self.commit()

    def marker(self):
        self.project.mark(self.engine.t)
        self.commit()

    def toggle_magnet(self):
        self.timeline.magnet = not self.timeline.magnet
        self.tools["magnet"].setChecked(self.timeline.magnet)
        self.toast("Магнит включён" if self.timeline.magnet else "Магнит выключен")

    def toggle_guides(self):
        self.stage.guides = not self.stage.guides
        self.tools["guides"].setChecked(self.stage.guides)
        self.stage.update()

    def undo(self):
        self.engine.pause()
        if self.history.undo():
            self.refresh_titles()
            self.formats.select(self.project.fmt)
            self.after_change()

    def redo(self):
        self.engine.pause()
        if self.history.redo():
            self.refresh_titles()
            self.formats.select(self.project.fmt)
            self.after_change()

    # --- материалы ------------------------------------------------------------------------
    def choose_files(self):
        kinds = " ".join("*" + e for e in FILES)
        paths, _ = QFileDialog.getOpenFileNames(self, "Добавить в проект", self.folder(),
                                                f"Видео, фото и звук ({kinds})")
        self.take(paths)

    def folder(self):
        settings = getattr(self.host, "settings", None) or {}
        folder = settings.get("folder") or os.path.expanduser("~")
        return folder if os.path.isdir(folder) else os.path.expanduser("~")

    def take(self, paths, track="", at=-1.0):
        """Разобрать файлы в фоне. track не пуст: сразу положить на ленту."""
        if not paths:
            return
        self.toast("Читаю файлы…")

        def run(files=list(paths), at=at):
            for path in files:
                try:
                    self.work.imported.emit(media.probe(path, self.cache), track, "")
                except Exception as error:  # плохой файл не должен ронять редактор
                    reason = str(error) if isinstance(error, convert.Failed) else "не открывается"
                    self.work.imported.emit(None, "", f"{os.path.basename(path)}: {reason}")

        threading.Thread(target=run, daemon=True).start()

    def imported(self, info, track, error):
        if error:
            return self.toast(error)
        self.message.setText("")
        self.remember(info)
        if track:
            self.put(info, None if track == "end" else track)

    def remember(self, info):
        path = info["path"]
        if path in self.library:
            return
        self.library[path] = info
        item = QListWidgetItem(info.get("title") or os.path.basename(path))
        item.setData(Qt.UserRole, path)
        item.setToolTip(item.text())
        item.setIcon(self.placeholder(info["kind"]))
        self.list.addItem(item)
        threading.Thread(target=self.make_art, args=(dict(info),), daemon=True).start()
        self.saver.start()

    def placeholder(self, kind):
        picture = QPixmap(94, 58)
        picture.fill(QColor({"video": "#3F6F8F", "image": "#7A63C7", "audio": "#1F5B4B"}[kind]))
        return QIcon(picture)

    def make_art(self, info):
        thumb, wave = None, None
        try:
            if info["kind"] != "audio":
                thumb = media.frame(info["path"], min(1.0, info["length"] / 4), 120,
                                    info.get("hdr", ""))
            if info.get("sound") or info["kind"] == "audio":
                wave = media.peaks(info["path"])
        except Exception:
            pass  # без миниатюры клип всё равно работает
        try:
            self.work.art.emit(info["path"], thumb, wave)
        except RuntimeError:
            pass  # окно уже закрыли

    def got_art(self, path, thumb, wave):
        image = QImage.fromData(thumb) if thumb else QImage()
        self.arts[path] = (image, wave)
        if not image.isNull():
            for row in range(self.list.count()):
                item = self.list.item(row)
                if item.data(Qt.UserRole) == path:
                    item.setIcon(QIcon(QPixmap.fromImage(image).scaled(
                        94, 58, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
                        .copy(0, 0, 94, 58)))
        self.timeline.update()

    def art_of(self, clip):
        return self.arts.get(clip.path, (None, None))

    def pick_piece(self, item):
        info = self.library.get(item.data(Qt.UserRole))
        if not info:
            return
        self.engine.pause()
        if info["kind"] == "image":
            return self.put(info)
        window = PreTrim(self, info, self.project.fmt)
        if window.exec() == PreTrim.Accepted:
            start, dur = window.cut()
            self.put(info, src=start, dur=dur)
        window.deleteLater()

    def put(self, info, track=None, at=None, src=0.0, dur=None):
        if not os.path.isfile(info["path"]):
            return self.toast("Файл пропал с диска")
        try:
            clip = self.project.add(info, track or None, at, src, dur)
        except ValueError as error:
            return self.toast(str(error).capitalize())
        self.timeline.selected = clip.id
        first = len(self.project.clips) == 1
        self.commit()
        if first:
            self.timeline.fit()

    def drop_media(self, path, track, second):
        info = self.library.get(path)
        if info:
            self.put(info, track or None, second)

    def library_menu(self, pos):
        item = self.list.itemAt(pos)
        if not item:
            return
        menu = round_menu(QMenu(self))
        add = menu.addAction("Положить на ленту целиком")
        over = menu.addAction("Положить поверх")
        remove = menu.addAction("Убрать из материалов")
        chosen = menu.exec(self.list.mapToGlobal(pos))
        info = self.library.get(item.data(Qt.UserRole))
        if chosen == add:
            self.put(info)
        elif chosen == over:
            self.put(info, "over", self.engine.t)
        elif chosen == remove:
            if any(c.path == info["path"] for c in self.project.clips):
                return self.toast("Этот файл стоит на ленте: сначала убери клип")
            del self.library[info["path"]]
            self.list.takeItem(self.list.row(item))
            self.saver.start()

    def dragEnterEvent(self, event):
        if any(u.isLocalFile() for u in event.mimeData().urls()):
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        files = [p for p in paths if p.lower().endswith(PROJECT_EXT)]
        if files:
            return self.load_file(files[0])
        on_tape = self.timeline.geometry().translated(
            self.timeline.parentWidget().pos()).contains(event.position().toPoint())
        self.take(paths, "end" if on_tape else "")
        event.acceptProposedAction()

    # --- проект на диске ----------------------------------------------------------------
    def snapshot(self):
        import json
        return json.dumps({"project": json.loads(self.project.to_json()),
                           "library": list(self.library.values())}, ensure_ascii=False)

    def autosave(self):
        try:
            write(self.autosave_path, self.snapshot())
        except OSError:
            self.toast("Автосохранение не удалось: проверь место на диске")

    def apply(self, text):
        """Загрузить проект из текста. ValueError, если он испорчен."""
        import json
        try:
            data = json.loads(text)
            project = Project.from_json(json.dumps(data["project"]))
            items = [i for i in data["library"] if os.path.isfile(i["path"])
                     and i["kind"] in ("video", "image", "audio")]
        except (KeyError, TypeError):
            raise ValueError("файл проекта повреждён") from None
        self.engine.close()
        self.project.__dict__.update(project.__dict__)
        self.typed_text = None
        self.refresh_titles()
        self.library.clear()
        self.list.clear()
        for info in items:
            self.remember(info)
        self.history = History(self.project)
        self.formats.select(self.project.fmt)
        self.timeline.selected = None
        self.engine.t = 0.0
        self.after_change()
        self.timeline.fit()
        gone = self.project.missing()
        if gone:
            self.toast("Не нашёл файлы: " + ", ".join(map(os.path.basename, gone[:3])))

    def restore(self):
        try:
            with open(self.autosave_path, encoding="utf-8") as file:
                self.apply(file.read())
        except FileNotFoundError:
            self.after_change()
        except (OSError, ValueError):
            try:  # испорченный черновик откладываем в сторону, а не стираем
                os.replace(self.autosave_path, self.autosave_path + ".broken")
            except OSError:
                pass
            self.after_change()
            self.toast("Прошлый черновик не открылся")

    def new_project(self):
        if self.project.clips and QMessageBox.question(
                self, "Новый проект", "Начать с чистого листа? Несохранённое пропадёт.") \
                != QMessageBox.Yes:
            return
        import json
        self.apply(json.dumps({"project": json.loads(Project(self.project.fmt).to_json()),
                               "library": []}))

    def save_project(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Сохранить проект", os.path.join(self.folder(), "Мой ролик" + PROJECT_EXT),
            f"Проект LOVI (*{PROJECT_EXT})")
        if not path:
            return
        if not path.lower().endswith(PROJECT_EXT):
            path += PROJECT_EXT
        try:
            write(path, self.snapshot())
            self.toast("Проект сохранён")
        except OSError:
            self.toast("Не получилось сохранить проект")

    def open_project(self):
        path, _ = QFileDialog.getOpenFileName(self, "Открыть проект", self.folder(),
                                              f"Проект LOVI (*{PROJECT_EXT})")
        if path:
            self.load_file(path)

    def load_file(self, path):
        try:
            with open(path, encoding="utf-8") as file:
                self.apply(file.read())
        except (OSError, ValueError, UnicodeError):
            self.toast("Этот проект не открывается")

    # --- экспорт -------------------------------------------------------------------------
    def export_clicked(self):
        if self.exporting:
            self.stop_export.set()
            return
        if not self.project.clips:
            return self.toast("На ленте пусто")
        menu = round_menu(QMenu(self))
        choices = {menu.addAction(text): key for key, text in (
            ("high", "Высокое качество"), ("normal", "Обычное"), ("small", "Лёгкий файл"))}
        chosen = menu.exec(self.export_button.mapToGlobal(self.export_button.rect().bottomLeft()))
        if not chosen:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Куда сохранить ролик",
            convert.free_path(self.folder(), "LOVI ролик", "mp4"), "Видео MP4 (*.mp4)")
        if path:
            self.start_export(path if path.lower().endswith(".mp4") else path + ".mp4",
                              choices[chosen])

    def start_export(self, path, quality):
        self.engine.pause()
        self.typed()
        self.refresh_titles()
        self.stop_export.clear()
        snapshot = Project.from_json(self.project.to_json())  # можно монтировать дальше

        def run():
            try:
                export.render(snapshot, path, quality, self.work.progress.emit,
                              self.stop_export.is_set)
                self.work.finished.emit(path, "")
            except pdfmaker.Cancelled:
                self.work.finished.emit("", "")
            except Exception as error:
                reason = str(error) if isinstance(error, convert.Failed) else \
                    f"сбой: {type(error).__name__}"
                self.work.finished.emit("", reason)

        self.exporting = threading.Thread(target=run, daemon=True)
        self.share_out = 0.0
        self.exporting.start()
        self.export_progress(0.0)

    def export_progress(self, share):
        if self.exporting:
            self.share_out = share
            self.export_button.setText(f"{round(share * 100)}% · стоп")

    def export_finished(self, path, error):
        self.outcome = "error" if error else "done" if path else "stopped"
        self.exporting = None
        self.export_button.setText("Экспорт")
        if error:
            self.toast("Экспорт не получился: " + error)
        elif path:
            stats.track("tool.editor")
            self.toast("Готово: " + os.path.basename(path))
        else:
            self.toast("Экспорт остановлен")

    # --- клавиши ---------------------------------------------------------------------------
    def keyPressEvent(self, event):
        key, code, mods = letter(event), event.key(), event.modifiers()
        shift, ctrl = bool(mods & Qt.ShiftModifier), bool(mods & Qt.ControlModifier)
        if ctrl:
            action = {"Z": self.redo if shift else self.undo, "Y": self.redo,
                      "S": self.save_project, "E": self.export_clicked,
                      "D": self.duplicate}.get(key)
        elif code == Qt.Key_Space or key == "K":
            action = self.engine.toggle
        elif key == "L":  # ещё раз: вдвое быстрее
            action = lambda: self.engine.play(2.0 if self.engine.playing else 1.0)
        elif key == "J":  # назад плеер играть не умеет: прыгаем по секунде
            action = lambda: self.scrub(self.engine.t - 1)
        elif code in (Qt.Key_Delete, Qt.Key_Backspace):
            action = lambda: self.delete(shift)
        elif code in (Qt.Key_Left, Qt.Key_Right):
            step = (1.0 if shift else 1 / FPS) * (1 if code == Qt.Key_Right else -1)
            action = lambda: self.scrub(self.engine.t + step)
        elif code in (Qt.Key_Up, Qt.Key_Down):
            action = lambda: self.jump(1 if code == Qt.Key_Down else -1)
        elif code == Qt.Key_Home:
            action = lambda: self.scrub(0)
        elif code == Qt.Key_End:
            action = lambda: self.scrub(self.project.duration())
        elif code == Qt.Key_Escape:
            action = lambda: self.timeline.select(None)
        else:
            action = {"S": self.split, "I": lambda: self.trim_here("a"),
                      "O": lambda: self.trim_here("b"), "M": self.marker, "F": self.freeze,
                      "N": self.toggle_magnet, "G": self.toggle_guides,
                      "T": self.add_title}.get(key)
        if action:
            action()
        else:
            super().keyPressEvent(event)

    def jump(self, direction):
        t = self.engine.t
        points = [p for p in self.project.stops() if (p - t) * direction > .5 / FPS]
        if points:
            self.scrub(min(points) if direction > 0 else max(points))

    # --- окно ---------------------------------------------------------------------------------
    def open(self, paths=()):
        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus()
        self.engine.refresh()
        self.take(list(paths))

    def full(self):
        return self.isMaximized() or self.isFullScreen()

    def toggle_max(self):
        self.showNormal() if self.isMaximized() else self.showMaximized()

    def shape_window(self):
        round_corners(self, self.full())
        for grip in self.grips:
            grip.setVisible(not self.full())
            grip.raise_()
        place_grips(self.grips, self.width(), self.height())
        self.drops.move(self.width() - self.drops.width() - 18, 10)
        self.drops.raise_()

    def resizeEvent(self, _):
        if hasattr(self, "grips"):
            self.shape_window()

    def showEvent(self, _):
        if not getattr(self, "laid", False):
            self.laid = True
            self.apply_layout(self.saved_layout())
        QTimer.singleShot(0, self.timeline.fit)

    def changeEvent(self, event):
        if event.type() == event.Type.WindowStateChange and hasattr(self, "grips"):
            self.shape_window()
        super().changeEvent(event)

    def paintEvent(self, _):
        QPainter(self).fillRect(self.rect(), QColor(T["bg"]))

    def mousePressEvent(self, event):
        top = event.button() == Qt.LeftButton and event.position().y() < TOP
        self.press_at = event.position() if top else None

    def mouseMoveEvent(self, event):
        if self.press_at is not None and (event.position() - self.press_at).manhattanLength() > 4:
            self.press_at = None
            if self.windowHandle():
                self.windowHandle().startSystemMove()

    def mouseReleaseEvent(self, _):
        self.press_at = None

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton and event.position().y() < TOP:
            self.press_at = None
            self.toggle_max()

    def closeEvent(self, event):
        self.rest()  # начатый экспорт доделывается и при закрытом окне
        super().closeEvent(event)

    def rest(self):
        """Окно закрыли: сохранить черновик и отпустить файлы."""
        self.typed()
        self.saver.stop()
        self.autosave()
        self.engine.close()

    def shutdown(self):
        """Закрывают всю программу."""
        if self.exporting:
            self.stop_export.set()
            self.exporting.join(10)
        self.rest()
