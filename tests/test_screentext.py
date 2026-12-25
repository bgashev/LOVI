import unittest

from lovi.llm import skills
from lovi.screentext import engine


class Gone(unittest.TestCase):
    def test_tool_is_removed(self):
        """Инструмента «Текст с экрана» больше нет ни на витрине, ни в чате, ни в сценариях."""
        from lovi import toolbox
        from lovi.hotkey import ready, steps as nodes
        self.assertNotIn("screentext", [t[0] for t in toolbox.TOOLS])
        self.assertNotIn("screen_text", skills.SKILLS)
        self.assertNotIn("screen", nodes.STEPS)
        self.assertFalse([1 for r in ready.READY for st in r[6] if st["do"] not in nodes.STEPS])
        self.assertNotIn(("screen_text", {}), skills.understand("считай текст с экрана", []))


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
