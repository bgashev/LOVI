"""«Растр в вектор»: живой предпросмотр кривыми, чистка нейросетью, SVG и PDF, пачка."""
import os

from PySide6.QtCore import QByteArray, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QPen
from PySide6.QtSvg import QSvgRenderer

from . import stats, toolwork, vectorize
from .compare import qimage
from .neural import upscaler
from .picturebatch import PicturePage
from .studio import text
from .toolbox import Work
from .widgets import T, button, restyle

SMOOTHING = ("Углы", "Чуть", "Ровно", "Плавно")
BACKS = (("keep", "Оставить"), ("flat", "Однотонный"), ("neural", "Нейросетью"))
FORMATS = (("svg", "SVG"), ("pdf", "PDF"), ("both", "Оба"))
COLORS = (0, 2, 3, 4, 5, 6, 8, 10, 12, 16, 24, 32, 48, 64)
THRESHOLDS = (-60, -40, -25, -12, 0, 12, 25, 40, 60)
CLEANER = "art"
SHORT = {"logo": "Логотип", "bw": "Ч/б", "art": "Рисунок"}


def build(picture, options, cache, key, progress, cancelled):
    """PIL-картинка + настройки → (SVG, палитра, чистила ли нейросеть)."""
    preset, colors, threshold, smooth, back, clean = options
    source = picture.convert("RGBA")
    cleaned = None
    if clean and vectorize.worth_cleaning(source.size):
        cleaned = cache.get(("clean", key))
        if cleaned is None:
            upscaler.prepare(CLEANER, progress, cancelled)
            progress(0.0, "Чищу нейросетью")
            cleaned = upscaler.upscale(source, CLEANER, 4,
                                       lambda s: progress(s, "Чищу нейросетью"), cancelled)
            cache[("clean", key)] = cleaned.convert("RGBA")
    mask = None
    if back == "neural":
        problem = toolwork.unsupported()
        if problem:
            raise toolwork.Failed(problem)
        mask = cache.get(("mask", key))
        if mask is None:
            toolwork.fetch_model(lambda s: progress(s, "Качаю нейросеть фона"), cancelled)
            progress(0.5, "Ищу фон")
            mask = cache[("mask", key)] = toolwork.raw_mask(source)
    if cancelled():
        raise toolwork.Cancelled()
    progress(.7, "Рисую кривые")
    work = vectorize.prepared(source, cleaned)
    if back == "flat":
        work = vectorize.drop_backdrop(work)
    elif mask is not None:
        from PIL import ImageChops
        work.putalpha(ImageChops.darker(work.getchannel("A"), mask.resize(work.size)))
    flat, used = vectorize.flatten(work, preset, colors, threshold)
    svg = vectorize.trace(flat, preset, smooth, picture.size)
    return svg, used, cleaned is not None


