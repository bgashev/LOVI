"""Самопроверка собранной программы: всё ли лежит внутри и запускается."""
import faulthandler
import json
import os
import subprocess
import sys
import tempfile
import time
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

    faulthandler.enable()  # если программа упадёт молча, в журнале сборки будет место падения

    def check(name, action):
        print("check:", name, file=sys.stderr, flush=True)
        try:
            results[name] = {"ok": True, "info": str(action())[:200]}
        except BaseException:
            results[name] = {"ok": False, "info": traceback.format_exc()[-1500:]}

    def editor():  # окно редактора открылось, проект стал роликом, исходник отпущен
        import subprocess
        import tempfile
        import time
        from PySide6.QtWidgets import QApplication
        from . import convert
        from .editor import export, media, titles
        from .editor.model import Project
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            source, out = os.path.join(folder, "in.mp4"), os.path.join(folder, "out.mp4")
            subprocess.run([convert.tool(), "-v", "error", "-nostdin", "-y", "-f", "lavfi", "-i",
                            "color=red:s=320x240:r=30:d=1", "-f", "lavfi", "-i", "sine=d=1",
                            "-pix_fmt", "yuv420p", source], check=True,
                           creationflags=convert.NO_WINDOW)
            project = Project("led")
            clip = project.add(media.probe(source, os.path.join(folder, "cache")), "main")
            second = project.split(clip.id, .5)
            clip.anim_in, second.join, second.bright = "pop", "wipe", 1.2
            clip.anim_in_dur = second.join_dur = .3
            info = titles.render("Проба", titles.look("title"), project.size, os.path.join(folder, "cache"))
            title = project.add(info, "text", at=.1, dur=.6)
            title.text, title.anim_out = "Проба", "glitch"
            project.speech[clip.path] = [["Раз", .1, .4], ["два", .5, .9]]
            project.captions = {"on": True}
            export.render(project, out, "small")
            usual, export.LONG = export.LONG, 0  # длинный проект: граф уходит в FFmpeg файлом
            try:
                export.render(project, out, "small")
            finally:
                export.LONG = usual
            main = next(w for w in QApplication.topLevelWidgets() if type(w).__name__ == "Window")
            awake(main, "editor")
            page = main.tools.page
            page.new("led")
            page.take([source], ("main", 0.0))
            end = time.time() + 20
            while not page.project.clips and time.time() < end:
                QApplication.processEvents()
                time.sleep(.02)
            page.do_play()
            end = time.time() + 1.5
            while time.time() < end:
                QApplication.processEvents()
                time.sleep(.01)
            if not page.project.clips or page.engine.decks["main"].image.isNull():
                raise RuntimeError("Cut не показал кадр")
            page.escape()
            size, end = os.path.getsize(out), time.time() + 10
            while True:  # плеер отпускает файл не мгновенно
                QApplication.processEvents()
                try:
                    os.remove(source)
                    return f"{size} байт, исходник отпущен"
                except PermissionError:
                    if time.time() > end:
                        raise
                    time.sleep(.1)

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
        from . import tips
        from .clip import App
        app = QApplication.instance() or App([])
        tips.install(app)  # как при обычном запуске: подсказки тоже должны уживаться с браузером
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

    def main_tools():
        from .ui import TOOLS
        return TOOLS

    def awake(main, key):
        """Открыть инструмент и дождаться его: пока он читается с диска, на его месте заставка."""
        from PySide6.QtWidgets import QApplication
        main.tools.open(key)
        end = time.monotonic() + 60
        while (main.tools.page is None or main.tools.sleepy is not None) and time.monotonic() < end:
            QApplication.processEvents()
            time.sleep(.01)

    def qr():  # страница QR открылась, нарисовала код и сама его прочитала
        from PySide6.QtCore import QEventLoop, QTimer
        from .ui import Window
        main = Window()
        main.show()
        main.set_section(main_tools())
        awake(main, "qr")
        screen = main.tools.page
        loop, seen = QEventLoop(), []

        def ask():
            screen.view.page().runJavaScript(
                "typeof score=='function'&&last.res.length&&app?score():-1",
                lambda v: (seen.append(v), loop.quit()) if v is not None and v >= 0
                else QTimer.singleShot(500, ask))

        QTimer.singleShot(1500, ask)
        QTimer.singleShot(60000, loop.quit)
        loop.exec()
        main.hide()
        if not seen or seen[0] < 80:
            raise RuntimeError(f"QR не заработал: {seen}")
        return f"читаемость {seen[0]}%"

    def https():
        with appupdate._open("https://pypi.org/pypi/yt-dlp/json") as response:
            return response.status

    def pdf():  # картинки в PDF, включая чтение HEIC с айфона
        from PIL import Image
        from . import pdfmaker
        if not pdfmaker.HEIF:
            raise RuntimeError("нет чтения HEIC")
        folder = tempfile.mkdtemp(prefix="lovi-pdf-")
        paths = []
        for ext in ("jpg", "png", "webp", "avif"):
            paths.append(os.path.join(folder, "a." + ext))
            Image.new("RGB", (40, 30), "orange").save(paths[-1])
        result = pdfmaker.make_pdf(paths, folder, "test")
        if result.pages != 4:
            raise RuntimeError(f"не все страницы: {result.skipped}")
        return "4 страницы"

    def squeeze():  # компрессор: пережать PDF и показать страницу
        from PIL import Image
        from . import compress, pdfmaker
        from .compressor import pictures
        folder = tempfile.mkdtemp(prefix="lovi-squeeze-")
        path = os.path.join(folder, "a.jpg")
        Image.effect_noise((900, 600), 40).convert("RGB").save(path, quality=97)
        source = compress.load(pdfmaker.make_pdf([path], folder, "test").path)
        before, after, _ = pictures(source, .3, 0, folder, lambda: False)
        result = compress.compress(source, .3, folder)
        if result.error or before.isNull() or after.isNull():
            raise RuntimeError(result.error or "страница не нарисовалась")
        return f"{source.size} -> {result.size}"

    def video():  # два прохода и звук: именно здесь спотыкался свежий FFmpeg
        from . import compress, convert, engine
        folder = tempfile.mkdtemp(prefix="lovi-video-")
        path = os.path.join(folder, "v.mp4")
        subprocess.run([engine.ffmpeg_path(), "-y", "-v", "error", "-f", "lavfi", "-i",
                        "testsrc2=s=640x360:r=30:d=4", "-f", "lavfi", "-i", "sine=d=4",
                        "-pix_fmt", "yuv420p", "-crf", "12", "-shortest", path],
                       check=True, creationflags=convert.NO_WINDOW, timeout=120)
        source = compress.load(path)
        result = compress.compress(source, .3, folder)
        if result.error:
            raise RuntimeError(result.error)
        return f"{source.size} -> {result.size}"

    def tools():  # «Инструменты»: нейросеть запускается, PDF собирается, FFmpeg режет
        import base64
        import numpy
        import onnxruntime
        import pikepdf
        from . import toolwork
        tiny = base64.b64decode("CAg6NQoOCgF4CgF4EgF5IgNBZGQSAXRaDwoBeBIKCggIARIECgIIAmIPCgF5EgoKCAgBEgQKAggCQgQKABAN")  # складывает число с самим собой
        net = onnxruntime.InferenceSession(tiny, providers=["CPUExecutionProvider"])
        if list(net.run(None, {"x": numpy.ones(2, numpy.float32)})[0]) != [2, 2]:
            raise RuntimeError("нейросеть считает неверно")
        folder = tempfile.mkdtemp(prefix="lovi-tools-")
        paper = os.path.join(folder, "a.pdf")
        document = pikepdf.Pdf.new()
        for _ in range(3):
            document.add_blank_page()
        document.save(paper)
        if toolwork.page_count(toolwork.build_pdf([(paper, 2, 1), (paper, 0, 0)], folder, "b")) != 2:
            raise RuntimeError("PDF собрался не так")
        sound = os.path.join(folder, "s.mp3")
        subprocess.run([engine.ffmpeg_path(), "-y", "-v", "error", "-f", "lavfi", "-i", "sine=d=3",
                        sound], check=True, timeout=60,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        toolwork.trim(sound, .5, 2, folder, fade=True)
        toolwork.preview(sound, .5, 1.5, os.path.join(folder, "p.wav"))
        from . import brush, brushview  # noqa: F401  кисти доехали до сборки
        edits = brush.Edits(64, 64)
        stroke = brush.Stroke(edits, numpy.zeros((64, 64, 3), numpy.uint8), True, 10, smart=True)
        stroke.to(32, 32)
        stroke.finish()
        if edits.cut[32, 32] != 255:
            raise RuntimeError("кисть не рисует")
        from PIL import Image
        from . import photo, voice, voiceparts  # noqa: F401
        from .screen import Screen  # noqa: F401  просмотр видео доехал до сборки
        look = {**photo.neutral(), "tilt": 30, "g": 40, "crop": (0, 0, .5, 1)}
        if photo.render(Image.new("RGBA", (80, 60), "orange"), look).width >= 80:
            raise RuntimeError("фоторедактор не кадрирует")
        piece = numpy.random.random((2, voice.CHUNK)).astype(numpy.float32)
        if numpy.abs(voice.istft(voice.stft(piece), voice.CHUNK) - piece).max() > .001:
            raise RuntimeError("спектр звука считается неверно")
        import segno
        from . import bridge, bridgepage  # noqa: F401
        segno.make("http://192.168.1.5:1/x", error="m", micro=False)
        hub = bridge.Hub(folder)
        try:
            from urllib.request import ProxyHandler, build_opener
            page = build_opener(ProxyHandler({})).open(hub.url, timeout=20).read()
            if b"LOVI" not in page:
                raise RuntimeError("мост с телефоном не отвечает")
        finally:
            hub.close()
        return "onnxruntime " + onnxruntime.__version__

    def fonts():  # свои шрифты доехали до установленной программы
        from . import typeface
        found = typeface.load()
        if not {typeface.TEXT, typeface.DISPLAY, typeface.LOGO} <= found:
            raise RuntimeError(f"нет шрифтов в {typeface.FOLDER}: {found}")
        return "есть"

    check("libraries", libraries)
    check("pdf", pdf)
    check("ffmpeg", lambda: ffmpeg("ffmpeg"))
    check("ffprobe", lambda: ffmpeg("ffprobe"))
    def encoders():  # всё, чем пишет конвертер
        listing = _run([engine.ffmpeg_path(), "-hide_banner", "-encoders"])
        need = ("libx264", "libvpx-vp9", "mpeg4", "gif", "libmp3lame", "libopus", "libvorbis", "aac", "flac")
        lost = [name for name in need if f" {name} " not in listing]
        if lost:
            raise RuntimeError(f"в FFmpeg нет: {lost}")
        return "есть"

    def analysis():  # разбор синтезированного пульса и экран «Пульт»
        import numpy as np
        from PySide6.QtWidgets import QApplication
        from .analysis import engine as brain, model
        from .analysis.page import write_wav
        from .ui import Window
        t = np.arange(44100 * 12) / 44100
        beat = np.exp(-(t % .5) * 18)
        chord = sum(np.sin(2 * np.pi * f * t) for f in (220.0, 261.63, 329.63)) * .12
        sound = (chord + np.sin(2 * np.pi * 110 * t) * beat * .4).astype(np.float32)
        audio = np.stack([sound, sound])
        result = model.prepare(brain.analyze(audio))
        main = Window()
        main.show()
        main.set_section(main_tools())
        awake(main, "analysis")
        page = main.tools.page
        page.path = os.path.join(tempfile.mkdtemp(prefix="lovi-test-"), "pulse.wav")
        write_wav(audio, page.path)
        write_wav(audio, os.path.join(page.temp.name, f"{page.number}.wav"))
        page.show_result(audio, result)
        page.show_state()
        QApplication.processEvents()
        page.lanes.grab()
        page.select(result["chords"][0], False)
        page.now.grab()
        page.shutdown()
        main.hide()
        return f"{result['bpm']['val']} BPM, {len(model.midi(result))} байт MIDI"

    def notes():  # партитура: раскладка в двух потоках, PDF и звук рояля из собранной программы
        import threading
        from PySide6.QtWidgets import QApplication
        from .analysis.score import arrange, engrave, musicxml, piano
        QApplication.instance() or QApplication([])
        chords = [{"start": 2.0 * i, "end": 2.0 * i + 2, "val": value, "st": "sure", "alt": []}
                  for i, value in enumerate(("Am", "F", "C", "G"))]
        song = {"duration": 8.0, "beats": [.5 * i for i in range(16)], "bars": [0.0, 2.0, 4.0, 6.0],
                "chords": chords, "sections": [[0.0, 8.0, "Куплет", "A"]], "size": 4,
                "bpm": {"val": "120"}, "parts": [{"start": 0, "end": 8.0, "val": "C"}]}
        score = arrange.arrange(song, 5)
        xml, options = musicxml.write(score), engrave.Options(title="Проверка")
        done = []
        worker = threading.Thread(target=lambda: done.append(engrave.layout(xml, options)))
        worker.start()
        worker.join()
        pages = engrave.layout(xml, options)
        if not done or not pages:
            raise RuntimeError("ноты не разложились")
        target = os.path.join(tempfile.mkdtemp(prefix="lovi-test-"), "notes.pdf")
        engrave.pdf(target, [(pages, options)])
        audio, _ = piano.render(score)
        if float(abs(audio).max()) < .05:
            raise RuntimeError("рояль молчит")
        from .analysis.score import bows, strings
        band = arrange.arrange(song, 6, band="quartet")
        when, starts = piano.clock(band, False)
        wave = bows.render(band.strings, strings.played(band, band.strings, when), int((starts[-1] + 2) * piano.RATE))
        if float(abs(wave).max()) < .05:
            raise RuntimeError("струнные молчат")
        return f"листов: {len(pages)}, PDF {os.path.getsize(target)} байт"

    def viewing():  # просмотрщики открываются в собранной программе, PDF правится
        import importlib
        import zipfile
        from PIL import Image
        from PySide6.QtWidgets import QApplication
        from . import viewers
        folder = tempfile.mkdtemp(prefix="lovi-test-")
        paths = {kind: os.path.join(folder, name) for kind, name in
                 (("photo", "a.png"), ("pdf", "a.pdf"), ("cdr", "a.cdr"))}
        Image.new("RGB", (120, 90), (255, 90, 50)).save(paths["photo"])
        Image.new("RGB", (200, 300), "white").save(paths["pdf"])
        with zipfile.ZipFile(paths["cdr"], "w") as box:
            box.write(paths["photo"], "previews/page1.png")
        importlib.import_module(".viewers.player", __package__)
        opened = []
        for kind, path in paths.items():
            window = viewers.open_viewer(None, kind, path)
            for _ in range(100):
                QApplication.processEvents()
                if kind == "pdf" or (window.canvas.image.width() == 120):
                    break
                time.sleep(.05)
            if kind == "pdf":
                window.turn(1)
                if window.doc.pageCount() != 1 or not window.edits.changed:
                    raise RuntimeError("PDF не открылся или не правится")
                window.edits.steps = [window.edits.current]
            elif window.canvas.image.width() != 120:
                raise RuntimeError(f"{kind}: картинка не показалась")
            window.close()
            opened.append(kind)
        from .viewers import arc
        packed = arc.create([paths["photo"]], os.path.join(folder, "a.7z"), "7z", password="1")
        arc.test(packed, "1")
        locked = arc.create([paths["photo"]], os.path.join(folder, "b.zip"), "zip", password="1")
        arc.test(locked, "1")
        window = viewers.open_viewer(None, "archive", packed)
        window.close()
        try:
            from .torrent import engine
        except ImportError:
            if sys.platform != "darwin":  # на старых macOS модуля может не быть
                raise
            opened.append("торрент недоступен")
        else:
            made = engine.create(paths["photo"], os.path.join(folder, "a.torrent"))
            session = engine.Engine(os.path.join(folder, "torrents"),
                                    {"enable_dht": False, "listen_interfaces": "127.0.0.1:0",
                                     "enable_upnp": False, "enable_natpmp": False})
            session.add(engine.parse(made), folder, paused=True)
            session.shutdown()
            importlib.import_module(".viewers.torrent", __package__)
            opened.append("torrent")
        return ", ".join(opened + ["archive"])

    def newtools():  # увеличение, вектор, ластик и запись: модули доехали и окна открываются
        from PIL import Image, ImageDraw
        from PySide6.QtWidgets import QApplication
        from . import vectorize
        from .screenrec import sound
        from .ui import Window
        folder = tempfile.mkdtemp(prefix="lovi-test-")
        picture = Image.new("RGB", (240, 160), "white")
        ImageDraw.Draw(picture).ellipse((40, 30, 200, 130), fill=(255, 90, 50))
        path = os.path.join(folder, "circle.png")
        picture.save(path)
        flat, _ = vectorize.flatten(vectorize.prepared(picture.convert("RGBA")), "logo")
        svg = vectorize.trace(flat, "logo", 2, picture.size)
        if "<path" not in svg:
            raise RuntimeError("трассировка не дала контуров")
        vectorize.write_pdf(svg, os.path.join(folder, "circle.pdf"))
        if sys.platform == "win32" and sound.library() is None:
            raise RuntimeError("не загрузился модуль звука для записи экрана")
        main = Window()
        main.show()
        main.set_section(main_tools())
        opened = []
        for key in ("upscale", "vector", "record", "eraser"):
            if key == "eraser":
                main.tools.open_mode(key, path, lambda *_: None)
            else:
                awake(main, key)
            page = main.tools.page
            QApplication.processEvents()
            page.grab()
            opened.append(page.key)
        for page in main.tools.pages.values():
            if hasattr(page, "shutdown"):
                page.shutdown()
        main.hide()
        if len(set(opened)) != 4:
            raise RuntimeError(f"открылось не всё: {opened}")
        return f"контуров: {vectorize.count_paths(svg)}"

    check("webp", webp)
    check("encoders", encoders)
    check("deno", deno)
    check("gallery-dl", gallery)
    def llm_check():
        from .llm import engine, store
        binary = engine.server_path()
        if not binary:
            raise RuntimeError("в сборке нет llama-server")
        flags = 0x08000000 if os.name == "nt" else 0
        out = subprocess.run([binary, "--version"], capture_output=True, timeout=60,
                             cwd=os.path.dirname(binary), creationflags=flags)
        if out.returncode:
            raise RuntimeError(f"движок не запустился: {out.returncode}")
        return f"память {store.memory_gb():.0f} ГБ"

    def new_tools():
        from .disk import scan
        from .touchpad import inject, server
        if "TouchPad" not in server.PAGE.read_text(encoding="utf-8"):
            raise RuntimeError("нет страницы тачпада")
        mouse = inject.system()
        mouse.allowed()
        server.Hub(mouse).stop()
        with tempfile.TemporaryDirectory() as folder:
            with open(os.path.join(folder, "a.bin"), "wb") as file:
                file.write(b"x" * 100_000)
            if scan.scan(folder).root.files != 1:
                raise RuntimeError("обход папки не сошёлся")
        return f"дисков: {len(scan.volumes())}"

    check("touchpad-disk", new_tools)

    def visor():
        from PIL import Image
        from .lock import alive
        from .visor import art, face, owner, tracker
        if face.Faces().find(Image.new("RGB", (640, 480))) is not None:
            raise RuntimeError("на пустом кадре нашлось лицо")
        if len(owner.Numbers().of(Image.new("RGB", (112, 112)), owner.PLACES)) != owner.SIZE:
            raise RuntimeError("узнавание лица не открылось")
        if tracker.Tracker().find(Image.new("RGB", (640, 480))) is not None:
            raise RuntimeError("на пустом кадре нашлась рука")
        score, _dark = alive.Alive().score(Image.new("RGB", (640, 480)), (220, 120, 200, 240))
        if not 0 <= score <= 1:
            raise RuntimeError("проверка живого лица не открылась")
        for key, *_ in art.GESTURES:       # без окна QPixmap не открыть: проверяем сам файл
            with Image.open(art.ICONS / f"{key}.png") as picture:
                picture.verify()
        return "сети и руки на месте"

    check("visor", visor)

    def locker():
        from .locker import guard as locker_guard, keys as locker_keys, vault as locker_vault
        with tempfile.TemporaryDirectory() as folder:
            source, box = os.path.join(folder, "a.txt"), os.path.join(folder, "a.lovilock")
            with open(source, "wb") as out:
                out.write(b"locker" * 1000)
            safe = locker_keys.Keys(folder)
            code, private, data = safe.make("2580")
            safe.write(data)
            locker_vault.pack(source, box, safe.public(), safe.code_blob(), "selftest")
            locker_vault.unpack(box, safe.open_pin("2580"), os.path.join(folder, "b.txt"))
            with open(os.path.join(folder, "b.txt"), "rb") as back:
                if back.read() != b"locker" * 1000:
                    raise RuntimeError("расшифрованное не совпало")
        if sys.platform == "win32" and getattr(sys, "frozen", False) and not locker_guard.program():
            raise RuntimeError("в сборке нет LockerGuard.exe")
        return "шифрует и расшифровывает, PIN держится"

    check("locker", locker)

    def phone_camera():
        from .phonecam import cert, server
        if "Камера" not in server.PAGE.read_text(encoding="utf-8"):
            raise RuntimeError("нет страницы камеры")
        with tempfile.TemporaryDirectory() as folder:
            server.Hub(certificate=cert.ensure(folder, "127.0.0.1")).stop()
        return "https"

    check("phone-camera", phone_camera)

    def scanner():
        """Сканер нот: страница для телефона, словари движка и графы сильного удаления лежат внутри."""
        import zipfile
        from pathlib import Path
        from .neural import erasenet
        from .omr import session
        from .omr.reader import instruments, links, net, revise, write
        if "Сканер нот" not in session.PAGE.read_text(encoding="utf-8"):
            raise RuntimeError("нет страницы сканера")
        if not (instruments and links and revise and write and (Path(net.__file__).parent / "NOTICE").is_file()):
            raise RuntimeError("движок нот собран не целиком")
        with zipfile.ZipFile(Path(erasenet.__file__).with_name("erase.zip")) as box:
            box.testzip()
        return f"знаков: {len(net.CLASSES)}"

    check("scanner", scanner)

    def paper_scanner():
        """«Сканер» собирает двухцветный и цветной PDF в отдельном процессе."""
        from PIL import Image, ImageDraw
        from . import heavy
        from .omr import leaf
        from .scan import ink
        leaf.net(), leaf.embed(b"")        # сеть, которая ищет лист, лежит внутри
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            source = os.path.join(folder, "page.png")
            page = Image.new("RGB", (700, 990), "white")
            ImageDraw.Draw(page).rectangle((90, 90, 400, 120), fill="black")
            page.save(source)
            made = heavy.book({"pages": [{"flat": source, "look": ink.Look().turned(v).pack()} for v in ("bw", "color")],
                               "folder": folder, "name": "scan", "text": False})
            return f"{made['pages']} листа, {made['bytes']} байт"

    check("paper-scanner", paper_scanner)

    def hearing_apart():
        """Процесс модели речи поднимается: без модели он отвечает понятным отказом."""
        from .llm import hear, hearing
        try:
            hearing.Far(os.path.join(tempfile.gettempdir(), "no-such-model")).close()
        except hear.Failed as said:
            return f"ответил: {said}"
        raise RuntimeError("модели нет, а процесс её открыл")

    check("hearing-apart", hearing_apart)
    def voice_check():
        command = [sys.executable, "--voice-check"] if getattr(sys, "frozen", False) else \
            [sys.executable, "-c", "import sherpa_onnx"]
        flags = 0x08000000 if os.name == "nt" else 0
        out = subprocess.run(command, capture_output=True, timeout=90, creationflags=flags)
        if out.returncode:
            raise RuntimeError(f"озвучка не загрузилась: {out.returncode}")
        return "озвучка на месте"

    def helpers():
        """Помощники со своими именами в диспетчере задач: каждый запускается своим файлом."""
        from . import roles
        if os.name != "nt" or not getattr(sys, "frozen", False):
            return "только в сборке для Windows"
        for role, (file, _) in roles.ROLES.items():
            out = subprocess.run(roles.command(role, "--role-check"), capture_output=True, timeout=90, creationflags=0x08000000)
            said = out.stdout.decode("utf-8", "replace").strip()
            if said != file:
                raise RuntimeError(f"{file}: код {out.returncode}, ответ {said!r} {out.stderr.decode('utf-8', 'replace')[-300:]}")
        return f"{len(roles.ROLES)} на месте"

    check("helpers", helpers)

    def desk_side():  # Dock и «Чинить раскладку»: всё, что просит у Windows, отвечает на настоящей системе
        from .hotkey import spell
        if spell.judge("ghbdtn/") != "привет.":
            raise RuntimeError("словари раскладки не читаются")
        if os.name != "nt":
            return "словари на месте"
        from PySide6.QtCore import QRectF
        from PySide6.QtWidgets import QApplication, QWidget
        from .dock import keeper, service, win
        from .dock.extra import Preview
        from .hotkey import guard, system
        app, said = QApplication.instance(), []

        def spin(seconds):
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                app.processEvents()
                time.sleep(.01)
        keys = guard.Board()
        letter = keys.sign(0x47, 0x22, False, False, keys.of("en"))
        if letter != "g":
            raise RuntimeError(f"клавиша G дала {letter!r}, раскладки: {[hex(h & 0xFFFFFFFF) for h in keys.layouts()]}")
        said.append(f"раскладка {keys.current() or '?'}, поле {guard.field()}, полный экран {keys.playing()}")
        listener = guard.Guard()
        listener.start()
        spin(.4)
        if not listener.thread.is_alive():
            raise RuntimeError("клавиатуру слушать не получилось")
        listener.stop()

        class Host(QWidget):
            settings, tools = {}, None
        note = subprocess.Popen(["notepad.exe"])
        spin(3)
        found = [one for one in win.opened() if "notepad" in one[2].lower()]
        if not found:
            raise RuntimeError(f"Блокнот открыт, а в списке окон его нет: {win.opened()[:5]}")
        show = Preview()
        show.open("k", [(found[0][0], found[0][1])], QRectF(400, 500, 50, 50), "b", app.primaryScreen().geometry())
        spin(.3)
        said.append(f"миниатюра {show.live[0].size()}")
        if not show.live[0].handle or not all(show.live[0].size()):
            raise RuntimeError("живая миниатюра окна не завелась")
        show.shut()
        dock = service.Dock(Host())
        dock.set(on=True, media=True, clock=True)
        spin(2)
        if dock.bar is None or not dock.bar.others:
            raise RuntimeError("док не увидел открытую программу")
        dock.set(pos="l")
        spin(.5)
        dock.set(on=False)
        dock.shutdown()
        said.append(f"звук {win.Meter().now():.2f}, корзина {win.bin_full()}")
        note.kill()
        if keeper.bars():                                           # панель спрятали, «программа» умерла — сторож вернул
            was = keeper.state()
            dummy = subprocess.Popen(["ping", "-n", "60", "127.0.0.1"], stdout=subprocess.DEVNULL, creationflags=0x08000000)
            from . import roles
            dog = subprocess.Popen(roles.command("dock", "--dock-keeper", str(dummy.pid), str(was)), creationflags=0x08000000)
            quiet = 0
            for _ in range(24):                                     # как в программе: Проводник показал снова — прячем снова
                if keeper.seen():
                    keeper.show(False)
                    quiet = 0
                spin(.25)
                quiet = 0 if keeper.seen() else quiet + 1
                if quiet > 5:
                    break
            hidden = quiet > 5
            dummy.kill()
            end = time.monotonic() + 25
            while (not keeper.seen() or keeper.state() != was) and time.monotonic() < end:
                spin(.2)
            back = keeper.seen() and keeper.state() == was
            if not back:
                keeper.show(True, was)
            dog.kill()
            if not hidden or not back:
                raise RuntimeError(f"панель задач: спряталась {hidden}, вернулась {back}, состояние {was} → {keeper.state()}")
            said.append("панель задач прячется и возвращается")
        else:
            said.append("панели задач на этой машине нет")
        return ", ".join(said)

    check("llm", llm_check)
    check("media", voice_check)
    check("probe", probe_child)
    check("window", window)
    check("deskside", desk_side)
    check("qr", qr)
    check("editor", editor)
    check("analysis", analysis)
    check("notes", notes)
    check("newtools", newtools)
    check("viewers", viewing)
    check("fonts", fonts)
    check("tools", tools)
    check("compress_video", video)
    check("compress", squeeze)  # после окна: нужен запущенный Qt
    check("https", https)
    check("update", appupdate.check)
    with open(report_path, "w", encoding="utf-8") as file:
        json.dump(results, file, ensure_ascii=False, indent=1)
    prober.drop()
    # отчёт уже записан: выходим сразу, не разбирая встроенный браузер
    _leave(0 if all(r["ok"] for r in results.values()) else 1)
