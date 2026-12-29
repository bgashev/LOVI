"""«Проявка»: правка фото прямо в разговоре — до и после, ползунки, плёнки, поворот, квадрат.
Считает тот же движок, что и «Фоторедактор»; оригинал не меняется."""
import os

from PySide6.QtCore import QPointF, QRectF, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QGridLayout, QHBoxLayout, QScrollArea, QVBoxLayout, QWidget

from ... import photo, toolwork
from ...widgets import T
from .. import lens
from . import kit

SIDE = 860
SLIDERS = (("ex", "sun", "Свет"), ("co", "contrast", "Контраст"), ("te", "temp", "Тепло"),
           ("sa", "drop", "Цвет"))
PICKS = (0, 1, 2, 3, 4, 5, 6)     # номера фильтров в ленте
GAP = 6
TILE = (kit.WIDE - 32 - GAP * (len(PICKS) - 1)) // len(PICKS)   # вся лента в ширину карточки, без обрезки


def picture(image):
    data = image.tobytes("raw", "RGBA")
    return QImage(data, image.width, image.height, image.width * 4, QImage.Format_RGBA8888).copy()


class Compare(QWidget):
    """До / после с шторкой."""

    def __init__(self):
        super().__init__()
        self.before = self.after = None
        self.split = .5
        self.setFixedSize(kit.WIDE - 32, 268)
        self.setCursor(Qt.SizeHorCursor)

    def mousePressEvent(self, event):
        self.split = max(0.0, min(1.0, event.position().x() / self.width()))
        self.update()

    mouseMoveEvent = mousePressEvent

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        box = QRectF(self.rect())
        clip = QPainterPath()
        clip.addRoundedRect(box, 18, 18)
        p.setClipPath(clip)
        p.fillRect(box, kit.cool())
        if self.after is None:
            p.setPen(QColor(T["mu"]))
            p.setFont(lens.font(12, False))
            p.drawText(box, Qt.AlignCenter, "Проявляю…")
            return
        size = self.after.size().scaled(box.size().toSize(), Qt.KeepAspectRatio)
        target = QRectF((box.width() - size.width()) / 2, (box.height() - size.height()) / 2,
                        size.width(), size.height())
        p.drawImage(target, self.after)
        x = target.left() + target.width() * self.split
        p.save()
        p.setClipRect(QRectF(target.left(), target.top(), x - target.left(), target.height()), Qt.IntersectClip)
        p.drawImage(target, self.before)
        p.restore()
        p.setPen(QPen(QColor("white"), 2))
        p.drawLine(QPointF(x, target.top()), QPointF(x, target.bottom()))
        knob = QRectF(x - 17, target.center().y() - 12, 34, 24)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 225))
        p.drawRoundedRect(knob, 12, 12)
        lens.draw(p, "swap", knob.center(), 14, "#1D1B18", 2)


