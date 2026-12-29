"""Временно: сколько стоит один шаг растяжения окна на LOVI AI."""
import cProfile, os, pstats, statistics, sys, tempfile, time
root = os.path.abspath(sys.argv[1])
sys.path.insert(0, root)
os.chdir(root)
os.environ["HOME"] = os.environ["LOCALAPPDATA"] = os.environ["LOVI_DATA"] = tempfile.mkdtemp()
os.environ["LOVI_SEASON"] = "1"
from PySide6.QtWidgets import QApplication
app = QApplication([])
from lovi import typeface
typeface.load()
from lovi import snow, ui, widgets
from lovi.llm.page import LlmPage
snow.reduced_motion = lambda: False


def pump(sec):
    end = time.monotonic() + sec
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(.005)


w = ui.Window()
widgets.T.update(widgets.THEMES["dark"])
w.resize(1100, 760)
w.show()
w.open_target("llm")
pump(2)
page = w.findChild(LlmPage)


def field():
    page.gate.lock = lambda *a, **k: None      # без модели поле закрывала капсула «Скачать»
    page.gate.locked = False
    page.gate.unlock()
    page.drift.place()
    pump(.5)
    if page.drift.heights:
        page.drift.heights = list(page.drift.limit)
        page.drift.changed()
    print("  снег виден:", page.drift.isVisible(), "platform", app.platformName())


def run(label):
    times = []
    for i in range(60):
        width = 1100 + (i if i < 30 else 60 - i) * 14
        began = time.perf_counter()
        w.resize(width, 760)
        w.repaint()
        times.append((time.perf_counter() - began) * 1000)
        app.processEvents()
    times.sort()
    print(f"  {label}: median {statistics.median(times):.1f} ms, p90 {times[53]:.1f}, max {times[-1]:.1f}")


def clock(label, deed, n=30):
    began = time.perf_counter()
    for _ in range(n):
        deed()
    print(f"  {label}: {(time.perf_counter() - began) / n * 1000:.2f} ms")


field()
run("снег есть")
snow.switch(False)
page.drift.place()
run("без снега")
snow.switch(True)
field()
clock("drift.outline", page.drift.outline)
clock("drift.remask", lambda: (setattr(page.drift, "masked", None), page.drift.remask()))
clock("drift.repaint", page.drift.repaint)
clock("dock.repaint", page.dock.repaint)
clock("window.repaint", w.repaint)
clock("кадр кромки", lambda: page.edge_line.repaint(page.edge_line.busy_area()))
if "--shot" in sys.argv:
    import base64
    from PySide6.QtCore import QBuffer, QByteArray, QPoint, QRect
    at = page.dock.mapTo(page, QPoint(0, 0))
    data = QByteArray()
    box = QBuffer(data)
    box.open(QBuffer.WriteOnly)
    page.grab(QRect(at.x() - 20, at.y() - 30, page.dock.width() + 40, page.dock.height() + 45)).save(box, "PNG")
    print("SNAP" + base64.b64encode(bytes(data)).decode())
    run("ещё раз, снег есть")
    snow.switch(False)
    page.drift.place()
    run("ещё раз, без снега")
    snow.switch(True)
    field()
pr = cProfile.Profile()
pr.enable()
run("под профилем")
pr.disable()
pstats.Stats(pr, stream=sys.stdout).sort_stats("tottime").print_stats(14)
sys.stdout.flush()
from lovi.selftest import _leave
_leave(0)
