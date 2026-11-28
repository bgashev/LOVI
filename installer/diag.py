"""Временно: что именно роняет встроенный браузер на Mac. Каждый вариант в своём процессе."""
import os
import subprocess
import sys
import tempfile

VARIANTS = ["all", "none", "tips", "clip", "clip-nodrop", "clip-notray", "clip-nowatch", "clip-noserver"]


def one(name):
    os.environ["LOVI_DATA"] = tempfile.mkdtemp()
    sys.path.insert(0, os.getcwd())
    import faulthandler
    faulthandler.enable()
    from PySide6.QtCore import QCoreApplication, QEventLoop, QObject, Qt, QTimer, Signal
    QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
    from PySide6.QtWebEngineWidgets import QWebEngineView
    from PySide6.QtWidgets import QWidget
    from lovi import clip, store, tips
    app = clip.App([])
    if name in ("all", "tips"):
        tips.install(app)
    on = name == "all" or name.startswith("clip")
    store.save_settings({**store.load_settings(), "clip": on, "autostart": False})

    class Nothing(QWidget):
        download, open_app, open_file, closed = Signal(), Signal(), Signal(), Signal()
        found = show_window = quit = off = Signal()

        def __init__(self, *a):
            super().__init__()
            self.icon = None

        def __getattr__(self, _):
            return lambda *a: None

    if name == "clip-nodrop":
        clip.Drop = Nothing
    if name == "clip-nowatch":
        clip.Watcher.set_on = lambda self, on: None
        clip.Watcher.__init__ = lambda self, parent: QObject.__init__(self, parent)
    if name == "clip-noserver":
        clip.listen = lambda *a: None
    from lovi.ui import Window
    if name == "clip-notray":
        Window.tray_ready = lambda self: False
    main = Window()
    main.show()
    view, loop, loaded = QWebEngineView(), QEventLoop(), []
    view.loadFinished.connect(lambda ok: (loaded.append(ok), loop.quit()))
    view.setHtml("<b>ok</b>")
    QTimer.singleShot(60000, loop.quit)
    loop.exec()
    print("tray", bool(main.tray), "loaded", loaded, flush=True)
    main.open_browser()
    for _ in range(200):
        app.processEvents()
    print("OPENED", flush=True)
    os._exit(0)


if len(sys.argv) > 1:
    one(sys.argv[1])
for name in VARIANTS:
    r = subprocess.run([sys.executable, __file__, name], capture_output=True, text=True, timeout=180)
    where = [line.strip() for line in r.stderr.splitlines() if 'File "' in line][:3]
    print("RESULT", name, r.returncode, r.stdout.split("\n")[:2], where, flush=True)
    if r.returncode not in (0, -11):
        print(r.stderr[-1500:])
