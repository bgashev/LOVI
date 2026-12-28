"""Раздел «AI Модели»: что лежит на диске, сколько весит, удалить и докачать."""
import shutil
import threading
from pathlib import Path

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import QVBoxLayout, QWidget

from .. import brush, store as appstore, toolwork, voice
from ..analysis import beatnet, chordnet, pianonet
from ..llm import catalog, guides, hear, media, shelf
from ..llm import store as llmstore
from ..neural import erasenet, findobject, inpaint, redraw, upscaler
from ..toolwork import Cancelled
from .modelrows import Row, Rows, size_text

BASIC = ("natural", "web", "art")


def tool_folder():
    return appstore.models_dir()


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
    kept = llmstore.Store(folder or None)
    found = [(m["key"], m["name"], "Чат и ответы") for m in catalog.models()]
    roles = {"image": "Картинки", "video": "Видео", "voice": "Озвучка", "music": "Музыка"}
    found += [(m["key"], m["name"], roles[kind]) for kind, items in media.KINDS.items()
              for m in items]
    found.append((hear.KEY, "Распознавание речи", "Микрофон и диктовка"))
    return [(key, name, role, folder_size(kept.place(key)))
            for key, name, role in found if kept.path(key)] + \
        [(key, name, "Прошлая версия: LOVI ею не пользуется", size) for key, name, size in kept.legacy()]


SIGNS = {"bg": "person", "vox": "mic", "lama": "broom", "erase": "bin", "find": "find", "click": "press", "up": "wand",
         "redraw": "image", "anal": "music", hear.KEY: "mic"}


