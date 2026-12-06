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
