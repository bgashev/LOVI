"""Чат: догадка по смыслу, вопрос кнопками, действие вместо болтовни, метки, неизменное начало."""
import os
import sys
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from PySide6.QtWidgets import QApplication

APP = QApplication.instance() or QApplication([])

from lovi import ui
from lovi.llm import engine, page as chat, trust


class Talk(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.window = ui.Window()
        self.addCleanup(self.window.close)
        self.window.open_target("llm")
        self.page = self.window.findChild(chat.LlmPage)
        self.page.new_chat()
        self.song = os.path.join(temp.name, "песня.mp3")
        open(self.song, "wb").write(b"0")
        self.ran = []
        patch = mock.patch.object(self.page, "run_steps",
                                  lambda q, steps, **more: self.ran.append((q, steps, more)))
        patch.start()
        self.addCleanup(patch.stop)

    def say(self, words, files=()):
        self.page.paths = list(files)
        self.page.input.setPlainText(words)
        self.page.send()

    def test_guess_runs_without_model(self):
        self.say("слишком тихо, подними", [self.song])
        self.assertEqual([key for key, _ in self.ran[0][1]], ["sound"])

    def test_two_ways_one_tap(self):
        steps = [("sound", {}), ("clean_voice", {"noise": True})]
        with mock.patch.object(chat.route, "guess", return_value=("ask", steps)):
            self.say("сделай со звуком что-нибудь", [self.song])
        made = self.page.chat["messages"][-1]["media"]
        self.assertEqual((made["tool"], made["files"]), ("which", [self.song]))
        card = next(m.card for m in (self.page.feed.itemAt(i).widget() for i in range(self.page.feed.count()))
                    if getattr(m, "card", None) is not None)
        card.pick("row0", 1)
        self.assertIsNotNone(card.left_at)      # одно касание, без кнопки «Сделать»
        self.assertEqual(card.result(), {"which": "1"})
        message = next(m for m in (self.page.feed.itemAt(i).widget() for i in range(self.page.feed.count()))
                       if getattr(m, "card", None) is card)
        self.page.picked_choice(message, made, {"which": "1"})
        self.assertEqual(self.ran[0][1:], ([("clean_voice", {"noise": True})],
                                           {"asked": False, "using": [self.song]}))

    def test_other_gives_words_back(self):
        with mock.patch.object(chat.route, "guess", return_value=("ask", [("sound", {}), ("trim", {})])):
            self.say("что-то со звуком", [self.song])
        made = self.page.chat["messages"][-1]["media"]
        message = next(m for m in (self.page.feed.itemAt(i).widget() for i in range(self.page.feed.count()))
                       if getattr(m, "card", None) is not None)
        self.page.picked_choice(message, made, {"which": ""})
        self.assertEqual((self.ran, self.page.input.toPlainText()), ([], "что-то со звуком"))

    def test_action_beats_chatter(self):
        self.page.chat["messages"].append({"role": "user", "content": "сожми", "shown": "сожми"})
        self.page.buffer = ["Хорошо, сжимаю!", ""]
        self.page.task = None
        self.page.reply_done(("", 0, [("compress", {})]), "", False)
        self.assertEqual(self.ran[0][1], [("compress", {})])
        self.assertNotIn("Хорошо, сжимаю!", [m["content"] for m in self.page.chat["messages"]])

    def ask_model(self, *questions, slow=False):
        """Что уходит модели на каждый вопрос: [(история, действия)]."""
        page, sent = self.page, []

        class Server:
            alive, model, ctx, calls, reading = True, "m", 32768, [], None

            def await_warm(self, *_): pass
            def start(self, *_, **__): pass
            def chat(self, history, think, emit, cancelled, tools=None, **_):
                sent.append((history, [t["function"]["name"] for t in tools or []]))
                return "", 0
        Server.slow = slow
        with mock.patch.object(page, "server", Server()), mock.patch.object(page.models, "path", return_value="m"), \
                mock.patch.object(page, "model", "qwen35-9b"), \
                mock.patch.object(page.reply, "start", lambda job: job(lambda *_: None, lambda: False)):
            for question, files in questions:
                self.say(question, files)
                page.chat["messages"].append({"role": "assistant", "content": "ответ"})
        return sent

    def test_beginning_never_changes(self):
        sent = self.ask_model(("придумай название песне", [self.song]), ("а что скажешь про припев", []),
                              ("как убрать фон с фото?", []))
        self.assertEqual(len(sent), 3)
        self.assertEqual(len({history[0]["content"] for history, _ in sent}), 1)
        self.assertEqual(len({tuple(names) for _, names in sent}), 1)       # раз выданы — остаются
        self.assertGreater(len(sent[0][1]), 40)
        self.assertEqual(sent[2][0][1]["content"].split("\n")[-1].strip()[:5],
                         sent[1][0][1]["content"].split("\n")[-1].strip()[:5])
        self.assertTrue(sent[2][0][-1]["content"].endswith("как убрать фон с фото?"))

    def test_slow_computer_gets_fitting_actions(self):
        (_, names), = self.ask_model(("что посоветуешь сделать с громкостью", [self.song]), slow=True)
        self.assertIn("sound", names)
        self.assertLessEqual(len(names), 8)

    def test_no_draft_model(self):
        """Черновая модель на процессоре замедляет: в запуске её быть не должно."""
        source = open(engine.__file__, encoding="utf-8").read()
        for flag in ("--model-draft", '"-md"', "--spec-type", "--draft"):
            self.assertNotIn(flag, source)


class Trust(unittest.TestCase):
    def test_only_when_there_is_something_to_say(self):
        self.assertIsNone(trust.of([("trim", {}), ("convert", {})]))
        self.assertIsNone(trust.of([("upscale", {"model": "natural"})]))
        self.assertEqual(trust.of([("upscale", {"model": "redraw"})])[0], "Придумано")
        self.assertEqual(trust.of([("piano_notes", {})])[0], "Примерно")
        self.assertEqual(trust.of([("transcribe", {}), ("erase_object", {})])[0], "Придумано")

    def test_badge_on_ready_card(self):
        from lovi.llm.plaque import Plaque
        made = {"kind": "tool", "title": "Увеличиваю", "key": "upscale", "state": "run", "files": [], "notes": [],
                "trust": trust.of([("upscale", {"model": "redraw"})])}
        card = Plaque(made)
        self.assertEqual(card.findChildren(trust.Badge), [])
        card.show_made(dict(made, state="done"))
        self.assertEqual(len(card.findChildren(trust.Badge)), 1)


if __name__ == "__main__":
    unittest.main()
