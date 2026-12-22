"""Форматы видео и обложек, низкие качества: настоящие загрузки с локального сервера и окно."""
import functools
import http.server
import os
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

home = tempfile.mkdtemp()
os.environ.update(HOME=home, XDG_DATA_HOME=home, APPDATA=home, QT_QPA_PLATFORM="offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lovi import engine, feed, smart  # noqa: E402

assert engine.split_video("1080") == ("1080", "mp4")
assert engine.split_video("best.mkv") == ("best", "mkv")
assert engine.split_video("mp3-320") == engine.split_video("thumb") == ("", "")
assert engine.join_video("720", "mp4") == "720" and engine.join_video("144", "mov") == "144.mov"
assert smart.preset({"smart_type": "video", "smart_video": "144"})[2] == "Видео 144p"
assert smart.preset({"smart_type": "thumb", "smart_thumb": "thumb-webp"})[2] == "Обложка WEBP"
assert smart.preset({"smart_type": "thumb"})[1:] == ("thumb", "Обложка")
heights = [4320, 2160, 1440, 1080, 720, 480, 360, 240, 144]
info = engine.describe_video("u", {"formats": [
    {"width": h * 16 // 9, "height": h, "vcodec": "avc1" if h <= 1080 else "vp9",
     "ext": "mp4" if h <= 1080 else "webm", "acodec": "none"} for h in heights]})
assert [q[1] for q in info["qualities"]] == [f"{h}p" for h in heights]
assert info["webm"] and info["h264_top"] == 1080 and info["top"] == 4320
assert info["codecs"][2160] == "VP9" and info["codecs"][1080] == "H.264"

site, out = Path(home) / "site", Path(home) / "out"
site.mkdir()
ffmpeg = engine.ffmpeg_path()


def run(*args):
    subprocess.run([ffmpeg, "-loglevel", "error", "-y", *args], check=True)


source = ["-f", "lavfi", "-i", "testsrc=d=2:s=320x240", "-f", "lavfi", "-i", "sine=d=2",
          "-pix_fmt", "yuv420p", "-shortest"]
run(*source, str(site / "v.mp4"))
run(*source, "-c:v", "libvpx-vp9", "-c:a", "libopus", str(site / "w.webm"))
run("-f", "lavfi", "-i", "testsrc=d=1:s=320x180", "-frames:v", "1", str(site / "c.jpg"))
for name, video, mime in (("a", "v.mp4", "video/mp4"), ("b", "w.webm", "video/webm")):
    (site / f"{name}.html").write_text(
        f'<html><title>Ролик {name}</title><video poster="c.jpg">'
        f'<source src="{video}" type="{mime}"></video></html>', encoding="utf-8")


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0),
                                         functools.partial(Quiet, directory=str(site)))
threading.Thread(target=server.serve_forever, daemon=True).start()
root = f"http://127.0.0.1:{server.server_port}/"
settings = {"folder": str(out), "cookies_mode": "none"}
made = []
for page, quality, end, magic in (
        ("a", "best", ".mp4", b"ftyp"), ("a", "best.mkv", ".mkv", b"matroska"),
        ("a", "best.mov", ".mov", b"qt  "), ("b", "best.webm", ".webm", b"webm"),
        ("a", "best.webm", ".mp4", b"ftyp"),  # своих дорожек WEBM нет: готовый MP4 как есть
        ("a", "thumb", ".jpg", b"\xff\xd8"), ("a", "thumb-png", ".png", b"PNG"),
        ("a", "thumb-webp", ".webp", b"WEBP"), ("a", "thumb-orig", ".jpg", b"\xff\xd8")):
    files = engine.Job(root + page + ".html", quality, settings, lambda _: None).run()
    assert len(files) == 1 and files[0].endswith(end), (quality, files)
    assert magic in Path(files[0]).read_bytes()[:64], (quality, files)
    made += files
    print(quality, Path(files[0]).name)
