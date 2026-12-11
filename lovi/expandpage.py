"""«Расширить кадр» в LOVI Фото: тянешь ручки за края фото, нейросеть дорисовывает новое."""
import os

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainterPath, QPen
from PySide6.QtWidgets import QLineEdit, QWidget

from . import fillgen, stats, toolwork
from .compare import qimage
from .cutoutparts import Soft
from . import cutoutparts, upscaleparts, voiceparts
from .shutterpage import ShutterPage
from .toolparts import painter
from .upscale import save
from .upscaleparts import ModelRow
from .voiceparts import Segments, fill
from .widgets import T

# свой значок нейросети на плашке модели (вместо общей «картинки»)
cutoutparts.ICONS.setdefault("x_model", '<rect x="6.5" y="6.5" width="11" height="11" rx="3.5"/>'
                             '<path d="M9.5 3.5v3M14.5 3.5v3M9.5 17.5v3M14.5 17.5v3M3.5 9.5h3M3.5 14.5h3M17.5 9.5h3M17.5 14.5h3"/>'
                             '<path d="M12 9.5l.8 1.7 1.7.8-1.7.8-.8 1.7-.8-1.7-1.7-.8 1.7-.8z"/>')
voiceparts.EXTRA.setdefault("cut:x_model", cutoutparts._sign)
upscaleparts.GLYPHS["flux2k"] = "x_model"
MODEL = "flux2k"          # одна модель на «Расширить» и «Заливку»: лучше всего держит детали, 4 шага
RATIOS = {"1:1": 1.0, "16:9": 16 / 9, "9:16": 9 / 16}
LIMIT = 40_000_000        # столько же, сколько разрешает fillgen.expand
HAND = QRectF(0, 0, 22, 60)


