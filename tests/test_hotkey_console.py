"""Шаг «Команда»: вывод уходит дальше, ошибка видна словами, фоновая не держит сценарий, чужой текст командой не станет."""
import os
import sys
import time
import types
import unittest

from lovi.hotkey import steps, system


def ctx(text="", files=()):
    return types.SimpleNamespace(text=text, files=list(files))


@unittest.skipIf(sys.platform == "win32", "строки команд написаны для sh")
class Console(unittest.TestCase):
    def test_output_becomes_text(self):
        c = ctx("привет; rm -rf /")
        steps.command(c, {"line": 'printf "%s!" "$LOVI_TEXT"'})
        self.assertEqual(c.text, "привет; rm -rf /!")

    def test_error_in_words(self):
        with self.assertRaisesRegex(system.Trouble, "нет такого"):
            steps.command(ctx(), {"line": "echo нет такого >&2; exit 3"})

    def test_leaves_it_alone(self):
        note = os.path.expanduser("~/lovi-console-test")
        t = time.time()
        steps.command(ctx(), {"line": f"sleep 1; touch {note}", "how": "leave"})
        self.assertLess(time.time() - t, .8)
        time.sleep(1.6)
        self.assertTrue(os.path.exists(note))
        os.remove(note)

    def test_time_is_up(self):
        t = time.time()
        with self.assertRaisesRegex(system.Trouble, "вовремя"):
            system.console("sleep 30", "powershell", "/", {}, .4)
        self.assertLess(time.time() - t, 5)

    def test_old_russian_letters(self):
        self.assertEqual(system.spoken("готово".encode("cp866")), "готово")


if __name__ == "__main__":
    unittest.main()
