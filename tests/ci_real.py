"""Проверка на настоящей машине сборки (ветка mac, без выпуска): то, что в песочнице не проверить.

Качает нейросети так же, как программа, и гоняет их; в Windows пишет настоящий экран."""
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SHOTS = os.path.abspath("ci-shots")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")
failed = []


def step(name, action):
    try:
        print("OK  ", name, "-", action(), flush=True)
    except Exception as error:
        import traceback
        traceback.print_exc()
        failed.append(name)
        print("FAIL", name, "-", error, flush=True)


def scene():
    from PIL import Image, ImageDraw
    image = Image.new("RGB", (640, 420), (96, 150, 90))
    draw = ImageDraw.Draw(image)
    draw.ellipse((280, 170, 360, 250), fill=(230, 20, 20))
    mask = Image.new("L", image.size, 0)
    ImageDraw.Draw(mask).ellipse((270, 160, 370, 260), fill=255)
    return image, mask


def eraser():
    from lovi.neural import inpaint
    image, mask = scene()
    began = time.time()
    inpaint.prepare()
    loaded = time.time() - began
    began = time.time()
    out = inpaint.erase(image, mask)
    pixel = out.getpixel((320, 210))
    if abs(pixel[0] - 96) > 40 or abs(pixel[1] - 150) > 40:
        raise RuntimeError(f"предмет не стёрся: {pixel}")
    out.save(os.path.join(SHOTS, "eraser.png"))
    return f"центр {pixel}, скачано за {loaded:.0f} с, стирание {time.time() - began:.1f} с"


def upscale(key):
    from lovi.neural import upscaler
    image, _ = scene()
    piece = image.crop((200, 100, 440, 300))
    upscaler.prepare(key)
    began = time.time()
    out = upscaler.upscale(piece, key, 2)
    if out.size != (480, 400):
        raise RuntimeError(str(out.size))
    return f"{key}: {out.size} за {time.time() - began:.1f} с"


def record():
    from PySide6.QtGui import QGuiApplication
    from lovi import convert
    from lovi.screenrec import recorder, sound, system
    app = QGuiApplication.instance() or QGuiApplication([])
    rect = system.monitors()[0]
    options = dict(rect=rect, screen=0, fps=30, cursor=True, mic="",
                   system=sound.system_available())
    take = recorder.Recording(options)
    take.start()
    time.sleep(3)
    take.pause()
    time.sleep(1)
    take.resume()
    time.sleep(2)
    problem = take.problem()
    target = os.path.join(tempfile.mkdtemp(), "rec.mp4")
    take.stop(target)
    info = convert.probe(target)
    if not 3.5 < info["duration"] < 7:
        raise RuntimeError(f"длина {info['duration']}, {problem}")
    return (f"экраны {system.monitors()}, окна {len(system.windows())}, звук {options['system']} "
            f"({take.sound_problem()}), {info['duration']:.2f} с, {os.path.getsize(target)} байт")


def gdigrab():
    """Что именно не нравится FFmpeg при захвате: все варианты с полным выводом."""
    import subprocess
    from lovi import engine
    from lovi.screenrec import system
    x, y, w, h = system.monitors()[0]
    tool = engine.ffmpeg_path()
    base = [tool, "-hide_banner", "-loglevel", "error", "-y", "-f", "gdigrab", "-framerate", "30"]
    variants = {
        "всё": [], "область": ["-offset_x", str(x), "-offset_y", str(y), "-video_size", f"{w}x{h}"],
        "без мыши": ["-draw_mouse", "0"]}
    report = [f"{tool} монитор {(x, y, w, h)}"]
    for name, extra in variants.items():
        ran = subprocess.run([*base, *extra, "-i", "desktop", "-frames:v", "5", "-f", "null", "-"],
                             capture_output=True, timeout=60)
        report.append(f"{name}: {ran.returncode} {ran.stderr.decode('utf-8', 'replace')[-400:]}")
    return "\n".join(report)


