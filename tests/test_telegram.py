import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lovi import telegram  # noqa: E402

PHOTO = ('<a class="tgme_widget_message_photo_wrap 1 2" style="width:800px;background-image:'
         "url('https://cdn4.telesco.pe/file/a.jpg')\" href=\"https://t.me/voobkz/17?single\"></a>")
VIDEO = ('<a class="tgme_widget_message_video_player js-message_video_player" href="#">'
         '<i class="tgme_widget_message_video_thumb" style="background-image:'
         "url('https://cdn4.telesco.pe/file/t.jpg')\"></i><div class=\"x\">"
         '<video src="https://cdn4.telesco.pe/file/v.mp4?token=1&amp;b=2" '
         'class="tgme_widget_message_video js-message_video"></video></div></a>')
TEXT = '<div class="tgme_widget_message_text js-message_text">Привет<br/><b>мир</b></div>'


class Telegram(unittest.TestCase):
    def test_links(self):
        self.assertEqual(telegram.post_of("https://t.me/voobkz/17"), ("voobkz", 17, False))
        self.assertEqual(telegram.post_of("https://t.me/s/voobkz/17?single"),
                         ("voobkz", 17, True))
        for url in ("https://t.me/voobkz", "https://t.me/c/123/4", "https://youtu.be/abc/1"):
            self.assertIsNone(telegram.post_of(url), url)

    def test_album_with_text(self):
        post = ("voobkz", 17, False)
        items, title, lost = telegram.read(PHOTO + VIDEO + TEXT, post)
        self.assertEqual([i["video"] for i in items], [False, True])
        self.assertEqual(items[1]["link"], "https://cdn4.telesco.pe/file/v.mp4?token=1&b=2")
        self.assertEqual(items[1]["thumb"], "https://cdn4.telesco.pe/file/t.jpg")
        self.assertEqual((title, lost), ("Привет мир", 0))
        self.assertEqual(telegram.file_name(post, 2, items[1]), "voobkz_17_2.mp4")

    def test_reasons(self):
        post = ("voobkz", 17, False)
        for page, reason in ((TEXT, telegram.EMPTY),
                             ('<a class="tgme_widget_message_video_player"></a>', telegram.TOO_BIG),
                             ('<div class="tgme_widget_message_error">', telegram.GONE)):
            with self.assertRaises(ValueError) as caught:
                telegram.read(page, post)
            self.assertEqual(str(caught.exception), reason)


if __name__ == "__main__":
    unittest.main()
