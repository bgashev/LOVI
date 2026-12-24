"""«Мост» между компьютерами: сигналы соседей, согласие получателя и защита приёма."""
import os
import http.client
import json
import zipfile

import unittest

try:
    import pytest
except ImportError:   # сборка гоняет unittest, эти проверки только для pytest
    raise unittest.SkipTest("нужен pytest")

from lovi import nearby, radar


def service(tmp_path, answer, got=None):
    item = nearby.Service("Приёмник", "me", str(tmp_path / "in"), lambda offer: answer,
                          lambda paths, name: got.append((paths, name)) if got is not None else None,
                          port=0)
    item.start()
    return item


def peer(item):
    return {"ip": "127.0.0.1", "port": item.server.server_address[1]}


def test_send_and_receive(tmp_path):
    got = []
    item = service(tmp_path, True, got)
    try:
        big = tmp_path / "ролик.mp4"
        big.write_bytes(b"x" * 700_000)
        empty = tmp_path / "пусто.txt"
        empty.write_bytes(b"")
        shares = []
        for _ in range(2):  # повторная отправка не затирает прежнее
            nearby.send(peer(item), [str(big), str(empty)], "Отправитель", shares.append)
        assert shares[-1] == 1.0
        paths, name = got[0]
        assert name == "Отправитель" and [os.path.basename(p) for p in paths] == ["ролик.mp4", "пусто.txt"]
        assert len(list((tmp_path / "in").iterdir())) == 4
    finally:
        item.stop()


def test_refusal_saves_nothing(tmp_path):
    item = service(tmp_path, False)
    try:
        (tmp_path / "a.txt").write_text("a")
        with pytest.raises(nearby.Refused, match="отказался"):
            nearby.send(peer(item), [str(tmp_path / "a.txt")], "x")
        assert not list((tmp_path / "in").iterdir())
    finally:
        item.stop()


def post(item, path, body, headers):
    connection = http.client.HTTPConnection("127.0.0.1", item.server.server_address[1], timeout=10)
    connection.request("POST", path, body, headers)
    response = connection.getresponse()
    return response.status, json.loads(response.read())


def test_guards(tmp_path):
    item = service(tmp_path, True)
    try:
        offer = json.dumps({"name": "x", "files": [{"name": "..\\..\\evil.bat", "size": 3}]}).encode()
        assert post(item, "/offer", offer, {})[0] == 403          # страница из браузера
        assert post(item, "/file/guess/0", b"abc", {"X-LOVI": "1"})[0] == 403
        token = post(item, "/offer", offer, {"X-LOVI": "1"})[1]["token"]
        assert post(item, f"/file/{token}/0", b"abcdef", {"X-LOVI": "1"})[0] == 400   # не тот размер
        token = post(item, "/offer", offer, {"X-LOVI": "1"})[1]["token"]
        assert post(item, f"/file/{token}/0", b"abc", {"X-LOVI": "1"})[0] == 200
        assert post(item, f"/file/{token}/0", b"abc", {"X-LOVI": "1"})[0] == 403      # второй раз нельзя
        assert [p.name for p in (tmp_path / "in").iterdir()] == ["evil.bat"]
    finally:
        item.stop()


def test_folder_goes_as_zip(tmp_path):
    folder = tmp_path / "Макеты"
    (folder / "6x3").mkdir(parents=True)
    (folder / "6x3" / "баннер.txt").write_text("a")
    ready = radar.zipped([str(folder)], str(tmp_path / "scratch"))
    with zipfile.ZipFile(ready[0]) as pack:
        assert pack.namelist() == ["Макеты/6x3/баннер.txt"]
    assert ready[0].endswith("Макеты.zip")


def test_beacons(tmp_path):
    item = service(tmp_path, True)
    try:
        hello = {"app": "lovi", "id": "other", "name": "Монтажный", "os": "Windows", "port": 5000}
        item.heard(json.dumps(hello).encode(), "192.168.1.7")
        item.heard(json.dumps(dict(hello, id="far")).encode(), "8.8.8.8")   # не своя сеть
        item.heard(json.dumps(dict(hello, id="me")).encode(), "192.168.1.8")  # это мы
        item.heard(b"garbage", "192.168.1.9")
        assert [p["name"] for p in item.peers()] == ["Монтажный"]
    finally:
        item.stop()