class VectorPage(PicturePage):
    key, title, empty = "vector", "Растр в вектор", "Картинки"
    invite_text = ("Пиксели в кривые", "Перетащи сюда логотип, подпись или рисунок",
                   "SVG и PDF, которые не мылятся ни на визитке, ни на билборде")

    def __init__(self, box):
        super().__init__(box)
        self.preset = self.setting("preset", "logo")
        self.colors = 0
        self.threshold = 0
        self.smooth = self.setting("smooth", 2)
        self.back = "keep"
        self.format = self.setting("format", "svg")
        self.clean = self.setting("clean", upscaler.ready(CLEANER))
        self.cache, self.made = {}, {}
        self.view.labels = ("РАСТР", "ВЕКТОР")
        self.live = Work(self)
        self.live.finished.connect(self.live_done)
        self.live.progress.connect(self.live_progress)
        self.live_key, self.live_note = None, ""
        self.wait = QTimer(self)
        self.wait.setSingleShot(True)
        self.wait.timeout.connect(self.preview)
        self.presets = [button(SHORT[k], "chip", lambda k=k: self.set("preset", k))
                        for k in vectorize.PRESETS]
        for item, k in zip(self.presets, vectorize.PRESETS):
            item.setToolTip(vectorize.PRESETS[k]["note"])
        self.less = button("−", "chip", lambda: self.step(-1))
        self.more_btn = button("+", "chip", lambda: self.step(1))
        self.smooths = [button(name, "chip", lambda i=i: self.set("smooth", i))
                        for i, name in enumerate(SMOOTHING)]
        self.backs = [button(name, "chip", lambda k=k: self.set("back", k)) for k, name in BACKS]
        self.clean_btn = button("", "chip", lambda: self.set("clean", not self.clean))
        self.formats = [button(name, "chip", lambda k=k: self.set("format", k, False))
                        for k, name in FORMATS]
        self.copy_btn = button("Копировать SVG", "soft", self.copy_svg)
        self.controls_list = [*self.presets, self.less, self.more_btn, *self.smooths, *self.backs,
                              self.clean_btn, *self.formats]
        for item in (*self.controls_list, self.copy_btn):
            item.setParent(self)
        for item in (*self.presets, *self.smooths, *self.backs, *self.formats, self.less,
                     self.more_btn):
            item.setProperty("tight", True)
        self.sync()
        self.show_state()

    # --- настройки -------------------------------------------------------------------
    def options(self):
        return (self.preset, self.colors, self.threshold, self.smooth, self.back, self.clean)

    def set(self, name, value, redraw=True):
        setattr(self, name, value)
        if name in ("preset", "smooth", "format", "clean"):
            self.remember(name, value)
        if redraw:
            for item in self.items:
                item["state"], item["out"] = "", ""
            self.later()
        self.sync()
        self.show_state()

    def step(self, direction):
        if self.preset == "bw":
            i = THRESHOLDS.index(self.threshold) + direction
            self.set("threshold", THRESHOLDS[max(0, min(len(THRESHOLDS) - 1, i))])
        else:
            i = COLORS.index(self.colors) + direction
            self.set("colors", COLORS[max(0, min(len(COLORS) - 1, i))])

    def sync(self):
        groups = ((self.presets, list(vectorize.PRESETS).index(self.preset)),
                  (self.smooths, self.smooth),
                  (self.backs, [k for k, _ in BACKS].index(self.back)),
                  (self.formats, [k for k, _ in FORMATS].index(self.format)))
        for items, on in groups:
            for i, item in enumerate(items):
                restyle(item, "chipon" if i == on else "chip")
                item.setStyleSheet("padding: 0 4px;")
        for item in (self.less, self.more_btn):
            item.setStyleSheet("padding: 0;")
        restyle(self.clean_btn, "chipon" if self.clean else "chip")
        note = "" if upscaler.ready(CLEANER) else " · 18 МБ"
        self.clean_btn.setText(("✓ " if self.clean else "") + "Чистить нейросетью" + note)
        count = len(self.items)
        self.run_btn.setText("Сохранить вектор" if count < 2 else f"Сохранить все ({count})")

    def show_state(self):
        super().show_state()
        if hasattr(self, "copy_btn"):
            self.sync()
            self.copy_btn.setVisible(bool(self.items) and self.current_svg() is not None)
            self.copy_btn.raise_()

    def changed(self):
        self.update()

    # --- живой предпросмотр ----------------------------------------------------------
    def current_svg(self):
        item = self.item()
        if not item:
            return None
        found = self.made.get(item["path"])
        return found if found and found[0] == self.options() else None

    def show_item(self, item):
        before = qimage(self.read(item["path"]))
        found = self.made.get(item["path"])
        self.view.set_images(before, svg=QSvgRenderer(QByteArray(found[1].encode())) if found
                             else None)
        self.later()

    def later(self):
        self.wait.start(180)

    def preview(self):
        item = self.item()
        if not item or self.work.running or self.current_svg():
            return self.show_state()
        if self.live.running:  # настройки сменились на ходу: прежний расчёт не нужен
            self.live.cancel()
            return self.later()
        path, options = item["path"], self.options()
        self.live_key = (path, options)
        self.live_note = "Рисую кривые…"

        def job(progress, cancelled):
            return (path, options, *build(self.read(path), options, self.cache, path,
                                          progress, cancelled))

        self.live.start(job)
        self.update()

    def live_progress(self, share, caption):
        self.live_note = f"{caption} · {share * 100:.0f}%"
        self.update()

    def live_done(self, result, error, stopped):
        self.live_note = ""
        if error:
            self.note = "Не получилось: " + error
        elif result:
            path, options, svg, used, cleaned = result
            self.made[path] = (options, svg, used, cleaned)
            item = self.item()
            if item and item["path"] == path:
                self.note = ""
                self.view.set_images(self.view.before,
                                     svg=QSvgRenderer(QByteArray(svg.encode())), keep=True)
        self.show_state()
        if self.item() and not self.current_svg() and not error and not self.wait.isActive():
            self.later()

    def remove(self, index):
        self.made.pop(self.items[index]["path"], None)
        super().remove(index)

    def clear(self):
        self.live.cancel()
        super().clear()
        self.cache.clear()
        self.made.clear()

    def shutdown(self):
        self.live.cancel()
        if self.live.thread:
            self.live.thread.join(3)

    def copy_svg(self):
        found = self.current_svg()
        if found:
            QGuiApplication.clipboard().setText(found[1])
            self.note = "SVG в буфере: вставляй в Figma, Illustrator или в код"
            self.update()

    # --- расстановка -----------------------------------------------------------------
    def layout_panel(self, area):
        x, y, w = area.x(), area.y(), area.width()
        gap = 4 if area.height() < 430 else 12
        self.titles = []

        def row(title, items):
            nonlocal y
            self.titles.append((y, title))
            y += 18
            wide = (w - 4 * (len(items) - 1)) // len(items)
            for i, item in enumerate(items):
                item.setGeometry(x + i * (wide + 4), y, wide, 44)
            y += 44 + gap

        row("ЧТО НА КАРТИНКЕ", self.presets)
        self.titles.append((y, "ПОРОГ ЧЁРНОГО" if self.preset == "bw" else "ЦВЕТОВ"))
        y += 18
        self.less.setGeometry(x, y, 56, 44)
        self.more_btn.setGeometry(x + w - 56, y, 56, 44)
        self.value_box = QRect(x + 60, y, w - 120, 44)
        y += 44 + gap
        row("КРАЯ", self.smooths)
        row("ФОН", self.backs)
        self.clean_btn.setGeometry(x, y, w, 44)
        y += 44 + gap
        row("ФАЙЛ", self.formats)
        self.info_box = QRect(x, y - gap + 4, w, max(0, area.bottom() - y + gap - 4))
        self.copy_btn.adjustSize()
        self.copy_btn.setGeometry(self.view.x() + 14, self.view.y() + self.view.height() - 56,
                                  self.copy_btn.sizeHint().width(), 44)

    def paint_panel(self, p):
        for y, title in self.titles:
            self.heading_line(p, y, title)
        if self.preset == "bw":
            value = "сам" if not self.threshold else f"{self.threshold:+d}"
        else:
            value = "Авто" if not self.colors else str(self.colors)
        text(p, QRectF(self.value_box), value, 16, None, 900, True)
        found = self.current_svg()
        box = self.info_box
        if self.work.running or box.height() < 16:
            return
        if self.live_note:
            text(p, QRectF(box.x(), box.y(), box.width(), 16), self.live_note, 11, T["ac"], 800)
        elif found:
            _, svg, used, cleaned = found
            line = f"контуров {vectorize.count_paths(svg)} · цветов {len(used)} · " \
                   f"{max(1, len(svg) // 1024)} КБ"
            text(p, QRectF(box.x(), box.y(), box.width(), 16), line, 11, T["mu"], 700)
            if box.height() >= 38:
                shown = used[:16]
                left = box.x() + (box.width() - len(shown) * 17) / 2
                for i, color in enumerate(shown):
                    p.setPen(QPen(QColor(T["line"]), 1))
                    p.setBrush(QColor(color))
                    p.drawEllipse(QRectF(left + i * 17, box.y() + 21, 14, 14))

    # --- сохранение ------------------------------------------------------------------
    def run(self):
        if self.work.running or not self.items:
            return
        if self.live.running:
            self.live.cancel()
        items, options, form = self.items, self.options(), self.format
        made = dict(self.made)

        def job(progress, cancelled):
            done, failed = 0, []
            for n, item in enumerate(items):
                if cancelled():
                    raise toolwork.Cancelled()
                item["state"] = "work"
                label = f"Сохраняю {n + 1} из {len(items)}"
                progress(n / len(items), label)
                try:
                    found = made.get(item["path"])
                    if not found or found[0] != options:
                        svg = build(self.read(item["path"]), options, self.cache, item["path"],
                                    lambda s, _c, n=n: progress((n + s) / len(items), label),
                                    cancelled)[0]
                    else:
                        svg = found[1]
                    outputs = []
                    if form in ("svg", "both"):
                        target = self.out_path(item["path"], "вектор", "svg")
                        with open(target, "w", encoding="utf-8") as file:
                            file.write(svg)
                        outputs.append(target)
                    if form in ("pdf", "both"):
                        target = self.out_path(item["path"], "вектор", "pdf")
                        vectorize.write_pdf(svg, target)
                        outputs.append(target)
                    item["out"], item["state"] = outputs[0], "done"
                    done += 1
                except (toolwork.Failed, OSError) as problem:
                    item["state"] = "fail"
                    failed.append(f"{os.path.basename(item['path'])}: {problem}")
            return done, failed

        self.start_job(job, "Готовлюсь")

    def finished_job(self, result, error, stopped):
        if error:
            stats.track("tool.fail")
        if result:
            done, failed = result
            if done:
                stats.track("tool.vector")
                self.note = f"Сохранено: {done}" + (f" · не вышло: {len(failed)}" if failed else "")
            elif failed:
                self.note = failed[0]
        self.later()
