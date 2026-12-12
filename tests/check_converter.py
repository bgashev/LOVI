"""Конвертер в окне: вкладки, порядок страниц PDF, «Мозаика», отмена, отчёт, компрессор.
Если стоит poppler, ещё и сверяет отрисованные страницы с оригиналами."""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

home = tempfile.mkdtemp()
os.environ.update(HOME=home, XDG_DATA_HOME=home, APPDATA=home, QT_QPA_PLATFORM="offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image, ImageChops, ImageDraw, ImageOps, ImageStat  # noqa: E402
from PySide6.QtCore import QEventLoop, QPoint, QPointF, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QMouseEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from lovi import convert, engine, pdfmaker, ui  # noqa: E402

folder = os.path.join(home, "фото")
os.makedirs(folder)


def art(size, number):
    image = Image.new("RGB", size, ["#d9633f", "#3f7ad9", "#3fb98a", "#a05cd0"][number % 4])
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, size[0] // 3, size[1] // 4), fill="white")  # метка угла для поворотов
    draw.ellipse((size[0] // 2, size[1] // 2, size[0] - 9, size[1] - 9), fill="black")
    return image


# --- страницы совпадают с оригиналами, включая все повороты EXIF и CMYK ---
if shutil.which("pdftoppm"):
    paths = []
    for turn in range(1, 9):
        exif = Image.Exif()
        exif[274] = turn
        paths.append(os.path.join(folder, f"turn{turn}.jpg"))
        art((320, 200), turn).save(paths[-1], quality=95, exif=exif.tobytes(), dpi=(96, 96))
    for name, image in (("c.jpg", art((300, 220), 1).convert("CMYK")),
                        ("c.tif", art((300, 220), 2).convert("CMYK")),
                        ("g.png", art((300, 220), 3).convert("L")),
                        ("p.png", art((301, 219), 0).convert("P"))):
        paths.append(os.path.join(folder, name))
        image.save(paths[-1], dpi=(96, 96))
    result = pdfmaker.make_pdf(paths, home, "сверка")  # без dpi в файле лист считается по 96
    run = subprocess.run(["pdftoppm", "-r", "96", "-png", result.path, os.path.join(home, "pg")],
                         capture_output=True, text=True, check=True)
    assert not run.stderr.strip(), run.stderr
    pages = sorted(Path(home).glob("pg-*.png"))
    assert len(pages) == len(paths)
    for source, page in zip(paths, pages):
        want = ImageOps.exif_transpose(Image.open(source)).convert("RGB")
        got = Image.open(page).convert("RGB")
        assert abs(got.width - want.width) <= 1 and abs(got.height - want.height) <= 1, (source, got.size)
        delta = sum(ImageStat.Stat(ImageChops.difference(got.resize(want.size), want)).mean) / 3
        limit = 40 if want and "c." in os.path.basename(source) else 6
        assert delta < limit, (source, delta)
    shutil.rmtree(folder)
    os.makedirs(folder)
    print("страницы совпали")


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()



import time  # noqa: E402

names = ["IMG_2.jpg", "IMG_10.jpg", "IMG_1.jpg", "макет с очень длинным названием для наружной рекламы 6x3.png",
         "чек.png", "скан.tif", "IMG_3.jpg", "IMG_4.jpg"]
photos = []
for number, name in enumerate(names):
    photos.append(os.path.join(folder, name))
    art((1600, 1000) if number % 2 else (900, 1300), number).save(photos[-1])
    os.utime(photos[-1], (1_700_000_000 + number, 1_700_000_000 + number))
broken = os.path.join(folder, "битый.jpg")
Path(broken).write_bytes(b"zzz")
other = os.path.join(folder, "заметка.txt")
Path(other).write_bytes(b"0")
video = os.path.join(folder, "отпуск.mov")
audio = os.path.join(folder, "вокал_дубль3.wav")
ff = [engine.ffmpeg_path(), "-v", "error", "-y"]
subprocess.run([*ff, "-f", "lavfi", "-i", "testsrc=size=1280x720:rate=25:duration=14", "-f", "lavfi",
                "-i", "sine=duration=14", "-c:v", "mpeg4", "-c:a", "aac", video], check=True)
subprocess.run([*ff, "-f", "lavfi", "-i", "sine=duration=4", audio], check=True)

w = ui.Window()
w.missing = []
w.warm_probe = lambda: None
w.show()
wait(300)
w.skip_intro()
wait(900)
shots = os.environ.get("SHOTS")


def shot(name):
    if shots:
        w.grab().save(os.path.join(shots, name + ".png"))


def until(test, limit=60):
    end = time.time() + limit
    while not test():
        assert time.time() < end, "не дождались"
        wait(50)


conv, stage = w.converter, w.converter.stage
w.set_section(1)
wait(900)
assert w.pick_btn.isVisible() and not conv.isVisible()
w.take_files(1, [other])
wait(300)
assert not conv.isVisible()

from PySide6.QtWidgets import QFileDialog  # noqa: E402

dialog = QFileDialog.getOpenFileNames
QFileDialog.getOpenFileNames = staticmethod(lambda *a, **k: (photos[:1], ""))
w.pick_btn.click()
wait(500)
assert conv.isVisible() and not w.pick_btn.isVisible() and len(conv.list.items) == 1
conv.clear()
wait(500)
assert w.pick_btn.isVisible() and not conv.isVisible()
QFileDialog.getOpenFileNames = dialog
w.take_files(1, [*photos[:2], video, *photos[2:], audio, broken, other])
until(lambda: all(i.bad or i.thumb is not None or i.kind == "aud" and i.duration for i in conv.list.items))
wait(900)
view = conv.list
assert conv.isVisible() and len(view.items) == 11 and "Пропустил: 1" in conv.note.text()
assert conv.tabs.keys == ["img", "vid", "aud"] and conv.tab == "img"
assert conv.tabs.titles["img"] == "Фото · 9"
assert conv.sum.text() == "JPG · MP4 · MP3" and conv.go.text() == "Превратить 10 файлов", conv.go.text()
assert all(not s.isVisible() for s in conv.sorts) and conv.strips["img_quality"].isVisible()
conv.add([photos[0]])
assert len(view.items) == 11
shot("1-photo")


def inside():
    """Настройки не налезают друг на друга и на кнопку."""
    boxes = [c.geometry() for _, c in conv.rows.values() if c.isVisible()]
    boxes += [c.geometry() for c in conv.strips.values() if c.isVisible()]
    boxes += [conv.go.geometry()]
    if conv.table_on:  # «Световой стол»: настройки в правой карточке, плитки слева
        boxes += [conv.weigh.geometry(), conv.dest.geometry()]
        panel = conv.table_rects()[1].toRect()
        assert not conv.table.geometry().intersects(panel) and not conv.tiles.isVisible()
        assert conv.weigh.height() >= 118, conv.weigh.height()
    else:
        boxes += [conv.tabs.geometry(), conv.tiles.geometry()]
        panel = conv.panel().toRect()
        panel.setBottom(conv.height())  # запуск живёт в капсуле под витриной
    for n, a in enumerate(boxes):
        assert panel.contains(a), (conv.tab, a, panel)
        for b in boxes[n + 1:]:
            assert not a.intersects(b), (conv.tab, conv.fmt(conv.tab), a, b)


for size in ((936, 640), (720, 620)):
    w.resize(*size)
    wait(100)
    for kind in convert.KINDS:
        conv.set_tab(kind)
        for fmt, _ in convert.FORMATS[kind]:
            conv.set_format(fmt)
            wait(20)
            inside()
w.resize(936, 640)
conv.set_tab("vid")
conv.set_format("GIF")
conv.range.move_end("a", 2)
conv.range.move_end("b", 5)
wait(600)
assert conv.rows["gif_range"][1].isVisible() and round(conv.range.length) == 14
shot("2-gif")
for key, strip in conv.strips.items():  # щелчок по ползунку «Стекло»
    if strip.isVisible():
        track = strip.track()
        for x in (track.right() - 8, track.left() + 8):
            QTest.mouseClick(strip, Qt.LeftButton, pos=QPoint(round(x), strip.height() // 2))
            assert conv.option(key) == strip.key()
conv.set_option("gif_width", "480")
conv.set_option("gif_fps", "15")
conv.set_tab("aud")
conv.set_format("MP3")
wait(500)
shot("3-audio")
# клик по строке открывает её вкладку, клик по плитке меняет формат
view.scroll_to(0)
QTest.mouseClick(view, Qt.LeftButton, pos=QPoint(round(view.top(2)) + 90, 27))
assert conv.tab == "vid"
conv.set_tab("img")
wait(500)
QTest.mouseClick(conv.tiles, Qt.LeftButton, pos=conv.tiles.rect_of(5).center().toPoint())
wait(700)
assert conv.fmt("img") == "PDF" and conv.sorts[0].isVisible() and conv.sum.text() == "PDF · GIF · MP3"

# порядок страниц мышью
view.scroll_to(0)


def mouse(kind, point, buttons=Qt.LeftButton):
    pressed = Qt.NoButton if kind == QMouseEvent.MouseMove else Qt.LeftButton
    QApplication.sendEvent(view, QMouseEvent(kind, QPointF(point), QPointF(view.mapToGlobal(point)),
                                             pressed, buttons, Qt.NoModifier))


mouse(QMouseEvent.MouseButtonPress, QPoint(round(view.top(3)) + 90, 27))
for x in (450, 250, 40):
    mouse(QMouseEvent.MouseMove, QPoint(x, 27))
    wait(60)
mouse(QMouseEvent.MouseButtonRelease, QPoint(40, 27), Qt.NoButton)
wait(500)
assert view.items[0].name == "IMG_1.jpg", [i.name for i in view.items]
view.current = 0
QTest.keyClick(view, Qt.Key_Right, Qt.ControlModifier)
assert view.items[1].name == "IMG_1.jpg"
conv.sorts[0].click()
order = [i.name for i in view.items if i.name.startswith("IMG")]
assert order == ["IMG_1.jpg", "IMG_2.jpg", "IMG_3.jpg", "IMG_4.jpg", "IMG_10.jpg"], order
conv.name.setText("альбом")
conv.custom_name = True
wait(400)
shot("4-pdf")
jobs, units = conv.plan()
assert [j.fmt for j in jobs].count("PDF") == 1 and len(jobs) == 3
assert [os.path.basename(p) for p in jobs[[j.fmt for j in jobs].index("PDF")].sources] == [
    i.name for i in conv.good("img")]

# отмена посреди работы
real = convert.convert


def slow(job, progress, cancelled):
    for step in range(40):
        if cancelled():
            raise pdfmaker.Cancelled()
        progress(step / 40)
        time.sleep(.1)
    return real(job, progress, cancelled)


convert.convert = slow
conv.go.click()
wait(2400)
assert conv.state == "work" and stage.isVisible() and not w.island.isVisible()
assert stage.cancel_btn.isVisible() and 0 < stage.shown < .5
shot("5-long")
w.set_section(0)
wait(300)
assert not conv.isVisible() and w.island.isVisible()
w.set_section(1)
assert stage.isVisible() and not w.island.isVisible()
stage.cancel_btn.click()
until(lambda: conv.state == "setup")
wait(300)
assert "Отменил" in conv.note.text() and w.island.isVisible() and not stage.isVisible()
assert not [n for n in os.listdir(folder) if n.startswith(".")]
assert not os.path.exists(os.path.join(folder, "альбом.pdf"))
convert.convert = real

# настоящая партия с одной ошибкой: ролик пропал перед запуском
extra = os.path.join(folder, "пропавший.wav")
shutil.copy(audio, extra)
conv.add([extra])
until(lambda: conv.list.items[-1].duration)
os.remove(extra)
started = time.time()
conv.go.click()
for n, pause in enumerate((650, 450, 500)):
    wait(pause)
    shot(f"6-sand{n}")
until(lambda: stage.report is not None)
assert time.time() - started > 1.8
wait(1800)
assert conv.state == "done" and stage.open_btn.isVisible() and stage.pack_btn.isVisible()
good, total, pairs = stage.totals()
assert (good, total) == (10, 11), (good, total, [(u.name, u.state, u.error) for u in stage.units])
assert os.path.isfile(os.path.join(folder, "альбом.pdf"))
assert os.path.isfile(os.path.join(folder, "отпуск.gif"))
assert os.path.isfile(os.path.join(folder, "вокал_дубль3.mp3"))
assert not stage.timer.isActive()
shot("7-done")
opened = []
w.open_path = opened.append
w.reveal_path = opened.append
stage.open_btn.click()
assert stage.hot, "плашки итога должны открывать файлы"
rect = stage.hot[0][0]
QTest.mouseClick(stage, Qt.LeftButton, pos=stage.spot(rect.x(), rect.y(), rect.width(), rect.height()).center())
assert len(opened) == 2
w.set_theme("dark")
w.resize(720, 620)
wait(900)
shot("8-done-dark")
stage.pack_btn.click()
wait(900)
assert w.section == 2 and not conv.isVisible() and w.compressor.isVisible() and w.island.isVisible()
assert w.compressor.entry().name == "альбом.pdf"
w.set_section(1)
wait(700)
assert stage.isVisible()
stage.again_btn.click()
wait(900)
assert not conv.isVisible() and w.pick_btn.isVisible() and w.island.isVisible()

# большая пачка едет списком и не тянется дольше самой работы
many = []
for n in range(15):
    many.append(os.path.join(folder, f"пачка {n}.png"))
    art((200, 150), n).save(many[-1])
w.take_files(1, many)
conv.set_format("WEBP")
wait(400)
conv.go.click()
wait(900)
shot("9-batch-dark")
until(lambda: stage.report is not None)
assert stage.index == 15 and len(stage.cards) == 15 and stage.totals()[:2] == (15, 15)
wait(1700)
shot("10-batch-done")
print("OK")
w.close()