class Film(QAbstractButton):
    def __init__(self, index, slot):
        super().__init__()
        self.index, self.image = index, None
        self.setText(photo.FILTERS[index][0] if index else "Свой")
        self.setCheckable(True)
        self.setFixedSize(TILE, 66)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(self.text())
        self.clicked.connect(lambda _=False: slot(index))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        box = QRectF(1, 1, self.width() - 2, 46)
        clip = QPainterPath()
        clip.addRoundedRect(box, 11, 11)
        p.save()
        p.setClipPath(clip)
        p.fillRect(box, kit.cool())
        if self.image is not None:
            size = self.image.size().scaled(box.size().toSize(), Qt.KeepAspectRatioByExpanding)
            p.drawImage(QRectF(box.center().x() - size.width() / 2, box.center().y() - size.height() / 2,
                               size.width(), size.height()), self.image)
        p.restore()
        if self.isChecked():
            edge = QColor(T["ac"])
            edge.setAlphaF(.7)
            p.setPen(QPen(edge, 2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(box, 11, 11)
        p.setPen(QColor(T["fg"]))
        p.setFont(lens.font(11, False))
        p.drawText(QRectF(0, 49, self.width(), 16), Qt.AlignCenter,
                   p.fontMetrics().elidedText(self.text(), Qt.ElideRight, self.width() - 2))


class DevelopCard(kit.Card):
    def __init__(self, made, page, fresh):
        super().__init__("image", "Проявка")
        self.made, self.page = made, page
        files = [f for f in made.get("files", []) if os.path.isfile(f)]
        self.path = files[0] if files else ""
        self.look = {**photo.neutral(), **made.get("look", {})}
        self.look["crop"] = tuple(self.look["crop"])
        self.start = dict(self.look)
        self.source = self.thumb = None
        self.busy = self.again = False
        self.square_key = kit.Glyph("crop", "Квадрат / как есть", self.square)
        self.turn_key = kit.Glyph("rotate", "Повернуть", self.turn)
        self.reset_key = kit.Glyph("undo", "Сбросить", self.reset)
        self.actions(self.square_key, self.turn_key, self.reset_key)
        self.compare = Compare()
        self.body.addWidget(self.compare)
        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(2)
        self.sliders, self.values = {}, {}
        for number, (key, icon, name) in enumerate(SLIDERS):
            cell = QVBoxLayout()
            cell.setSpacing(0)
            line = QHBoxLayout()
            mark = kit.Glyph(icon, name, None, 20)
            label = kit.Elide(name, 11, muted=True)
            value = kit.Elide("0", 11)
            value.setFixedWidth(30)
            for item in (mark, label):
                line.addWidget(item)
            line.addWidget(value)
            cell.addLayout(line)
            slider = kit.Slide(-100, 100, int(self.look[key]), name)
            slider.moved.connect(lambda v, k=key: self.change(**{k: v}))
            cell.addWidget(slider)
            grid.addLayout(cell, number // 2, number % 2)
            self.sliders[key], self.values[key] = slider, value
        self.body.addLayout(grid)
        holder = QWidget()
        holder.setStyleSheet("background: transparent;")
        line = QHBoxLayout(holder)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(GAP)
        self.films = []
        for index in PICKS:
            film = Film(index, lambda i: self.change(filter=i))
            line.addWidget(film)
            self.films.append(film)
        strip = QScrollArea()
        strip.setFrameShape(QScrollArea.NoFrame)
        strip.setStyleSheet("background: transparent;")
        strip.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        strip.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        strip.setWidget(holder)
        strip.setFixedHeight(68)
        strip.wheelEvent = lambda e: strip.horizontalScrollBar().setValue(
            strip.horizontalScrollBar().value() - (e.angleDelta().y() or e.angleDelta().x()))
        self.body.addWidget(strip)
        self.auto_key = lens.Capsule("Авто", self.auto, "bare", "auto")
        self.editor_key = lens.Capsule("В фоторедактор", self.editor, "bare", "open")
        self.save_key = lens.Capsule("Сохранить копию", self.save, "ink", "check")
        self.row(kit.Group(self.auto_key, self.editor_key), None, self.save_key)
        self.note = kit.Elide("", 11, muted=True)
        self.note.hide()
        self.body.addWidget(self.note)
        self.saved = kit.Saved(self.reveal)
        self.body.addWidget(self.saved)
        self.marks()
        if not self.path:
            return self.gone()
        self.title.put(os.path.basename(self.path))
        self.sub.put("Оригинал не меняется: сохраняю копию")
        kit.background(self, self.load, self.loaded)

    def gone(self):
        self.title.put("Фото больше нет")
        self.sub.put("файл переместили или удалили")
        for key in (self.save_key, self.auto_key, self.editor_key):
            key.setEnabled(False)

    def load(self, cancelled):
        source = toolwork.load_picture(self.path, SIDE)[0]
        small = source.copy()
        small.thumbnail((132, 132))
        thumbs = [picture(photo.apply(small, {**photo.neutral(), "filter": i}, cancelled)) for i in PICKS]
        return source, thumbs

    def kept(self):
        """Сохранённая копия, если с тех пор ничего не крутили и файл на месте."""
        was = self.made.get("saved") or {}
        file = was.get("file", "")
        return file if was.get("what") == self.what() and os.path.isfile(file) else ""

    def what(self):
        return {k: list(v) if isinstance(v, tuple) else v for k, v in self.look.items()}

    def show_saved(self, fresh=True):
        file = self.kept()
        folder = os.path.basename(os.path.dirname(file))
        self.note.hide()
        self.saved.tell("Готово, сохранено", f"{os.path.basename(file)} · папка «{folder}»", fresh=fresh)
        self.key("Сохранено", "done")

    def follow_saved(self):
        if not hasattr(self, "saved") or not self.path:
            return
        if self.kept():
            self.show_saved(fresh=False)
        elif self.save_key.kind == "done":
            self.saved.hide()
            self.key("Сохранить копию", "ink")

    def key(self, text, kind):
        self.save_key.kind = kind
        self.save_key.setText(text)
        self.save_key.update()

    def reveal(self):
        file = (self.made.get("saved") or {}).get("file", "")
        QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(file)))

    def loaded(self, result, error):
        if not result:
            return self.tell(error or "не открылась картинка")
        self.source, thumbs = result
        for film, image in zip(self.films, thumbs):
            film.image = image
            film.update()
        self.render_()

    def marks(self):
        for key, slider in self.sliders.items():
            slider.set(int(self.look[key]))
            self.values[key].put(f"{int(self.look[key]):+d}" if self.look[key] else "0")
        for film in self.films:
            film.setChecked(film.index == self.look["filter"])
            film.update()
        self.square_key.set(on=self.look["ratio"] == "1:1")
        self.follow_saved()

    def change(self, **values):
        self.look.update(values)
        self.made["look"] = {k: v for k, v in self.look.items() if v != photo.neutral().get(k)}
        self.marks()
        self.render_()

    def square(self):
        if self.source is None:
            return
        if self.look["ratio"] == "1:1":
            self.change(ratio="free", crop=photo.FULL)
        else:
            turned = self.look["turn"] % 2
            wide, high = self.source.size[::-1] if turned else self.source.size
            self.change(ratio="1:1", crop=photo.fit("1:1", wide, high))

    def turn(self):
        self.change(**photo.turned(self.look))

    def reset(self):
        self.look = photo.neutral()
        self.change()

    def auto(self):
        if self.source is None:
            return
        import numpy as np
        small = self.source.copy()
        small.thumbnail((200, 200))
        luma = np.asarray(small.convert("L"), np.float32) / 255
        mean, spread = float(luma.mean()), float(luma.std())
        clip = lambda v: int(max(-40, min(40, v)))
        self.change(ex=clip((.48 - mean) * 90), co=clip((.24 - spread) * 160), sa=10)

    def render_(self):
        """Пересчёт в фоне; пока считаем, новые движения копятся в один следующий."""
        if self.source is None:
            return
        if self.busy:
            self.again = True
            return
        self.busy = True
        look, source = dict(self.look), self.source

        def job(cancelled):
            after = photo.render(source, look, cancelled)
            before = photo.frame(source, look)
            return picture(before), picture(after)

        def done(result, error):
            self.busy = False
            if result:
                self.compare.before, self.compare.after = result
                self.compare.update()
            if self.again:
                self.again = False
                self.render_()

        kit.background(self, job, done)

    def tell(self, line):
        self.note.put(line)
        self.note.show()
        self.updateGeometry()

    def save(self):
        if not photo.changed(self.look):
            return self.tell("Пока нечего сохранять: фото как было")
        if self.kept():                     # то же самое ещё раз: не плодим копии
            return self.saved.flash()
        self.save_key.setEnabled(False)
        self.saved.hide()
        self.note.hide()
        self.key("Сохраняю…", "ink")
        look, path, folder, what = dict(self.look), self.path, self.page.out_folder(), self.what()

        def done(target, error):
            self.save_key.setEnabled(True)
            if not target:
                self.key("Сохранить копию", "ink")
                return self.saved.tell("Не сохранилось", error, bad=True)
            self.made["saved"] = {"what": what, "file": target}
            getattr(self.page, "save_chats", lambda: None)()
            if self.kept():
                self.show_saved()
            else:
                self.key("Сохранить копию", "ink")
                self.saved.tell("Готово, сохранено", os.path.basename(target))

        kit.background(self, lambda cancelled: photo.save(path, folder, look, cancelled), done)

    def editor(self):
        host = self.page.box.host
        host.open_target("photo")
        page = getattr(host.tools, "page", None)
        if page is not None and hasattr(page, "add"):
            page.add([self.path])
