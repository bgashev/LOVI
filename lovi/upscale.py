"""«Увеличить изображение»: открытые нейросети (быстрые и тяжёлые), проба на кусочке и пакет."""
import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from . import layershow, photoframe, stats, store, toolwork
from .compare import qimage
from .neural import redraw, upscaler
from .shutterpage import ShutterPage
from .upscaleparts import ModelRow
from .cutoutparts import Soft
from .studio import TOP
from .toolbox import SIDE as HEAD_SIDE
from .toolparts import painter
from .voiceparts import Segments, header
from .widgets import T

GROUPS = (("base", "Обычные"), ("max", "Максимум"))
FORMATS = (("same", "Как был"), ("png", "PNG"), ("jpg", "JPG"))
PROBE = 256     # сторона пробного кусочка, пикселей оригинала
SHOWN = 6000    # длинная сторона готового, с которой его ещё показываем целиком


def megabytes(size):
    return f"{size / 1048576:.0f} МБ"


def volume(size):
    """Крупное — в гигабайтах: «2801 МБ» никто в уме не переводит."""
    return f"{size / 2 ** 30:.1f} ГБ".replace(".", ",") if size >= 1000 * 2 ** 20 else megabytes(size)


def duration(seconds):
    if seconds < 90:
        return f"{max(1, round(seconds))} с"
    return f"{seconds / 60:.0f} мин" if seconds < 5400 else f"{seconds / 3600:.1f} ч"


def tile_count(size, tile):
    wide, high = size
    return len(upscaler.tiles(wide, min(tile, wide))) * len(upscaler.tiles(high, min(tile, high)))


def passes(size, factor, model):
    """Сколько плиток всего: у ×8 два прохода."""
    if model == "redraw":
        return redraw.tile_count(size, factor)
    return sum(tile_count(step, upscaler.MODELS[model]["tile"])
               for step in upscaler.plan(size, factor))


def save(picture, path, quality=95):
    ext = os.path.splitext(path)[1].lower()
    part = path + ".part"
    if ext in (".jpg", ".jpeg"):
        if picture.mode == "RGBA":
            from PIL import Image
            flat = Image.new("RGB", picture.size, (255, 255, 255))
            flat.paste(picture, mask=picture.getchannel("A"))
            picture = flat
        picture.save(part, "JPEG", quality=quality, subsampling=0, optimize=True)
    elif ext == ".webp":
        picture.save(part, "WEBP", quality=quality, method=4)
    else:
        picture.save(part, "PNG", compress_level=4)
    os.replace(part, path)


