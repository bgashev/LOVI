"""Телефон ушёл из эфира: «bye» снимает его сразу, без ожидания тишины."""
from lovi.phonecam import server


def test_bye_frees_the_camera_at_once():
    hub = server.Hub()
    try:
        client = server.Client("iPhone", "k")
        hub.approved.add("k")
        hub.hello(client)
        assert hub.active is client
        hub.text(client, {"t": "bye"})
        assert hub.active is None and client.dropped
    finally:
        hub.stop()
