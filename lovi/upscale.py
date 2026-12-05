"""«Увеличить изображение»: открытые нейросети (быстрые и тяжёлые), проба на кусочке и пакет."""
import os
import time

from PySide6.QtCore import QRect, Qt

from . import stats, toolwork
from .compare import Choice, qimage
from .screenrec.tiles import Tile
from .neural import upscaler
from .picturebatch import PicturePage
from .widgets import T, button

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
        self.cards = [Choice(self, key, m["title"], m["note"], self.set_model)
                      for key, m in upscaler.MODELS.items()]
        if self.model not in upscaler.MODELS:
            self.model = "photo"
        self.group = upscaler.MODELS[self.model].get("group", "base")
        self.groups = [Tile("seg", name, lambda k=k: self.set_group(k)) for k, name in GROUPS]
        self.factors = [Tile("seg", f"×{n}", lambda n=n: self.set_factor(n))
                        for n in upscaler.FACTORS]
        self.formats = [Tile("seg", name, lambda k=k: self.set_format(k)) for k, name in FORMATS]
        self.probe_btn = Tile("act", "Проба на кусочке", self.probe, "probe")
        self.tracks = []
        self.whole_btn = button("← Вся картинка", "soft", self.whole)
        for item in (*self.groups, *self.factors, *self.formats, self.probe_btn, self.whole_btn):
            item.setParent(self)
        self.whole_btn.hide()
        self.controls_list = [*self.groups, *self.cards, *self.factors, *self.formats, self.probe_btn]
        self.marks = {}
        self.sync()
        self.show_state()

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
        for item, (k, _) in zip(self.groups, GROUPS):
            item.set_on(k == self.group)
        for item, n in zip(self.factors, upscaler.FACTORS):
            item.set_on(n == self.factor)
        for item, (k, _) in zip(self.formats, FORMATS):
            item.set_on(k == self.format)
        waiting = sum(item["state"] != "done" for item in self.items)
        if not self.items:
            self.run_btn.setText("Увеличить")
        elif len(self.items) == 1:
            times = "раз" if self.factor > 4 else "раза"
            self.run_btn.setText(f"Увеличить в {self.factor} {times}")
        else:
            self.run_btn.setText(f"Увеличить все ({waiting})" if waiting
                                 else f"Увеличить заново ({len(self.items)})")

    def show_state(self):
        super().show_state()
        if not hasattr(self, "whole_btn"):
            return
        self.sync()
        self.whole_btn.setVisible(bool(self.items) and self.probing)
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
    def layout_panel(self, area):
        x, y, w = area.x(), area.y(), area.width()
        tight = area.height() < 490
        gap = 3 if tight else 6
        shown = sum(m.get("group", "base") == self.group for m in upscaler.MODELS.values())
        # карточки ужимаются так, чтобы всё влезло над кнопками при любом их числе
        high = max(30, min(36 if tight else 54, (area.height() - (232 if tight else 262)) // shown
                           - gap))
        self.tracks = []

        def segments(items):
            nonlocal y
            self.tracks.append(QRect(x, y, w, 38))
            wide = (w - 6) // len(items)
            for i, item in enumerate(items):
                item.setGeometry(x + 3 + i * wide, y + 3, wide, 32)
            y += 38

        self.model_title = y
        y += 20
        if not self.groups[0].isHidden():
            segments(self.groups)
            y += gap + 2
        for card in self.cards:
            own = upscaler.MODELS[card.key].get("group", "base") == self.group
            card.setVisible(own and not self.groups[0].isHidden())
            if not own:
                continue
            card.setGeometry(x, y, w, high)
            y += high + gap
        y += 3 if tight else 10
        self.factor_title = y
        y += 20
        segments(self.factors)
        y += 5 if tight else 12
        self.format_title = y
        y += 20
        segments(self.formats)
        y += 6 if tight else 14
        self.probe_btn.setGeometry(x, y, w, 40 if tight else 44)
        self.info_top = y + 52
        self.info_room = area.bottom() - self.info_top
        self.whole_btn.adjustSize()
        self.whole_btn.setGeometry(self.view.x() + 14, self.view.y() + self.view.height() - 58,
                                   self.whole_btn.sizeHint().width(), 44)

    def paint_panel(self, p):
        self.heading_line(p, self.model_title, "НЕЙРОСЕТЬ")
        self.heading_line(p, self.factor_title, "ВО СКОЛЬКО РАЗ")
        self.heading_line(p, self.format_title, "СОХРАНИТЬ КАК")
        p.setPen(Qt.NoPen)
        p.setBrush(self.palette_color("bg"))
        for track in self.tracks:
            p.drawRoundedRect(track, track.height() / 2, track.height() / 2)
        item = self.item()
        if not item or self.work.running or self.info_room < 18:
            return
        from .studio import text
        wide, high = item["size"]
        lines = [f"{wide}×{high}  →  {wide * self.factor}×{high * self.factor}"]
        rate = self.setting("rate_" + self.model, 0)
        if rate:
            count = passes(item["size"], self.factor, self.model)
            lines.append(f"примерно {duration(rate * count)}")
        else:
            lines.append("время подскажу после пробы")
        lines.append(upscaler.MODELS[self.model]["credit"])
        for i, line in enumerate(lines):
            if (i + 1) * 17 <= self.info_room:
                text(p, QRect(self.panel.x() + 16, self.info_top + i * 17, self.panel.width() - 32,
                              16), line, 11 if i else 12, T["mu"] if i else T["fg"],
                     800 if not i else 500, align=Qt.AlignHCenter | Qt.AlignVCenter)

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
