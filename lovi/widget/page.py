"""Widget: галерея готовых виджетов и мастерская своих."""
import base64
import time
import uuid

from PySide6.QtCore import QBuffer, QByteArray, QEasingCurve, QIODevice, QPoint, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QImage, QLinearGradient, QPainterPath, QPen
from PySide6.QtWidgets import QLineEdit, QPlainTextEdit, QWidget

from .. import voiceparts
from ..hotkey import art
from ..hotkey.board import blend
from ..hotkey.panel import LEFT, Flat, Flip, scroller
from ..pace import tune
from ..studio import TOP, FullPage, menu, text
from ..toolparts import painter
from ..voiceparts import cool, header, place_header
from ..widgets import T, animate, reduced_motion
from . import ask, shelf
from ..pet import signs  # noqa: F401  значки вкладок и стилей
from .desk import plate, shared
from .kinds import KINDS, Look
from .styles import inks

SIDE, GAP = 22, 14


def scene(p, box, paper=None, radius=20):
    """Кусочек «рабочего стола» под примером: обои человека, а без них спокойный закат."""
    path = QPainterPath()
    path.addRoundedRect(box, radius, radius)
    p.save()
    p.setClipPath(path, Qt.IntersectClip)
    if paper is not None:
        k = max(box.width() / paper.width(), box.height() / paper.height())
        w, h = box.width() / k, box.height() / k
        p.drawImage(box, paper, QRectF((paper.width() - w) / 2, (paper.height() - h) / 2, w, h))
    else:
        dark = QColor(T["bg"]).lightness() < 128
        fill = QLinearGradient(box.topLeft(), box.bottomRight())
        for at, colour in zip((0, .55, 1), ("#5B4152", "#84604F", "#33283A") if dark else ("#E7CDBB", "#D9B7A6", "#B9A3B8")):
            fill.setColorAt(at, QColor(colour))
        p.fillRect(box, fill)
    p.restore()


