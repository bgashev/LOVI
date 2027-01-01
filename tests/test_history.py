"""Загрузка переписки между двумя настоящими движками."""
import os
import time

from test_chat_net import make, meet, pair, wait  # noqa: F401


def chat(pair):
    a, b, seen_a, seen_b, tmp = pair
    a.send_text(b.id, "привет")
    b.send_text(a.id, "и тебе")
    source = tmp / "макет.cdr"
    source.write_bytes(bytes(range(256)) * 2000)
    mine = a.send_file(b.id, str(source))
    assert wait(lambda: len(b.peers[a.id].log) == 3 and len(a.peers[b.id].log) == 3 and mine["state"] != "queued")
    b.fetch(a.id, mine["id"])
    assert wait(lambda: b.peers[a.id].log and any(m.get("path") for m in b.peers[a.id].log))
    return a, b, seen_a, seen_b, tmp


def test_asks_then_returns_texts_and_files(pair):
    a, b, seen_a, seen_b, _ = chat(pair)
    mine = [m["id"] for m in a.peers[b.id].log]
    with a.lock:
        a.peers[b.id].log.clear()                                          # как после перезапуска LOVI
    meet(a, b)
    assert wait(lambda: a.peers[b.id].online)
    sizes = a.ask_sizes(b.id, 0)
    assert sizes["light"][0] == 2 and sizes["all"][0] == 3 and sizes["all"][1] > 500_000
    assert a.ask_history(b.id, 0, "all")
    assert wait(lambda: any(what == "history_ask" for what, *_ in seen_b))
    assert not [m for m in a.peers[b.id].log if m["id"] in mine]          # без разрешения ничего
    b.give_history(a.id)
    assert wait(lambda: any(what == "history_done" for what, *_ in seen_a))
    back = {m["id"]: m for m in a.peers[b.id].log}
    assert all(i in back for i in mine)
    got = next(m for m in back.values() if m["kind"] == "file")
    assert got["me"] and wait(lambda: got.get("path"))                    # свой файл вернулся
    assert os.path.getsize(got["path"]) == 512000


def test_refusal_and_uninvited_parts(pair):
    a, b, seen_a, seen_b, _ = pair
    b.post(b.peers[a.id], {"type": "history_part", "items": [{"id": "x", "kind": "text", "text": "подсунул",
                                                              "ts": time.time()}], "last": True})
    b.send_text(a.id, "а вот это обычное")
    assert wait(lambda: a.peers[b.id].log)
    assert [m["text"] for m in a.peers[b.id].log] == ["а вот это обычное"]
    a.ask_history(b.id, 0, "light")
    assert wait(lambda: any(what == "history_ask" for what, *_ in seen_b))
    b.refuse_history(a.id)
    assert wait(lambda: ("history_done", b.id, -1) in seen_a)


def test_deleted_stays_deleted(pair):
    a, b, seen_a, seen_b, _ = chat(pair)
    dropped = next(m["id"] for m in a.peers[b.id].log if m["kind"] == "text" and m["me"])
    a.delete(b.id, dropped)
    assert wait(lambda: b.peers[a.id].find(dropped).get("hidden_there"))
    a.ask_history(b.id, 0, "light")
    assert wait(lambda: any(what == "history_ask" for what, *_ in seen_b))
    b.give_history(a.id)
    assert wait(lambda: any(what == "history_done" for what, *_ in seen_a))
    assert not a.peers[b.id].find(dropped)
