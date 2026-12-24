"""Раздел «AI Модели»: что лежит на диске, сколько весит, удалить и докачать."""
import shutil
import threading
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QProgressBar, QVBoxLayout, QWidget

from .. import brush, store as appstore, toolwork, voice
from ..analysis import beatnet, chordnet, pianonet
from ..llm import catalog, guides, hear, media
from ..llm import store as llmstore
from ..neural import erasenet, findobject, inpaint, redraw, upscaler
from ..parts import font
from ..toolwork import Cancelled
from ..widgets import T, button, label
from . import kit

AI, STUDIO = "#ff5c39", "#8d6bd8"
BASIC = ("natural", "web", "art")


def size_text(size):
    if size >= 1 << 30:
        return f"{size / (1 << 30):.1f} ГБ".replace(".", ",")
    return f"{max(1, round(size / (1 << 20)))} МБ"


def plural(n):
    if n % 10 == 1 and n % 100 != 11:
        return "модель"
    return "модели" if 1 < n % 10 < 5 and not 10 < n % 100 < 20 else "моделей"


def tool_folder():
    return appstore.data_dir() / "models"


def tools():
    """Нейросети инструментов: имя, роль, вес по паспорту, файлы, как проверить и скачать."""
    def item(key, name, role, size, files, ready, fetch, lose):
        return dict(key=key, name=name, role=role, size=size, files=files, ready=ready,
                    fetch=fetch, lose=lose)

    def shares(progress):
        return lambda share, *_: progress(share)

    def upscale(progress, cancelled):
        for index, key in enumerate(BASIC):
            upscaler.prepare(key, lambda s, *_, i=index: progress((i + s) / len(BASIC)), cancelled)

    def both_voices(progress, cancelled):
        share = voice.SIZE / (voice.SIZE + voice.BEST_SIZE)
        voice.fetch(lambda v: progress(v * share), cancelled)
        voice.fetch(lambda v: progress(share + v * (1 - share)), cancelled, studio=True)

    def analysis(progress, cancelled):
        for index, net in enumerate((beatnet, chordnet, pianonet)):
            net.fetch(lambda s, i=index: progress((i + s) / 3), cancelled)

    return [
        item("bg", "Удалить фон", "IS-Net", toolwork.MODEL_SIZE,
             [toolwork.model_path().name], toolwork.model_ready,
             lambda p, c: toolwork.fetch_model(p, c), "«Удалить фон» не заработает"),
        item("vox", "Убрать голос из песни", "UVR MDX-NET и Mel-Band RoFormer для «Студии»",
             voice.SIZE + voice.BEST_SIZE, [voice.NAME, voice.BEST],
             lambda: voice.ready() and voice.ready(True), both_voices,
             "Вокал от музыки не отделить"),
        item("lama", "Стереть объект", "LaMa", inpaint.SIZE, [inpaint.NAME], inpaint.ready,
             lambda p, c: inpaint.prepare(shares(p), c), "Ластик не сможет дорисовать фон"),
        item("erase", "Стереть объект сильно", "PowerPaint, фон рисуется заново", erasenet.SIZE, erasenet.files(),
             erasenet.ready, lambda p, c: erasenet.prepare(p, c), "Крупные предметы на фото будет нечем убрать"),
        item("find", "Стереть словами", "CLIPSeg",
             findobject.SIZE + sum(w[2] for w in findobject.WORDS),
             [findobject.NAME, *(w[0] for w in findobject.WORDS)], findobject.ready,
             lambda p, c: findobject.prepare(shares(p), c),
             "Предмет по названию на фото не найдётся"),
        item("click", "Выделение кликом", "MobileSAM", sum(m[1] for m in brush.MODELS),
             [m[0] for m in brush.MODELS], brush.ready, lambda p, c: brush.fetch(p, c),
             "Выделение одним кликом в редакторе не заработает"),
        item("up", "Увеличить фото", "Фото, сжатое фото, логотипы",
             sum(upscaler.MODELS[k]["size"] for k in BASIC),
             [upscaler.MODELS[k]["name"] + ".onnx" for k in BASIC],
             lambda: all(upscaler.ready(k) for k in BASIC), upscale,
             "Увеличение фото не заработает"),
        item("redraw", "Дорисовать фото", "HYPIR, для себя, не для заказов", redraw.SIZE, redraw.files(),
             redraw.ready, lambda p, c: redraw.prepare(p, c), "Режим «Дорисовать» в увеличении не заработает"),
        item("anal", "Анализ звука", "Темп, аккорды и ноты",
             beatnet.SIZE + chordnet.SIZE + pianonet.MAIN[1] + pianonet.HEADS[1],
             [beatnet.NAME, chordnet.NAME, pianonet.MAIN[0], pianonet.HEADS[0]],
             lambda: all(n.ready() for n in (beatnet, chordnet, pianonet)), analysis,
             "Темп, аккорды и ноты не посчитаются"),
    ]


