"""Самопроверка собранной программы: всё ли лежит внутри и запускается."""
import json
import os
import subprocess
import sys
import tempfile
import traceback


def _run(command, text=None):
    result = subprocess.run(command, input=text, capture_output=True, encoding="utf-8",
                            errors="replace", timeout=120,
                            stdin=subprocess.DEVNULL if text is None else None,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode:
        raise RuntimeError(f"код {result.returncode}: {result.stderr[-500:]}")
    return result.stdout.strip()


def _leave(code):
    """Мгновенный выход. Даже os._exit выгружает DLL, и встроенный браузер иногда на этом падает."""
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL("kernel32")
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        kernel.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
        kernel.TerminateProcess(kernel.GetCurrentProcess(), code)
    os._exit(code)


def run_selftest(report_path) -> int:
    from . import appupdate, engine, prober

    results = {}
    os.environ["LOVI_DATA"] = tempfile.mkdtemp(prefix="lovi-test-")  # не трогаем настоящие данные

    def check(name, action):
        try:
            results[name] = {"ok": True, "info": str(action())[:200]}
        except BaseException:
            results[name] = {"ok": False, "info": traceback.format_exc()[-1500:]}

    def libraries():
        import brotli, certifi, curl_cffi, gallery_dl, mutagen, requests, websockets, yt_dlp, yt_dlp_ejs
        import Cryptodome
        from yt_dlp.extractor import gen_extractor_classes
        return f"{len(list(gen_extractor_classes()))} extractors"

    def ffmpeg(tool):
        path = engine.ffmpeg_path()
        own = sys._MEIPASS if sys.platform == "darwin" else os.path.dirname(sys.executable)
        if not path or not path.startswith(own):
            raise RuntimeError(f"FFmpeg не из программы: {path}")
        suffix = ".exe" if os.name == "nt" else ""
        return _run([os.path.join(os.path.dirname(path), tool + suffix),
                     "-version"]).splitlines()[0]

    def webp():  # обложки в WEBP: без этого кодировщика конвертация упадёт
        listing = _run([engine.ffmpeg_path(), "-hide_banner", "-encoders"])
        if "libwebp" not in listing:
            raise RuntimeError("в FFmpeg нет libwebp")
        return "есть"

    def deno():
        path = engine.deno_path()
        return _run([path, "--version"]).splitlines()[0]

    def gallery():
        return _run(engine.gallery_command({}, ["--version"], "x")[:-3] + ["--version"])

    def probe_child():
        # заведомо неподдерживаемый адрес: важно, что дочерний процесс отвечает
        request = json.dumps({"url": "invalid://x", "settings": {}})
        output = _run(prober.command(), request + "\n")
        if prober.MARK not in output:
            raise RuntimeError("нет ответа: " + output[-300:])
        return "отвечает"

    def window():
        from PySide6.QtCore import QCoreApplication, QEventLoop, Qt, QTimer
        QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
        from PySide6.QtWebEngineWidgets import QWebEngineView
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        from .ui import Window
        main = Window()
        main.show()
        view, loop, loaded = QWebEngineView(), QEventLoop(), []
        view.loadFinished.connect(lambda ok: (loaded.append(ok), loop.quit()))
        view.setHtml("<b>ok</b>")
        QTimer.singleShot(60000, loop.quit)
        loop.exec()
        main.open_browser()
        app.processEvents()
        if loaded != [True] or main.browser is None:
            raise RuntimeError(f"встроенный браузер не заработал: {loaded}")
        main.browser.shutdown()
        main.hide()
        return "окно и браузер открываются"

    def https():
        with appupdate._open("https://pypi.org/pypi/yt-dlp/json") as response:
            return response.status

    check("libraries", libraries)
    check("ffmpeg", lambda: ffmpeg("ffmpeg"))
    check("ffprobe", lambda: ffmpeg("ffprobe"))
    check("webp", webp)
    check("deno", deno)
    check("gallery-dl", gallery)
    check("probe", probe_child)
    check("window", window)
    check("https", https)
    check("update", appupdate.check)
    with open(report_path, "w", encoding="utf-8") as file:
        json.dump(results, file, ensure_ascii=False, indent=1)
    prober.drop()
    # отчёт уже записан: выходим сразу, не разбирая встроенный браузер
    _leave(0 if all(r["ok"] for r in results.values()) else 1)