class ModelsPage(QWidget):
    moved = Signal(int, str)       # ход загрузки из другого потока
    finished = Signal(str)
    changed = Signal()

    def __init__(self, llm_folder, confirm, remove_llm, loading=None, keep=None):
        """llm_folder() — папка моделей LOVI AI; confirm оставлен для совместимости: вопрос теперь в самой строке;
        remove_llm(ключ) — удалить модель LOVI AI, вернёт причину отказа или пустую строку;
        keep — (включено ли, подпись, переключить) для «Держать LOVI AI готовым»."""
        super().__init__()
        self.llm_folder, self.remove_llm, self.keep = llm_folder, remove_llm, keep
        self.loading = loading or (lambda: None)   # скачка из LOVI AI: (ключ, имя, вес, доля, этап, стоп)
        self.seen = None
        self.watch = QTimer(self)
        self.watch.setInterval(300)
        self.watch.timeout.connect(self.tick)
        self.stop, self.now, self.queue, self.skip = None, "", [], set()
        self.problem, self.total_size, self.nets = "", 0, {}
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 10)
        self.rows = Rows()
        box.addWidget(self.rows)
        box.addStretch()
        self.rows.fetch.connect(lambda keys: self.take([self.nets[k] for k in keys if k in self.nets]))
        self.rows.halt.connect(self.cancel)
        self.rows.erase.connect(self.erase)
        if keep:
            self.rows.keeping.connect(self.set_keep)
        self.moved.connect(self.on_move)
        self.finished.connect(self.on_finished)

    def status(self):
        return size_text(self.total_size) if self.total_size else "Пусто" if self.nets else "Считаю"

    def build(self):
        nets = tools()
        self.nets = {n["key"]: n for n in nets}
        made, live = [], self.loading()
        self.seen = live[0] if live else None
        news = shelf.read(llmstore.Store(self.llm_folder() or None).folder)["state"]
        for key, name, role, size in local_models(self.llm_folder()):
            if news.get(key) == shelf.UPDATE:
                role = "Вышла свежая сборка: обнови в LOVI AI, в списке моделей"
            if key != self.seen:
                guide = guides.find(key)
                made.append(Row(key, "ai", name, role, size, SIGNS.get(key, "ai"), "have", tip=guide["can"] if guide else ""))
        if live:
            key, name, size, share, stage, stop = live
            row = Row(key, "ai", name, "", size, SIGNS.get(key, "ai"), "load")
            row.share, row.stage, row.stop = share, stage or "", stop
            made.append(row)
        waiting = {n["key"] for n in self.queue} - self.skip if self.now else set()
        for net in nets:
            key = net["key"]
            state = "load" if key == self.now else "have" if net["ready"]() else "wait" if key in waiting else "no"
            made.append(Row(key, "tool", net["name"], net["role"], net["size"], SIGNS.get(key, "bolt"), state, net["lose"]))
        self.total_size = sum(r.size for r in made if r.state == "have")
        try:
            free = shutil.disk_usage(appstore.data_dir()).free
        except OSError:
            free = 0
        self.rows.put(made, free, self.problem)
        if self.keep:
            self.rows.set_keep(self.keep[0](), self.keep[1]())
        self.changed.emit()

    def set_keep(self, on):
        self.keep[2](on)
        self.rows.set_keep(self.keep[0](), self.keep[1]())

    def tick(self):
        """Скачивание в LOVI AI идёт — показать ход здесь же; началось или кончилось — перечитать список."""
        live = self.loading()
        if (live[0] if live else None) != self.seen:
            return self.build()
        if live:
            self.rows.progress(live[0], live[3], live[4] or "")

    def showEvent(self, event):
        self.watch.start()
        super().showEvent(event)

    def hideEvent(self, event):
        self.watch.stop()
        super().hideEvent(event)

    # --- удалить ---
    def erase(self, key):
        """Строка на экране уже стёрлась: убираем файлы."""
        self.problem = ""
        net = self.nets.get(key)
        if net is None:
            self.problem = self.remove_llm(key)
        else:
            for name in net["files"]:
                try:
                    (tool_folder() / name).unlink(missing_ok=True)
                except OSError:
                    self.problem = "Файл занят: перезапусти программу и удали ещё раз"
        self.build()

    # --- скачать ---
    def take(self, nets):
        nets = [n for n in nets if not n["ready"]()]
        if not nets:
            return
        ahead = nets + [n for n in self.queue if self.now and n["key"] not in self.skip and not n["ready"]()]
        try:
            free = shutil.disk_usage(appstore.data_dir()).free
        except OSError:
            free = 1 << 62
        if sum(n["size"] for n in ahead) > free - 500_000_000:
            self.problem = "На диске не хватит места"
            return self.build()
        self.problem = ""
        if self.now:                             # уже качаем: встаёт в очередь
            for net in nets:
                self.skip.discard(net["key"])
                if net["key"] not in {n["key"] for n in self.queue}:
                    self.queue.append(net)
            return self.build()
        self.queue, self.skip, self.stop = list(nets), set(), threading.Event()
        self.now = nets[0]["key"]
        queue, skip, stop = self.queue, self.skip, self.stop

        def work():
            error = ""
            try:
                done = 0
                while done < len(queue):
                    net = queue[done]
                    done += 1
                    if net["key"] in skip or net["ready"]():
                        continue
                    self.moved.emit(0, net["key"])
                    net["fetch"](lambda s, k=net["key"]: self.moved.emit(int(s * 1000), k), stop.is_set)
            except Cancelled:
                pass
            except Exception as problem:
                error = str(problem)[:200]
            self.finished.emit(error)

        threading.Thread(target=work, daemon=True).start()
        self.build()

    def cancel(self, key=""):
        """Пустой ключ — остановить всё; ключ из очереди просто выходит из неё."""
        live = self.loading()
        if live and key in ("", live[0]):
            live[5]()
        if key and key != self.now:
            self.skip.add(key)
            return self.build()
        if self.stop and self.now:
            self.stop.set()

    def on_move(self, share, key):
        if not self.now:
            return
        if key != self.now:
            self.now = key
            self.build()
        self.rows.progress(key, share / 1000)

    def on_finished(self, error):
        self.now, self.queue, self.problem = "", [], error and f"Не получилось: {error}"
        self.build()
