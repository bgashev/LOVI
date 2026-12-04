"""«QR-код»: отдельное окно, внутри страница с конструктором. Всё считается на компьютере."""
import base64
import json
import os
import re
import zlib

from PySide6.QtCore import (QFile, QIODevice, QMarginsF, QObject, QSizeF, Qt, QUrl, Slot)
from PySide6.QtGui import QColor, QPageLayout, QPageSize, QRegion
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QVBoxLayout, QWidget

from . import stats
from .frame import Drops, make_grips, place_grips
from .qrlib import DATA
from .qrpage import PAGE
from .typeface import DISPLAY
from .widgets import T, label, window_shape

RADIUS, TOP = 24, 50
FONTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")
FACES = (("Onest", 400, "LOVIText-Regular"), ("Onest", 600, "LOVIText-SemiBold"),
         ("Onest", 800, "LOVIText-ExtraBold"), ("Unbounded", 700, "LOVIDisplay-Bold"))


def safe_name(name, taken=()):
    """Имя файла из пачки: без запрещённых знаков и без повторов."""
    stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", str(name)).strip(" .")[:80] or "qr"
    if re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)", stem):
        stem += "_"
    out, n = stem, 2
    while out.lower() in taken:
        out, n = f"{stem}-{n}", n + 1
    return out


def theme_css():
    light = QColor(T["bg"]).lightness() > 128
    pairs = dict(bg="bg", card="card", c2="soft", line="line", ac="ac", tx="fg", mu="mu", on="on")
    colors = "".join(f"--{css}:{T[key]};" for css, key in pairs.items())
    return f":root{{{colors}--light:{int(light)};color-scheme:{'light' if light else 'dark'}}}"


def html():
    faces = "".join(
        f"@font-face{{font-family:'{family}';font-weight:{weight};src:url("
        f"'{QUrl.fromLocalFile(os.path.join(FONTS, name + '.ttf')).toString()}')}}"
        for family, weight, name in FACES)
    channel = QFile(":/qtwebchannel/qwebchannel.js")
    channel.open(QIODevice.ReadOnly)
    libs = bytes(channel.readAll()).decode() + ";\n" + zlib.decompress(
        base64.b64decode(DATA)).decode()
    return (PAGE.replace("/*HEAD*/", faces + theme_css(), 1)
            .replace("/*LIBS*/", libs.replace("</script", "<\\/script"), 1))


class Bridge(QObject):
    """То, что страница не может сама: диалоги и запись файлов."""

    def __init__(self, window):
        super().__init__(window)
        self.window = window

    @Slot(str, str, str, int, int)
    def save(self, kind, name, data, wide, high):
        if kind not in ("svg", "png", "pdf"):
            return
        stem = safe_name(os.path.splitext(name)[0])
        path, _ = QFileDialog.getSaveFileName(
            self.window, "Сохранить QR", os.path.join(self.window.folder(), f"{stem}.{kind}"),
            f"{kind.upper()} (*.{kind})")
        if not path:
            return
        if not path.lower().endswith("." + kind):
            path += "." + kind
        if kind == "pdf":
            return self.window.print_pdf(path, data, wide, high)
        try:
            raw = (base64.b64decode(data.split(",", 1)[1]) if kind == "png"
                   else data.encode("utf-8"))
            with open(path, "wb") as file:
                file.write(raw)
        except (OSError, ValueError, IndexError):
            return self.window.toast("Не получилось сохранить файл")
        self.window.saved("Сохранено: " + os.path.basename(path))

    @Slot(str)
    def batch(self, text):
        folder = QFileDialog.getExistingDirectory(self.window, "Куда сложить коды",
                                                  self.window.folder())
        if not folder:
            return
        taken, done = {os.path.splitext(f)[0].lower() for f in os.listdir(folder)
                       if f.lower().endswith(".svg")}, 0
        try:
            for name, svg in json.loads(text):
                stem = safe_name(name, taken)
                with open(os.path.join(folder, stem + ".svg"), "w", encoding="utf-8") as file:
                    file.write(svg)
                taken.add(stem.lower())
                done += 1
        except (OSError, ValueError):
            return self.window.toast(f"Сохранено {done}, дальше не получилось")
        self.window.saved(f"Сохранено кодов: {done}")


