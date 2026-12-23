"""Карточка LOVI AI поясняет, что за файл: только голос, минус или оригинал."""
import os
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from lovi.llm import plaque, roles
from lovi.llm.cards import kit
from test_audioedit import tone

app = QApplication.instance() or QApplication([])


class Roles(unittest.TestCase):
    def test_song_and_its_parts(self):
        made = {}
        song, music, voice = "/x/Песня.mp3", "/x/Песня (минус).mp3", "/x/Песня (голос) 2.mp3"
        roles.mark(made, "download", [song])
        self.assertEqual(roles.of({**made, "files": [song]}), {})            # один файл: и так ясно
        roles.mark(made, "remove_voice", [music, voice])
        found = roles.of({**made, "files": [music, voice, song]})
        self.assertEqual([found[p][1] for p in (music, voice, song)],
                         ["Без голоса · минус", "Только голос", "Оригинал"])
        old = roles.of({"files": [voice, song]})                             # карточка из прежней версии
        self.assertEqual([old[p][1] for p in (voice, song)], ["Только голос", "Оригинал"])

    def test_same_kind_stays_quiet(self):
        made = {}
        roles.mark(made, "download", ["/x/a.mp4", "/x/b.mp4"])
        self.assertEqual(roles.of({**made, "files": ["/x/a.mp4", "/x/b.mp4"]}), {})

    def test_card_says_it_and_player_stays_in_its_row(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            source = tone(folder)
            files = []
            for name in ("Ti ho voluto bene veramente [xXfpqwerty] (минус).wav",
                         "Ti ho voluto bene veramente [xXfpqwerty] (голос).wav",
                         "Ti ho voluto bene veramente [xXfpqwerty].wav"):
                files.append(os.path.join(folder, name))
                with open(source, "rb") as a, open(files[-1], "wb") as b:
                    b.write(a.read())
            made = {"kind": "tool", "key": "download", "title": "x", "state": "done", "files": files, "notes": [],
                    "chain": [{"key": "download", "state": "done"}, {"key": "remove_voice", "state": "done"}]}
            card = plaque.Plaque(made)
            self.addCleanup(card.deleteLater)
            card.show_made(made)
            words = [w.full for w in card.findChildren(kit.Elide)]
            for want in ("Без голоса · минус", "Только голос", "Оригинал", "Голос убран"):
                self.assertIn(want, words)
            card.players[files[0]] = player = plaque.miniplayer.MiniPlayer(files[0], None)
            for _ in range(2):                        # карточка перестраивается, плеер остаётся тем же
                card.show_made(made)
                app.processEvents()
                holder = card.rows.itemAt(0).widget()
                self.assertIsInstance(holder, plaque.Holder)
                self.assertIs(player.parentWidget(), holder)
            card.show()
            app.processEvents()
            if os.environ.get("LOVI_SHOTS"):
                card.grab().save(os.path.join(os.environ["LOVI_SHOTS"], "roles.png"))
            player.player.stop()
            player.player.setSource("")


if __name__ == "__main__":
    unittest.main()
