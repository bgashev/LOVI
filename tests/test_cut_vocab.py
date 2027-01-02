from lovi.editor import captions, vocab


def said(text):
    return [[w, n * .4, n * .4 + .3] for n, w in enumerate(text.split())]


def test_vocab_fixes_names():
    terms = "VOOB\nSupabase\nClaude Code = клод кот\nQor"
    words, count = vocab.apply(said("Вуп, Супабейс и клод кот для Кора."), terms)
    assert [w[0] for w in words] == ["VOOB,", "Supabase", "и", "Claude Code", "для", "Qor."]
    assert count == 4


def test_vocab_leaves_speech_alone():
    words = said("Это карта твоих проектов и база данных")
    assert vocab.apply(words, "VOOB\nSupabase\nSentry") == (words, 0)
    assert vocab.apply(words, "") == (words, 0)


def test_dashes_do_not_reach_the_screen():
    assert captions.shown("здесь—", {"punct": False, "caps": False}) == "здесь"


def test_style_brings_its_own_look():
    assert captions.preset("karaoke")["effect"] == "karaoke"
    assert captions.preset("нет такого")["style"] == "pop"


def test_particles_stay_with_their_word():
    words = [["и", 0, .1], ["тех", .15, .4], ["сами", .45, .8], ["же", .85, 1.0], ["сервисах", 1.05, 1.6]]
    assert all(row[0][0] != "же" for row in captions.groups(words, 3))
