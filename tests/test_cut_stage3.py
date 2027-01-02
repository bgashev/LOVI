"""Cut, этап 3: кривая скорости и эффекты голоса."""
import json
import subprocess

import numpy as np
import pytest

from lovi import convert
from lovi.editor import export, model, ramp


def project():
    p = model.Project()
    media = {"path": "/x.mp4", "kind": "video", "length": 10.0, "width": 320, "height": 240, "sound": True, "hdr": ""}
    clip = p.add(media, "main")
    p.add(media, "main")
    p.speech["/x.mp4"] = [["раз", 1.0, 1.4], ["два", 8.0, 8.4]]
    return p, clip


@pytest.mark.parametrize("key,name,points", ramp.PRESETS)
def test_map_goes_there_and_back(key, name, points):
    way = ramp.Map(points, 7.0)
    for second in (0, 1.3, 3.5, 6.9, 7):
        assert way.back(way.out(second)) == pytest.approx(second, abs=1e-6)
    assert way.total > 0


def test_ramp_on_a_clip_and_off_again():
    p, clip = project()
    points = ramp.PRESETS[1][2]
    way = ramp.Map(points, 10.0)
    p.ramped_clip(clip.id, "/made.mp4", way.total, points)
    second = p.on("main")[1]
    assert clip.path == "/made.mp4" and clip.dur == pytest.approx(way.total, abs=.05)
    assert second.start == pytest.approx(clip.end)                 # соседний клип уехал следом
    assert p.speech["/made.mp4"][0][1] == pytest.approx(way.out(1.0))  # субтитры на своих словах
    assert p.segment(clip.id)[0] == "/x.mp4" and p.segment(clip.id)[2] == pytest.approx(10.0, abs=.05)
    saved = model.Project.from_json(p.to_json())
    assert saved.get(clip.id).ramp["points"] == points
    p.plain_clip(clip.id)
    assert clip.path == "/x.mp4" and clip.ramp == {} and clip.dur == pytest.approx(10.0, abs=.05)
    assert second.start == pytest.approx(clip.end)


def test_split_ramped_clip_goes_back_to_its_own_piece():
    p, clip = project()
    p.ramped_clip(clip.id, "/made.mp4", ramp.Map(ramp.PRESETS[2][2], 10.0).total, ramp.PRESETS[2][2])
    right = p.split(clip.id, 2.0)
    _, start, span = p.segment(right.id)
    assert start == pytest.approx(ramp.Map(ramp.PRESETS[2][2], 10.0).back(2.0), abs=.05)
    assert start + span == pytest.approx(10.0, abs=.05)


def made(tmp_path, name, *source):
    target = str(tmp_path / name)
    subprocess.run([convert.tool(), "-v", "error", "-y", *source, target], check=True)
    return target


def heard(path):
    raw = subprocess.run([convert.tool(), "-v", "error", "-i", path, "-f", "f32le", "-ac", "1", "-ar", "48000", "-"], capture_output=True, check=True)
    return np.frombuffer(raw.stdout, np.float32)


def test_baked_sound_stays_with_the_picture(tmp_path):
    source = made(tmp_path, "s.mp4", "-f", "lavfi", "-i", "color=black:s=160x120:r=30:d=4", "-f", "lavfi", "-i",
                  "aevalsrc='0.8*sin(2*PI*880*t)*lt(mod(t,1),0.06)':d=4:s=48000", "-pix_fmt", "yuv420p")
    points = ramp.PRESETS[1][2]
    path, total = ramp.bake(source, 0.0, 4.0, points, 30, True, True, "", str(tmp_path / "cache"))
    way, sound = ramp.Map(points, 4.0), heard(path)
    assert len(sound) / 48000 == pytest.approx(total, abs=.05)
    for second in (1, 2, 3):
        at = way.out(second)
        window = np.abs(sound[int((at - .15) * 48000):int((at + .2) * 48000)])
        assert (window > .2).any()
        assert abs((int((at - .15) * 48000) + np.argmax(window > .2)) / 48000 - at) < .09


def test_ten_bit_source_stays_ten_bit(tmp_path):
    source = made(tmp_path, "d.mp4", "-f", "lavfi", "-i", "testsrc=s=160x120:r=30:d=2", "-pix_fmt", "yuv420p10le", "-c:v", "libx264")
    path, _ = ramp.bake(source, 0.0, 2.0, ramp.PRESETS[0][2], 30, True, False, "", str(tmp_path / "cache"))
    out = subprocess.run([convert.tool(), "-hide_banner", "-i", path], capture_output=True, text=True).stderr
    assert "yuv420p10le" in out


@pytest.mark.parametrize("key", model.VOICE_KEYS)
def test_every_voice_effect_runs_and_keeps_length(tmp_path, key):
    clip = model.Clip(1, "main", "x", "video", 0, 2.0, fxv=key)
    raw = subprocess.run([convert.tool(), "-v", "error", "-f", "lavfi", "-i", "sine=f=300:d=2", "-af", export._sound(clip, 2.0, 48000),
                          "-f", "f32le", "-ac", "1", "-"], capture_output=True, check=True)
    sound = np.frombuffer(raw.stdout, np.float32)
    assert len(sound) == 96000 and np.abs(sound).max() > .02


def test_listen_takes_the_piece_under_the_head(tmp_path):
    source = made(tmp_path, "t.wav", "-f", "lavfi", "-i", "sine=f=300:d=20")
    clip = model.Clip(1, "sound", source, "audio", 2.0, 15.0, length=20.0, fxv="echo")
    target = str(tmp_path / "ear.wav")
    subprocess.run(export.sample_command(clip, 5.0, 48000, target), check=True)
    assert len(heard(target)) / 48000 == pytest.approx(6.0, abs=.02)
