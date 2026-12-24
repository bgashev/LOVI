import os
import tempfile
import unittest
from unittest import mock

import numpy

from lovi import toolwork, voice


class Voice(unittest.TestCase):
    def noise(self, length):
        return numpy.random.default_rng(1).random((2, length), numpy.float32) - .5

    def test_spectrum_goes_back_to_sound(self):
        piece = self.noise(voice.CHUNK)
        back = voice.istft(voice.stft(piece), voice.CHUNK)
        self.assertEqual(voice.stft(piece).shape, (2, voice.FFT // 2 + 1, voice.FRAMES))
        self.assertLess(float(numpy.abs(back - piece).max()), 1e-3)

    def test_pieces_are_stitched_without_seams(self):
        for length in (100, voice.CHUNK, voice.STEP * 3 + 17, voice.RATE * 20):
            mix, seen = self.noise(length), []
            out = voice.separate(mix, lambda piece: piece.copy(), seen.append)
            self.assertEqual(out.shape, mix.shape)
            self.assertLess(float(numpy.abs(out - mix).max()), 1e-5, length)
            self.assertAlmostEqual(seen[-1], 1.0)

    def test_chunk_edges_never_reach_the_result(self):
        def net(piece):  # портим края куска: в итог они попасть не должны
            out = piece.copy()
            out[:, :voice.TRIM] = out[:, -voice.TRIM:] = 9
            return out

        mix = self.noise(voice.STEP * 2)
        self.assertLess(float(numpy.abs(voice.separate(mix, net) - mix).max()), 1e-5)

    def test_cancel_stops(self):
        with self.assertRaises(toolwork.Cancelled):
            voice.separate(self.noise(1000), lambda p: p, cancelled=lambda: True)

    def test_two_files_that_sum_to_the_original(self):
        folder = tempfile.mkdtemp()
        source = os.path.join(folder, "song.wav")
        mix = self.noise(voice.RATE * 2) * .5
        voice.write_audio(mix, source, "wav")
        made = voice.split(source, folder, "wav", net=lambda piece: piece * .75)
        self.assertEqual([os.path.basename(p) for p in made],
                         ["song (минус).wav", "song (голос).wav"])
        total = voice.read_audio(made[0]) + voice.read_audio(made[1])
        self.assertLess(float(numpy.abs(total - voice.read_audio(source)).max()), 2e-4)
        again = voice.split(source, folder, "wav", net=lambda piece: piece)
        self.assertEqual(os.path.basename(again[0]), "song (минус) 2.wav")

    def test_studio_finds_voice_and_leaves_the_rest(self):
        folder = tempfile.mkdtemp()
        source = os.path.join(folder, "song.wav")
        voice.write_audio(self.noise(voice.RATE * 21) * .5, source, "wav")
        seen = []
        made = voice.split(source, folder, "wav", lambda v, c: seen.append(v), studio=True,
                           second=lambda piece: piece * .4)
        mix, music, sung = (voice.read_audio(p) for p in (source, *made))
        self.assertLess(float(numpy.abs(sung - mix * .4).max()), 2e-4)     # швов между кусками нет
        self.assertLess(float(numpy.abs(music - mix * .6).max()), 2e-4)
        self.assertEqual(seen, sorted(seen))
        for twice in (False, True):
            for seconds in (.3, 8, 17):
                piece = self.noise(int(voice.RATE * seconds))
                back = voice.separate_best(piece, lambda part: part, twice=twice)
                self.assertLess(float(numpy.abs(back - piece).max()), 1e-5)

    def test_studio_needs_its_own_network(self):
        with mock.patch.object(voice.toolwork, "fetched", lambda *_: False):
            self.assertEqual([item[1] for item in voice.needed(True)], [voice.BEST])

    def test_studio_spectrum_goes_back_to_sound(self):
        class Echo:
            def get_inputs(self):
                return [type("Port", (), {"name": "x"})]

            def run(self, _, feed):
                assert feed["x"].shape == (1, 4, 1025, 801)
                return [feed["x"]]
        piece = self.noise(voice.BEST_CHUNK)
        self.assertLess(float(numpy.abs(voice.best_vocal_of(piece, Echo()) - piece).max()), 1e-3)

    def test_no_internet_means_ordinary_network(self):
        asked = []

        def fetch(progress, cancelled, studio=False):
            raise voice.toolwork.Failed("нет сети")
        with mock.patch.object(voice, "ready", lambda studio=False: not studio), \
                mock.patch.object(voice, "fetch", fetch), mock.patch.object(voice, "strong_enough", lambda: True), \
                mock.patch("lovi.heavy.split", lambda *a: asked.append(a[3])), \
                mock.patch("lovi.heavy.outside", lambda: True):
            voice.split("/x/a.mp3", tempfile.mkdtemp(), studio=True)
        self.assertEqual(asked, [False])

    def test_video_card_fails_quietly(self):
        class Card:
            def __init__(self, gpu, bad):
                self.gpu, self.bad = gpu, bad

            def run(self, *_):
                if self.gpu and self.bad == "crash":
                    raise RuntimeError
                return [numpy.full(2, numpy.nan if self.gpu and self.bad == "nan" else 1.0)]
        for bad in ("crash", "nan", ""):
            net = voice.BestNet("x", fresh=lambda gpu: Card(gpu, bad), try_gpu=True)
            self.assertEqual(net.run(None, {})[0][0], 1.0)
            self.assertEqual(net.on_gpu, not bad)


if __name__ == "__main__":
    unittest.main()
