"""«Рядом»: два узла на одной машине — шифрование, сообщения, файлы, сверка, возврат истории."""
import json
import time

import pytest

from lovi.chat import crypto, engine


def make(tmp_path, name, events):
    node = engine.Engine(name, str(tmp_path / name), tmp_path / f"{name}.key",
                         emit=lambda what, pid, value: events.append((what, pid, value)), port=0)
    node.start()
    return node


def meet(a, b):
    a.heard(b.hello(), "127.0.0.1")
    b.heard(a.hello(), "127.0.0.1")


def wait(check, seconds=5):
    end = time.time() + seconds
    while time.time() < end:
        if check():
            return True
        time.sleep(.02)
    return False


@pytest.fixture
def pair(tmp_path):
    seen_a, seen_b = [], []
    a, b = make(tmp_path, "a", seen_a), make(tmp_path, "b", seen_b)
    meet(a, b)
    yield a, b, seen_a, seen_b, tmp_path
    a.stop()
    b.stop()


def test_talk_react_read(pair):
    a, b, *_ = pair
    sent = a.send_text(b.id, "привет")
    assert wait(lambda: b.peers[a.id].log and sent["state"] == "sent")
    got = b.peers[a.id].log[0]
    assert got["text"] == "привет" and not got["me"] and b.peers[a.id].unread == 1
    b.react(a.id, got["id"], "🔥")
    assert wait(lambda: sent["theirs"] == "🔥")
    b.mark_read(a.id)
    assert wait(lambda: sent["state"] == "read")


def test_wire_is_closed_and_replay_refused(pair):
    a, b, *_ = pair
    envelope = a.envelope(a.peers[b.id], {"type": "msg", "item": {"id": "1", "kind": "text", "text": "секрет"}})
    assert "секрет" not in json.dumps(envelope, ensure_ascii=False)
    b.open(envelope, "127.0.0.1")
    with pytest.raises(ValueError):
        b.open(envelope, "127.0.0.1")               # повтор
    broken = dict(a.envelope(a.peers[b.id], {"type": "typing"}), key=crypto.public(crypto.X25519PrivateKey.generate()).hex())
    with pytest.raises(ValueError):
        b.open(broken, "127.0.0.1")                 # чужой под чужим ключом


def test_file_waits_for_unverified_and_arrives(pair):
    a, b, _, _, tmp = pair
    source = tmp / "макет.cdr"
    source.write_bytes(bytes(range(256)) * 3000)
    a.send_file(b.id, str(source))
    assert wait(lambda: b.peers[a.id].log)
    got = b.peers[a.id].log[0]
    assert "path" not in got                        # незнакомец ничего не кладёт на диск сам
    b.fetch(a.id, got["id"])
    assert wait(lambda: got.get("path"))
    assert open(got["path"], "rb").read() == source.read_bytes()
    b.trust(a.id, True)
    a.send_file(b.id, str(source))
    assert wait(lambda: len(b.peers[a.id].log) == 2 and b.peers[a.id].log[1].get("path"))


def test_codes_match(pair):
    a, b, _, seen_b, _ = pair
    mine = a.verify(b.id)
    assert mine and wait(lambda: any(w == "verify" for w, _, _ in seen_b))
    assert next(v for w, _, v in seen_b if w == "verify") == mine


def test_history_returns_to_restarted_side_only(pair):
    a, b, _, _, tmp = pair
    a.send_text(b.id, "раз")
    b_log = lambda: b.peers[a.id].log
    assert wait(lambda: b_log())
    b.send_text(a.id, "два")
    assert wait(lambda: len(a.peers[b.id].log) == 2)
    a.stop()
    again = make(tmp, "a", [])                      # тот же ключ, память пустая
    meet(again, b)
    assert again.id == a.id
    assert wait(lambda: b.id in again.peers and len(again.peers[b.id].log) == 2)
    assert [(m["text"], m["me"]) for m in again.peers[b.id].log] == [("раз", True), ("два", False)]
    again.stop()


def test_old_side_is_invited_to_update(pair):
    a, b, seen_a, seen_b, _ = pair
    a.peers[b.id].can = ("text",)                   # будто у b старая версия
    assert a.send_voice(b.id, b"RIFF....", 2) is None
    a.send_voice(b.id, b"RIFF....", 2)              # второй раз не повторяем
    assert [(m["kind"], m["side"]) for m in a.peers[b.id].log] == [("notice", "mine")]
    assert wait(lambda: a.id in b.peers and b.peers[a.id].log)
    assert [(m["side"], m["text"]) for m in b.peers[a.id].log] == [("theirs", "голосовые")]
    b.handle(b.peers[a.id], {"type": "msg", "item": {"kind": "sticker"}, "label": "стикеры"})
    b.handle(b.peers[a.id], {"type": "poll", "label": "опросы"})
    assert [m["text"] for m in b.peers[a.id].log] == ["голосовые", "стикеры", "опросы"]
