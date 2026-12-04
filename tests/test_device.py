import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

import numpy

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from lovi.neural import device  # noqa: E402


class Fake:
    def __init__(self, delay, fail=False, value=1.0):
        self.delay, self.fail, self.value, self.runs = delay, fail, value, 0

    def run(self, outputs, feed):
        self.runs += 1
        if self.fail:
            raise RuntimeError("нет")
        time.sleep(self.delay)
        return [numpy.full(2, self.value, numpy.float32)]


class Options:
    pass


class Device(unittest.TestCase):
    def setUp(self):
        old = device.enabled
        device.enabled = lambda: True
        self.addCleanup(setattr, device, "enabled", old)
        device.verdicts.clear()

    def net(self, cpu, gpu):
        return device.Net("m", Options, lambda path, options, on_gpu: gpu if on_gpu else cpu)

    def test_faster_wins(self):
        for slow_gpu in (False, True):
            device.verdicts.clear()
            cpu, gpu = Fake(.002 if slow_gpu else .05), Fake(.05 if slow_gpu else .002)
            net = self.net(cpu, gpu)
            for _ in range(6):
                net.run(None, {})
            self.assertEqual(device.verdicts["m"], "cpu" if slow_gpu else "gpu")
            self.assertEqual((cpu.runs, gpu.runs), (4, 3) if slow_gpu else (1, 6))

    def test_broken_gpu_falls_back(self):
        for gpu in (Fake(0, fail=True), Fake(0, value=float("nan"))):
            device.verdicts.clear()
            cpu = Fake(0)
            net = self.net(cpu, gpu)
            self.assertEqual(net.run(None, {})[0][0], 1.0)
            net.run(None, {})
            self.assertEqual((gpu.runs, cpu.runs), (1, 2))

    def test_off(self):
        device.enabled = lambda: False
        cpu, gpu = Fake(0), Fake(0)
        self.net(cpu, gpu).run(None, {})
        self.assertEqual((cpu.runs, gpu.runs), (1, 0))


if __name__ == "__main__":
    unittest.main()