assert all(map(os.path.isfile, made)), "новый формат не должен затирать прежние файлы"

# окно действий и умный режим
from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from lovi import ui  # noqa: E402


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


sample = {**info, "url": "https://youtu.be/x", "title": "Ночной эфир", "duration": 200,
          "thumb": "x", "headers": {}, "aspect": 16 / 9, "subs": [], "audio": True}
sample["qualities"] = [(k, n, 5e7) for k, n, _ in info["qualities"]]
w = ui.Window()
w.load_images = lambda *a, **k: None
w.show()
w.skip_intro()
wait(300)
shots = os.environ.get("SHOTS")
for tag, size in (("big", (936, 640)), ("small", (720, 620))):
    w.resize(*size)
    w.info = sample
    w.visit += 1
    w.build_panel()
    w.state = "sheet"
    w.panel.show()
    w.panel.raise_()
    w.choose("video")
    w.rate_picked(1)
    w.level_picked(8)
    wait(1500)
    assert w.selection()[0] == "144.mkv" and w.act.text() == "Скачать видео · MKV"
    assert w.rate.isVisible() and w.rate.names == ["MP4", "MKV", "WEBM", "MOV"]
    assert w.gauge.geometry().bottom() < w.rate.geometry().top(), "список не налезает на полосу"
    if shots:
        w.grab().save(os.path.join(shots, f"{tag}-video.png"))
    w.level_picked(0)
    w.rate_picked(3)
    wait(900)
    assert w.selection()[0] == "best.mov" and w.rate.notes[3] == "до 1080p"
    # 4320p есть только в VP9: переключатель кодека честно меняет высоту
    assert w.codec_row.isHidden(), "для MOV кодек и так H.264"
    w.rate_picked(0)
    wait(700)
    assert w.codec_row.isVisible() and "VP9" in w.codec_note.text(), w.codec_note.text()
    assert w.selection()[0] == "best" and w.rate.notes[0] == "для новых"
    if shots:
        w.grab().save(os.path.join(shots, f"{tag}-codec-best.png"))
    w.codec.select("compat")
    wait(700)
    assert w.selection()[0] == "1080" and "1080p" in w.weight.text(), w.weight.text()
    assert "1080p вместо 4320p" in w.codec_note.text() and w.rate.notes[0] == "везде"
    assert w.gauge.geometry().bottom() < w.rate.geometry().top(), "список не налезает на полосу"
    if shots:
        w.grab().save(os.path.join(shots, f"{tag}-codec-compat.png"))
    w.level_picked(3)
    assert w.codec_row.isHidden() and w.selection()[0] == "1080", "1080p и так в H.264"
    w.level_picked(0)
    w.codec.select("best")
    w.choose("audio")
    assert w.codec_row.isHidden()
    wait(900)
    if shots:
        w.grab().save(os.path.join(shots, f"{tag}-audio.png"))
    assert w.rate.names[0] != "MP4" and not w.selection()[0].endswith(".mov")
    w.choose("thumb")
    w.level_picked(2)
    wait(1500)
    assert w.selection()[0] == "thumb-webp" and w.act.text() == "Скачать обложку · WEBP"
    assert w.rate.isHidden()
    if shots:
        w.grab().save(os.path.join(shots, f"{tag}-thumb.png"))
    w.level_picked(0)
w.settings.update(smart=True, smart_type="video", smart_video="144")
w.panel.hide()
w.go_home()
w.smart_rest()
wait(1500)
assert w.field.levels.width() <= w.field.width() - 8, w.field.levels.width()
if shots:
    w.field.setFixedHeight(smart.HIGH)
    w.field.body.show()
    w.field.body.move(0, smart.LOW)
    for item in (w.field.levels, w.field.kinds):
        item.alpha = 1.0
    w.field.grab().save(os.path.join(shots, "smart.png"))
print("formats ok")
server.shutdown()
