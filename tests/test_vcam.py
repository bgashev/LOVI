"""LOVI Camera: как кадр ложится в общую память и что уходит в релиз."""
import os
import struct
import unittest
from pathlib import Path

from PySide6.QtGui import QColor, QImage

from lovi.phonecam import vcam

ROOT = Path(__file__).resolve().parent.parent


class Memory(unittest.TestCase):
    def test_frame(self):
        buffer = bytearray(vcam.SIZE)
        feed = vcam.Feed(buffer)
        image = QImage(33, 20, QImage.Format_RGB32)          # нечётная ширина: строки QImage с отступом
        image.fill(QColor(10, 20, 30))
        image.setPixelColor(32, 19, QColor(200, 100, 50))
        feed.send(image)
        magic, wide, high, number, tick, *_ = struct.unpack("<8I", buffer[:32])
        self.assertEqual((magic, wide, high, number % 2), (vcam.MAGIC, 33, 20, 0))
        self.assertEqual(tuple(buffer[32:35]), (30, 20, 10))
        last = 32 + (33 * 20 - 1) * 3
        self.assertEqual(tuple(buffer[last:last + 3]), (50, 100, 200))
        feed.send(image)
        self.assertEqual(struct.unpack("<I", buffer[12:16])[0], number + 2)
        self.assertEqual(len(buffer), vcam.SIZE)

    def test_big_frame_fits(self):
        buffer = bytearray(vcam.SIZE)
        vcam.Feed(buffer).send(QImage(3840, 2160, QImage.Format_RGB32))
        self.assertEqual(struct.unpack("<3I", buffer[:12])[1:], (1920, 1080))
        self.assertEqual(len(buffer), vcam.SIZE)

    def test_same_numbers_as_library(self):
        shared = (ROOT / "installer/camera/shared.h").read_text(encoding="utf-8")
        self.assertIn("0x4d41434cu", shared)
        self.assertIn(r'L"Local\\LOVICamera1"', shared)
        self.assertEqual(vcam.MEMORY, "Local\\LOVICamera1")
        source = (ROOT / "installer/camera/lovicam.cpp").read_text(encoding="utf-8")
        self.assertIn("{7C1E5B0A-3C0E-4D5B-9E57-1A0B7F2C9D41}", source)
        release = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")
        for bits in (64, 32):
            self.assertTrue((ROOT / f"lovi/phonecam/lovicam{bits}.dll").is_file())
            self.assertIn(f"lovicam{bits}.dll", release)


if __name__ == "__main__":
    unittest.main()
