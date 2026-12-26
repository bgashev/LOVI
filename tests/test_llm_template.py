import os
import struct
import tempfile
import unittest

from lovi.llm import template

TALK = "{%- for m in messages %}{{ m.content }}{%- endfor %}{%- if add_generation_prompt %}\n    {{- '<|im_start|>assistant\\n<think>\\n' }}\n{%- endif %}"


def gguf(path, talk):
    word = lambda text: struct.pack("<Q", len(text.encode())) + text.encode()
    with open(path, "wb") as file:
        file.write(struct.pack("<4sIQQ", b"GGUF", 3, 0, 4))
        file.write(word("general.name") + struct.pack("<I", 8) + word("Qolda"))
        file.write(word("tokens") + struct.pack("<IIQ", 9, 8, 2) + word("а") + word("б"))
        file.write(word("scores") + struct.pack("<IIQ", 9, 6, 2) + struct.pack("<ff", 1, 2))
        file.write(word("tokenizer.chat_template") + struct.pack("<I", 8) + word(talk))
    return path


class Template(unittest.TestCase):
    def setUp(self):
        self.box = tempfile.mkdtemp()
        self.file = os.path.join(self.box, "m.gguf")

    def test_stubborn_model_gets_a_switch(self):
        made = template.fixed(gguf(self.file, TALK), self.box)
        with open(made, encoding="utf-8") as file:
            text = file.read()
        self.assertIn("enable_thinking is false", text)
        try:
            import jinja2
        except ImportError:
            return
        page = jinja2.Template(text)
        said = dict(messages=[{"content": "да"}], add_generation_prompt=True)
        self.assertTrue(page.render(**said, enable_thinking=False).endswith("<think>\n\n</think>\n\n"))
        self.assertTrue(page.render(**said, enable_thinking=True).endswith("<think>\n"))

    def test_others_are_left_alone(self):
        self.assertIsNone(template.fixed(gguf(self.file, TALK + "{# enable_thinking #}"), self.box))
        self.assertIsNone(template.fixed(gguf(self.file, "{{ messages }}"), self.box))
        with open(self.file, "wb") as file:
            file.write(b"GGUF broken")
        self.assertIsNone(template.fixed(self.file, self.box))


if __name__ == "__main__":
    unittest.main()
