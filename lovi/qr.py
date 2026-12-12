"""«QR-код»: страница с конструктором и мост к программе. Всё считается на компьютере."""
import base64
import json
import os
import re
import zlib

from PySide6.QtCore import QFile, QIODevice, QObject, QUrl, Slot
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QFileDialog

from .qrlib import DATA
from .qrpage import PAGE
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
