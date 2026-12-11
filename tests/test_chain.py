"""Длинная цепочка из одной фразы: что понято и какой шаг какой файл берёт."""
from lovi.llm import skills

PHRASE = ('Привет, вот тебе ссылка https://youtu.be/abc там клип на песню, скачай в наилучшем '
          'качестве, потом в компрессоре сожми файл до 200мб, потом переведи файл в MP3, потом '
          'сделай "анализ аудио", дай мне фортепианную партию и скинь мне минусовку этой песни '
          '+ PDF с нотами.')
ORDER = ["download", "compress", "convert", "analyze_audio", "piano_notes", "remove_voice"]


def test_phrase_becomes_plan():
    steps = skills.understand(PHRASE)
    assert [key for key, _ in steps] == ORDER
    assert dict(steps)["download"]["what"] == "video"
    assert dict(steps)["compress"] == {"target_mb": 200.0}


def test_every_step_gets_its_file(monkeypatch, tmp_path):
    gives = {"download": ["clip.mp4"], "compress": ["small.mp4"], "convert": ["song.mp3"],
             "analyze_audio": ["report.txt"], "piano_notes": ["notes.pdf"],
             "remove_voice": ["minus.mp3"]}
    took = {}
    for key, names in gives.items():
        def run(files, args, say, cancelled, ctx, key=key, names=names):
            took[key] = [p.rsplit("/", 1)[-1] for p in files]
            made = [tmp_path / name for name in names]
            for path in made:
                path.write_bytes(b"x")
            return [str(path) for path in made]
        monkeypatch.setattr(skills.SKILLS[key], "run", run)
    ctx = {"folder": str(tmp_path), "notes": []}
    out = skills.run_plan(skills.understand(PHRASE), [], [], ctx, lambda *_: None,
                          lambda: False, {})
    assert took["compress"] == ["clip.mp4"]
    assert took["convert"] == ["clip.mp4"]          # звук с оригинала, не со сжатого
    assert took["analyze_audio"] == took["piano_notes"] == took["remove_voice"] == ["song.mp3"]
    assert sorted(p.rsplit("/", 1)[-1] for p in out) == [
        "minus.mp3", "notes.pdf", "report.txt", "small.mp4", "song.mp3"]
    assert ctx["notes"]
