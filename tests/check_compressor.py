"""Компрессор «Лупа»: настоящий предпросмотр, капсула, вписанный вес, отчёт."""
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

home = tempfile.mkdtemp()
os.environ.update(HOME=home, XDG_DATA_HOME=home, APPDATA=home, QT_QPA_PLATFORM="offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QEvent, QEventLoop, QPoint, QPointF, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QMouseEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from PIL import Image, ImageDraw  # noqa: E402

from lovi import compress, engine, pdfmaker, ui  # noqa: E402


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def until(test, limit=90):
    end = time.time() + limit
    while not test():
        assert time.time() < end, "не дождались"
        wait(50)


def picture(name, shift):
    base = Image.merge("RGB", [Image.linear_gradient("L").rotate(a + shift).resize((1700, 2300))
                               for a in (0, 90, 180)])
    image = Image.blend(base, Image.effect_noise(base.size, 24).convert("RGB"), .2)
    draw = ImageDraw.Draw(image)
    draw.ellipse((900, 250, 1450, 800), fill=(255, 214, 150))
    for row in range(24):
        draw.rectangle((150, 1300 + row * 36, 1500 - row % 5 * 90, 1314 + row * 36), fill=(30, 28, 26))
    path = os.path.join(home, name)
    image.save(path, quality=97, dpi=(220, 220))
    return path


pages = [picture(f"{i}.jpg", i * 40) for i in range(3)]
book = pdfmaker.make_pdf(pages, home, "каталог_осень", page="a4").path
video = os.path.join(home, "ролик.mp4")
sound = os.path.join(home, "голос.wav")
subprocess.run([engine.ffmpeg_path(), "-y", "-v", "error", "-f", "lavfi", "-i",
                "testsrc2=s=1280x720:r=25:d=5", "-vf", "noise=alls=14:allf=t", "-crf", "14",
                video], check=True)
subprocess.run([engine.ffmpeg_path(), "-y", "-v", "error", "-f", "lavfi", "-i",
                "anoisesrc=d=12:a=0.3", sound], check=True)
broken = os.path.join(home, "битый.pdf")
Path(broken).write_text("не pdf")
other = os.path.join(home, "заметка.txt")
Path(other).write_text("текст")

w = ui.Window()
w.missing = []
w.warm_probe = lambda: None
opened = []
w.open_path = opened.append
w.reveal_path = opened.append
w.show()
wait(300)
w.skip_intro()
wait(900)
shots = os.environ.get("SHOTS")


def shot(name):
    if shots:
        w.grab().save(os.path.join(shots, name + ".png"))


comp = w.compressor
w.set_section(2)
wait(900)
assert w.pick_btn.isVisible() and not comp.isVisible()
shot("c0-empty")
w.take_files(2, [other])
wait(200)
assert not comp.isVisible()

# один PDF
w.take_files(2, [book])
until(lambda: comp.loupe.after is not None)
wait(900)
assert comp.isVisible() and w.island.isVisible() and comp.go.text() == "Сжать"
assert comp.dest.isVisible() and not comp.cancel_btn.isVisible()
assert comp.page_text.text() == "1 из 3" and comp.unit.text() == "МБ"
source = comp.entry().source
assert comp.loupe.before.size() == comp.loupe.after.size()
shot("c1-pdf")

# капсула меняет вес и картинку
was = comp.loupe.after
box = comp.capsule.rect()
QTest.mouseClick(comp.capsule, Qt.LeftButton, pos=QPoint(int(box.width() * .2), 34))
assert comp.k < .15 and comp.limit is None
until(lambda: comp.loupe.after is not was and not comp.drawing)
light = comp.weight.text()
assert float(light.replace(",", ".")) < source.size / 1048576 * .3, light
assert comp.badge.text == "Заметны потери"

# лупа под курсором и масштаб колесом
point = comp.loupe.frame().center() + QPointF(-60, 80)
app.sendEvent(comp.loupe, QMouseEvent(QEvent.MouseMove, point, QPointF(comp.loupe.mapToGlobal(point.toPoint())),
                                      Qt.NoButton, Qt.NoButton, Qt.NoModifier))
wait(200)
assert comp.loupe.point is not None
shot("c2-lens")
comp.loupe.point = None

# вписанный вес
target = source.size / 1048576 * .3
comp.weight.setFocus()
comp.weight.selectAll()
QTest.keyClicks(comp.weight, f"{target:.1f}".replace(".", ","))
QTest.keyClick(comp.weight, Qt.Key_Return)
assert comp.limit and compress.total([source], comp.k) <= comp.limit
wait(100)
QTest.mouseClick(comp.pages[1], Qt.LeftButton)
assert comp.entry().spot == 1
until(lambda: not comp.drawing and not comp.delay.isActive() and not comp.fine.isActive())
shot("c3-typed")
comp.go.click()
assert comp.state == "work" and comp.cancel_btn.isVisible()
shot("c4-work")
until(lambda: comp.state == "done" and comp.report.report is not None)
wait(1800)
result = comp.results[0][1]
assert result.error == "" and result.size <= comp.limit * 1.005 and os.path.exists(result.path)
shot("c5-report")
comp.report.open_btn.click()
comp.report.folder_btn.click()
rect = comp.report.hot[0][0]
QTest.mouseClick(comp.report, Qt.LeftButton, pos=comp.report.spot(rect.x(), rect.y(), rect.width(), rect.height()).center())
assert len(opened) == 3 and not w.island.isVisible() and not comp.report.timer.isActive()
comp.report.again_btn.click()
assert comp.state == "setup" and comp.capsule.isVisible()

# пачка разных файлов
comp.report.new_btn.click()
wait(500)
assert not comp.isVisible() and w.pick_btn.isVisible()
w.take_files(2, [video, sound, broken, pages[0], other])
until(lambda: all(e.source or e.error for e in comp.entries) and comp.loupe.after is not None)
assert len(comp.entries) == 4 and comp.go.text() == "Сжать 3 файла", comp.go.text()
assert comp.scrub.isVisible()
until(lambda: not comp.drawing)
wait(700)
shot("c6-video")
comp.next_btn.click()
until(lambda: comp.sound and not comp.drawing)
wait(700)
shot("c7-audio")
comp.next_btn.click()
wait(200)
assert "повреждён" in comp.warn.text()
shot("c8-broken")
comp.next_btn.click()
until(lambda: comp.loupe.after is not None and not comp.drawing)
w.resize(720, 620)
wait(700)
for item in (comp.loupe, comp.capsule, comp.go, comp.dest, comp.add_btn, comp.weight, comp.warn):
    assert comp.rect().contains(item.geometry()), item
assert comp.warn.geometry().bottom() < comp.add_btn.y(), (comp.warn.geometry(), comp.add_btn.y())
assert comp.go.geometry().bottom() < w.island.y() + 20
shot("c9-small")
w.set_theme("dark")
wait(1200)
shot("c10-dark")

# «Жёстче»: другая кривая веса, переключатель не налезает на соседей
until(lambda: all(e.source or e.error for e in comp.entries))
soft = compress.total(comp.sources(), 0)
assert comp.mode.isVisible() and comp.mode.geometry().top() > comp.capsule.geometry().bottom() - 2
assert comp.mode.geometry().bottom() < comp.warn.geometry().top() + 2
comp.mode.buttons[1].click()
until(lambda: len(comp.sources()) == 3 and not comp.drawing)
wait(700)
assert comp.settings.get("comp_hard") and compress.total(comp.sources(), 0) < soft * .8, (soft, compress.total(comp.sources(), 0))
assert comp.warn.geometry().bottom() < comp.add_btn.y()
shot("c9-hard")

# «Картинками» видно только для списка из одних PDF
assert not comp.mode.buttons[2].isVisible()
keep = [e.path for e in comp.entries if e.source]
comp.clear(quiet=True)
wait(300)
w.take_files(2, [book])
until(lambda: len(comp.sources()) == 1 and not comp.drawing)
assert comp.mode.buttons[2].isVisible() and comp.mode.width() == 270
comp.mode.buttons[2].click()
until(lambda: comp.sources() and comp.sources()[0].flat and not comp.drawing)
wait(900)
shot("c10-flat")
comp.add([p for p in keep if not p.endswith(".pdf")])
until(lambda: len(comp.sources()) == len(keep) + 1 and not comp.drawing)
assert comp.mode.key() == "hard" and not any(s.flat for s in comp.sources())

# отмена не оставляет черновиков
comp.go.click()
comp.cancel_btn.click()
until(lambda: comp.state != "work")
assert not [n for n in os.listdir(home) if n.startswith(".lovi-")]
if comp.state == "setup":
    comp.go.click()
until(lambda: comp.state == "done" and comp.report.report is not None)
assert sum(1 for _, r in comp.results if r.path) == len(comp.sources()), [r.error for _, r in comp.results]
wait(900)
shot("c11-batch")

# уход в другой раздел и обратно
w.set_section(0)
wait(500)
assert not comp.isVisible()
w.set_section(2)
wait(500)
assert comp.isVisible()
temp = comp.temp
w.close()
wait(300)
assert not os.path.exists(temp)
print("compressor ok")
