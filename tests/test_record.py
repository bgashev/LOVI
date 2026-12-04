"""Запись экрана: команды FFmpeg для Windows и macOS, разбор устройств Mac, сведение звука."""
import unittest
from unittest import mock

from lovi.screenrec import recorder

LISTING = """[AVFoundation indev @ 0x1] AVFoundation video devices:
[AVFoundation indev @ 0x1] [0] FaceTime HD Camera
[AVFoundation indev @ 0x1] [1] Capture screen 0
[AVFoundation indev @ 0x1] [2] Capture screen 1
[AVFoundation indev @ 0x1] AVFoundation audio devices:
[AVFoundation indev @ 0x1] [0] MacBook Pro Microphone
"""


class Record(unittest.TestCase):
    options = dict(rect=(1920, 10, 801, 601), fps=30, cursor=False, screen=1, mic="0")

    def test_windows_input(self):
        args, filters = recorder.video_input(self.options, "win32")
        self.assertIn("gdigrab", args)
        self.assertEqual(args[args.index("-video_size") + 1], "800x600")
        self.assertEqual(args[args.index("-offset_x") + 1], "1920")
        self.assertEqual(args[args.index("-draw_mouse") + 1], "0")
        self.assertEqual(filters, [])

    def test_mac_input(self):
        args, filters = recorder.video_input(self.options, "darwin")
        self.assertEqual(args[-1], "1:0")
        self.assertEqual(filters, ["crop=800:600:1920:10"])
        args, _ = recorder.video_input({**self.options, "mic": ""}, "darwin")
        self.assertEqual(args[-1], "1:none")

    def test_mac_devices(self):
        screens, mics = recorder.mac_devices(LISTING)
        self.assertEqual(screens, [1, 2])
        self.assertEqual(mics, [("0", "MacBook Pro Microphone")])

    def test_sound_is_aligned_with_picture(self):
        with mock.patch("lovi.engine.ffmpeg_path", return_value="ffmpeg"):
            command = recorder.join_command("v.mkv", [("s.wav", 10.0), ("m.wav", 10.9)], 10.4,
                                            False, "out.mkv")
        graph = command[command.index("-filter_complex") + 1]
        self.assertIn("atrim=start=0.400", graph)  # начался раньше картинки
        self.assertIn("adelay=500", graph)         # начался позже
        self.assertIn("amix=inputs=2", graph)


if __name__ == "__main__":
    unittest.main()
