"""Встроенный браузер: вход на площадках и передача cookies загрузчикам."""
import re

from PySide6.QtCore import QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QRegion
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from . import cookiejar
from .frame import Drops, make_grips, place_grips
from .logout import LogoutVeil
from .sites import SiteBar
from .widgets import T, Elided, button, label, restyle, window_shape

RADIUS, TOP = 24, 72


class Page(QWebEnginePage):
    """Всплывающие окна входа открываются в том же профиле."""

    def __init__(self, profile, owner, parent):
        super().__init__(profile, parent)
        self.owner = owner

    def createWindow(self, _type):
        return self.owner.popup().page()


class BrowserWindow(QWidget):
    closed = Signal(list)  # площадки, на которых выполнен вход

    def __init__(self, parent):
        super().__init__(parent, Qt.Window | Qt.FramelessWindowHint | Qt.WindowMinMaxButtonsHint)
        self.press_at = None
        self.veil = None
        self.setWindowTitle("LOVI: вход на площадках")
        self.resize(1040, 740)
        self.setMinimumSize(760, 520)
        self.jar = cookiejar.load()
        self.popups = []

        folder = cookiejar.folder()
        self.profile = QWebEngineProfile("lovi", self)
        self.profile.setPersistentStoragePath(str(folder / "storage"))
        self.profile.setCachePath(str(folder / "cache"))
        self.profile.setPersistentCookiesPolicy(QWebEngineProfile.ForcePersistentCookies)
        # часть сайтов отказывается открываться из-за пометки QtWebEngine
        self.profile.setHttpUserAgent(
            re.sub(r"QtWebEngine/\S+ ", "", self.profile.httpUserAgent()))

        self.save_timer = QTimer(self)
        self.save_timer.setSingleShot(True)
        self.save_timer.timeout.connect(self.save)
        store = self.profile.cookieStore()
        store.cookieAdded.connect(self.cookie_added)
        store.cookieRemoved.connect(self.cookie_removed)

        box = QVBoxLayout(self)
        box.setContentsMargins(16, 10, 16, 12)
        box.setSpacing(8)
        sites = QHBoxLayout()
        self.bar = SiteBar(cookiejar.SITES, self.go)
        self.chips = self.bar.items
        sites.addWidget(self.bar, 1)
        sites.addSpacing(124)  # место под капли окна
        box.addLayout(sites)

        nav = QHBoxLayout()
        nav.setSpacing(6)
        self.view = QWebEngineView()
        self.view.setPage(Page(self.profile, self, self.view))
        nav.addWidget(button("←", "soft", self.view.back))
        nav.addWidget(button("⟳", "soft", self.view.reload))
        self.address = QLineEdit()
        self.address.setObjectName("address")
        self.address.setPlaceholderText("Адрес сайта")
        self.address.returnPressed.connect(self.typed)
        nav.addWidget(self.address, 1)
        box.addLayout(nav)
        box.addWidget(self.view, 1)

        foot = QHBoxLayout()
        self.state = Elided("", "muted")
        foot.addWidget(self.state, 1)
        self.leave = button("Выйти везде", "", self.ask_logout)
        foot.addWidget(self.leave)
        self.done = button("Готово", "go", self.close)
        foot.addWidget(self.done)
        box.addLayout(foot)
        self.hint = label("Пароль уходит только на сайт, который открыт в адресной строке. "
                          "Куки хранятся на этом компьютере.", "muted")
        self.hint.setWordWrap(True)
        box.addWidget(self.hint)

        self.drops = Drops(self, self.showMinimized, self.toggle_max, self.close)
        self.grips = make_grips(self)

        self.view.urlChanged.connect(self.show_url)
        store.loadAllCookies()
        self.refresh()

    # --- рамка окна -------------------------------------------------------
    def full(self):
        return self.isMaximized() or self.isFullScreen()

    def toggle_max(self):
        self.showNormal() if self.isMaximized() else self.showMaximized()

    def shape_window(self):
        """Углы срезаются маской: прозрачное окно с веб-страницей в Windows капризно."""
        if self.full():
            self.clearMask()
        else:
            outline = window_shape(self.rect(), RADIUS).toFillPolygon().toPolygon()
            self.setMask(QRegion(outline))
        for grip in self.grips:
            grip.setVisible(not self.full())
            grip.raise_()
        place_grips(self.grips, self.width(), self.height())
        self.drops.move(self.width() - self.drops.width() - 18, 17)
        self.drops.raise_()
        if self.veil:
            self.veil.radius = 0 if self.full() else RADIUS
            self.veil.setGeometry(self.rect())
            self.veil.raise_()
        self.update()

    def resizeEvent(self, _):
        self.shape_window()

    def changeEvent(self, event):
        if event.type() == event.Type.WindowStateChange and hasattr(self, "grips"):
            self.shape_window()
        super().changeEvent(event)

    def mousePressEvent(self, event):
        top = event.button() == Qt.LeftButton and event.position().y() < TOP
        self.press_at = event.position() if top else None

    def mouseMoveEvent(self, event):
        if self.press_at is not None and (event.position() - self.press_at).manhattanLength() > 4:
            self.press_at = None
            if self.windowHandle():
                self.windowHandle().startSystemMove()

    def mouseReleaseEvent(self, _):
        self.press_at = None

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton and event.position().y() < TOP:
            self.press_at = None
            self.toggle_max()

    # --- навигация ------------------------------------------------------
    def open(self):
        self.address.setStyleSheet(
            f"QLineEdit#address {{ background: {T['card']}; color: {T['fg']};"
            f" border: 1px solid {T['line']}; border-radius: 15px; padding: 5px 14px; }}")
        if self.view.url().isEmpty() or self.view.url().toString() == "about:blank":
            self.go(cookiejar.SITES[0][1])
        self.show()
        self.raise_()
        self.activateWindow()
        self.view.setFocus()  # иначе первая капля открывается с рамкой фокуса

    def go(self, url):
        self.view.setUrl(QUrl(url))

    def typed(self):
        url = QUrl.fromUserInput(self.address.text().strip())
        if url.scheme() in ("http", "https"):
            self.view.setUrl(url)

    def show_url(self, url):
        self.address.setText(url.toString())
        self.address.setCursorPosition(0)
        self.bar.follow(url.host())

    def popup(self):
        view = QWebEngineView(self)
        view.setWindowFlag(Qt.Window)
        view.setAttribute(Qt.WA_DeleteOnClose)
        page = Page(self.profile, self, view)
        view.setPage(page)
        view.resize(520, 680)
        page.windowCloseRequested.connect(view.close)
        # заголовок окна показывает настоящий адрес
        page.urlChanged.connect(lambda url: view.setWindowTitle(url.host() or "Вход"))
        view.destroyed.connect(lambda *_: view in self.popups and self.popups.remove(view))
        self.popups.append(view)
        view.show()
        return view

    # --- куки -------------------------------------------------------------
    def cookie_added(self, cookie):
        expires = 0 if cookie.isSessionCookie() else cookie.expirationDate().toSecsSinceEpoch()
        cookiejar.put(self.jar, cookie.domain(), cookie.path(),
                      bytes(cookie.name()).decode("utf-8", "replace"),
                      bytes(cookie.value()).decode("utf-8", "replace"),
                      cookie.isSecure(), expires)
        self.save_timer.start(600)

    def cookie_removed(self, cookie):
        key = (cookie.domain(), cookie.path() or "/",
               bytes(cookie.name()).decode("utf-8", "replace"))
        # Chromium сообщает об «удалении» и при перезаписи тем же значением, а добавление
        # тогда не присылает. Поэтому убираем только куки входа (после выхода на сайте).
        if key[2] in {site[3] for site in cookiejar.SITES} and self.jar.pop(key, None):
            self.save_timer.start(600)

    def save(self):
        try:
            cookiejar.save(self.jar)
        except OSError:
            self.state.set("Не удалось сохранить куки на диск")
            return
        self.refresh()

    def refresh(self):
        done = cookiejar.logged_in(self.jar)
        self.bar.set_logged(done)
        self.leave.setEnabled(bool(done))  # гостевые куки входом не считаются
        self.leave.setToolTip("" if done else "Ты пока нигде не вошёл")
        self.done.setText(f"✓ Готово · {len(done)}" if done else "Готово")
        restyle(self.done, "gook" if done else "go")
        self.state.set("Вход выполнен: " + ", ".join(done) if done else
                       "Выбери площадку, войди в аккаунт и нажми «Готово»")

    def ask_logout(self):
        if self.veil or not cookiejar.logged_in(self.jar):
            return
        self.veil = LogoutVeil(self, cookiejar.logged_in(self.jar),
                               0 if self.full() else RADIUS)
        self.veil.confirmed.connect(self.logout)
        self.veil.finished.connect(self.veil_gone)

    def veil_gone(self):
        self.veil = None

    def logout(self):
        for view in list(self.popups):
            view.close()
        store = self.profile.cookieStore()
        store.deleteAllCookies()
        self.profile.clearHttpCache()
        self.profile.clearAllVisitedLinks()
        self.jar.clear()
        self.save_timer.stop()
        cookiejar.wipe()
        self.view.setUrl(QUrl("about:blank"))
        self.refresh()
        self.state.set("Куки удалены, все входы сброшены")

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(T["bg"]))
        p.setPen(QPen(QColor(T["line"]), 1.5))
        p.drawPath(window_shape(QRectF(self.rect()).adjusted(.75, .75, -.75, -.75),
                                0 if self.full() else RADIUS))

    def closeEvent(self, event):
        if self.veil:
            self.veil.dismiss()
        for view in list(self.popups):
            view.close()
        if self.save_timer.isActive():
            self.save_timer.stop()
            self.save()
        self.closed.emit(cookiejar.logged_in(self.jar))
        event.accept()

    def shutdown(self):
        """Страницы удаляются раньше профиля, иначе Qt падает при выходе."""
        import shiboken6
        if self.save_timer.isActive():
            self.save_timer.stop()
            self.save()
        for view in list(self.popups):
            shiboken6.delete(view)
        self.popups.clear()
        shiboken6.delete(self.view)
