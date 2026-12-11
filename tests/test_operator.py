"""LOVI AI как оператор: цепочка после ссылки, проверка результата, понятная ошибка шага."""
import unittest

try:
    import pytest
except ImportError:   # сборка гоняет unittest, эти проверки только для pytest
    raise unittest.SkipTest("нужен pytest")

from lovi import toolwork
from lovi.llm import skills


def keys(question, files=()):
    return [key for key, _ in skills.understand(question, files)]


def test_chain_after_link():
    url = "https://youtu.be/abc"
    assert keys(f"скачай {url}") == ["download"]
    assert keys(f"скачай {url} и убери голос") == ["download", "remove_voice"]
    assert keys(f"скачай {url} и сожми до 10 мб, потом отправь на телефон") == \
        ["download", "compress", "to_phone"]
    assert keys(f"скачай {url} в mp3") == ["download"]   # формат берёт сам загрузчик
    assert keys(f"что за видео {url}") == []


def fake(monkeypatch, key, run):
    monkeypatch.setattr(skills.SKILLS[key], "run", run)


def plan(steps, tmp_path):
    made = {"files": [], "title": ""}
    out = skills.run_plan(steps, [], [], {"folder": str(tmp_path)}, lambda *_: None,
                          lambda: False, made)
    return out, made


def test_chain_passes_files_and_names_failed_step(monkeypatch, tmp_path):
    video = tmp_path / "a.mp4"
    calls = []

    def download(files, args, say, cancelled, ctx):
        calls.append(1)
        if len(calls) == 1:
            raise toolwork.Failed("сеть пропала")
        video.write_bytes(b"x")
        return [str(video)]

    def compress(files, args, say, cancelled, ctx):
        assert files == [str(video)]
        raise toolwork.Failed("меньше сделать не получилось")

    fake(monkeypatch, "download", download)
    fake(monkeypatch, "compress", compress)
    with pytest.raises(toolwork.Failed, match="шаг 2 из 2"):
        plan([("download", {}), ("compress", {})], tmp_path)
    assert len(calls) == 2   # загрузку повторили один раз


def test_empty_file_is_a_failure(monkeypatch, tmp_path):
    empty = tmp_path / "b.mp4"
    empty.write_bytes(b"")
    fake(monkeypatch, "download", lambda *_: [str(empty)])
    with pytest.raises(toolwork.Failed, match="не записался"):
        plan([("download", {})], tmp_path)
