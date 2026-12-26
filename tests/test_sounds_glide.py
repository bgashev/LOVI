"""Звучание нот и прокрутка с весом."""
import os
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import numpy as np
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QImage, QWheelEvent
from PySide6.QtWidgets import QApplication, QWidget

app = QApplication.instance() or QApplication([])
from lovi import glidescroll
from lovi.analysis.score import piano
from lovi.notation import sound, soundlook


class Sounding(unittest.TestCase):
    def test_clean(self):
        self.assertEqual(soundlook.clean("church")["space"], "church")            # старая настройка переезжает
        self.assertEqual(soundlook.clean({"space": "луна", "echo": 9000, "bright": "х", "wide": True, "knock": 7}), {**soundlook.USUAL, "echo": 200})
        self.assertEqual(soundlook.clean(None), {**piano.PLAIN, "echo": 120, "wide": 160})
        for _, _, look in soundlook.SETS:
            self.assertEqual(soundlook.clean({**soundlook.USUAL, **look}), {**soundlook.USUAL, **look})

    def test_live(self):
        """Ползунки меняют звук, а не рвут его: куски подряд дают то же, что целиком."""
        rng = np.random.default_rng(1)
        audio = rng.normal(0, .1, (2, 8192)).astype(np.float32)
        look = {**piano.PLAIN, "bright": 80, "wide": 40}
        whole, parts = piano.Polish(look)(audio), piano.Polish(look)
        self.assertTrue(np.allclose(whole, np.concatenate([parts(audio[:, a:a + 1000]) for a in range(0, 8192, 1000)], axis=1), atol=1e-5))
        self.assertTrue(np.allclose(piano.Polish()(audio), audio))
        power = lambda x: np.abs(np.fft.rfft(x[0]))[2000:].mean()
        self.assertGreater(power(whole), 1.3 * power(piano.Polish({**look, "bright": -80})(audio)))
        self.assertLess(np.std(whole[0] - whole[1]), .7 * np.std(audio[0] - audio[1]) * 1.5)
        loud = [np.abs(piano.answer("hall", False, {**piano.PLAIN, "echo": e})).sum() for e in (0, 100, 200)]
        self.assertEqual(loud[0], 0)
        self.assertAlmostEqual(loud[2] / loud[1], 2, places=2)

    def test_switch_while_playing(self):
        one = sound.Piano()
        try:
            started = time.perf_counter()
            one.set_space("hall", True)
            self.assertLess(time.perf_counter() - started, .05)                   # зал строится в стороне
            self.assertEqual(len(one.mix(700)), 700 * 4)
            one.hall = sound.Hall("hall", False, one.look)
            one.set_look({**piano.PLAIN, "space": "arena", "bright": -40})
            self.assertEqual((one.space, one.polish.look["bright"]), ("arena", -40))
            self.assertEqual(len(one.mix(700)), 700 * 4)
        finally:
            one.shutdown()

    def test_panel(self):
        host = QWidget()
        host.resize(900, 800)
        panel, got = soundlook.Sounds(host), []
        panel.changed.connect(got.append)
        host.show()
        panel.show_at(880, 60, None, 800)
        self.assertTrue(host.rect().contains(panel.geometry()))
        boxes = panel.boxes()
        self.assertFalse(any(a.intersects(b) for k, a in boxes.items() for n, b in boxes.items() if k < n))
        panel.held = "bright"
        panel.pull(boxes["line.bright"].right())
        self.assertEqual(panel.look["bright"], 100)
        panel.pull(boxes["line.bright"].center().x() + 2)
        self.assertEqual(panel.look["bright"], 0)                                 # защёлка у обычного значения
        self.assertIn("сторонам", panel.tip_at(QPoint(30, int(boxes["line.wide"].center().y())))[0])
        image = QImage(panel.size(), QImage.Format_ARGB32)
        for key in piano.ROOMS:
            panel.look["space"] = key
            panel.render(image)


class Glide(unittest.TestCase):
    def test_leaps_far_without_flying_over(self):
        """С конца в начало: страницы по дороге не рисуются, прежний вид тает поверх нового."""
        area, page, was = glidescroll.GlideScroll(), QWidget(), glidescroll.reduced_motion
        glidescroll.reduced_motion = lambda: False
        self.addCleanup(setattr, glidescroll, "reduced_motion", was)
        page.setFixedSize(300, 9000)
        area.setWidget(page)
        area.resize(320, 700)
        area.show()
        bar = area.verticalScrollBar()
        bar.setValue(bar.maximum())
        area.leap(0)
        self.assertLess(bar.value(), 700)
        self.assertEqual(len(area.viewport().findChildren(glidescroll.Veil)), 1)
        for _ in range(200):
            area.step(.016)
        self.assertEqual(bar.value(), 0)

    def test_rolls_on_and_stops_softly(self):
        area, page, was = glidescroll.GlideScroll(), QWidget(), glidescroll.reduced_motion
        glidescroll.reduced_motion = lambda: False
        self.addCleanup(setattr, glidescroll, "reduced_motion", was)
        page.setFixedSize(300, 9000)
        area.setWidget(page)
        area.resize(320, 700)
        area.show()
        app.processEvents()
        area.wheelEvent(QWheelEvent(QPointF(9, 9), QPointF(9, 9), QPoint(), QPoint(0, -120), Qt.NoButton, Qt.NoModifier, Qt.ScrollUpdate, False))
        spots = [area.spot]
        area.clock.stop()
        for _ in range(200):
            area.then = time.perf_counter()
            area.step(1 / 100)
            spots.append(area.spot)
        speed = np.diff(spots) * 100
        self.assertAlmostEqual(spots[-1], area.target)
        self.assertLess(speed[0], .35 * speed.max())                               # трогается без рывка
        self.assertLess(np.abs(np.diff(speed)).max(), .25 * speed.max())            # и не встаёт колом
        self.assertGreater((speed > 5).sum(), 45)                                  # докатывается полсекунды
        self.assertGreaterEqual(speed.min(), 0)
        area.go(10 ** 6)
        self.assertEqual(area.target, area.verticalScrollBar().maximum())
        area.close()


if __name__ == "__main__":
    unittest.main()
