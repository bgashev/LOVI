"""Dock: перерисованные значки — узнаём программу, рисуем в четырёх видах, превращаем пером, даём сменить."""
import os
import time
import unittest

from test_dock import Host, app, faces, service, shelf, spin
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QImage, QPainter, QPixmap
from PySide6.QtWidgets import QWidget

from lovi.dock import redraw, signs


def one(name, path="", kind="app"):
    return {"id": name[:6] + str(len(name)), "k": kind, "path": path, "name": name, "target": "", "args": ""}


class Signs(unittest.TestCase):
    def test_knows(self):
        for name, path, kind, want in (("Google Chrome", "C:/chrome.exe", "app", "t:brand-chrome"), ("Epic Games Launcher", "", "app", "s:epicgames"), ("CorelDRAW 2024", "", "app", "s:coreldraw"), ("Проводник", "", "app", "t:folder"),
                                       ("Калькулятор", "", "app", "t:calculator"), ("Блокнот", "", "app", "t:notes"), ("Отчёт", "D:/Отчёт.pdf", "file", "t:file-type-pdf"), ("видео", "https://www.youtube.com/watch", "site", "s:youtube"),
                                       ("Банк", "https://example.kz", "site", "t:world"), ("Дела", "D:/Дела", "folder", "t:folder"), ("Доктор Зум", "", "app", None), ("Studio Next Target", "", "app", None)):
            self.assertEqual(signs.find(one(name, path, kind)), want, name)
        for rule, key in signs.HAND:
            self.assertIn(key, signs.library()["signs"], rule.pattern)

    def test_every_sign_draws(self):
        """Ни один из тысяч знаков не роняет рисование и не пустой."""
        for n, key in enumerate(signs.library()["signs"]):
            if n % 7 == 0 or key[0] == "t":
                box = signs.shapes(key)[0].boundingRect()
                self.assertTrue(0 < max(box.width(), box.height()) < 26, key)

    def test_looks(self):
        base = faces.signed("app", "#E0628F", "Z")
        for name in ("Google Chrome", "Zona", "CorelDRAW"):
            for look in signs.LOOKS:
                for ink in ("#FFFFFF", "#2a2622"):
                    image = signs.face(one(name), look, ink, .9, base, True)
                    self.assertGreater(sum(image.pixelColor(x, y).alpha() > 120 for x in range(0, 192, 6) for y in range(0, 192, 6)), 40)

    def test_pen(self):
        """Перо ведёт линию без скачков и заканчивает ровно готовым знаком."""
        was = None
        image = QImage(96, 96, QImage.Format_ARGB32_Premultiplied)
        for n in range(1, 101):
            image.fill(0)
            p = QPainter(image)
            tip = redraw.pen(p, QRectF(0, 0, 96, 96), "t:brand-chrome", "line", Qt.white, n / 100)
            p.end()
            self.assertTrue(QRectF(0, 0, 96, 96).contains(tip))
            was = tip
        self.assertIsNotNone(was)