class QrWindow(QWidget):
    def __init__(self, host):
        super().__init__(host, Qt.Window | Qt.FramelessWindowHint | Qt.WindowMinMaxButtonsHint)
        self.host, self.press_at, self.printer, self.theme = host, None, None, ""
        self.setWindowTitle("LOVI: QR-код")
        room = self.screen().availableGeometry()
        self.resize(min(1140, room.width() - 40), min(790, room.height() - 40))
        self.setMinimumSize(900, 620)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 12)
        box.setSpacing(0)
        head = QHBoxLayout()
        head.setContentsMargins(22, 0, 0, 0)
        self.title = label("LOVI · QR-код")
        self.title.setStyleSheet(f"font-family: '{DISPLAY}'; font-size: 15px; font-weight: 800;")
        self.title.setFixedHeight(TOP)
        self.title.setAttribute(Qt.WA_TransparentForMouseEvents)
        head.addWidget(self.title, 1)
        box.addLayout(head)
        self.view = QWebEngineView()
        self.view.setContextMenuPolicy(Qt.NoContextMenu)
        box.addWidget(self.view, 1)
        page = self.view.page()
        page.settings().setAttribute(QWebEngineSettings.LocalContentCanAccessFileUrls, True)
        self.bridge, self.channel = Bridge(self), QWebChannel(self)
        self.channel.registerObject("app", self.bridge)
        page.setWebChannel(self.channel)
        self.drops = Drops(self, self.showMinimized, self.toggle_max, self.close)
        self.grips = make_grips(self)

    def folder(self):
        folder = self.host.settings.get("folder") or os.path.expanduser("~")
        return folder if os.path.isdir(folder) else os.path.expanduser("~")

    def load(self):
        """Грузим заново только когда сменилась тема: набранное иначе не теряется."""
        theme = theme_css()
        if theme == self.theme:
            return
        self.theme = theme
        # страница из файла, а не setHtml: так ей доступны шрифты программы
        from .store import data_dir
        path = os.path.join(str(data_dir()), "qr.html")
        with open(path, "w", encoding="utf-8") as file:
            file.write(html())
        self.view.page().setBackgroundColor(QColor(T["bg"]))
        self.view.setUrl(QUrl.fromLocalFile(path))
        self.update()

    def open(self):
        self.load()
        self.show()
        self.raise_()
        self.activateWindow()

    def toast(self, text):
        self.view.page().runJavaScript(f"toast({json.dumps(text)})")

    def saved(self, text):
        stats.track("tool.qr")
        self.toast(text)

    def print_pdf(self, path, svg, wide, high):
        """Векторный PDF: страница шириной 100 мм, высота по пропорции макета."""
        if self.printer:
            return self.toast("Предыдущий PDF ещё готовится")
        page = self.printer = QWebEnginePage(self)
        layout = QPageLayout(
            QPageSize(QSizeF(100, 100 * high / max(wide, 1)), QPageSize.Millimeter, "QR",
                      QPageSize.ExactMatch), QPageLayout.Portrait, QMarginsF())

        def done(_path, ok):
            self.printer = None
            page.deleteLater()
            self.saved("PDF сохранён") if ok else self.toast("PDF не получился")

        def loaded(ok):
            if ok:
                page.printToPdf(path, layout)
            else:
                done(path, False)

        page.pdfPrintingFinished.connect(done)
        page.loadFinished.connect(loaded)
        page.setHtml("<style>*{margin:0;padding:0}html,body{overflow:hidden;"
                     "-webkit-print-color-adjust:exact}svg{display:block;width:100vw;"
                     "height:auto}</style>" + svg)

    # --- рамка окна: так же, как у встроенного браузера ---
    def full(self):
        return self.isMaximized() or self.isFullScreen()

    def toggle_max(self):
        self.showNormal() if self.isMaximized() else self.showMaximized()

    def shape_window(self):
        if self.full():
            self.clearMask()
        else:
            self.setMask(QRegion(window_shape(self.rect(), RADIUS).toFillPolygon().toPolygon()))
        for grip in self.grips:
            grip.setVisible(not self.full())
            grip.raise_()
        place_grips(self.grips, self.width(), self.height())
        self.drops.move(self.width() - self.drops.width() - 18, 6)
        self.drops.raise_()
        self.view.setZoomFactor(min(1.15, max(.7, min(self.width() / 1120,
                                                      (self.height() - TOP) / 735))))

    def resizeEvent(self, _):
        self.shape_window()

    def changeEvent(self, event):
        if event.type() == event.Type.WindowStateChange and hasattr(self, "grips"):
            self.shape_window()
        super().changeEvent(event)

    def paintEvent(self, _):
        from PySide6.QtGui import QPainter
        QPainter(self).fillRect(self.rect(), QColor(T["bg"]))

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

    def closeEvent(self, event):
        super().closeEvent(event)
        self.view.page().runJavaScript("pop=null")