def viewers_check():
    """Просмотрщики на настоящей системе: открыть, проверить, снять."""
    import subprocess
    from PIL import Image
    from PySide6.QtCore import QEventLoop, QTimer
    from lovi import engine, typeface, viewers
    from lovi.ui import Window
    typeface.load()
    folder = tempfile.mkdtemp()
    photo = os.path.join(folder, "photo.png")
    Image.new("RGB", (1200, 800), (194, 84, 60)).save(photo)
    clip = os.path.join(folder, "clip.mp4")
    subprocess.run([engine.ffmpeg_path(), "-v", "error", "-y", "-f", "lavfi", "-i",
                    "testsrc2=s=640x360:d=6", "-f", "lavfi", "-i", "sine=f=330:d=6", "-shortest",
                    "-pix_fmt", "yuv420p", clip], check=True)
    document = os.path.join(folder, "doc.pdf")
    Image.new("RGB", (800, 1100), "white").save(document)

    def wait(seconds):
        loop = QEventLoop()
        QTimer.singleShot(int(seconds * 1000), loop.quit)
        loop.exec()

    window, notes = Window(), []
    for kind, path in (("photo", photo), ("player", clip), ("pdf", document)):
        view = viewers.open_viewer(window, kind, path)
        wait(3)
        if kind == "player":
            frame = view.screen_.videoSink().videoFrame()
            notes.append(f"кадр {frame.width()}x{frame.height()}, {view.player.position()} мс")
            if not frame.isValid() or view.player.duration() < 5000:
                raise RuntimeError("видео не играет: " + view.player.errorString())
        if kind == "pdf":
            view.turn(1)
            wait(1)
            if not view.edits.changed:
                raise RuntimeError("PDF не правится")
            view.edits.steps = [view.edits.current]
        view.screen().grabWindow(view.winId()).save(os.path.join(SHOTS, f"view-{kind}.png"))
        view.close()
    return "; ".join(notes) or "ok"


def screens():
    """Окна инструментов на настоящей системе: снимки для глаз."""
    from PySide6.QtCore import QEventLoop, QTimer
    from PySide6.QtWidgets import QApplication
    os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu")
    from lovi import typeface
    from lovi.ui import TOOLS, Window
    app = QApplication.instance() or QApplication([])
    typeface.load()
    window = Window()
    window.show()

    def wait(seconds):
        loop = QEventLoop()
        QTimer.singleShot(int(seconds * 1000), loop.quit)
        loop.exec()

    window.set_section(TOOLS)
    shown = []
    for key in ("qr", "analysis", "upscale", "vector", "record"):
        window.tools.open(key)
        wait(6 if key == "qr" else 1.5)
        window.screen().grabWindow(window.winId()).save(os.path.join(SHOTS, key + ".png"))
        shown.append(key)
    for page in window.tools.pages.values():
        if hasattr(page, "shutdown"):
            page.shutdown()
    window.hide()
    return ", ".join(shown)


