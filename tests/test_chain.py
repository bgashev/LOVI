import unittest

from lovi.llm import skills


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
