"""Тематические оформления: календарь и отрисовка всех сценок."""
import os
from datetime import date

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from lovi import holidays, snow, ui


def test_calendar(monkeypatch):
    monkeypatch.delenv("LOVI_SEASON", raising=False)
    monkeypatch.delenv("LOVI_HOLIDAY", raising=False)
    monkeypatch.setattr(holidays, "BIRTHDAY", "03.05")
    for day, key in (((2, 14), "love"), ((3, 8), "women"), ((3, 22), "nauryz"), ((4, 12), "space"), ((4, 13), "spring"),
                     ((5, 1), "may"), ((5, 3), "birthday"), ((7, 6), "capital"), ((7, 7), "summer"), ((9, 1), "school"),
                     ((9, 2), "autumn"), ((10, 1), "music"), ((10, 31), "halloween"), ((12, 16), "freedom"), ((1, 10), "")):
        assert holidays.today(date(2027, *day)) == key, day


def test_every_show_paints(tmp_path, monkeypatch):
    monkeypatch.setenv("LOVI_DATA", str(tmp_path / "data"))
    monkeypatch.delenv("LOVI_SEASON", raising=False)
    app = QApplication.instance() or QApplication([])
    window = ui.Window()
    window.show()
    window.open_start()
    window.skip_intro()
    window.set_section(ui.TOOLS)
    box = window.tools
    QTest.qWait(1500)
    box.back(smooth=False)          # на витрину инструментов
    QTest.qWait(900)
    for key in holidays.THEMES:
        monkeypatch.setattr(holidays, "TRY", key)
        snow.switch(True)
        QTest.qWait(250)
        assert box.snow.holiday and box.snow.holiday.key == key, (box.page and box.page.key, box.picking, box.frost.showing())
        show = box.snow.holiday
        for spot in (QPoint(40, box.height() - 20), QPoint(box.width() // 2, box.height() - 100)):
            show.press(spot.x(), spot.y())
        QTest.qWait(150)
        if os.environ.get("SHOTS"):
            window.grab().save(f"{os.environ['SHOTS']}/h_{key}.png")
    window.try_holiday("women")
    from lovi.llm import greeting
    titles = window.findChildren(greeting.Greeting)
    assert all(title.said == "С 8 Марта" for title in titles)
    window.try_holiday("")
    assert all(title.said != "С 8 Марта" for title in titles) or holidays.today() == "women"
    QTest.qWait(200)
    assert not box.snow.holiday or holidays.today()
    QTest.mouseClick(box, Qt.LeftButton, pos=QPoint(5, 5))