class Gallery(QWidget):
    """Карточки: живой пример в выбранном виде, название, размеры и «поставить»."""
    put = Signal(str, str)
    put_mine = Signal(str)
    forget = Signal(str)
    HIGH, STAGE = 262, 196

    def __init__(self, page):
        super().__init__(page)
        self.page, self.hot, self.pick, self.demos = page, None, {}, {k: kind(page.box.host, {}, True) for k, kind in KINDS.items()}
        self.shots, self.flash, self.phase = {}, {}, 0.0
        self.alive = QTimer(self)            # карточка под мышью живёт, остальные стоят
        tune(self.alive)
        self.alive.timeout.connect(self.live)
        self.setMouseTracking(True)
        self.setAccessibleName("Галерея виджетов")

    def items(self):
        return [("mine", m) for m in self.page.desk.state["mine"]] + [("kind", KINDS[k]) for k in KINDS]

    def columns(self):
        return max(2, min(4, self.width() // 300))

    def fit(self):
        n, c = len(self.items()), self.columns()
        self.setFixedHeight(-(-n // c) * (self.HIGH + GAP) + 6)
        self.update()

    def resizeEvent(self, _):
        self.fit()

    def cell(self, n):
        c = self.columns()
        w = (self.width() - (c - 1) * GAP) / c
        return QRectF(n % c * (w + GAP), n // c * (self.HIGH + GAP), w, self.HIGH)

    def size_of(self, item):
        sort, one = item
        return one["s"] if sort == "mine" else self.pick.get(one.key, one.sizes[0] if one.key in ("clock", "mic") else one.sizes[-1] if one.key == "pcs" else one.sizes[0])

    def zones(self, n, item):
        """Размеры и кнопка «поставить» внутри карточки."""
        box, (sort, one) = self.cell(n), item
        out, x = {"add": QRectF(box.right() - 52, box.bottom() - 52, 38, 38)}, box.right() - 60
        if sort == "mine":
            out["gone"] = QRectF(box.right() - 40, box.top() + 14, 26, 26)
            return out
        for size in reversed(one.sizes) if len(one.sizes) > 1 else ():
            w = 62 if size == "T" else 34
            x -= w
            out["s:" + size] = QRectF(x, box.bottom() - 48, w, 30)
            x -= 4
        return out

    def hit(self, at):
        for n, item in enumerate(self.items()):
            if self.cell(n).contains(at):
                return n, next((k for k, b in self.zones(n, item).items() if b.contains(at)), "")
        return None

    def mouseMoveEvent(self, event):
        hot = self.hit(event.position())
        if hot != self.hot:
            if not hot or not self.hot or hot[0] != self.hot[0]:
                self.phase = 0.0
            self.hot = hot
            if hot and not reduced_motion():
                self.alive.start()
            self.setCursor(Qt.PointingHandCursor if hot else Qt.ArrowCursor)
            self.setToolTip({"add": "Поставить на стол", "gone": "Удалить из своих"}.get(hot[1], "") if hot else "")
            self.update()

    def leaveEvent(self, _):
        self.hot = None
        self.alive.stop()
        self.update()

    def live(self):
        if not self.hot or not self.isVisible():
            return self.alive.stop()
        self.phase += self.alive.interval() / 1000
        self.update(self.cell(self.hot[0]).toAlignedRect())

    def mouseReleaseEvent(self, event):
        found = self.hit(event.position())
        if not found or event.button() != Qt.LeftButton:
            return
        n, key = found
        sort, one = self.items()[n]
        if key.startswith("s:"):
            self.pick[one.key] = key[2:]
            return self.update()
        if key == "gone":
            return self.forget.emit(one["id"])
        self.put_mine.emit(one["id"]) if sort == "mine" else self.put.emit(one.key, self.size_of((sort, one)))

    def lit(self, name):
        """Поставили: кнопка на миг становится галочкой."""
        self.flash[name] = time.monotonic() + 1.4
        self.update()
        QTimer.singleShot(1450, self, self.update)

    def paintEvent(self, event):
        p = painter(self)
        look_name, paper, tones = self.page.desk.state["look"], self.page.paper(), self.page.desk.tones()
        for n, item in enumerate(self.items()):
            box = self.cell(n)
            if not box.intersects(QRectF(event.rect())):
                continue
            (sort, one), size = item, self.size_of(item)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["card"]))
            p.drawRoundedRect(box, 26, 26)
            stage = QRectF(box.left() + 8, box.top() + 8, box.width() - 16, self.STAGE)
            scene(p, stage, paper)
            w, h = shelf.SIZES[size]
            k = min(1.0, (stage.width() - 28) / w, (stage.height() - 24) / h)
            on = self.hot and self.hot[0] == n
            look = Look(look_name, sort == "kind" and one.hero, self.page.desk.state["style"], tones)
            p.save()
            p.translate(stage.center().x() - w * k / 2, stage.center().y() - h * k / 2 - (2 if on else 0))
            p.scale(k, k)
            inner = QRectF(0, 0, w, h)
            if paper is not None:
                s = max(stage.width() / paper.width(), stage.height() / paper.height())
                spot = QRectF(paper.width() / 2 - w * k / s / 2, paper.height() / 2 - h * k / s / 2, w * k / s, h * k / s)
            plate(p, inner, look, paper, spot if paper is not None else None)
            if sort == "mine":
                shot = self.shot(one)
                if shot is not None:
                    path = QPainterPath()
                    path.addRoundedRect(inner, 28, 28)
                    p.setClipPath(path, Qt.IntersectClip)
                    p.drawImage(inner, shot)
            else:
                demo = self.demos[one.key]
                demo.spots, demo.hot, demo.phase = {}, "", self.phase if on else 0.0
                demo.paint(p, inner, size, look)
                for name, place, hint, many in demo.fields(inner, size, look.style):
                    if not many:
                        text(p, place.adjusted(12, 0, -8, 0), hint, 14, (inks(look.style, one.key) or ("", look.mu))[1], 600, align=LEFT, elide=True)
            p.restore()
            zones = self.zones(n, item)
            room = min(b.left() for key, b in zones.items() if key != "gone") - box.left() - 28
            name, note = (one["name"] or "Свой виджет", f"твой, {shelf.NAMES[size]}") if sort == "mine" else (one.name, one.note)
            text(p, QRectF(box.left() + 20, box.bottom() - 51, room, 20), name, 14, T["fg"], 700, align=LEFT, elide=True)
            text(p, QRectF(box.left() + 20, box.bottom() - 32, room, 18), note, 12, T["mu"], 500, align=LEFT, elide=True)
            key_id = one["id"] if sort == "mine" else one.key
            for key, zone in zones.items():
                hot = self.hot == (n, key)
                p.setPen(Qt.NoPen)
                if key == "add":
                    done = self.flash.get(key_id, 0) > time.monotonic()
                    p.setBrush(blend(T["ac"], T["fg"], .12 if hot else 0) if on or done else cool())
                    p.drawEllipse(zone)
                    art.sign(p, "ok" if done else "plus", zone.adjusted(10, 10, -10, -10), "#FFFFFF" if on or done else T["fg"])
                elif key == "gone":
                    if on:
                        p.setBrush(QColor(20, 18, 17, 230 if hot else 170))
                        p.drawEllipse(zone)
                        art.sign(p, "x", zone.adjusted(7, 7, -7, -7), "#FFFFFF")
                else:
                    chosen = key[2:] == size
                    p.setBrush(blend(cool(), T["fg"], .1) if chosen else blend(T["card"], T["fg"], .05 if hot else 0))
                    p.drawRoundedRect(zone, 15, 15)
                    text(p, zone, shelf.NAMES[key[2:]], 11.5, T["fg"] if chosen else T["mu"], 700)

    def shot(self, one):
        if one["id"] not in self.shots:
            image = QImage.fromData(base64.b64decode(one["shot"])) if one["shot"] else QImage()
            self.shots[one["id"]] = None if image.isNull() else image
        return self.shots[one["id"]]


class Stage(QWidget):
    """Предпросмотр своего виджета на кусочке стола. Если показываем часть, её можно таскать."""
    dragged = Signal(float, float)

    def __init__(self, shop):
        super().__init__(shop)
        self.shop, self.view, self.held = shop, None, None

    def show_code(self, code, fit, size):
        if self.view is None:
            from .web import View
            self.view = View(self, 28)
            self.view.show()
        self.size_, self.fit_ = size, fit
        self.lay()
        self.view.put(code, self.scaled(fit))

    def move_part(self, fit):
        self.fit_ = fit
        self.view.move_to(self.scaled(fit))

    def zoom(self):
        w, h = shelf.SIZES[self.size_]
        return min(1.0, (self.width() - 36) / w, (self.height() - 36) / h)

    def scaled(self, fit):
        k = self.zoom()
        return fit[0], fit[1], fit[2] * k, fit[3] * k, fit[4] * k

    def lay(self):
        w, h = shelf.SIZES[self.size_]
        k = self.zoom()
        self.view.setGeometry(round(self.width() / 2 - w * k / 2), round(self.height() / 2 - h * k / 2), round(w * k), round(h * k))
        self.view.setAttribute(Qt.WA_TransparentForMouseEvents, self.shop.part is not None)
        self.setCursor(Qt.OpenHandCursor if self.shop.part is not None else Qt.ArrowCursor)
        self.update()

    def clear(self):
        if self.view is not None:
            self.view.hide()
            self.view.deleteLater()
            self.view = None
        self.update()

    def resizeEvent(self, _):
        if self.view is not None:
            self.lay()
            self.view.move_to(self.scaled(self.fit_))

    def mousePressEvent(self, event):
        if self.shop.part is not None:
            self.held = event.position(), tuple(self.shop.part)
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        if self.held:
            shift, k = event.position() - self.held[0], self.zoom()
            self.dragged.emit(self.held[1][0] + shift.x() / k, self.held[1][1] + shift.y() / k)

    def mouseReleaseEvent(self, _):
        self.held = None
        self.setCursor(Qt.OpenHandCursor if self.shop.part is not None else Qt.ArrowCursor)

    def paintEvent(self, _):
        p = painter(self)
        box, page = QRectF(self.rect()), self.shop.page
        paper = page.paper()
        scene(p, box, paper, 22)
        if self.view is not None:
            place = QRectF(self.view.geometry())
            spot = None
            if paper is not None:
                s = max(box.width() / paper.width(), box.height() / paper.height())
                spot = QRectF(paper.width() / 2 - place.width() / s / 2, paper.height() / 2 - place.height() / s / 2, place.width() / s, place.height() / s)
            plate(p, place, Look(page.desk.state["look"], tones=page.desk.tones()), paper, spot, 28)
            return
        note = QRectF(box.center().x() - 190, box.center().y() - 46, 380, 92)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(20, 18, 17, 200))
        p.drawRoundedRect(note, 24, 24)
        art.sign(p, "code", QRectF(note.left() + 22, note.center().y() - 14, 28, 28), "#FFFFFF")
        text(p, QRectF(note.left() + 66, note.top() + 14, note.width() - 80, 64), self.shop.empty(), 13, "#FFFFFF", 600, align=Qt.AlignLeft | Qt.AlignVCenter | Qt.TextWordWrap)


class Shop(QWidget):
    """Свой виджет: задание для ИИ, код, замер, подгонка и «На рабочий стол»."""
    done = Signal(dict)

    def __init__(self, page):
        super().__init__(page)
        self.page, self.found, self.size, self.part, self.waits, self.bad = page, None, "M", None, False, False
        self.want = "M"
        self.hot, self.copied = "", 0.0
        self.setMouseTracking(True)
        self.idea = QLineEdit(self)
        self.idea.setPlaceholderText("Что он показывает? Например: сколько дней до Нового года")
        self.idea.setMaxLength(400)
        self.make = Flat("Создать через ИИ", "copy", True, self.copy_task, 44)
        self.make.setParent(self)
        self.code = QPlainTextEdit(self)
        self.code.setPlaceholderText("Вставь сюда код, который прислал ИИ")
        self.code.setLineWrapMode(QPlainTextEdit.WidgetWidth)
        self.paste = Flat("Вставить", "paste", slot=self.paste_code, high=36)
        self.paste.setParent(self)
        self.stage = Stage(self)
        self.stage.dragged.connect(self.drag_part)
        self.go = Flat("На рабочий стол", "ok", True, self.finish, 44)
        self.piece = Flat("Показать часть", "crop", slot=self.turn_part, high=44)
        self.fix = Flat("Переделать через ИИ", "copy", slot=self.copy_fix, high=44)
        for item in (self.go, self.piece, self.fix):
            item.setParent(self)
        self.clock = QTimer(self)
        self.clock.setSingleShot(True)
        self.clock.setInterval(450)
        self.clock.timeout.connect(self.measure)
        self.code.textChanged.connect(self.clock.start)
        self.ruler = None
        self.dress()
        self.sync()

    # --- разметка ---
    def dress(self):
        base = cool().name()
        self.idea.setStyleSheet(f"QLineEdit {{ background: {base}; color: {T['fg']}; border: 1.5px solid {base}; border-radius: 16px; padding: 0 14px; font-size: 13.5px; }} QLineEdit:focus {{ border-color: {T['ac']}; }}")
        self.code.setStyleSheet(f"QPlainTextEdit {{ background: {base}; color: {T['fg']}; border: 1.5px solid {base}; border-radius: 16px; padding: 10px 8px; font-family: Consolas, Menlo, monospace; font-size: 12px; }}"
                                f"QPlainTextEdit:focus {{ border-color: {T['ac']}; }}")

    def resizeEvent(self, _):
        w, h = self.width(), self.height()
        self.left = min(430, round(w * .38))
        l = self.left
        self.ask_box = QRectF(0, 0, l, 236)
        self.code_box = QRectF(0, 236 + GAP, l, h - 236 - GAP)
        self.idea.setGeometry(18, 72, l - 36, 46)
        self.make.setGeometry(18, 176, l - 36, 44)
        self.code.setGeometry(18, 236 + GAP + 54, l - 36, h - 236 - GAP - 72)
        self.paste.move(l - 18 - self.paste.width(), 236 + GAP + 10)
        self.right = QRectF(l + GAP, 0, w - l - GAP, h)
        low = 214
        self.stage.setGeometry(round(self.right.left()) + 10, 10, round(self.right.width()) - 20, h - low - 10)
        self.sync()

    def chips(self, box, y, high):
        w = (box.width() - 4 * 6) / 5
        return {size: QRectF(box.left() + n * (w + 6), y, w, high) for n, size in enumerate(shelf.SIZES)}

    def want_chips(self):
        return self.chips(QRectF(18, 0, self.left - 36, 10), 128, 38)

    def size_chips(self):
        return self.chips(self.right.adjusted(18, 0, -18, 0), self.height() - 192, 62)

    def where(self, at):
        for size, box in self.want_chips().items():
            if box.contains(at):
                return "w" + size
        if self.found:
            for size, box in self.size_chips().items():
                if box.contains(at):
                    return "s" + size
        return ""

    def mouseMoveEvent(self, event):
        hot = self.where(event.position())
        if hot != self.hot:
            self.hot = hot
            self.setCursor(Qt.PointingHandCursor if hot else Qt.ArrowCursor)
            self.update()

    def mousePressEvent(self, event):
        key = self.where(event.position())
        if key[:1] == "w":
            self.want = key[1:]
        elif key[:1] == "s":
            self.size, self.part = key[1:], None
            self.show_it()
        self.sync()

    # --- задание ---
    def colours(self):
        tones = self.page.desk.tones()
        return self.page.desk.state["look"], QColor(tones["bg"]).lightness() < 128, QColor(tones["ac"]).name().upper(), QColor(tones["card"]).name().upper()

    def copy_task(self):
        QGuiApplication.clipboard().setText(ask.words(self.idea.text(), self.want, *self.colours()))
        self.tell(self.make, "Скопировано, вставь в любой ИИ", "Создать через ИИ")

    def copy_fix(self):
        now = self.found["w"], self.found["h"]
        QGuiApplication.clipboard().setText(ask.remake(self.code.toPlainText(), self.size, now, *self.colours()))
        self.tell(self.fix, "Скопировано", "Переделать через ИИ")

    def tell(self, item, words, usual):
        item.setText(words)
        item.icon_name = "ok"
        item.update()
        QTimer.singleShot(2600, item, lambda: (item.setText(usual), setattr(item, "icon_name", "copy"), item.update()))

    def paste_code(self):
        words = QGuiApplication.clipboard().text()
        if words.strip():
            self.code.setPlainText(words)

    # --- код ---
    @staticmethod
    def tidy(code):
        """ИИ любит обернуть код в ``` и дописать пояснение: берём только сам файл."""
        code = code.strip()
        if "```" in code:
            parts = code.split("```")
            code = max(parts[1::2] or [code], key=len)
            head, _, rest = code.partition("\n")
            if head.strip().lower() in ("html", "htm", "xml", ""):
                code = rest
        low = code.lower()
        start, end = low.find("<!doctype"), low.rfind("</html>")
        if start > 0:
            code, end = code[start:], end - start if end >= 0 else end
        return (code[:end + 7] if end > 0 else code).strip()

    def measure(self):
        code = self.tidy(self.code.toPlainText())
        self.found, self.part, self.bad = None, None, False
        if not code:
            self.stage.clear()
            return self.sync()
        if len(code) > shelf.CODE:
            self.bad = "Код слишком большой: картинки внутри весят больше мегабайта"
            self.stage.clear()
            return self.sync()
        if "<" not in code:
            self.bad = "Это не похоже на HTML"
            self.stage.clear()
            return self.sync()
        self.waits = True
        if self.ruler is None:
            from .web import Measure
            self.ruler = Measure(self)
            self.ruler.done.connect(self.measured)
        self.ready_code = code
        self.ruler.take(code)
        self.sync()

    def measured(self, found):
        self.waits = False
        self.found, self.bad = found, "" if found else "Код не ответил. Проверь, что это целый HTML"
        if found:
            from .web import best
            self.size = best(found)
            self.show_it()
        else:
            self.stage.clear()
        self.sync()

    def fit_now(self, size=None):
        from .web import place
        size = size or self.size
        return place(self.found, size, tuple(self.part) if self.part is not None and size == self.size else None)

    def show_it(self):
        self.stage.show_code(self.ready_code, self.fit_now(), self.size)

    def small(self, size=None):
        """Сколько точек будет самый мелкий текст в этом размере."""
        return round(self.found["m"] * self.fit_now(size)[4])

    def turn_part(self):
        self.part = [0.0, 0.0] if self.part is None else None
        self.show_it()
        self.sync()

    def drag_part(self, x, y):
        w, h = shelf.SIZES[self.size]
        a, b, _, _, k = self.fit_now()
        self.part = [min(0.0, max(min(0.0, w - a * k), x)), min(0.0, max(min(0.0, h - b * k), y))]
        self.stage.move_part(self.fit_now())

    def verdict(self):
        """(главное, пояснение, плохо ли)."""
        f, k, px = self.found, self.fit_now()[4], self.small()
        w, h = shelf.SIZES[self.size]
        if self.part is not None:
            return "Показана часть", "Потяни картинку, чтобы выбрать, какой кусок будет на столе", False
        if self.size in f["ad"]:
            return "Подходит: подстроится сам", f"Самый мелкий текст {px} px", px < 9
        if px < 9:
            return f"Текст станет {px} px, прочитать не выйдет", f"Покажи часть или попроси ИИ переделать под {w}×{h}", True
        if k < .995:
            return f"Уменьшу до {round(k * 100)}%", f"Виджет {f['w']}×{f['h']}, самый мелкий текст будет {px} px, читается", False
        return "Встанет как есть", f"Виджет {f['w']}×{f['h']}, самый мелкий текст {px} px", False

    def empty(self):
        return "Измеряю, сколько места он занимает" if self.waits else self.bad or "Вставь код слева. Проверю размер и покажу, как он встанет на стол"

    def sync(self):
        if not hasattr(self, "right"):
            return
        good = self.found is not None
        self.go.setVisible(good)
        squeezed = good and not self.found["ad"] and (self.fit_now()[4] < .995 or self.part is not None)
        self.piece.setVisible(bool(squeezed))
        self.piece.setText("Уместить" if self.part is not None else "Показать часть")
        self.fix.setVisible(bool(good and self.part is None and self.verdict()[2]))
        x, y = round(self.right.right()) - 18, self.height() - 60
        for item in (self.go, self.piece, self.fix):
            if not item.isHidden():
                x -= item.width()
                item.move(x, y)
                x -= 8
        self.room = x
        self.update()
        self.stage.update()

    def finish(self):
        if not self.found:
            return
        w, h = shelf.SIZES[self.size]
        shot = self.stage.view.grab().toImage().scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        raw = QByteArray()
        out = QBuffer(raw)
        out.open(QIODevice.WriteOnly)
        shot.save(out, "PNG")
        name = self.idea.text().strip()
        self.done.emit({"id": uuid.uuid4().hex[:10], "name": (name[:1].upper() + name[1:])[:60], "code": self.ready_code, "fit": self.found, "part": self.part, "s": self.size,
                        "shot": base64.b64encode(bytes(raw)).decode()})

    def paintEvent(self, _):
        if not hasattr(self, "right"):
            return
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        for box in (self.ask_box, self.code_box, self.right):
            p.drawRoundedRect(box, 26, 26)
        text(p, QRectF(20, 16, self.left - 40, 22), "1. Попроси любой ИИ", 15, T["fg"], 700, align=LEFT)
        text(p, QRectF(20, 40, self.left - 40, 18), "Скопирую подробное задание: размер, правила и стиль", 12, T["mu"], 500, align=LEFT, elide=True)
        for size, box in self.want_chips().items():
            self.chip(p, box, size == self.want, self.hot == "w" + size)
            text(p, box, shelf.NAMES[size], 12.5, T["fg"], 700)
        text(p, QRectF(20, self.code_box.top() + 17, self.left - 160, 22), "2. Вставь ответ", 15, T["fg"], 700, align=LEFT)
        if not self.found:
            text(p, QRectF(self.right.left() + 24, self.height() - 190, self.right.width() - 48, 22), "3. Посмотри и поставь на стол", 15, T["fg"], 700, align=LEFT)
            text(p, QRectF(self.right.left() + 24, self.height() - 164, self.right.width() - 48, 20), "Виджет работает в закрытом окне: без интернета, без доступа к файлам и к LOVI", 12, T["mu"], 500, align=LEFT, elide=True)
            return
        from .web import best
        top = best(self.found)
        for size, box in self.size_chips().items():
            self.chip(p, box, size == self.size, self.hot == "s" + size)
            text(p, QRectF(box.left(), box.top() + 9, box.width(), 18), shelf.NAMES[size], 13, T["fg"], 700)
            px = self.small(size)
            words = "лучше всего" if size == top else "подстроится" if size in self.found["ad"] else "мелко" if px < 9 else f"{round(self.fit_now(size)[4] * 100)}%"
            text(p, QRectF(box.left() + 4, box.top() + 31, box.width() - 8, 18), words, 11.5, T["ac"] if size == top else T["mu"], 600, elide=True)
        title, note, bad = self.verdict()
        text(p, QRectF(self.right.left() + 24, self.height() - 118, self.right.width() - 48, 22), title, 15, T["ac"] if bad else T["fg"], 700, align=LEFT, elide=True)
        text(p, QRectF(self.right.left() + 24, self.height() - 94, self.right.width() - 48, 20), note, 12.5, T["mu"], 500, align=LEFT, elide=True)

    def chip(self, p, box, on, hot):
        p.setPen(QPen(QColor(T["ac"]), 1.6) if on else Qt.NoPen)
        p.setBrush(blend(cool(), T["fg"], .06 if hot else 0))
        p.drawRoundedRect(box.adjusted(.8, .8, -.8, -.8), min(16, box.height() / 2), min(16, box.height() / 2))


class WidgetPage(FullPage):
    key, title, empty = "widget", "Widget", ""
    want, least = (1180, 780), (960, 660)

    def __init__(self, box):
        super().__init__(box)
        self.consent.hide()
        self.desk = shared(box.host)
        self.note, self.where = "", "ready"
        self.tabs = voiceparts.Marked((("ready", "Готовые", "grid"), ("pet", "Персонаж", "tab:pet"), ("own", "Свой", "code")), "ready", 118)
        self.tabs.setParent(self)
        self.tabs.changed.connect(self.turn)
        self.looks = voiceparts.Marked([(k, n, "shelf:" + k) for k, n in shelf.LOOKS], self.desk.state["look"], 118)
        self.looks.setParent(self)
        self.looks.changed.connect(self.dress)
        self.styles = voiceparts.Marked([(k, n, "shelf:" + k) for k, n in shelf.STYLES], self.desk.state["style"], 122)
        self.styles.setParent(self)
        self.styles.changed.connect(lambda style: self.dress(None, style))
        self.name_tone()
        self.shown = Flip("На столе", self.desk.state["on"], self.flip_all)
        self.shown.setParent(self)
        self.shown.setToolTip("Спрятать все виджеты разом и вернуть как стояли")
        self.back_one = Flat("Вернуть", "undo", slot=self.restore, high=38)
        self.back_one.setParent(self)
        self.back_one.hide()
        self.gallery = Gallery(self)
        self.area = scroller(self.gallery, self)
        self.shop = self.room = None
        self.gallery.put.connect(self.put)
        self.gallery.put_mine.connect(self.put_mine)
        self.gallery.forget.connect(self.forget)
        self.desk.changed.connect(self.sync)
        self.sync()

    def paper(self):
        screen = self.screen() or QGuiApplication.primaryScreen()
        return self.desk.paper.under(screen)

    # --- разметка ---
    def arrange(self):
        if not hasattr(self, "shop"):
            return
        place_header(self, TOP, SIDE)
        w, h = self.width(), self.height()
        self.tabs.move((w - self.tabs.width()) // 2, TOP + 1)
        ready = self.where == "ready"
        self.styles.setVisible(ready)
        self.styles.move(SIDE, TOP + 56)
        self.looks.setVisible(self.where != "pet")
        self.looks.move(w - SIDE - self.looks.width() - 6 if ready else SIDE, TOP + 56)
        self.tone.move(w - SIDE - self.tone.width() - 6, TOP + 1)
        self.tone.setVisible(self.where != "pet")
        top = TOP + 108
        self.area.setGeometry(SIDE, top, w - 2 * SIDE + 8, h - top - 62)
        self.gallery.setFixedWidth(w - 2 * SIDE - 6)
        self.shown.setGeometry(SIDE + 6, h - 50, 150, 34)
        self.back_one.move(w - SIDE - self.back_one.width(), h - 52)
        if self.room:
            self.room.setGeometry(SIDE, TOP + 56, w - 2 * SIDE, h - TOP - 56 - 62)
        if self.shop:
            self.shop.setGeometry(SIDE, top, w - 2 * SIDE, h - top - 62)

    def paintEvent(self, _):
        p = painter(self)
        header(p, self.title, self.status(), TOP, SIDE, max(120, self.tabs.x() - SIDE - 70))
        text(p, QRectF(SIDE + 180, self.height() - 50, self.width() - 2 * SIDE - 330, 34), self.note or ("На столе его можно взять мышью и кинуть. Правый клик откроет меню" if self.where == "pet" else "На столе виджет можно таскать. Наведи мышь, чтобы поменять размер или убрать"), 12, T["ac"] if self.note else T["mu"], 500,
             align=LEFT, elide=True)

    def status(self):
        if self.where == "pet":
            from ..pet import body, roam
            kept = self.desk.state["pet"]
            return f"По столу гуляет {body.HEROES[roam.index(kept['who'])].name}" if kept["on"] else "Персонаж спрятан"
        n = len(self.desk.state["all"])
        return "Поставь первый виджет" if not n else f"На столе: {n}" if self.desk.state["on"] else f"Спрятано: {n}"

    def retheme(self):
        super().retheme()
        if self.shop:
            self.shop.dress()
            self.shop.sync()
        self.gallery.update()

    def sync(self):
        self.shown.blockSignals(True)
        pet = self.where == "pet"
        on = self.desk.state["pet"]["on"] if pet else self.desk.state["on"]
        self.shown.setText("Гуляет" if pet else "На столе")
        self.shown.setToolTip("Выпустить персонажа на стол или спрятать" if pet else "Спрятать все виджеты разом и вернуть как стояли")
        self.shown.setChecked(on)
        self.shown.t = float(on)
        if self.room:
            self.room.sync()
        self.shown.blockSignals(False)
        self.back_one.setVisible(self.where == "ready" and bool(getattr(self.desk, "gone", None)))
        self.gallery.fit()
        self.update()

    def flip_all(self, on):
        """Тумблер внизу: на вкладке персонажа прячет его, на остальных виджеты."""
        self.desk.pet_set(on=on) if self.where == "pet" else self.desk.turn(on)

    def turn(self, where):
        if where != self.where:
            voiceparts.melt(self, TOP + 50)
        self.where, self.note = where, ""
        if where == "own" and self.shop is None:
            self.shop = Shop(self)
            self.shop.done.connect(self.keep)
        if where == "pet" and self.room is None:
            from ..pet.room import Room
            self.room = Room(self)
        self.area.setVisible(where == "ready")
        if self.room:
            self.room.setVisible(where == "pet")
        self.sync()
        if self.shop:
            self.shop.setVisible(where == "own")
        self.arrange()
        self.update()

    def name_tone(self):
        """Кнопка темы показывает, что выбрано сейчас."""
        _, words, icon = next(t for t in shelf.TONES if t[0] == self.desk.state["tone"])
        fresh = Flat(words, icon, slot=self.pick_tone, high=38)
        if hasattr(self, "tone"):
            self.tone.deleteLater()
        self.tone = fresh
        fresh.setParent(self)
        fresh.setToolTip("Светлые или тёмные виджеты, отдельно от темы программы")
        fresh.show()

    def pick_tone(self):
        now = self.desk.state["tone"]
        rows = [(words, lambda key=key: self.dress(tone=key), "ok" if key == now else icon) for key, words, icon in shelf.TONES]
        box = menu(self, [(words, slot, lambda p, place, ink, icon=icon: art.sign(p, icon, place, ink)) for words, slot, icon in rows])
        box.exec(self.tone.mapToGlobal(self.tone.rect().bottomLeft()) + QPoint(self.tone.width() - box.sizeHint().width(), 6))

    def dress(self, look=None, style=None, tone=None):
        self.desk.restyle(look, style, tone)
        if tone:
            self.name_tone()
            self.arrange()
        self.gallery.update()
        if self.shop:
            self.shop.stage.update()

    # --- поставить ---
    def put(self, kind, size):
        self.note = self.desk.add(kind, size)
        if not self.note:
            self.gallery.lit(kind)
        self.sync()

    def mine(self, name):
        return next((m for m in self.desk.state["mine"] if m["id"] == name), None)

    def put_mine(self, name):
        one = self.mine(name)
        if one is None:
            return
        self.note = self.desk.add("html", one["s"], {"name": one["name"], "code": one["code"], "fit": one["fit"], "part": one["part"]})
        if not self.note:
            self.gallery.lit(name)
        self.sync()

    def keep(self, one):
        """Свой готов: ложится в «Готовые» и сразу на стол."""
        self.desk.state["mine"].insert(0, one)
        del self.desk.state["mine"][40:]
        shelf.save(self.desk.state)
        self.tabs.select("ready")
        self.turn("ready")
        self.put_mine(one["id"])
        self.area.verticalScrollBar().setValue(0)

    def forget(self, name):
        self.desk.state["mine"] = [m for m in self.desk.state["mine"] if m["id"] != name]
        shelf.save(self.desk.state)
        self.note = "Удалил из своих. На столе он останется, пока не уберёшь"
        self.sync()

    def restore(self):
        self.desk.back()
        self.sync()

    # --- общее ---
    def refresh(self):
        super().refresh()
        self.sync()

    def add(self, paths):
        pass

    def clear(self):
        pass

    def browse(self):
        pass

    def loaded(self):
        return False

    def shutdown(self):
        if self.shop and self.shop.ruler:
            self.shop.ruler.deleteLater()
            self.shop.ruler = None
