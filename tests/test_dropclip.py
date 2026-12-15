"""LOVI Drop: ссылки и текст едут маленькими файлами, у получателя — карточка в углу."""
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QMimeData, QUrl
from PySide6.QtWidgets import QApplication, QWidget

from lovi import dropcards, dropclip  # noqa: E402

APP = QApplication.instance() or QApplication([])


class DropClip(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        tmp_path = Path(self.tmp.name)
        self.tmp_path = tmp_path


    def test_link_becomes_shortcut(self):
        path = dropclip.from_text("https://www.youtube.com/watch?v=abc")[0]
        self.assertEqual(os.path.basename(path), "Ссылка · youtube.com.url")
        self.assertEqual(dropclip.kind_of(path), "link")
        self.assertEqual(dropclip.title(path), "youtube.com")
        self.assertEqual(dropclip.read_link(path), "https://www.youtube.com/watch?v=abc")
        self.assertEqual(dropclip.from_text("https://www.youtube.com/watch?v=abc")[0], path)  # тот же файл


    def test_text_and_plain_note(self):
        text = "Купить молоко\nи хлеб"
        path = dropclip.from_text(text)[0]
        self.assertEqual(dropclip.kind_of(path), "text")
        self.assertEqual(dropclip.title(path), "Купить молоко и хлеб")
        self.assertEqual(dropclip.read_text(path), text)
        note = dropclip.from_text(text, plain=True)[0]
        self.assertEqual(os.path.basename(note), "Заметка.txt")
        self.assertEqual(dropclip.kind_of(note), "file")
        self.assertEqual(dropclip.from_text("   \n "), [])


    def test_only_web_links_open(self):
        tmp_path = self.tmp_path
        bad = tmp_path / "Ссылка · x.url"
        bad.write_text("[InternetShortcut]\nURL=file:///C:/Windows/system32/calc.exe\n")
        self.assertEqual(dropclip.read_link(str(bad)), "")
        self.assertFalse(dropclip.is_link("javascript:alert(1)"))
        self.assertFalse(dropclip.is_link("https://a.b/c d"))


    def test_from_mime(self):
        tmp_path = self.tmp_path
        file = tmp_path / "a.txt"
        file.write_text("x")
        data = QMimeData()
        data.setUrls([QUrl.fromLocalFile(str(file))])
        self.assertEqual(dropclip.from_mime(data), [QUrl.fromLocalFile(str(file)).toLocalFile()])  # на Windows Qt даёт путь с «/»
        self.assertIsNone(dropclip.offer_of(data))
        data = QMimeData()
        data.setUrls([QUrl("https://github.com/bgashev")])
        self.assertEqual(dropclip.kind_of(dropclip.from_mime(data)[0]), "link")
        self.assertEqual(dropclip.offer_of(data), ("link", "https://github.com/bgashev"))
        data = QMimeData()
        data.setText("просто текст")
        self.assertEqual(dropclip.kind_of(dropclip.from_mime(data)[0]), "text")
        self.assertEqual(dropclip.offer_of(data), ("text", "просто текст"))


    def test_arrived_card_kinds(self):
        tmp_path = self.tmp_path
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
            self.assertEqual(card.kind, name)
            self.assertTrue(card.actions[-1][3], "главная кнопка с подписью")
            seen[name] = card
        seen["text"].act("copy")
        self.assertEqual(QApplication.clipboard().text(), "строка один\nстрока два")
        seen["link"].act("copy")
        self.assertEqual(QApplication.clipboard().text(), "https://lovi.studio/drop")
        for card in seen.values():
            card.grab()   # рисуется без ошибок
            card.dismiss()
        host.close()


    def test_paste_sheet_adds(self):
        host = QWidget()
        host.resize(900, 600)
        sheet = dropcards.PasteSheet(host)
        got = []
        sheet.added.connect(got.extend)
        sheet.open("заметка на завтра")
        sheet.mode.index = 1
        sheet.act("add")
        self.assertEqual([os.path.basename(p) for p in got], ["Заметка.txt"])


if __name__ == "__main__":
    unittest.main()