def folder_size(folder):
    try:
        return sum(f.stat().st_size for f in Path(folder).rglob("*") if f.is_file())
    except OSError:
        return 0


def local_models(folder):
    """Скачанные модели LOVI AI: (ключ, имя, роль, вес)."""
    shelf = llmstore.Store(folder or None)
    found = [(m["key"], m["name"], "Чат и ответы") for m in catalog.models()]
    roles = {"image": "Картинки", "video": "Видео", "voice": "Озвучка", "music": "Музыка"}
    found += [(m["key"], m["name"], roles[kind]) for kind, items in media.KINDS.items()
              for m in items]
    found.append((hear.KEY, "Распознавание речи", "Микрофон и диктовка"))
    return [(key, name, role, folder_size(shelf.place(key)))
            for key, name, role in found if shelf.path(key)]


class Dot(QWidget):
    def __init__(self, colour, full):
        super().__init__()
        self.colour, self.full = colour, full
        self.setFixedSize(10, 10)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(self.colour), 1.5))
        p.setBrush(QColor(self.colour) if self.full else Qt.NoBrush)
        p.drawEllipse(1, 1, 8, 8)


class Stripe(QWidget):
    """Полоса из долей: сколько места занимает каждая модель."""

    def __init__(self):
        super().__init__()
        self.parts = []
        self.setFixedHeight(6)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        total = sum(max(w, 1 << 27) for w, _ in self.parts)
        room = self.width() - 3 * max(0, len(self.parts) - 1)
        x = 0.0
        for weight, colour in self.parts:
            wide = room * max(weight, 1 << 27) / total
            p.setBrush(QColor(colour))
            p.drawRoundedRect(int(x), 0, max(3, int(wide)), 6, 3, 3)
            x += wide + 3


class Line(QWidget):
    def __init__(self, colour, have, name, role, size, more, action=None):
        super().__init__()
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        column.addWidget(kit.Hair())
        row = QHBoxLayout()
        row.setContentsMargins(2, 8, 0, 8)
        row.setSpacing(12)
        row.addWidget(Dot(colour, have))
        words = QVBoxLayout()
        words.setSpacing(1)
        words.addWidget(kit.title(name))
        words.addWidget(label(role, "muted"))
        row.addLayout(words, 1)
        row.addWidget(label(size_text(size), "rowSize"))
        self.more = kit.note(more)
        self.more.setContentsMargins(24, 0, 0, 12)
        self.more.hide()
        if more:
            row.addWidget(button("Подробнее", "link", self.toggle))
        if action:
            row.addWidget(action)
        column.addLayout(row)
        column.addWidget(self.more)

    def toggle(self):
        self.more.setVisible(self.more.isHidden())


