import base64

import pytest

from lovi.hotkey import admin, steps, system


ARGS = {"shell": "powershell", "line": "Restart-Service 'Spooler'", "folder": "", "limit": 10}


def test_name_changes_with_command():
    one = admin.name("ab12", ARGS)
    assert one.startswith("cmd-ab12-") and one == admin.name("ab12", dict(ARGS))
    assert one != admin.name("ab12", {**ARGS, "line": "Stop-Service Spooler"})
    assert admin.prefix("a'; *") == "cmd-a-"


def test_command_is_baked_into_task():
    program, doves = admin.action(ARGS)
    assert program.endswith("conhost.exe") and "-NoProfile" in doves and "set COR_PROFILER=&" in doves
    code = doves.rsplit("-EncodedCommand ", 1)[1].rstrip('"')
    assert ARGS["line"] in base64.b64decode(code).decode("utf-16-le")
    assert "/d /s /c" in admin.action({"shell": "cmd", "line": "ipconfig /flushdns\nnet stop spooler"})[1]
    script = admin.register_script("ab12", ARGS, "S-1-5-21-1")
    assert "RunLevel Highest" in script and "Spooler" not in script
    with pytest.raises(system.Trouble):
        admin.action({"line": "x" * 2000})


def test_no_permission_no_run(monkeypatch):
    monkeypatch.setattr(system, "only_windows", lambda: None)
    monkeypatch.setattr(admin, "allowed", lambda *a: False)
    with pytest.raises(system.Trouble):
        admin.run("ab12", ARGS)
    assert steps.STEPS["command"].start()["admin"] is False
