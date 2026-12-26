"""«QR-код»: страница с конструктором и мост к программе. Всё считается на компьютере."""
import base64
import json
import os
import re
import threading
import zlib

from PySide6.QtCore import QFile, QIODevice, QObject, QUrl, Signal, Slot
from PySide6.QtGui import QColor, QDesktopServices, QGuiApplication
from PySide6.QtWidgets import QFileDialog

from . import qreye
from .qrlib import DATA
from .qrpage import PAGE
from .store import data_dir
from .voiceparts import fill
from .widgets import T

FONTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")
FACES = (("Onest", 400, "LOVIText-Regular"), ("Onest", 600, "LOVIText-SemiBold"),
         ("Onest", 800, "LOVIText-ExtraBold"),
         ("Geologica", 700, "LOVIHead-Bold"))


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
    glass = ("--glass:linear-gradient(#fff,#ffffffb0);--knob:linear-gradient(#fffffff2,#ffffffa0);"
             "--rim:#ffffff;--pane:#ffffffa8;" if light else
             "--glass:linear-gradient(#ffffff2b,#ffffff17);--knob:linear-gradient(#ffffffd0,#ffffff90);"
             "--rim:#ffffff22;--pane:#ffffff1f;")
    return (f":root{{{colors}--fill:{fill().name()};{glass}--light:{int(light)};"
            f"color-scheme:{'light' if light else 'dark'}}}")


def html():
    faces = "".join(
        f"@font-face{{font-family:'{family}';font-weight:{weight};src:url("
        f"'{QUrl.fromLocalFile(os.path.join(FONTS, name + '.ttf')).toString()}')}}"
        for family, weight, name in FACES)
    channel = QFile(":/qtwebchannel/qwebchannel.js")
    channel.open(QIODevice.ReadOnly)
    libs = bytes(channel.readAll()).decode() + ";\n" + zlib.decompress(
        base64.b64decode(DATA)).decode()
    return (PAGE.replace("/*HEAD*/", faces, 1).replace("/*THEME*/", theme_css(), 1)
            .replace("/*LIBS*/", libs.replace("</script", "<\\/script"), 1))


class Bridge(QObject):
    """То, что страница не может сама: диалоги и запись файлов."""

    checked = Signal(int, str)          # проверка: номер, [[имя, прочиталось ли], …]
    found = Signal(str, str)            # что прочитали: список и примечание

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.want = None                # самая свежая проверка: старые не досчитываем
        self.bell = threading.Condition()
        self.alive = True
        threading.Thread(target=self.work, daemon=True).start()
        self.found.connect(lambda rows, note: self.window.run(f"scanned({rows},{json.dumps(note)})"))

    # --- проверка и чтение: движком программы, в своём потоке ---
    def work(self):
        while True:
            with self.bell:
                while self.want is None:
                    self.bell.wait()
                ident, picture, text = self.want
                self.want = None
            if not self.alive:
                return
            res = qreye.exam(picture, text, lambda: self.want is not None)
            if res is not None:
                try:
                    self.checked.emit(ident, json.dumps(res, ensure_ascii=False))
                except RuntimeError:            # окно уже закрыли
                    return

    @Slot(int, str, str)
    def check(self, ident, picture, text):
        with self.bell:
            self.want = ident, picture, text
            self.bell.notify()

    def stop(self):
        self.alive = False
        self.check(0, "", "")

    def tell(self, codes, note=""):
        from .screentext import engine
        rows = []
        for raw in codes:
            kind, lines, url = engine.explain(raw)
            rows.append({"kind": kind, "rows": lines, "url": url, "raw": raw})
        self.found.emit(json.dumps(rows, ensure_ascii=False).replace("</", "<\\/"), note)

    @Slot(str)
    def scan(self, picture):
        def job():
            try:
                self.tell(qreye.read(picture))
            except Exception:
                self.tell([], "Это не картинка, открыть не вышло")
        threading.Thread(target=job, daemon=True).start()

    @Slot()
    def paste(self):
        image = QGuiApplication.clipboard().image()
        if image.isNull():
            return self.tell([], "В буфере нет картинки. Скопируй её или сними кусок экрана")
        threading.Thread(target=lambda: self.tell(qreye.read(image)), daemon=True).start()

    @Slot()
    def capture(self):
        self.window.capture()

    @Slot(str)
    def open(self, url):
        address = QUrl(url)
        if address.scheme().lower() in ("http", "https", "tel", "mailto"):
            QDesktopServices.openUrl(address)

    @Slot(str)
    def copy(self, text):
        QGuiApplication.clipboard().setText(text)

    # --- память страницы ---
    def memo(self):
        return os.path.join(str(data_dir()), "qr.json")

    @Slot(str)
    def remember(self, text):
        try:
            with open(self.memo() + ".new", "w", encoding="utf-8") as file:
                file.write(text)
            os.replace(self.memo() + ".new", self.memo())
        except OSError:
            pass

    @Slot(result=str)
    def recall(self):
        try:
            with open(self.memo(), encoding="utf-8") as file:
                return file.read()
        except OSError:
            return ""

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