class Frame(QWidget):
    """Фото на холсте, вокруг четыре стеклянные ручки: сколько добавить с каждой стороны."""

    changed = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.before = self.after = None
        self.grow = {"l": 0, "t": 0, "r": 0, "b": 0}
        self.zoomed, self.drag, self.sweep = 1.0, None, None
        self.setMouseTracking(True)

    # --- то же, что умеет шторка, чтобы страница пачки работала без правок ---
    def set_images(self, before, after=None):
        self.before, self.after = before, after
        if before is None:
            self.grow = dict.fromkeys("ltrb", 0)
        self.update()

    def set_sweep(self, share):
        self.sweep = share
        self.update()

    def zoom(self, factor):
        self.zoomed = max(.4, min(3.0, self.zoomed * factor))
        self.update()

    def fit(self):
        self.zoomed = 1.0
        self.update()

    def visible_part(self):
        return 0, 0, 1, 1

    # --- геометрия ---
    def total(self):
        if self.before is None:
            return 0, 0
        return (self.before.width() + self.grow["l"] + self.grow["r"],
                self.before.height() + self.grow["t"] + self.grow["b"])

    def scale(self):
        wide, high = self.total()
        if not wide:
            return 1.0
        return min((self.width() - 150) / wide, (self.height() - 150) / high, 4.0) * self.zoomed

    def places(self):
        """(вся область, фото, ручки по сторонам) в координатах виджета."""
        wide, high = self.total()
        s = self.scale()
        whole = QRectF(0, 0, wide * s, high * s)
        whole.moveCenter(QPointF(self.width() / 2, self.height() / 2))
        photo = QRectF(whole.x() + self.grow["l"] * s, whole.y() + self.grow["t"] * s,
                       self.before.width() * s, self.before.height() * s)
        mid = whole.center()
        hands = {}
        for side, at in (("l", QPointF(whole.left(), mid.y())), ("r", QPointF(whole.right(), mid.y())),
                         ("t", QPointF(mid.x(), whole.top())), ("b", QPointF(mid.x(), whole.bottom()))):
            box = QRectF(HAND) if side in "lr" else QRectF(0, 0, HAND.height(), HAND.width())
            box.moveCenter(at)
            hands[side] = box
        return whole, photo, hands

    def showing_result(self):
        return self.after is not None

    # --- события ---
    def mousePressEvent(self, event):
        if self.before is None:
            return
        if self.showing_result():
            self.after = None          # хочется править рамку дальше: вернуть оригинал
            self.update()
            return self.changed.emit()
        _, _, hands = self.places()
        for side, box in hands.items():
            if box.adjusted(-8, -8, 8, 8).contains(event.position()):
                self.drag = (side, event.position(), self.grow[side])
                return

    def mouseMoveEvent(self, event):
        if self.drag is None or self.before is None:
            if self.before is not None and not self.showing_result():
                _, _, hands = self.places()
                over = next((s for s, b in hands.items() if b.contains(event.position())), "")
                self.setCursor(Qt.SizeHorCursor if over in ("l", "r") else
                               Qt.SizeVerCursor if over else Qt.ArrowCursor)
            return
        side, start, first = self.drag
        delta = (event.position().x() - start.x()) if side in "lr" else (event.position().y() - start.y())
        delta = -delta if side in "lt" else delta
        self.set_side(side, first + delta / self.scale())

    def mouseReleaseEvent(self, _):
        self.drag = None

    def set_side(self, side, value):
        value = int(max(0, min(max(self.before.width(), self.before.height()) * 2, value)))
        old = self.grow[side]
        self.grow[side] = value
        wide, high = self.total()
        if wide * high > LIMIT:
            self.grow[side] = old
        self.update()
        self.changed.emit()

    def sides(self):
        return tuple(self.grow[k] for k in "ltrb")

    def preset(self, ratio):
        """Подогнать рамку под формат: добавляем поровну с двух сторон, где не хватает."""
        if self.before is None:
            return
        wide, high = self.before.width(), self.before.height()
        self.grow = dict.fromkeys("ltrb", 0)
        if not ratio:
            return self.changed.emit()
        if wide / high < ratio:
            extra = int(high * ratio) - wide
            self.grow["l"] = self.grow["r"] = extra // 2
        else:
            extra = int(wide / ratio) - high
            self.grow["t"] = self.grow["b"] = extra // 2
        self.update()
        self.changed.emit()

    # --- рисование ---
    def paintEvent(self, _):
        p = painter(self)
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 22, 22)
        if self.before is None:
            return
        whole, photo, hands = self.places()
        if self.showing_result():
            p.drawImage(whole, self.after)
            return
        p.save()
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(self.rect()), 22, 22)
        p.setClipPath(clip)
        if whole != photo:
            tint = QColor(T["ac"])
            tint.setAlpha(26)
            p.setPen(Qt.NoPen)
            p.setBrush(tint)
            p.drawRect(whole)
            pen = QPen(QColor(T["ac"]), 2, Qt.DashLine)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawRect(whole)
        p.restore()
        p.drawImage(photo, self.before)
        if self.sweep is not None:
            return
        for side, box in hands.items():
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 34))
            p.drawRoundedRect(box.translated(0, 2), 11, 11)       # тень, чтобы ручку видно и на белом
            p.setPen(QPen(QColor(0, 0, 0, 60), 1))
            p.setBrush(QColor(255, 255, 255, 240))
            p.drawRoundedRect(box, 11, 11)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]))
            c = box.center()
            bar = QRectF(0, 0, 3, 22) if side in "lr" else QRectF(0, 0, 22, 3)
            bar.moveCenter(c)
            p.drawRoundedRect(bar, 1.5, 1.5)
        word = "×".join(str(v) for v in self.total())
        p.setPen(QColor(T["mu"]))
        p.setFont(self.font())
        p.drawText(QRectF(16, 12, 200, 20), Qt.AlignLeft | Qt.AlignVCenter, word)