class UpscalePage(ShutterPage):
    key, title, empty = "upscale", "Увеличить изображение", "Картинки"

    def __init__(self, box):
        super().__init__(box)
        self.model = self.setting("model", upscaler.DEFAULT)
        self.factor = self.setting("factor", 2)
        if self.factor not in upscaler.FACTORS:
            self.factor = 2
        self.format = self.setting("format", "same")
        self.probing = False
        if self.model not in upscaler.MODELS:
            self.model = upscaler.DEFAULT
        self.dress()
        self.sync()
        self.show_state()

    def extra_key(self):
        return ("eye", "Показать готовое", self.show_done)

    def dress(self):
        super().dress()
        self.cards = [ModelRow(key, m["title"], m["note"], self) for key, m in upscaler.MODELS.items()]
        for card in self.cards:
            card.setToolTip(f"{upscaler.MODELS[card.key]['credit']}\n{upscaler.MODELS[card.key]['note']}")
            card.clicked.connect(lambda _=False, key=card.key: self.set_model(key))
        self.factors = Segments([(str(n), f"×{n}") for n in upscaler.FACTORS], str(self.factor), 62, 34)
        self.factors.setParent(self)
        self.factors.changed.connect(lambda n: self.set_factor(int(n)))
        self.formats = Segments([(k, name) for k, name in FORMATS], self.format, 78, 34)
        self.formats.setParent(self)
        self.formats.changed.connect(self.set_format)
        self.probe_btn = Soft("image", "Проба на кусочке", self)
        self.probe_btn.clicked.connect(lambda _=False: self.probe())
        self.whole_btn = Soft("reset", "Вся картинка", self)
        self.whole_btn.clicked.connect(lambda _=False: self.whole())
        self.whole_btn.hide()
        self.controls_list = [*self.cards, self.factors, self.formats, self.probe_btn]
        self.view.bare = True
        self.show_ = layershow.Show(self.view)      # «Слои»: снизу мутный снимок, сверху по строкам проступает чёткий
        self.show_.over.connect(self.unveil)
        self.folds = photoframe.Folds(self)
        self.handle = photoframe.Handle(self)
        self.sizes = QLabel()
        self.sizes.setAlignment(Qt.AlignCenter)
        self.sizes.setTextFormat(Qt.PlainText)
        for card in self.cards:
            card.setFixedHeight(50)
        self.probe_btn.setFixedHeight(40)
        self.folds.add("model", "Модель", "models", self.pile(4, *self.cards))
        self.folds.add("size", "Размер", "typesize", self.pile(10, self.factors, self.formats, self.sizes, self.probe_btn))
        self.folds.show_one("model", False)

    @staticmethod
    def pile(gap, *items):
        body = QWidget()
        box = QVBoxLayout(body)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(gap)
        for item in items:
            small = isinstance(item, Segments)
            box.addWidget(item, 0, Qt.AlignHCenter if small else Qt.Alignment())
            item.show()
        return body

    # --- настройки -------------------------------------------------------------------
    def terms(self, then):
        """Чужая модель со своими условиями: спросить один раз. True — спрашиваем, дальше сделает then."""
        if self.model != "redraw" or redraw.agreed():
            return False
        from .llm.sure import Ask

        def agreed():
            settings = self.box.host.settings
            settings[redraw.AGREED] = True
            store.save_settings(settings)
            then()
        size = "" if redraw.ready() else f" Скачаю {volume(redraw.left())}, один раз."
        Ask(self.window(), "Условия HYPIR", redraw.TERMS + size, yes="Согласен", no="Отмена",
            on_yes=agreed, danger=False, high=294)
        return True

    def set_model(self, key):
        self.model = key
        self.remember("model", key)
        self.reset_results()

    def set_factor(self, factor):
        self.factor = factor
        self.remember("factor", factor)
        self.reset_results()

    def set_format(self, value):
        self.format = value
        self.remember("format", value)
        self.sync()

    def reset_results(self):
        """Настройки сменились: готовое остаётся на диске, но можно делать заново."""
        for item in self.items:
            item["state"], item["out"] = "", ""
        self.probing = False
        if self.items:
            self.pick(self.current)
        self.show_state()

    def sync(self):
        for card in self.cards:
            card.setChecked(card.key == self.model)
            model = upscaler.MODELS[card.key]
            rest = 0 if upscaler.ready(card.key) else upscaler.left(card.key)
            card.mark = ("✓ готова" if upscaler.ready(card.key) else
                         volume(model["size"]) if rest == model["size"] else f"ещё {volume(rest)}")
            card.update()
        waiting = sum(item["state"] != "done" for item in self.items)
        if not self.items:
            words = "Увеличить"
        elif not upscaler.ready(self.model):   # сначала скачается, потом сразу увеличит
            words = f"Скачать · {volume(upscaler.left(self.model))}"
        elif len(self.items) == 1:
            times = "раз" if self.factor > 4 else "раза"
            words = f"В {self.factor} {times}"
        else:
            words = (f"Увеличить ({waiting})" if waiting
                     else f"Заново ({len(self.items)})")
        if not self.work.running:
            self.run_btn.set_state("ready", words)

    def show_state(self):
        super().show_state()
        if not hasattr(self, "whole_btn"):
            return
        self.sync()
        full = bool(self.items)
        self.extra_btn.setEnabled(any(i["out"] for i in self.items))
        self.whole_btn.setVisible(full and self.probing)
        self.whole_btn.raise_()

    def changed(self):
        if hasattr(self, "whole_btn"):
            self.sync()
        self.update()

    # --- просмотр --------------------------------------------------------------------
    def show_item(self, item):
        self.probing = False
        before = qimage(self.read(item["path"]))
        after = None
        if item["out"] and os.path.exists(item["out"]):
            picture = toolwork.load_picture(item["out"],
                                            SHOWN if max(item["size"]) * self.factor > SHOWN else 0)
            after = qimage(picture[0])
        self.view.set_images(before, after)
        if hasattr(self, "whole_btn"):
            self.whole_btn.hide()

    def unveil(self):
        self.view.veiled = False
        self.view.update()

    def start_job(self, job, caption, layers=True):
        super().start_job(job, caption)
        photo = self.view.before
        if layers and photo is not None:
            self.view.set_images(photo)
            self.show_.setGeometry(self.view.rect())
            self.view.veiled = self.show_.start(photo, self.view.target(), middle=lambda: layershow.sketch(photo), top=photo, rows="down",
                                                base=lambda: layershow.blurred(photo))
            self.view.update()

    def on_progress(self, share, caption):
        super().on_progress(share, caption)
        if self.show_.playing:
            self.view.set_sweep(None)       # «Слои» уже показывают работу: сканер поверх не нужен
        self.show_.push(share if caption.startswith("Увелич") else 0.0)

    def pick(self, index):
        if self.show_.playing:          # ушли к другой картинке: досматривать нечего
            self.show_.drop()
            self.unveil()
        super().pick(index)

    def whole(self):
        self.pick(self.current)
        self.show_state()

    def probe_box(self):
        """Кусочек оригинала в центре того, что сейчас на экране."""
        item = self.item()
        wide, high = item["size"]
        x0, y0, x1, y1 = self.view.visible_part() if not self.probing else (0, 0, 1, 1)
        cx, cy = (x0 + x1) / 2 * wide, (y0 + y1) / 2 * high
        side_x, side_y = min(PROBE, wide), min(PROBE, high)
        left = int(max(0, min(wide - side_x, cx - side_x / 2)))
        top = int(max(0, min(high - side_y, cy - side_y / 2)))
        return left, top, left + side_x, top + side_y

    # --- расстановка -----------------------------------------------------------------
    def layout_page(self, area):
        """Та же рамка, что у «Редактора» и «Убрать фон»."""
        self.invite.setGeometry(area)
        if not hasattr(self, "folds"):
            return
        full, many = bool(self.items), len(self.items) > 1
        self.panel = side = photoframe.column(self, TOP)
        stage = photoframe.stage(self, TOP, HEAD_SIDE, many)
        self.view.setGeometry(stage)
        self.strip.setGeometry(stage.x(), stage.bottom() + 6, stage.width(), 64)
        self.strip.setVisible(many)
        cap = self.clear_btn
        cap.move(self.width() - photoframe.RIGHT - cap.width() + 8, TOP + 20 - cap.height() // 2)
        zoom = self.zoom_btns[0]
        zoom.move(stage.right() - zoom.width() - 4, stage.bottom() - zoom.height() - 4)
        zoom.raise_()
        self.whole_btn.setGeometry(stage.x() + 14, stage.bottom() - 54, 170, 40)
        low = side.bottom() + 1 - photoframe.GO
        self.folds.setVisible(full)
        self.folds.setGeometry(side.x(), side.y(), side.width(), low - 10 - side.y())
        if self.work.running:
            self.run_btn.setGeometry(side.x(), low, side.width(), photoframe.GO)
        else:
            self.dock.move(side.x(), low)
            self.run_btn.setGeometry(side.x() + 108, low, side.width() - 108, photoframe.GO)
        self.handle.setVisible(full)
        self.handle.place(TOP)
        self.info()

    def paintEvent(self, _):
        from .toolbox import hub_room
        header(painter(self), self.title, self.status(), TOP, HEAD_SIDE, hub_room(self))

    def info(self):
        """Размер и время: строка в складке «Размер»."""
        item = self.item()
        if not item:
            return
        wide, high = item["size"]
        rate = self.setting("rate_" + self.model, 0)
        when = (f"примерно {duration(rate * passes(item['size'], self.factor, self.model))}"
                if rate else "время подскажу после пробы" if upscaler.ready(self.model)
                else "скачаю один раз и сразу увеличу")
        words = f"{wide}×{high} → {wide * self.factor}×{high * self.factor}\n{when}"
        if words != self.sizes.text():
            self.sizes.setText(words)
            self.sizes.setStyleSheet(f"color: {T['mu']}; font-size: 12px; font-weight: 600;")
            self.folds.items["size"].resettle()

    # --- работа ----------------------------------------------------------------------
    def timed(self, picture, model, factor, progress, cancelled):
        """Увеличить и заодно узнать, сколько на этом компьютере занимает одна плитка."""
        count, clock = passes(picture.size, factor, model), []
        made = upscaler.upscale(picture, model, factor, progress, cancelled, clock)
        spent = clock[0] if clock else 0
        if min(picture.size) >= upscaler.MODELS[model]["tile"]:
            return made, spent / count
        return made, 0

    def probe(self):
        if self.work.running or not self.item():
            return
        if self.terms(self.probe):
            return
        box = self.probe_box()
        path, model, factor = self.item()["path"], self.model, self.factor

        def job(progress, cancelled):
            upscaler.prepare(model, progress, cancelled)
            piece = self.read(path).crop(box)
            progress(0.0, "Пробую на кусочке")
            made, rate = self.timed(piece, model, factor,
                                    lambda s: progress(s, "Пробую на кусочке"), cancelled)
            return ("probe", qimage(piece), qimage(made), model, rate)

        self.start_job(job, "Готовлюсь", False)

    def run(self):
        if self.work.running or not self.items:
            return
        if self.terms(self.run):
            return
        todo = [i for i, item in enumerate(self.items) if item["state"] != "done"] \
            or list(range(len(self.items)))
        model, factor, form = self.model, self.factor, self.format
        items = self.items

        def job(progress, cancelled):
            upscaler.prepare(model, progress, cancelled)
            done, failed, rate = 0, [], 0
            for n, index in enumerate(todo):
                item = items[index]
                if cancelled():
                    raise toolwork.Cancelled()
                item["state"] = "work"
                label = f"Увеличиваю {n + 1} из {len(todo)}" if len(todo) > 1 else "Увеличиваю"
                progress(n / len(todo), label)
                try:
                    picture = self.read(item["path"])
                    made, spent = self.timed(
                        picture, model, factor,
                        lambda s, n=n, label=label: progress((n + s) / len(todo), label), cancelled)
                    rate = spent or rate
                    ext = os.path.splitext(item["path"])[1].lower().lstrip(".")
                    ext = form if form != "same" else \
                        ext if ext in ("jpg", "jpeg", "png", "webp") else "png"
                    target = self.out_path(item["path"], f"×{factor}", ext)
                    save(made, target)
                    item["out"], item["state"] = target, "done"
                    done += 1
                except toolwork.Failed as problem:
                    item["state"] = "fail"
                    failed.append(f"{os.path.basename(item['path'])}: {problem}")
            return ("run", done, failed, model, rate)

        self.start_job(job, "Готовлюсь")

    def finished_job(self, result, error, stopped):
        if error:
            stats.track("tool.fail")
        if not result or result[0] == "run" and not result[1]:
            self.show_.stop()
        if not result:
            return
        if result[0] == "probe":
            _, before, after, model, rate = result
            self.probing = True
            self.view.set_images(before, after)
            self.note = "Проба: двигай шторку. Нравится — жми «Увеличить»"
        else:
            _, done, failed, model, rate = result
            if done:
                stats.track("tool.upscale")
                self.note = f"Готово: {done}" + (f" · не вышло: {len(failed)}" if failed else "")
                if self.show_.state == "run" and self.item()["out"]:
                    self.show_item(self.item())
                    self.show_.finish(flat=self.view.target(), floor=self.view.after)
                else:
                    self.pick(self.current)
            if failed and not done:
                self.note = failed[0]
        if rate:
            self.remember("rate_" + model, round(rate, 3))
