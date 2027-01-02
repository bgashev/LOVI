"""Mac: то, что доделано после переноса: автозагрузка, MIDI, шаги HotKey."""
import plistlib

from lovi.analyzer import startup
from lovi.hotkey import steps, system
from lovi.notation import keys_in


def test_startup_lists_agents_and_marks_the_switched_off(tmp_path):
    for label, program in (("com.maker.sync", "/Applications/Sync Box.app/Contents/MacOS/agent"), ("org.other.helper", "/usr/local/bin/helper"),
                           ("com.apple.thing", "/usr/bin/x")):
        with open(tmp_path / f"{label}.plist", "wb") as file:
            plistlib.dump({"Label": label, "ProgramArguments": [program]}, file)
    (tmp_path / "broken.plist").write_bytes("не plist".encode())
    said = '\tdisabled services = {\n\t\t"org.other.helper" => disabled\n\t\t"com.maker.sync" => enabled\n\t}'
    found = {item.key: item for item in startup.agents([str(tmp_path)], lambda *a: (0, said))}
    assert set(found) == {"com.maker.sync", "org.other.helper"}
    assert found["com.maker.sync"].name == "Sync Box" and found["com.maker.sync"].on
    assert not found["org.other.helper"].on


def test_midi_messages_from_packet_list():
    # два пакета, упаковка по 4 байта: на Apple Silicon следующий начинается с кратного четырём
    first = (0).to_bytes(8, "little") + (3).to_bytes(2, "little") + bytes([0x90, 60, 127])
    second = (0).to_bytes(8, "little") + (3).to_bytes(2, "little") + bytes([0x80, 60, 0])
    data = (2).to_bytes(4, "little") + first + b"\0\0\0" + second
    got = [event for part in keys_in.packets(lambda at, n: data[at:at + n], 0, True) for event in keys_in.events(part)]
    assert got == [(60, 1.0), (60, 0.0)]
    assert keys_in.events(bytes([0xF8, 0xC0, 5, 0x90, 64, 0])) == [(64, 0.0)]      # такт и смена тембра не мешают


def test_music_and_desktop_icons_are_no_longer_windows_only():
    assert not steps.STEPS["media"].windows and not steps.STEPS["icons"].windows
    assert set(steps.NOT_ON_MAC) <= set(steps.STEPS)


def test_desktop_icons_on_mac(monkeypatch):
    done = []

    def run(command, timeout=30):
        done.append(command)
        return (1, "") if command[1] == "read" else (0, "")
    monkeypatch.setattr(system, "MAC", True)
    monkeypatch.setattr(system, "quiet", run)
    assert system.icons("look") is True
    assert system.icons(False) is False
    assert ["killall", "Finder"] in done and ["defaults", "write", "com.apple.finder", "CreateDesktop", "-bool", "false"] in done