class ExpandPage(ShutterPage):
    key, title, empty = "expand", "LOVI Фото", "Картинки"
    invite_text = ("Расширим кадр", "Перетащи сюда фото",
                   "Нейросеть дорисует то, чего не было в кадре, прямо на этом компьютере")

    def __init__(self, box):
        super().__init__(box)
        self.dress()
        self.sync()
        self.show_state()

    def extra_key(self):
        return ("eye", "Показать готовое", self.show_done)

    def dress(self):
        super().dress()
        old = self.view
        self.view = Frame(self)
        self.view.changed.connect(self.moved)
        old.hide()
        old.deleteLater()
        self.zoom_btns[0].hide()
        self.shape = Segments([("free", "Свободно"), ("1:1", "1:1"), ("16:9", "16:9")], "free", 92, 34)
        self.shape.setParent(self)
        self.shape.changed.connect(lambda k: self.view.preset(RATIOS.get(k)))
        self.words = QLineEdit(self)
        self.words.setPlaceholderText("Как есть: продолжить сцену")
        self.words.setFixedHeight(46)
        self.words.setMaxLength(300)
        self.card = ModelRow(MODEL, "FLUX.2 klein", "4 шага · дорисовывает кадр", self)
        self.card.setChecked(True)
        self.reset_btn = Soft("reset", "Вернуть рамку", self)
        self.reset_btn.clicked.connect(lambda _=False: self.shape.select("free") or self.view.preset(None))
        self.controls_list = [self.shape, self.words, self.card, self.reset_btn]

    def retheme(self):
        self.words.setStyleSheet(
            f"QLineEdit{{background:{fill().name()};border:0;border-radius:23px;padding:0 16px;"
            f"color:{T['fg']};font-size:12px}}")
        self.sync()

    # --- состояние ---
    def moved(self):
        self.sync()
        self.update()

    def sync(self):
        if not hasattr(self, "card"):
            return
        self.retheme_once()
        store = self.store()
        self.card.mark = "✓ готова" if fillgen.choose(store, MODEL) and \
            fillgen.choose(store, MODEL)["key"] == MODEL else "5,3 ГБ"
        self.card.update()
        if self.work.running:
            return
        grown = any(self.view.grow.values())
        self.reset_btn.setVisible(bool(self.items) and grown)
        self.run_btn.set_state("ready", "Расширить" if grown else "Потяни за ручки")
        self.run_btn.setEnabled(grown or self.view.showing_result())

    def retheme_once(self):
        if not self.words.styleSheet():
            self.retheme()

    def store(self):
        from .llm import store as model_store
        return model_store.Store(self.box.host.settings.get("llm_folder") or None)

    def show_state(self):
        super().show_state()
        if hasattr(self, "card"):
            self.zoom_btns[0].hide()
            self.sync()

    def show_item(self, item):
        before = qimage(self.read(item["path"]))
        after = None
        if item["out"] and os.path.exists(item["out"]):
            after = qimage(toolwork.load_picture(item["out"], 0)[0])
        self.view.set_images(before, after)
        self.shape.select("free")

    def changed(self):
        if hasattr(self, "card"):
            self.sync()
        self.update()

    # --- расстановка ---
    def place_controls(self, px, top, pw):
        self.shape_title = top
        self.shape.move(px + (pw - self.shape.width()) // 2, top + 22)
        top += 22 + 34 + 10
        self.words_title = top + 6
        self.words.setGeometry(px, top + 26, pw, 46)
        top += 26 + 46 + 10
        self.model_title = top + 6
        self.card.setGeometry(px, top + 26, pw, 50)
        top += 26 + 50 + 10
        self.reset_btn.setGeometry(px, top + 6, pw, 40)

    def paint_extra(self, p):
        self.heading_line(p, self.shape_title, "ФОРМАТ")
        self.heading_line(p, self.words_title, "ЧТО ДОРИСОВАТЬ")
        self.heading_line(p, self.model_title, "НЕЙРОСЕТЬ")

    # --- работа ---
    def run(self):
        from .llm import media
        item = self.item()
        if self.work.running or not item:
            return
        if self.view.showing_result():
            return
        problem = media.engine_problem()
        if problem:
            self.note = "Здесь не получится: " + problem
            return self.update()
        sides, words, path = self.view.sides(), self.words.text().strip(), item["path"]
        store = self.store()

        def job(progress, cancelled):
            progress(0.0, "Готовлю нейросеть")
            if not fillgen.choose(store, MODEL) or fillgen.choose(store, MODEL)["key"] != MODEL:
                store.download(MODEL, lambda s, *_: progress(s * .3, "Скачиваю модель"), cancelled)
            model = fillgen.choose(store, MODEL)
            if model is None:
                raise toolwork.Failed("модель не скачалась")
            picture = self.read(path)
            made = fillgen.expand(store, model, picture, sides, words,
                                  lambda s, cap="Дорисовываю": progress(.3 + s * .7, cap), cancelled)
            ext = os.path.splitext(path)[1].lower().lstrip(".")
            ext = ext if ext in ("jpg", "jpeg", "png", "webp") else "png"
            target = self.out_path(path, "шире", ext)
            save(made, target)
            return ("run", target)

        self.start_job(job, "Готовлюсь")

    def finished_job(self, result, error, stopped):
        if error:
            stats.track("tool.fail")
        if not result:
            return
        item = self.item()
        if item:
            item["out"], item["state"] = result[1], "done"
            stats.track("tool.expand")
            self.note = "Готово. Нажми на картинку, чтобы править рамку дальше"
            self.pick(self.current)
