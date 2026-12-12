import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from lovi.llm import skills  # noqa: E402

APP = QApplication.instance() or QApplication([])


class Tidy(unittest.TestCase):
    def test_download_goes_first_and_pack_last(self):
        steps = [("pack", {}), ("compress", {}), ("download", {"url": "u", "what": "audio"})]
        out, notes = skills.tidy(steps, [])
        self.assertEqual([k for k, _ in out], ["download", "compress", "pack"])
        self.assertTrue(notes)

    def test_repeats_are_dropped(self):
        out, _ = skills.tidy([("compress", {}), ("compress", {})], ["/a.mp3"])
        self.assertEqual(len(out), 1)

    def test_step_without_input_is_removed(self):
        steps = [("download", {"url": "u", "what": "audio"}), ("pdf_join", {})]
        out, notes = skills.tidy(steps, [])
        self.assertEqual([k for k, _ in out], ["download"])
        self.assertIn("нечего принять", notes[0])

    def test_pdf_chain_through_convert_is_kept(self):
        steps = [("convert", {"format": "PDF"}), ("pdf_rotate", {"degrees": 90})]
        out, _ = skills.tidy(steps, ["/a.png"])
        self.assertEqual(len(out), 2)

    def test_limit(self):
        steps = [("compress", {"strength": str(i)}) for i in range(9)]
        out, notes = skills.tidy(steps, ["/a.mp3"])
        self.assertEqual(len(out), skills.MAX_STEPS)
        self.assertTrue(notes)

    def test_link_to_mp3_to_analysis(self):
        steps = [("download", {"url": "u", "what": "audio"}), ("compress", {}), ("convert", {"format": "MP3"}),
                 ("analyze_audio", {})]
        out, _ = skills.tidy(steps, [])
        self.assertEqual(len(out), 4)


if __name__ == "__main__":
    unittest.main()


class PlanCard(unittest.TestCase):
    def test_plan_card_then_run_without_unticked(self):
        import os
        import tempfile
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from lovi import ui
        from lovi.llm.page import LlmPage
        w = ui.Window()
        w.open_target("llm")
        page = w.findChild(LlmPage)
        ran = []
        orig = page.run_steps
        page.run_steps = lambda q, steps, **kw: ran.append(([k for k, _ in steps], kw.get("planned"))) \
            if kw.get("planned") else orig(q, steps, **kw)
        with tempfile.TemporaryDirectory() as folder:
            song = os.path.join(folder, "s.mp3")
            open(song, "wb").write(b"0")
            page.paths = [song]
            page.run_steps("сожми и обрежь", [("compress", {}), ("trim", {"start": 1, "end": 5})])
            last = page.chat["messages"][-1]["media"]
            self.assertEqual((last["kind"], last["ask"], last["tool"]), ("ask", "form", "plan"))
            self.assertEqual(len(last["form"]["rows"][0]["options"]), 2)
            message = next(page.feed.itemAt(i).widget() for i in range(page.feed.count())
                           if getattr(page.feed.itemAt(i).widget(), "card", None) is not None)
            page.picked_choice(message, last, {"steps": ["1"]})
        self.assertEqual(ran, [(["trim"], True)])
        w.close()
