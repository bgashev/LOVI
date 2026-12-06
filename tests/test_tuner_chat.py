from lovi.llm import skills


def go(text, files=()):
    return skills.understand(text, list(files))


def test_tuner_phrases():
    for phrase in ("настрой гитару", "включи тюнер", "какая это нота", "проверь строй"):
        steps = go(phrase)
        assert steps and steps[0][0] == "tuner", phrase
    assert go("настрой бас, ля 442")[0][1] == {"instrument": "bass", "a4": 442}


def test_trainer_args():
    steps = go("включи метроном 100, играй 3 такта, молчи 1, ускоряй на 5 каждые 4 такта до 140")
    args = steps[0][1]
    assert steps[0][0] == "metronome"
    assert (args["play_bars"], args["mute_bars"]) == (3, 1)
    assert (args["climb_step"], args["climb_bars"], args["climb_to"]) == (5, 4, 140)