def llm():
    """Все модели витрины находятся в хранилище; младшая скачивается и отвечает."""
    import urllib.error
    import urllib.request
    from lovi.llm import catalog, engine, store
    problems = []
    for model in catalog.models():
        try:
            files = store.remote_files(model)
            gb = sum(size for _, size, _ in files) / 1e9
            print("    ", model["key"], [f[0] for f in files], f"{gb:.2f} ГБ", flush=True)
            if not all(digest for _, _, digest in files) or abs(gb - model["gb"]) > model["gb"] * .2:
                problems.append(f"{model['key']}: {gb:.2f} ГБ вместо {model['gb']}")
        except Exception as error:
            problems.append(f"{model['key']}: {error}")
    began = time.time()
    models = store.Store(tempfile.mkdtemp())
    path = models.download("qwen35-2b", lambda *_: None, lambda: False)
    loaded = time.time() - began
    server = engine.Server()
    try:
        server.start(path, lambda *_: None, lambda: False)
        stranger = urllib.request.Request(f"http://127.0.0.1:{server.port}/v1/chat/completions",
                                          b"{}", {"Content-Type": "application/json"})
        try:
            engine.LOCAL.open(stranger, timeout=30)
            problems.append("движок ответил без ключа")
        except urllib.error.HTTPError as error:
            if error.code != 401:
                problems.append(f"без ключа код {error.code}")
        text, speed = server.chat(
            [{"role": "user", "content": "Назови столицу Казахстана одним словом."}],
            False, lambda *_: None, lambda: False, temperature=0)
    finally:
        server.stop()
    if not text.strip():
        problems.append("пустой ответ")
    if problems:
        raise RuntimeError("; ".join(problems))
    memory = "сжатая" if server.compact else "обычная (сжатая не завелась)"
    return f"скачано за {loaded:.0f} с, ответ {text.strip()[:60]!r}, {speed:.0f} ток/с, память разговора {memory}"


def mouse():
    """Настоящая мышь Windows: TouchPad двигает курсор туда, куда просили."""
    import ctypes
    from ctypes import wintypes
    from lovi.touchpad import inject
    user = ctypes.windll.user32
    user.SetCursorPos(300, 300)
    system = inject.system()
    system.move(40, 0)
    system.scroll(0, 120)
    system.key("shift")
    system.text("a")
    time.sleep(.5)
    point = wintypes.POINT()
    user.GetCursorPos(ctypes.byref(point))
    if point.x <= 300:
        raise RuntimeError(f"курсор не сдвинулся: {point.x}")
    return f"курсор ушёл с 300 на {point.x}"


def disk():
    from lovi.disk import scan
    result = scan.scan(os.path.expanduser("~"))
    if not result.root.files:
        raise RuntimeError("пусто")
    return (f"{scan.human(result.root.size)}, файлов {result.root.files}, "
            f"{result.seconds:.0f} с, закрыто {result.denied}")


def voice_speed():
    """Удаление голоса на настоящей модели: процессор и, если есть, видеокарта."""
    import numpy
    from lovi import store as appstore, voice
    from lovi.neural import device
    voice.fetch()
    t = numpy.arange(voice.RATE * 12, dtype=numpy.float32) / voice.RATE
    mix = numpy.stack([numpy.sin(2 * numpy.pi * 220 * t), numpy.sin(2 * numpy.pi * 330 * t)]) * .3
    report = []
    for gpu in (False, True):
        settings = appstore.load_settings()
        settings["gpu"] = gpu
        appstore.save_settings(settings)
        model = voice.open_model()
        began = time.time()
        out = voice.separate(mix.astype(numpy.float32), lambda c: voice.minus_of(c, model))
        if out.shape != mix.shape or not numpy.isfinite(out).all():
            raise RuntimeError("голос: странный результат")
        report.append(f"{'с видеокартой' if gpu else 'процессор'}: {time.time() - began:.1f} с "
                      f"({device.last['where']})")
    settings["gpu"] = False
    appstore.save_settings(settings)
    return f"{device.provider()} · " + "; ".join(report)


if __name__ == "__main__":
    os.makedirs(SHOTS, exist_ok=True)
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication
    QApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
    application = QApplication([])
    step("стереть объект (LaMa)", eraser)
    for key in ("natural", "art", "web"):
        step("увеличение " + key, lambda key=key: upscale(key))
    step("просмотрщики", viewers_check)
    step("удаление голоса и ускорение", voice_speed)
    step("LOVI ИИ", llm)
    step("обход диска", disk)
    if sys.platform == "win32":
        step("мышь TouchPad", mouse)
    if sys.platform == "win32":
        step("захват gdigrab", gdigrab)
        step("запись экрана", record)
        step("окна", screens)
    print("провалено:", failed or "ничего", flush=True)
    sys.stdout.flush()
    os._exit(1 if failed else 0)
