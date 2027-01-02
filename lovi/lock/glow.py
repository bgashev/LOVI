"""«Мягкий закат»: в темноте экран сам подсвечивает лицо тёплым светом от краёв. Чем хуже видно лицо,
тем ярче и шире; когда света хватает, подсветки нет. Сила копится и спадает понемногу: свет экрана
попадает на лицо, и прямая формула «темно → ярко → уже светло → гаснем» моргала бы."""
from PySide6.QtCore import QEasingCurve, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QHBoxLayout, QWidget

from .. import store, voiceparts
from ..lazynp import np
from ..prefs import kit
from ..toolparts import painter
from ..widgets import reduced_motion

WARM = (255, 214, 160)
GOOD, ENOUGH = 112.0, 150.0     # яркость лица (0–255): ниже первой добавляем, выше второй убавляем
RATE = .9                       # насколько быстро меняется сила, долей в секунду
FADE = 520                      # мс: за столько свет тает при выключении
_leaving = set()                # тающий свет держим, пока не растает: хозяин мог уже закрыться


def mode() -> str:
    """"auto" — светить, когда темно; "off" — не светить."""
    try:
        return "off" if (store.data_dir() / "screen-light").read_text(encoding="utf-8") == "off" else "auto"
    except OSError:
        return "auto"


def set_mode(value: str):
    try:
        (store.data_dir() / "screen-light").write_text("off" if value == "off" else "auto", encoding="utf-8")
    except OSError:
        pass                    # не записалось: выбор действует до закрытия окна


def brightness(image, box=None) -> float:
    """Средняя яркость лица (или середины кадра, пока лица не видно). image — RGB888."""
    wide, high = image.width(), image.height()
    if box is None:
        box = (wide * .25, high * .2, wide * .5, high * .6)
    left, top = max(int(box[0]), 0), max(int(box[1]), 0)
    right, bottom = min(int(box[0] + box[2]), wide), min(int(box[1] + box[3]), high)
    if right <= left or bottom <= top:
        return ENOUGH
    data = np.frombuffer(image.constBits(), np.uint8, image.bytesPerLine() * high)
    data = data.reshape(high, image.bytesPerLine())[top:bottom, left * 3:right * 3].reshape(-1, 3)
    return float(data[::3].mean(0) @ np.array((.299, .587, .114)))


class Light:
    def __init__(self):
        self.level, self.seen = 0.0, None        # сила 0…1 и последняя яркость лица
        self.kept = None
        self.mode = mode()

    def choose(self, value):
        self.mode = value
        set_mode(value)
        if value == "off":
            self.level = 0.0

    def see(self, value):
        self.seen = value if self.seen is None else self.seen + (value - self.seen) * .35

    def step(self, dt, on=True):
        if not on or self.mode == "off":
            self.level = 0.0                     # гаснем: плавность делает само окно света
            return self.level
        if self.seen is None:
            goal = 0.0
        elif self.seen < GOOD:
            goal = min(1.0, (GOOD - self.seen) / 45)
        elif self.seen > ENOUGH:
            goal = -min(1.0, (self.seen - ENOUGH) / 45)
        else:
            goal = 0.0
        self.level = min(1.0, max(0.0, self.level + goal * RATE * min(dt, .1)))
        return self.level

    def picture(self, width, height):
        """Маленькая картинка заката под размер окна; растягивается плавно."""
        key = (width, height, round(self.level * 40))
        if self.kept and self.kept[0] == key:
            return self.kept[1]
        strength = key[2] / 40
        w, h = max(width // 4, 2), max(height // 4, 2)
        scale = min(width / 900, height / 600) * (.35 + .65 * strength)
        x = (np.arange(w) + .5) * width / w
        y = (np.arange(h) + .5) * height / h
        x, y = np.meshgrid(x, y)
        corner = 90 * min(width / 900, height / 600)
        qx = np.abs(x - width / 2) - (width / 2 - corner)
        qy = np.abs(y - height / 2) - (height / 2 - corner)
        inside = corner - np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) - np.minimum(np.maximum(qx, qy), 0)
        alpha = np.interp(inside, np.array((0, 18, 42, 78, 125, 185)) * max(scale, .01),
                          (1.0, .95, .62, .3, .1, 0.0))
        alpha *= min(1.0, strength / .15) * (.45 + .55 * strength)
        pixels = np.empty((h, w, 4), np.uint8)
        for i, part in enumerate(reversed(WARM)):          # BGRA с умноженной прозрачностью
            pixels[..., i] = (part * alpha).astype(np.uint8)
        pixels[..., 3] = (255 * alpha).astype(np.uint8)
        image = QImage(pixels.data, w, h, w * 4, QImage.Format_ARGB32_Premultiplied).copy()
        self.kept = (key, image)
        return image

    def paint(self, p, rect):
        if self.level <= 0:
            return
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawImage(QRectF(rect), self.picture(rect.width(), rect.height()))


