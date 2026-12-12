import unittest

from lovi.llm import skills
from lovi.screentext import engine


class Phrases(unittest.TestCase):
    def test_capture_is_asked(self):
        for text in ("/текст", "текст", "считай текст с экрана", "Прочитай, что на экране", "скопируй это с экрана",
                     "распознай текст с экрана.", "текст с экрана"):
            self.assertEqual(skills.understand(text, []), [("screen_text", {})], text)

    def test_other_talk_is_left_alone(self):
        for text in ("как скопировать текст с экрана?", "запиши экран", "сократи текст", "напиши текст про экран"):
            self.assertNotIn(("screen_text", {}), skills.understand(text, []), text)


class Inside(unittest.TestCase):
    def test_wifi_with_escaped_password(self):
        kind, rows, _ = engine.explain(r"WIFI:T:WPA;S:Office;P:pass\;1;;")
        self.assertEqual((kind, dict(rows)["Сеть"], dict(rows)["Пароль"]), ("Wi-Fi", "Office", "pass;1"))

    def test_kinds(self):
        for raw, kind in (("https://lovi.voob.kz", "Ссылка"), ("https://wa.me/77001112233", "WhatsApp"),
                          ("tel:+77001112233", "Телефон"), ("mailto:a@b.kz", "Письмо"),
                          ("geo:52.3,76.9", "Точка на карте"), ("BEGIN:VCARD\nFN:A\nEND:VCARD", "Контакт"),
                          ("привет", "Текст"), ("sms:123", "SMS")):
            self.assertEqual(engine.explain(raw)[0], kind, raw)

    def test_dangerous_links_are_not_openable(self):
        for raw in ("file:///etc/passwd", "javascript:alert(1)", "ms-msdt:/id x"):
            self.assertEqual(engine.explain(raw)[2], "", raw)

    def test_join(self):
        self.assertEqual(engine.join("пере-\nнос и\nстрока\n\nабзац"), "перенос и строка\n\nабзац")


if __name__ == "__main__":
    unittest.main()
