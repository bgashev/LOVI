"""Ответ чужого ИИ: разрезанный на части файл склеивается, задание требует один блок."""
import unittest

from lovi.pet import tell
from lovi.widget import ask
from lovi.widget.shop import Shop, assemble

SPLIT = """Вот ваш виджет!
```html
<!DOCTYPE html><html><head><link rel="stylesheet" href="style.css"></head><body><div class="a">1</div><script src="app.js"></script></body></html>
```
```css
.a{color:red}
.b{color:blue}.c{display:none}.d{display:none}.e{display:none}.f{display:none}.g{display:none}.h{display:none}.i{display:none}
```
```js
console.log(1)
```"""


class Answer(unittest.TestCase):
    def test_split_file_is_glued(self):
        code = Shop.tidy(SPLIT)
        self.assertTrue(code.startswith("<!DOCTYPE") and code.endswith("</html>"))
        self.assertIn("<style>\n.a{color:red}", code)
        self.assertIn("<script>\nconsole.log(1)", code)
        self.assertNotIn("style.css", code)
        self.assertNotIn("app.js", code)

    def test_one_block_stays(self):
        page = "<!DOCTYPE html><html><body>x</body></html>"
        self.assertEqual(Shop.tidy(f"Готово:\n```html\n{page}\n```"), page)
        self.assertEqual(assemble([]), "")

    def test_tasks_ask_for_one_block(self):
        for text in (ask.words("часы", "S"), tell.rules("кот")):
            self.assertIn("OUTPUT CONTRACT", text)
            self.assertIn("Do not generate", text)
        self.assertTrue(ask.ours(ask.words("часы", "S")))
        self.assertTrue(tell.ours(tell.rules("кот")))


if __name__ == "__main__":
    unittest.main()
