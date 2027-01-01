"""Видеоредактор: правки проекта и настоящий экспорт с проверкой кадров и звука."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from array import array

from PIL import Image

from lovi import convert
from lovi.editor import export, media, model
from lovi.editor.model import FPS, History, Project


def video(length=10.0, **extra):
    return {"path": "/x/a.mp4", "kind": "video", "length": length, "width": 1920,
            "height": 1080, "sound": True, **extra}


class Model(unittest.TestCase):
    def test_frame_rate_keeps_joints(self):
        """Другая частота кадров: стыки встают на новые кадры, без щелей и наездов, и это переживает сохранение."""
        p = Project()
        clip = p.add(video(60))
        for cut in (1.1, 2.3, 3.7, 5.9, 7.1):
            clip = p.split(clip.id, cut)
        for fps in (24, 60, 25, 50, 30):
            p.set_fps(fps)
            clips = p.on("main")
            self.assertTrue(all(one.end == two.start for one, two in zip(clips, clips[1:])), fps)
            self.assertTrue(all(abs(c.start * fps - round(c.start * fps)) < 1e-4 for c in clips), fps)
        p.set_fps(24)
        p.rate, p.back = 44100, "white"
        again = Project.from_json(p.to_json())
        self.assertEqual((again.fps, again.rate, again.back), (24, 44100, "white"))
        old = json.loads(p.to_json())
        for key in ("fps", "rate", "back"):
            del old[key]
        old = Project.from_json(json.dumps(old))
        self.assertEqual((old.fps, old.rate, old.back), (30, 48000, "black"))
        with self.assertRaises(ValueError):
            Project.from_json(json.dumps({**json.loads(p.to_json()), "fps": 7}))

    def test_add_goes_to_end_and_never_overlaps(self):
        p = Project()
        a, b = p.add(video()), p.add(video())
        self.assertEqual((a.start, b.start), (0, 10))
        c = p.add(video(4), at=3)
        spans = sorted((x.start, x.end) for x in p.on("main"))
        self.assertTrue(all(one[1] <= two[0] for one, two in zip(spans, spans[1:])))
        self.assertGreaterEqual(c.start, 20)

    def test_wrong_track(self):
        with self.assertRaises(ValueError):
            Project().add(video(), "sound")

    def test_split_keeps_source_continuous(self):
        p = Project()
        a = p.add(video())
        b = p.split(a.id, 4.0)
        self.assertEqual((a.dur, b.start, b.src, b.dur), (4, 4, 4, 6))
        self.assertIsNone(p.split(a.id, 0.01))

    def test_many_splits_leave_no_gaps(self):
        p = Project()
        clip = p.add(video(60))
        t = 0.0
        for _ in range(200):
            t += .2333
            clip = p.split(clip.id, t) or clip
        clips = p.on("main")
        self.assertTrue(all(abs(a.end - b.start) < 1e-6 for a, b in zip(clips, clips[1:])))
        self.assertAlmostEqual(sum(c.dur for c in clips), 60, places=3)

    def test_ripple_delete(self):
        p = Project()
        a, b, c = p.add(video()), p.add(video()), p.add(video())
        music = p.add({"path": "/x/m.mp3", "kind": "audio", "length": 30}, at=12)
        p.delete(b.id, ripple=True)
        self.assertEqual((a.start, c.start, music.start), (0, 10, 12))

    def test_move_and_trim_respect_neighbours(self):
        p = Project()
        a, b = p.add(video()), p.add(video())
        p.trim(a.id, "b", 14)
        self.assertEqual(a.end, 10)
        p.trim(b.id, "a", 12)
        self.assertEqual((b.start, b.src, b.dur), (12, 2, 8))
        p.trim(b.id, "a", 3)
        self.assertEqual((b.start, b.src), (10, 0))
        p.move(b.id, 5)
        self.assertGreaterEqual(b.start, a.end)

    def test_snap_both_edges_and_markers(self):
        p = Project()
        p.add(video())
        p.mark(15)
        self.assertEqual(p.snap(10.1, .2), (10.0, 10.0))
        self.assertEqual(p.snap(12.9, .2, tail=2), (13.0, 15.0))
        self.assertEqual(p.snap(12, .2)[1], None)
        self.assertFalse(p.mark(15))
        self.assertEqual(p.markers, [])

    def test_speed_keeps_the_same_piece_and_shifts_neighbours(self):
        p = Project()
        a, b = p.add(video()), p.add(video())
        self.assertTrue(p.set_speed(a.id, 2.0))
        self.assertEqual((a.dur, b.start, a.source_at(1)), (5, 5, 2))
        right = p.split(a.id, 2)
        self.assertEqual((right.src, right.dur, right.speed), (4, 3, 2.0))
        p.trim(right.id, "b", 100)
        self.assertEqual(right.dur, 3)  # дальше файла не вытянуть
        p.set_speed(a.id, .5)
        self.assertEqual((a.dur, right.start, b.start), (8, 8, 11))
        self.assertFalse(p.set_speed(a.id, 3.0))

    def test_detach_sound_and_duplicate(self):
        p = Project()
        a = p.add(video())
        sound = p.detach_sound(a.id)
        self.assertEqual((sound.track, sound.kind, sound.dur, a.sound), ("sound", "audio", 10, False))
        self.assertIsNone(p.detach_sound(a.id))
        copy = p.duplicate(a.id)
        self.assertEqual((copy.start, copy.dur), (10, 10))
        self.assertNotEqual(copy.id, a.id)

    def test_freeze(self):
        p = Project()
        a = p.add(video())
        p.add(video())
        still = {"path": "/x/f.png", "kind": "image", "length": 0, "width": 1920, "height": 1080}
        frozen = p.freeze(4, still, 2)
        self.assertEqual([(c.start, c.dur) for c in p.on("main")],
                         [(0, 4), (4, 2), (6, 6), (12, 10)])
        self.assertEqual(frozen.kind, "image")
        self.assertEqual(a.dur, 4)

    def test_history_and_json(self):
        p = Project()
        history = History(p)
        a = p.add(video())
        history.commit()
        p.split(a.id, 5)
        history.commit()
        self.assertFalse(history.commit())
        history.undo()
        self.assertEqual(len(p.clips), 1)
        history.redo()
        self.assertEqual(len(p.clips), 2)
        self.assertEqual(Project.from_json(p.to_json()).to_json(), p.to_json())
        for bad in ("", "{}", "[1]", json.dumps({"fmt": "x", "clips": [], "markers": [],
                                                 "last_id": 0})):
            with self.assertRaises(ValueError):
                Project.from_json(bad)

    def test_rotated_report(self):
        text = ("Stream #0:0(und): Video: hevc (Main 10), yuv420p10le(tv, bt2020nc/bt2020/"
                "arib-std-b67), 3840x2160, 30 fps\n displaymatrix: rotation of -90.00 degrees\n"
                " Stream #0:1: Audio: aac, 44100 Hz\n")
        self.assertEqual(media.read_report(text),
                         {"width": 2160, "height": 3840, "hdr": "arib-std-b67", "sound": True})


def ffmpeg(*args):
    subprocess.run([convert.tool(), "-v", "error", "-nostdin", "-y", *args], check=True)


def picture(path, second):
    out = path + ".png"
    ffmpeg("-ss", f"{second}", "-i", path, "-frames:v", "1", out)
    with Image.open(out) as image:
        return image.convert("RGB")


def loudness(path, start, length=.2):
    raw = subprocess.run([convert.tool(), "-v", "error", "-nostdin", "-ss", str(start), "-t",
                          str(length), "-i", path, "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
                         capture_output=True, check=True).stdout
    samples = array("h")
    samples.frombytes(raw[:len(raw) // 2 * 2])
    return max(map(abs, samples), default=0) / 32768


def near(pixel, colour):
    return all(abs(a - b) < 45 for a, b in zip(pixel, colour))


@unittest.skipUnless(shutil.which("ffmpeg"), "нужен FFmpeg")
class Export(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.mkdtemp()
        cls.cache = os.path.join(cls.folder, "cache")
        join = lambda name: os.path.join(cls.folder, name)
        for name, colour, sound in (("red.mp4", "red", True), ("blue.mp4", "blue", False)):
            args = ["-f", "lavfi", "-i", f"color={colour}:s=640x360:r=25:d=4"]
            if sound:
                args += ["-f", "lavfi", "-i", "sine=frequency=440:duration=4"]
            ffmpeg(*args, "-pix_fmt", "yuv420p", "-shortest", join(name))
        ffmpeg("-f", "lavfi", "-i", "sine=frequency=880:duration=10", join("music.wav"))
        Image.new("RGBA", (200, 200), (0, 255, 0, 255)).save(join("logo.png"))
        cls.red, cls.blue, cls.music, cls.logo = (
            media.probe(join(n), cls.cache)
            for n in ("red.mp4", "blue.mp4", "music.wav", "logo.png"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder, ignore_errors=True)

    def test_probe(self):
        self.assertEqual((self.red["kind"], self.red["width"], self.red["sound"]),
                         ("video", 640, True))
        self.assertEqual((self.music["kind"], self.logo["kind"]), ("audio", "image"))
        self.assertGreater(max(media.peaks(self.music["path"])), .05)

    def test_chosen_settings_reach_the_file(self):
        """Кадры в секунду, частота звука и фон из окна проекта доходят до готового MP4."""
        for fps, rate in ((60, 44100), (24, 48000)):
            p = Project("640x360")
            p.fps, p.rate, p.back = fps, rate, "white"
            p.add(self.blue, at=1, dur=1)            # 0…1 пауза: виден фон
            clip = p.add(self.red, at=2, dur=1)
            clip.anim_in = "fade"                    # анимированный кусок идёт другой дорогой
            out = os.path.join(self.folder, f"set{fps}.mp4")
            export.render(p, out, "small")
            seen = json.loads(subprocess.run(
                [shutil.which("ffprobe"), "-v", "error", "-count_frames", "-show_entries",
                 "stream=codec_type,r_frame_rate,nb_read_frames,sample_rate", "-of", "json", out],
                capture_output=True, check=True).stdout)["streams"]
            picture_, sound = (next(s for s in seen if s["codec_type"] == kind) for kind in ("video", "audio"))
            self.assertEqual((picture_["r_frame_rate"], int(picture_["nb_read_frames"]), sound["sample_rate"]),
                             (f"{fps}/1", 3 * fps, str(rate)))
            self.assertTrue(near(picture(out, .5).getpixel((320, 180)), (255, 255, 255)))
            self.assertTrue(near(picture(out, 1.5).getpixel((320, 180)), (0, 0, 255)))

    def test_full_render(self):
        p = Project("16:9")
        a = p.add(self.red, src=1, dur=2)         # 0…2 красный со звуком
        b = p.add(self.blue, at=3, dur=2)         # 2…3 пауза, 3…5 синий без звука
        logo = p.add(self.logo, "over", at=3.5, dur=1)
        logo.scale = .2
        p.add(self.music, at=4, dur=1)            # 4…5 музыка
        out = os.path.join(self.folder, "out.mp4")
        seen = []
        export.render(p, out, "small", seen.append)
        info = convert.probe(out)
        self.assertAlmostEqual(info["duration"], 5, delta=.1)
        self.assertTrue(near(picture(out, 1).getpixel((960, 540)), (255, 0, 0)))
        self.assertTrue(near(picture(out, 2.5).getpixel((960, 540)), (0, 0, 0)))
        self.assertTrue(near(picture(out, 3.2).getpixel((960, 540)), (0, 0, 255)))
        self.assertTrue(near(picture(out, 4.0).getpixel((960, 540)), (0, 255, 0)))
        self.assertTrue(near(picture(out, 4.7).getpixel((960, 540)), (0, 0, 255)))
        self.assertGreater(loudness(out, 1), .05)
        self.assertLess(loudness(out, 2.4), .01)
        self.assertLess(loudness(out, 3.2), .01)
        self.assertGreater(loudness(out, 4.4), .05)
        self.assertEqual(seen[-1], 1.0)
        self.assertEqual(seen, sorted(seen))
        self.assertFalse([n for n in os.listdir(self.folder) if n.startswith(".lovi-")])
        self.assertEqual((a.dur, b.dur), (2, 2))

    def test_vertical_with_freeze_and_join(self):
        p = Project("9:16")
        first = p.add(self.red)
        p.split(first.id, 1.5)
        still = media.freeze(self.red["path"], 1.0, self.cache)
        p.freeze(1.0, still, 1)
        out = os.path.join(self.folder, "tall.mp4")
        export.render(p, out, "small")
        self.assertAlmostEqual(convert.probe(out)["duration"], 5, delta=.1)
        image = picture(out, 1.5)
        self.assertEqual(image.size, (1080, 1920))
        self.assertTrue(near(image.getpixel((540, 960)), (255, 0, 0)))
        self.assertTrue(near(image.getpixel((540, 100)), (0, 0, 0)))
        self.assertLess(loudness(out, 1.4), .01)   # под стоп-кадром тихо
        self.assertGreater(loudness(out, 2.5), .05)

    def test_hdr_overlay_and_loud_mix(self):
        """HDR с телефона и видео поверх видео: экспорт не должен спотыкаться."""
        hdr = os.path.join(self.folder, "hdr.mp4")
        ffmpeg("-f", "lavfi", "-i", "color=gray:s=360x640:r=30:d=2", "-pix_fmt", "yuv420p10le",
               "-color_primaries", "bt2020", "-color_trc", "arib-std-b67", "-colorspace",
               "bt2020nc", "-c:v", "libx264", hdr)
        info = media.probe(hdr, self.cache)
        p = Project("1:1")
        p.add(info)
        top = p.add(self.red, "over", at=0, dur=2)
        top.volume, top.fade_in, top.fade_out = 2.0, .3, .3
        p.add(self.music, at=0, dur=2).volume = 2.0
        out = os.path.join(self.folder, "hdr-out.mp4")
        export.render(p, out, "small")
        self.assertAlmostEqual(convert.probe(out)["duration"], 2, delta=.1)
        self.assertLessEqual(loudness(out, 1), 1.0)

    def app(self):
        from PySide6.QtWidgets import QApplication
        return QApplication.instance() or QApplication([])

    def test_speed_turn_title_and_fade(self):
        from lovi.editor import titles
        self.app()
        p = Project("16:9")
        a = p.add(self.red, dur=4)
        a.anim_in, a.anim_in_dur = "fade", 1.0
        p.set_speed(a.id, 2.0)            # 4 с файла за 2 с
        b = p.add(self.blue, dur=1)
        p.set_speed(b.id, .25)            # 1 с файла за 4 с
        b.rotate, b.mirror = 90, True
        look = {**titles.look("plate"), "plate_color": "#3FD0A8"}
        title = p.add(titles.render("Привет", look, p.size, self.cache), "text", 3.0, dur=2)
        title.text, title.look = "Привет", look
        title.anim_out, title.anim_out_dur = "left", .5
        out = os.path.join(self.folder, "new.mp4")
        export.render(p, out, "small")
        self.assertAlmostEqual(convert.probe(out)["duration"], 6, delta=.1)
        self.assertLess(picture(out, 0.02).getpixel((960, 540))[0], 80)   # из чёрного
        self.assertTrue(near(picture(out, 1.5).getpixel((960, 540)), (255, 0, 0)))
        turned = picture(out, 2.5)
        self.assertTrue(near(turned.getpixel((960, 540)), (0, 0, 255)))
        self.assertTrue(near(turned.getpixel((100, 540)), (0, 0, 0)))     # стоя: по бокам поля
        self.assertGreater(loudness(out, 1.5), .05)
        green = lambda image: sum(1 for x in image.getdata() if near(x, (63, 208, 168)))
        self.assertGreater(green(picture(out, 4.0).resize((480, 270))), 200)
        self.assertEqual(green(picture(out, 5.5).resize((480, 270))), 0)

    def test_every_animation_renders(self):
        """Все появления и исчезания доходят до готового файла."""
        from lovi.editor import anim
        self.app()
        self.assertEqual(len(anim.KEYS), 28)
        p = Project("1:1")
        for number, key in enumerate(anim.KEYS):
            clip = p.add(self.red if number % 2 == 0 else self.logo, dur=.4)
            clip.anim_in = clip.anim_out = key
            clip.anim_in_dur = clip.anim_out_dur = .2
        out = os.path.join(self.folder, "anim.mp4")
        export.render(p, out, "small")
        self.assertAlmostEqual(convert.probe(out)["duration"], .4 * len(anim.KEYS), delta=.2)
        self.assertGreater(loudness(out, .15), .05)  # у видео звук не потерялся
        self.assertTrue(near(picture(out, .2).getpixel((540, 540)), (255, 0, 0)))
        self.assertTrue(near(picture(out, .6).getpixel((540, 540)), (0, 255, 0)))
        self.assertLess(sum(picture(out, 0.0).getpixel((540, 540))), 90)

    def test_animated_layer_keeps_sound_and_transparency(self):
        self.app()
        p = Project("16:9")
        p.add(self.blue, dur=3)
        top = p.add(self.red, "over", at=0, dur=2)
        top.anim_in, top.anim_in_dur = "right", .5
        p.add(self.music, at=2, dur=1)
        out = os.path.join(self.folder, "layer.mp4")
        export.render(p, out, "small")
        self.assertTrue(near(picture(out, 1).getpixel((960, 540)), (255, 0, 0)))
        self.assertTrue(near(picture(out, 1).getpixel((100, 100)), (0, 0, 255)))
        self.assertTrue(near(picture(out, 0.02).getpixel((960, 540)), (0, 0, 255)))
        self.assertGreater(loudness(out, 1), .05)
        self.assertGreater(loudness(out, 2.4), .05)

    def test_many_sound_pieces(self):
        p = Project("1:1")
        p.add(self.red, dur=4)
        for number in range(40):
            p.add(self.music, at=number / 10, dur=.1)
        out = os.path.join(self.folder, "many.mp4")
        self.assertGreater(len(" ".join(export.final_command(p, "b.mkv", out))), export.LONG)
        export.render(p, out, "small")
        self.assertGreater(loudness(out, 3.5), .05)

    def test_cancel_and_errors_leave_nothing(self):
        p = Project("16:9")
        p.add(self.red)
        out = os.path.join(self.folder, "no.mp4")
        with self.assertRaises(convert.pdfmaker.Cancelled):
            export.render(p, out, cancelled=lambda: True)
        self.assertFalse(os.path.exists(out))
        with self.assertRaises(convert.Failed):
            export.render(p, self.red["path"])
        p.clips[0].path = out + ".gone"
        with self.assertRaises(convert.Failed):
            export.render(p, out)
        self.assertFalse([n for n in os.listdir(self.folder) if n.startswith(".lovi-")])


if __name__ == "__main__":
    unittest.main()


def test_gpu_failure_falls_back_to_cpu(tmp_path, monkeypatch):
    """Видеокарта отказала посреди ролика: он всё равно собирается, а клип со стабилизацией не ломает сборку."""
    import subprocess

    from lovi import convert
    from lovi.editor import export, gpu, model

    source = str(tmp_path / "a.mp4")
    subprocess.run([convert.tool(), "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=320x240:d=1", "-pix_fmt", "yuv420p", source], check=True)
    clip = model.Clip(1, "main", source, "video", 0.0, 1.0, length=1.0, width=320, height=240, steady=True)
    project = model.Project(next(iter(model.FORMATS)), [clip])
    monkeypatch.setattr(gpu, "_broken", set())
    monkeypatch.setattr(gpu, "pick", lambda: None if gpu._broken else "h264_videotoolbox")
    target = str(tmp_path / "out.mp4")
    export.render(project, target)
    assert os.path.getsize(target) > 1000 and "h264_videotoolbox" in gpu._broken
