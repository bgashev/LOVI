import io
import json
import os
import tempfile
import unittest

import numpy as np

from lovi.llm import call, media


class Call(unittest.TestCase):
    def test_sentences_from_stream(self):
        self.assertEqual(call.take("Привет! Всё **готово**. А ещ"), (["Привет!", "Всё готово."], "А ещ"))

    def test_voice_serves_many_phrases(self):
        class Voice:
            def generate(self, text, sid=0, speed=1.0):
                class Made:
                    samples, sample_rate = np.zeros(800), 8000
                return Made()
        loads = []
        folder = tempfile.mkdtemp()
        jobs = "".join(json.dumps({"text": "Да.", "output": os.path.join(folder, f"{i}.wav"),
                                   "speed": 1}) + "\n" for i in range(2))
        media.speak_serve(folder, io.BytesIO(jobs.encode()),
                          load=lambda f: loads.append(f) or Voice())
        self.assertEqual(len(loads), 1)
        self.assertTrue(os.path.getsize(os.path.join(folder, "1.wav")) > 44)
