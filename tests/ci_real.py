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


if __name__ == "__main__":
    os.makedirs(SHOTS, exist_ok=True)
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication
    QApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
    application = QApplication([])
    step("стереть объект (LaMa)", eraser)
    for key in ("fast", "art", "photo"):
        step("увеличение " + key, lambda key=key: upscale(key))
    if sys.platform == "win32":
        step("запись экрана", record)
        step("окна", screens)
    print("провалено:", failed or "ничего", flush=True)
    sys.stdout.flush()
    os._exit(1 if failed else 0)
