"""Чат с ИИ прямо в окне LOVI: настоящая страница chatgpt.com или claude.ai со своим постоянным входом.

Страницу мы не читаем и за человека не печатаем: вставить, отправить и нажать «Копировать» — его дело, ответ
подхватывается из буфера. Замечаем только нажатие Ctrl+V внутри своего окна, чтобы подсказка шла дальше."""
import re
import sys

from PySide6.QtCore import QEvent, QRectF, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QKeySequence, QPainterPath, QRegion
from PySide6.QtWidgets import QApplication, QWidget

from .. import store
from ..hotkey.panel import Flat
from ..studio import text
from ..toolparts import painter
from ..voiceparts import cool
from ..widgets import T

HEAD, ROUND = 46, 26
ZOOM = .85                     # окно узкое: страницу чата показываем чуть мельче
_profile = None


def available():
    try:
        from PySide6.QtWebEngineWidgets import QWebEngineView  # noqa: F401
    except ImportError:
        return False
    return True


def profile():
    """Свой профиль: вход в чат запоминается и не смешивается ни с виджетами, ни с загрузчиком."""
    global _profile
    if _profile is None:
        from PySide6.QtWebEngineCore import QWebEngineProfile
        folder = store.data_dir() / "chat"
        _profile = QWebEngineProfile("lovi-chat", QApplication.instance())
        _profile.setPersistentStoragePath(str(folder / "storage"))
        _profile.setCachePath(str(folder / "cache"))
        _profile.setPersistentCookiesPolicy(QWebEngineProfile.ForcePersistentCookies)
        # как у окна входа в загрузчике: часть сайтов не открывается из-за пометки QtWebEngine
        _profile.setHttpUserAgent(re.sub(r"QtWebEngine/\S+ ", "", _profile.httpUserAgent()))
        _profile.downloadRequested.connect(lambda item: item.cancel())
    return _profile


class Chat(QWidget):
    pasted = Signal()          # человек нажал Ctrl+V в чате
    outside = Signal()         # «открыть в браузере»

    def __init__(self, parent):
        super().__init__(parent)
        self.view, self.site, self.keys = None, "", None
        self.out = Flat("В браузере", "shop:go", slot=self.outside.emit, high=30)
        self.out.setParent(self)
        self.out.setToolTip("Если вход здесь не пускает, открой чат в обычном браузере: ответ всё равно подхвачу")

    # --- страница ---
    def open(self, url):
        self.site = QUrl(url).host()
        self.load(url)
        self.update()

    def load(self, url):
        if self.view is None:
            self.build()
        if self.view.url().host() != QUrl(url).host():       # тот же чат уже открыт: переписку не сбиваем
            self.view.load(QUrl(url))
        self.view.setFocus()

    def build(self):
        from PySide6.QtWebEngineCore import QWebEnginePage
        from PySide6.QtWebEngineWidgets import QWebEngineView

        class Page(QWebEnginePage):
            def createWindow(page, _type):                    # окно входа открываем здесь же
                return page

        self.view = QWebEngineView(self)
        self.view.setPage(Page(profile(), self.view))
        self.view.loadStarted.connect(self.listen)
        self.view.loadFinished.connect(self.listen)
        self.place()
        self.view.show()
        self.listen()

    def listen(self, *_):
        """Клавиши получает внутренний виджет страницы, а он может смениться при переходе. Масштаб при переходе тоже сбивается."""
        self.view.setZoomFactor(ZOOM)
        inner = self.view.focusProxy()
        if inner is not None and inner is not self.keys:
            self.keys = inner
            inner.installEventFilter(self)

    # --- вид ---
    def place(self):
        self.out.move(self.width() - self.out.width() - 14, (HEAD - self.out.height()) // 2)
        if self.view is not None:
            self.view.setGeometry(1, HEAD, max(1, self.width() - 2), max(1, self.height() - HEAD - 1))
            shape = QPainterPath()
            shape.addRoundedRect(QRectF(0, -ROUND, self.view.width(), self.view.height() + ROUND), ROUND - 1, ROUND - 1)
            self.view.setMask(QRegion(shape.toFillPolygon().toPolygon()))

    def resizeEvent(self, _):
        self.place()

    def eventFilter(self, thing, event):
        if event.type() == QEvent.KeyPress and event.matches(QKeySequence.Paste):
            self.pasted.emit()
        return False                                          # ничего не перехватываем: вставка идёт как обычно

    def paintEvent(self, _):
        p, box = painter(self), QRectF(self.rect())
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(box, ROUND, ROUND)
        pill = QRectF(16, 9, 150, HEAD - 18)
        p.setBrush(cool())
        p.drawRoundedRect(pill, pill.height() / 2, pill.height() / 2)
        text(p, pill, self.site, 12, T["mu"], 700)


PASTE = "⌘" if sys.platform == "darwin" else "Ctrl"
