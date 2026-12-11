"""«QR-код» внутри главного окна."""
import json
import os

from PySide6.QtCore import QMarginsF, QRect, QRectF, QSizeF, Qt, QUrl
from PySide6.QtGui import QColor, QPageLayout, QPageSize
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView

from . import qr, stats
from .store import data_dir
from .parts import font
from .studio import TOP, FullPage
from .toolparts import heading, painter
from .voiceparts import fill
from .widgets import T

SIDE = 22


class QrScreen(FullPage):
    key, title, empty = "qr", "QR-код", ""
    want, least = (1180, 840), (980, 700)

    def __init__(self, box):
        super().__init__(box)
        self.printer, self.theme, self.note = None, "", ""
        self.view = QWebEngineView(self)
        self.view.setContextMenuPolicy(Qt.NoContextMenu)
        page = self.view.page()
        page.settings().setAttribute(QWebEngineSettings.LocalContentCanAccessFileUrls, True)
        self.bridge, self.channel = qr.Bridge(self), QWebChannel(self)
        self.channel.registerObject("app", self.bridge)
        page.setWebChannel(self.channel)

    def status(self):
        return "Всё рисуется на этом компьютере"

    def refresh(self):
        self.load()
        self.arrange()
        self.update()

    def take(self, paths):
        pass

    def arrange(self):
        if not hasattr(self, "view"):
            return
        self.back_btn.setGeometry(SIDE, TOP, 40, 40)
        self.back_btn.setStyleSheet(f"QPushButton {{ background: {T['card']}; border: none; "
                                    "border-radius: 20px; }")
        self.nav_btn.adjustSize()
        self.nav_btn.setGeometry(self.width() - SIDE - self.nav_btn.width(), TOP,
                                 self.nav_btn.width(), 40)
        area = QRect(SIDE, TOP + 56, self.width() - 2 * SIDE, self.height() - TOP - 76)
        self.view.setGeometry(area)
        self.view.setZoomFactor(min(1.15, max(.75, min(area.width() / 1110, area.height() / 690))))

    def paintEvent(self, _):
        p = painter(self)
        p.setFont(heading(20))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(SIDE + 52, TOP - 1, 400, 26), Qt.AlignLeft | Qt.AlignVCenter, self.title)
        tag = QRectF(SIDE + 60 + p.fontMetrics().horizontalAdvance(self.title), TOP + 4, 40, 17)
        p.setPen(Qt.NoPen)
        p.setBrush(fill())
        p.drawRoundedRect(tag, 8.5, 8.5)
        p.setFont(font(10, False))
        p.setPen(QColor(T["mu"]))
        p.drawText(tag, Qt.AlignCenter, "BETA")
        p.setFont(font(11, False))
        p.drawText(QRectF(SIDE + 52, TOP + 25, 400, 16), Qt.AlignLeft | Qt.AlignVCenter,
                   self.status())

    def load(self):
        """Грузим заново только когда сменилась тема: набранное иначе не теряется."""
        theme = qr.theme_css()
        if theme == self.theme:
            return
        self.theme = theme
        # страница из файла, а не setHtml: так ей доступны шрифты программы
        path = os.path.join(str(data_dir()), "qr.html")
        with open(path, "w", encoding="utf-8") as file:
            file.write(qr.html())
        self.view.page().setBackgroundColor(QColor(T["bg"]))
        self.view.setUrl(QUrl.fromLocalFile(path))

    def retheme(self):
        super().retheme()
        self.load()

    def hideEvent(self, event):
        self.view.page().runJavaScript("window.pop=null")
        super().hideEvent(event)

    # --- то, что зовёт мост ----------------------------------------------------------
    def folder(self):
        folder = self.box.host.settings.get("folder") or os.path.expanduser("~")
        return folder if os.path.isdir(folder) else os.path.expanduser("~")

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
