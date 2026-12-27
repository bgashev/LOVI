def test_key_prior_prefers_diatonic_chords():
    import numpy as np
    from lovi.analysis import harmony
    n = len(harmony.CHORDS)
    table = harmony.key_prior([0, None], n)          # до мажор, потом без тональности
    c_major = harmony.CHORDS.index((0, "", harmony.KINDS[0][1]))
    c_sharp = harmony.CHORDS.index((1, "", harmony.KINDS[0][1]))
    assert table[0, c_major] > table[0, c_sharp]
    assert not table[1].any() and table.shape == (2, n + 1)


def test_bass_root_rewards_sounding_root():
    import numpy as np
    from lovi.analysis import harmony
    bass = np.zeros((1, 12))
    bass[0, 7] = 1
    n = len(harmony.CHORDS)
    table = harmony.bass_root(bass, n)
    g = next(i for i, c in enumerate(harmony.CHORDS) if c[0] == 7)
    f = next(i for i, c in enumerate(harmony.CHORDS) if c[0] == 5)
    assert table[0, g] > table[0, f] == 0
