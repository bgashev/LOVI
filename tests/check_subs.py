"""Субтитры: разбор, форматы, настоящая загрузка и вшивание с локального сервера, окно."""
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
from lovi import engine, subs  # noqa: E402

AUTO = """WEBVTT
Kind: captions

00:00:00.000 --> 00:00:02.000
 
привет<00:00:00.500><c> всем</c>

00:00:02.000 --> 00:00:02.010
привет всем
 

00:00:02.010 --> 00:00:04.000
привет всем
это<00:00:03.000><c> эфир &amp; звук</c>
"""
cues = subs.parse(AUTO)
assert [c[2] for c in cues] == ["привет всем", "это эфир & звук"], cues
twice = "WEBVTT\n\n00:01.000 --> 00:02.000\nДа.\n\n00:02.500 --> 00:03.000\nДа.\n"
assert [c[2] for c in subs.parse(twice)] == ["Да.", "Да."]
assert subs.parse(subs.render(cues, "srt")) == cues
assert subs.render(cues, "txt") == "привет всем\nэто эфир & звук\n"
assert subs.render(cues, "vtt").startswith("WEBVTT\n\n00:00:00.000 --> ")
assert subs.split_quality("sub:in:en-orig") == ("in", "en-orig")
assert subs.split_quality("1080") == ("", "")

vtt = [{"ext": "vtt", "url": "http://x/a.vtt"}]
found = subs.tracks({"subtitles": {"de": vtt, "ru": vtt, "live_chat": vtt},
                     "automatic_captions": {"kk-orig": vtt, "kk": vtt, "en": vtt, "ru": vtt,
                                            "fr": vtt}})
assert [(t["code"], t["kind"]) for t in found] == [
    ("ru", "авторские"), ("de", "авторские"), ("kk-orig", "авто"), ("en", "перевод")], found

# настоящий yt-dlp и FFmpeg: страница с видео и дорожкой на локальном сервере
site, out = Path(home) / "site", Path(home) / "out"
site.mkdir()
ffmpeg = engine.ffmpeg_path()
subprocess.run([ffmpeg, "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=d=3:s=160x120",
                "-f", "lavfi", "-i", "sine=d=3", "-pix_fmt", "yuv420p", "-shortest",
                str(site / "v.mp4")], check=True)
(site / "s.vtt").write_text("WEBVTT\n\n00:00:00.500 --> 00:00:02.000\nПроверка связи\n",
                            encoding="utf-8")
(site / "page.html").write_text(
    '<html><title>Эфир</title><video><source src="v.mp4" type="video/mp4">'
    '<track kind="subtitles" src="s.vtt" srclang="ru"></video></html>', encoding="utf-8")


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0),
                                         functools.partial(Quiet, directory=str(site)))
threading.Thread(target=server.serve_forever, daemon=True).start()
root = f"http://127.0.0.1:{server.server_port}/"
settings = {"folder": str(out), "cookies_mode": "none", "quality": "best"}
for kind in ("srt", "txt", "vtt", "in"):
    files = engine.Job(root + "page.html", f"sub:{kind}:ru", settings, lambda _: None).run()
    assert len(files) == 1 and os.path.isfile(files[0]), (kind, files)
    if kind == "in":
        probe = subprocess.run([ffmpeg, "-i", files[0]], capture_output=True, text=True,
                               errors="replace").stderr
        assert "Subtitle: mov_text" in probe and "(rus)" in probe, probe
    else:
        assert "Проверка связи" in Path(files[0]).read_text(encoding="utf-8-sig")
    print(kind, Path(files[0]).name)
assert not list(out.glob("*tmp*"))
assert engine.fetch_subtitles(root + "s.vtt", {}, settings)[0][2] == "Проверка связи"

# окно действий
from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from lovi import ui  # noqa: E402


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


sample = [(4 + i * 7, 9 + i * 7, t) for i, t in enumerate(
    ["Добрый вечер, это ночной эфир.", "Сегодня говорим о звуке.", "Сделайте чуть громче.",
     "Первый трек уже на подходе.", "Оставайтесь с нами.", "Спасибо, что слушаете."])]
engine.fetch_subtitles = lambda url, headers, settings: sample if "a.vtt" in url else []
tracks = [{"code": c, "name": n, "kind": "авторские", "url": "http://x/a.vtt"} for c, n in
          (("ru", "Русский"), ("en", "English"), ("kk", "Қазақша"), ("de", "Deutsch"),
           ("es", "Español"), ("tr", "Türkçe"))]
tracks.append({"code": "fr", "name": "Français", "kind": "перевод", "url": "http://x/none"})
info = {"kind": "video", "url": "https://youtu.be/x", "title": "Ночной эфир", "duration": 222,
        "thumb": None, "headers": {}, "aspect": None, "qualities": [("best", "1080p", 0)],
        "audio": True, "audio_size": 0, "subs": tracks}
w = ui.Window()
w.show()
w.skip_intro()
wait(300)
shots = os.environ.get("SHOTS")
for tag, size, aspect in (("tall", (936, 640), None), ("wide", (936, 640), 16 / 9),
                          ("small", (720, 620), 16 / 9)):
    w.resize(*size)
    w.info = dict(info, aspect=aspect)
    w.visit += 1
    w.build_panel()
    w.state = "sheet"
    w.panel.show()
    w.panel.raise_()
    w.choose("subs")
    wait(1900)
    sheet = w.sheet_subs
    assert sheet.isVisible() and sheet.paper.cues == sample
    assert w.gauge.isHidden() and w.rate.isHidden()
    for item in (sheet.languages, w.mode_row.buttons["subs"]):
        assert item.width() <= w.mode_row.width(), (tag, item.width(), w.mode_row.width())
    assert w.selection()[0] == "sub:srt:ru"
    if tag != "wide":
        for kind in ("srt", "txt", "vtt", "in"):
            w.sub_format(kind)
            wait(1900)
            assert w.selection()[0] == f"sub:{kind}:ru"
            paper = sheet.paper
            x, size = paper.goal()[1][paper.index]
            left = (paper.width() - paper.wide) / 2
            assert x - 14 >= left + 26 and x + size + 14 <= left + paper.wide - 26 + .5, (tag, kind)
            if shots:
                w.grab().save(os.path.join(shots, f"{tag}-{kind}.png"))
        w.sub_format("srt")
w.sub_language("fr")
wait(900)
assert w.sheet_subs.paper.cues == [] and w.selection()[0] == "sub:srt:fr"
assert w.act.text() == "Скачать SRT · FR"
w.choose("audio")
wait(900)
assert w.sheet_subs.isHidden() and w.gauge.isVisible() and w.rate.isVisible()
w.choose("video")
wait(900)
assert w.rate.names[0] == "MP4" and w.rate.isVisible() and w.weight.isVisible()
w.info = dict(info, subs=[])
w.build_panel()
assert "subs" not in w.mode_row.buttons
print("subs ok")
server.shutdown()
