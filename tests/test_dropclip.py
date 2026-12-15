"""LOVI Drop: ссылки и текст едут маленькими файлами, у получателя — карточка в углу."""
import os

import pytest
from PySide6.QtCore import QMimeData, QUrl
from PySide6.QtWidgets import QApplication, QWidget

from lovi import dropcards, dropclip


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_link_becomes_shortcut():
    path = dropclip.from_text("https://www.youtube.com/watch?v=abc")[0]
    assert os.path.basename(path) == "Ссылка · youtube.com.url"
    assert dropclip.kind_of(path) == "link"
    assert dropclip.title(path) == "youtube.com"
    assert dropclip.read_link(path) == "https://www.youtube.com/watch?v=abc"
    assert dropclip.from_text("https://www.youtube.com/watch?v=abc")[0] == path  # тот же файл


def test_text_and_plain_note():
    text = "Купить молоко\nи хлеб"
    path = dropclip.from_text(text)[0]
    assert dropclip.kind_of(path) == "text"
    assert dropclip.title(path) == "Купить молоко и хлеб"
    assert dropclip.read_text(path) == text
    note = dropclip.from_text(text, plain=True)[0]
    assert os.path.basename(note) == "Заметка.txt"
    assert dropclip.kind_of(note) == "file"
    assert dropclip.from_text("   \n ") == []


def test_only_web_links_open(tmp_path):
    bad = tmp_path / "Ссылка · x.url"
    bad.write_text("[InternetShortcut]\nURL=file:///C:/Windows/system32/calc.exe\n")
    assert dropclip.read_link(str(bad)) == ""
    assert not dropclip.is_link("javascript:alert(1)")
    assert not dropclip.is_link("https://a.b/c d")


def test_from_mime(app, tmp_path):
    file = tmp_path / "a.txt"
    file.write_text("x")
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(str(file))])
    assert dropclip.from_mime(data) == [str(file)]
    assert dropclip.offer_of(data) is None
    data = QMimeData()
    data.setUrls([QUrl("https://github.com/bgashev")])
    assert dropclip.kind_of(dropclip.from_mime(data)[0]) == "link"
    assert dropclip.offer_of(data) == ("link", "https://github.com/bgashev")
    data = QMimeData()
    data.setText("просто текст")
    assert dropclip.kind_of(dropclip.from_mime(data)[0]) == "text"
    assert dropclip.offer_of(data) == ("text", "просто текст")


def test_arrived_card_kinds(app, tmp_path):
    host = QWidget()
    host.resize(900, 600)
    host.show()
    pic = tmp_path / "фото.jpg"
    pic.write_bytes(b"1" * 2048)
    link = dropclip.from_text("https://lovi.studio/drop")[0]
    text = dropclip.from_text("строка один\nстрока два")[0]
    seen = {}
    for name, paths in (("file", [str(pic)]), ("many", [str(pic), link]), ("link", [link]),
                        ("text", [text])):
        card = dropcards.Arrived(host, paths, "Ноутбук")
        assert card.kind == name
        assert card.actions[-1][3], "главная кнопка с подписью"
        seen[name] = card
    seen["text"].act("copy")
    assert QApplication.clipboard().text() == "строка один\nстрока два"
    seen["link"].act("copy")
    assert QApplication.clipboard().text() == "https://lovi.studio/drop"
    for card in seen.values():
        card.grab()   # рисуется без ошибок
        card.dismiss()
    host.close()


def test_paste_sheet_adds(app):
    host = QWidget()
    host.resize(900, 600)
    sheet = dropcards.PasteSheet(host)
    got = []
    sheet.added.connect(got.extend)
    sheet.open("заметка на завтра")
    sheet.mode.index = 1
    sheet.act("add")
    assert [os.path.basename(p) for p in got] == ["Заметка.txt"]