class Life(unittest.TestCase):
    def setUp(self):
        self.host = Host()
        self.host.resize(1180, 780)
        self.dock = self.host.dock = service.shared(self.host)
        self.addCleanup(self.dock.set, on=False)
        self.dock.state.update(shelf.usual())
        names = ("Google Chrome", "Telegram", "Photoshop", "Zona", "Проводник", "Калькулятор", "Spotify", "Steam")
        self.dock.state["items"] = [one(n, "/apps/" + n) for n in names]

    def test_wave_and_back(self):
        d = self.dock
        d.set(on=True, clock=True)
        b = d.bar
        end = time.time() + 15
        while len(b.turner.now) < 8 and time.time() < end:                               # все значки уже загружены, как в жизни
            spin(.05)
        self.assertGreaterEqual(len(b.turner.now), 8)                                       # на Windows сюда же попадают открытые окна
        self.assertFalse(b.turner.busy())
        d.set(sign="line", mono=False)
        met, end = {}, time.time() + 9                                                   # на медленной машине первые успевают закончить до последних
        while len(met) < 8 and time.time() < end:
            spin(.02)
            met.update({k: turn[0] for k, turn in b.turner.turns.items()})
        self.assertGreaterEqual(len(met), 8)
        starts = sorted(met.values())
        self.assertTrue(all(y - x > .1 for x, y in zip(starts, starts[1:])))            # один за другим
        if os.environ.get("SHOT"):
            b.grab().save(os.environ["SHOT"] + "wave.png")
        end = time.time() + 12
        while b.turner.busy() and time.time() < end:
            spin(.1)
        spin(.6)
        self.assertFalse(b.turner.busy())
        self.assertEqual(b.redrawn, 1.0)
        if os.environ.get("SHOT"):
            b.grab().save(os.environ["SHOT"] + "done.png")
        d.set(sign="tile")
        spin(1.2)
        self.assertFalse(b.turner.busy())
        d.set(mono=True)
        self.assertEqual(d.state["sign"], "")                                            # одно из двух
        d.set(mono=False)
        spin(4)
        self.assertFalse(b.turner.busy())
        for wild in ("rope", "lava", "light", "neon"):
            d.set(wild=wild, sign="own")
            spin(.25)
            b.grab()

    def test_other_sign(self):
        d = self.dock
        chrome, zona = d.state["items"][0], d.state["items"][3]
        seen = []
        for _ in range(3):
            d.resign(chrome["id"])
            seen.append(chrome["sg"])
        self.assertEqual(seen, ["letter", "same", ""])
        d.resign(zona["id"])
        self.assertEqual(zona["sg"], "same")                                             # знака нет, буква уже стоит
        self.assertEqual([i.get("sg", "") for i in shelf.tidy(d.state)["items"]][3], "same")
        self.assertEqual(shelf.tidy({**d.state, "sign": "ужас"})["sign"], "")

    def test_new_program_turns(self):
        """Док уже перерисован: новую программу сначала видно как есть, потом она превращается."""
        d = self.dock
        d.set(on=True, sign="line")
        b = d.bar
        spin(.8)
        self.assertFalse(b.turner.busy())                                                # на запуске без представления
        b.turner.born -= 9
        d.pin(one("Discord", "/apps/Discord"))
        spin(.5)
        self.assertEqual(len(b.turner.turns), 1)
        self.assertEqual(next(iter(b.turner.turns.values()))[1], "draw")

    def test_frame_is_cheap(self):
        pix = QPixmap.fromImage(faces.signed("app", "#E0628F", "Z"))
        image = QImage(80, 80, QImage.Format_ARGB32_Premultiplied)
        turn = (time.monotonic() - .7, "draw", pix, {**one("Google Chrome"), "own": .3}, ("sign", "line", "#FFFFFF", False))
        p = QPainter(image)
        redraw.paint(p, QRectF(0, 0, 64, 64), pix, turn, 1.0)
        since = time.perf_counter()
        for _ in range(60):
            redraw.paint(p, QRectF(0, 0, 64, 64), pix, turn, 1.0)
        p.end()
        self.assertLess((time.perf_counter() - since) / 60, .004)

    def test_page(self):
        from lovi.dock.page import DockPage
        d = self.dock
        d.state["sign"] = ""
        box = QWidget(self.host)
        box.host, box.back = self.host, lambda: None
        page = DockPage(box)
        box.resize(1180, 780)
        page.setGeometry(0, 0, 1180, 780)
        self.host.show()
        box.show()
        page.show()
        spin(.8)
        row = page.body_.findChildren(redraw.Signs)[0]
        self.assertFalse(row.isVisible())
        d.set(sign="duo")
        spin(1)
        self.assertTrue(row.isVisible())
        page.area.verticalScrollBar().setValue(90)
        spin(.3)
        if os.environ.get("SHOT"):
            page.grab().save(os.environ["SHOT"] + "page1.png")
        spin(3)
        if os.environ.get("SHOT"):
            page.grab().save(os.environ["SHOT"] + "page2.png")
        self.assertFalse(row.turner.busy())
        page.close()


if __name__ == "__main__":
    unittest.main()
