import os
import tempfile
import unittest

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


if __name__ == "__main__":
    unittest.main()
