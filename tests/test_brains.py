import json

from lovi import store
from lovi.llm import callcheck, notebook


def test_calls_are_fixed_or_reported():
    good, problems = callcheck.check([("timer", {"minutes": "10", "act": "off", "junk": 1})])
    assert good[0][1]["minutes"] == 10 and "junk" not in good[0][1]
    good, problems = callcheck.check([("switch", {"tool": "fridge", "on": "ON"}), ("no_such", {})])
    assert good == [("switch", {"on": "on"})] and len(problems) == 2


def test_retry_once():
    class Server:
        asked = 0

        def chat(self, history, *a, tools=None):
            self.asked += 1
            self.calls = [("switch", {"tool": "widget", "on": "off"})]

    server = Server()
    made = callcheck.ask(server, [], [("switch", {"tool": "виджеты", "on": "off"})], False, None, lambda: False, [])
    assert made == [("switch", {"tool": "widget", "on": "off"})] and server.asked == 1


def test_miss_and_state(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "data_dir", lambda: tmp_path)
    notebook.miss("сделай чётче", [r"C:\Тайна\фото.PNG"], ["upscale"])
    row = json.loads((tmp_path / notebook.MISSES).read_text(encoding="utf-8"))
    assert row["files"] == ["png"] and "Тайна" not in json.dumps(row, ensure_ascii=False)
    notebook.error("скачивание: не получилось")
    assert "Не получилось: скачивание" in notebook.context(object(), "почему не скачалось?")
    assert notebook.context(object(), "привет") == ""
    assert notebook.NOT_THAT.match("это не то!") and not notebook.NOT_THAT.match("не то чтобы плохо")
