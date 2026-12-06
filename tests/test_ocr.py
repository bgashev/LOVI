from lovi.llm import media, store


def test_ocr_catalog_is_downloadable_shape():
    assert 4 <= len(media.OCR) <= 5
    keys = [m["key"] for m in media.OCR]
    assert len(set(keys)) == len(keys)
    for m in media.OCR:
        assert media.find(m["key"]) is m and media.is_ocr(m["key"])
        assert media.kind_of(m["key"]) == ""
        flags = [f for _, _, f in m["parts"]]
        assert flags == ["-m", "--mmproj"]


def test_mmproj_sits_next_to_model():
    m = media.OCR[3]
    main = "/x/" + m["parts"][0][1]
    assert media.mmproj_of(main).endswith(m["parts"][1][1])
    assert media.mmproj_of("/x/other.gguf") == ""


def test_downloads_two_files(monkeypatch):
    monkeypatch.setattr(store, "remote_part", lambda repo, path: (10, "abc"))
    assert len(store.downloads(media.OCR[0])) == 2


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


def test_crosscheck_marks_chord_that_notes_contradict():
    from lovi.analysis import crosscheck, engine
    good = engine.mark("chord", 0, 2, "C")
    bad = engine.mark("chord", 2, 4, "C")
    notes = [[0, 2, 60, 1], [0, 2, 64, 1], [2, 4, 61, 1], [2, 4, 66, 1]]   # до-ми, потом до#-фа#
    assert crosscheck.check([good, bad], notes) == 1
    assert good["st"] == "sure" and bad["st"] == "doubt" and bad["why"]
