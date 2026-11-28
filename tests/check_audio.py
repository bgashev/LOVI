"""Форматы звука: строка качества, настройки yt-dlp, вес."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lovi import engine, playlist  # noqa: E402

for name, _ in engine.AUDIO_FORMATS:
    for rate in engine.AUDIO_RATES.get(name, [""]):
        quality = engine.join_audio(name, rate)
        assert engine.split_audio(quality) == (name, rate), quality
        job = engine.Job("https://youtu.be/x", quality, {"folder": "."}, print)
        opts = job.video_options(".", None)
        post = opts["postprocessors"][0]
        assert post["preferredcodec"] == ("best" if name == "orig" else name)
        assert post["preferredquality"] == (rate if rate.isdigit() else "0")
        assert f"audio-{quality}" in opts["outtmpl"]
        assert engine.audio_size(quality, 200, 3_000_000) > 0, quality
        assert playlist.weight(quality, 600), quality
assert engine.join_audio("mp3", "v0") == "mp3" and engine.join_audio("m4a", "auto") == "m4a"
assert engine.split_audio("1080") == ("", "") and engine.split_audio("best") == ("", "")
print("audio ok")
