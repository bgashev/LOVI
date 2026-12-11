"""«Увеличить изображение»: открытые нейросети (быстрые и тяжёлые), проба на кусочке и пакет."""
import os
import time

from PySide6.QtCore import QRect, Qt

from . import stats, toolwork
from .compare import qimage
from .neural import upscaler
from .picturebatch import PicturePage
from .upscaleparts import (PANEL, Empty, ModelRow, Shutter, clear_capsule, zoom_capsule)
from .cutoutparts import Choice, Go, Soft
from .studio import SIDE, TOP
from .toolparts import painter
from .voiceparts import Segments, flat, header, place_header
from .widgets import T

GROUPS = (("base", "Обычные"), ("max", "Максимум"))
FORMATS = (("same", "Как был"), ("png", "PNG"), ("jpg", "JPG"))
PROBE = 256     # сторона пробного кусочка, пикселей оригинала
SHOWN = 6000    # длинная сторона готового, с которой его ещё показываем целиком


def megabytes(size):
    return f"{size / 1048576:.0f} МБ"


def duration(seconds):
    if seconds < 90:
        return f"{max(1, round(seconds))} с"
    return f"{seconds / 60:.0f} мин" if seconds < 5400 else f"{seconds / 3600:.1f} ч"


def tile_count(size, tile):
    wide, high = size
    return len(upscaler.tiles(wide, min(tile, wide))) * len(upscaler.tiles(high, min(tile, high)))


def passes(size, factor, model):
    """Сколько плиток всего: у ×8 два прохода."""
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


