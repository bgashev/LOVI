from lovi.llm import planner


def test_wants():
    assert planner.wants("Напиши пост про кофе, озвучь его и собери всё в zip")
    assert planner.wants("сделай обложку и озвучку для текста")
    assert not planner.wants("напиши пост про кофе")
    assert not planner.wants("как озвучить текст и сделать обложку?")


def test_quick_order():
    plan = planner.quick("Собери в zip, озвучь и напиши пост про кофе, ещё обложку")
    assert [s["kind"] for s in plan["steps"]] == ["text", "voice", "image", "pack"]


def test_parse_json_and_fence():
    raw = '```json\n{"title":"Кофе","steps":[{"kind":"pack"},{"kind":"text","prompt":"пост"},' \
          '{"kind":"voice"},{"kind":"zzz"}]}\n```'
    plan = planner.parse(raw, "x")
    assert [s["kind"] for s in plan["steps"]] == ["text", "voice", "pack"]
    assert plan["title"] == "Кофе"


def test_parse_bad_falls_back():
    plan = planner.parse("не знаю", "Напиши пост и озвучь его")
    assert [s["kind"] for s in plan["steps"]] == ["text", "voice"]


def test_missing():
    steps = [{"kind": "voice", "prompt": ""}, {"kind": "pack", "prompt": ""}]
    lack = planner.missing(steps, lambda kind: kind != "voice")
    assert (0, "нужна модель голоса") in lack and len(lack) >= 2
    ok = [{"kind": "text", "prompt": "a"}, {"kind": "voice", "prompt": ""}]
    assert planner.missing(ok, lambda kind: True) == []


def test_execute_passes_text_and_stops():
    steps = [{"kind": "text", "prompt": "a"}, {"kind": "voice", "prompt": ""},
             {"kind": "pack", "prompt": ""}]
    seen = []
    tools = {"text": lambda p, s: "привет",
             "voice": lambda p, s: seen.append(s["text"]) or "v.wav",
             "pack": lambda p, s: "a.zip"}
    state = {}
    files = planner.execute(steps, tools, state, lambda: False)
    assert seen == ["привет"] and files == ["v.wav", "a.zip"] and state["stage"] == 3
    try:
        planner.execute(steps, tools, {}, lambda: True)
        assert False
    except planner.Cancelled:
        pass


def test_context_usage():
    from lovi.llm import recap
    chat = {"messages": [{"role": "user", "content": "a" * 4000}, {"role": "assistant", "content": "b" * 2000}]}
    assert abs(recap.usage(chat) - 6000 / recap.LONG) < 1e-6
    assert recap.cut(chat) is None
