"""«Messenger»: два узла на одной машине — шифрование, сообщения, файлы, сверка, возврат истории."""
import os
import json
import time

import pytest

from lovi.chat import engine as net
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
    b.handle(b.peers[a.id], {"type": "msg", "item": {"kind": "hologram"}, "label": "голограммы"})
    b.handle(b.peers[a.id], {"type": "poll", "label": "опросы"})
    assert [m["text"] for m in b.peers[a.id].log] == ["голосовые", "голограммы", "опросы"]


def test_download_resumes(tmp_path, monkeypatch):
    mine, other = make(tmp_path, "А", []), make(tmp_path, "Б", [])
    meet(mine, other)
    source = tmp_path / "big.bin"
    source.write_bytes(os.urandom(net.CHUNK * 5 + 123))
    real = net.crypto.unchunk

    def cut(key, number, *rest):
        if number == 3:
            raise OSError("обрыв")
        return real(key, number, *rest)

    monkeypatch.setattr(net.crypto, "unchunk", cut)
    mine.send_file(other.id, str(source))
    assert wait(lambda: other.peers.get(mine.id) and other.peers[mine.id].log)
    message = other.peers[mine.id].log[0]
    other.fetch(mine.id, message["id"])
    assert wait(lambda: message.get("stalled") and message["progress"] is None)
    assert other.got(message) == net.CHUNK * 3
    asked = []
    monkeypatch.setattr(net.crypto, "unchunk", lambda key, number, *rest: asked.append(number) or real(key, number, *rest))
    other.fetch(mine.id, message["id"])
    assert wait(lambda: message.get("path"))
    assert asked[0] == 3 and open(message["path"], "rb").read() == source.read_bytes()
    assert not [f for f in os.listdir(other.folder) if f.endswith(".part")]
    mine.stop(), other.stop()


def test_messages_burn_after_reading(tmp_path):
    mine, other = make(tmp_path, "А", []), make(tmp_path, "Б", [])
    meet(mine, other)
    mine.set_burn(other.id, 60)
    assert wait(lambda: other.peers.get(mine.id) and other.peers[mine.id].burn == 60)
    mine.send_text(other.id, "секрет")
    theirs = other.peers[mine.id]
    assert wait(lambda: any(m["kind"] == "text" for m in theirs.log))
    mine.sweep(time.time() + 3600)                       # пока не прочитано, не пропадает
    assert any(m["kind"] == "text" for m in mine.peers[other.id].log)
    other.mark_read(mine.id)
    assert wait(lambda: any(m.get("dies") for m in mine.peers[other.id].log))
    mine.sweep(time.time() + 61), other.sweep(time.time() + 61)
    assert not any(m["kind"] == "text" for m in mine.peers[other.id].log + theirs.log)
    mine.stop(), other.stop()


def test_delete_for_me_and_both(tmp_path):
    mine, other = make(tmp_path, "А", []), make(tmp_path, "Б", [])
    meet(mine, other)
    mine.send_text(other.id, "раз"), mine.send_text(other.id, "два")
    assert wait(lambda: other.peers.get(mine.id) and len(other.peers[mine.id].log) == 2)
    ours, theirs = mine.peers[other.id], other.peers[mine.id]
    first, second = ours.log[0]["id"], ours.log[1]["id"]
    assert not other.delete(mine.id, first, True)            # чужое у обоих не удалить
    assert mine.delete(other.id, first, True)
    assert wait(lambda: [m["text"] for m in theirs.log] == ["два"] and not ours.wipe)
    assert mine.delete(other.id, second)                     # только у себя
    assert wait(lambda: theirs.log[0].get("hidden_there"))
    assert not ours.log and len(theirs.log) == 1 and not other.pack(theirs)
    mine.stop(), other.stop()


def test_article_and_knock(tmp_path):
    events = []
    mine, other = make(tmp_path, "А", []), make(tmp_path, "Б", events)
    meet(mine, other)
    mine.send_article(other.id, "## Смета\n\n" + "строка сметы " * 900)
    assert wait(lambda: other.peers.get(mine.id) and other.peers[mine.id].log)
    got = other.peers[mine.id].log[0]
    assert got["kind"] == "article" and len(got["text"]) > net.MAX_TEXT
    assert mine.nudge(other.id) and not mine.nudge(other.id)
    assert wait(lambda: any(e[0] == "nudge" for e in events))
    mine.stop(), other.stop()


def test_new_key_under_known_name_is_flagged(tmp_path):
    saved, events = [], []
    mine = engine.Engine("Мой", str(tmp_path / "in"), tmp_path / "me.key", port=0, remember=saved.append,
                         emit=lambda *event: events.append(event))
    mine.start()
    first = make(tmp_path, "Марат", [])
    meet(mine, first)
    mine.send_text(first.id, "привет")
    assert saved[-1] == {first.id: "Марат"} and not mine.suspect(mine.peers[first.id])
    (tmp_path / "2").mkdir()
    second = make(tmp_path / "2", "Марат", [])
    meet(mine, second)
    peer = mine.peers[second.id]
    assert mine.suspect(peer) and [m["side"] for m in peer.log] == ["key"] and second.id not in mine.known
    mine.trust(second.id, True)
    assert not mine.suspect(peer) and not peer.log and mine.known[second.id] == "Марат"
    for node in (mine, first, second):
        node.stop()


def test_connect_by_address(tmp_path):
    a, b = make(tmp_path, "А", []), make(tmp_path, "Б", [])
    sent = []
    a.knock_at = b.knock_at = sent.append
    a.ips = ["192.168.1.2"]
    assert a.reach("8.8.8.8") and a.reach("abc") and a.reach("192.168.1.2")
    assert a.reach(" 192.168.1.7 ") == "" and a.manual == {"192.168.1.7": None}
    b.heard(a.hello(True), "192.168.1.2")
    assert b.peers[a.id].online and b.manual["192.168.1.2"] and sent[-1] == "192.168.1.2"
    a.heard(b.hello(True), "192.168.1.7")
    assert a.peers[b.id].online and a.manual["192.168.1.7"] is None
    a.stop()
    b.stop()


def test_held_message_leaves_after_update(pair):
    a, b, seen_a, seen_b, _ = pair
    a.peers[b.id].can = ("text",)
    assert a.send_voice(b.id, b"RIFF....", 2) is None
    assert a.peers[b.id].log[-1]["held"] and a.peers[b.id].held
    a.peers[b.id].can = net.FEATURES                    # обновился
    a.release(a.peers[b.id])
    assert not a.peers[b.id].held
    assert wait(lambda: a.id in b.peers and any(m["kind"] == "voice" for m in b.peers[a.id].log))


def test_faster_voice_is_shorter():
    from lovi.chat import sound

    frames = b"".join((int(6000 * ((i % 80) / 80 - .5))).to_bytes(2, "little", signed=True) for i in range(32000))
    for speed in (1.5, 2.0):
        assert abs(len(sound.faster(frames, speed, 16000)) / len(frames) - 1 / speed) < .06
    assert sound.faster(frames, 1.0, 16000) is frames