class Veil(QWidget):
    """Сам свет: прозрачное окно на весь монитор поверх всего. Мышь и клавиши проходят сквозь него.
    Перерисовывается, только когда картинка света изменилась: иначе тормозила бы камера."""

    def __init__(self, light):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                         | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus
                         | Qt.NoDropShadowWindowHint)
        self.light = light
        self.shown, self.fading = None, None
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)

    def follow(self, screen):
        """Показать свет на мониторе, где окно LOVI, или убрать, когда он не нужен."""
        if self.light.level <= 0 or screen is None:
            self.dismiss()
            return
        self._keep()
        area = screen.geometry()
        if self.geometry() != area:
            self.setGeometry(area)
        picture = self.light.picture(area.width(), area.height())
        if picture is not self.shown:
            self.shown = picture
            self.update()
        if not self.isVisible():
            self.show()

    def dismiss(self, delete=False):
        """Растаять: прозрачность мягко уходит в ноль, потом окно прячется."""
        if delete:
            self.fading_delete = True
        if self.fading is not None:
            return
        if not self.isVisible() or reduced_motion():
            return self._gone()
        _leaving.add(self)
        self.fading = QVariantAnimation(self)
        self.fading.setDuration(FADE)
        self.fading.setStartValue(float(self.windowOpacity()))
        self.fading.setEndValue(0.0)
        self.fading.setEasingCurve(QEasingCurve.InOutSine)
        self.fading.valueChanged.connect(self.setWindowOpacity)
        self.fading.finished.connect(self._gone)
        self.fading.start()

    def _keep(self):
        """Свет снова нужен, пока таял."""
        if self.fading is not None:
            self.fading.stop()
            self.fading = None
            _leaving.discard(self)
        if self.windowOpacity() < 1:
            self.setWindowOpacity(1.0)

    def _gone(self):
        self.fading, self.shown = None, None
        self.hide()
        self.setWindowOpacity(1.0)
        _leaving.discard(self)
        if getattr(self, "fading_delete", False):
            self.deleteLater()

    def paintEvent(self, _):
        if self.shown is not None:
            p = QPainter(self)
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.drawImage(QRectF(self.rect()), self.shown)


def _drop(veil):
    try:
        veil.dismiss(delete=True)
    except RuntimeError:        # программа уже закрывается, окно света убрано раньше
        pass


class Shine:
    """Тот же свет для окон записи лица: живёт вместе с окном и гаснет, когда его не видно."""

    def __init__(self, widget):
        self.widget, self.light = widget, Light()
        self.veil = Veil(self.light)
        veil = self.veil
        widget.destroyed.connect(lambda: _drop(veil))

    def see(self, image, box):
        self.light.see(brightness(image, box))

    def tick(self, dt, on=True):
        window = self.widget.window()
        if not self.widget.isVisible() or window.isMinimized():
            return self.off()
        self.light.step(dt, on)
        self.veil.follow(window.screen())

    def off(self):
        self.light.level, self.light.seen = 0.0, None
        self.veil.dismiss()


class Choice(QWidget):
    """«Подсветка: Выкл · Авто» под кругом с камерой."""
    chosen = Signal(str)

    def __init__(self, light, parent=None):
        super().__init__(parent)
        self.light = light
        self.setToolTip("Подсветка экраном в темноте")
        box = QHBoxLayout(self)
        box.setContentsMargins(34, 0, 0, 0)
        box.setSpacing(0)
        self.switch = voiceparts.Segments([("off", "Выкл"), ("auto", "Авто")], light.mode, 56, 36)
        self.switch.setAccessibleName("Подсветка экраном")
        self.switch.changed.connect(self._choose)
        box.addWidget(self.switch)
        self.adjustSize()

    def _choose(self, value):
        self.light.choose(value)
        self.update()
        self.chosen.emit(value)

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(voiceparts.cool())
        p.drawRoundedRect(QRectF(self.rect()), self.height() / 2, self.height() / 2)
        kit.draw_icon(p, "sun", 14, self.height() / 2 - 9, 18, "ac" if self.light.mode == "auto" else "mu")