class ModelsPage(QWidget):
    moved = Signal(int, str)       # ход загрузки из другого потока
    finished = Signal(str)
    changed = Signal()

    def __init__(self, llm_folder, confirm, remove_llm, loading=None):
        """llm_folder() — папка моделей LOVI AI; confirm(заголовок, строки, да) — спросить;
        remove_llm(ключ) — удалить модель LOVI AI, вернёт причину отказа или пустую строку."""
        super().__init__()
        self.llm_folder, self.confirm, self.remove_llm = llm_folder, confirm, remove_llm
        self.loading = loading or (lambda: None)   # скачка из LOVI AI: (ключ, имя, вес, доля, этап, стоп)
        self.seen, self.llm_bar, self.llm_note = None, None, None
        self.watch = QTimer(self)
        self.watch.setInterval(300)
        self.watch.timeout.connect(self.tick)
        self.stop, self.now, self.queue = None, "", []
        self.problem, self.total_size, self.body = "", 0, None
        self.erasing, self.erased = "", ""     # что удаляется сейчас / что только что удалено
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.moved.connect(self.on_move)
        self.finished.connect(self.on_finished)

    def status(self):
        return size_text(self.total_size) if self.total_size else "Пусто"

    def build(self):
        if self.body is not None:
            self.body.hide()
            self.body.deleteLater()
        self.body = QWidget()
        self.box.addWidget(self.body)
        column = QVBoxLayout(self.body)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        mine = local_models(self.llm_folder())
        nets = tools()
        have = [n for n in nets if n["ready"]()]
        weights = [(w, AI) for *_, w in mine] + [(n["size"], STUDIO) for n in have]
        self.total_size = sum(w for w, _ in weights)

        head = QHBoxLayout()
        head.setSpacing(10)
        head.addWidget(label(size_text(self.total_size) if weights else "0 МБ", "prefsBig"),
                       0, Qt.AlignBottom)
        head.addWidget(label(f"на диске · {len(weights)} {plural(len(weights))}", "muted"),
                       0, Qt.AlignBottom)
        head.addStretch()
        column.addLayout(head)
        column.addSpacing(8)
        stripe = Stripe()
        stripe.parts = weights
        column.addWidget(stripe)
        column.addSpacing(14)

        column.addWidget(label("LOVI AI", "group"))
        self.llm_bar = self.llm_note = None
        live = self.loading()
        if live:
            key, name, size, share, stage, stop = live
            self.seen = key
            top = QHBoxLayout()
            top.setContentsMargins(2, 8, 0, 8)
            words = QVBoxLayout()
            words.setSpacing(1)
            words.addWidget(kit.title(name))
            self.llm_note = label("", "accent")
            words.addWidget(self.llm_note)
            top.addWidget(Dot(AI, False))
            top.addLayout(words, 1)
            top.addWidget(button("Остановить загрузку", "soft", stop))
            column.addWidget(kit.Hair())
            column.addLayout(top)
            self.llm_bar = QProgressBar()
            self.llm_bar.setRange(0, 1000)
            self.llm_bar.setTextVisible(False)
            self.llm_bar.setFixedHeight(4)
            column.addWidget(self.llm_bar)
            self.paint_live(share, stage, size)
        else:
            self.seen = None
        for key, name, role, size in mine:
            guide = guides.find(key)
            erasing = self.erasing == key
            column.addWidget(Line(AI, not erasing, name, role, size,
                                  guide["can"] if guide else "",
                                  label("удаляю…", "accent") if erasing else
                                  None if self.erasing else
                                  button("Удалить", "link", lambda k=key, n=name, s=size:
                                         self.ask_llm(k, n, s))))
            if erasing:
                column.addWidget(self.sweep())
        if not mine:
            column.addWidget(kit.Hair())
            empty = label("Пока пусто. Скачать можно в LOVI AI.", "muted")
            empty.setContentsMargins(0, 12, 0, 12)
            column.addWidget(empty)

        column.addSpacing(20)
        missing = [n for n in nets if n not in have]
        top = QHBoxLayout()
        words = QVBoxLayout()
        words.setSpacing(2)
        words.addWidget(kit.title("Нужны для LOVI Studio"))
        words.addWidget(kit.note(
            f"Скачано {len(have)} из {len(nets)}. Скачай заранее, и инструменты не будут ждать "
            "интернет." if missing else "Все инструменты работают без интернета."))
        top.addLayout(words, 1)
        if self.now:
            top.addWidget(button("Остановить", "soft", self.cancel))
        elif missing:
            rest = sum(n["size"] for n in missing)
            top.addWidget(button(f"Скачать всё · {size_text(rest)}", "go",
                                 lambda: self.grab(missing)))
        else:
            top.addWidget(label("Всё готово ✓", "accent"))
        column.addLayout(top)
        column.addSpacing(8)
        self.bar = None
        for net in nets:
            ready = net in have
            action = None
            erasing = self.erasing == net["key"]
            if erasing:
                action = label("удаляю…", "accent")
            elif ready and not self.now and not self.erasing:
                action = button("Удалить", "link", lambda n=net: self.ask_tool(n))
            elif not ready and not self.now and not self.erasing:
                action = button("Скачать", "link", lambda n=net: self.grab([n]))
            elif not ready:
                action = label("качаю" if net["key"] == self.now else "в очереди", "muted")
            column.addWidget(Line(STUDIO, ready and not erasing, net["name"], net["role"],
                                  net["size"], "", action))
            if erasing:
                column.addWidget(self.sweep())
            if net["key"] == self.now:
                self.bar = QProgressBar()
                self.bar.setRange(0, 1000)
                self.bar.setTextVisible(False)
                self.bar.setFixedHeight(4)
                column.addWidget(self.bar)
        if self.problem:
            column.addWidget(kit.note(self.problem))
        elif self.erased:
            column.addWidget(label(self.erased, "accent"))
        column.addSpacing(10)
        self.changed.emit()

    def paint_live(self, share, stage, size):
        self.llm_bar.setValue(int(share * 1000))
        self.llm_note.setText(f"{stage or 'Скачиваю'} · {share:.0%} из {size_text(size)}")

    def tick(self):
        """Скачивание в LOVI AI идёт — показать ход здесь же; началось или кончилось — перестроить."""
        live = self.loading()
        if (live[0] if live else None) != self.seen:
            return self.build()
        if live and self.llm_bar:
            self.paint_live(live[3], live[4], live[2])

    def showEvent(self, event):
        self.watch.start()
        super().showEvent(event)

    def hideEvent(self, event):
        self.watch.stop()
        super().hideEvent(event)

    # --- удалить ---
    def sweep(self):
        """Бегущая полоска под строкой: видно, что удаление идёт."""
        bar = QProgressBar()
        bar.setRange(0, 0)
        bar.setTextVisible(False)
        bar.setFixedHeight(4)
        return bar

    def start_erase(self, key, work):
        self.erasing, self.erased, self.problem = key, "", ""
        self.build()
        QTimer.singleShot(700, work)

    def finish_erase(self, name, size):
        self.erasing = ""
        self.erased = "" if self.problem else f"✓ «{name}» удалена, освободилось {size_text(size)}"
        self.build()
        if self.erased:
            QTimer.singleShot(4000, self.hide_erased)

    def hide_erased(self):
        if self.erased:
            self.erased = ""
            self.build()

    def ask_llm(self, key, name, size):
        def go():
            def done():
                self.problem = self.remove_llm(key)
                self.finish_erase(name, size)

            self.start_erase(key, done)

        self.confirm(f"Удалить «{name}»?", [f"Освободится {size_text(size)}",
                     "Чтобы пользоваться снова, придётся скачать заново"], go)

    def ask_tool(self, net):
        def go():
            def done():
                self.problem = ""
                for name in net["files"]:
                    try:
                        (tool_folder() / name).unlink(missing_ok=True)
                    except OSError:
                        self.problem = "Файл занят: перезапусти программу и удали ещё раз."
                self.finish_erase(net["name"], net["size"])

            self.start_erase(net["key"], done)

        self.confirm(f"Удалить «{net['name']}»?",
                     [f"Освободится {size_text(net['size'])}", net["lose"],
                      "При следующем запуске инструмент сначала скачает модель снова"], go)

    # --- скачать ---
    def grab(self, nets):
        if self.now:
            return
        free = shutil.disk_usage(appstore.data_dir()).free
        if sum(n["size"] for n in nets) > free - 500_000_000:
            self.problem = "На диске не хватит места."
            return self.build()
        self.queue, self.problem = list(nets), ""
        self.stop = threading.Event()
        self.now = nets[0]["key"]
        queue, stop = self.queue, self.stop

        def work():
            error = ""
            try:
                for net in queue:
                    self.moved.emit(0, net["key"])
                    net["fetch"](lambda s, k=net["key"]: self.moved.emit(int(s * 1000), k),
                                 stop.is_set)
            except Cancelled:
                pass
            except Exception as problem:
                error = str(problem)[:200]
            self.finished.emit(error)

        threading.Thread(target=work, daemon=True).start()
        self.build()

    def cancel(self):
        if self.stop:
            self.stop.set()

    def on_move(self, share, key):
        if not self.now:
            return
        if key != self.now:
            self.now = key
            self.build()
        if self.bar:
            self.bar.setValue(share)

    def on_finished(self, error):
        self.now, self.problem = "", error and f"Не получилось: {error}"
        self.build()