class UpscalePage(PicturePage):
    key, title, empty = "upscale", "Увеличить изображение", "Картинки"
    invite_text = ("Увеличим изображение", "Перетащи сюда фото, рисунки или логотипы",
                   "×2 или ×4 нейросетью, прямо на этом компьютере")

    def __init__(self, box):
        super().__init__(box)
        self.model = self.setting("model", "photo")
        self.factor = self.setting("factor", 2)
        if self.factor not in upscaler.FACTORS:
            self.factor = 2
        self.format = self.setting("format", "same")
        self.probing = False
        if self.model not in upscaler.MODELS:
            self.model = "photo"
        self.group = upscaler.MODELS[self.model].get("group", "base")
        self.dress()
        self.sync()
        self.show_state()

    def dress(self):
        """Заменить общие виджеты пачки на детали эталона."""
        for old in (self.invite, self.view, self.run_btn, self.folder_btn, self.open_btn,
                    self.clear_btn, *self.zoom_btns):
            old.hide()
            old.deleteLater()
        self.actions.remove(self.clear_btn)
        self.invite = Empty("Брось сюда картинки", self)
        self.invite.clicked.connect(lambda _=False: self.browse())
        self.view = Shutter(self, ("БЫЛО", "СТАНЕТ"))
        self.clear_btn = clear_capsule(self, self.browse, self.clear)
        self.run_btn = Go()
        self.run_btn.setParent(self)
        self.run_btn.clicked.connect(lambda _=False: self.press())
        self.folder_btn = Soft("folder", "", self)
        self.folder_btn.clicked.connect(lambda _=False: self.choose_folder())
        self.open_btn = Soft("eye", "Показать", self)
        self.open_btn.clicked.connect(lambda _=False: self.show_done())
        self.zoom_btns = [zoom_capsule(self, self.view)]
        self.groups = Choice([("base", "spark", "Обычные"), ("max", "wand", "Максимум")],
                             self.group, 118, 244)
        self.groups.setParent(self)
        self.groups.changed.connect(self.set_group)
        self.cards = [ModelRow(key, m["title"], m["note"], self) for key, m in upscaler.MODELS.items()]
        for card in self.cards:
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
        self.controls_list = [self.groups, *self.cards, self.factors, self.formats, self.probe_btn]

    def press(self):
        self.work.cancel() if self.work.running else self.run()

    # --- настройки -------------------------------------------------------------------
    def set_model(self, key):
        self.model = key
        self.remember("model", key)
        self.reset_results()

    def set_group(self, group):
        """Переключить набор нейросетей; выбранной становится первая из набора."""
        if group != self.group:
            self.group = group
            self.set_model(next(k for k, m in upscaler.MODELS.items()
                                if m.get("group", "base") == group))
        self.arrange()
        self.sync()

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
            card.mark = "✓ готова" if upscaler.ready(card.key) else megabytes(model["size"])
            card.update()
        waiting = sum(item["state"] != "done" for item in self.items)
        if not self.items:
            words = "Увеличить"
        elif len(self.items) == 1:
            times = "раз" if self.factor > 4 else "раза"
            words = f"Увеличить в {self.factor} {times}"
        else:
            words = (f"Увеличить все ({waiting})" if waiting
                     else f"Увеличить заново ({len(self.items)})")
        if not self.work.running:
            self.run_btn.set_state("ready", words)

    def show_state(self):
        super().show_state()
        if not hasattr(self, "whole_btn"):
            return
        self.sync()
        full, busy = bool(self.items), self.work.running
        self.stop_btn.hide()                      # отмена — на главной кнопке
        if not busy:
            self.view.set_sweep(None)
        self.run_btn.setVisible(full)
        self.folder_btn.setVisible(full)
        self.folder_btn.setEnabled(not busy)
        self.open_btn.setVisible(full and not busy and any(i["out"] for i in self.items))
        self.arrange()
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
    def arrange(self):
        super().arrange()
        place_header(self, TOP, SIDE)
        cap = getattr(self, "clear_btn", None)
        if cap is not None:
            cap.move(self.nav_btn.x() - cap.width() - 4, TOP + 20 - cap.height() // 2)

    def layout_page(self, area):
        self.invite.setGeometry(area)
        if not hasattr(self, "whole_btn"):
            return
        x, y, w, h = area.x(), area.y(), area.width(), area.height()
        self.panel = QRect(x + w - PANEL, y, PANEL, h)
        left = w - PANEL - 14
        self.view.setGeometry(x, y, left, h - 76)
        self.strip.setGeometry(x, y + h - 64, max(160, left - 216), 64)
        zoom = self.zoom_btns[0]
        zoom.move(x + left - zoom.width() - 4, y + h - 76 - zoom.height() - 4)
        zoom.raise_()
        self.whole_btn.setGeometry(x + 14, y + h - 76 - 54, 170, 40)
        px, pw = self.panel.x() + 14, PANEL - 28
        top = y + 14
        self.groups.move(px + (pw - self.groups.width()) // 2, top)
        top += 44
        for card in self.cards:
            own = upscaler.MODELS[card.key].get("group", "base") == self.group
            card.setVisible(own and bool(self.items))
            if own:
                card.setGeometry(px, top, pw, 50)
                top += 54
        self.factor_title = top + 6
        self.factors.move(px + (pw - self.factors.width()) // 2, top + 24)
        top += 24 + 34
        self.format_title = top + 8
        self.formats.move(px + (pw - self.formats.width()) // 2, top + 26)
        top += 26 + 34
        self.probe_btn.setGeometry(px, top + 12, pw, 40)
        bottom = self.panel.bottom() - 13
        self.run_btn.setGeometry(px, bottom - 52, pw, 52)
        shown = not self.open_btn.isHidden()
        half = (pw - 8) // 2
        self.folder_btn.setText(self.folder_label(True))
        self.folder_btn.setGeometry(px, bottom - 102, half if shown else pw, 40)
        self.open_btn.setGeometry(px + half + 8, bottom - 102, half, 40)

    def paintEvent(self, _):
        p = painter(self)
        header(p, self.title, self.status(), TOP, SIDE)
        if not self.items:
            return
        flat(p, self.panel, 26)
        self.heading_line(p, self.factor_title, "ВО СКОЛЬКО РАЗ")
        self.heading_line(p, self.format_title, "СОХРАНИТЬ КАК")
        self.paint_info(p)

    def paint_info(self, p):
        """Размер и время — справа под фото, на уровне ленты."""
        from .studio import text
        item = self.item()
        wide, high = item["size"]
        rate = self.setting("rate_" + self.model, 0)
        when = (f"примерно {duration(rate * passes(item['size'], self.factor, self.model))}"
                if rate else "время подскажу после пробы")
        right = self.panel.x() - 18
        base = self.strip.y() + 14
        for i, line in enumerate((f"{wide}×{high} → {wide * self.factor}×{high * self.factor}", when)):
            text(p, QRect(right - 200, base + i * 20, 200, 18), line, 11 if i else 13,
                 T["mu"] if i else T["fg"], 500 if i else 700, align=Qt.AlignRight | Qt.AlignVCenter)

    def on_progress(self, share, caption):
        super().on_progress(share, caption)
        self.run_btn.set_state("run", f"{caption} · {share * 100:.0f}%", share)
        self.run_btn.caption = f"{caption} · {share * 100:.0f}%"
        self.view.set_sweep(share)

    # --- работа ----------------------------------------------------------------------
    def timed(self, picture, model, factor, progress, cancelled):
        """Увеличить и заодно узнать, сколько на этом компьютере занимает одна плитка."""
        upscaler.session(model)
        count = passes(picture.size, factor, model)
        started = time.monotonic()
        made = upscaler.upscale(picture, model, factor, progress, cancelled)
        spent = time.monotonic() - started
        if min(picture.size) >= upscaler.MODELS[model]["tile"]:
            return made, spent / count
        return made, 0

    def probe(self):
        if self.work.running or not self.item():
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

        self.start_job(job, "Готовлюсь")
        self.run_btn.set_state("run", "Готовлюсь", 0.0)

    def run(self):
        if self.work.running or not self.items:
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
        self.run_btn.set_state("run", "Готовлюсь", 0.0)

    def finished_job(self, result, error, stopped):
        if error:
            stats.track("tool.fail")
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
                self.pick(self.current)
            if failed and not done:
                self.note = failed[0]
        if rate:
            self.remember("rate_" + model, round(rate, 3))
